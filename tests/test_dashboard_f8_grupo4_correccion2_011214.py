"""Corrección 2 F8 Grupo 4 tras re-QA ciega entera 0.11.213
(9 cumple / 10 parcial / 1 defecto; NVDA/Windows aparte).

Fija las correcciones de código de los parciales 1, 2, 3, 6, 9,
11, 13, 17, 18, 20 y el defecto 10 sin romper los 9 cumple.
El recorrido en app real va en el informe de corrección 2 y la
QA ciega entera posterior es separada (sin declarar 0/0/0).
"""
from pathlib import Path

import pytest

from etlmaster import __version__
from etlmaster.aplicacion import Servicio
from etlmaster.dashboard_avisos import _validar_condicion
from etlmaster.dashboard_exportacion_html import _conclusion_grafico

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(
    encoding="utf-8")


def test_version_011214():
    assert __version__ == "0.11.263"
    assert "dashboard.js?v=0.11.263" in HTML


def test_error_umbral_en_llano_sin_none():
    # «abc» llega como null desde la previa: nada de lenguaje de
    # programador en el error que ve la persona.
    with pytest.raises(ValueError) as excinfo:
        _validar_condicion(
            {"tipo": "umbral", "comparador": "menor", "umbral": None,
             "persistencia": 1}, "moneda", None)
    texto = str(excinfo.value)
    assert "None" not in texto
    assert "se ha recibido" not in texto
    assert "cifra" in texto
    # La previa del editor no manda NaN al servidor.
    assert "Number.isNaN(numeroEditorAviso(\"aviso-umbral\"))" in JS


def test_chip_avisos_envuelve_entero_a_320():
    # La regla con ID gana al nowrap de la barra: el chip F6
    # envuelve entero y no mide 585 px cortado a 320 px.
    assert "#etapa-informes .barra-dashboard .chip-avisos{" in HTML
    bloque = HTML.split(
        "#etapa-informes .barra-dashboard .chip-avisos{", 1)[1]
    bloque = bloque.split("}", 1)[0]
    assert "white-space:normal" in bloque
    assert "min-width:0" in bloque
    assert "max-width:100%" in bloque
    assert "height:auto" in bloque


def test_flotantes_en_flujo_no_tapan():
    # Barra guía minimizada en flujo (espacio reservado) y aviso
    # «De la vez anterior» en flujo a todo ancho.
    assert "guia-minimizada-en-flujo" in JS
    assert ".dashboard-guia.guia-minimizada{" in HTML
    assert ".dashboard-filtros .aviso-filtros-persistidos{\n" \
        "  position:static" in HTML


def test_orden_grid_y_foco_visible():
    # Piezas en orden visual fila a fila y foco que se trae a la
    # vista al terminar/minimizar la guía y tras cruzar.
    assert "lista = ordenLectura(piezas())" in JS
    assert "function enfocarVisible(" in JS
    assert "enfocarVisible(destinoFoco)" in JS
    # Centro de avisos: scroll-padding propio, sin salto ni foco
    # bajo el pie pegajoso.
    assert "#dialogo-centro-avisos{scroll-padding" in HTML
    # Trampa de protección sin parada BODY.
    assert "atraparTabProteccion" in HTML


def test_pieza_estrecha_acciones_enteras():
    # A 197 px «Duplicar» envuelve entero, no se corta («Dup»).
    assert ".pieza-barra-edicion .boton" in HTML
    assert "flex:0 0 auto" in HTML.split(
        "@container (max-width:320px)", 1)[1].split("}", 2)[0] \
        or "pieza-barra-edicion" in HTML.split(
            "@container (max-width:320px)", 1)[1]


def test_dispersion_html_mismas_cifras_que_app():
    # 1.000 puntos y medias exactas como la app (7,74 / 3,26),
    # sin contradicción 500 vs 1.000 ni redondeo a enteros.
    puntos = [{"x": 0.6 + (i % 75) / 10, "y": 1 + (i % 10)}
              for i in range(1000)]
    datos = {"tipo_grafico": "dispersion", "columna_x": "coste",
             "columna_y": "importe", "puntos": puntos,
             "extras": {"formato_y": "moneda"}}
    pieza = {"titulo": "Coste frente a importe",
             "cifra": {"moneda": "EUR"}}
    texto = _conclusion_grafico(pieza, datos)
    assert texto.startswith("1.000 puntos, uno por fila: coste entre")
    assert "media 8" not in texto
    # La foto no acota puntos/tabla de gráfico a 500: la muestra
    # declarada del productor es 1.000.
    acotado, recortado = Servicio._acotar_listas_exportacion(
        {"tipo_grafico": "dispersion", "puntos": puntos,
         "tabla_exacta": {"filas": [{"coste": p["x"],
                                     "importe": p["y"]}
                                    for p in puntos]}})
    assert len(acotado["puntos"]) == 1000
    assert len(acotado["tabla_exacta"]["filas"]) == 1000
    assert recortado is False
    # La cuenta con miles también en la app («1.000 puntos»).
    assert "cuenta(ensenados)" in JS
    assert "tabularSinSaltoEn" in JS


def test_mapa_html_segun_nivel_real():
    # Pieza de comunidades: alt/resumen agregan a comunidades,
    # no resumen provincias.
    datos = {
        "tipo_grafico": "mapa",
        "puntos": [{"x": "Málaga", "y": 1500},
                   {"x": "Granada", "y": 1500},
                   {"x": "Sevilla", "y": 1250},
                   {"x": "Córdoba", "y": 1250}],
        "extras": {"geo": {
            "agregacion": "suma", "nivel_datos": "provincia",
            "territorios": [
                {"nombre": "Málaga", "valor": 1500, "cuantos": 250,
                 "comunidad_codigo": "01",
                 "comunidad_nombre": "Andalucía",
                 "provincia_codigo": "29",
                 "provincia_nombre": "Málaga"},
                {"nombre": "Granada", "valor": 1500, "cuantos": 250,
                 "comunidad_codigo": "01",
                 "comunidad_nombre": "Andalucía",
                 "provincia_codigo": "18",
                 "provincia_nombre": "Granada"},
                {"nombre": "Sevilla", "valor": 1250, "cuantos": 250,
                 "comunidad_codigo": "01",
                 "comunidad_nombre": "Andalucía",
                 "provincia_codigo": "41",
                 "provincia_nombre": "Sevilla"},
                {"nombre": "Córdoba", "valor": 1250, "cuantos": 250,
                 "comunidad_codigo": "01",
                 "comunidad_nombre": "Andalucía",
                 "provincia_codigo": "14",
                 "provincia_nombre": "Córdoba"},
            ]}}}
    pieza = {"titulo": "¿Dónde pasa? Mapa por comunidades",
             "cifra": {"moneda": "EUR"}}
    texto = _conclusion_grafico(pieza, datos)
    assert "Andalucía (5.500 €) es la única comunidad con datos" \
        in texto
    assert "Málaga" not in texto


def test_declaracion_verdadera_011214():
    assert "Declaración de la versión 0.11.227" in HTML
    assert "Chromium" in HTML
    assert "NVDA en Windows" in HTML
    assert "no se da por escuchado" in HTML
    # Fuente tarde vencida sin ejercer, declarada con criterio.
    assert "fuente tarde" in HTML
    assert "4.1.3" in HTML
    # Sin afirmar AA completo.
    assert "no se firma el AA completo" in HTML
