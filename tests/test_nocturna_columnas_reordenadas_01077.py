"""Nocturna ciclo 4: columnas reordenadas sin alarma (0.10.85).

Simulación anual de cooperativa, municipal, RRHH, transporte y
alojamiento: al reexportar el archivo del mes es típico que las
columnas vengan en otro orden. Antes eso disparaba el aviso de
«las columnas han cambiado, revisa el lienzo» como si faltaran
columnas. Son las mismas y los pasos trabajan por nombre: se dice
en llano y sin alarma.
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


def test_solo_orden_no_alarma(servicio):
    """Mismas columnas, otro orden: aviso tranquilo, sin «Ojo»."""
    proyecto = servicio.crear_proyecto("Nóminas", "")
    fuente = servicio.subir_fuente(
        proyecto["id"], "mes.csv", b"empleado,centro,importe\nAna,Norte,1500\n"
    )
    detalle = servicio.recargar_fuente(
        proyecto["id"], fuente["id"], "mes.csv", b"importe,empleado,centro\n1520,Ana,Norte\n"
    )
    excepciones = detalle["excepciones_mes_nuevo"]
    assert excepciones["columnas_reordenadas"] is True
    assert excepciones["columnas_nuevas"] == []
    assert excepciones["columnas_ausentes"] == []
    texto = " ".join(excepciones["que_hacer"])
    assert "Solo ha cambiado el orden de las columnas" in texto
    assert "no rompe nada" in texto
    assert "Ojo" not in detalle["aviso_esquema"]
    assert "Solo ha cambiado el orden" in detalle["aviso_esquema"]


def test_columna_que_falta_sigue_avisando(servicio):
    """Si falta una columna de verdad, el aviso serio sigue."""
    proyecto = servicio.crear_proyecto("Nóminas", "")
    fuente = servicio.subir_fuente(
        proyecto["id"], "mes.csv", b"empleado,centro,importe\nAna,Norte,1500\n"
    )
    detalle = servicio.recargar_fuente(
        proyecto["id"], fuente["id"], "mes.csv", b"empleado,importe\nAna,1520\n"
    )
    assert detalle["excepciones_mes_nuevo"]["columnas_reordenadas"] is False
    assert detalle["excepciones_mes_nuevo"]["columnas_ausentes"] == ["centro"]
    assert detalle["aviso_esquema"].startswith("Ojo:")


def test_version_01077():
    """Versión de la entrega en paquete, módulo y README."""
    assert 'version = "0.10.85"' in (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert '__version__ = "0.10.85"' in (RAIZ / "src/etlmaster/__init__.py").read_text(
        encoding="utf-8"
    )
    assert "## Estado (0.10.85)" in (RAIZ / "README.md").read_text(encoding="utf-8")
