"""Llegada desde bases de datos externas: catálogo, conexión y lectura.

Diez tipos: PostgreSQL, MySQL, MariaDB, SQLite, Microsoft SQL Server,
Oracle, IBM Db2, Firebird, Microsoft Access y SAP ASE. La lectura es en
bruto: las filas llegan tal cual están en la base, sin limpiar textos ni
convertir valores «malos» (corregirlos es trabajo del lienzo); solo se
dejan en tipos que JSON admite (fechas como texto ISO, decimales como
número). La contraseña solo vive en la URL construida en el momento de
conectar: nunca se guarda en el proyecto ni se escribe en mensajes.

Los controladores de cada tipo son dependencias aparte: solo hace falta
el del tipo que se use, y si falta, el error dice qué paquete instalar.
SAP ASE no tiene dialecto en SQLAlchemy 2.x, así que va por pyodbc
directo; el resto va por SQLAlchemy Core (reflejar la tabla y ``select``,
nunca SQL libre de la persona usuaria).
"""

import re
import sys
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Any
from urllib.parse import parse_qs, quote, quote_plus, unquote, urlencode, urlparse
from uuid import UUID

from sqlalchemy import Column, MetaData, Table, create_engine, inspect, select
from sqlalchemy.engine import Engine
from sqlalchemy.types import NullType

TIPOS_BD: list[dict] = [
    {"id": "postgres", "nombre": "PostgreSQL", "puerto": 5432, "servidor": True, "archivo": False},
    {"id": "mysql", "nombre": "MySQL", "puerto": 3306, "servidor": True, "archivo": False},
    {"id": "mariadb", "nombre": "MariaDB", "puerto": 3306, "servidor": True, "archivo": False},
    {"id": "sqlite", "nombre": "SQLite", "puerto": None, "servidor": False, "archivo": True},
    {
        "id": "sqlserver",
        "nombre": "Microsoft SQL Server",
        "puerto": 1433,
        "servidor": True,
        "archivo": False,
    },
    {"id": "oracle", "nombre": "Oracle", "puerto": 1521, "servidor": True, "archivo": False},
    {"id": "db2", "nombre": "IBM Db2", "puerto": 50000, "servidor": True, "archivo": False},
    {"id": "firebird", "nombre": "Firebird", "puerto": 3050, "servidor": True, "archivo": False},
    {
        "id": "access",
        "nombre": "Microsoft Access",
        "puerto": None,
        "servidor": False,
        "archivo": True,
    },
    {"id": "sybase", "nombre": "SAP ASE", "puerto": 5000, "servidor": True, "archivo": False},
]

_TIPOS_POR_ID = {tipo["id"]: tipo for tipo in TIPOS_BD}

# Esquema de SQLAlchemy (dialecto+controlador) de cada tipo.
_ESQUEMAS = {
    "postgres": "postgresql+psycopg",
    "mysql": "mysql+pymysql",
    "mariadb": "mariadb+pymysql",
    "sqlite": "sqlite",
    "sqlserver": "mssql+pyodbc",
    "oracle": "oracle+oracledb",
    "db2": "db2+ibm_db",
    "firebird": "firebird+firebird",
    "access": "access+pyodbc",
    "sybase": "sybase+pyodbc",
}

# Módulo que falta -> paquete que hay que instalar para tenerlo.
_PAQUETES_CONTROLADOR = {
    "psycopg": "psycopg[binary]",
    "pymysql": "pymysql",
    "oracledb": "oracledb",
    "pyodbc": "pyodbc",
    "ibm_db": "ibm-db-sa",
    "ibm_db_dbi": "ibm-db-sa",
    "firebird": "firebird-driver",
    "sqlalchemy_access": "sqlalchemy-access",
}


def tipo_bd(tipo_id: str) -> dict:
    """Ficha de un tipo de base de datos del catálogo.

    Args:
        tipo_id: identificador del tipo (``postgres``, ``sqlite``…).

    Returns:
        Copia de la ficha: id, nombre, puerto habitual (None si es de
        archivo), si es de servidor y si es de archivo.

    Raises:
        ValueError: en lenguaje llano si el tipo no existe.
    """
    tipo = _TIPOS_POR_ID.get(tipo_id)
    if tipo is None:
        conocidos = ", ".join(t["id"] for t in TIPOS_BD)
        raise ValueError(
            f"Tipo de base de datos no reconocido: «{tipo_id}». Elige uno de: {conocidos}."
        )
    return dict(tipo)


