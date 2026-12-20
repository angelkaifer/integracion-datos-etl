"""Pruebas contra servidores reales: PostgreSQL, MySQL, MariaDB,
SQL Server, Oracle, Firebird y SQLite.

Cada motor se prueba de verdad si su servidor está disponible: listar
tablas, cargar en bruto con aviso resumen a través del servicio y
exportar creando la tabla destino, insertando y actualizando por clave
con conteos exactos. Si el servidor no responde, la prueba de ese motor
se salta limpiamente con el motivo; nunca se simula un servidor real.

Conexiones por defecto (las de la máquina de desarrollo) y variables de
entorno para cambiarlas: ``ETLMASTER_TEST_PG_PUERTO``,
``ETLMASTER_TEST_MARIA_PUERTO``, ``ETLMASTER_TEST_MSSQL_PUERTO``,
``ETLMASTER_TEST_ORACLE_PUERTO``, ``ETLMASTER_TEST_FIREBIRD_BASE``,
``ETLMASTER_TEST_BD_USUARIO`` y ``ETLMASTER_TEST_BD_CONTRASENA`` (usuario
y contraseña de un usuario de pruebas creado solo para esto; no es una
credencial real). MySQL y MariaDB se prueban contra el mismo servidor
MariaDB, una vez con cada tipo del catálogo, como en la verificación de
2026-12-10.
"""

import contextlib
import os

import pytest
from sqlalchemy import create_engine, text

from etlmaster.aplicacion import Servicio
from etlmaster.bases_datos import (
    construir_url_bd,
    escribir_tabla_bd,
    leer_tabla_bd,
    probar_conexion,
)
from etlmaster.persistencia import crear_repositorio

USUARIO = os.environ.get("ETLMASTER_TEST_BD_USUARIO", "etlprueba")
CONTRASENA = os.environ.get("ETLMASTER_TEST_BD_CONTRASENA", "secreto-prueba-123")

CLIENTES = [
    {"nombre": "Ana Ruiz", "email": "ana@example.com", "importe": "120.50"},
    {"nombre": "Bruno Gil", "email": "bruno@example.com", "importe": "NO ES UN NÚMERO"},
    {"nombre": "Carmen Paz", "email": "carmen@example.com", "importe": "75.00"},
]

COLUMNAS_SALIDA = [
    {"nombre": "nombre", "tipo": "texto"},
    {"nombre": "email", "tipo": "email"},
    {"nombre": "importe", "tipo": "numero"},
]


def _conexiones(tmp_path) -> dict[str, dict]:
    """Datos de conexión de cada motor real probado.

    Args:
        tmp_path: carpeta temporal para el archivo SQLite.

    Returns:
        Dict tipo -> datos de conexión para las funciones de bases_datos.
    """
    servidor = {
        "servidor": "127.0.0.1",
        "base_datos": "demo",
        "usuario": USUARIO,
        "contrasena": CONTRASENA,
    }
    return {
        "postgres": {
            "tipo": "postgres",
            "puerto": int(os.environ.get("ETLMASTER_TEST_PG_PUERTO", "55433")),
            **servidor,
        },
        "mysql": {
            "tipo": "mysql",
            "puerto": int(os.environ.get("ETLMASTER_TEST_MARIA_PUERTO", "33306")),
            **servidor,
        },
        "mariadb": {
            "tipo": "mariadb",
            "puerto": int(os.environ.get("ETLMASTER_TEST_MARIA_PUERTO", "33306")),
            **servidor,
        },
        "sqlserver": {
            "tipo": "sqlserver",
            "puerto": int(os.environ.get("ETLMASTER_TEST_MSSQL_PUERTO", "1433")),
            **servidor,
        },
        "oracle": {
            "tipo": "oracle",
            "servidor": "127.0.0.1",
            "puerto": int(os.environ.get("ETLMASTER_TEST_ORACLE_PUERTO", "1521")),
            "base_datos": os.environ.get("ETLMASTER_TEST_ORACLE_BASE", "FREEPDB1"),
            "usuario": USUARIO,
            "contrasena": CONTRASENA,
        },
        "firebird": {
            "tipo": "firebird",
            "servidor": "localhost",
            "puerto": 3050,
            "base_datos": os.environ.get(
                "ETLMASTER_TEST_FIREBIRD_BASE",
                "/tmp/etlmaster-bd-reales/firebird/demo.fdb",
            ),
            "usuario": USUARIO,
            "contrasena": CONTRASENA,
        },
        "db2": {
            "tipo": "db2",
            "servidor": os.environ.get("ETLMASTER_TEST_DB2_SERVIDOR", "127.0.0.1"),
            "puerto": int(os.environ.get("ETLMASTER_TEST_DB2_PUERTO", "50000")),
            "base_datos": os.environ.get("ETLMASTER_TEST_DB2_BASE", "demo"),
            "usuario": os.environ.get("ETLMASTER_TEST_DB2_USUARIO", "db2inst1"),
            "contrasena": os.environ.get("ETLMASTER_TEST_DB2_CONTRASENA", "demo1234"),
        },
        "sqlite": {"tipo": "sqlite", "base_datos": str(tmp_path / "reales.db")},
    }


