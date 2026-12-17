"""Parciales re-QA entera F2 0.11.107 corregidos en 0.11.108.

Guía que no tapa piezas no enseñadas (sobre el contexto y
minimizable sin salir ni saltarla: decisión de Angel intacta),
nombres largos distinguibles por su final y resumen entero sin
scroll interno, menú Traer anclado a su botón y lenguaje llano
al ordenar. Parcial no es corregido: el cierre lo decide la
re-QA ciega sobre 0.11.108.
"""

from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(encoding="utf-8")
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")


def test_d1_guia_sobre_contexto_y_minimizable_sin_saltar():
    # Ancha y baja sobre el contexto; piezas no enseñadas pesan
    # mucho y el área tapada se mide solo sobre ellas.
    assert 'zona.style.width = "min(560px, 94vw)"' in JS
    assert "return PD.guiaPaso === 2 ? 12" in JS
    assert "esPieza && !esDestacada" in JS
    # Minimizar deja pastilla sobre el contexto y Mostrar vuelve
    # al mismo paso; no es salida ni «Saltar».
    assert "data-guia-minimizar" in JS
    assert "data-guia-mostrar" in JS
    assert "guiaMinimizada" in JS
    assert ".dashboard-guia.guia-minimizada{display:flex" in HTML
    guia = JS.split("function pintarGuia")[1].split("function terminarGuia")[0]
    assert ">Saltar<" not in guia
    assert "data-guia-saltar" not in guia
    assert "Terminar" in guia


def test_d2_nombres_largos_distinguibles_y_resumen_entero():
    # Acortado por el medio conservando el final que distingue,
    # en desglose, anillo, resumen y celda del detalle; entero
    # en title/aria/tabla exacta.
    assert "function nombreDistinguible" in JS
    assert "nombreDistinguible(punto.x, 30)" in JS
    assert "nombreDistinguible(texto, 30)" in JS
    assert "nombreDistinguible(textoCelda, 26)" in JS
    # Resumen sin tope de alto ni scroll interno.
    bloque = HTML.split("parciales re-QA entera F2 0.11.107")[1]
    assert "max-height:none;overflow:visible" in bloque


def test_d3_menu_traer_anclado_a_su_boton():
    # Traer/Editar 340 px; solo Calcular conserva 500/540 para
    # propuestas. Ancho fijado antes de medir y anclar.
    assert 'menu.id === "menu-dashboard-calcular" ? 540 : 340' in JS
    bloque = HTML.split("parciales re-QA entera F2 0.11.107")[1]
    assert "#menu-dashboard-traer{width:min(340px" in bloque
    assert "#menu-dashboard-traer select{width:100%;min-width:0" in bloque


def test_d4_orden_en_lenguaje_llano():
    assert "function nombreOrdenLlano" in JS
    assert "nombreOrdenLlano(estado.orden.columna)" in JS
    assert "nombreOrdenLlano(orden.columna)" in JS
    assert "nombreOrdenLlano(estadoDetalle.orden.columna)" in JS
    # Ningún texto visible ordena por el nombre crudo.
    assert '" · ordenado por " + estado.orden.columna' not in JS
    assert '"; ordenado por " + orden.columna' not in JS
    assert '"detalle ordenado por " + estadoDetalle.orden.columna' not in JS
