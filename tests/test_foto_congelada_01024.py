"""Foto congelada de una salida (0.10.24).

Hueco de la tabla de cierre: foto congelada de cierre (constructora).
La foto queda como fuente inmutable reutilizable, con fecha en cada
fila, y no cambia al recargar y reejecutar el origen.
"""

from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.persistencia import crear_repositorio

AHORA = datetime(2026, 12, 12, 10, 0, tzinfo=UTC)
CSV = b"capitulo,importe\nCimentacion,1000\nEstructura,2000\n"
CSV_NUEVO = b"capitulo,importe\nCimentacion,1000\nEstructura,2500\nAcabados,500\n"


@pytest.fixture
def servicio(tmp_path: Path):
    repo = crear_repositorio(f"sqlite:///{tmp_path / 'prueba.db'}")
    yield Servicio(repo, reloj=lambda: AHORA)
    repo.cerrar()


def _proyecto_con_salida(servicio: Servicio) -> tuple[str, str, str]:
    proyecto = servicio.crear_proyecto("Obra")
    fuente = servicio.subir_fuente(proyecto["id"], "costes.csv", CSV)
    flujo = servicio.obtener_flujo(proyecto["id"])
    nodo_fuente = flujo["nodos"][0]
    servicio.guardar_flujo(
        proyecto["id"],
        [
            nodo_fuente,
            {
                "id": "salida-1",
                "tipo": "salida",
                "accion": None,
                "fuente_id": None,
                "nombre": "Coste por capitulo",
                "parametros": {},
                "x": 400,
                "y": 40,
            },
        ],
        [
            {
                "id": "conexion-1",
                "origen_id": nodo_fuente["id"],
                "destino_id": "salida-1",
                "salida": "correcta",
                "puerto": 0,
            }
        ],
    )
    servicio.ejecutar_transformacion(proyecto["id"])
    salida = servicio.listar_salidas(proyecto["id"])[0]
    return proyecto["id"], fuente["id"], salida["id"]


def test_foto_no_cambia_al_reejecutar_origen(servicio: Servicio) -> None:
    proyecto_id, fuente_id, salida_id = _proyecto_con_salida(servicio)
    foto = servicio.guardar_foto_salida(proyecto_id, salida_id, "Cierre noviembre", "2026-11-30")
    assert foto["origen"] == "foto"
    assert foto["num_filas"] == 2
    assert foto["detalle"]["fecha_foto"] == "2026-11-30"
    assert foto["detalle"]["salida_nombre"] == "Coste por capitulo"
    assert {"nombre": "fecha de la foto", "tipo": "fecha"} in foto["columnas"]
    filas = servicio.filas_fuente(proyecto_id, foto["id"])["filas"]
    assert {fila["fecha de la foto"] for fila in filas} == {"2026-11-30"}
    # La foto tiene nodo en el lienzo: se puede apilar/cruzar.
    flujo = servicio.obtener_flujo(proyecto_id)
    assert any(
        nodo["tipo"] == "fuente" and nodo["fuente_id"] == foto["id"] for nodo in flujo["nodos"]
    )

    # El origen cambia y se reejecuta: la foto queda como estaba.
    servicio.recargar_fuente(proyecto_id, fuente_id, "costes.csv", CSV_NUEVO)
    servicio.ejecutar_transformacion(proyecto_id)
    filas_despues = servicio.filas_fuente(proyecto_id, foto["id"])["filas"]
    assert filas_despues == filas
    assert servicio.listar_salidas(proyecto_id)[0]["num_filas"] == 3


def test_segunda_foto_compara_con_anterior(servicio: Servicio) -> None:
    proyecto_id, fuente_id, salida_id = _proyecto_con_salida(servicio)
    servicio.guardar_foto_salida(proyecto_id, salida_id, "Cierre noviembre", "2026-11-30")
    servicio.recargar_fuente(proyecto_id, fuente_id, "costes.csv", CSV_NUEVO)
    servicio.ejecutar_transformacion(proyecto_id)
    foto = servicio.guardar_foto_salida(proyecto_id, salida_id, "Cierre diciembre", "31/12/2026")
    comparacion = foto["comparacion"]
    assert comparacion["filas_antes"] == 2
    assert comparacion["filas_ahora"] == 3
    assert comparacion["totales"] == [
        {"columna": "importe", "antes": 3000.0, "ahora": 4000.0, "diferencia": 1000.0}
    ]
    assert "2 → 3 filas (+1)" in foto["mensaje"]
    assert "3.000 → 4.000 (+1.000)" in foto["mensaje"]