def _cita(tipo: str, nombre: str) -> str:
    """Identificador citado según el motor (comillas o acentos graves)."""
    if tipo in ("mysql", "mariadb"):
        return f"`{nombre}`"
    return f'"{nombre}"'


def _sembrar(datos: dict) -> None:
    """Deja la tabla clientes con las 3 filas de ejemplo en el servidor.

    Args:
        datos: datos de conexión del motor.
    """
    tipo = datos["tipo"]
    url = construir_url_bd(
        tipo,
        datos.get("servidor"),
        datos.get("puerto"),
        datos.get("base_datos"),
        datos.get("usuario"),
        datos.get("contrasena"),
    )
    motor = create_engine(url)
    try:
        for tabla in ("clientes_destino", "clientes"):
            # La tabla destino la crea el producto sin citar en los
            # motores que pliegan a mayúsculas (queda en mayúsculas) y
            # la sembrada va citada en minúsculas: se intentan las dos
            # formas para no arrastrar filas de la ejecución anterior.
            for nombre in {_cita(tipo, tabla), tabla}:
                try:
                    with motor.begin() as conexion:
                        if tipo in ("firebird", "oracle", "db2", "sqlserver"):
                            conexion.execute(text(f"DROP TABLE {nombre}"))
                        else:
                            conexion.execute(text(f"DROP TABLE IF EXISTS {nombre}"))
                except Exception:  # noqa: BLE001 - puede no existir aún
                    if tipo not in ("firebird", "oracle", "db2", "sqlserver"):
                        raise
        # Firebird no ve una tabla creada en la misma transacción: el
        # CREATE va en su propia transacción y los INSERT en otra.
        with motor.begin() as conexion:
            conexion.execute(
                text(
                    f"CREATE TABLE {_cita(tipo, 'clientes')} ("
                    f"{_cita(tipo, 'nombre')} VARCHAR(100), "
                    f"{_cita(tipo, 'email')} VARCHAR(100), "
                    f"{_cita(tipo, 'importe')} VARCHAR(50))"
                )
            )
        with motor.begin() as conexion:
            for fila in CLIENTES:
                conexion.execute(
                    text(
                        f"INSERT INTO {_cita(tipo, 'clientes')} "
                        f"({_cita(tipo, 'nombre')}, {_cita(tipo, 'email')}, "
                        f"{_cita(tipo, 'importe')}) VALUES (:nombre, :email, :importe)"
                    ),
                    fila,
                )
    finally:
        motor.dispose()