def construir_url_bd(
    tipo_id: str,
    servidor: str | None = None,
    puerto: int | None = None,
    base_datos: str | None = None,
    usuario: str | None = None,
    contrasena: str | None = None,
) -> str:
    """URL de SQLAlchemy para conectar con una base de datos externa.

    La contraseña solo vive en la URL devuelta, construida en el momento
    de conectar; quien llama no debe guardarla ni mostrarla.

    Args:
        tipo_id: identificador del tipo (ver ``TIPOS_BD``).
        servidor: nombre o dirección del servidor (tipos de servidor).
        puerto: puerto; si falta, el habitual del tipo.
        base_datos: nombre de la base, o ruta del archivo en SQLite y
            Access (en Firebird puede ser la ruta del archivo en el
            servidor o su alias).
        usuario: usuario de conexión, si la base lo pide.
        contrasena: contraseña de ese usuario, si la hay.

    Returns:
        URL de conexión lista para ``create_engine`` (SAP ASE la usa
        solo como transporte de los datos: se conecta por pyodbc).

    Raises:
        ValueError: en lenguaje llano si el tipo no existe, falta un
            dato obligatorio o el puerto no es válido.
    """
    tipo = tipo_bd(tipo_id)
    if tipo["archivo"]:
        if not base_datos or not str(base_datos).strip():
            if tipo_id == "sqlite":
                raise ValueError("SQLite: falta la ruta del archivo de base de datos.")
            raise ValueError("Access: falta la ruta del archivo .accdb o .mdb.")
        ruta = str(base_datos).strip()
        if tipo_id == "sqlite":
            if ruta == ":memory:":
                return "sqlite://"
            # Ruta absoluta -> sqlite:////ruta; relativa -> sqlite:///ruta.
            return f"sqlite:///{ruta}"
        cadena = f"DRIVER={{Microsoft Access Driver (*.mdb, *.accdb)}};DBQ={ruta}"
        if usuario:
            cadena += f";UID={usuario}"
        if contrasena:
            cadena += f";PWD={contrasena}"
        return "access+pyodbc:///?" + urlencode({"odbc_connect": cadena}, quote_via=quote_plus)
    if not servidor or not str(servidor).strip():
        raise ValueError(f"{tipo['nombre']}: falta el servidor.")
    if not base_datos or not str(base_datos).strip():
        raise ValueError(f"{tipo['nombre']}: falta el nombre de la base de datos.")
    puerto_final = tipo["puerto"] if puerto is None else puerto
    if isinstance(puerto_final, bool) or not isinstance(puerto_final, int):
        raise ValueError(f"{tipo['nombre']}: el puerto debe ser un número entero.")
    if not 1 <= puerto_final <= 65535:
        raise ValueError(f"{tipo['nombre']}: el puerto debe estar entre 1 y 65535.")
    credenciales = ""
    if usuario:
        credenciales = quote(str(usuario), safe="")
        if contrasena:
            credenciales += f":{quote(str(contrasena), safe='')}"
        credenciales += "@"
    anfitrion = str(servidor).strip()
    base = quote(str(base_datos).strip(), safe="/")
    if tipo_id == "sqlserver":
        return (
            f"mssql+pyodbc://{credenciales}{anfitrion}:{puerto_final}/{base}"
            "?driver=ODBC+Driver+18+for+SQL+Server&TrustServerCertificate=yes"
        )
    if tipo_id == "sybase":
        # El controlador ODBC de SAP ASE solo existe para Windows; en
        # Linux se usa FreeTDS, que habla el mismo protocolo TDS 5.0.
        if sys.platform == "win32":
            controlador = "Adaptive+Server+Enterprise"
            return (
                f"sybase+pyodbc://{credenciales}{anfitrion}:{puerto_final}/{base}"
                f"?driver={controlador}"
            )
        return (
            f"sybase+pyodbc://{credenciales}{anfitrion}:{puerto_final}/{base}"
            "?driver=FreeTDS&TDS_Version=5.0"
        )
    return f"{_ESQUEMAS[tipo_id]}://{credenciales}{anfitrion}:{puerto_final}/{base}"


