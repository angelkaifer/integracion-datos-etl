"""Corrección 3 F8 Grupo 4 tras re-QA ciega entera 0.11.214
(12 cumple / 8 parcial / 0 defecto; NVDA/Windows aparte).

Fija las correcciones de los parciales 1, 2, 3, 10, 13, 14, 18
y 20 sin romper los 12 cumple. El recorrido en app real va en
el informe de corrección 3 y la re-QA ciega entera posterior
es separada (sin declarar 0/0/0).
"""
from pathlib import Path

from etlmaster import __version__
from etlmaster.dashboard_exportacion_html import (
    _conclusion_grafico,
    _grupos_mapa,
    _leyenda_grafico,
    escribir_html_panel,
)

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(
    encoding="utf-8")


def test_version_011215():
    assert __version__ == "0.11.263"
    assert "dashboard.js?v=0.11.263" in HTML


def test_flechas_laterales_tras_contenido():
    # Fijas a media altura: en Tab van tras el contenido que
    # flanquean, no tras la cabecera.
    assert HTML.index('id="flecha-etapa-anterior"') > \
        HTML.index("</main>")
    assert HTML.index('id="flecha-etapa-siguiente"') > \
        HTML.index("</main>")


def test_una_parada_tab_por_pieza_con_flechas():
    # Roving en dispersión/cruce y vecinos desglose, anillo y
    # mapa, con exploración por flechas anunciada.
    assert "data-roving-grupo" in JS
    assert "attrsRoving(grupo, indice === parada)" in JS
    assert "grupoDesglose" in JS
    assert "grupoAnillo" in JS
    assert "grupoGeo" in JS
    assert "una parada Tab y flechas para moverte" in JS
    assert "htmlAyudaRoving" in JS
    assert "ArrowRight" in JS and "__rovingTratado" in JS
    # La tabla equivalente sigue a un gesto.
    assert "Ver cifras exactas en tabla" in JS


def test_foco_visible_tras_aviso_y_en_dialogos():
    # Corrección 4 p.14: resultado visible sin role=status (el
    # anuncio va una vez por #anuncio) y foco visible al botón.
    assert 'id="aviso-editor-resultado" tabindex="-1"' in HTML
    assert "enfocarVisible(boton)" in JS
    assert "#dialogo-exportar-panel,#dialogo-aviso-editor{" in HTML
    assert "scroll-padding-bottom:6rem" in HTML
    # Enfocado fuera de viewport se centra en su diálogo.
    assert 'behavior: "instant"' in JS


def test_error_rango_en_flujo_y_foco_al_resumen():
    bloque = HTML.split(
        ".dashboard-filtros .filtro-rango-error{\n"
        "  position:static", 1)
    assert len(bloque) == 2
    # Error nuevo («abc») lleva el foco al resumen de error.
    assert "errorAhora && (previo.error" in JS
    assert "enfocarVisible(cajaError)" in JS


def test_proteccion_vuelve_al_boton_exacto():
    assert "abrirAsistenteProteccion(undefined, " \
        "evento.currentTarget)" in JS or \
        "abrirAsistenteProteccion(undefined, " \
        "evento.currentTarget)" in HTML
    assert "abridorExacto" in HTML
    assert "focoPrevio: abridorExacto" in HTML


def test_detalle_320_ordenar_envuelve():
    assert "@media (max-width:480px)" in HTML
    bloque = HTML.split("corrección 3 F8 Grupo 4", 1)[1]
    assert "table-layout:fixed" in bloque
    assert ".orden-detalle" in bloque
    assert "white-space:normal" in bloque
    # Solo la zona de tabla desplaza, declarándolo.
    assert "solo esta zona se desplaza en horizontal" in JS


def test_fuente_tarde_anunciada_una_vez_al_entrar():
    assert "textoAnuncioTardePendiente" in JS
    assert "tardeAnunciadaEnVisita" in JS
    # Corrección 8: región viva propia que el recálculo y la
    # foto automática no pisan, en vez de ir pegada a
    # «Dashboard listo».
    assert "anunciarFuenteTardePendiente" in JS
    assert 'id="anuncio-fuente-tarde"' in HTML
    assert "llega tarde: " in JS
    assert "última hora buena el " in JS
    # Texto visible y chip se conservan.
    assert "data-chip-tarde" in JS
    assert "aviso-fuente-tarde" in JS


