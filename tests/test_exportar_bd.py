"""Pruebas de la salida completa: 6 formatos y exportación a base de datos.

La escritura se prueba contra SQLite real en carpeta temporal (crear,
insertar, actualizar por clave simple y compuesta, errores llanos y
atomicidad) y el flujo entero por la API: descargar los 6 formatos con
nombre con acentos, probar conexión, insertar, cambiar los datos y
actualizar por clave con conteos exactos.
"""

import re
import sqlite3
import sys

import pytest
from fastapi.testclient import TestClient

from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.bases_datos import escribir_tabla_bd, probar_conexion
from etlmaster.persistencia import crear_repositorio
from fabricas import ejecutar_api

COLUMNAS = [
    {"nombre": "email", "tipo": "email"},
    {"nombre": "canal", "tipo": "texto"},
    {"nombre": "importe", "tipo": "numero"},
    {"nombre": "codigo", "tipo": "texto"},
    {"nombre": "activo", "tipo": "si_no"},
    {"nombre": "alta", "tipo": "fecha"},
]

FILAS = [
    {
        "email": "lucia@example.com",
        "canal": "web",
        "importe": "20.00",
        "codigo": "20.00",
        "activo": "sí",
        "alta": "2026-01-02",
    },
    {
        "email": "lucia@example.com",
        "canal": "tienda",
        "importe": "45,99",
        "codigo": "007",
        "activo": False,
        "alta": None,
    },
    {
        "email": "marcos@example.com",
        "canal": "web",
        "importe": 85,
        "codigo": "A-1",
        "activo": True,
        "alta": "2026-02-03",
    },
]


@pytest.fixture()
def destino(tmp_path):
    """Conexión SQLite de destino en carpeta temporal.

    Args:
        tmp_path: carpeta temporal de pytest.

    Returns:
        Dict de conexión listo para escribir_tabla_bd.
    """
    return {"tipo": "sqlite", "base_datos": str(tmp_path / "destino.db")}


def _leer(destino, sql):
    """Lee filas del SQLite de destino con una consulta de comprobación."""
    with sqlite3.connect(destino["base_datos"]) as conexion:
        return conexion.execute(sql).fetchall()


def test_crear_tabla_nueva_insertando_con_tipos_fieles(destino):
    """Tabla nueva: tipos del esquema, texto tal cual y conteo exacto."""
    resultado = escribir_tabla_bd(destino, "clientes", COLUMNAS, FILAS, "insertar", [])
    assert resultado == {"insertadas": 3, "actualizadas": 0}
    assert probar_conexion("sqlite", base_datos=destino["base_datos"]) == ["clientes"]
    filas = _leer(
        destino,
        "SELECT email, canal, importe, typeof(importe), codigo, typeof(codigo), "
        "activo, alta FROM clientes ORDER BY canal, email",
    )
    # «20.00» en columna numero se escribe como número; en texto, tal cual.
    assert filas[0] == (
        "lucia@example.com",
        "tienda",
        45.99,
        "real",
        "007",
        "text",
        0,
        None,
    )
    assert filas[1][:6] == ("lucia@example.com", "web", 20, "integer", "20.00", "text")
    assert filas[1][6:] == (1, "2026-01-02")
    assert filas[2][2] == 85


def test_insertar_en_tabla_existente_anade_filas(destino):
    """Insertar sobre una tabla que ya existe añade sin tocar lo guardado."""
    escribir_tabla_bd(destino, "clientes", COLUMNAS, FILAS[:1], "insertar", [])
    resultado = escribir_tabla_bd(destino, "clientes", COLUMNAS, FILAS, "insertar", [])
    assert resultado == {"insertadas": 3, "actualizadas": 0}
    assert _leer(destino, "SELECT COUNT(*) FROM clientes") == [(4,)]


