"""Corrección 11 F8 Grupo 4 tras re-QA ciega entera 0.11.222
(13 cumple / 7 parcial (1, 3, 6, 7, 11, 13, 20) / 0 defecto;
NVDA aparte).

Fija: foco nunca BODY al ejecutar (Trabajo), retorno exacto al
recalcular y al salir con Escape de restaurar versión, atajo E
con foco en la barra de edición, calor en pantalla completa con
canal y cifra real sin NaN, series apiladas/anillo con patrón y
etiqueta directa en el segmento, opciones y «Ordenar por…»
envolviendo enteros sin solapes ≥24 px, fallo de exportación en
llano con qué hacer y foco al error, y declaración verdadera sin
afirmar corregido hasta la re-QA posterior. El recorrido en app
real va en el informe de corrección 11 (sin declarar 0/0/0).
"""
from pathlib import Path

from etlmaster import __version__

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(
    encoding="utf-8")
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(
    encoding="utf-8")
PYPROJECT = (RAIZ / "pyproject.toml").read_text(encoding="utf-8")


def test_version_011223_en_todas_partes():
    assert __version__ == "0.11.263"
    assert "dashboard.js?v=0.11.263" in HTML
    assert 'version = "0.11.263"' in PYPROJECT


def test_ejecutar_trabajo_foco_visible_util_p1_p3():
    # «Ejecutar transformación» de Trabajo no deshabilita el
    # botón enfocado (caía a BODY): aria-disabled con guarda de
    # reentrada, foco visible durante la espera y retorno exacto
    # al terminar capturando antes de ocultar «Detener».
    pintar = HTML.split("function pintarEjecucion()", 1)[1]
    pintar = pintar.split("function aplicarEjecucion", 1)[0]
    assert 'setAttribute("aria-disabled", "true")' in pintar
    assert "boton.disabled = ejecutando" not in pintar
    ejecutar = HTML.split("async function ejecutarTransformacion",
                          1)[1]
    ejecutar = ejecutar.split("async function detenerEjecucion",
                              1)[0]
    assert "boton.disabled = true" not in ejecutar
    assert 'getAttribute("aria-disabled")' in ejecutar
    aplicar = HTML.split("function aplicarEjecucion", 1)[1]
    aplicar = aplicar.split("async function ejecutarTransformacion",
                            1)[0]
    # El foco se captura ANTES de pintar (ocultar/deshabilitar
    # «Detener» echaba el foco a BODY y la comprobación llegaba
    # tarde) y vuelve visible a Ejecutar o al nodo parcial.
    assert aplicar.index("focoEnDetener") < \
        aplicar.index("pintarEjecucion();")
    assert "focoRetornoEjecucion" in HTML


def test_retorno_exacto_recalcular_y_restaurar_p1_p3():
    # El abridor repintado se resuelve por su equivalente
    # vigente (actualizar-ahora/id/accion-panel) antes que el
    # respaldo «Propuestas»: recalcular retorna a quien lo pidió.
    destino = JS.split("function destinoRetornoDialogo", 1)[1]
    destino = destino.split("function devolverFocoSinCaerEnBody",
                            1)[0]
    assert "data-actualizar-ahora" in destino
    assert "data-accion-panel" in destino
    # Al cerrar un diálogo solo se respeta un foco visible fuera
    # de él; un foco dentro del diálogo cerrado o sobre el
    # abridor oculto no cuenta como puesto (Escape en restaurar
    # versión dejaba BODY).
    abrir = JS.split("function abrirDialogoDashboard", 1)[1]
    abrir = abrir.split("function limpiarAvisoCopia", 1)[0]
    assert "esVisibleParaFoco(activo)" in abrir
    assert "dialogo.contains(activo)" in abrir
    # Vecino: «Propuestas» que se oculta estando enfocado deja
    # el foco visible en «Exportar», nunca en BODY.
    propuestas = JS.split("function pintarBotonPropuestas", 1)[1]
    propuestas = propuestas.split("function pintarPropuestas()",
                                  1)[0]
    assert "document.activeElement === boton" in propuestas
    assert '$("dashboard-exportar")' in propuestas


def test_atajo_e_foco_en_barra_edicion_p1():
    # E entra en edición con el foco en la barra de edición, no
    # se queda en «5 · Dashboard»; E editando sigue saliendo.
    entrar = JS.split("function entrarEdicion", 1)[1]
    entrar = entrar.split("function confirmarDashboard", 1)[0]
    assert "desdeAtajo" in entrar
    assert "dashboard-barra-edicion" in entrar
    atajo = JS.split('evento.key.toLowerCase() === "e"', 1)[1]
    atajo = atajo.split("else if", 1)[0]
    assert "entrarEdicion(true)" in atajo