@pytest.fixture(
    params=["postgres", "mysql", "mariadb", "sqlserver", "oracle", "firebird", "db2", "sqlite"]
)
def motor_real(request, tmp_path):
    """Datos de conexión de un motor real, sembrado y disponible.

    Si el servidor no responde, la prueba se salta con el motivo llano
    que da la propia herramienta al probar la conexión.

    Args:
        request: parámetro con el tipo de motor.
        tmp_path: carpeta temporal para SQLite.

    Returns:
        Dict de conexión listo para usar.
    """
    datos = _conexiones(tmp_path)[request.param]
    if datos["tipo"] == "sqlite":
        # Probar en solo lectura no crea el archivo (F7 G4).
        import sqlite3 as _sqlite3
        _sqlite3.connect(datos["base_datos"]).close()
    try:
        probar_conexion(
            datos["tipo"],
            datos.get("servidor"),
            datos.get("puerto"),
            datos.get("base_datos"),
            datos.get("usuario"),
            datos.get("contrasena"),
        )
    except ValueError as exc:
        pytest.skip(f"Servidor real no disponible para {datos['tipo']}: {exc}")
    _sembrar(datos)
    return datos


def test_listar_tablas_en_servidor_real(motor_real):
    """Probar la conexión lista la tabla clientes sembrada."""
    tablas = probar_conexion(
        motor_real["tipo"],
        motor_real.get("servidor"),
        motor_real.get("puerto"),
        motor_real.get("base_datos"),
        motor_real.get("usuario"),
        motor_real.get("contrasena"),
    )
    assert "clientes" in tablas


