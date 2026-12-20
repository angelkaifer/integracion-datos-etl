"""Nocturna ciclo 9: la prueba programada consta en curso (0.10.90).

Diagonal tienda/clínica/correduría/transporte/multisede y Programar:
«Ejecutar ahora» lanzaba el hilo sin registrar nada, la respuesta
volvía con el historial vacío y una revisión por horario en ese
hueco chocaba con la prueba y quedaba «con error». Ahora la prueba
consta en curso antes del hilo, como la ejecución manual, y la vez
por horario que coincide queda omitida con su motivo.
"""

import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from etlmaster.aplicacion import Servicio
from etlmaster.persistencia import crear_repositorio

RAIZ = Path(__file__).resolve().parents[1]


@pytest.fixture()
def servicio(tmp_path):
    """Servicio real con SQLite temporal."""
    return Servicio(crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db"))


def _proyecto_programado(servicio):
    proyecto = servicio.crear_proyecto("Cierre tienda", "")
    subida = servicio.subir_fuente(
        proyecto["id"], "ventas.csv", b"sede,importe\nNorte,100\n")
    # G1.1 (D4): sin ruta vigilada la pasada no ejecutaría.
    ruta = Path(tempfile.mkdtemp()) / "ventas.csv"
    ruta.write_bytes(b"sede,importe\nNorte,100\n")
    servicio.declarar_ruta_vigilada(proyecto["id"], subida["id"], str(ruta))
    flujo = servicio.obtener_flujo(proyecto["id"])
    fuente = next(n for n in flujo["nodos"] if n["tipo"] == "fuente")
    servicio.guardar_flujo(
        proyecto["id"],
        list(flujo["nodos"])
        + [
            {
                "id": "salida-prog82",
                "tipo": "salida",
                "accion": None,
                "fuente_id": None,
                "nombre": "ventas",
                "parametros": {},
                "x": 600,
                "y": 40,
            }
        ],
        [
            {
                "id": "c-prog82",
                "origen_id": fuente["id"],
                "destino_id": "salida-prog82",
                "salida": "correcta",
                "puerto": 0,
            }
        ],
    )
    servicio.ejecutar_transformacion(proyecto["id"])
    creada = servicio.crear_programacion(
        proyecto["id"],
        {"nombre": "Cierre mensual", "frecuencia": "mensual", "hora": "08:00", "dia_mes": 1},
    )
    return proyecto["id"], creada["id"]


def test_prueba_consta_en_curso_y_horario_coincidente_omitido(servicio):
    """Respuesta con la prueba en curso; el horario no queda en error."""
    pid, prog_id = _proyecto_programado(servicio)
    respuesta = servicio.ejecutar_programacion_ahora(pid, prog_id)
    assert respuesta["historial"], "la prueba debe constar ya en el historial"
    assert respuesta["historial"][0]["origen"] == "ahora"
    assert respuesta["historial"][0]["estado"] in ("en_curso", "terminada")
    # Revisión vencida mientras la prueba puede seguir en curso: si
    # coincide, omitida con motivo; nunca «con_error» por el choque.
    futuro = datetime.now(timezone.utc) + timedelta(days=40)
    cerradas = servicio.revisar_programaciones(ahora=futuro)
    assert cerradas and cerradas[0]["estado"] in ("omitida", "terminada")
    if cerradas[0]["estado"] == "omitida":
        assert "ya se estaba ejecutando" in cerradas[0]["error"]
    # La prueba termina y queda cerrada en el historial.
    for _ in range(100):
        historial = servicio.listar_programaciones(pid)["programaciones"][0]["historial"]
        prueba = next(v for v in historial if v["origen"] == "ahora")
        if prueba["estado"] != "en_curso":
            break
        time.sleep(0.1)
    assert prueba["estado"] == "terminada"


def test_version_01082():
    """Versión de la entrega en paquete, módulo y README."""
    assert 'version = "0.11.263"' in (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert '__version__ = "0.11.263"' in (RAIZ / "src/etlmaster/__init__.py").read_text(
        encoding="utf-8"
    )
    assert "## Estado" not in (RAIZ / "README.md").read_text(encoding="utf-8")