def _datos_mapa():
    return {
        "tipo_grafico": "mapa", "columna_y": "importe",
        "puntos": [{"x": "Sevilla", "y": 7650},
                   {"x": "Madrid", "y": 7650},
                   {"x": "Barcelona", "y": 4650}],
        "extras": {"geo": {
            "agregacion": "suma", "nivel_datos": "municipio",
            "territorios": [
                {"nombre": "Sevilla", "valor": 7650, "cuantos": 100,
                 "comunidad_codigo": "01",
                 "comunidad_nombre": "Andalucía",
                 "provincia_codigo": "41",
                 "provincia_nombre": "Sevilla"},
                {"nombre": "Madrid", "valor": 7650, "cuantos": 100,
                 "comunidad_codigo": "13",
                 "comunidad_nombre": "Comunidad de Madrid",
                 "provincia_codigo": "28",
                 "provincia_nombre": "Madrid"},
                {"nombre": "Barcelona", "valor": 4650,
                 "cuantos": 100, "comunidad_codigo": "09",
                 "comunidad_nombre": "Cataluña",
                 "provincia_codigo": "08",
                 "provincia_nombre": "Barcelona"},
            ],
            "no_reconocidos": [
                {"nombre": "Narnia", "valor": 10,
                 "motivo": "no reconocido"}],
        }},
        "tabla_exacta": {
            "columnas": [{"nombre": "municipio"},
                         {"nombre": "importe"}],
            "filas": [{"municipio": "Sevilla", "importe": 7650},
                      {"municipio": "Madrid", "importe": 7650},
                      {"municipio": "Barcelona", "importe": 4650}],
        },
    }


def test_mapa_tabla_exacta_mismo_nivel_en_html():
    datos = _datos_mapa()
    pieza = {"id": "p-mapa",
             "titulo": "¿Dónde pasa? Mapa por comunidades",
             "tipo": "grafico", "datos": datos,
             "cifra": {"moneda": "EUR"},
             "posicion": {"ancho": 6}}
    nivel, singular, filas, no_rec = _grupos_mapa(pieza, datos)
    assert nivel == "Comunidad" and singular == "comunidad"
    assert ("Andalucía", 7650.0) in filas
    assert all(nombre != "Sevilla" for nombre, _ in filas)
    leyenda = _leyenda_grafico(pieza)
    assert any("Andalucía" in linea for linea in leyenda)
    assert not any(linea.startswith("Sevilla:")
                   for linea in leyenda)
    conclusion = _conclusion_grafico(pieza, datos)
    assert "Andalucía" in conclusion
    foto = {
        "proyecto": {"nombre": "QA"}, "panel": {"nombre": "Panel"},
        "exportada_texto": "19/12/2026", "zona": "Europe/Madrid",
        "contexto": {"recorte_declarado": [],
                     "interaccion": {"cruce": {
                         "columna": "canal", "valor": "Tienda",
                         "etiqueta": "Tienda",
                         "pieza_id": "otra"}}},
        "piezas": [pieza], "detalle": {}, "salidas": [],
        "avisos_datos": [], "personales": {},
    }
    documento = escribir_html_panel(foto, "Panel").decode("utf-8")
    assert "Leyenda con valores exactos por comunidades" \
        in documento
    assert "<th scope=\"col\">Comunidad</th>" in documento
    assert "Andalucía" in documento
    assert "Narnia (sin sitio en el mapa" in documento
    # Sin mezclar municipios en la tabla de comunidades.
    assert "<td>Sevilla</td>" not in documento
    # Resumen durante cruce declara el reparto filtrado.
    assert "ya va filtrado por el cruce puesto" in documento


def test_resumen_cruce_en_app_y_tabla_mapa_app():
    assert "Este reparto es el completo, sin aplicar el cruce" in JS
    assert "Este reparto ya va filtrado por el cruce puesto" in JS
    assert "function tablaExactaPieza(pieza)" in JS
    assert "al nivel que miras" in JS


def test_declaracion_verdadera_011215():
    assert "Declaración de la versión 0.11.227" in HTML
    # Fuente tarde ya recorrida con simulación declarada.
    assert "paso del tiempo simulado declarado" in HTML
    assert "no se ha ejercido todavía" not in HTML
    # NVDA pendiente con criterios y resto app hueco.
    assert "NVDA en Windows" in HTML
    assert "4.1.2" in HTML and "4.1.3" in HTML
    assert "Resto de la aplicación fuera del alcance" in HTML
    assert "no se firma el AA completo" in HTML


def test_evidencia_real_tres_arreglos():
    # La foto automática no pisa el anuncio único de fuente tarde.
    assert "no pisa el" in HTML
    assert 'previo.includes("llega tarde")' in HTML
    # Escape nativo de protección pasa por cerrar y devuelve foco.
    assert 'dialogo.addEventListener("close"' in HTML
    assert 'cerrarAsistenteProteccion("saltado")' in HTML
    # Herramientas del detalle a 320 en columna, sin aplastar.
    assert "flex-direction:column;align-items:stretch" in HTML
    # Plural correcto en tabla exacta del mapa en app.
    assert '"comunidades"' in JS
    assert 'exacta.nivel + "s, al nivel que miras"' not in JS