def test_calor_pantalla_completa_cifras_reales_p6():
    # «En detalle» del calor nombra provincia · canal con la
    # cifra de extras.valor (y es el canal: Number(canal) era
    # NaN), misma cifra que resumen/tabla/HTML y sin NaN.
    detalle = JS.split("function detalleAmpliadoHtml", 1)[1]
    detalle = detalle.split("function htmlPieza", 1)[0]
    assert "mapa_calor" in detalle
    assert "extras.valor" in detalle
    assert "Number.isFinite" in detalle
    assert "sin datos" in detalle
    assert "formato_y" in detalle


def test_series_patron_y_etiqueta_directa_p7():
    # Apiladas y anillo: patrón distinto por serie/segmento y
    # etiqueta directa en el segmento además de la leyenda,
    # distinguibles en grises sin depender del color.
    assert "function patronSerie" in JS
    assert "decal" in JS
    anillo = JS.split('if (datos.tipo_grafico === "anillo") {',
                      1)[1]
    anillo = anillo.split('} else if (datos.tipo_grafico === '
                          '"dispersion"', 1)[0]
    assert "patronSerie" in anillo
    assert "label: { show: true" in anillo
    assert "param.name" in anillo
    series = JS.split("series: seriesNombres.map", 1)[1]
    series = series.split("// Sin animación", 1)[0]
    assert "patronSerie" in series
    assert "seriesName" in series
    # El techo del eje es la suma de la pila: con el mayor
    # tramo suelto la última serie quedaba recortada fuera.
    assert "suma de la pila por categoría" in JS
    # La leyenda HTML lleva el mismo patrón en su punto.
    bloque = HTML.split("corrección 11 F8 G4", 1)[1]
    assert ".anillo-punto.serie-" in bloque
    assert "repeating-linear-gradient" in bloque


def test_sin_solapes_opciones_y_ordenar_p11():
    # Opciones de la pieza envolviendo enteras en flujo (sin
    # height:0 que recortaba sus rectángulos sobre el resumen),
    # «Ver cifras exactas» en su línea ≥24 px y «Ordenar por…»
    # envolviendo entero dentro de su celda ≥24 px.
    bloque = HTML.split("corrección 11 F8 G4", 1)[1]
    assert ".cruce-teclado," in bloque
    assert "flex-wrap:wrap" in bloque
    assert "height:auto" in bloque
    assert ".boton-cifras-exactas" in bloque
    assert "min-height:24px" in bloque
    assert ".orden-detalle" in bloque
    assert "white-space:normal" in bloque
    assert "overflow-wrap:anywhere" in bloque
    # El gráfico conserva alto útil también en compacto: las
    # opciones en flujo no lo aplastan a una raya.
    assert ".dashboard-lienzo.compacto .pieza-cuerpo>" \
        ".pieza-grafico" in bloque
    assert "min-height:140px" in bloque


def test_error_exportar_en_llano_con_que_hacer_p13():
    # Sin «Failed to fetch» ni técnico: detalle llano del
    # servidor (4xx con estadoHttp) o «la aplicación no ha
    # respondido…» con qué hacer, y foco al error.
    generar = JS.split("async function exportarDocumentoPanel()",
                       1)[1]
    generar = generar.split("function enlazarExportarPanel()",
                            1)[0]
    assert "errorExportar(error.message" not in generar
    assert "detalleErrorLlano(error)" in generar
    assert "estadoHttp" in generar
    assert "No se ha podido generar" in generar
    trozo = generar.split("detalleErrorLlano(error)", 1)[1]
    assert ", true)" in trozo.split("anunciar(", 1)[0]
    # Vecinos de la misma ventana: preparación y nombre del
    # archivo tampoco enseñan el crudo.
    abrir = JS.split("async function abrirExportarPanel()",
                     1)[1]
    abrir = abrir.split("function capturarGraficoEnClaro", 1)[0]
    assert "errorExportar(error.message" not in abrir
    assert "detalleErrorLlano(error)" in abrir
    nombre = JS.split("function pintarNombrePrevistoExportar()",
                      1)[1]
    nombre = nombre.split("function actualizarBotonExportar()",
                          1)[0]
    assert "error.message" not in nombre
    assert "detalleErrorLlano(error)" in nombre


def test_declaracion_verdadera_sin_afirmar_corregido_p20():
    declaracion = HTML.split('id="declaracion-accesibilidad"', 1)[1]
    declaracion = declaracion.split("</details>", 1)[0]
    llano = " ".join(declaracion.split())
    assert "Declaración de la versión 0.11.227" in declaracion
    for criterio in ("2.4.3", "2.4.11", "1.4.1", "2.5.8",
                     "3.3.1"):
        assert criterio in declaracion
    assert "no se afirma corregido" in llano
    assert "revisión ciega entera posterior" in llano
    assert "NVDA" in declaracion
    assert "Carmen" in declaracion
    assert "no se firma el AA completo" in llano
