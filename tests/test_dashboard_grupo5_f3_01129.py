"""Corrección Grupo 5 F3 Componer tras primera QA ciega 0.11.128.

QA ciega: 17 = 11 cumple + 5 parcial + 1 defecto. Defecto 16:
foco en BODY tras añadir propuesta, quitar y Guardar y salir.
Parciales: 3 mover (flecha salta de fila y desplaza la copia,
flecha abajo no mueve, arrastre de canal sin mover, arrastre de
copia soltando +180 px aterriza con hueco enorme); 6 modificar
(repinta ajenos y origen provincia a canal sin declarar
descasado con cruce); 13 clic en mapa en edición cruza
Andalucía; 15 «Failed to fetch» no llano al copiar; 17
repintado entero al modificar. Solo G5, esencia intacta.
Desarrollo no declara 0/0/0: cierre solo con re-QA acotada de
los puntos corregidos + vecinos y QA entera del grupo en 0/0/0.
"""

from pathlib import Path

from etlmaster import __version__
from etlmaster.dashboard_arranque import filtros_para_pieza

RAIZ = Path(__file__).resolve().parents[1]
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(
    encoding="utf-8")
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(
    encoding="utf-8")


def _trozo(inicio, fin):
    return JS.split(inicio, 1)[1].split(fin, 1)[0]


def test_error_en_llano_sin_failed_to_fetch():
    # Parcial 15: un único ayudante traduce el fallo; el detalle
    # del servidor solo se enseña si es un 4xx llano, nunca el
    # «Failed to fetch» del navegador ni un 5xx crudo.
    ayudante = _trozo("function detalleErrorLlano",
                      "async function guardarSesion")
    assert "estadoHttp < 500" in ayudante
    assert "la aplicación no ha respondido" in ayudante
    # Solo aparece en comentarios que explican la causa, nunca
    # como texto que se enseña: ningún mensaje lo concatena.
    for linea in JS.splitlines():
        if "Failed to fetch" in linea:
            assert "«Failed to fetch»" in linea
            assert "mensaje(" not in linea and "anunciar(" not in linea
    # Guardar dice qué falló, que la composición sigue y cómo
    # reintentar; al guardar por fin, el aviso se va.
    assert "Tu composición sigue en pantalla, sin perder nada" in JS
    assert "PD.errorGuardado = true" in JS
    assert 'mensaje("mensaje-informes", "", "exito")' in JS
    # Copiar (y duplicar/borrar/versiones) igual de llano.
    assert "Tu panel sigue como estaba en pantalla" in JS
    assert "copiar el panel a otro proyecto" in JS


def test_editando_ningun_gesto_cruza():
    # Parcial 13: guarda central en ponerCruce y anuncio propio
    # en el clic del mapa; «Filtrar» geo fuera en edición como
    # «Filas», «Ver» se queda.
    poner = _trozo("function ponerCruce",
                   "function filtrosQueRecortanDetalle")
    assert "if (PD.editando)" in poner
    assert "Editando no se filtra" in JS
    assert "!PD.editando" in JS
    assert "data-geo-filtrar" in JS


def test_foco_tras_componer_nunca_body():
    # Defecto 16: añadir enfoca la tarjeta nueva, quitar la que
    # ocupa su sitio y salir de edición el «Editar» visible.
    assert "function mostrarPiezaNueva" in JS
    assert "destino.scrollIntoView" in JS
    quitar = _trozo("function quitarPieza", "function enlazarPiezas")
    assert "focus({ preventScroll: true })" in quitar
    salir = _trozo("function salirEdicion", "function pintarPestanas") \
        if "function pintarPestanas" in JS else JS.split(
            "function salirEdicion", 1)[1][:4000]
    assert 'data-menu-dashboard="editar"' in salir
    # El recálculo de la recién añadida no devuelve el foco a BODY:
    # restaurarFoco reconoce la tarjeta sustituta.
    restaurar = JS.split("function restaurarFoco", 1)[1][:3000]
    assert "tabIndex" in restaurar or "data-pieza" in restaurar


def test_modificar_solo_repinta_la_pieza():
    # Parciales 6/17: guardarModificar no pasa por cambiar()
    # (lienzo entero); foto de deshacer, mutar, repintar solo
    # esa pieza y recalcular solo ella.
    modificar = JS.split("async function guardarModificar", 1)[1]
    modificar = modificar.split("function entrarEdicion", 1)[0]
    # Sin llamada a cambiar(): solo se le nombra en el comentario
    # que explica por qué ya no se usa.
    for linea in modificar.splitlines():
        if "cambiar(" in linea:
            assert "cambiar() repintaba" in linea
    assert "fotoParaDeshacer()" in modificar
    assert "repintarPieza(" in modificar
    assert "recalcularAfectadas([piezaId]," in modificar


def test_descasado_con_cruce_en_servidor_y_cliente():
    # Parcial 6: la exclusión del cruce propio exige seguir
    # desglosando por su columna, en servidor y en el espejo
    # del cliente; el anuncio declara el descasado y el recasado.
    interaccion = {"filtros_extra": [{
        "origen": "cruce", "pieza_origen": "barras",
        "columna": "provincia", "valor": "Sevilla"}]}
    casada = {"id": "barras", "opciones": {"arranque": {
        "columna": "provincia", "rol": "desglose"}}}
    descasada = {"id": "barras", "opciones": {"arranque": {
        "columna": "canal", "rol": "desglose"}}}
    otra = {"id": "canal", "opciones": {"arranque": {
        "columna": "canal", "rol": "desglose"}}}
    # Casada: enseña su reparto entero, el cruce no le recorta.
    assert filtros_para_pieza(interaccion, casada) == []
    # Descasada: el cruce le aplica como a las demás (520/260).
    assert len(filtros_para_pieza(interaccion, descasada)) == 1
    assert len(filtros_para_pieza(interaccion, otra)) == 1
    # Sin columna de desglose (tendencia origen) se excluye como
    # siempre: no hay descasado que declarar.
    tendencia = {"id": "barras", "opciones": {"arranque": {
        "rol": "tendencia"}}}
    assert filtros_para_pieza(interaccion, tendencia) == []
    assert "(!receta.columna || receta.columna === cruce.columna)" in JS
    assert "también le aplica" in JS
    assert "vuelve a desglosar" in JS or "de nuevo" in JS


def test_mover_flecha_y_arrastre_aterrizan_donde_manda():
    # Parcial 3 teclado: mover/redimensionar en la rejilla viva
    # con update, corridas declaradas y borde anunciado.
    assert "PD.rejilla.update(item, destino)" in JS or \
        "PD.rejilla.update(elemento, destino)" in JS
    assert "piezas que estorbaban se han corrido" in JS
    assert "; deshacer lo devuelve" in JS
    assert "ya está en el borde" in JS or "en el borde" in JS
    # Arrastre: sin auto-desplazar la página al arrastrar.
    assert "scroll: false" in JS
    # El asa nueva de una pieza repintada se re-engancha al
    # arrastre (la de canal no movía tras el recálculo).
    repintar = _trozo("function repintarPieza", "function ponerCruce")
    assert "dragEls" in repintar
    # Soltar sobre otra pieza aterriza ahí corriendo a las que
    # estorban, declarado, con el foco en el asa.
    assert "Pieza movida donde la soltaste" in JS
    assert "arrastreInicio" in JS


def test_version_01129():
    assert __version__ == "0.11.129"
    assert "dashboard.js?v=0.11.129" in HTML
