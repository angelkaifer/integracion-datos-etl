"""Nocturna ciclo 15: la descarga de salida lleva fecha (0.10.88).

Diagonal autónomo/restaurante/fábrica/cooperativa/servicios técnicos
y Salida: descargar el resultado de cada mes se llamaba siempre igual
y sobrescribía el del mes anterior en descargas. Ahora el nombre
lleva la fecha de la ejecución (Europe/Madrid); el resultado
anterior confirmado sigue llevando su fecha y hora.
"""

import re
from pathlib import Path

import pytest

from etlmaster.aplicacion import Servicio
from etlmaster.persistencia import crear_repositorio

RAIZ = Path(__file__).resolve().parents[1]


@pytest.fixture()
def servicio(tmp_path):
    """Servicio real con SQLite temporal."""
    return Servicio(crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db"))


def test_descarga_salida_con_fecha_de_ejecucion(servicio):
    """Nombre «ventas AAAA-MM-DD.csv» y contenido intacto."""
    proyecto = servicio.crear_proyecto("Ventas", "")
    servicio.subir_fuente(
        proyecto["id"], "enero.csv", "sede;importe\nNorte;100\n".encode()
    )
    flujo = servicio.obtener_flujo(proyecto["id"])
    nodo_fuente = next(n for n in flujo["nodos"] if n["tipo"] == "fuente")
    servicio.guardar_flujo(
        proyecto["id"],
        list(flujo["nodos"])
        + [
            {
                "id": "salida-d88",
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
                "id": "c-d88",
                "origen_id": nodo_fuente["id"],
                "destino_id": "salida-d88",
                "salida": "correcta",
                "puerto": 0,
            }
        ],
    )
    servicio.ejecutar_transformacion(proyecto["id"])
    salida_id = servicio.listar_salidas(proyecto["id"])[0]["id"]
    contenido, nombre, _mime = servicio.descargar_salida(
        proyecto["id"], salida_id, "csv"
    )
    assert re.fullmatch(r"ventas \d{4}-\d{2}-\d{2}\.csv", nombre)
    assert "Norte;100" in contenido.decode("utf-8-sig")


def test_version_01088():
    """Versión de la entrega en paquete, módulo y README."""
    assert 'version = "0.10.88"' in (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert '__version__ = "0.10.88"' in (RAIZ / "src/etlmaster/__init__.py").read_text(
        encoding="utf-8"
    )
    assert "## Estado (0.10.88)" in (RAIZ / "README.md").read_text(encoding="utf-8")
