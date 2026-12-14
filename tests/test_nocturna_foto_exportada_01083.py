"""Nocturna ciclo 10: la foto exportada no queda huérfana (0.10.85).

Diagonal ecommerce/academia/energía/alojamiento/autónomo y
exportar/importar: con datos, la foto viajaba pero su detalle
apuntaba al id de salida del equipo de origen; al importar, el
histórico de la salida salía vacío. Ahora la foto viaja por clave
de salida y se reengancha al importar; los archivos antiguos se
rescatan por el nombre de salida que la foto guarda. Las
programaciones no viajan y el diálogo ya lo declara.
"""

import json
from pathlib import Path

import pytest

from etlmaster.aplicacion import Servicio
from etlmaster.persistencia import crear_repositorio

RAIZ = Path(__file__).resolve().parents[1]


def _proyecto_con_foto(servicio):
    proyecto = servicio.crear_proyecto("Ventas canal", "")
    servicio.subir_fuente(
        proyecto["id"], "ventas.csv", b"canal,importe\nTienda,100\nOnline,150\n"
    )
    flujo = servicio.obtener_flujo(proyecto["id"])
    fuente = next(n for n in flujo["nodos"] if n["tipo"] == "fuente")
    servicio.guardar_flujo(
        proyecto["id"],
        list(flujo["nodos"])
        + [
            {
                "id": "salida-ei83",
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
                "id": "c-ei83",
                "origen_id": fuente["id"],
                "destino_id": "salida-ei83",
                "salida": "correcta",
                "puerto": 0,
            }
        ],
    )
    servicio.ejecutar_transformacion(proyecto["id"])
    salida_id = servicio.listar_salidas(proyecto["id"])[0]["id"]
    servicio.guardar_foto_salida(proyecto["id"], salida_id, "Cierre enero", "2026-01-31")
    return proyecto["id"]


@pytest.fixture()
def servicio(tmp_path):
    """Servicio real con SQLite temporal."""
    return Servicio(crear_repositorio(f"sqlite:///{tmp_path}/a.db"))


def test_foto_viaja_y_historico_se_reengancha(servicio, tmp_path):
    """Exportar con datos e importar: histórico con su foto y total."""
    pid = _proyecto_con_foto(servicio)
    contenido, _nombre, _mime = servicio.exportar_proyecto(pid, con_datos=True)
    datos = json.loads(contenido)
    foto = next(f for f in datos["fuentes"] if f["origen"] == "foto")
    assert foto["detalle"]["salida_clave"]
    assert "salida_id" not in foto["detalle"]

    destino = Servicio(crear_repositorio(f"sqlite:///{tmp_path}/b.db"))
    importado = destino.importar_proyecto(contenido)
    historico = destino.listar_salidas(importado["id"])[0]["historico_fotos"]
    assert len(historico) == 1
    assert historico[0]["nombre"] == "Cierre enero"
    assert historico[0]["totales"][0]["total"] == 250


def test_archivo_antiguo_se_rescata_por_nombre(servicio, tmp_path):
    """Archivo con salida_id del origen: reenganche por nombre."""
    pid = _proyecto_con_foto(servicio)
    contenido, _nombre, _mime = servicio.exportar_proyecto(pid, con_datos=True)
    datos = json.loads(contenido)
    foto = next(f for f in datos["fuentes"] if f["origen"] == "foto")
    foto["detalle"].pop("salida_clave")
    foto["detalle"]["salida_id"] = "id-del-equipo-de-origen"
    destino = Servicio(crear_repositorio(f"sqlite:///{tmp_path}/c.db"))
    importado = destino.importar_proyecto(json.dumps(datos).encode())
    historico = destino.listar_salidas(importado["id"])[0]["historico_fotos"]
    assert len(historico) == 1
    assert historico[0]["totales"][0]["total"] == 250


def test_dialogo_declara_que_programaciones_no_viajan():
    """El diálogo de exportar lo dice en llano."""
    interfaz = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
    assert "Las programaciones y el historial tampoco viajan" in interfaz


def test_version_01083():
    """Versión de la entrega en paquete, módulo y README."""
    assert 'version = "0.10.85"' in (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert '__version__ = "0.10.85"' in (RAIZ / "src/etlmaster/__init__.py").read_text(
        encoding="utf-8"
    )
    assert "## Estado (0.10.85)" in (RAIZ / "README.md").read_text(encoding="utf-8")
