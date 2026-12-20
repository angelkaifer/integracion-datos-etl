"""Corrección Grupo 1 F3 tras primera QA ciega 0.11.113 (0.11.113).

Matriz de 15 puntos: 9 cumple + 6 parcial (3, 4, 6, 7, 8 y 15).
Desarrollo no declara 0/0/0: eso es la re-QA acotada a parciales
y vecinos, y el cierre exige QA del grupo entero.
"""

from pathlib import Path

from etlmaster import __version__

RAIZ = Path(__file__).resolve().parents[1]
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(
    encoding="utf-8")
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
CAPA = HTML.split("0.11.113")[1]


def test_p3_panel_categoria_sobre_tarjetas_y_destacada():
    # La pieza destacada por la guía va a z 85: el contexto (88) y
    # el panel (89) quedan por encima, guía (90) y desplegables
    # (92) siguen por encima del contexto.
    assert ".dashboard-contexto{position:relative;z-index:88}" in CAPA
    assert ".filtro-categoria-panel{z-index:89}" in CAPA
    assert "z-index:85" in HTML


def test_p4_rango_un_gesto_y_error_declara_lo_puesto():
    bloque = JS.split("const guardarRango")[1].split(
        'barra.querySelectorAll("[data-filtro-rango-desde]')[0]
    # Moverse entre desde/hasta no aplica a medias.
    assert "destinoMismoGrupo" in bloque
    # El error dice qué filtro sigue puesto tras las cifras.
    assert "Sigue puesto el filtro anterior" in bloque
    assert "Sigue sin filtrar por" in bloque
    assert "las cifras que ves son" in bloque
    # Salir del grupo aplica el gesto entero (focusout diferido con
    # el foco real, sin aplicar por el focusout espurio del change).
    assert 'addEventListener("focusout"' in JS
    assert "PD.rangoSinAplicar.has(id)" in JS


def test_p6_actualizando_vive_en_estado_no_solo_en_dom():
    assert "actualizando: new Map()" in JS
    bloque = JS.split("function htmlPieza")[1].split(
        "function pintarGraficos")[0]
    assert "PD.actualizando.has(pieza.id)" in bloque
    assert 'aria-busy="true"' in bloque
    assert "marca-actualizando" in bloque
    recalculo = JS.split("async function recalcularAfectadas")[1].split(
        "function aplicarInteraccion")[0]
    assert "PD.actualizando.set(id, secuencia)" in recalculo
    # Una respuesta superada no desmarca lo de la última (carrera).
    assert "PD.actualizando.get(id) > secuencia" in recalculo
    # Cambiar de proyecto no hereda marcas (ids repetidos).
    assert JS.count("PD.actualizando.clear()") >= 2


def test_p7_aviso_rango_flota_sin_desplazar():
    assert ".dashboard-filtros .filtro-rango-error{position:fixed" in CAPA
    assert "var(--aviso-fondo)" in CAPA
    # role=alert y aria-describedby se conservan en el HTML del filtro.
    assert 'class="filtro-rango-error" role="alert"' in JS
    assert "aria-describedby" in JS


def test_p8_foco_tras_error_y_sin_filtrar():
    bloque = JS.split("const guardarRango")[1].split(
        'barra.querySelectorAll("[data-filtro-rango-desde]')[0]
    # Sin destino, el foco queda en el campo que confirmó, nunca
    # salta al otro campo.
    assert "campoOrigen" in bloque
    assert 'entrada === "hasta"' not in bloque
    # «Sin filtrar» desaparece al repintar: foco al desde del grupo.
    limpiar = JS.split("[data-filtro-limpiar]")[1]
    assert "data-filtro-rango-desde" in limpiar[:1400]
    assert "desde.focus" in limpiar[:1400]


def test_p15_barra_con_chip_sin_truncar_y_pastilla_sin_tapar():
    # Anchos del texto entero, no recortes: periodo y comparar
    # crecen respecto a la compactación que truncaba (7.4/7.6rem).
    assert "width:13.4rem;min-width:13.4rem" in CAPA
    assert "width:9.6rem;min-width:9.6rem" in CAPA
    assert "width:3.6rem" in CAPA
    # Chip E1A intacto: texto y ámbar de Angel.
    assert "Filtro activo: " in JS
    assert ".chip-cruce{display:inline-flex" in HTML
    assert "background:#fef3c7;color:#92400e" in HTML
    # La pastilla elige sitio por solape con controles, sobre el
    # contexto o justo encima, nunca sobre el lienzo.
    guia = JS.split("function posicionarGuia")[1].split(
        "if (PD.guiaMinimizada)")[1].split(
        "zona.classList.remove")[0]
    assert "solapeControles" in guia
    assert "topContexto - altoP - 8" in guia


def test_version_01113():
    assert __version__ == "0.11.263"
    assert 'version = "0.11.263"' in (
        RAIZ / "pyproject.toml").read_text(encoding="utf-8")
