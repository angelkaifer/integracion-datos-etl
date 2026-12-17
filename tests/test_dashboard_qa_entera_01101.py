"""F2-4/Extra QA entera 0.11.100: banda larga recorta % pagado.

Con la banda de persistencia larga en 2 líneas (periodo Todo;
categoria = Hogar; importe desde 150; buscador «Sevilla»;
comparar con Alimentación) la tarjeta ¿% pagado? medía
clientHeight 70 < scrollHeight 76 a 1366×768 y la segunda
línea de la nota se cortaba. Causas: el texto de la banda era
texto suelto en el flex y «Entendido» envolvía a una segunda
fila de botones (banda de 58 px), y la nota compacta heredaba
el interlineado de 16 px del cuerpo (~17 px por línea).

Corrección en tres capas, sin esconder texto ni bajar de
24 px: texto de la banda en span flexible con los botones en
su fila, nota compacta con su propio tamaño e interlineado, y
celda que sube lo justo si una tarjeta compacta recorta con
cualquier banda/filtros (el panel crece declarado largo en
vez de cortar). Parcial no es corregido: estos tests fijan la
corrección de Desarrollo; el cierre lo decide la QA ciega
entera. La evidencia visual va en capturas.
"""

import math
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(encoding="utf-8")
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
CAPA = HTML.split("F2-4/Extra QA entera 0.11.100: banda de persistencia larga")[1]


def test_banda_larga_texto_flexible_botones_en_su_fila():
    # El texto va en su span; como texto suelto envolvía
    # «Entendido» a una segunda fila de botones.
    assert "'<span class=\"aviso-filtros-texto\">' +" in JS
    assert "escapar(puestos.join(\"; \")) + \"</span>\"" in JS
    # Botones en la fila, texto envolviendo en su hueco, sea
    # cual sea el largo de la banda; en estrecha sí envuelven.
    assert "flex-wrap:nowrap;line-height:1.18" in CAPA
    assert ".aviso-filtros-texto{flex:1 1 auto;min-width:0;" in CAPA
    assert "overflow-wrap:anywhere" in CAPA
    assert "@media (max-width:700px){" in CAPA
    assert ".aviso-filtros-texto{flex:1 1 100%}" in CAPA
    # Sigue visible con Quitar/Entendido y anunciada.
    assert "De la vez anterior (guardado automático): " in JS
    assert "data-quitar-filtros>Quitar filtros</button>" in JS
    assert "data-entendido-filtros>Entendido</button>" in JS
    assert 'role="status"' in JS


def test_nota_compacta_con_su_propio_interlineado():
    # Sin heredar los 16 px del cuerpo: cada línea de nota
    # medía ~17 px en vez de ~12 y el % pagado no cabía.
    assert ".dashboard-lienzo.compacto .indicador-nota{" in CAPA
    assert "font-size:.68em;line-height:1.12" in CAPA
    assert ".indicador-resumen{font-size:1em}" in CAPA


def test_celda_sube_si_una_tarjeta_compacta_recorta():
    # Cualquier banda/filtros: si scrollHeight supera a
    # clientHeight en compacto, la celda sube el déficit
    # repartido por el alto de la pieza y el panel crece
    # declarado largo en vez de esconder texto.
    assert "function subidaPorRecorte(zona, filasPrimera)" in JS
    # D9 re-QA 0.11.102: el déficit mide también el desborde visible
    assert "pieza.scrollHeight - pieza.clientHeight, desborde" in JS
    assert "Math.ceil((deficit + 2) / alto)" in JS
    # El caso QA: déficit 6 en pieza de alto 2 -> celda +4.
    assert math.ceil((76 - 70 + 2) / 2) == 4
    assert "const subida = subidaPorRecorte(zona, filasPrimera);" in JS
    assert "celda = Math.min(celdaMaxima, celda + subida);" in JS
    # Medir sin la transición de GridStack: a mitad de
    # animación el mismo déficit se sumaba en cada vuelta.
    assert 'zona.classList.add("ajustando-celda");' in JS
    assert ".dashboard-lienzo.ajustando-celda .grid-stack-item{" in CAPA
    assert "transition:none!important" in CAPA
    # El aviso de panel largo se redeclara asentado el alto.
    assert "requestAnimationFrame(() => declararUnaPantalla(zona));" in JS
    # Un cambio de alto de filtros menor también recalcula.
    assert "Math.abs(altoBarra - PD.filtrosAltoPrevio) >= 4" in JS


def test_version_0_11_101():
    assert 'version = "0.11.110"' in (
        RAIZ / "pyproject.toml"
    ).read_text(encoding="utf-8")
    assert '__version__ = "0.11.110"' in (
        RAIZ / "src/etlmaster/__init__.py"
    ).read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.110" in HTML
