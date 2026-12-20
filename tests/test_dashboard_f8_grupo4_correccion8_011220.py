"""Corrección 8 F8 Grupo 4 tras re-QA ciega entera 0.11.219
(13 cumple / 7 parcial / 0 defecto; NVDA/Windows aparte).

Fija las correcciones de los parciales 2, 3, 6, 7, 11, 14 y 20
sin romper los 13 cumple. El recorrido en app real va en el
informe de corrección 8 y la re-QA ciega entera posterior es
separada (sin declarar 0/0/0).
"""
from pathlib import Path

from etlmaster import __version__
from etlmaster.dashboard_arranque import (
    calcular_pieza_arranque,
    perfilar_salida,
)

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(
    encoding="utf-8")
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(
    encoding="utf-8")


def test_version_011220():
    assert __version__ == "0.11.263"
    assert "dashboard.js?v=0.11.263" in HTML


def test_retorno_exacto_sin_body_p3():
    # La vía central resuelve abridor en menú cerrado al botón
    # del menú antes que cualquier respaldo genérico: historial
    # ya no cae a «Propuestas…» ni Borrar todo a BODY.
    devolver = JS.split("function devolverFocoSinCaerEnBody", 1)[1]
    devolver = devolver.split("function cerrarProcedencia", 1)[0]
    assert "destinoRetornoDialogo(previo)" in devolver
    assert devolver.index("destinoRetornoDialogo(previo)") < \
        devolver.index("dashboard-propuestas-boton")
    # Confirmar (Borrar todo y vecinos) y salir sin guardar
    # terminan por la vía central, no enfocando el nodo oculto.
    confirmar = JS.split("function confirmarDashboard", 1)[1]
    confirmar = confirmar.split("function confirmarSalirSinGuardar",
                               1)[0]
    assert "devolverFocoSinCaerEnBody(focoPrevio" in confirmar
    salir = JS.split("function confirmarSalirSinGuardar", 1)[1]
    salir = salir.split("async function salirEdicion", 1)[0]
    assert "devolverFocoSinCaerEnBody(focoPrevio" in salir
    # Tabla exacta: el selector equivalente es el del abridor
    # real, no siempre «De dónde sale».
    procedencia = JS.split("function abrirProcedencia", 1)[1]
    procedencia = procedencia.split("function detalleAmpliadoHtml",
                                    1)[0]
    assert "data-cifras-exactas" in procedencia
    assert "boton.dataset.cifrasExactas" in procedencia
    # Diálogos con abridor capturado: si ya no existe, respaldo
    # visible en vez de BODY al cerrar.
    abrir = JS.split("function abrirDialogoDashboard", 1)[1]
    abrir = abrir.split("function limpiarAvisoCopia", 1)[0]
    assert "devolverFocoSinCaerEnBody(destino" in abrir


def test_foco_en_viewport_mapa_y_detalle_p2():
    # Verificación asentado el layout: si el repintado mueve la
    # pieza, el foco enfocado vuelve a viewport; si el foco ya
    # se movió, no se roba.
    assert "function mantenerFocoEnViewport" in JS
    enfocar = JS.split("function enfocarVisible", 1)[1]
    enfocar = enfocar.split("function capturarFoco", 1)[0]
    assert "mantenerFocoEnViewport(elemento)" in enfocar
    assert "requestAnimationFrame" in enfocar
    # Bajar el mapa no casa el «Ver» genérico por dataset: el
    # foco va a la miga del nivel nuevo.
    restaurar = JS.split("function restaurarFoco", 1)[1]
    restaurar = restaurar.split("function enlazarActivacion", 1)[0]
    assert "capturado.datos.geoVer === undefined" in restaurar
    # Tras buscar en detalle y reajustar la celda, el buscador
    # enfocado se trae a la vista.
    pintar = JS.split("function pintarFilasDetalle", 1)[1]
    pintar = pintar.split("async function refrescarDetalle", 1)[0]
    assert "mantenerFocoEnViewport(document.activeElement)" in pintar


