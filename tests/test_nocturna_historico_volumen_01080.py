"""Nocturna ciclo 7: histórico sin recargar 100.000 filas (0.10.86).

Diagonal gestoría/distribuidora/constructora/municipal/fincas y
volumen tipo analista: listar Salida recargaba todas las filas de
cada foto para sumar (1,5 s por foto de 100.000 filas, en cada
visita). Ahora los totales numéricos se guardan con la foto al
congelarla y el histórico los usa; las fotos antiguas sin totales
guardados se siguen sumando desde sus filas.
"""

from pathlib import Path

import pytest

from etlmaster.aplicacion import Servicio
from etlmaster.persistencia import crear_repositorio

RAIZ = Path(__file__).resolve().parents[1]


@pytest.fixture()
def servicio(tmp_path):
    """Servicio real con SQLite temporal."""
    return Servicio(crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db"))


def _proyecto_con_foto(servicio):
    proyecto = servicio.crear_proyecto("Pedidos", "")
    servicio.subir_fuente(
        proyecto["id"], "pedidos.csv", b"sede,importe\nNorte,100\nSur,250\n"
    )
    flujo = servicio.obtener_flujo(proyecto["id"])
    fuente = next(n for n in flujo["nodos"] if n["tipo"] == "fuente")
    nodos = list(flujo["nodos"]) + [
        {
            "id": "salida-vol",
            "tipo": "salida",
            "accion": None,
            "fuente_id": None,
            "nombre": "pedidos",
            "parametros": {},
            "x": 600,
            "y": 40,
        }
    ]
    servicio.guardar_flujo(
        proyecto["id"],
        nodos,
        [
            {
                "id": "c-vol",
                "origen_id": fuente["id"],
                "destino_id": "salida-vol",
                "salida": "correcta",
                "puerto": 0,
            }
        ],
    )
    servicio.ejecutar_transformacion(proyecto["id"])
    salida_id = servicio.listar_salidas(proyecto["id"])[0]["id"]
    servicio.guardar_foto_salida(proyecto["id"], salida_id, "Cierre enero", "2026-01-31")
    return proyecto["id"], salida_id


def test_historico_usa_totales_guardados_sin_recargar_filas(servicio, monkeypatch):
    """Con totales guardados, el histórico no lee las filas de la foto."""
    pid, _ = _proyecto_con_foto(servicio)
    foto = next(
        f for f in servicio.repo.listar_fuentes(pid) if f.origen == "foto"
    )
    assert foto.detalle["totales_foto"] == {"importe": 350}

    def prohibido(carga_id):
        raise AssertionError("no debe recargar las filas de la foto")

    monkeypatch.setattr(servicio.repo, "filas_de_carga", prohibido)
    historico = servicio.listar_salidas(pid)[0]["historico_fotos"]
    assert historico[0]["filas"] == 2
    assert historico[0]["totales"][0]["total"] == 350
    assert historico[0]["totales"][0]["acumulado"] == 350


def test_foto_antigua_sin_totales_se_suma_desde_filas(servicio):
    """Foto sin totales guardados (anterior): camino de siempre."""
    pid, _ = _proyecto_con_foto(servicio)
    foto = next(
        f for f in servicio.repo.listar_fuentes(pid) if f.origen == "foto"
    )
    detalle = dict(foto.detalle)
    detalle.pop("totales_foto")
    from etlmaster.dominio import Fuente

    servicio.repo.guardar_fuente(
        Fuente(
            id=foto.id,
            proyecto_id=foto.proyecto_id,
            nombre=foto.nombre,
            tipo_archivo=foto.tipo_archivo,
            huella_sha256=foto.huella_sha256,
            columnas=foto.columnas,
            creado_en=foto.creado_en,
            origen=foto.origen,
            identidad=foto.identidad,
            detalle=detalle,
        )
    )
    historico = servicio.listar_salidas(pid)[0]["historico_fotos"]
    assert historico[0]["totales"][0]["total"] == 350


def test_version_01080():
    """Versión de la entrega en paquete, módulo y README."""
    assert 'version = "0.10.86"' in (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert '__version__ = "0.10.86"' in (RAIZ / "src/etlmaster/__init__.py").read_text(
        encoding="utf-8"
    )
    assert "## Estado (0.10.86)" in (RAIZ / "README.md").read_text(encoding="utf-8")
