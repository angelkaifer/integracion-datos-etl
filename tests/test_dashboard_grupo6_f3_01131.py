"""Corrección 2 Grupo 6 F3 Accesibilidad tras QA final 0.11.130.

QA final entera: 16 = 14 cumple + 2 parcial + 0 defecto.
Parcial 6: la pastilla de la guía minimizada tapa «De dónde
sale» y «Pantalla completa» de «¿% pagado?» al tabular a
1366×768 (la excepción de Angel cubre solo la guía expandida
temporal). Parcial 10: el chip E1A en tema oscuro se lee
«Filtro activo: provincia =» sin «Sevilla», porque el valor en
<strong> heredaba var(--titulo) casi blanco sobre el crema del
chip. Solo G6, sin elemento visual nuevo. Desarrollo no declara
0/0/0: cierre solo con re-QA acotada de parciales + vecinos y
QA entera en 0/0/0.
"""

from pathlib import Path

from etlmaster import __version__

RAIZ = Path(__file__).resolve().parents[1]
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(
    encoding="utf-8")
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(
    encoding="utf-8")


def _trozo(inicio, fin, texto=JS):
    return texto.split(inicio, 1)[1].split(fin, 1)[0]


def test_chip_e1a_valor_hereda_color_del_chip():
    # Parcial 10: el strong del valor hereda el marrón del chip
    # en claro y oscuro; la regla va tras .dashboard-contexto
    # strong (misma especificidad, gana por orden) y cubre la
    # fila elegida E1A, que comparte fondo crema.
    assert ".chip-cruce strong,.cruce-elegida strong{color:inherit}" \
        in HTML
    assert HTML.index(".dashboard-contexto strong{color:var(--titulo)}") \
        < HTML.index(".chip-cruce strong")
    # El chip sigue siendo el E1A decidido: crema, marrón, texto.
    assert "background:#fef3c7;color:#92400e" in HTML
    assert '" = <strong>"' in JS


def test_pastilla_minimizada_se_aparta_del_foco():
    # Parcial 6: guarda que solo actúa con la guía minimizada
    # visible y foco fuera de ella, y solo si solapa (con margen
    # para el contorno): sin solape la pastilla no salta.
    guarda = _trozo("function apartarGuiaMinimizadaDelFoco",
                    "function posicionarGuia")
    assert "!PD.guiaMinimizada" in guarda
    assert "guia.contains(foco)" in guarda
    assert "posicionarGuia(null, foco)" in guarda
    assert "if (solapa)" in guarda
    # Se escucha al tabular y al desplazar (el scroll trae el
    # foco bajo la pastilla fija), una sola vez en enlazar().
    enlazar = _trozo("function enlazar()", "function alEntrarDashboard")
    assert 'document.addEventListener("focusin"' in enlazar
    assert "apartarGuiaMinimizadaDelFoco" in enlazar
    assert 'window.addEventListener("scroll"' in enlazar
    assert "passive: true" in enlazar


def test_elemento_enfocado_intocable_en_rama_minimizada():
    # El foco concreto entra como intocable duro en la rama
    # minimizada aunque no sea botón/select/input (tarjeta
    # [tabindex], summary), con 6 px de margen; sin parámetro la
    # colocación de siempre (expandida incluida) no cambia.
    assert "function posicionarGuia(destacada, elementoFoco)" in JS
    rama = _trozo("if (PD.guiaMinimizada) {",
                  "zona.classList.remove(\"guia-minimizada\")")
    assert "elementoFoco && !zona.contains(elementoFoco)" in rama
    assert "cajaFoco.left - 6" in rama
    assert "controles.push" in rama
    # Las recolocaciones existentes siguen sin pasar foco.
    assert JS.count("posicionarGuia(null, foco)") == 1


def test_version_01131():
    assert __version__ == "0.11.131"
    assert "dashboard.js?v=0.11.131" in HTML