def test_fuente_tarde_region_propia_una_vez_p14():
    # Región viva propia: ni «Dashboard listo» ni la foto
    # automática pisan el anuncio de fuente tarde.
    assert 'id="anuncio-fuente-tarde"' in HTML
    assert 'aria-live="polite"' in HTML.split(
        'id="anuncio-fuente-tarde"', 1)[1][:120]
    assert "function anunciarFuenteTardePendiente" in JS
    # Al entrar, al recalcular y al pintar la cabecera con chip:
    # una vez por entrada y fuente+llegada (guarda existente).
    assert JS.count("anunciarFuenteTardePendiente()") >= 3
    assert "tardeAnunciadaEnVisita" in JS
    # La tarde ya no va pegada al anuncio de recálculo.
    recalculo = JS.split("async function recalcularAfectadas", 1)[1]
    recalculo = recalculo.split("function avisoEnHuecoPieza", 1)[0]
    assert "textoAnuncioTardePendiente" not in recalculo


def _salida_apiladas():
    filas = []
    for provincia, municipio, importe in [
            ("Málaga", "Málaga", 1500), ("Málaga", "Marbella", 1500),
            ("Sevilla", "Sevilla", 1250),
            ("Sevilla", "Dos Hermanas", 1250)]:
        filas.append({"provincia": provincia,
                      "municipio": municipio,
                      "importe": importe})
    return {
        "id": "s1", "nombre": "resultado",
        "columnas": [{"nombre": "provincia", "tipo": "texto"},
                     {"nombre": "municipio", "tipo": "texto"},
                     {"nombre": "importe", "tipo": "numero"}],
        "filas": filas, "num_filas": len(filas), "completo": True,
        "estado_datos": {"codigo": "actual",
                         "etiqueta": "✓ Ejecutado y al día"},
        "fuentes_alimentadoras": [],
    }


def test_apiladas_provincia_y_municipio_p6():
    salida = _salida_apiladas()
    receta = {"rol": "barras_apiladas", "salida_id": "s1",
              "columna": "provincia", "columna2": "municipio",
              "medida": "importe"}
    pieza = {"id": "p1", "titulo": "Pieza", "posicion": {},
             "opciones": {"arranque": receta}}
    datos = calcular_pieza_arranque(
        pieza, salida, perfilar_salida(salida), "todo")
    # Tabla exacta: segunda columna con su nombre real, no
    # «Serie», y cada fila nombra provincia y municipio.
    columnas = [c["nombre"]
                for c in datos["tabla_exacta"]["columnas"]]
    assert columnas[:2] == ["provincia", "municipio"]
    filas = {(f["provincia"], f["municipio"])
             for f in datos["tabla_exacta"]["filas"]}
    assert ("Málaga", "Marbella") in filas
    assert ("Sevilla", "Dos Hermanas") in filas
    # Pantalla completa «En detalle»: cada cifra nombra
    # provincia · municipio, no la provincia repetida.
    detalle = JS.split("function detalleAmpliadoHtml", 1)[1]
    detalle = detalle.split("function htmlPieza", 1)[0]
    assert "punto.serie" in detalle
    assert '" · "' in detalle


def test_sin_solapes_p7_p11():
    # Leyenda de series en HTML en flujo (como el anillo), sin
    # leyenda ECharts pisando etiquetas en apiladas.
    assert "leyenda-series" in JS
    assert ".leyenda-series" in HTML
    assert 'datos.tipo_grafico !== "barras_apiladas"' in JS
    # Etiquetas de tramo sin pisarse y calor dimensionado a su
    # celda, con ejes que no solapan.
    assert "labelLayout" in JS
    assert "hideOverlap: true" in JS
    assert "anchoCeldaCalor" in JS
    # Pieza estrecha: cabecera y fila del mapa envuelven enteras
    # con objetivos ≥24 px (bloque corrección 8).
    bloque = HTML.split("corrección 8 F8 G4", 1)[1]
    assert "pieza-cabecera" in bloque
    assert "mapa-fila" in bloque
    assert "min-height:24px" in bloque
    assert "white-space:normal" in bloque


def test_declaracion_verdadera_011220():
    assert "Declaración de la versión 0.11.227" in HTML
    assert "Cancelar la exportación" in HTML
    assert "sin darlos por cerrados" in HTML
    assert "afirma corregido" in HTML
    assert "Revisión independiente posterior" in HTML
    assert "todavía no se ha" in HTML
    assert "2.4.7 y 2.4.11" in HTML
    assert "2.5.8" in HTML
    # NVDA, simulaciones y resto como huecos; no se firma AA.
    assert "NVDA en Windows" in HTML
    assert "Simulación de personas" in HTML
    assert "Mari Conchi" in HTML
    assert "paso del tiempo simulado declarado" in HTML
    assert "Resto de la aplicación fuera del alcance" in HTML
    assert "no se firma el AA completo" in HTML
