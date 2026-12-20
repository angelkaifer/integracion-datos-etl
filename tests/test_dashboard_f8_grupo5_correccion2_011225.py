"""F8 G5 corrección 2 (0.11.225): parcial P4 de la QA ciega.

La visita guiada reaparecía a Sofía tres veces en paso 1 tras
minimizar (panel nuevo y reentrada), contra «solo la primera vez»
y «sin estorbar al experto»: minimizar no se recordaba. Ahora
minimizar/terminar se recuerda por proyecto (patrón F7 D9, otra
pieza que el asistente de protección), a través de panel nuevo,
cambio de proyecto y vuelta y sesión nueva; repetirla a petición
sigue funcionando y un proyecto nuevo la recibe la primera vez.
Vecino misma pieza: el paso 1 nombra el periodo verdadero de la
cifra, no el rango entero. La oclusión temporal de la primera
visita es excepción decidida y no se toca.
"""
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from etlmaster import __version__
from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.persistencia import crear_repositorio

RAIZ = Path(__file__).resolve().parents[1]
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(
    encoding="utf-8")
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(
    encoding="utf-8")
AHORA = datetime(2026, 12, 19, 19, 0, tzinfo=UTC)
CSV = (
    "fecha,provincia,importe\n"
    "2026-11-05,Sevilla,100\n2026-11-12,Málaga,200\n"
    "2026-12-05,Sevilla,300\n2026-12-12,Málaga,400\n"
).encode()


def _servicio(tmp_path, nombre="a.db"):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/{nombre}")
    return Servicio(
        repo, retencion_cargas=0, reloj=lambda: AHORA,
        datos_dir=tmp_path / f"datos-{nombre}")


def _proyecto(servicio, nombre="Ventas tiendas"):
    pid = servicio.crear_proyecto(nombre)["id"]
    servicio.subir_fuente(pid, "ventas.csv", CSV)
    flujo = servicio.obtener_flujo(pid)
    fuente = next(n for n in flujo["nodos"] if n["tipo"] == "fuente")
    salida = f"salida-{pid[:8]}"
    servicio.guardar_flujo(pid, list(flujo["nodos"]) + [{
        "id": salida, "tipo": "salida", "accion": None,
        "fuente_id": None, "nombre": "resultado",
        "parametros": {}, "x": 600, "y": 40}], [{
        "id": f"c-{pid[:8]}", "origen_id": fuente["id"],
        "destino_id": salida, "salida": "correcta", "puerto": 0}])
    servicio.ejecutar_transformacion(pid)
    return pid


@pytest.fixture()
def entorno(tmp_path):
    servicio = _servicio(tmp_path)
    pid = _proyecto(servicio)
    yield servicio, pid, tmp_path
    servicio.detener_programador()
    servicio.repo.cerrar()


