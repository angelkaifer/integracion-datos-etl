"""Corrección 5 F8 Grupo 4 tras re-QA ciega entera 0.11.216
(15 cumple / 5 parcial / 0 defecto; NVDA/Windows aparte).

Fija las correcciones de los parciales 2, 3, 6, 18 y 20
sin romper los 15 cumple. El recorrido en app real va en el
informe de corrección 5 y la re-QA ciega entera posterior es
separada (sin declarar 0/0/0).
"""
from copy import deepcopy
from pathlib import Path

from etlmaster import __version__
from etlmaster.aplicacion import Servicio
from etlmaster.dashboard_exportacion_html import (
    _conclusion_grafico,
    _grupos_mapa,
    _titulo_pieza,
)

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(
    encoding="utf-8")


def _datos_mapa():
    """Municipios de Málaga y Sevilla: Andalucía 5.500 €."""
    def territorio(nombre, valor, provincia_codigo, provincia):
        return {"nombre": nombre, "valor": valor, "cuantos": 10,
                "codigo": nombre, "comunidad_codigo": "01",
                "comunidad_nombre": "Andalucía",
                "provincia_codigo": provincia_codigo,
                "provincia_nombre": provincia}
    return {
        "tipo_grafico": "mapa", "columna_y": "importe",
        "puntos": [{"x": "Málaga", "y": 1500}],
        "extras": {"formato_y": "moneda", "geo": {
            "agregacion": "suma", "nivel_datos": "municipio",
            "territorios": [
                territorio("Málaga", 1500, "29", "Málaga"),
                territorio("Granada", 1500, "18", "Granada"),
                territorio("Sevilla", 1250, "41", "Sevilla"),
                territorio("Córdoba", 1250, "14", "Córdoba"),
            ]}}}


def test_version_011217():
    assert __version__ == "0.11.263"
    assert "dashboard.js?v=0.11.263" in HTML


def test_dialogos_sin_parada_body_y_e_en_viewport():
    # Catálogo y editor de aviso con la trampa del centro:
    # Tab envuelve entre controles reales, sin BODY, y vive
    # en el documento por si el foco ya cayó fuera.
    assert 'tabularSinSaltoEn(dialogo, evento)' in JS
    assert '"dialogo-catalogo-dashboard"), evento' in JS
    assert JS.count("tabularSinSaltoEn(") >= 4
    # Terminar edición con E y retornos exactos a la vista.
    salir = JS.split("async function salirEdicion", 1)[1] \
        .split("function pintarBotonEjecutar", 1)[0]
    assert "enfocarVisible(botonEditarMenu)" in salir
    devolver = JS.split("function devolverFocoSinCaerEnBody", 1)[1] \
        .split("function cerrarProcedencia", 1)[0]
    assert "enfocarVisible(destino)" in devolver


def test_resumen_mapa_nivel_real_y_miles():
    # El nivel mirado viaja a la conclusión y se nombra con
    # género y singular/plural; la cifra agrupa miles siempre.
    assert "nivel_geo: estadoGeo.nivel" in JS
    # Vecino: aria/resumen/tabla exacta nombran el título por
    # nivel mirado, no el guardado en comunidades.
    assert "function tituloVisiblePieza" in JS
    assert "tituloVisiblePieza(pieza)" in JS
    assert 'singular: "municipio"' in JS
    assert 'articulo: "el único"' in JS
    assert 'todas: "Todos los municipios"' in JS
    assert 'cada: "cada uno"' in JS
    assert 'useGrouping: "always"' in JS.split(
        "const cifra = (valor)", 1)[1][:400]


