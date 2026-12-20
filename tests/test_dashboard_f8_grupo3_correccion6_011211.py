"""Corrección 6 F8 G3 tras re-QA ciega 0.11.210 (16/2/0).

P1: la casa «Qué promete ETLMaster» estaba completa y enlazada
desde banda/cabecera/histórico, pero la ventana de exportar datos
con 100.001 filas solo la mencionaba sin botón dentro de la
ventana; la misma mención sin enlace vivía en los rechazos 61/21,
el histórico sin guardar y el anuncio de foto retirada. Ahora
cada aviso de límite en UI lleva botón accionable a la casa, y
desde la ventana de exportar se llega cerrándola sin exportar,
conservando formato y título al volver al mismo panel.

P11: las fotos manuales viejas se etiquetaban «foto manual, de
hoy · tomada el 19/12/2025»: «de hoy» fijo en el resumen, sin
mirar la fecha de toma. Ahora «de hoy» solo si la foto es de hoy
por fecha de negocio Europe/Madrid; antigua, «foto manual ·
tomada el …».
"""
from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path

import pytest

from etlmaster import __version__
from etlmaster.aplicacion import Servicio
from etlmaster.persistencia import crear_repositorio

RAIZ = Path(__file__).resolve().parents[1]
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(
    encoding="utf-8")
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(
    encoding="utf-8")

CSV = (
    b"fecha,canal,importe\n"
    b"2026-03-05,web,10\n"
    b"2026-03-12,tienda,20\n"
    b"2026-03-20,web,30\n"
)
# 10:00 UTC = 12:00 en Madrid (horario de verano).
AHORA = datetime(2026, 4, 10, 10, 0, tzinfo=UTC)


@pytest.fixture()
def entorno(tmp_path):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/f8g3c6.db")
    reloj = {"ahora": AHORA}
    servicio = Servicio(
        repo, retencion_cargas=0, reloj=lambda: reloj["ahora"])
    yield servicio, reloj
    repo.cerrar()


def _panel_con_foto_manual(servicio):
    pid = servicio.crear_proyecto("Tienda")["id"]
    servicio.subir_fuente(pid, "ventas.csv", CSV)
    flujo = servicio.obtener_flujo(pid)
    fuente = next(n for n in flujo["nodos"] if n["tipo"] == "fuente")
    salida_nodo = f"salida-{pid[:8]}"
    nodos = list(flujo["nodos"]) + [{
        "id": salida_nodo, "tipo": "salida", "accion": None,
        "fuente_id": None, "nombre": "resultado", "parametros": {},
        "x": 600, "y": 40}]
    servicio.guardar_flujo(pid, nodos, [{
        "id": f"c-{pid[:8]}", "origen_id": fuente["id"],
        "destino_id": salida_nodo, "salida": "correcta", "puerto": 0}])
    servicio.ejecutar_transformacion(pid)
    panel = servicio.crear_panel_arranque(pid)
    manual = servicio.guardar_foto_panel(pid, panel["id"])
    return pid, panel, manual


def test_p11_manual_de_hoy_solo_si_es_de_hoy(entorno):
    servicio, reloj = entorno
    pid, panel, manual = _panel_con_foto_manual(servicio)
    # Recién guardada: «de hoy» es verdad y se dice.
    assert manual["disparador_texto"] == "manual, de hoy"
    assert "10/04/2026" in manual["tomada_texto"]
    fotos = servicio.listar_fotos_panel(pid, panel["id"])["fotos"]
    assert fotos[0]["disparador_texto"] == "manual, de hoy"
    # Al día siguiente la misma foto ya no es de hoy: la etiqueta
    # deja de decirlo y manda su fecha de toma.
    reloj["ahora"] = datetime(2026, 4, 11, 10, 0, tzinfo=UTC)
    fotos = servicio.listar_fotos_panel(pid, panel["id"])["fotos"]
    assert fotos[0]["disparador_texto"] == "manual"
    assert "10/04/2026" in fotos[0]["tomada_texto"]
    # Doce meses después (dentro de la retención de 13) sigue
    # sin fingir «de hoy», también al comparar contra ella.
    reloj["ahora"] = datetime(2027, 4, 10, 10, 0, tzinfo=UTC)
    fotos = servicio.listar_fotos_panel(pid, panel["id"])["fotos"]
    assert fotos[0]["disparador_texto"] == "manual"
    comparacion = servicio.comparar_foto_panel(
        pid, panel["id"], manual["id"])
    assert comparacion["foto"]["disparador_texto"] == "manual"
    assert "10/04/2026" in comparacion["declaracion"]


