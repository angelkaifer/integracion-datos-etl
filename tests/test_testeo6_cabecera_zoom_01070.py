"""Testeo 6, punto 19: cabecera fija que tapa a zoom >200%.

Reproducido: a 200% la barra+franja fijas ocupaban más de media
pantalla y a 300% toda. Con poco ancho o poca altura dejan de ser
fijas y todo se alcanza con scroll, sin scroll horizontal.
"""

from pathlib import Path

INTERFAZ = (Path(__file__).parent.parent / "src/etlmaster/interfaz.html").read_text(
    encoding="utf-8"
)


def test_cabecera_no_fija_con_poco_ancho_o_altura():
    assert "@media (max-width:1100px),(max-height:600px)" in INTERFAZ
    assert ".barra,.franja{position:static}" in INTERFAZ


def test_sin_scroll_horizontal_global():
    assert "html,body{overflow-x:clip}" in INTERFAZ
