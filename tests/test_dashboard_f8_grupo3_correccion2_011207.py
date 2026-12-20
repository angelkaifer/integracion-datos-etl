"""Corrección 2 F8 G3 tras re-QA ciega 0.11.206 (13 cumple/4 parcial/1 defecto).

p.11 histórico 13 meses exactos conservado, p.5 distintos al
agregar cuentan grupos de verdad, p.6 título en muestra no dice
total, p.9/p.10 rechazo 61/21 inmediato en sesión. Siembra real
200.001 por el camino de la app.
"""
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from etlmaster import __version__
from etlmaster.aplicacion import Servicio, _limite_retencion_foto
from etlmaster.persistencia import crear_repositorio
from f8_siembra_medicion import definicion_todo, sembrar_proyecto

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(
    encoding="utf-8")


@pytest.fixture(scope="module")
def entorno(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("f8g3c2")
    repo = crear_repositorio(f"sqlite:///{tmp}/f8g3c2.db")
    servicio = Servicio(repo, retencion_cargas=0, datos_dir=tmp / "datos")
    pid = sembrar_proyecto(servicio, 200_001)
    panel = servicio.crear_panel_arranque(pid)
    yield servicio, pid, panel, tmp
    servicio.detener_programador()
    repo.cerrar()


def _definicion(panel, modo=None):
    definicion = definicion_todo(panel)
    if modo:
        definicion.setdefault("arranque", {})["interaccion"] = {
            "salida_limite": modo}
    return definicion


def _recalcular(servicio, pid, panel, modo, pieza):
    respuesta = servicio.recalcular_interaccion_dashboard(
        pid, _definicion(panel, modo), [pieza])
    return next(p for p in respuesta["piezas"]
                if p["id"] == pieza)["datos"]


def test_p11_limite_retencion_es_fecha_de_negocio():
    # Hoy 19/12/2026 a media mañana: el límite es el inicio del
    # 19/11/2025 en Madrid; la foto de ese día a las 00:00 se
    # conserva y la del día anterior se retira.
    ahora = datetime(2026, 12, 19, 8, 10, tzinfo=ZoneInfo("Europe/Madrid"))
    limite = _limite_retencion_foto(ahora.astimezone(UTC))
    exacta = datetime(2025, 11, 19, 0, 0,
                      tzinfo=ZoneInfo("Europe/Madrid")).astimezone(UTC)
    assert exacta >= limite
    assert exacta - timedelta(days=1) < limite


def test_p11_foto_13_meses_exactos_se_conserva_y_compara(entorno):
    servicio, pid, panel, tmp = entorno
    foto = servicio.guardar_foto_panel(pid, panel["id"])
    hoy = datetime.now(ZoneInfo("Europe/Madrid")).date()
    total = (hoy.year * 12 + hoy.month - 1) - 13
    ano, mes = divmod(total, 12)
    exacta = datetime(ano, mes + 1, min(hoy.day, 28), 0, 0,
                      tzinfo=ZoneInfo("Europe/Madrid"))
    conexion = sqlite3.connect(tmp / "f8g3c2.db")
    conexion.execute(
        "UPDATE dashboard_fotos_panel SET tomada_en = ? WHERE id = ?",
        (exacta.astimezone(UTC).isoformat(), foto["id"]))
    conexion.commit()
    historico = servicio.listar_fotos_panel(pid, panel["id"])
    assert foto["id"] in [f["id"] for f in historico["fotos"]]
    assert "se ha retirado" not in historico["retencion"]["texto"]
    comparacion = servicio.comparar_foto_panel(pid, panel["id"], foto["id"])
    assert comparacion["foto"]["id"] == foto["id"]
    # Un día más (más de 13 meses): se retira y se declara.
    conexion.execute(
        "UPDATE dashboard_fotos_panel SET tomada_en = ? WHERE id = ?",
        ((exacta - timedelta(days=1)).astimezone(UTC).isoformat(),
         foto["id"]))
    conexion.commit()
    conexion.close()
    historico = servicio.listar_fotos_panel(pid, panel["id"])
    assert foto["id"] not in [f["id"] for f in historico["fotos"]]
    assert "más de 13 meses" in historico["retencion"]["texto"]


def test_p5_distintos_agregar_cuentan_grupos(entorno):
    servicio, pid, panel, _tmp = entorno
    datos = _recalcular(servicio, pid, panel, "agregar",
                        "arranque-distintos")
    # 12 meses x 4 provincias = 48 grupos, no 0 clientes vacíos.
    assert datos["valor"] == 48
    assert "grupos tras agregar" in datos["etiqueta"]
    assert "cliente" in datos["etiqueta"]


def test_p6_titulo_muestra_no_dice_total(entorno):
    servicio, pid, panel, _tmp = entorno
    datos = _recalcular(servicio, pid, panel, "muestra",
                        "arranque-medida")
    titulo = datos["extras"]["titulo_visible"]
    assert "en la muestra" in titulo
    assert "en total" not in titulo
    # Al agregar la suma sí es el total: el título lo sigue diciendo.
    datos = _recalcular(servicio, pid, panel, "agregar",
                        "arranque-medida")
    assert datos["valor"] == 1_100_001
    assert "en total" in datos["extras"]["titulo_visible"]


def test_p9_pieza_61_rechazo_inmediato_en_sesion():
    guarda = JS.split("function rechazoPieza61")[1].split(
        "function anadirPieza")[0]
    assert "piezas_por_panel" in guarda
    assert "quita una o parte el panel en" in guarda
    assert "No se ha añadido nada" in guarda
    assert "Qué promete ETLMaster" in guarda
    # Las tres vías que suman pieza en sesión pasan por la guarda
    # antes de añadir; cambiar propuesta sustituye y no se bloquea.
    anadir = JS.split("function anadirPieza")[1].split(
        "function idNuevo")[0]
    assert anadir.index("rechazoPieza61()") < anadir.index("cambiar(")
    duplicar = JS.split("function duplicarPieza")[1].split(
        "function compactarTrasBorrar")[0]
    assert duplicar.index("rechazoPieza61()") < duplicar.index("cambiar(")
    propuesta = JS.split("async function aceptarPropuesta")[1].split(
        "function quitarPropuesta")[0]
    assert "!propuesta.cambia && rechazoPieza61()" in propuesta


def test_p10_panel_21_rechazo_inmediato_en_sesion():
    blanco = JS.split("async function crearPanelEnBlanco")[1].split(
        "async function borrarTodoPanel")[0]
    assert "paneles_por_proyecto" in blanco
    assert "borra uno antes de" in blanco
    assert "No se ha creado nada" in blanco
    assert "Qué promete ETLMaster" in blanco
    # Rechaza antes de crear el blanco en sesión.
    assert blanco.index("guardados >= maxPaneles") < blanco.index(
        "PD.blancoSinGuardar = true")


def test_version():
    assert __version__ == "0.11.207"
    assert 'version = "0.11.207"' in (
        RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "0.11.207" in HTML
