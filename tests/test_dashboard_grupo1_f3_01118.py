"""Corrección 6 Grupo 1 F3 tras QA final2 entera de 0.11.117
(0.11.120).

Alcance 15 = 14 cumple + 1 parcial (15) + 0 defectos + 0 no
cumple. Solo el resto del parcial: en modo edición la guía
expandida tapaba el texto del aviso ámbar de falta de R y parte
de la ayuda de edición; en el combo normal de la barra no tapaba
barra, ventana ni avisos. Desarrollo no declara 0/0/0: cierre
solo con QA entera del grupo 15/15 en 0/0/0.
"""

from pathlib import Path

from etlmaster import __version__

RAIZ = Path(__file__).resolve().parents[1]
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(
    encoding="utf-8")
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")


def _posicionar_guia():
    return JS.split("function posicionarGuia(destacada) {")[1].split(
        "function pintarGuia() {")[0]


def test_p15_avisos_fijos_intocables_como_los_flotantes():
    posicionar = _posicionar_guia()
    # La causa: la banda «Falta R» es un aviso fijo en flujo y
    # solo pesaba 2 como tarjeta blanda; en edición taparla salía
    # barato frente a tapar piezas y la guía cubría su texto.
    # Ahora entra en la misma lista dura que los flotantes de la
    # corrección 4, que no regresan.
    for selector in (".aviso-filtros-persistidos",
                     ".filtro-rango-error", "#mensaje-informes",
                     ".comparar-ventana", ".filtro-categoria-panel",
                     ".filtro-aviso", ".aviso-no-encajan",
                     "#dashboard-banda-r", ".aviso-r-cabecera",
                     ".dashboard-barra-edicion > .suave",
                     "#dashboard-estado-sesion",
                     "#dashboard-una-pantalla", "#dashboard-guardado",
                     ".pieza-aviso"):
        assert selector in posicionar
    # El solape duro sigue mandando sobre destacada/piezas y el
    # ancho menor solo entra sin sitio libre, declarado en
    # dataset sin maquillar.
    assert "const intocables = controles.concat(avisosFlotantes)" \
        in posicionar
    assert "solapeDuro === 0" in posicionar
    # Escalera de anchos hasta 300 y menor solape duro global:
    # en vista paso 4 a 380 tapaba un botón del detalle y a 300
    # hay sitio; en edición sin sitio libre queda el menor
    # solape declarado, con los avisos a 0.
    assert "[560, 500, 440, 380, 340, 300]" in posicionar
    assert "mejorAncho.solapeDuro < mejor.solapeDuro" in posicionar
    assert "dataset.solapeAvisos" in posicionar
    assert "dataset.solapeControles" in posicionar


def test_p15_banda_r_al_aparecer_recoloca_la_guia():
    # La banda puede aparecer sin repintar filtros (refresco del
    # estado de R desde la cabecera): la guía visible se recoloca
    # para no quedar sobre su texto, expandida o minimizada.
    banda = JS.split("function pintarBandaR() {")[1].split(
        "function pintarContexto() {")[0]
    assert "recolocarGuiaVisible()" in banda
    recolocar = JS.split("function recolocarGuiaVisible() {")[1].split(
        "function posicionarGuia(destacada) {")[0]
    assert "PD.guiaMinimizada" in recolocar
    assert "destacarGuia(paso[2], false)" in recolocar


def test_p15_esencia_guia_intacta():
    # Opaca sin «Saltar» y Escape no salta: sin esencia nueva.
    guia = JS.split("function pintarGuia() {")[1].split(
        "function terminarGuia")[0]
    assert "data-guia-saltar" not in guia
    assert ">Saltar</button>" not in guia
    assert "data-guia-minimizar" in guia


def test_version_01118():
    assert __version__ == "0.11.122"
    assert 'version = "0.11.122"' in (
        RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.122" in HTML
