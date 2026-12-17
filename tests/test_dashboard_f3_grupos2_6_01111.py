"""F3 grupos 2-6 (0.11.113): E1A/E2A/E3A de Angel (2026-12-17).

Grupo 2 pulsar para filtrar con selección E1A y teclado en
gráficos; grupo 3 bajar al detalle E2A desde cualquier cifra con
contexto validado en el borde; grupo 4 comparar E3A con «Antes»
entero, palabra mejor/peor y mini-tendencia; grupo 5 componer sin
perder la interacción y copiar solo composición; grupo 6 foco y
anuncios. Desarrollo no declara 0/0/0 de estos grupos: la QA
entera ciega es el grupo 7.
"""

from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(
    encoding="utf-8")
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
APLICACION = (RAIZ / "src/etlmaster/aplicacion.py").read_text(
    encoding="utf-8")
ARRANQUE = (RAIZ / "src/etlmaster/dashboard_arranque.py").read_text(
    encoding="utf-8")


def test_g2_seleccion_e1a_elegida_y_atenuada():
    assert "function claseCruce" in JS
    assert "cruce-elegida" in JS and "cruce-atenuada" in JS
    assert ".fila-con-filas.cruce-elegida" in HTML
    assert "outline:2px solid #d97706" in HTML
    # aria-pressed dice lo mismo que el color.
    assert 'aria-pressed="' in JS
    # Chip sin alto nuevo: barra compacta en una fila.
    assert ".dashboard-filtros.con-chip" in HTML
    assert "flex-wrap:nowrap" in HTML


def test_g2_teclado_en_graficos_y_tendencia_alterna():
    assert "function htmlCruceTeclado" in JS
    assert "data-cruce-periodo" in JS
    bloque = JS.split('zona.querySelectorAll("[data-cruce-periodo]")')[1]
    assert "yaPuesto" in bloque[:2200]
    assert '"Filtro quitado: todo el periodo"' in bloque[:2200]
    # Dispersión: la cifra del botón suma los puntos del mismo x.
    assert "const porX = new Map()" in JS


def test_g3_detalle_e2a_con_contexto_y_foco():
    assert "data-detalle-contexto" in JS
    assert "Filas detrás de" in JS
    assert "data-buscador-dialogo" in JS
    assert "detalleOrigenFoco" in JS
    assert "#dialogo-detalle-cifra{width:min(920px,94vw)" in HTML
    # Enter y Espacio abren el detalle, no solo el ratón.
    bloque = JS.split('zona.querySelectorAll("[data-detalle-cifra]")')[1]
    assert "enlazarActivacion(boton," in bloque[:300]


def test_g3_contexto_detalle_validado_en_el_borde():
    bloque = APLICACION.split("def detalle_interaccion_dashboard")[1]
    bloque = bloque.split("\n    def ")[0]
    assert "contexto" in bloque
    assert "raise ValueError" in bloque
    assert '"origen": "detalle"' in bloque or "'origen': 'detalle'" \
        in bloque or 'origen="detalle"' in bloque or \
        '"detalle"' in bloque


def test_g4_comparar_e3a_antes_palabra_y_mini():
    assert "comparacion-antes" in JS and "Antes " in JS
    assert "comparacion-palabra" in JS
    assert "mejor" in JS and "peor" in JS
    assert "function miniTendenciaHtml" in JS
    assert "Mini-tendencia:" in JS
    assert "_mini_tendencia_indicador" in ARRANQUE
    assert "direccion_comparacion" in ARRANQUE


def test_g6_anuncio_listo_y_atajos():
    assert 'anunciar("Dashboard listo.")' in HTML
    assert "Botón «Filas» junto a una cifra" in HTML
    assert "Mayús" in HTML
    # El foco de la pieza repintada se devuelve a su botón.
    assert "focoAntes" in JS


def test_version_01111():
    assert 'version = "0.11.117"' in (
        RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.117" in HTML
