"""Corrección 2 Grupo 4 F3 tras la re-QA acotada de 0.11.124.

Re-QA: 11 juzgados = 9 cumple + 2 parcial de vecino + 0 defecto.
Parciales: 1) detalle G3/punto 17, la nota larga de alcance en
columna de ~153 px aplastaba la tabla de la pieza a ~3 px;
2) recarga/punto 14, con chip Sevilla el aviso al reentrar decía
«comparar resto frente a Cádiz» mientras resumen y cifra decían
«Sevilla frente a Cádiz». Solo G4/vecinos, esencia E3A/C intacta.
Desarrollo no declara 0/0/0: cierre solo con re-QA acotada a los
2 parciales + vecinos y QA entera del grupo en 0/0/0.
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


def test_nota_larga_del_detalle_baja_a_su_fila_sin_aplastar_tabla():
    # El texto servidor con otra categoría es largo de verdad
    # (alcance declarado, punto 11): no se acorta ni se esconde.
    salida, arranque, piezas = _panel()
    comp = {"modo": "categoria", "columna": "provincia",
            "valor": "Cádiz", "elegida": "Sevilla"}
    detalle = calcular_pieza_arranque(
        piezas["arranque-detalle"], salida, arranque["perfil"],
        "todo", comparacion=comp)
    assert detalle["extras"]["totales_filtrado"]["filas"] == 8
    assert "8 de 24 filas" in detalle["resumen"]
    assert "Filas de provincia = Sevilla" in detalle["resumen"]
    assert len(detalle["resumen"]) > 90
    # Marcada larga en el pintado y a fila completa en el CSS:
    # la tabla deja de ser la única que encoge.
    assert "resumen-detalle-largo" in JS
    assert "resumenVisible.length > 90" in JS
    assert (".detalle-herramientas:has(.resumen-detalle-largo)"
            in HTML)
    assert ".resumen-detalle-largo{" in HTML
    assert "flex:0 0 calc(100% + 9.5rem)" in HTML


def test_nota_corta_del_detalle_queda_como_cerro_g3():
    # Sin comparación el resumen no pasa el umbral: ni clase
    # larga ni fila extra robada a la tabla (vecino G3).
    salida, arranque, piezas = _panel()
    detalle = calcular_pieza_arranque(
        piezas["arranque-detalle"], salida, arranque["perfil"],
        "todo")
    assert detalle["extras"]["totales_filtrado"]["filas"] == 24
    assert len(detalle["resumen"]) <= 90


def test_aviso_reentrada_deriva_lado_como_el_resumen():
    # Una sola derivación: elegida guardada, resto elegido ("")
    # o propias del chip/filtro sin guardar.
    assert "function ladoComparacionAplicada(comparacion, filtros)" in JS
    assert 'if (comparacion.elegida === "") return "resto";' in JS
    assert "elegidasDeColumna(filtros, comparacion.columna)" in JS
    # Resumen de barra y aviso de reentrada usan el helper; el
    # aviso ya no compone «resto» sin derivar del chip.
    assert "ladoComparacionAplicada(aplicada, filtros)" in JS
    assert "ladoComparacionAplicada(\n          comparacion, definicion().filtros || [])" in JS
    assert '(comparacion.elegida ? comparacion.elegida : "resto")' not in JS


def test_chip_sevilla_sin_elegida_guardada_cifra_es_sevilla():
    # Lo que el aviso debe decir: con cruce Sevilla y comparación
    # sin elegida guardada frente a Cádiz en abr, la cifra vigente
    # es Sevilla (240 frente a 180), no el resto.
    salida, arranque, piezas = _panel()
    comp = {"modo": "categoria", "columna": "provincia",
            "valor": "Cádiz"}
    cruce = [{"columna": "provincia", "valores": ["Sevilla"],
              "origen": "cruce"}]
    datos = calcular_pieza_arranque(
        piezas["arranque-medida"], salida, arranque["perfil"],
        "2026-04", filtros_extra=cruce, comparacion=comp)
    assert datos["valor"] == 240
    assert datos["comparacion"]["valor_anterior"] == 180
    # Y sin chip la misma comparación guardada es resto: quitar
    # el chip sigue pasando a resto, coherente con lo guardado.
    sin_chip = calcular_pieza_arranque(
        piezas["arranque-medida"], salida, arranque["perfil"],
        "2026-04", comparacion=comp)
    assert sin_chip["valor"] == 390
    assert sin_chip["comparacion"]["valor_anterior"] == 180


def test_version_01125():
    assert __version__ == "0.11.263"
    assert "dashboard.js?v=0.11.263" in HTML
