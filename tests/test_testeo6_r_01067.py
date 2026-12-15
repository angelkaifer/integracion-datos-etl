"""Testeo 6, puntos 9 y 10: aviso de R explicado y botón visible.

Angel veía el aviso de que falta R sin explicación en ningún lado y
solo el botón de comprobar. Ahora la explicación en llano va
junto al aviso (Ajustes y pieza del banco) y el enlace oficial de
CRAN para descargar la última versión de R y «Comprobar R» se ven
desde el principio y en cada aviso de falta de R.
"""

from pathlib import Path

INTERFAZ = (Path(__file__).parent.parent / "src/etlmaster/interfaz.html").read_text(
    encoding="utf-8"
)


def test_enlace_oficial_y_comprobar_r_visibles_desde_el_principio():
    assert "Descargar la última versión de R desde CRAN (sitio oficial)" in INTERFAZ
    assert 'id="comprobar-r">' in INTERFAZ
    assert "Instalación automática de R" not in INTERFAZ
    assert "iniciar.bat" in INTERFAZ


def test_explicacion_llana_junto_al_aviso_en_ajustes():
    for texto in (
        "Qué significa este aviso: falta R",
        "programa estadístico gratuito y opcional",
        "Sin R sigue funcionando todo lo demás",
        "descarga la última versión de R desde\n          CRAN (sitio oficial)",
        "ETLMaster no lo instala automáticamente",
        "copia\n          local de iniciar.bat",
    ):
        assert texto in INTERFAZ, texto


def test_explicacion_en_la_pieza_que_espera_a_r():
    for texto in (
        "R es el programa estadístico gratuito y opcional con el que esta",
        "sin él no se inventa ningún",
        "«Comprobar R»",
        "En Docker, R debe ",
        "estar en el contenedor o usarse la copia local",
    ):
        assert texto in INTERFAZ, texto