def test_actualizar_por_clave_simple_mezcla_existentes_y_nuevas(destino):
    """Actualizar por email: las que existen se actualizan, la nueva entra."""
    escribir_tabla_bd(destino, "clientes", COLUMNAS, [FILAS[0], FILAS[2]], "insertar", [])
    cambios = [
        dict(FILAS[0], importe="99.50"),
        dict(FILAS[2], importe="1"),
        dict(FILAS[2], email="ana@example.com", importe="7.25"),
    ]
    resultado = escribir_tabla_bd(destino, "clientes", COLUMNAS, cambios, "actualizar", ["email"])
    assert resultado == {"insertadas": 1, "actualizadas": 2}
    importes = dict(_leer(destino, "SELECT email, importe FROM clientes WHERE canal = 'web'"))
    assert importes == {
        "lucia@example.com": 99.5,
        "marcos@example.com": 1,
        "ana@example.com": 7.25,
    }


def test_actualizar_por_clave_compuesta(destino):
    """Clave email+canal: solo se toca la combinación exacta."""
    escribir_tabla_bd(destino, "clientes", COLUMNAS, FILAS, "insertar", [])
    cambios = [
        dict(FILAS[0], importe="30"),  # lucia+web existe
        dict(FILAS[1], importe="31"),  # lucia+tienda existe
        dict(FILAS[2], canal="tienda", importe="32"),  # marcos+tienda es nueva
    ]
    resultado = escribir_tabla_bd(
        destino, "clientes", COLUMNAS, cambios, "actualizar", ["email", "canal"]
    )
    assert resultado == {"insertadas": 1, "actualizadas": 2}
    filas = _leer(destino, "SELECT email, canal, importe FROM clientes ORDER BY email, canal")
    assert filas == [
        ("lucia@example.com", "tienda", 31),
        ("lucia@example.com", "web", 30),
        ("marcos@example.com", "tienda", 32),
        ("marcos@example.com", "web", 85),
    ]


def test_columna_ausente_en_destino_error_llano_sin_escribir(destino):
    """Si a la tabla existente le falta una columna, lo dice y no escribe."""
    with sqlite3.connect(destino["base_datos"]) as conexion:
        conexion.execute("CREATE TABLE clientes (email TEXT, canal TEXT)")
        conexion.execute("INSERT INTO clientes VALUES ('a@example.com', 'web')")
    with pytest.raises(ValueError, match="no tiene la columna «importe»"):
        escribir_tabla_bd(destino, "clientes", COLUMNAS, FILAS, "insertar", [])
    assert _leer(destino, "SELECT COUNT(*) FROM clientes") == [(1,)]


def test_modo_clave_y_nombre_de_tabla_invalidos(destino):
    """Modo, clave y nombre de tabla nueva se validan en lenguaje llano."""
    with pytest.raises(ValueError, match="insertar las filas o actualizar"):
        escribir_tabla_bd(destino, "clientes", COLUMNAS, FILAS, "borrar", [])
    with pytest.raises(ValueError, match="elige al menos una columna como clave"):
        escribir_tabla_bd(destino, "clientes", COLUMNAS, FILAS, "actualizar", [])
    with pytest.raises(ValueError, match="La clave «telefono» no está en la salida"):
        escribir_tabla_bd(destino, "clientes", COLUMNAS, FILAS, "actualizar", ["telefono"])
    with pytest.raises(ValueError, match="no vale para una tabla nueva"):
        escribir_tabla_bd(destino, "clientes; DROP TABLE clientes", COLUMNAS, FILAS, "insertar", [])
    assert probar_conexion("sqlite", base_datos=destino["base_datos"]) == []


def test_valor_que_no_encaja_no_escribe_nada(destino):
    """Un «NO ES UN NÚMERO» en columna numero falla antes de conectar."""
    filas = [dict(FILAS[0], importe="NO ES UN NÚMERO")]
    with pytest.raises(ValueError, match="columna «importe» no encaja"):
        escribir_tabla_bd(destino, "clientes", COLUMNAS, filas, "insertar", [])
    # Leer no crea el archivo destino (F7 G4): probar en solo
    # lectura sobre un archivo que no existe falla en llano.
    with pytest.raises(ValueError, match="No se ha podido abrir el archivo SQLite"):
        probar_conexion("sqlite", base_datos=destino["base_datos"])