def _limpiar_texto_error(texto: str) -> str:
    """Quita los prefijos técnicos repetidos de un error de controlador.

    Args:
        texto: mensaje tal cual lo lanzó SQLAlchemy o el controlador.

    Returns:
        El mensaje sin el prefijo «(controlador.Error)» ni el SQL que
        SQLAlchemy añade al final; si ya venía en lenguaje llano, tal cual.
    """
    limpio = texto.strip()
    # SQLAlchemy antepone «(psycopg.OperationalError)» y añade «[SQL: …]».
    limpio = re.sub(r"^\([\w.]+\)\s*", "", limpio)
    limpio = re.split(r"\s*\[SQL:", limpio, maxsplit=1)[0].strip()
    limpio = re.split(r"\s*\[parameters:", limpio, maxsplit=1)[0].strip()
    return limpio


def explicar_error_bd(
    exc: Exception,
    tipo_id: str,
    servidor: str | None = None,
    puerto: int | None = None,
) -> str:
    """Explica un fallo de conexión en lenguaje llano, sin tecnicismos.

    Args:
        exc: excepción que lanzó el controlador o SQLAlchemy.
        tipo_id: identificador del tipo de base de datos.
        servidor: servidor al que se intentaba llegar, si se conoce.
        puerto: puerto usado, si se conoce (si falta, el habitual).

    Returns:
        Frase lista para mostrar: qué falta o qué hay que comprobar.
        Nunca lleva prefijos duplicados ni la contraseña.

    Raises:
        ValueError: si el tipo de base de datos no existe.
    """
    tipo = tipo_bd(tipo_id)
    texto = str(exc)
    bajo = texto.lower()

    # Access: el controlador ODBC de Microsoft solo existe en Windows.
    if tipo_id == "access" and (
        sys.platform != "win32"
        or any(
            marca in texto for marca in ("IM002", "Data source name not found", "Can't open lib")
        )
    ):
        return (
            "Microsoft Access solo funciona en Windows: su controlador ODBC "
            "solo existe allí. En este equipo no se puede abrir un archivo "
            "Access; usa la aplicación en Windows con el Access Database "
            "Engine instalado."
        )

    # Controlador de Python ausente: se dice qué paquete falta.
    modulo = None
    coincidencia = re.search(r"No module named '([\w.]+)'", texto)
    if coincidencia:
        modulo = coincidencia.group(1).split(".")[0]
    elif isinstance(exc, ImportError):
        modulo = getattr(exc, "name", None)
        modulo = modulo.split(".")[0] if modulo else None
    if modulo is None and ("Can't load plugin" in texto or "NoSuchModule" in type(exc).__name__):
        esquema = _ESQUEMAS[tipo_id]
        modulo = esquema.split("+", 1)[-1] if "+" in esquema else None
        if tipo_id == "access":
            modulo = "sqlalchemy_access"
    if modulo is not None:
        paquete = _PAQUETES_CONTROLADOR.get(modulo, modulo)
        nota = ""
        if modulo == "pyodbc":
            nota = " Además hay que instalar en el sistema el controlador ODBC del fabricante."
        return (
            f"Falta el controlador «{paquete}» para {tipo['nombre']}. "
            f"Instálalo con: pip install {paquete}.{nota}"
        )

    # pyodbc está, pero falta el controlador ODBC del fabricante.
    if any(marca in texto for marca in ("IM002", "Can't open lib", "Data source name not found")):
        if tipo_id == "sqlserver":
            detalle = "el «ODBC Driver 18 for SQL Server» de Microsoft"
        elif tipo_id == "sybase":
            detalle = "el controlador ODBC de SAP ASE (en Linux, FreeTDS)"
        else:
            detalle = "el controlador ODBC del fabricante"
        return f"Falta {detalle} en este equipo. Instálalo y vuelve a intentarlo."

    # Credenciales rechazadas (antes que red: algún mensaje mezcla ambas).
    if "DPY-4001" in texto or "no credentials specified" in bajo:
        return "Oracle necesita usuario y contraseña: rellena los dos campos."
    if any(
        marca in bajo
        for marca in (
            "access denied for user",
            "password authentication failed",
            "login failed for user",
            "invalid username/password",
            "ora-01017",
            "sql30082n",
            "authentication failed",
            "invalid password",
            "contraseña incorrecta",
        )
    ) or re.search(r"\b1045\b", texto):
        return (
            "La base de datos no acepta ese usuario o esa contraseña. "
            "Revisa el usuario y la contraseña."
        )

    # La base pedida no existe en ese servidor.
    if any(
        marca in bajo
        for marca in (
            "unknown database",
            "does not exist",
            "cannot open database",
            "ora-12514",
            "sql1013n",
            "sql1001n",
            "database file not found",
            "no such database",
        )
    ) or re.search(r"\b1049\b", texto):
        return "Esa base de datos no existe en ese servidor. Revisa el nombre."
    if tipo_id == "sqlite" and "unable to open database file" in bajo:
        return (
            "No se ha podido abrir el archivo SQLite: comprueba que la ruta "
            "existe y que la aplicación puede leerla."
        )
    if tipo_id == "access" and any(
        marca in bajo for marca in ("not a valid path", "could not find file", "no se encuentra")
    ):
        return "No se encuentra el archivo Access en esa ruta. Revisa la ruta."

    # Red inalcanzable o servidor que no responde.
    if any(
        marca in bajo
        for marca in (
            "connection refused",
            "can't connect",
            "could not connect",
            "connection timed out",
            "timed out",
            "timeout expired",
            "name or service not known",
            "nodename nor servname",
            "getaddrinfo",
            "network is unreachable",
            "no route to host",
            "connection reset",
            "unable to complete network request",  # Firebird
            "failed to establish a connection",  # Firebird
            "sql30081n",  # Db2: error de comunicación
            "communication error",  # Db2
            "login timeout expired",  # SQL Server (ODBC 18)
            "tcp provider",  # SQL Server (ODBC 18)
            "dpy-6005",  # Oracle: no se puede conectar
            "ora-12541",  # Oracle: sin listener
            "ora-12170",  # Oracle: tiempo agotado
            "adaptive server is unavailable",  # SAP ASE (FreeTDS)
            "unable to connect",  # SAP ASE (FreeTDS)
            "[errno 111]",
            "[errno -2]",
            "[errno 110]",
        )
    ):
        destino = f"{servidor}:{puerto or tipo['puerto']}" if servidor else "ese servidor"
        return (
            f"No se puede llegar a {destino}. Comprueba que la base de datos "
            "está en marcha y que el servidor y el puerto son correctos."
        )

    limpio = _limpiar_texto_error(texto)
    if not limpio:
        limpio = type(exc).__name__
    if limpio.startswith("No se ha podido conectar"):
        return limpio
    return f"No se ha podido conectar con {tipo['nombre']}: {limpio}"


