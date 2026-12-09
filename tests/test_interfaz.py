"""Pruebas de la API genérica y de la interfaz web.

La interfaz se sirve en GET /; todo el flujo (crear proyecto, subir
archivo, mapear, ejecutar, informes) se prueba con TestClient contra
una base SQLite temporal. Sin red.
"""

from __future__ import annotations

import io
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook

from integracion_etl.api import app


@pytest.fixture
def cliente(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("ETL_DATABASE_URL", f"sqlite:///{tmp_path}/interfaz.db")
    return TestClient(app)


def _proyecto_ejemplo(cliente: TestClient) -> dict:
    proyectos = cliente.get("/api/proyectos").json()
    assert len(proyectos) == 1
    return proyectos[0]


def test_raiz_sirve_la_interfaz_html(cliente: TestClient) -> None:
    respuesta = cliente.get("/")
    assert respuesta.status_code == 200
    assert "text/html" in respuesta.headers["content-type"]
    # Rediseño 0.2.0: misma identidad de sala de control, flujo genérico.
    assert "Centro de control" in respuesta.text
    assert "Cómo fluyen los datos" in respuesta.text
    assert "Un conflicto no es un error tuyo" in respuesta.text
    assert "Proyectos" in respuesta.text
    assert "Constructor de informes" in respuesta.text or "Informes" in respuesta.text


def test_ejemplo_precargado_y_sincronizar_desde_la_api(cliente: TestClient) -> None:
    proyecto = _proyecto_ejemplo(cliente)
    assert proyecto["nombre"].startswith("Clientes y pedidos")
    assert [t["nombre"] for t in proyecto["tablas"]] == ["clientes", "pedidos"]
    respuesta = cliente.post("/sincronizar")
    assert respuesta.status_code == 200
    resultados = respuesta.json()
    assert [r["fuente"] for r in resultados] == [
        "CSV de clientes",
        "JSON de pedidos",
        "API simulada",
    ]
    assert [r["insertados"] for r in resultados] == [4, 5, 3]
    estado = cliente.get(f"/api/proyectos/{proyecto['id']}/estado").json()
    assert [t["registros"] for t in estado["tablas"]] == [6, 6]
    assert estado["ejecuciones"] == 3
    assert estado["conflictos"] == 1
    assert estado["errores"] == 2
    segunda = cliente.post(f"/api/proyectos/{proyecto['id']}/ejecutar").json()
    assert sum(r["insertados"] for r in segunda) == 0


def test_informes_guardados_del_ejemplo(cliente: TestClient) -> None:
    proyecto = _proyecto_ejemplo(cliente)
    cliente.post("/sincronizar")
    informes = cliente.get(f"/api/proyectos/{proyecto['id']}/informes").json()
    assert [i["nombre"] for i in informes] == ["Ventas por mes y canal", "Clientes nuevos por mes"]
    ventas = cliente.post(
        f"/api/proyectos/{proyecto['id']}/informes/{informes[0]['id']}/ejecutar"
    ).json()
    assert len(ventas["filas"]) == 6
    total = sum(float(f["suma"]) for f in ventas["filas"])
    assert total == pytest.approx(621.39)
    csv = cliente.get(f"/api/proyectos/{proyecto['id']}/informes/{informes[0]['id']}/exportar.csv")
    assert csv.status_code == 200
    assert "fecha,canal,suma" in csv.text.splitlines()[0]


def test_crear_proyecto_subir_mapear_y_ejecutar(cliente: TestClient) -> None:
    proyecto = cliente.post(
        "/api/proyectos",
        json={
            "nombre": "Inventario de tiendas",
            "descripcion": "Prueba desde la API",
            "tablas": [
                {
                    "nombre": "productos",
                    "campos": [
                        {"nombre": "tienda", "tipo": "texto", "obligatorio": True},
                        {"nombre": "codigo", "tipo": "texto", "obligatorio": True},
                        {"nombre": "precio", "tipo": "numero", "obligatorio": True, "minimo": "0"},
                    ],
                    "clave": ["tienda", "codigo"],
                    "regla_fusion": "rellenar_huecos",
                }
            ],
        },
    ).json()
    assert proyecto["id"] == 2
    tabla_id = proyecto["tablas"][0]["id"]
    # Subir un CSV con una columna que no se mapea (se ignora con aviso).
    respuesta = cliente.post(
        f"/api/proyectos/{proyecto['id']}/fuentes",
        files={
            "archivo": (
                "productos.csv",
                b"tienda,codigo,precio,nota\nSevilla,A1,10.50,oferta\n",
                "text/csv",
            )
        },
    )
    assert respuesta.status_code == 201
    fuente = respuesta.json()
    assert fuente["columnas"] == ["tienda", "codigo", "precio", "nota"]
    assert fuente["vista_previa"][0]["tienda"] == "Sevilla"
    rutas = cliente.put(
        f"/api/proyectos/{proyecto['id']}/fuentes/{fuente['id']}/rutas",
        json=[
            {
                "tabla_id": tabla_id,
                "mapeo": {"tienda": "tienda", "codigo": "codigo", "precio": "precio"},
            }
        ],
    )
    assert rutas.status_code == 200
    ejecucion = cliente.post(f"/api/proyectos/{proyecto['id']}/ejecutar").json()
    assert ejecucion[0]["insertados"] == 1
    assert ejecucion[0]["columnas_ignoradas"] == ["nota"]
    registros = cliente.get(f"/api/proyectos/{proyecto['id']}/tablas/{tabla_id}/registros").json()
    assert len(registros) == 1
    assert registros[0]["precio"] == "10.5"
    csv = cliente.get(f"/api/proyectos/{proyecto['id']}/tablas/{tabla_id}/exportar.csv")
    assert csv.status_code == 200
    assert csv.text.splitlines()[0] == "tienda,codigo,precio"


def test_subir_excel_y_mapearlo(cliente: TestClient) -> None:
    proyecto = cliente.post(
        "/api/proyectos",
        json={
            "nombre": "Excel",
            "tablas": [
                {
                    "nombre": "articulos",
                    "campos": [
                        {"nombre": "codigo", "tipo": "texto", "obligatorio": True},
                        {"nombre": "precio", "tipo": "numero"},
                    ],
                    "clave": ["codigo"],
                }
            ],
        },
    ).json()
    tabla_id = proyecto["tablas"][0]["id"]
    libro = Workbook()
    hoja = libro.active
    hoja.append(["codigo", "precio"])
    hoja.append(["X1", 7.25])
    buffer = io.BytesIO()
    libro.save(buffer)
    fuente = cliente.post(
        f"/api/proyectos/{proyecto['id']}/fuentes",
        files={
            "archivo": (
                "articulos.xlsx",
                buffer.getvalue(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    ).json()
    assert fuente["formato"] == "excel"
    cliente.put(
        f"/api/proyectos/{proyecto['id']}/fuentes/{fuente['id']}/rutas",
        json=[{"tabla_id": tabla_id, "mapeo": {"codigo": "codigo", "precio": "precio"}}],
    )
    ejecucion = cliente.post(f"/api/proyectos/{proyecto['id']}/ejecutar").json()
    assert ejecucion[0]["insertados"] == 1
    registros = cliente.get(f"/api/proyectos/{proyecto['id']}/tablas/{tabla_id}/registros").json()
    assert registros[0]["precio"] == "7.25"


def test_constructor_de_informes_adhoc_y_guardado(cliente: TestClient) -> None:
    proyecto = _proyecto_ejemplo(cliente)
    cliente.post("/sincronizar")
    pedidos_id = [t for t in proyecto["tablas"] if t["nombre"] == "pedidos"][0]["id"]
    definicion = {
        "tabla_id": pedidos_id,
        "agrupar_por": ["canal"],
        "medida": "suma",
        "campo_medida": "importe",
    }
    adhoc = cliente.post(
        f"/api/proyectos/{proyecto['id']}/informes/ejecutar", json=definicion
    ).json()
    assert adhoc["columnas"] == ["canal", "suma"]
    por_canal = {f["canal"]: f["suma"] for f in adhoc["filas"]}
    assert por_canal["web"] == "266.39"
    guardado = cliente.post(
        f"/api/proyectos/{proyecto['id']}/informes",
        json={"nombre": "Ventas por canal", **definicion},
    ).json()
    assert guardado["id"] > 2
    assert len(cliente.get(f"/api/proyectos/{proyecto['id']}/informes").json()) == 3
    borrado = cliente.delete(f"/api/proyectos/{proyecto['id']}/informes/{guardado['id']}")
    assert borrado.status_code == 200
    assert len(cliente.get(f"/api/proyectos/{proyecto['id']}/informes").json()) == 2


def test_errores_de_validacion(cliente: TestClient) -> None:
    # Tabla sin clave.
    assert (
        cliente.post(
            "/api/proyectos",
            json={
                "nombre": "Mal",
                "tablas": [{"nombre": "t", "campos": [{"nombre": "a"}], "clave": []}],
            },
        ).status_code
        == 400
    )
    # Archivo con formato no admitido.
    proyecto = _proyecto_ejemplo(cliente)
    respuesta = cliente.post(
        f"/api/proyectos/{proyecto['id']}/fuentes",
        files={"archivo": ("datos.xml", b"<a/>", "text/xml")},
    )
    assert respuesta.status_code == 400
    # Proyecto desconocido.
    assert cliente.get("/api/proyectos/999/estado").status_code == 404
    assert cliente.post("/api/proyectos/999/ejecutar").status_code == 404
