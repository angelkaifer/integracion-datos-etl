"""Corrección 3 Grupo 4 F3 tras la re-QA2 de 0.11.125.

Re-QA2: 12 juzgados = 9 cumple + 3 parcial de vecino + 0 defecto.
Parciales: 1) detalle con resto frente a Cádiz y «Ver todas las
filas (16)», tabla aplastada a 32 px solo cabecera; 2) buscador
del detalle con comparación, la nota de alcance desaparecía al
buscar y «Total de lo visible» quedaba semitapada por arriba;
3) vista ampliada, Escape no salía pese a «(Esc)». Solo
G4/vecinos, esencia E3A/C intacta. Desarrollo no declara 0/0/0:
cierre solo con re-QA acotada a los 3 parciales + vecinos y QA
entera del grupo en 0/0/0.
"""

from pathlib import Path

from etlmaster import __version__
from etlmaster.dashboard_arranque import calcular_pieza_arranque
from test_dashboard_grupo4_f3_01124 import _panel

RAIZ = Path(__file__).resolve().parents[1]
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(
    encoding="utf-8")
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(
    encoding="utf-8")


def test_detalle_resto_nota_larga_y_ver_todas_sin_aplastar_tabla():
    # Cuentas a mano F3: resto frente a Cádiz = 16 filas, 1.260 €;
    # el diálogo ya cuadraba, era maqueta de herramientas.
    salida, arranque, piezas = _panel()
    comp = {"modo": "categoria", "columna": "provincia",
            "valor": "Cádiz", "elegida": ""}
    detalle = calcular_pieza_arranque(
        piezas["arranque-detalle"], salida, arranque["perfil"],
        "todo", comparacion=comp)
    assert detalle["extras"]["totales_filtrado"]["filas"] == 16
    assert len(detalle["resumen"]) > 90
    # Con nota larga el total encoge en la fila del buscador y
    # «Ver todas» se queda en esa fila: herramientas en 2 filas,
    # la tabla deja de pagar la diferencia.
    assert "0.11.126" in HTML
    assert (".detalle-herramientas:has(.resumen-detalle-largo)\n"
            "  .total-visible{flex:1 1 0;min-width:0;"
            "line-height:1.4}") in HTML
    assert (".detalle-herramientas:has(.resumen-detalle-largo)\n"
            "  .pieza-detalle{flex:0 0 auto}") in HTML


def test_buscador_no_esconde_nota_de_alcance_ni_tapa_total():
    # Sevilla frente a Cádiz: 8 filas, 780 €; buscar «Online»
    # dentro son 4 filas y 520 € (cuentas F3), con el alcance de
    # la comparación declarado en la pieza mientras se busca.
    salida, arranque, piezas = _panel()
    comp = {"modo": "categoria", "columna": "provincia",
            "valor": "Cádiz", "elegida": "Sevilla"}
    detalle = calcular_pieza_arranque(
        piezas["arranque-detalle"], salida, arranque["perfil"],
        "todo", comparacion=comp)
    assert detalle["extras"]["totales_filtrado"]["filas"] == 8
    assert "8 de 24 filas" in detalle["resumen"]
    # Ya no se oculta la nota con texto en el buscador.
    assert "resumenDetalle.hidden = Boolean(estadoDetalle.buscado)" \
        not in JS
    assert "resumenDetalle.hidden = false" in JS
    # El total, en la fila del buscador con alto de línea legible,
    # no queda semitapado bajo la caja.
    assert "line-height:1.4}" in HTML


def test_escape_sale_de_ampliada_antes_que_la_guia():
    # La guía de primera visita nace visible y consumía Escape:
    # salir de la ampliada va antes en el manejador, con anuncio
    # como el botón; sin ampliada, Escape sigue sin saltar la guía.
    salida_ampliada = JS.index(
        'if (document.querySelector(".pieza-dashboard.vista-ampliada")) {\n'
        '          salirPantallaCompleta();\n'
        '          anunciar("Has salido de la vista ampliada.");')
    guia = JS.index('const guia = $("dashboard-guia");',
                    salida_ampliada)
    assert salida_ampliada < guia
    assert "if (guia && !guia.hidden) return;" in JS
    assert "Salir de pantalla completa (Esc)" in JS


def test_vecino_sin_comparacion_sin_nota_larga_ni_regla_nueva():
    # Sin comparación el resumen no pasa el umbral: ni clase larga
    # ni la regla nueva de herramientas (G3 cerrado, cabecera + 4
    # filas como antes).
    salida, arranque, piezas = _panel()
    detalle = calcular_pieza_arranque(
        piezas["arranque-detalle"], salida, arranque["perfil"],
        "todo")
    assert detalle["extras"]["totales_filtrado"]["filas"] == 24
    assert len(detalle["resumen"]) <= 90


def test_version_01126():
    assert __version__ == "0.11.126"
    assert "dashboard.js?v=0.11.126" in HTML
