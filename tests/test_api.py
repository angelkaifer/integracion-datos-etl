"""Pruebas del transporte HTTP: API FastAPI sobre el servicio real con SQLite."""

import pytest
from fastapi.testclient import TestClient

from etlmaster import __version__
from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.persistencia import crear_repositorio
from fabricas import ejecutar_api

CLIENTES = (
    "nombre,email,importe\n"
    "Lucía Fernández,lucia@example.com,120.50\n"
    "Marcos Ruiz,marcos@example.com,85\n"
    "Ana Torres,ana@example.com,45.99\n"
).encode()


@pytest.fixture()
def cliente(tmp_path):
    """Cliente HTTP con servicio real y base SQLite temporal.

    Args:
        tmp_path: carpeta temporal de pytest.

    Returns:
        TestClient listo para llamar a la API.
    """
    repo = crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db")
    return TestClient(crear_app(Servicio(repo)))


@pytest.fixture()
def proyecto(cliente):
    """Proyecto creado a través de la API.

    Args:
        cliente: cliente HTTP de la prueba.

    Returns:
        Dict del proyecto creado.
    """
    respuesta = cliente.post("/api/proyectos", json={"nombre": "Cierre mensual"})
    assert respuesta.status_code == 201
    return respuesta.json()


def _subir_clientes(cliente, proyecto_id):
    """Sube clientes.csv al proyecto y devuelve el detalle de la fuente."""
    respuesta = cliente.post(
        f"/api/proyectos/{proyecto_id}/fuentes",
        files={"archivo": ("clientes.csv", CLIENTES, "text/csv")},
    )
    assert respuesta.status_code == 201, respuesta.text
    return respuesta.json()


def _flujo_con_salida(cliente, proyecto_id):
    """Deja el flujo fuente → mayúsculas → salida guardado y devuelve los nodos."""
    flujo = cliente.get(f"/api/proyectos/{proyecto_id}/flujo").json()
    fuente = next(n for n in flujo["nodos"] if n["tipo"] == "fuente")
    accion = {
        "id": "nodo-mayusculas",
        "tipo": "accion",
        "accion": "mayusculas",
        "fuente_id": None,
        "nombre": "Pasar a mayúsculas",
        "parametros": {"columna": "nombre"},
        "x": 40.0,
        "y": 260.0,
    }
    salida = {
        "id": "nodo-salida",
        "tipo": "salida",
        "accion": None,
        "fuente_id": None,
        "nombre": "Clientes limpios",
        "parametros": {},
        "x": 40.0,
        "y": 460.0,
    }
    conexiones = [
        {
            "id": "c1",
            "origen_id": fuente["id"],
            "destino_id": accion["id"],
            "salida": "correcta",
            "puerto": 0,
        },
        {
            "id": "c2",
            "origen_id": accion["id"],
            "destino_id": salida["id"],
            "salida": "correcta",
            "puerto": 0,
        },
    ]
    respuesta = cliente.put(
        f"/api/proyectos/{proyecto_id}/flujo",
        json={"nodos": flujo["nodos"] + [accion, salida], "conexiones": conexiones},
    )
    assert respuesta.status_code == 200, respuesta.text
    assert respuesta.json()["ok"] is True
    return fuente, accion, salida


def test_salud_e_interfaz(cliente):
    """La salud responde ok y la raíz sirve la página única."""
    respuesta = cliente.get("/api/salud")
    assert respuesta.status_code == 200
    assert respuesta.json() == {"estado": "ok", "version": __version__}

    raiz = cliente.get("/")
    assert raiz.status_code == 200
    assert "ETLMaster" in raiz.text
    assert "1 · Proyectos" in raiz.text
    assert "2 · Llegada de datos" in raiz.text