def test_lote_atomico_si_la_base_rechaza_una_fila(destino):
    """Con UNIQUE en destino, un repetido deshace todo el lote."""
    with sqlite3.connect(destino["base_datos"]) as conexion:
        conexion.execute(
            "CREATE TABLE clientes (email TEXT UNIQUE, canal TEXT, importe NUMERIC, "
            "codigo TEXT, activo BOOLEAN, alta DATE)"
        )
        conexion.execute(
            "INSERT INTO clientes VALUES ('lucia@example.com', 'web', 1, 'x', 1, NULL)"
        )
    lote = [dict(FILAS[2]), dict(FILAS[0])]  # marcos entra, lucia repite
    with pytest.raises(ValueError, match="no admite repetidos"):
        escribir_tabla_bd(destino, "clientes", COLUMNAS, lote, "insertar", [])
    assert _leer(destino, "SELECT email FROM clientes") == [("lucia@example.com",)]


def test_la_contrasena_no_sale_en_los_errores(tmp_path):
    """Ni siquiera en el error de una ruta imposible aparece la contraseña."""
    datos = {
        "tipo": "sqlite",
        "base_datos": str(tmp_path / "no-existe" / "destino.db"),
        "usuario": "angel",
        "contrasena": "secreto-que-no-debe-salir",
    }
    with pytest.raises(ValueError) as error:
        escribir_tabla_bd(datos, "clientes", COLUMNAS, FILAS, "insertar", [])
    assert "secreto-que-no-debe-salir" not in str(error.value)


@pytest.mark.skipif(sys.platform == "win32", reason="Access sí funciona en Windows")
def test_access_fuera_de_windows_error_llano(tmp_path):
    """Access fuera de Windows se explica antes de intentar conectar."""
    datos = {"tipo": "access", "base_datos": str(tmp_path / "datos.accdb")}
    with pytest.raises(ValueError, match="solo se pueden abrir en"):
        escribir_tabla_bd(datos, "clientes", COLUMNAS, FILAS, "insertar", [])


# -- Flujo completo por la API ---------------------------------------------

CLIENTES = (
    "nombre,email,importe\n"
    "Lucía Fernández,lucia@example.com,120.50\n"
    "Marcos Ruiz,marcos@example.com,85\n"
    "Ana Torres,ana@example.com,45.99\n"
).encode()

CLIENTES_NUEVOS = (
    "nombre,email,importe\n"
    "Lucía Fernández,lucia@example.com,200\n"
    "Marcos Ruiz,marcos@example.com,85\n"
    "Ana Torres,ana@example.com,45.99\n"
    "Pedro Gil,pedro@example.com,10\n"
).encode()


@pytest.fixture()
def cliente(tmp_path):
    """Cliente HTTP con servicio real y base SQLite temporal."""
    repo = crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db")
    return TestClient(crear_app(Servicio(repo)))


def _proyecto_con_salida(cliente, nombre_salida="Clientes áéí ñ"):
    """Proyecto con clientes.csv y salida directa; devuelve ids y fuente."""
    proyecto = cliente.post("/api/proyectos", json={"nombre": "Cierre mensual"}).json()
    fuente = cliente.post(
        f"/api/proyectos/{proyecto['id']}/fuentes",
        files={"archivo": ("clientes.csv", CLIENTES, "text/csv")},
    ).json()
    flujo = cliente.get(f"/api/proyectos/{proyecto['id']}/flujo").json()
    nodo_fuente = next(n for n in flujo["nodos"] if n["tipo"] == "fuente")
    salida = {
        "id": "nodo-salida",
        "tipo": "salida",
        "accion": None,
        "fuente_id": None,
        "nombre": nombre_salida,
        "parametros": {},
        "x": 40.0,
        "y": 460.0,
    }
    conexion = {
        "id": "c1",
        "origen_id": nodo_fuente["id"],
        "destino_id": "nodo-salida",
        "salida": "correcta",
        "puerto": 0,
    }
    respuesta = cliente.put(
        f"/api/proyectos/{proyecto['id']}/flujo",
        json={"nodos": flujo["nodos"] + [salida], "conexiones": [conexion]},
    )
    assert respuesta.status_code == 200, respuesta.text
    ejecutar_api(cliente, proyecto["id"])
    salida_guardada = cliente.get(f"/api/proyectos/{proyecto['id']}/salidas").json()[0]
    return proyecto, fuente, salida_guardada


