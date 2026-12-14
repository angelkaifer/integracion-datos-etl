"""Nocturna ciclo 12: «valor p» sin cero en la tabla (0.10.86).

Diagonal analista/inmobiliaria/agencia/RRHH/integrador y piezas del
banco con R real: correlación perfecta, columna constante,
regresión perfecta, contingencia con esperados menores que 5 y
serie con tiempo repetido se explican en llano sin inventar. Pero la
tabla de resultado de correlación/regresión enseñaba la columna
«valor p» en crudo en el panel de datos: 0,00 o 7,269e-07. Ahora el
panel la enseña «< 0,001» por debajo de 0,001, como las cifras.
"""

from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
INTERFAZ = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")


def test_panel_valor_p_sin_cero():
    """formatearNumeroPanel trata la columna «valor p»."""
    assert 'columna.nombre === "valor p"' in INTERFAZ
    assert 'Number(valor) >= 0 && Number(valor) < 0.001) return "< 0,001";' in INTERFAZ


def test_version_01085():
    """Versión de la entrega en paquete, módulo y README."""
    assert 'version = "0.10.86"' in (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert '__version__ = "0.10.86"' in (RAIZ / "src/etlmaster/__init__.py").read_text(
        encoding="utf-8"
    )
    assert "## Estado (0.10.86)" in (RAIZ / "README.md").read_text(encoding="utf-8")
