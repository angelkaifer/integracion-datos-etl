"""Testeo 6, puntos 9 y 10: aviso de R explicado y botón visible.

Angel veía el aviso de que falta R sin explicación en ningún lado y
solo el botón «Comprobar de nuevo». Ahora la explicación en llano va
junto al aviso (Ajustes y pieza del banco) y el botón «Instalación
automática de R» se ve desde el principio y en cada aviso de falta
de R; en Docker sigue visible, no promete lo imposible y al
pulsarlo explica el camino (iniciar.bat).
"""

from pathlib import Path

INTERFAZ = (Path(__file__).parent.parent / "src/etlmaster/interfaz.html").read_text(
    encoding="utf-8"
)


def test_boton_instalacion_automatica_visible_desde_el_principio():
    assert 'id="instalar-r">\n            Instalación automática de R</button>' in INTERFAZ
    assert 'id="instalar-r" hidden' not in INTERFAZ
    # Solo se oculta con R listo, nunca por defecto ni en Docker:
    # en Docker el botón explica el camino de iniciar.bat.
    assert 'estadoR.entorno === "docker"' in INTERFAZ
    assert "iniciar.bat" in INTERFAZ


def test_explicacion_llana_junto_al_aviso_en_ajustes():
    for texto in (
        "Qué significa este aviso: falta R",
        "programa estadístico gratuito y opcional",
        "Sin R sigue funcionando todo lo demás",
        "se descarga\n          de CRAN (sitio oficial)",
        "sin permisos de administrador",
        "arranca la copia de iniciar.bat",
    ):
        assert texto in INTERFAZ, texto


def test_explicacion_en_la_pieza_que_espera_a_r():
    for texto in (
        "R es el programa estadístico gratuito y opcional con el que esta",
        "sin él no se inventa ningún",
        "«Instalación automática de R» en este aviso",
        "en Docker hay ",
        "que hacerlo desde la copia de iniciar.bat",
    ):
        assert texto in INTERFAZ, texto