def _exigir_access_en_windows(tipo_id: str) -> None:
    """Falla antes de intentar nada si es Access fuera de Windows.

    Args:
        tipo_id: identificador del tipo de base de datos.

    Raises:
        ValueError: en lenguaje llano si es Access y no es Windows.
    """
    if tipo_id == "access" and sys.platform != "win32":
        raise ValueError(
            "Microsoft Access solo funciona en Windows: su controlador ODBC "
            "solo existe allí. En este equipo no se puede abrir un archivo Access."
        )


def _motor(url: str, tipo_id: str) -> Engine:
    """Motor SQLAlchemy para una URL, con espera acotada donde se puede.

    Args:
        url: URL construida por ``construir_url_bd``.
        tipo_id: identificador del tipo, para la espera de conexión.

    Returns:
        Motor listo para conectar (quien llama lo cierra con dispose).
    """
    argumentos: dict[str, Any] = {}
    if tipo_id == "postgres" or tipo_id in ("mysql", "mariadb"):
        argumentos = {"connect_timeout": 10}
    return create_engine(url, connect_args=argumentos)


def _tablas_con_motor(motor: Engine, tipo_id: str) -> list[str]:
    """Nombres de tabla de una base ya conectada, ordenados.

    Args:
        motor: motor SQLAlchemy de la base externa.
        tipo_id: identificador del tipo (Postgres mira también esquemas).

    Returns:
        Nombres ordenados; en PostgreSQL, las tablas fuera del esquema
        ``public`` llevan su esquema delante (``esquema.tabla``).
    """
    inspector = inspect(motor)
    if tipo_id == "postgres":
        nombres = list(inspector.get_table_names(schema="public"))
        for esquema in inspector.get_schema_names():
            if esquema in ("public", "pg_catalog", "information_schema"):
                continue
            nombres.extend(
                f"{esquema}.{nombre}" for nombre in inspector.get_table_names(schema=esquema)
            )
        return sorted(nombres)
    return sorted(inspector.get_table_names())


def _parametros_sybase(url: str) -> dict:
    """Datos de conexión guardados en una URL sybase+pyodbc.

    Args:
        url: URL construida por ``construir_url_bd`` para SAP ASE.

    Returns:
        Dict con servidor, puerto, base, usuario, contraseña, controlador
        ODBC y versión TDS.
    """
    partes = urlparse(url)
    consulta = {clave: valores[0] for clave, valores in parse_qs(partes.query).items()}
    return {
        "servidor": partes.hostname or "",
        "puerto": partes.port or 5000,
        "base_datos": unquote(partes.path.lstrip("/")),
        "usuario": unquote(partes.username or ""),
        "contrasena": unquote(partes.password or ""),
        "controlador": consulta.get("driver", "FreeTDS"),
        "tds_version": consulta.get("TDS_Version", ""),
    }