def test_nivel_visto_validado_en_la_foto():
    datos = _datos_mapa()
    visto = Servicio._nivel_visto_mapa(
        [{"pieza_id": "mapa-1", "nivel": "provincia",
          "comunidad_codigo": "01", "provincia_codigo": None}],
        "mapa-1", datos)
    assert visto["nivel"] == "provincia"
    assert visto["comunidad_nombre"] == "Andalucía"
    visto = Servicio._nivel_visto_mapa(
        [{"pieza_id": "mapa-1", "nivel": "municipio",
          "comunidad_codigo": "01", "provincia_codigo": "29"}],
        "mapa-1", datos)
    assert visto["provincia_nombre"] == "Málaga"
    # Inválido se ignora sin romper la exportación: código
    # ajeno, nivel inventado y otra pieza no sellan nada.
    assert Servicio._nivel_visto_mapa(
        [{"pieza_id": "mapa-1", "nivel": "provincia",
          "comunidad_codigo": "99"}], "mapa-1", datos) is None
    assert Servicio._nivel_visto_mapa(
        [{"pieza_id": "mapa-1", "nivel": "calle"}],
        "mapa-1", datos) is None
    assert Servicio._nivel_visto_mapa(
        [{"pieza_id": "otra", "nivel": "provincia",
          "comunidad_codigo": "01"}], "mapa-1", datos) is None
    assert Servicio._nivel_visto_mapa(None, "mapa-1", datos) is None
    # Más hondo que los datos se recorta como en el lienzo.
    datos_provincia = deepcopy(datos)
    datos_provincia["extras"]["geo"]["nivel_datos"] = "provincia"
    visto = Servicio._nivel_visto_mapa(
        [{"pieza_id": "mapa-1", "nivel": "municipio",
          "comunidad_codigo": "01", "provincia_codigo": "29"}],
        "mapa-1", datos_provincia)
    assert visto["nivel"] == "provincia"


def test_html_conserva_nivel_mirado():
    pieza = {"id": "mapa-1",
             "titulo": "¿Dónde pasa? Mapa por comunidades",
             "cifra": {"moneda": "EUR"}}
    # Mirando provincias: resumen, título y tabla/leyenda en
    # provincias con empates y miles, no en comunidades.
    datos = _datos_mapa()
    datos["extras"]["geo"]["nivel_visto"] = {
        "nivel": "provincia", "comunidad_codigo": "01",
        "comunidad_nombre": "Andalucía",
        "provincia_codigo": None, "provincia_nombre": None}
    texto = _conclusion_grafico(pieza, datos)
    assert "Málaga y Granada empatan como mayor " \
        "(1.500 € cada una)" in texto
    assert "Sevilla y Córdoba empatan como menor " \
        "(1.250 € cada una), entre 4 provincias" in texto
    assert "comunidad" not in texto
    nivel, singular, filas, _no = _grupos_mapa(pieza, datos)
    assert (nivel, singular) == ("Provincia", "provincia")
    assert filas[0] == ("Málaga", 1500.0)
    assert _titulo_pieza({**pieza, "datos": datos}) == \
        "¿Dónde pasa? Mapa por provincias"
    # Mirando municipios de Málaga: solo su ámbito, único
    # municipio en masculino, título por municipios.
    datos = _datos_mapa()
    datos["extras"]["geo"]["nivel_visto"] = {
        "nivel": "municipio", "comunidad_codigo": "01",
        "comunidad_nombre": "Andalucía",
        "provincia_codigo": "29", "provincia_nombre": "Málaga"}
    texto = _conclusion_grafico(pieza, datos)
    assert texto == "Málaga (1.500 €) es el único municipio " \
        "con datos."
    nivel, singular, filas, _no = _grupos_mapa(pieza, datos)
    assert (nivel, singular) == ("Municipio", "municipio")
    assert filas == [("Málaga", 1500.0)]
    assert _titulo_pieza({**pieza, "datos": datos}) == \
        "¿Dónde pasa? Mapa por municipios"
    # Sin sello (foto vieja): comunidades como hasta ahora.
    datos = _datos_mapa()
    texto = _conclusion_grafico(pieza, datos)
    assert "Andalucía (5.500 €) es la única comunidad " \
        "con datos" in texto


def test_declaracion_verdadera_011217():
    assert "Declaración de la versión 0.11.227" in HTML
    assert "Revisión independiente posterior" in HTML
    assert "todavía no se ha" in HTML
    assert "2.4.7 y 2.4.11" in HTML
    # NVDA pendiente, fuente tarde con simulación declarada y
    # resto de la app como hueco; no se firma AA completo.
    assert "NVDA en Windows" in HTML
    assert "4.1.2" in HTML and "4.1.3" in HTML
    assert "paso del tiempo simulado declarado" in HTML
    assert "Resto de la aplicación fuera del alcance" in HTML
    assert "no se firma el AA completo" in HTML
