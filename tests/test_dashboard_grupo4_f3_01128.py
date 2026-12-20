"""Corrección 5 Grupo 4 F3 tras la QA final entera de 0.11.127.

QA final entera: 18 = 17 cumple + 1 parcial (P17) + 0 defecto.
Parcial: ventana Comparar, modo «periodo anterior» sin chip en la
barra, el select de modo medía 126 px y se leía «periodo ante»
truncado; con chip u objetivo/categoría, 346 px entero. Causa:
las capas históricas de la barra fijan [data-comparar-modo] con
especificidad 0-3-0 (max-width:7.9rem = 126,4 px sin chip; 9.6rem
con chip/aviso/extra) y la regla de la ventana C (controles al
100 %) solo tenía 0-2-1: perdía en el estado ordinario y solo
ganaba con los selectores reforzados con-chip/con-extra (0-4-0).
Con aviso sin chip ni extra quedaba a 9.6rem, también truncado.
Solo G4, esencia C intacta. Desarrollo no declara 0/0/0: cierre
solo con re-QA de P17 + vecinos y QA entera del grupo en 0/0/0.
"""

from pathlib import Path

from etlmaster import __version__

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(
    encoding="utf-8")


def test_select_modo_entero_en_todo_estado_de_la_barra():
    # La capa final da a los controles de la ventana especificidad
    # 0-3-1, que gana al 0-3-0 de las reglas de barra en todo
    # estado (sin chip, con chip, con aviso, con extra): el select
    # de modo va al ancho de la ventana y «periodo anterior» se lee
    # entero siempre, no solo con chip.
    assert "0.11.128" in HTML
    capa = HTML.split("0.11.128", 1)[1].split("</style>", 1)[0]
    assert (".dashboard-contexto .dashboard-filtros "
            ".comparar-ventana select,\n"
            ".dashboard-contexto .dashboard-filtros "
            ".comparar-ventana input{\n"
            "  width:100%;min-width:0;max-width:none;"
            "box-sizing:border-box}") in capa
    # La capa va después de las reglas de barra que recortaban y de
    # la ventana C original: es la última palabra del CSS.
    assert HTML.index("max-width:7.9rem") < HTML.index("0.11.128")
    assert HTML.index(".comparar-ventana{position:absolute") < \
        HTML.index("0.11.128")


def test_ventana_c_y_barra_intactas():
    # Esencia C: ventana flotante opaca min(92vw,380px) anclada al
    # resumen; a 1366 el select entero mide 380-32-2 = 346 px,
    # como ya se leía con chip. La barra no gana ni pierde ancho:
    # sus reglas siguen ahí para fuera de la ventana.
    assert ".comparar-ventana{position:absolute;right:0;" in HTML
    assert "width:min(92vw,380px)" in HTML
    assert ".dashboard-contexto .dashboard-filtros " \
        "[data-comparar-modo]{max-width:7.9rem}" in HTML


def test_version_01128():
    assert __version__ == "0.11.263"
    assert "dashboard.js?v=0.11.263" in HTML