def test_proyectos_crear_listar_y_borrar(cliente, proyecto):
    """Crear, listar con conteos, detallar y borrar un proyecto."""
    lista = cliente.get("/api/proyectos").json()
    assert len(lista) == 1
    assert lista[0]["id"] == proyecto["id"]
    assert lista[0]["nombre"] == "Cierre mensual"
    assert lista[0]["num_fuentes"] == 0

    detalle = cliente.get(f"/api/proyectos/{proyecto['id']}").json()
    assert detalle["avisos_total"] == 0
    assert detalle["fuentes"] == []

    borrado = cliente.delete(f"/api/proyectos/{proyecto['id']}")
    assert borrado.status_code == 200
    assert borrado.json()["eliminado_en"]
    assert cliente.get(f"/api/proyectos/{proyecto['id']}").status_code == 404
    assert cliente.get("/api/proyectos").json()[0]["eliminado_en"]


def test_proyecto_inexistente_es_404_llano(cliente):
    """Un proyecto que no existe devuelve 404 con texto llano."""
    respuesta = cliente.get("/api/proyectos/no-existe")
    assert respuesta.status_code == 404
    assert "no existe" in respuesta.json()["detail"]


def test_subir_fuente_en_bruto_y_ver_filas(cliente, proyecto):
    """Subir guarda tal cual, detecta tipos y las filas se pueden ver."""
    fuente = _subir_clientes(cliente, proyecto["id"])
    assert fuente["nombre"] == "clientes.csv"
    assert fuente["tipo_archivo"] == "csv"
    assert fuente["num_filas"] == 3
    assert [c["nombre"] for c in fuente["columnas"]] == ["nombre", "email", "importe"]
    assert len(fuente["cargas"]) == 1

    filas = cliente.get(
        f"/api/proyectos/{proyecto['id']}/fuentes/{fuente['id']}/filas",
        params={"limite": 2, "desde": 0},
    ).json()
    assert filas["total"] == 3
    assert filas["mostrando"] == 2
    assert filas["filas"][0]["nombre"] == "Lucía Fernández"

    detalle = cliente.get(f"/api/proyectos/{proyecto['id']}").json()
    assert detalle["fuentes"][0]["id"] == fuente["id"]


def test_subir_duplicado_y_corrupto_es_400(cliente, proyecto):
    """Duplicado por nombre y archivo ilegible devuelven 400 llano."""
    _subir_clientes(cliente, proyecto["id"])
    duplicado = cliente.post(
        f"/api/proyectos/{proyecto['id']}/fuentes",
        files={"archivo": ("clientes.csv", b"a,b\n1,2\n", "text/csv")},
    )
    assert duplicado.status_code == 400
    assert "Ya hay una fuente con ese nombre" in duplicado.json()["detail"]

    corrupto = cliente.post(
        f"/api/proyectos/{proyecto['id']}/fuentes",
        files={"archivo": ("roto.json", b"{esto no es json", "application/json")},
    )
    assert corrupto.status_code == 400
    assert corrupto.json()["detail"]


def test_limite_fuera_de_rango_es_422(cliente, proyecto):
    """El límite de filas se valida entre 1 y 1000000."""
    fuente = _subir_clientes(cliente, proyecto["id"])
    respuesta = cliente.get(
        f"/api/proyectos/{proyecto['id']}/fuentes/{fuente['id']}/filas",
        params={"limite": 0},
    )
    assert respuesta.status_code == 422


def test_recargar_fuente_historial(cliente, proyecto):
    """Recargar añade carga al historial; el idéntico también consta."""
    fuente = _subir_clientes(cliente, proyecto["id"])
    url = f"/api/proyectos/{proyecto['id']}/fuentes/{fuente['id']}/recargar"

    identico = cliente.post(url, files={"archivo": ("clientes.csv", CLIENTES, "text/csv")})
    assert identico.status_code == 200, identico.text
    assert "idéntico" in identico.json()["aviso_recarga"]

    nuevo = CLIENTES + b"Elena Sanz,elena@example.com,30\n"
    respuesta = cliente.post(url, files={"archivo": ("clientes.csv", nuevo, "text/csv")})
    assert respuesta.status_code == 200, respuesta.text
    detalle = respuesta.json()
    assert detalle["num_filas"] == 4
    assert len(detalle["cargas"]) == 3
    assert detalle["cargas"][0]["num_filas"] == 4


