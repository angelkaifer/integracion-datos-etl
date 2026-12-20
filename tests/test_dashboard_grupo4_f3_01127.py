"""Corrección 4 Grupo 4 F3 tras la re-QA3 de 0.11.126.

Re-QA3: 16 juzgados = 15 cumple + 1 parcial de vecino + 0 defecto.
Parcial: ordenar por importe dentro del resto frente a Cádiz
ordena bien, pero el sufijo «· ordenado por importe de menor a
mayor» crece el total a 3 líneas (herramientas 84 → 100 px) y en
primera sesión (pieza 164 px) la tabla vuelve a quedar aplastada
a 32 px, solo cabecera; nota y total enteros, la tabla paga.
Solo G4/vecinos, esencia E3A/C intacta. Desarrollo no declara
0/0/0: cierre solo con re-QA acotada a este parcial + vecinos y
QA entera del grupo en 0/0/0.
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


def test_tabla_detalle_con_suelo_cabecera_mas_una_fila():
    # Cuentas a mano F3: resto frente a Cádiz = 16 filas, 1.260 €;
    # el orden y las cifras ya cuadraban, era maqueta: la
    # envoltura, único hijo flexible con min-height:0, pagaba todo
    # crecimiento de las herramientas (ordenar/buscar/nota larga).
    salida, arranque, piezas = _panel()
    comp = {"modo": "categoria", "columna": "provincia",
            "valor": "Cádiz", "elegida": ""}
    detalle = calcular_pieza_arranque(
        piezas["arranque-detalle"], salida, arranque["perfil"],
        "todo", comparacion=comp)
    assert detalle["extras"]["totales_filtrado"]["filas"] == 16
    assert len(detalle["resumen"]) > 90
    # Suelo de cabecera + 1 fila entera en la tabla del detalle,
    # compacto y no compacto, fuera de edición y de ampliada.
    assert "0.11.127" in HTML
    assert (".pieza-dashboard:has(.detalle-herramientas)"
            ":not(.vista-ampliada):not(:fullscreen)\n"
            "  .pieza-cuerpo>.tabla-envoltura{min-height:4rem}") in HTML
    assert (".dashboard-lienzo.compacto:not(.editando)\n"
            "  .pieza-dashboard:has(.detalle-herramientas)"
            ":not(.vista-ampliada):not(:fullscreen)\n"
            "  .pieza-cuerpo>.tabla-envoltura"
            "{min-height:3.125rem}") in HTML


def test_ordenar_o_buscar_reajusta_la_celda_sin_aplastar():
    # Con el suelo, si las herramientas crecen la pieza recorta de
    # verdad: la subida de celda lo detecta también por el fondo
    # de la envoltura y pintar filas del detalle (ordenar, buscar,
    # limpiar) pide el reajuste; nota y total no se recortan.
    assert '".pieza-cuerpo>.tabla-envoltura")' in JS
    pintar = JS.index("function pintarFilasDetalle")
    reajuste = JS.index(
        "requestAnimationFrame(() =>\n"
        "        ajustarCeldaLienzo($(\"dashboard-lienzo\")));", pintar)
    assert pintar < reajuste
    # En ampliada/pantalla completa sobra alto: no se toca la
    # celda de detrás al buscar dentro de la ampliada.
    guarda = JS.index(
        'if (!tarjeta.classList.contains("vista-ampliada") &&',
        pintar)
    assert guarda < reajuste
    # El sufijo de orden sigue entero en el total: no se acorta
    # texto para ganar alto.
    assert '" · ordenado por " + nombreOrdenLlano(' \
        'estado.orden.columna)' in JS


def test_vecinos_sin_comparacion_y_elegida_sin_regla_de_nota():
    # Sin comparación el resumen no pasa el umbral y con elegida
    # Sevilla son 8 filas/780 €: el suelo no cambia su geometría
    # (la envoltura ya mide más) ni reabre la nota larga.
    salida, arranque, piezas = _panel()
    sin_comp = calcular_pieza_arranque(
        piezas["arranque-detalle"], salida, arranque["perfil"],
        "todo")
    assert sin_comp["extras"]["totales_filtrado"]["filas"] == 24
    assert len(sin_comp["resumen"]) <= 90
    comp = {"modo": "categoria", "columna": "provincia",
            "valor": "Cádiz", "elegida": "Sevilla"}
    sevilla = calcular_pieza_arranque(
        piezas["arranque-detalle"], salida, arranque["perfil"],
        "todo", comparacion=comp)
    assert sevilla["extras"]["totales_filtrado"]["filas"] == 8


def test_version_01127():
    assert __version__ == "0.11.263"
    assert "dashboard.js?v=0.11.263" in HTML
