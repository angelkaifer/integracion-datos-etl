"""Pruebas de la interfaz web y de los endpoints nuevos de la API.

La interfaz se sirve en GET /; POST /sincronizar reutiliza el mismo
Sincronizador que la CLI, y la exportación CSV reutiliza
exportar_hoja_csv. Sin red: todo contra una base SQLite temporal.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from integracion_etl.api import app


@pytest.fixture
def cliente(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("ETL_DATABASE_URL", f"sqlite:///{tmp_path}/interfaz.db")
    return TestClient(app)


def test_raiz_sirve_la_interfaz_html(cliente: TestClient) -> None:
    respuesta = cliente.get("/")
    assert respuesta.status_code == 200
    assert "text/html" in respuesta.headers["content-type"]
    assert "Sincronizar todo" in respuesta.text
    assert "/exportar/clientes.csv" in respuesta.text
    assert "fetch(" in respuesta.text
    # Rediseño 2026-12-09: identidad propia de sala de control de datos.
    assert "Centro de control" in respuesta.text
    assert "Cómo fluyen los datos" in respuesta.text
    assert "Base única" in respuesta.text
    assert "Un conflicto no es un error tuyo" in respuesta.text
    assert "Nada nuevo" in respuesta.text  # segunda pasada idempotente, explicada
    assert "Todo al día" in respuesta.text


def test_sincronizar_desde_la_api_carga_los_ejemplos(cliente: TestClient) -> None:
    respuesta = cliente.post("/sincronizar")
    assert respuesta.status_code == 200
    resultados = respuesta.json()
    assert [r["fuente"] for r in resultados] == ["csv", "json", "api"]
    assert resultados[0]["insertados"] == 4
    assert resultados[1]["insertados"] == 5
    assert resultados[2]["insertados"] == 2
    estado = cliente.get("/estado").json()
    assert estado["clientes"] == 6
    assert estado["pedidos"] == 6
    assert estado["ejecuciones"] == 3


def test_sincronizar_una_sola_fuente(cliente: TestClient) -> None:
    respuesta = cliente.post("/sincronizar?fuente=csv")
    assert respuesta.status_code == 200
    assert len(respuesta.json()) == 1
    assert respuesta.json()[0]["fuente"] == "csv"
    assert cliente.get("/estado").json()["clientes"] == 4


def test_sincronizar_fuente_desconocida_da_400(cliente: TestClient) -> None:
    assert cliente.post("/sincronizar?fuente=xml").status_code == 400
    assert cliente.get("/estado").json()["ejecuciones"] == 0


def test_sincronizar_dos_veces_no_duplica(cliente: TestClient) -> None:
    cliente.post("/sincronizar")
    segunda = cliente.post("/sincronizar").json()
    assert sum(r["insertados"] for r in segunda) == 0
    estado = cliente.get("/estado").json()
    assert estado["clientes"] == 6
    assert estado["pedidos"] == 6


def test_listados_y_errores_tras_sincronizar(cliente: TestClient) -> None:
    cliente.post("/sincronizar")
    clientes = cliente.get("/clientes").json()
    assert len(clientes) == 6
    assert clientes[0]["email"] == "lucia.fernandez@example.com"
    pedidos = cliente.get("/pedidos").json()
    assert len(pedidos) == 6
    assert pedidos[0]["id_externo"] == "PED-001"
    assert len(cliente.get("/ejecuciones").json()) == 3
    assert len(cliente.get("/conflictos").json()) == 1
    errores = cliente.get("/errores").json()
    assert len(errores) == 2
    assert all("motivo" in e for e in errores)


def test_informes_desde_la_interfaz(cliente: TestClient) -> None:
    cliente.post("/sincronizar")
    ventas = cliente.get("/informes/ventas-mes").json()
    assert len(ventas) == 6
    assert ventas[0] == {"mes": "2026-01", "canal": "tienda", "pedidos": 1, "total": "85.00"}
    nuevos = cliente.get("/informes/clientes-nuevos").json()
    assert nuevos[0] == {"mes": "2026-01", "clientes_nuevos": 2}


def test_exportar_csv_descarga_clientes_y_pedidos(cliente: TestClient) -> None:
    cliente.post("/sincronizar")
    respuesta = cliente.get("/exportar/clientes.csv")
    assert respuesta.status_code == 200
    assert "text/csv" in respuesta.headers["content-type"]
    assert "attachment" in respuesta.headers["content-disposition"]
    lineas = respuesta.text.splitlines()
    assert lineas[0] == "nombre,email,dni,telefono,fecha_alta"
    assert len(lineas) == 7
    respuesta_pedidos = cliente.get("/exportar/pedidos.csv")
    lineas_pedidos = respuesta_pedidos.text.splitlines()
    assert lineas_pedidos[0] == "id_externo,cliente_email,fecha,importe,canal,estado"
    assert len(lineas_pedidos) == 7
