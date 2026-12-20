"""Corrección 4 Grupo 1 F3 tras re-QA acotada 3 de 0.11.115
(0.11.120).

Alcance 14 = 13 cumple + 1 parcial (15). Solo el resto del
parcial: en la recarga con combo la guía expandida tapaba el
texto central del aviso flotante «De la vez anterior» (botones
destapados). Desarrollo no declara 0/0/0: cierre solo con QA
entera del grupo 15/15 en 0/0/0.
"""

from pathlib import Path

from etlmaster import __version__

RAIZ = Path(__file__).resolve().parents[1]
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(
    encoding="utf-8")
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")


def _guia():
    return JS.split("function posicionarGuia")[1].split(
        "function pintarGuia")[0]


def test_p15_avisos_flotantes_intocables_enteros():
    guia = _guia()
    # Inventario de avisos por debajo de la guía (z 90), texto
    # incluido: contenedor entero, no solo sus botones.
    for selector in (".aviso-filtros-persistidos",
                     ".filtro-rango-error", "#mensaje-informes",
                     ".comparar-ventana", ".filtro-categoria-panel",
                     ".filtro-aviso", ".aviso-no-encajan"):
        assert selector in guia
    # El banner vacío no retira sitio a la guía.
    assert 'el.id === "mensaje-informes"' in guia
    expandida = guia.split('zona.classList.remove("guia-minimizada")')[1]
    # Solape duro = controles + avisos; manda sobre destacada,
    # piezas y contexto, y decide la adopción de ancho menor.
    assert "const intocables = controles.concat(avisosFlotantes)" in (
        expandida)
    assert "const solapeDuro = solapeControles + solapeAvisos" in (
        expandida)
    assert "solapeDuro > mejorAncho.solapeDuro" in expandida
    assert "mejor.solapeDuro === 0" in expandida
    # Candidatos también por bordes de aviso: el hueco justo
    # encima del aviso flotante no se pierde por la rejilla.
    assert "for (const caja of intocables)" in expandida
    # Evidencia medible de ambos solapes.
    assert "dataset.solapeControles" in expandida
    assert "dataset.solapeAvisos" in expandida
    # Esencia intacta: opaca adaptativa, sin «Saltar», Minimizar.
    assert "data-guia-saltar" not in JS
    assert "data-guia-minimizar" in JS


def test_p15_minimizada_misma_vara_que_expandida():
    minimizada = _guia().split(
        'zona.classList.remove("guia-minimizada")')[0]
    # Todos los controles visibles y los avisos, no solo
    # contexto/barra (con la página desplazada tapaba la
    # cabecera diciendo solape 0).
    assert '"button, select, input, a[href], label, .chip-cruce"' in (
        minimizada)
    assert "solapeAvisosP" in minimizada
    assert "(solape + solapeAvisos) * 1000" in minimizada
    # Sin sitio libre en la banda del contexto busca por toda la
    # pantalla prefiriendo cerca del contexto.
    assert "mejorSolape + mejorSolapeAvisos > 0" in minimizada
    assert "porPantalla" in minimizada
    assert "dataset.solapeAvisos" in minimizada


def test_p15_banner_sin_repintar_recoloca_la_guia():
    # El banner puede aparecer sin repintar la barra: observador
    # sobre #mensaje-informes que recoloca la guía visible.
    observador = JS.split('const cajaMensajes = $("mensaje-informes")')[1]
    assert "new MutationObserver" in observador
    assert "posicionarGuia(null)" in observador
    assert "destacarGuia(paso[2], false)" in observador
    # Los demás avisos nacen en pintarFiltros, que ya recoloca.
    pintar = JS.split("function pintarFiltros()")[1].split(
        "function declararUnaPantalla")[0]
    assert "recolocarGuia" in pintar


def test_version_01116():
    assert __version__ == "0.11.263"
    assert 'version = "0.11.263"' in (
        RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.263" in HTML