def _conectar_sybase(url: str) -> Any:
    """Conexión pyodbc a SAP ASE (el controlador se importa al conectar).

    Args:
        url: URL construida por ``construir_url_bd`` para SAP ASE.

    Returns:
        Conexión pyodbc abierta; quien llama la cierra.
    """
    import pyodbc

    datos = _parametros_sybase(url)
    partes = [
        f"DRIVER={{{datos['controlador']}}}",
        f"SERVER={datos['servidor']}",
        f"PORT={datos['puerto']}",
        f"DATABASE={datos['base_datos']}",
    ]
    if datos["usuario"]:
        partes.append(f"UID={datos['usuario']}")
    if datos["contrasena"]:
        partes.append(f"PWD={datos['contrasena']}")
    if datos["tds_version"]:
        partes.append(f"TDS_Version={datos['tds_version']}")
    return pyodbc.connect(";".join(partes), timeout=10)


def _tablas_sybase(url: str) -> list[str]:
    """Nombres de las tablas de usuario de una base SAP ASE, ordenados.

    Args:
        url: URL construida por ``construir_url_bd`` para SAP ASE.

    Returns:
        Nombres de tabla ordenados.
    """
    conexion = _conectar_sybase(url)
    try:
        cursor = conexion.cursor()
        return sorted(fila.table_name for fila in cursor.tables(tableType="TABLE"))
    finally:
        conexion.close()


def probar_conexion(
    tipo_id: str,
    servidor: str | None = None,
    puerto: int | None = None,
    base_datos: str | None = None,
    usuario: str | None = None,
    contrasena: str | None = None,
) -> list[str]:
    """Prueba la conexión y devuelve las tablas que se pueden leer.

    Args:
        tipo_id: identificador del tipo (ver ``TIPOS_BD``).
        servidor: servidor (tipos de servidor); en archivo, None.
        puerto: puerto; si falta, el habitual del tipo.
        base_datos: nombre de la base o ruta del archivo.
        usuario: usuario de conexión, si la base lo pide.
        contrasena: contraseña de ese usuario, si la hay. Solo se usa
            para conectar en el momento; no se guarda.

    Returns:
        Nombres de las tablas, ordenados.

    Raises:
        ValueError: en lenguaje llano si falta un dato, Access no está
            en Windows, falta el controlador, no se llega al servidor,
            las credenciales no valen o la base no existe.
    """
    tipo_bd(tipo_id)
    _exigir_access_en_windows(tipo_id)
    url = construir_url_bd(tipo_id, servidor, puerto, base_datos, usuario, contrasena)
    try:
        if tipo_id == "sybase":
            return _tablas_sybase(url)
        motor = _motor(url, tipo_id)
        try:
            return _tablas_con_motor(motor, tipo_id)
        finally:
            motor.dispose()
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(explicar_error_bd(exc, tipo_id, servidor, puerto)) from exc


def _valor_en_bruto(valor: Any) -> Any:
    """Deja un valor de la base como valor de celda en bruto para JSON.

    Args:
        valor: valor tal cual lo devolvió el controlador.

    Returns:
        El valor tal cual si ya es texto, número, booleano o None (sin
        limpiar espacios ni corregir textos); fechas y horas como texto
        ISO, decimales como número, bytes de texto como texto y el resto
        de bytes como hexadecimal «0x…» para no perderlos.
    """
    if valor is None or isinstance(valor, (str, int, float, bool)):
        return valor
    if isinstance(valor, (datetime, date, time)):
        return valor.isoformat()
    if isinstance(valor, Decimal):
        return float(valor)
    if isinstance(valor, (bytes, bytearray, memoryview)):
        crudos = bytes(valor)
        try:
            return crudos.decode("utf-8")
        except UnicodeDecodeError:
            return "0x" + crudos.hex()
    if isinstance(valor, (UUID, timedelta)):
        return str(valor)
    return str(valor)


