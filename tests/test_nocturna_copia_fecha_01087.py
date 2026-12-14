"""Nocturna ciclo 14: la copia congelada lleva su fecha (0.10.87).

Diagonal ecommerce/academia/energía/alojamiento/autónomo e informes:
la copia fija de cada mes se descargaba con el mismo nombre
(«Importe por sede.csv») y sobrescribía la del mes anterior en la
carpeta de descargas, justo la que había que conservar para
comparar. Ahora el nombre lleva la fecha de la copia
(Europe/Madrid), como la exportación de proyecto.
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


def test_copia_congelada_con_fecha_en_el_nombre(servicio):
    """CSV y PDF de la copia llevan fecha; la tabla no cambia."""
    proyecto = servicio.crear_proyecto("Ventas", "")
    servicio.subir_fuente(
        proyecto["id"], "enero.csv", "sede;importe\nNorte;100\nSur;150\n".encode()
    )
    flujo = servicio.obtener_flujo(proyecto["id"])
    nodo_fuente = next(n for n in flujo["nodos"] if n["tipo"] == "fuente")
    servicio.guardar_flujo(
        proyecto["id"],
        list(flujo["nodos"])
        + [
            {
                "id": "salida-inf87",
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
                "id": "c-inf87",
                "origen_id": nodo_fuente["id"],
                "destino_id": "salida-inf87",
                "salida": "correcta",
                "puerto": 0,
            }
        ],
    )
    servicio.ejecutar_transformacion(proyecto["id"])
    salida_id = servicio.listar_salidas(proyecto["id"])[0]["id"]
    informe = servicio.crear_informe(
        proyecto["id"], "Importe por sede", salida_id, ["sede"], "sumar", "importe"
    )
    contenido, nombre, _mime = servicio.exportar_copia_informe(
        proyecto["id"], informe["id"], "csv"
    )
    assert re.fullmatch(r"Importe por sede \d{4}-\d{2}-\d{2}\.csv", nombre)
    assert "Norte;100" in contenido.decode("utf-8-sig")
    _pdf, nombre_pdf, _mime_pdf = servicio.exportar_copia_informe(
        proyecto["id"], informe["id"], "pdf"
    )
    assert re.fullmatch(r"Importe por sede \d{4}-\d{2}-\d{2}\.pdf", nombre_pdf)


def test_version_01087():
    """Versión de la entrega en paquete, módulo y README."""
    assert 'version = "0.10.87"' in (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert '__version__ = "0.10.87"' in (RAIZ / "src/etlmaster/__init__.py").read_text(
        encoding="utf-8"
    )
    assert "## Estado (0.10.87)" in (RAIZ / "README.md").read_text(encoding="utf-8")