def test_p11_fecha_de_negocio_madrid_no_utc(entorno):
    servicio, reloj = entorno
    # Hoy en Madrid: 19/12/2026 11:00 (10:00 UTC, invierno).
    reloj["ahora"] = datetime(2026, 12, 19, 10, 0, tzinfo=UTC)
    base = {
        "id": "foto-x", "disparador": "manual",
        "clave_periodo": None, "granularidad": None,
        "periodo_etiqueta": "todo el periodo",
        "tamano_bytes": 0, "agregados": [], "procedencia": {},
    }
    # Tomada el 18/12 23:30 UTC = 19/12 00:30 en Madrid: es de
    # hoy en fecha de negocio aunque en UTC sea ayer.
    de_hoy = servicio._resumen_foto_panel({
        **base,
        "tomada_en": datetime(2026, 12, 18, 23, 30, tzinfo=UTC)})
    assert de_hoy["disparador_texto"] == "manual, de hoy"
    # Tomada el 18/12 22:30 UTC = 18/12 23:30 en Madrid: ayer.
    de_ayer = servicio._resumen_foto_panel({
        **base,
        "tomada_en": datetime(2026, 12, 18, 22, 30, tzinfo=UTC)})
    assert de_ayer["disparador_texto"] == "manual"
    # La de cierre no cambia: nunca lleva «de hoy».
    cierre = servicio._resumen_foto_panel({
        **base, "disparador": "cierre",
        "tomada_en": datetime(2026, 12, 19, 9, 0, tzinfo=UTC)})
    assert cierre["disparador_texto"] == \
        "automática al cerrar el periodo"


def test_p1_ventana_exportar_enlaza_la_casa():
    pintar = JS.split("function pintarPreparacionExportar")[1].split(
        "async function abrirExportarPanel")[0]
    # Botón accionable dentro de la ventana, en la línea de datos
    # (corte 100.000) y en la de detalle PDF/PNG/HTML.
    assert 'data-que-promete-exportar="1"' in pintar
    # La constante del botón se añade en las dos ramas.
    assert pintar.count("+ botonCasaExportar") >= 2
    assert '>Qué promete ETLMaster' in pintar
    assert 'querySelectorAll("[data-que-promete-exportar]")' in pintar
    assert "abrirQuePrometeDesdeExportar" in pintar
    # Ir a la casa cierra la ventana sin exportar: no confirma,
    # no aborta una generación en curso y el foco acaba en la
    # casa, no en «Exportar» ni en BODY.
    ir = JS.split("function abrirQuePrometeDesdeExportar")[1].split(
        "function pintarPreparacionExportar")[0]
    assert "exportacionPanel.trabajando" in ir
    assert "exportacionPanel.retornoCasa" in ir
    assert "exportacionPanel.cierreAnunciado = true" in ir
    assert "dialogo.close();" in ir
    assert ir.index("dialogo.close();") < ir.index("abrirQuePromete();")
    assert "exportarDocumentoPanel" not in ir
    # Al reabrir en el mismo panel se conserva formato y título;
    # en otro panel el retorno se descarta.
    abrir = JS.split("async function abrirExportarPanel")[1].split(
        "function capturarGraficoEnClaro")[0]
    assert "exportacionPanel.retornoCasa" in abrir
    assert "retorno.panelId === PD.panel.id" in abrir
    assert "radio.checked = radio.value === formatoRetorno" in abrir
    assert "pintarPreparacionExportar(datos, conservarRetorno)" in abrir


def test_p1_rechazos_61_21_y_retirada_con_accion():
    # Ayudante único: si el texto menciona la casa, el mensaje
    # lleva botón; si no, el mensaje de siempre.
    ayudante = JS.split("function mensajeFalloLimite")[1].split(
        "function rechazoPieza61")[0]
    assert "«Qué promete ETLMaster»" in ayudante
    assert "mensajeConAccion" in ayudante
    assert "abrirQuePromete" in ayudante
    # Rechazos en sesión 61 y 21 por el ayudante, mismo texto.
    rechazo61 = JS.split("function rechazoPieza61")[1].split(
        "function anadirPieza")[0]
    assert "mensajeFalloLimite(texto);" in rechazo61
    blanco = JS.split("async function crearPanelEnBlanco")[1].split(
        "async function borrarTodoPanel")[0]
    assert "mensajeFalloLimite(texto);" in blanco
    # Rechazos del servidor en mensaje-informes (guardar,
    # duplicar/copiar, plantilla, componer) por el ayudante.
    assert JS.count("mensajeFalloLimite(") >= 6
    # Histórico sin guardar: mismo botón de la casa, enlazado por
    # enlazarBotonesHistorico como el del histórico guardado.
    historico = JS.split("async function cargarHistoricoFotos")[1] \
        .split("async function mostrarComparacionFoto")[0]
    assert 'data-que-promete="1">Qué promete ETLMaster</button>' \
        in historico
    # Anuncio de retirada al abrir: mensaje con acción a la casa,
    # con abrirQuePromete expuesto desde el panel.
    assert "abrirQuePromete" in JS.split("return { pintar,")[1]
    cargar = HTML.split("const fotosCreadas =")[1].split(
        "} catch (error) {")[0]
    assert "mensajeConAccion" in cargar
    assert "PanelDashboard.abrirQuePromete" in cargar


def test_version_correccion6():
    assert __version__ == "0.11.211"
    assert "dashboard.js?v=0.11.211" in HTML
