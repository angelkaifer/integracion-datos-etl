"""Corrección 5 Grupo 1 F3 tras QA final entera de 0.11.116
(0.11.119).

Alcance 15 = 14 cumple + 1 parcial (8) + 0 defectos + 0 no
cumple. Solo el parcial: con el rango vacío, Tab desde «Importe
hasta» no avanzaba nunca (5-6 Tabs, foco ahí) y comparar quedaba
inalcanzable por Tab hacia adelante. Desarrollo no declara
0/0/0: cierre solo con QA entera del grupo 15/15 en 0/0/0.
"""

from pathlib import Path

from etlmaster import __version__

RAIZ = Path(__file__).resolve().parents[1]
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(
    encoding="utf-8")
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")


def _selector_destino():
    return JS.split("const selectorDestinoBarra")[1].split(
        "if (!barra.dataset.destinoRangoEnlazado)")[0]


def _tab_rango():
    return JS.split('} else if (evento.key === "Tab") {')[1].split(
        'barra.querySelectorAll("[data-filtro-limpiar]")')[0]


def test_p8_selector_destino_conoce_toda_la_barra():
    selector = _selector_destino()
    # La causa: el resumen de comparar es el siguiente tras
    # «hasta» con el rango vacío (sin «Sin filtrar» en el DOM) y
    # no tenía selector: Tab con preventDefault no enfocaba a
    # nadie y el foco quedaba atrapado en «hasta».
    assert 'datos.compararResumen !== undefined' in selector
    assert '"[data-comparar-resumen]"' in selector
    # Inventario entero de enfocables de la barra.
    for atributo in ("data-filtro-rango-desde",
                     "data-filtro-rango-hasta", "data-filtro-panel",
                     "data-filtro-categoria-boton", "data-filtro-limpiar",
                     "data-quitar-filtro", "data-comparar-modo",
                     "data-comparar-objetivo", "data-comparar-categoria",
                     "data-comparar-cancelar", "data-comparar-aplicar",
                     "data-quitar-filtros", "data-entendido-filtros",
                     "data-quitar-cruce"):
        assert atributo in selector
    # Casillas de categoría distinguidas por su value: comparten
    # dataset con el id del filtro.
    assert "datos.filtroCategoria" in selector
    assert '\'"][value="' in selector


def test_p8_tab_avanza_siempre_red_de_seguridad():
    tab = _tab_rango()
    # Sin destino en la barra (rango último control), el Tab
    # sigue fuera de ella como haría el navegador.
    assert "document.querySelectorAll" in tab
    assert "checkVisibility" in tab
    # Si guardarRango no movió el foco y el destino sigue en el
    # DOM, se enfoca tal cual; el equivalente repintado del
    # campo cuenta como seguir en el campo.
    assert "destino.isConnected" in tab
    assert "sigueEnCampo" in tab
    assert "destino.focus({ preventScroll: true })" in tab
    # Sin aplicar intermedio indebido: el gesto sigue pasando
    # por guardarRango (desde↔hasta difiere, salir aplica el
    # gesto entero, vacío igual a vigente no recalcula).
    assert "guardarRango(id, selectorDestinoBarra(destino || entrada)" in tab


def test_p8_enter_y_sin_filtrar_intactos():
    # Enter confirma en el propio campo; «Sin filtrar» sigue
    # con activación única y foco a «desde».
    assert 'guardarRango(id, null,' in JS
    assert "enlazarActivacion(boton, () => {" in JS
    assert "PD.rangoSinAplicar.delete(boton.dataset.filtroLimpiar)" in JS


def test_version_01117():
    assert __version__ == "0.11.119"
    assert 'version = "0.11.119"' in (
        RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.119" in HTML