def test_version_011225():
    assert __version__ == "0.11.263"
    assert 'version = "0.11.263"' in (
        RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.263" in HTML


def test_proyecto_nuevo_recibe_la_guia(entorno):
    servicio, pid, _tmp = entorno
    tablero = servicio.dashboard(pid)
    assert tablero["guia_proyecto"] == {
        "hecha": False, "resultado": None}


def test_minimizar_se_recuerda_por_proyecto_y_panel_nuevo(entorno):
    servicio, pid, _tmp = entorno
    guardado = servicio.registrar_guia_proyecto(
        pid, {"resultado": "minimizada"})
    assert guardado == {"hecha": True, "resultado": "minimizada"}
    # Panel nuevo compuesto: nace con su bandera a False y aun así
    # el proyecto declara la guía hecha (no reaparece en paso 1).
    panel = servicio.crear_panel_arranque(pid)
    assert panel["definicion"]["arranque"][
        "primera_visita_hecha"] is False
    tablero = servicio.dashboard(pid)
    assert tablero["guia_proyecto"] == {
        "hecha": True, "resultado": "minimizada"}


def test_cambio_de_proyecto_y_vuelta_y_sesion_nueva(entorno):
    servicio, pid, tmp = entorno
    servicio.registrar_guia_proyecto(pid, {"resultado": "minimizada"})
    otro = _proyecto(servicio, "Otro proyecto")
    # El otro proyecto sí la recibe la primera vez…
    assert servicio.dashboard(otro)["guia_proyecto"]["hecha"] is False
    # …y al volver, el primero sigue sin reabrirla.
    assert servicio.dashboard(pid)["guia_proyecto"]["hecha"] is True
    # Sesión nueva: servicio nuevo sobre la misma base.
    servicio2 = _servicio(tmp)
    try:
        assert servicio2.dashboard(pid)["guia_proyecto"] == {
            "hecha": True, "resultado": "minimizada"}
    finally:
        servicio2.detener_programador()
        servicio2.repo.cerrar()


def test_terminar_tambien_y_repetir_no_duplica(entorno):
    servicio, pid, _tmp = entorno
    servicio.registrar_guia_proyecto(pid, {"resultado": "minimizada"})
    # Repetirla a petición y terminar actualiza la misma fila.
    servicio.registrar_guia_proyecto(pid, {"resultado": "terminada"})
    assert servicio.dashboard(pid)["guia_proyecto"] == {
        "hecha": True, "resultado": "terminada"}
    fila = servicio.repo.obtener_guia_proyecto_dashboard(pid)
    assert fila["resultado"] == "terminada"


def test_resultado_invalido_y_proyecto_inexistente(entorno):
    servicio, pid, _tmp = entorno
    with pytest.raises(ValueError):
        servicio.registrar_guia_proyecto(pid, {"resultado": "saltada"})
    with pytest.raises(ValueError):
        servicio.registrar_guia_proyecto(pid, {})
    with pytest.raises(ValueError):
        servicio.registrar_guia_proyecto(
            "no-existe", {"resultado": "minimizada"})
    assert servicio.dashboard(pid)["guia_proyecto"]["hecha"] is False


def test_compatibilidad_bandera_de_panel_sin_fila(entorno):
    # Quien terminó la guía en un panel antes de 0.11.225 no tiene
    # fila de proyecto: la bandera del panel basta y no reaparece
    # en panel nuevo.
    servicio, pid, _tmp = entorno
    panel = servicio.crear_panel_arranque(pid)
    definicion = panel["definicion"]
    definicion["arranque"]["primera_visita_hecha"] = True
    servicio.guardar_panel_dashboard(
        pid, panel["id"], nombre=panel["nombre"],
        definicion=definicion)
    assert servicio.repo.obtener_guia_proyecto_dashboard(pid) is None
    assert servicio.dashboard(pid)["guia_proyecto"] == {
        "hecha": True, "resultado": "terminada"}


def test_api_registra_y_dashboard_declara(entorno):
    servicio, pid, tmp = entorno
    cliente = TestClient(crear_app(servicio))
    respuesta = cliente.post(
        f"/api/proyectos/{pid}/dashboard/guia",
        json={"resultado": "minimizada"})
    assert respuesta.status_code == 200
    assert respuesta.json() == {
        "hecha": True, "resultado": "minimizada"}
    tablero = cliente.get(f"/api/proyectos/{pid}/dashboard")
    assert tablero.status_code == 200
    assert tablero.json()["guia_proyecto"]["hecha"] is True
    mala = cliente.post(
        f"/api/proyectos/{pid}/dashboard/guia",
        json={"resultado": "otra"})
    assert mala.status_code >= 400


def test_js_minimizar_y_escape_registran_por_proyecto():
    minimizar = JS.split("function minimizarGuia() {", 1)[1]
    minimizar = minimizar.split("\n  }", 1)[0]
    assert "PD.guiaMinimizada = true;" in minimizar
    assert 'registrarGuiaHecha("minimizada")' in minimizar
    # Botón y Escape pasan por el mismo camino que registra.
    assert 'conTeclado(zona.querySelector("[data-guia-minimizar]"),' \
        in JS
    assert "minimizarGuia);" in JS
    cadena = JS.split("la guía expandida es la", 1)[1]
    assert "minimizarGuia();" in cadena.split("cerrarMenus();", 1)[0]
    # Terminar registra por el mismo camino.
    terminar = JS.split("function terminarGuia() {", 1)[1]
    terminar = terminar.split("\n  }", 1)[0]
    assert 'registrarGuiaHecha("terminada")' in terminar
    # El registro es por proyecto y en silencio, con respaldo de
    # bandera de panel si el POST no llega.
    registrar = JS.split("function registrarGuiaHecha(resultado) {", 1)[1]
    registrar = registrar.split("\n  }", 1)[0]
    assert "PD.guiaHechaProyectos.add(estado.proyectoId)" in registrar
    assert '"/dashboard/guia"' in registrar
    assert "primera_visita_hecha = true" in registrar


def test_js_disparo_consulta_proyecto_y_manual_no():
    quiza = JS.split("function quizaPrimeraVisita() {", 1)[1]
    quiza = quiza.split("\n  }", 1)[0]
    assert "!guiaHechaProyecto()" in quiza
    # Repetir a petición abre sin consultar la memoria.
    abrir = JS.split("function abrirGuia(manual) {", 1)[1]
    abrir = abrir.split("\n  }", 1)[0]
    assert "guiaHechaProyecto" not in abrir
    assert "abrirGuia(true)" in JS
    # El payload siembra la memoria al pintar (sesión nueva).
    pintar = JS.split("function pintar(dashboard) {", 1)[1]
    assert "dashboard.guia_proyecto.hecha" in pintar.split(
        "pintarTodo();", 1)[0]


def test_js_paso1_nombra_periodo_verdadero_no_rango():
    pasos = JS.split("function pasosGuia() {", 1)[1]
    pasos = pasos.split("function destacarGuia", 1)[0]
    assert "frasePeriodo" in pasos
    assert "son del último periodo" in pasos
    assert "periodoElegido.etiqueta" in pasos
    # La rama con filtro ya no afirma el rango entero sobre la
    # cifra del último periodo.
    rama = pasos.split(": hayPeriodo", 1)[1].split(": rota", 1)[0]
    assert "fechas" not in rama
    assert "frasePeriodo" in rama