def _leer_tabla_sybase(url: str, tabla: str) -> tuple[list[str], list[dict]]:
    """Lee una tabla SAP ASE ya validada contra las tablas existentes.

    Args:
        url: URL construida por ``construir_url_bd`` para SAP ASE.
        tabla: nombre de tabla existente (validado por quien llama).

    Returns:
        Par (columnas, filas) con los valores en bruto.
    """
    conexion = _conectar_sybase(url)
    try:
        cursor = conexion.cursor()
        cursor.execute("SET QUOTED_IDENTIFIER ON")
        citado = '"' + tabla.replace('"', '""') + '"'
        cursor.execute(f"SELECT * FROM {citado}")
        columnas = [descripcion[0] for descripcion in cursor.description]
        filas = [
            {columna: _valor_en_bruto(valor) for columna, valor in zip(columnas, fila, strict=True)}
            for fila in cursor.fetchall()
        ]
        return columnas, filas
    finally:
        conexion.close()


def leer_tabla_bd(
    tipo_id: str,
    servidor: str | None = None,
    puerto: int | None = None,
    base_datos: str | None = None,
    usuario: str | None = None,
    contrasena: str | None = None,
    tabla: str | None = None,
) -> tuple[list[str], list[dict]]:
    """Lee una tabla entera en bruto, sin limpiar ni convertir textos.

    La tabla se valida contra las tablas que existen en esa base: no se
    acepta SQL libre, solo un nombre de tabla real, y la lectura es un
    ``select`` sobre las columnas reflejadas sin tipo declarado
    (identificador citado por el dialecto; en SAP ASE, citado a mano tras la misma validación).

    Args:
        tipo_id: identificador del tipo (ver ``TIPOS_BD``).
        servidor: servidor (tipos de servidor); en archivo, None.
        puerto: puerto; si falta, el habitual del tipo.
        base_datos: nombre de la base o ruta del archivo.
        usuario: usuario de conexión, si la base lo pide.
        contrasena: contraseña de ese usuario, si la hay. Solo se usa
            para conectar en el momento; no se guarda.
        tabla: nombre de la tabla a leer (en PostgreSQL puede llevar
            esquema: ``esquema.tabla``).

    Returns:
        Par (columnas, filas): nombres de columna en orden y filas como
        dicts con todas las columnas y los valores tal cual están en la
        base (fechas como texto ISO y decimales como número, para JSON).

    Raises:
        ValueError: en lenguaje llano si falta un dato, la tabla no
            existe en esa base, Access no está en Windows o la conexión
            falla (controlador, red, credenciales o base inexistente).
    """
    tipo_bd(tipo_id)
    _exigir_access_en_windows(tipo_id)
    if not tabla or not str(tabla).strip():
        raise ValueError("Falta elegir la tabla que quieres traer.")
    nombre_tabla = str(tabla).strip()
    url = construir_url_bd(tipo_id, servidor, puerto, base_datos, usuario, contrasena)
    try:
        if tipo_id == "sybase":
            existentes = _tablas_sybase(url)
            if nombre_tabla not in existentes:
                raise ValueError(
                    f"La tabla «{nombre_tabla}» no existe en esa base de datos. "
                    "Elige una de las tablas de la lista."
                )
            return _leer_tabla_sybase(url, nombre_tabla)
        motor = _motor(url, tipo_id)
        try:
            existentes = _tablas_con_motor(motor, tipo_id)
            if nombre_tabla not in existentes:
                raise ValueError(
                    f"La tabla «{nombre_tabla}» no existe en esa base de datos. "
                    "Elige una de las tablas de la lista."
                )
            # Se reflejan solo los nombres de columna y se lee con tipos
            # nulos (NullType): si se reflejaran los tipos, SQLAlchemy
            # intentaría convertir cada valor al tipo declarado y un
            # «NO ES UN NÚMERO» en una columna numérica (SQLite lo permite)
            # o una fecha imposible reventarían la llegada en bruto.
            inspector = inspect(motor)
            if tipo_id == "postgres" and "." in nombre_tabla:
                esquema, nombre = nombre_tabla.split(".", 1)
            else:
                esquema, nombre = None, nombre_tabla
            columnas = [
                columna["name"] for columna in inspector.get_columns(nombre, schema=esquema)
            ]
            tabla_sql = Table(
                nombre,
                MetaData(),
                *[Column(columna, NullType) for columna in columnas],
                schema=esquema,
            )
            with motor.connect() as conexion:
                filas = [
                    {columna: _valor_en_bruto(fila._mapping[columna]) for columna in columnas}
                    for fila in conexion.execute(select(tabla_sql))
                ]
            return columnas, filas
        finally:
            motor.dispose()
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(explicar_error_bd(exc, tipo_id, servidor, puerto)) from exc