def test_descargar_los_seis_formatos_con_acentos(cliente):
    """Los 6 formatos descargan con MIME y nombre RFC 5987 con acentos."""
    proyecto, _fuente, salida = _proyecto_con_salida(cliente)
    mimes = {
        "csv": "text/csv",
        "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "ods": "application/vnd.oasis.opendocument.spreadsheet",
        "json": "application/json",
        "xml": "application/xml",
        "tsv": "text/tab-separated-values",
    }
    for formato, mime in mimes.items():
        respuesta = cliente.get(
            f"/api/proyectos/{proyecto['id']}/salidas/{salida['id']}/descargar",
            params={"formato": formato},
        )
        assert respuesta.status_code == 200, (formato, respuesta.text)
        assert respuesta.headers["content-type"].startswith(mime), formato
        disposicion = respuesta.headers["content-disposition"]
        assert re.search(
            rf'filename="Clientes_aei_n_\d{{4}}-\d{{2}}-\d{{2}}\.{formato}"',
            disposicion,
        ), disposicion
        assert "filename*=UTF-8''Clientes%20%C3%A1%C3%A9%C3%AD%20%C3%B1" in disposicion
        assert respuesta.content
    csv = cliente.get(
        f"/api/proyectos/{proyecto['id']}/salidas/{salida['id']}/descargar",
        params={"formato": "csv"},
    )
    assert "Lucía Fernández" in csv.text
    malo = cliente.get(
        f"/api/proyectos/{proyecto['id']}/salidas/{salida['id']}/descargar",
        params={"formato": "pdf"},
    )
    assert malo.status_code == 422


def test_exportar_bd_por_api_insertar_y_actualizar(cliente, tmp_path):
    """Probar, insertar, cambiar datos, actualizar por clave y conteos."""
    proyecto, fuente, salida = _proyecto_con_salida(cliente)
    ruta_destino = str(tmp_path / "destino.db")
    conexion = {"tipo": "sqlite", "base_datos": ruta_destino}
    base = f"/api/proyectos/{proyecto['id']}/salidas/{salida['id']}/exportar-bd"

    prueba = cliente.post(f"{base}/probar", json=conexion)
    assert prueba.status_code == 200, prueba.text
    assert prueba.json()["ok"] is True
    assert prueba.json()["tablas"] == []

    insertar = cliente.post(
        base,
        json={**conexion, "tabla_destino": "clientes_exportados", "modo": "insertar", "clave": [], "confirmado": True},
    )
    assert insertar.status_code == 200, insertar.text
    assert insertar.json() == {
        "insertadas": 3,
        "actualizadas": 0,
        "tabla": "clientes_exportados",
        "mensaje": "Insertadas 3 filas, actualizadas 0 en «clientes_exportados».",
        "rechazadas": 0,
    }
    with sqlite3.connect(ruta_destino) as bd:
        filas = bd.execute(
            "SELECT nombre, email, importe FROM clientes_exportados ORDER BY email"
        ).fetchall()
    assert filas == [
        ("Ana Torres", "ana@example.com", 45.99),
        ("Lucía Fernández", "lucia@example.com", 120.5),
        ("Marcos Ruiz", "marcos@example.com", 85),
    ]

    # Cambian los datos: Lucía pasa a 200 y entra Pedro.
    recarga = cliente.post(
        f"/api/proyectos/{proyecto['id']}/fuentes/{fuente['id']}/recargar",
        files={"archivo": ("clientes.csv", CLIENTES_NUEVOS, "text/csv")},
    )
    assert recarga.status_code == 200, recarga.text
    # Recargar marca cambios sin ejecutar: guardar en BD se bloquea hasta
    # ejecutar, nunca entra el resultado anterior como si fuera nuevo.
    bloqueado = cliente.post(
        base,
        json={
            **conexion,
            "tabla_destino": "clientes_exportados",
            "modo": "actualizar",
            "clave": ["email"],
            "confirmado": True,
        },
    )
    assert bloqueado.status_code == 400
    assert "cambios sin ejecutar" in bloqueado.json()["detail"]
    ejecutar_api(cliente, proyecto["id"])
    actualizar = cliente.post(
        base,
        json={
            **conexion,
            "tabla_destino": "clientes_exportados",
            "modo": "actualizar",
            "clave": ["email"],
            "confirmado": True,
        },
    )
    assert actualizar.status_code == 200, actualizar.text
    assert actualizar.json()["insertadas"] == 1
    assert actualizar.json()["actualizadas"] == 3
    assert actualizar.json()["mensaje"] == (
        "Insertada 1 fila, actualizadas 3 en «clientes_exportados»."
    )
    with sqlite3.connect(ruta_destino) as bd:
        importes = dict(bd.execute("SELECT email, importe FROM clientes_exportados"))
    assert importes == {
        "ana@example.com": 45.99,
        "lucia@example.com": 200,
        "marcos@example.com": 85,
        "pedro@example.com": 10,
    }

    # Errores llanos: modo malo, clave vacía y salida inexistente.
    modo_malo = cliente.post(
        base, json={**conexion, "tabla_destino": "x", "modo": "borrar", "clave": [], "confirmado": True}
    )
    assert modo_malo.status_code == 400
    assert "insertar" in modo_malo.json()["detail"]
    sin_clave = cliente.post(
        base,
        json={
            **conexion,
            "tabla_destino": "clientes_exportados",
            "modo": "actualizar",
            "clave": [],
            "confirmado": True,
        },
    )
    assert sin_clave.status_code == 400
    assert "clave" in sin_clave.json()["detail"]
    clave_fuera = cliente.post(
        base,
        json={
            **conexion,
            "tabla_destino": "clientes_exportados",
            "modo": "actualizar",
            "clave": ["telefono"],
            "confirmado": True,
        },
    )
    assert clave_fuera.status_code == 400
    assert "telefono" in clave_fuera.json()["detail"]
    inexistente = cliente.post(
        f"/api/proyectos/{proyecto['id']}/salidas/no-existe/exportar-bd/probar", json=conexion
    )
    assert inexistente.status_code == 404
    assert "no existe" in inexistente.json()["detail"]


