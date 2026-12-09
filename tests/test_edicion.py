"""Pruebas de edición y borrado de proyectos y tablas destino.

Editar un proyecto cambia su nombre y descripción sin tocar sus
tablas. Editar una tabla cambia su nombre, sus campos, su clave y su
regla de fusión; los campos eliminados pierden sus datos (y se avisa),
las rutas que los usaban se podan y los informes que los usaban se
borran. Borrar un proyecto o una tabla lo hace en cascada, sin dejar
restos huérfanos. Todo se prueba con TestClient contra una base
SQLite temporal, como haría la interfaz.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from integracion_etl.api import app


@pytest.fixture
def cliente(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("ETL_DATABASE_URL", f"sqlite:///{tmp_path}/edicion.db")
    return TestClient(app)


def _crear_inventario(cliente: TestClient) -> dict:
    respuesta = cliente.post(
        "/api/proyectos",
        json={
            "nombre": "Inventario",
            "descripcion": "Proyecto de prueba",
            "tablas": [
                {
                    "nombre": "productos",
                    "campos": [
                        {"nombre": "tienda", "tipo": "texto", "obligatorio": True},
                        {"nombre": "codigo", "tipo": "texto", "obligatorio": True},
                        {"nombre": "precio", "tipo": "numero", "minimo": "0"},
                    ],
                    "clave": ["tienda", "codigo"],
                    "regla_fusion": "rellenar_huecos",
                }
            ],
        },
    )
    assert respuesta.status_code == 201
    return respuesta.json()


def _cargar_registro(cliente: TestClient, proyecto: dict) -> None:
    tabla_id = proyecto["tablas"][0]["id"]
    fuente = cliente.post(
        f"/api/proyectos/{proyecto['id']}/fuentes",
        files={
            "archivo": (
                "productos.csv",
                b"tienda,codigo,precio\nSevilla,A1,10.50\n",
                "text/csv",
            )
        },
    ).json()
    cliente.put(
        f"/api/proyectos/{proyecto['id']}/fuentes/{fuente['id']}/rutas",
        json=[
            {
                "tabla_id": tabla_id,
                "mapeo": {"tienda": "tienda", "codigo": "codigo", "precio": "precio"},
            }
        ],
    )
    ejecucion = cliente.post(f"/api/proyectos/{proyecto['id']}/ejecutar").json()
    assert ejecucion[0]["insertados"] == 1


def test_editar_proyecto_cambia_nombre_y_descripcion(cliente: TestClient) -> None:
    proyecto = _crear_inventario(cliente)
    respuesta = cliente.put(
        f"/api/proyectos/{proyecto['id']}",
        json={"nombre": "Inventario 2026", "descripcion": "Nueva descripción"},
    )
    assert respuesta.status_code == 200
    editado = respuesta.json()
    assert editado["nombre"] == "Inventario 2026"
    assert editado["descripcion"] == "Nueva descripción"
    # Las tablas no se tocan.
    assert [t["nombre"] for t in editado["tablas"]] == ["productos"]
    assert cliente.get(f"/api/proyectos/{proyecto['id']}").json()["nombre"] == "Inventario 2026"


def test_editar_proyecto_inexistente_y_nombre_vacio(cliente: TestClient) -> None:
    assert cliente.put("/api/proyectos/999", json={"nombre": "X"}).status_code == 404
    proyecto = _crear_inventario(cliente)
    assert cliente.put(f"/api/proyectos/{proyecto['id']}", json={"nombre": "  "}).status_code == 400


def test_editar_tabla_renombra_anade_y_quita_campos_con_aviso(cliente: TestClient) -> None:
    proyecto = _crear_inventario(cliente)
    tabla = proyecto["tablas"][0]
    _cargar_registro(cliente, proyecto)
    respuesta = cliente.put(
        f"/api/proyectos/{proyecto['id']}/tablas/{tabla['id']}",
        json={
            "nombre": "articulos",
            "campos": [
                {"nombre": "tienda", "tipo": "texto", "obligatorio": True},
                {"nombre": "codigo", "tipo": "texto", "obligatorio": True},
                {"nombre": "stock", "tipo": "numero"},
            ],
            "clave": ["tienda", "codigo"],
            "regla_fusion": "ultimo_manda",
        },
    )
    assert respuesta.status_code == 200
    resultado = respuesta.json()
    assert resultado["tabla"]["nombre"] == "articulos"
    assert [c["nombre"] for c in resultado["tabla"]["campos"]] == ["tienda", "codigo", "stock"]
    assert resultado["tabla"]["regla_fusion"] == "ultimo_manda"
    # El campo eliminado tenía 1 valor: se avisa de la pérdida.
    assert resultado["campos_eliminados"] == ["precio"]
    assert any("precio" in a and "1 valor" in a for a in resultado["avisos"])
    # Los datos que quedan siguen ahí, con el campo nuevo vacío.
    registros = cliente.get(
        f"/api/proyectos/{proyecto['id']}/tablas/{tabla['id']}/registros"
    ).json()
    assert len(registros) == 1
    assert registros[0]["tienda"] == "Sevilla"
    assert "precio" not in registros[0]
    assert registros[0]["stock"] == ""
    # La ruta de mapeo perdió la entrada del campo eliminado.
    fuentes = cliente.get(f"/api/proyectos/{proyecto['id']}/fuentes").json()
    assert fuentes[0]["rutas"][0]["mapeo"] == {"tienda": "tienda", "codigo": "codigo"}


def test_editar_tabla_cambiar_clave_avisa_que_no_se_rededuplica(cliente: TestClient) -> None:
    proyecto = _crear_inventario(cliente)
    tabla = proyecto["tablas"][0]
    respuesta = cliente.put(
        f"/api/proyectos/{proyecto['id']}/tablas/{tabla['id']}",
        json={
            "nombre": "productos",
            "campos": [
                {"nombre": "tienda", "tipo": "texto", "obligatorio": True},
                {"nombre": "codigo", "tipo": "texto", "obligatorio": True},
                {"nombre": "precio", "tipo": "numero", "minimo": "0"},
            ],
            "clave": ["codigo"],
            "regla_fusion": "rellenar_huecos",
        },
    )
    assert respuesta.status_code == 200
    assert any(
        "clave ha cambiado" in a and "no se vuelven a deduplicar" in a
        for a in respuesta.json()["avisos"]
    )


def test_editar_tabla_rechaza_tabla_invalida(cliente: TestClient) -> None:
    proyecto = _crear_inventario(cliente)
    tabla = proyecto["tablas"][0]
    base = {
        "nombre": "productos",
        "campos": [
            {"nombre": "tienda", "tipo": "texto", "obligatorio": True},
            {"nombre": "codigo", "tipo": "texto", "obligatorio": True},
        ],
        "clave": ["tienda", "codigo"],
        "regla_fusion": "rellenar_huecos",
    }
    # Tabla inexistente.
    assert cliente.put(f"/api/proyectos/{proyecto['id']}/tablas/999", json=base).status_code == 404
    # Sin campos.
    assert (
        cliente.put(
            f"/api/proyectos/{proyecto['id']}/tablas/{tabla['id']}",
            json={**base, "campos": []},
        ).status_code
        == 400
    )
    # Sin clave.
    assert (
        cliente.put(
            f"/api/proyectos/{proyecto['id']}/tablas/{tabla['id']}",
            json={**base, "clave": []},
        ).status_code
        == 400
    )
    # Clave con un campo que no existe.
    assert (
        cliente.put(
            f"/api/proyectos/{proyecto['id']}/tablas/{tabla['id']}",
            json={**base, "clave": ["inexistente"]},
        ).status_code
        == 400
    )
    # Quitar un campo de la clave dejando la tabla sin clave válida.
    assert (
        cliente.put(
            f"/api/proyectos/{proyecto['id']}/tablas/{tabla['id']}",
            json={
                "nombre": "productos",
                "campos": [{"nombre": "tienda", "tipo": "texto"}],
                "clave": ["codigo"],
                "regla_fusion": "rellenar_huecos",
            },
        ).status_code
        == 400
    )


def test_editar_tabla_rechaza_nombre_repetido_con_otra_tabla(cliente: TestClient) -> None:
    proyecto = _crear_inventario(cliente)
    cliente.post(
        f"/api/proyectos/{proyecto['id']}/tablas",
        json={
            "nombre": "ventas",
            "campos": [{"nombre": "codigo", "tipo": "texto"}],
            "clave": ["codigo"],
        },
    )
    tabla = proyecto["tablas"][0]
    respuesta = cliente.put(
        f"/api/proyectos/{proyecto['id']}/tablas/{tabla['id']}",
        json={
            "nombre": "ventas",
            "campos": [
                {"nombre": "tienda", "tipo": "texto"},
                {"nombre": "codigo", "tipo": "texto"},
            ],
            "clave": ["tienda", "codigo"],
        },
    )
    assert respuesta.status_code == 400
    assert "ventas" in respuesta.json()["detail"]


def test_eliminar_tabla_borra_datos_mapeos_e_informes(cliente: TestClient) -> None:
    proyecto = _crear_inventario(cliente)
    tabla = proyecto["tablas"][0]
    _cargar_registro(cliente, proyecto)
    cliente.post(
        f"/api/proyectos/{proyecto['id']}/informes",
        json={
            "nombre": "Precios",
            "tabla_id": tabla["id"],
            "agrupar_por": ["tienda"],
            "medida": "suma",
            "campo_medida": "precio",
        },
    )
    respuesta = cliente.delete(f"/api/proyectos/{proyecto['id']}/tablas/{tabla['id']}")
    assert respuesta.status_code == 200
    assert respuesta.json() == {"eliminado": tabla["id"]}
    assert cliente.get(f"/api/proyectos/{proyecto['id']}").json()["tablas"] == []
    # La fuente se quedó sin rutas y se borró; el informe también.
    assert cliente.get(f"/api/proyectos/{proyecto['id']}/fuentes").json() == []
    assert cliente.get(f"/api/proyectos/{proyecto['id']}/informes").json() == []
    # El historial del proyecto se conserva.
    assert len(cliente.get(f"/api/proyectos/{proyecto['id']}/ejecuciones").json()) == 1
    borrado_otra_vez = cliente.delete(f"/api/proyectos/{proyecto['id']}/tablas/{tabla['id']}")
    assert borrado_otra_vez.status_code == 404


def test_eliminar_proyecto_en_cascada_y_ejemplo_intacto(cliente: TestClient) -> None:
    ejemplo = cliente.get("/api/proyectos").json()[0]
    cliente.post("/sincronizar")
    proyecto = _crear_inventario(cliente)
    _cargar_registro(cliente, proyecto)
    respuesta = cliente.delete(f"/api/proyectos/{proyecto['id']}")
    assert respuesta.status_code == 200
    assert cliente.get(f"/api/proyectos/{proyecto['id']}").status_code == 404
    # El ejemplo sigue intacto con sus 6 clientes y 6 pedidos.
    estado = cliente.get(f"/api/proyectos/{ejemplo['id']}/estado").json()
    assert [t["registros"] for t in estado["tablas"]] == [6, 6]
    assert cliente.delete(f"/api/proyectos/{proyecto['id']}").status_code == 404


def test_interfaz_tiene_botones_de_editar_y_borrar(cliente: TestClient) -> None:
    html = cliente.get("/").text
    assert "data-editar-proyecto" in html
    assert "data-borrar-proyecto" in html
    assert "data-editar-tabla" in html
    assert "data-borrar-tabla" in html
    assert "Editar" in html
    assert "Borrar" in html