def test_cargar_en_bruto_con_aviso_resumen(motor_real, tmp_path):
    """La llegada trae las 3 filas tal cual y avisa del importe malo.

    El «NO ES UN NÚMERO» llega como viene (carga = archivo original) y
    el aviso resumen cuenta 1 valor que no encaja; la contraseña no
    aparece en la respuesta.
    """
    servicio = Servicio(crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db"))
    proyecto = servicio.crear_proyecto("Prueba real")
    detalle = servicio.cargar_base_datos(proyecto["id"], {**motor_real, "tabla": "clientes"})
    assert CONTRASENA not in str(detalle)
    assert detalle["aviso"]["total"] == 1
    assert detalle["aviso"]["detalle"][0]["columna"] == "importe"
    filas = servicio.filas_fuente(proyecto["id"], detalle["id"])["filas"]
    por_email = {fila["email"]: fila for fila in filas}
    assert set(por_email) == {"ana@example.com", "bruno@example.com", "carmen@example.com"}
    assert por_email["bruno@example.com"]["importe"] == "NO ES UN NÚMERO"
    assert por_email["ana@example.com"]["nombre"] == "Ana Ruiz"


def test_exportar_crear_insertar_y_actualizar_por_clave(motor_real):
    """Exportar crea la tabla, inserta y actualiza por clave con conteos."""
    filas = [
        {"nombre": "Ana Ruiz", "email": "ana@example.com", "importe": "120.50"},
        {"nombre": "Bruno Gil", "email": "bruno@example.com", "importe": "60.00"},
        {"nombre": "Carmen Paz", "email": "carmen@example.com", "importe": "75.00"},
    ]
    resultado = escribir_tabla_bd(
        motor_real, "clientes_destino", COLUMNAS_SALIDA, filas, "insertar", []
    )
    assert resultado == {"insertadas": 3, "actualizadas": 0}

    cambios = [
        {"nombre": "Ana Ruiz", "email": "ana@example.com", "importe": "99.50"},
        {"nombre": "Bruno Gil", "email": "bruno@example.com", "importe": "61.00"},
        {"nombre": "Dario Sanz", "email": "dario@example.com", "importe": "10.00"},
    ]
    resultado = escribir_tabla_bd(
        motor_real, "clientes_destino", COLUMNAS_SALIDA, cambios, "actualizar", ["email"]
    )
    assert resultado == {"insertadas": 1, "actualizadas": 2}

    columnas, leidas = leer_tabla_bd(
        motor_real["tipo"],
        motor_real.get("servidor"),
        motor_real.get("puerto"),
        motor_real.get("base_datos"),
        motor_real.get("usuario"),
        motor_real.get("contrasena"),
        "clientes_destino",
    )
    assert columnas == ["nombre", "email", "importe"]
    por_email = {fila["email"]: fila for fila in leidas}
    assert len(por_email) == 4
    assert float(por_email["ana@example.com"]["importe"]) == 99.50
    assert float(por_email["carmen@example.com"]["importe"]) == 75.00
    assert por_email["dario@example.com"]["nombre"] == "Dario Sanz"


def test_contrasena_mala_no_aparece_en_el_error(motor_real):
    """Con contraseña mala, el error llano no contiene la contraseña."""
    if motor_real["tipo"] == "sqlite":
        pytest.skip("SQLite no pide contraseña.")
    with pytest.raises(ValueError) as excinfo:
        probar_conexion(
            motor_real["tipo"],
            motor_real.get("servidor"),
            motor_real.get("puerto"),
            motor_real.get("base_datos"),
            motor_real.get("usuario"),
            "secreto-malo-999",
        )
    assert "secreto-malo-999" not in str(excinfo.value)
    assert CONTRASENA not in str(excinfo.value)


def test_tabla_existente_creada_sin_citar(motor_real):
    """Leer y escribir en una tabla existente creada sin citar.

    Es el caso real de una tabla que ya estaba en la base (p. ej. la
    semilla del kit bd-pruebas): en Firebird/Oracle/Db2 se guarda en
    mayúsculas y se lista en minúsculas, y citar el nombre listado no
    la encontraba ni para leer ni para escribir (Firebird real,
    2026-12-11). El destino en mayúsculas también es la misma tabla.
    """
    if motor_real["tipo"] not in ("firebird", "oracle", "db2", "sqlserver"):
        pytest.skip("El citado sin caja solo afecta a Firebird/Oracle/Db2/SQL Server.")
    url = construir_url_bd(
        motor_real["tipo"],
        motor_real.get("servidor"),
        motor_real.get("puerto"),
        motor_real.get("base_datos"),
        motor_real.get("usuario"),
        motor_real.get("contrasena"),
    )
    motor = create_engine(url)
    try:
        with motor.begin() as conexion, contextlib.suppress(Exception):
            # Puede no existir aún.
            conexion.execute(text("DROP TABLE clientes_existente"))
        with motor.begin() as conexion:
            conexion.execute(
                text(
                    "CREATE TABLE clientes_existente "
                    "(nombre VARCHAR(100), email VARCHAR(100), importe VARCHAR(50))"
                )
            )
        with motor.begin() as conexion:
            conexion.execute(
                text(
                    "INSERT INTO clientes_existente (nombre, email, importe) "
                    "VALUES ('Ana Ruiz', 'ana@example.com', '120.50')"
                )
            )
    finally:
        motor.dispose()

    columnas, filas = leer_tabla_bd(
        motor_real["tipo"],
        motor_real.get("servidor"),
        motor_real.get("puerto"),
        motor_real.get("base_datos"),
        motor_real.get("usuario"),
        motor_real.get("contrasena"),
        "clientes_existente",
    )
    assert columnas == ["nombre", "email", "importe"]
    assert [fila["email"] for fila in filas] == ["ana@example.com"]

    resultado = escribir_tabla_bd(
        motor_real,
        "clientes_existente",
        COLUMNAS_SALIDA,
        [{"nombre": "Bruno Gil", "email": "bruno@example.com", "importe": "60.00"}],
        "insertar",
        [],
    )
    assert resultado == {"insertadas": 1, "actualizadas": 0}

    resultado = escribir_tabla_bd(
        motor_real,
        "CLIENTES_EXISTENTE",
        COLUMNAS_SALIDA,
        [{"nombre": "Ana Ruiz", "email": "ana@example.com", "importe": "99.50"}],
        "actualizar",
        ["email"],
    )
    assert resultado == {"insertadas": 0, "actualizadas": 1}

    _columnas, leidas = leer_tabla_bd(
        motor_real["tipo"],
        motor_real.get("servidor"),
        motor_real.get("puerto"),
        motor_real.get("base_datos"),
        motor_real.get("usuario"),
        motor_real.get("contrasena"),
        "clientes_existente",
    )
    por_email = {fila["email"]: fila for fila in leidas}
    assert len(por_email) == 2
    assert float(por_email["ana@example.com"]["importe"]) == 99.50
