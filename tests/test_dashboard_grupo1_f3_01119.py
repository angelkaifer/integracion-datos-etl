"""Corrección 7 Grupo 1 F3 tras la re-QA acotada 6 de 0.11.118
(0.11.120).

Alcance acotado 5 = 4 cumple + 1 parcial (15) + 0 defecto + 0 no
cumple. Solo la pieza del parcial: en edición, el asa de
redimensión de la pieza de tendencia tapaba la franja central de
«Siguiente»/«Minimizar» de la guía (pasos 2-3) y el clic central
con ratón no avanzaba. Desarrollo no declara 0/0/0: cierre solo
con re-QA acotada limpia y QA entera del grupo 15/15 en 0/0/0.
"""

from pathlib import Path

from etlmaster import __version__

RAIZ = Path(__file__).resolve().parents[1]
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(
    encoding="utf-8")
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
GRIDSTACK = (RAIZ / "src/etlmaster/activos/gridstack-all.js").read_text(
    encoding="utf-8")


def test_p15_asa_bajo_la_guia_en_edicion():
    # La causa: GridStack crea cada asa con z-index:100 en línea,
    # por encima de la guía (z 90), y la regla propia z-index:20
    # sin !important perdía contra el estilo en línea. El asa
    # pintaba sobre los botones de la guía en edición.
    assert 'zIndex="100"' in GRIDSTACK
    assert ".dashboard-guia{position:fixed;z-index:90" in HTML
    assert 'zona.style.zIndex = "90"' in JS
    # El arreglo más chico: la misma regla del asa en edición,
    # con !important, sin mover la guía ni tocar barra/avisos.
    # A 20 el asa sigue sobre su pieza y bajo guía (90),
    # desplegables (92) y ventanas de pieza (96).
    assert (".dashboard-lienzo.editando "
            ".grid-stack-item>.ui-resizable-handle{\n"
            "  display:block!important;z-index:20!important}") in HTML
    assert ".desplegable-flotante{z-index:92}" in HTML


def test_p15_esencia_guia_intacta():
    # Guía opaca sin «Saltar», Minimizar/Mostrar en el mismo paso
    # y sin minimizarse sola al entrar en edición: esencia de
    # Angel intacta, la guía tapando un momento no es el problema.
    guia = JS.split("function pintarGuia() {")[1].split(
        "function terminarGuia")[0]
    assert "data-guia-saltar" not in guia
    assert ">Saltar</button>" not in guia
    assert "data-guia-minimizar" in guia
    assert "data-guia-mostrar" in guia
    edicion = JS.split("function entrarEdicion() {")[1].split(
        "\n  function ")[0]
    assert "guiaMinimizada = true" not in edicion


def test_version_01119():
    assert __version__ == "0.11.122"
    assert 'version = "0.11.122"' in (
        RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.122" in HTML
