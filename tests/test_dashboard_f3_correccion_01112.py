"""Corrección QA entera F3 0.11.111 (0.11.112): 1 defecto + 3 parciales.

G1 defecto: «Entendido» no cerraba el aviso «De la vez anterior»
y la barra crecía 44→122/127 px (óvalo de 353 px con chip)
desplazando el lienzo al recargar con filtros. G1 parcial: el
banner de error persistía tras un recálculo correcto. G2
parcial: selección E1A sin resaltado/atenuado claro en barras
ECharts, dispersión y tendencia. G4 parcial: comparar crecía la
barra a 93 px, desplazaba el lienzo y truncaba la nota con
scroll horizontal. Desarrollo no declara 0/0/0: eso es la QA
ciega entera.
"""

from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(
    encoding="utf-8")
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")


def test_g1_entendido_cierra_con_enter_espacio_y_raton():
    # Ancla en la búsqueda del botón: el selector destino del
    # rango (0.11.120) nombra antes [data-entendido-filtros].
    bloque = JS.split('querySelector("[data-entendido-filtros]")')[1]
    assert "enlazarActivacion(botonEntendido" in bloque[:600]
    assert "PD.avisoFiltrosVisto = clavePuestos" in bloque[:600]
    # Quitar filtros y Aplicar comparar, la misma activación real.
    assert "enlazarActivacion(botonQuitarFiltros" in JS
    assert "enlazarActivacion(aplicarComparar" in JS


def test_g1_aviso_flota_y_barra_altura_estable():
    # El aviso va fuera del flujo: recargar con filtros no crece
    # la barra ni desplaza el lienzo, y no hay óvalo que aplaste
    # el texto en una columna.
    bloque = HTML.split("0.11.112")[1]
    assert ".dashboard-filtros .aviso-filtros-persistidos{" in bloque
    assert "position:fixed" in bloque
    assert "border-radius:1rem" in bloque
    assert "con-aviso" in JS and "con-comparar-extra" in JS
    assert ".dashboard-filtros.con-comparar-extra" in bloque
    assert "overflow:visible" in bloque


def test_g1_banner_error_muere_al_recalcular_bien():
    bloque = JS.split("async function recalcularAfectadas")[1]
    bloque = bloque.split("function aplicarInteraccion")[0]
    assert "No se ha podido recalcular" in bloque
    assert 'mensaje("mensaje-informes", "", "exito")' in bloque


def test_g2_e1a_en_barras_dispersion_tendencia_y_teclado():
    # DOM del equivalente de teclado: elegida/atenuadas con clase.
    bloque = JS.split("function htmlCruceTeclado")[1]
    assert "hayElegida" in bloque[:1200]
    assert "cruce-elegida" in bloque[:1200]
    assert "cruce-atenuada" in bloque[:1200]
    assert ".cruce-teclado-opcion.cruce-elegida" in HTML
    assert ".cruce-teclado-opcion.cruce-atenuada{opacity:.45}" in HTML
    # ECharts: resto más atenuado, dispersión elegida más grande.
    assert "opacity: 0.22" in JS
    assert "symbolSize: estilo.opacity === 1 ? 15 : 8" in JS
    # Tendencia: punto del periodo elegido grande y ámbar, resto
    # atenuado y línea atenuada; con «todo» no se marca nada.
    assert "esPeriodoElegido" in JS
    assert "symbolSize: 13" in JS
    assert "periodoElegido" in JS


def test_g4_comparar_sin_desplazar_ni_truncar():
    bloque = HTML.split("0.11.112")[1]
    assert ".dashboard-filtros .comparar-dashboard{" in bloque
    assert "flex:1 1 15rem" in bloque
    assert ".dashboard-filtros .comparar-ayuda{" in bloque
    assert "overflow-wrap:anywhere" in bloque
    # Sin scroll horizontal en la barra compacta.
    assert "overflow-x:auto" not in bloque.split(
        ".cruce-teclado:focus-within")[0]


def test_version_01112():
    assert 'version = "0.11.263"' in (
        RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert '__version__ = "0.11.263"' in (
        RAIZ / "src/etlmaster/__init__.py").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.263" in HTML