def test_menu_agrupado_en_orden(cliente):
    """El menú llega agrupado Limpiar, Unir tablas y Operaciones."""
    menu = cliente.get("/api/menu").json()
    assert [g["grupo"] for g in menu["grupos"]] == ["Limpiar", "Unir tablas", "Operaciones"]
    ids = [a["id"] for g in menu["grupos"] for a in g["acciones"]]
    for esperado in ("recortar_espacios", "unir_tablas", "mapear", "numerar_filas"):
        assert esperado in ids


def test_flujo_vista_previa_y_salida(cliente, proyecto):
    """Guardar flujo, ver la previa del nodo y consultar la salida."""
    _subir_clientes(cliente, proyecto["id"])
    _fuente, accion, _salida = _flujo_con_salida(cliente, proyecto["id"])
    ejecutar_api(cliente, proyecto["id"])

    flujo = cliente.get(f"/api/proyectos/{proyecto['id']}/flujo").json()
    assert len(flujo["nodos"]) == 3
    assert len(flujo["conexiones"]) == 2

    vista = cliente.get(f"/api/proyectos/{proyecto['id']}/nodos/{accion['id']}/vista-previa").json()
    assert vista["total"] == 3
    assert vista["mostrando"] == 3
    assert vista["filas"][0]["nombre"] == "LUCÍA FERNÁNDEZ"
    assert vista["total_filas_error"] == 0
    assert "avisos" in vista and "descartadas" in vista

    salidas = cliente.get(f"/api/proyectos/{proyecto['id']}/salidas").json()
    assert len(salidas) == 1
    assert salidas[0]["nombre"] == "Clientes limpios"
    assert salidas[0]["num_filas"] == 3
    assert [c["nombre"] for c in salidas[0]["esquema"]] == ["nombre", "email", "importe"]

    resultado = cliente.get(
        f"/api/proyectos/{proyecto['id']}/salidas/{salidas[0]['id']}",
        params={"buscar": "marcos"},
    ).json()
    assert resultado["total"] == 1
    assert resultado["filas"][0]["email"] == "marcos@example.com"


def test_flujo_invalido_es_422(cliente, proyecto):
    """Un ciclo en el flujo se rechaza con 422 y motivo llano."""
    _subir_clientes(cliente, proyecto["id"])
    flujo = cliente.get(f"/api/proyectos/{proyecto['id']}/flujo").json()
    fuente = flujo["nodos"][0]
    accion = {
        "id": "nodo-a",
        "tipo": "accion",
        "accion": "mayusculas",
        "fuente_id": None,
        "nombre": "Mayúsculas",
        "parametros": {"columna": "nombre"},
        "x": 0.0,
        "y": 200.0,
    }
    conexiones = [
        {
            "id": "c1",
            "origen_id": fuente["id"],
            "destino_id": "nodo-a",
            "salida": "correcta",
            "puerto": 0,
        },
        {
            "id": "c2",
            "origen_id": "nodo-a",
            "destino_id": "nodo-a",
            "salida": "correcta",
            "puerto": 0,
        },
    ]
    respuesta = cliente.put(
        f"/api/proyectos/{proyecto['id']}/flujo",
        json={"nodos": flujo["nodos"] + [accion], "conexiones": conexiones},
    )
    assert respuesta.status_code == 422
    assert respuesta.json()["detail"]


