"""Etapa 4 «Salida e informes», sin mención al banco de R en su nombre."""

from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
INTERFAZ = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")


def test_etapa_4_salida_e_informes_en_ui_y_docs():
    assert 'data-etapa="salida">4 · Salida e informes</button>' in INTERFAZ
    assert '<p class="pastilla-etapa">4 · Salida e informes</p>' in INTERFAZ
    assert 'salida: "4 · Salida e informes"' in INTERFAZ
    assert "Salida de datos" not in INTERFAZ
    for ruta in ("README.md", "docs/presentacion.html"):
        texto = (RAIZ / ruta).read_text(encoding="utf-8")
        assert "Salida e informes" in texto, ruta
        assert "Salida de datos" not in texto, ruta
    for guia in (RAIZ / "docs/guias").glob("*.md"):
        assert "Salida de datos" not in guia.read_text(encoding="utf-8"), guia
