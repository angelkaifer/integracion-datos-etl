"""Corrección Grupo 3 F3 tras la primera QA de 0.11.121.

Primera QA: 14 = 11 cumple + 3 parcial (5, 9, 12) + 0 defecto.
Solo Grupo 3, pieza más chica a más grande. Desarrollo no
declara 0/0/0: cierre solo con re-QA acotada a 5, 9, 12 +
vecinos y QA entera del grupo 14/14 en 0/0/0.
"""

from pathlib import Path

from etlmaster import __version__

RAIZ = Path(__file__).resolve().parents[1]
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(
    encoding="utf-8")
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
BLOQUE = JS.split("function filtrosQueRecortanDetalle")[1].split(
    "function textoComparacionCategoria")[0]


def test_p12_error_detalle_en_llano_sin_texto_tecnico():
    # Sin red no llega «Failed to fetch» y un 500 no enseña su
    # detail crudo: solo el detalle llano de un rechazo 4xx del
    # servidor; el resto se dice en llano qué comprobar.
    assert "error.estadoHttp < 500" in BLOQUE
    assert "la aplicación no ha respondido" in BLOQUE
    assert 'escapar(error.message)' not in BLOQUE
    assert '"No se ha podido bajar al detalle: " + error.message' \
        not in BLOQUE


def test_p12_reintento_dentro_del_dialogo():
    # Reintentar sin cerrar y reabrir, conservando buscador y
    # orden pedidos (estadoDetalle no se reinicia), con el foco
    # en el botón al fallar y de vuelta al buscador al lograrlo.
    assert "data-reintentar-detalle" in BLOQUE
    assert "Volver a intentarlo" in BLOQUE
    assert "await pintar();" in BLOQUE
    assert "botonReintento.focus" in BLOQUE


def test_p9_dialogo_declara_filtros_vigentes():
    # Declaración bajo el título, puesta antes de la respuesta
    # (también buscando o en error): periodo, categoría, rango
    # y cruce que de verdad recortan estas filas.
    assert 'id="detalle-cifra-filtros"' in HTML
    assert "Con los filtros puestos: " in BLOQUE
    assert "Sin filtros puestos en la barra." in BLOQUE
    assert 'puestos.push("periodo: "' in BLOQUE
    assert "datos.tipo_filtro === \"categoria\"" in BLOQUE
    assert "datos.tipo_filtro === \"rango\"" in BLOQUE
    assert "interaccionActual().cruce" in BLOQUE


def test_p9_no_declara_filtros_que_no_recortan():
    # Espejo del servidor: el cruce nacido en esta pieza no se
    # le aplica a ella (geo/mapa aparte) y el periodo de la
    # barra no manda cuando la cifra trae el suyo (tendencia).
    assert "cruce.pieza_id === pieza.id" in BLOQUE
    assert 'receta.rol !== "geo"' in BLOQUE
    assert 'receta.subtipo !== "mapa"' in BLOQUE
    assert "if (contexto && contexto.periodo) continue;" in BLOQUE
    assert 'seleccion === "todo"' in BLOQUE


def test_p5_clic_fuera_cierra_con_vuelta_de_foco():
    # Clic fuera cierra como Escape (misma vuelta de foco del
    # evento close), solo si la pulsación empieza y termina
    # fuera: seleccionar texto dentro y soltar fuera no cierra.
    assert "fueraDeDialogo" in BLOQUE
    assert "pulsacionFuera && fueraDeDialogo(evento)" in BLOQUE
    assert "dialogo.close();" in BLOQUE
    assert "PD.detalleOrigenFoco" in BLOQUE


def test_p5_foco_tab_atrapado_sin_escapar():
    # Trampa en el documento (si el foco ya escapó a «Saltar al
    # contenido», el keydown no llega al diálogo): Tab desde el
    # último o desde fuera vuelve al primero, Shift+Tab desde
    # el primero va al último, y ningún focusin fuera sobrevive
    # con la ventana abierta.
    assert 'dialogo.ownerDocument.addEventListener("keydown"' in BLOQUE
    assert 'evento.key !== "Tab" || !dialogo.open' in BLOQUE
    assert "evento.shiftKey" in BLOQUE
    assert 'dialogo.ownerDocument.addEventListener("focusin"' in BLOQUE
    assert "dialogo.contains(evento.target)" in BLOQUE


def test_version_01122():
    assert __version__ == "0.11.122"
    assert 'version = "0.11.122"' in (
        RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.122" in HTML