def test_foto_inmutable_y_duplicados_en_llano(servicio: Servicio) -> None:
    proyecto_id, _fuente_id, salida_id = _proyecto_con_salida(servicio)
    foto = servicio.guardar_foto_salida(proyecto_id, salida_id, "Cierre", "2026-11-30")
    with pytest.raises(ValueError, match="no se puede volver a cargar"):
        servicio.recargar_fuente(proyecto_id, foto["id"], "costes.csv", CSV_NUEVO)
    with pytest.raises(ValueError, match="Ya hay una foto igual"):
        servicio.guardar_foto_salida(proyecto_id, salida_id, "Otra", "2026-11-30")
    with pytest.raises(ValueError, match="Ya hay una fuente con ese nombre"):
        servicio.guardar_foto_salida(proyecto_id, salida_id, "Cierre", "2026-12-31")
    with pytest.raises(ValueError, match="fecha de la foto"):
        servicio.guardar_foto_salida(proyecto_id, salida_id, "Mala", "ayer")


def test_foto_sin_ejecutar_y_antiguo_sin_confirmar(servicio: Servicio) -> None:
    proyecto = servicio.crear_proyecto("Obra")
    servicio.subir_fuente(proyecto["id"], "costes.csv", CSV)
    flujo = servicio.obtener_flujo(proyecto["id"])
    servicio.guardar_flujo(
        proyecto["id"],
        [
            flujo["nodos"][0],
            {
                "id": "salida-1",
                "tipo": "salida",
                "accion": None,
                "fuente_id": None,
                "nombre": "Coste",
                "parametros": {},
                "x": 400,
                "y": 40,
            },
        ],
        [
            {
                "id": "conexion-1",
                "origen_id": flujo["nodos"][0]["id"],
                "destino_id": "salida-1",
                "salida": "correcta",
                "puerto": 0,
            }
        ],
    )
    salida = servicio.listar_salidas(proyecto["id"])[0]
    with pytest.raises(ValueError, match="todavía no tiene resultado"):
        servicio.guardar_foto_salida(proyecto["id"], salida["id"])
    servicio.ejecutar_transformacion(proyecto["id"])
    fuente_id = servicio.detalle_proyecto(proyecto["id"])["fuentes"][0]["id"]
    servicio.recargar_fuente(proyecto["id"], fuente_id, "costes.csv", CSV_NUEVO)
    with pytest.raises(ValueError, match="cambios sin ejecutar"):
        servicio.guardar_foto_salida(proyecto["id"], salida["id"], "Anterior", "2026-11-30")
    foto = servicio.guardar_foto_salida(
        proyecto["id"], salida["id"], "Anterior", "2026-11-30", confirmar_antiguo=True
    )
    assert foto["num_filas"] == 2


def test_api_foto_y_pagina(tmp_path: Path) -> None:
    repo = crear_repositorio(f"sqlite:///{tmp_path / 'api.db'}")
    servicio = Servicio(repo, reloj=lambda: AHORA)
    proyecto_id, _fuente_id, salida_id = _proyecto_con_salida(servicio)
    cliente = TestClient(crear_app(servicio))
    respuesta = cliente.post(
        f"/api/proyectos/{proyecto_id}/salidas/{salida_id}/foto",
        json={"nombre": "Cierre noviembre", "fecha_foto": "2026-11-30"},
    )
    assert respuesta.status_code == 201
    assert respuesta.json()["origen"] == "foto"
    pagina = cliente.get("/").text
    assert "Guardar foto de estos datos" in pagina
    assert "Guardar copia fija de hoy" in pagina
    repo.cerrar()
