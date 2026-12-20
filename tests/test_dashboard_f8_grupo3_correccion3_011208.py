"""Corrección 3 F8 G3 tras re-QA ciega 0.11.207 (15 cumple/3 parcial).

P6 mapa con muestra declara título y cifra dentro de la pieza y el
detalle separa página (100) de muestra declarada (1.000) y reales
(200.001); P11 la purga de la foto caducada se anuncia al abrir y se
repite en el histórico, con la de 13 meses exactos conservada; P14
cabecera y alertas dicen agregado cuando agregar está elegido.
Siembra real 200.001 por el camino de la app.
"""
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from etlmaster import __version__
from etlmaster.aplicacion import Servicio
from etlmaster.persistencia import crear_repositorio
from f8_siembra_medicion import definicion_todo, sembrar_proyecto

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(
    encoding="utf-8")


@pytest.fixture(scope="module")
def entorno(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("f8g3c3")
    repo = crear_repositorio(f"sqlite:///{tmp}/f8g3c3.db")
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


def test_p6_mapa_muestra_titulo_y_declaracion_en_la_pieza(entorno):
    servicio, pid, panel, _tmp = entorno
    datos = _recalcular(servicio, pid, panel, "muestra",
                        "arranque-desglose")
    assert datos["extras"]["titulo_visible"] == (
        "¿Dónde pasa? Mapa por comunidades (en la muestra)")
    corto = datos["extras"]["resumen_corto"]
    assert "muestra declarada de 1.000 filas de 200.001 reales" in corto
    assert "no es el total" in corto
    # Al agregar el mapa enseña el total: sin declaración de muestra.
    datos = _recalcular(servicio, pid, panel, "agregar",
                        "arranque-desglose")
    assert "en la muestra" not in datos["extras"]["titulo_visible"]
    assert "muestra declarada" not in (
        datos["extras"].get("resumen_corto") or "")
    # El lienzo no pierde el «en la muestra» al pisar por nivel geo.
    geo = JS.split("const nivelGeo")[1].split("const actualizando")[0]
    assert "enMuestra" in geo
    assert '" (en la muestra)"' in geo


def test_p6_detalle_separa_pagina_muestra_y_reales(entorno):
    servicio, pid, panel, _tmp = entorno
    datos = _recalcular(servicio, pid, panel, "muestra",
                        "arranque-detalle")
    assert datos["resumen"].startswith(
        "Se enseñan 100 filas de la muestra declarada de 1.000 de "
        "200.001 reales: no es el total.")
    assert "Muestra de 100" not in datos["resumen"]
    assert datos["extras"]["muestra_limite"] == {
        "filas_muestra": 1000, "filas_reales": 200001,
        "filas_pagina": 100, "filas_muestra_miradas": 1000}
    assert len(datos["filas"]) == 100
    # El lienzo declara con muestra_limite, no con la página.
    assert "muestra declarada de " in JS
    assert "filas de la muestra " in JS
    assert "datos.extras.muestra_limite" in JS


def test_p14_alertas_y_cabecera_siguen_la_salida_elegida(entorno):
    servicio, pid, panel, _tmp = entorno
    datos = _recalcular(servicio, pid, panel, "muestra",
                        "arranque-alertas")
    assert datos["mensaje"] == "Volumen grande: muestra declarada"
    datos = _recalcular(servicio, pid, panel, "agregar",
                        "arranque-alertas")
    assert datos["mensaje"] == (
        "Volumen grande: agregado antes de pintar")
    assert "200.001" in datos["detalle"]
    assert "48 grupos" in datos["detalle"]
    # Chip de cabecera atado a la salida efectiva y repintado al
    # elegir, antes de que la pieza alertas recalcule.
    contexto = JS.split("function pintarContexto()")[1].split(
        "function pintarPanel")[0] if "function pintarPanel" in JS \
        else JS.split("function pintarContexto()")[1][:6000]
    assert "Volumen grande: agregado antes de pintar" in contexto
    assert "efectivoChip" in contexto
    elegir = JS.split("function elegirSalidaLimite")[1].split(
        "function abrirQuePromete")[0]
    assert "pintarContexto()" in elegir


def test_p11_purga_anunciada_al_abrir_y_en_historico(entorno):
    servicio, pid, panel, tmp = entorno
    foto_exacta = servicio.guardar_foto_panel(pid, panel["id"])
    foto_caducada = servicio.guardar_foto_panel(pid, panel["id"])
    hoy = datetime.now(ZoneInfo("Europe/Madrid")).date()
    total = (hoy.year * 12 + hoy.month - 1) - 13
    ano, mes = divmod(total, 12)
    exacta = datetime(ano, mes + 1, min(hoy.day, 28), 0, 0,
                      tzinfo=ZoneInfo("Europe/Madrid"))
    conexion = sqlite3.connect(tmp / "f8g3c3.db")
    for foto, fecha in ((foto_exacta, exacta),
                        (foto_caducada, exacta - timedelta(days=1))):
        conexion.execute(
            "UPDATE dashboard_fotos_panel SET tomada_en = ? WHERE id = ?",
            (fecha.astimezone(UTC).isoformat(), foto["id"]))
    conexion.commit()
    conexion.close()
    # Al abrir el Dashboard la purga se anuncia, no ocurre en silencio.
    tablero = servicio.dashboard(pid)
    anuncios = [f.get("anuncio") or ""
                for f in tablero["fotos_historicas_creadas"]]
    assert any("Se ha retirado 1 foto histórica" in a
               and "más de 13 meses" in a
               and "ya no está para comparar" in a for a in anuncios)
    # Y el histórico lo repite después, con la exacta conservada.
    historico = servicio.listar_fotos_panel(pid, panel["id"])
    ids = [f["id"] for f in historico["fotos"]]
    assert foto_exacta["id"] in ids
    assert foto_caducada["id"] not in ids
    texto = historico["retencion"]["texto"]
    assert "Última retirada" in texto
    assert "Se ha retirado 1 foto histórica" in texto
    assert "ya no está para comparar" in texto
    # Segunda apertura: nada más que retirar, sin anuncio repetido.
    tablero = servicio.dashboard(pid)
    anuncios = [f.get("anuncio") or ""
                for f in tablero["fotos_historicas_creadas"]]
    assert not any("Se ha retirado" in a for a in anuncios)


def test_version():
    assert __version__ == "0.11.208"
    assert 'version = "0.11.208"' in (
        RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "0.11.208" in HTML
