"""Nocturna ciclo 13: mismo nombre, otra forma (0.10.88).

Diagonal tienda/clínica/correduría/transporte/multisede, las 24
plantillas creadas/cargadas/ejecutadas con informe, y recarga
mensual: si el archivo del mes trae las cabeceras en mayúsculas o
con espacios («IMPORTE», « Importe »), se avisaba de columnas nuevas
y ausentes como si fuera otro archivo. Ahora se reconoce el mismo
nombre con otra forma y se dice en llano qué hacer, sin renombrar
nada en silencio: la llegada sigue en bruto.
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


def test_cabeceras_mayusculas_no_son_columnas_nuevas(servicio):
    """«IMPORTE» es «importe» con otra forma, no una columna nueva."""
    proyecto = servicio.crear_proyecto("Ventas", "")
    fuente = servicio.subir_fuente(
        proyecto["id"],
        "enero.csv",
        "fecha;sede;importe\n2026-01-03;Norte;100\n".encode(),
    )
    detalle = servicio.recargar_fuente(
        proyecto["id"],
        fuente["id"],
        "febrero.csv",
        "FECHA;SEDE;IMPORTE\n2026-02-03;Norte;110\n".encode(),
    )
    excepciones = detalle["excepciones_mes_nuevo"]
    assert excepciones["columnas_nuevas"] == []
    assert excepciones["columnas_ausentes"] == []
    assert excepciones["columnas_mismo_nombre_otra_forma"] == [
        {"antes": "fecha", "ahora": "FECHA"},
        {"antes": "sede", "ahora": "SEDE"},
        {"antes": "importe", "ahora": "IMPORTE"},
    ]
    assert "mismo nombre y otra forma" in excepciones["resumen"]
    assert "nombre exacto" in excepciones["resumen"]
    assert detalle["aviso_esquema"].startswith("Solo ha cambiado la forma")
    # Llegada en bruto: las cabeceras quedan tal cual vinieron.
    assert [c["nombre"] for c in detalle["columnas"]] == ["FECHA", "SEDE", "IMPORTE"]


def test_columna_nueva_de_verdad_sigue_avisando(servicio):
    """Una columna distinta sigue siendo nueva, sin disfraz."""
    proyecto = servicio.crear_proyecto("Ventas", "")
    fuente = servicio.subir_fuente(
        proyecto["id"], "enero.csv", "sede;importe\nNorte;100\n".encode()
    )
    detalle = servicio.recargar_fuente(
        proyecto["id"],
        fuente["id"],
        "febrero.csv",
        "SEDE;importe;descuento\nNorte;110;5\n".encode(),
    )
    excepciones = detalle["excepciones_mes_nuevo"]
    assert excepciones["columnas_nuevas"] == ["descuento"]
    assert excepciones["columnas_mismo_nombre_otra_forma"] == [
        {"antes": "sede", "ahora": "SEDE"}
    ]
    assert detalle["aviso_esquema"].startswith("Ojo:")


def test_version_01086():
    """Versión de la entrega en paquete, módulo y README."""
    assert 'version = "0.10.88"' in (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert '__version__ = "0.10.88"' in (RAIZ / "src/etlmaster/__init__.py").read_text(
        encoding="utf-8"
    )
    assert "## Estado (0.10.88)" in (RAIZ / "README.md").read_text(encoding="utf-8")
