"""Nocturna ciclo 2: valores que dejan de venir (0.10.85).

Simulación anual de restaurante, distribuidora, inmobiliaria, clínica
y academia: el mes nuevo avisaba de valores nuevos pero no de los que
dejan de venir (la sede que cierra, el profesional que se va, el grupo
que termina). En silencio, el resumen del mes parece una caída sin
causa. Ahora se avisan igual, en llano y sin tocar lo guardado.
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


def test_valor_que_deja_de_venir_se_avisa(servicio):
    """Sur desaparece en febrero: excepción visible y tratable."""
    proyecto = servicio.crear_proyecto("Ventas mensuales", "")
    fuente = servicio.subir_fuente(
        proyecto["id"],
        "ventas.csv",
        b"sede,canal,importe\nNorte,web,100\nSur,web,200\nNorte,telefono,50\n",
    )
    detalle = servicio.recargar_fuente(
        proyecto["id"],
        fuente["id"],
        "ventas.csv",
        b"sede,canal,importe\nNorte,web,120\nNorte,telefono,60\n",
    )
    excepciones = detalle["excepciones_mes_nuevo"]
    assert excepciones["valores_ausentes"] == [
        {"columna": "sede", "valores": ["Sur"], "total": 1}
    ]
    assert excepciones["valores_nuevos"] == []
    texto = " ".join(excepciones["que_hacer"])
    assert "Valores que dejan de venir en «sede»: Sur" in texto
    assert "no hay nada que corregir" in texto
    assert "meses anteriores no se toca" in texto
    # Lo guardado no se rompe: historial con las dos cargas.
    assert len(detalle["cargas"]) == 2


def test_nuevo_y_ausente_a_la_vez(servicio):
    """Este entra y Sur sale el mismo mes: se avisan los dos."""
    proyecto = servicio.crear_proyecto("Ventas mensuales", "")
    fuente = servicio.subir_fuente(
        proyecto["id"], "ventas.csv", b"sede,importe\nNorte,100\nSur,200\n"
    )
    detalle = servicio.recargar_fuente(
        proyecto["id"], fuente["id"], "ventas.csv", b"sede,importe\nNorte,120\nEste,80\n"
    )
    excepciones = detalle["excepciones_mes_nuevo"]
    assert excepciones["valores_nuevos"][0]["valores"] == ["Este"]
    assert excepciones["valores_ausentes"][0]["valores"] == ["Sur"]


def test_mes_igual_sigue_sin_avisar(servicio):
    """Mismos valores: sin bloque de excepciones."""
    proyecto = servicio.crear_proyecto("Ventas mensuales", "")
    fuente = servicio.subir_fuente(
        proyecto["id"], "ventas.csv", b"sede,importe\nNorte,100\nSur,200\n"
    )
    detalle = servicio.recargar_fuente(
        proyecto["id"], fuente["id"], "ventas.csv", b"sede,importe\nNorte,110\nSur,190\n"
    )
    assert "excepciones_mes_nuevo" not in detalle


def test_version_01075():
    """Versión de la entrega en paquete, módulo y README."""
    assert 'version = "0.10.85"' in (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert '__version__ = "0.10.85"' in (RAIZ / "src/etlmaster/__init__.py").read_text(
        encoding="utf-8"
    )
    assert "## Estado (0.10.85)" in (RAIZ / "README.md").read_text(encoding="utf-8")