def test_mensaje_singular_y_plural_en_el_servicio(tmp_path):
    """Una fila: «Insertada 1 fila» y «actualizada 1», sin plurales falsos."""
    repo = crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db")
    servicio = Servicio(repo)
    proyecto = servicio.crear_proyecto("Una fila")
    servicio.subir_fuente(proyecto["id"], "uno.csv", b"email,importe\nana@example.com,10\n")
    flujo = servicio.obtener_flujo(proyecto["id"])
    nodo_fuente = next(n for n in flujo["nodos"] if n["tipo"] == "fuente")
    servicio.guardar_flujo(
        proyecto["id"],
        flujo["nodos"]
        + [
            {
                "id": "nodo-salida",
                "tipo": "salida",
                "accion": None,
                "fuente_id": None,
                "nombre": "Uno",
                "parametros": {},
                "x": 0.0,
                "y": 0.0,
            }
        ],
        [
            {
                "id": "c1",
                "origen_id": nodo_fuente["id"],
                "destino_id": "nodo-salida",
                "salida": "correcta",
                "puerto": 0,
            }
        ],
    )
    servicio.ejecutar_transformacion(proyecto["id"])
    salida = servicio.listar_salidas(proyecto["id"])[0]
    conexion = {"tipo": "sqlite", "base_datos": str(tmp_path / "destino.db")}
    insertar = servicio.exportar_salida_bd(
        proyecto["id"],
        salida["id"],
        {**conexion, "tabla_destino": "uno", "modo": "insertar", "clave": [], "confirmado": True},
    )
    assert insertar["mensaje"] == "Insertada 1 fila, actualizadas 0 en «uno»."
    actualizar = servicio.exportar_salida_bd(
        proyecto["id"],
        salida["id"],
        {**conexion, "tabla_destino": "uno", "modo": "actualizar", "clave": ["email"], "confirmado": True},
    )
    assert actualizar["mensaje"] == "Insertadas 0 filas, actualizada 1 en «uno»."
    prueba = servicio.probar_exportacion_bd(proyecto["id"], salida["id"], conexion)
    assert prueba["ok"] is True
    assert prueba["tablas"] == ["uno"]