def test_descargar_salida_formatos(cliente, proyecto):
    """La salida se descarga en CSV, XLSX y JSON con nombre adjunto."""
    _subir_clientes(cliente, proyecto["id"])
    _flujo_con_salida(cliente, proyecto["id"])
    ejecutar_api(cliente, proyecto["id"])
    salida = cliente.get(f"/api/proyectos/{proyecto['id']}/salidas").json()[0]

    for formato in ("csv", "xlsx", "json"):
        respuesta = cliente.get(
            f"/api/proyectos/{proyecto['id']}/salidas/{salida['id']}/descargar",
            params={"formato": formato},
        )
        assert respuesta.status_code == 200
        assert "attachment" in respuesta.headers["content-disposition"]
        assert "filename*=UTF-8''" in respuesta.headers["content-disposition"]
        assert respuesta.content

    invalido = cliente.get(
        f"/api/proyectos/{proyecto['id']}/salidas/{salida['id']}/descargar",
        params={"formato": "pdf"},
    )
    assert invalido.status_code == 422


def test_dashboard_e_informes(cliente, proyecto):
    """Dashboard con elementos, crear informe, exportar copia y borrarlo."""
    _subir_clientes(cliente, proyecto["id"])
    _flujo_con_salida(cliente, proyecto["id"])
    ejecutar_api(cliente, proyecto["id"])
    salida = cliente.get(f"/api/proyectos/{proyecto['id']}/salidas").json()[0]

    dashboard = cliente.get(f"/api/proyectos/{proyecto['id']}/dashboard").json()
    assert "calidad_proyecto" not in dashboard
    calidad = cliente.get(f"/api/proyectos/{proyecto['id']}/dashboard/calidad").json()
    assert calidad["calidad_proyecto"]["elementos"]
    assert "paneles" not in calidad and "informes" not in calidad
    assert dashboard["informes"] == []
    assert dashboard["salidas"][0]["id"] == salida["id"]

    creado = cliente.post(
        f"/api/proyectos/{proyecto['id']}/informes",
        json={
            "nombre": "Filas por email",
            "salida_id": salida["id"],
            "agrupar": ["email"],
            "medida": "contar",
            "campo_medida": None,
        },
    )
    assert creado.status_code == 201, creado.text
    informe = creado.json()

    dashboard = cliente.get(f"/api/proyectos/{proyecto['id']}/dashboard").json()
    assert len(dashboard["informes"]) == 1
    tabla = dashboard["informes"][0]["tabla"]
    assert len(tabla["filas"]) == 3

    copia = cliente.post(
        f"/api/proyectos/{proyecto['id']}/informes/{informe['id']}/exportar-copia",
        json={"formato": "csv"},
    )
    assert copia.status_code == 200
    assert "attachment" in copia.headers["content-disposition"]

    dashboard = cliente.get(f"/api/proyectos/{proyecto['id']}/dashboard").json()
    assert len(dashboard["informes"][0]["copias"]) == 1
    assert dashboard["informes"][0]["copias"][0]["formato"] == "csv"

    assert (
        cliente.delete(f"/api/proyectos/{proyecto['id']}/informes/{informe['id']}").status_code
        == 204
    )


def test_borrar_fuente_quita_su_nodo(cliente, proyecto):
    """Borrar la fuente la quita del proyecto y del lienzo."""
    fuente = _subir_clientes(cliente, proyecto["id"])
    respuesta = cliente.delete(f"/api/proyectos/{proyecto['id']}/fuentes/{fuente['id']}")
    assert respuesta.status_code == 204
    detalle = cliente.get(f"/api/proyectos/{proyecto['id']}").json()
    assert detalle["fuentes"] == []
    flujo = cliente.get(f"/api/proyectos/{proyecto['id']}/flujo").json()
    assert flujo["nodos"] == []


def test_configuracion(cliente):
    """La configuración enseña versión y retención de cargas vigente."""
    respuesta = cliente.get("/api/configuracion")
    assert respuesta.status_code == 200
    datos = respuesta.json()
    assert datos["version"] == __version__
    assert datos["retencion_cargas"] == 0
