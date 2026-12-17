"""Corrección 3 Grupo 1 F3 tras re-QA acotada 0.11.114 (0.11.115).

Alcance 14 = 13 cumple + 1 parcial (15). Solo el parcial restante:
la guía expandida tapaba entero el botón-resumen «Comparar» y
parte del chip (primera visita, recarga y combo duro) y el
objetivo inválido no se declaraba con texto en llano dentro de la
ventana. Desarrollo no declara 0/0/0: cierre solo con QA entera
del grupo 15/15 en 0/0/0.
"""

from pathlib import Path

from etlmaster import __version__

RAIZ = Path(__file__).resolve().parents[1]
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(
    encoding="utf-8")
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")


def test_p15_guia_expandida_puntua_todos_los_controles():
    guia = JS.split("function posicionarGuia")[1].split(
        "function pintarGuia")[0]
    expandida = guia.split('zona.classList.remove("guia-minimizada")')[1]
    # Todos los controles visibles entran en la puntuación, no
    # solo tarjetas: cabecera, barra, filtros, chip, resumen,
    # ventana de comparar y botones de piezas.
    assert '"button, select, input, a[href], label, .chip-cruce"' in (
        expandida)
    # Un sitio que tape un control pierde contra cualquier sitio
    # libre; entre libres manda destacada/piezas como siempre.
    # Desde 0.11.120 el solape que manda es el duro: controles +
    # avisos flotantes enteros (corrección 4, parcial 15).
    assert "solapeDuro > mejorAncho.solapeDuro" in expandida
    assert "solape(x, y, rect) * 50" in expandida
    # Candidatos también por bordes de intocable: el hueco entre
    # filas de controles no se pierde por el paso de la rejilla.
    assert "acotarX(caja.right + 2)" in expandida
    assert "acotarY(caja.top - alto - 2)" in expandida
    # Adopta forma solo si con 560 no hay sitio libre (desde
    # 0.11.120 la escalera baja a 300: en vista paso 4 a 380
    # tapaba un botón del detalle y a 300 hay sitio).
    assert "[560, 500, 440, 380, 340, 300]" in expandida
    assert "mejor.solapeDuro === 0" in expandida
    # Evidencia medible del solape con controles.
    assert "dataset.solapeControles" in expandida
    # Esencia intacta: opaca adaptativa, sin «Saltar», Minimizar.
    assert "data-guia-saltar" not in JS
    assert "data-guia-minimizar" in JS
    assert 'zona.style.width = "min(560px, 94vw)"' in expandida


def test_p15_guia_se_recoloca_expandida_al_repintar():
    pintar = JS.split("function pintarFiltros()")[1].split(
        "function declararUnaPantalla")[0]
    # Recoloca visible minimizada o expandida (chip, recarga,
    # combo duro mueven chip y resumen bajo la guía).
    assert "guiaVisible" in pintar
    assert "recolocarGuia" in pintar
    assert "destacarGuia(paso[2], false)" in pintar
    assert "posicionarGuia(null)" in pintar


def test_p15_objetivo_invalido_texto_en_llano_dentro():
    # Texto visible en la ventana con role=alert y campo marcado.
    assert 'class="comparar-error" role="alert"' in JS
    assert 'id="error-comparar-objetivo"' in JS
    assert 'aria-describedby="error-comparar-objetivo"' in JS
    assert "compararErrorObjetivo" in JS
    # Vacío y texto se declaran distinto, en llano.
    assert "el campo está vacío" in JS
    assert "no es una cifra: pon el " in JS
    # No aplica ni cierra ni pierde lo escrito; foco al campo.
    invalido = JS.split("if (!Number.isFinite(objetivo))")[1].split(
        "if (!indicadores.length)")[0]
    assert "PD.objetivoSinAplicar = entrada ? entrada.value" in invalido
    assert "anunciar(PD.compararErrorObjetivo)" in invalido
    assert "nueva.focus()" in invalido
    # Al teclear de nuevo el error se retira sin repintar; al
    # cerrar, cambiar de modo o aplicar bien, muere.
    assert JS.count('PD.compararErrorObjetivo = "";') >= 4
    # Estilo del error en la ventana (bloque 0.11.115).
    capa = HTML.split("0.11.115")[1]
    assert ".comparar-ventana .comparar-error" in capa


def test_version_01115():
    assert __version__ == "0.11.120"
    assert 'version = "0.11.120"' in (
        RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.120" in HTML
