"""Corrección 4 F8 G3 tras re-QA ciega 0.11.208 (14/2/2).

D-1 P5: agregar 1.000.001 aterriza con una sola pasada en flujo
por resultado guardado, compartida por las 7 piezas y las recargas
(antes cada pieza recorría el millón: 33,8 s medidos y sin llegar).
D-2 P15: volver a 200.000 exactas con muestra elegida en la banda
restaura las cifras enteras sin chip ni banda; la muestra del aviso
de espera G2 dentro del límite sigue puesta con banda y deshacer.
Siembra real por el camino de la app.
"""
from pathlib import Path

import pytest

from etlmaster import __version__
from etlmaster.aplicacion import Servicio
from etlmaster.dashboard_limites import modo_efectivo_limite
from etlmaster.persistencia import crear_repositorio
from f8_siembra_medicion import definicion_todo, sembrar_proyecto

RAIZ = Path(__file__).resolve().parents[1]
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(
    encoding="utf-8")
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def entorno_millon(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("f8g3c4m")
    repo = crear_repositorio(f"sqlite:///{tmp}/f8g3c4m.db")
    servicio = Servicio(repo, retencion_cargas=0, datos_dir=tmp / "datos")
    pid = sembrar_proyecto(servicio, 1_000_001)
    panel = servicio.crear_panel_arranque(pid)
    yield servicio, pid, panel, tmp
    servicio.detener_programador()
    repo.cerrar()


@pytest.fixture(scope="module")
def entorno_borde(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("f8g3c4b")
    repo = crear_repositorio(f"sqlite:///{tmp}/f8g3c4b.db")
    servicio = Servicio(repo, retencion_cargas=0, datos_dir=tmp / "datos")
    pid_dentro = sembrar_proyecto(servicio, 200_000, nombre="Dentro")
    panel_dentro = servicio.crear_panel_arranque(pid_dentro)
    pid_fuera = sembrar_proyecto(servicio, 200_001, nombre="Fuera")
    panel_fuera = servicio.crear_panel_arranque(pid_fuera)
    yield servicio, (pid_dentro, panel_dentro), (pid_fuera, panel_fuera)
    servicio.detener_programador()
    repo.cerrar()


def _definicion(panel, modo=None, origen=None):
    definicion = definicion_todo(panel)
    if modo:
        interaccion = {"salida_limite": modo}
        if origen:
            interaccion["salida_limite_origen"] = origen
        definicion.setdefault("arranque", {})["interaccion"] = interaccion
    return definicion


def _recalcular(servicio, pid, panel, modo, origen=None, piezas=None):
    definicion = _definicion(panel, modo, origen)
    ids = piezas or [p["id"] for p in definicion["piezas"]]
    respuesta = servicio.recalcular_interaccion_dashboard(
        pid, definicion, ids)
    return respuesta, {p["id"]: p["datos"]
                        for p in respuesta["piezas"]}


def test_d1_agregar_millon_aterriza_en_una_pasada(entorno_millon):
    servicio, pid, panel, _tmp = entorno_millon
    pasadas = []
    original = servicio.repo.iterar_filas_de_resultado

    def contar(resultado_id):
        pasadas.append(resultado_id)
        yield from original(resultado_id)

    servicio.repo.iterar_filas_de_resultado = contar
    try:
        respuesta, datos = _recalcular(
            servicio, pid, panel, "agregar", "limite")
        # Las 7 piezas aterrizan agregadas, no en muestra.
        assert respuesta["limite"]["salida_efectiva"] == "agregar"
        assert datos["arranque-medida"]["valor"] == 5_500_001
        assert datos["arranque-alertas"]["mensaje"] == (
            "Volumen grande: agregado antes de pintar")
        assert "48 grupos" in datos["arranque-alertas"]["detalle"]
        assert "en la muestra" not in str(
            datos["arranque-medida"].get("extras"))
        # Una sola pasada por BD para todo el panel.
        assert len(pasadas) == 1
        # Recalcular y detallar reutilizan el agregado cacheado.
        _r, datos2 = _recalcular(servicio, pid, panel, "agregar",
                                 "limite")
        assert datos2["arranque-medida"]["valor"] == 5_500_001
        detalle = servicio.detalle_interaccion_dashboard(
            pid, _definicion(panel, "agregar", "limite"),
            "arranque-medida")
        assert detalle["total_salida"] == 1_000_001
        assert detalle["filas_guardadas"] == 48
        assert len(pasadas) == 1
    finally:
        servicio.repo.iterar_filas_de_resultado = original


def test_d2_volver_dentro_restaura_enteras(entorno_borde):
    servicio, (pid, panel), _fuera = entorno_borde
    # Muestra elegida en la banda (y panel viejo sin origen): al
    # estar dentro, caduca y la cifra es el total entero.
    for origen in ("limite", None):
        respuesta, datos = _recalcular(
            servicio, pid, panel, "muestra", origen,
            piezas=["arranque-medida", "arranque-alertas"])
        assert datos["arranque-medida"]["valor"] == 1_100_000
        assert respuesta["limite"] is None
        assert "Volumen grande" not in datos["arranque-alertas"][
            "mensaje"]
        assert "muestra" not in datos["arranque-alertas"][
            "mensaje"].lower()
    assert modo_efectivo_limite(200_000, "muestra", "limite") is None
    assert modo_efectivo_limite(200_000, "muestra") is None
    assert modo_efectivo_limite(200_001, "muestra", "limite") == \
        "muestra"


def test_d2_fuera_sigue_muestra_y_espera_dentro_con_deshacer(
        entorno_borde):
    servicio, (pid_dentro, panel_dentro), (pid_fuera, panel_fuera) = \
        entorno_borde
    # Por encima manda la elección como hoy.
    _r, datos = _recalcular(servicio, pid_fuera, panel_fuera,
                            "muestra", "limite",
                            piezas=["arranque-medida",
                                    "arranque-alertas"])
    assert datos["arranque-medida"]["valor"] != 1_100_001
    assert datos["arranque-alertas"]["mensaje"] == (
        "Volumen grande: muestra declarada")
    # Muestra de espera G2 dentro del límite: sigue puesta,
    # declarada como espera (no volumen grande) y deshacible.
    assert modo_efectivo_limite(200_000, "muestra", "espera") == \
        "muestra"
    _r, datos = _recalcular(servicio, pid_dentro, panel_dentro,
                            "muestra", "espera",
                            piezas=["arranque-medida",
                                    "arranque-alertas"])
    assert datos["arranque-medida"]["valor"] != 1_100_000
    assert datos["arranque-alertas"]["mensaje"] == (
        "Muestra declarada por la espera")
    # El lienzo: origen al elegir, banda dentro con vuelta a
    # enteras, y sin banda cuando la elección caducó.
    assert 'elegirSalidaLimite("muestra", "espera")' in JS
    assert "salida_limite_origen" in JS
    banda = JS.split("function pintarLimitePanel()")[1].split(
        "function pintarContexto()")[0]
    assert "Volver a las cifras enteras" in banda
    assert 'origenDentro === "espera"' in banda
    assert "ninguna " in banda and "cifra de la muestra es el total" \
        in banda
    # Deshacer desde el esqueleto (pendiente null) también se aplica.
    assert "Pendiente puede ser deshacer (null)" in JS


def test_version_correccion4():
    assert __version__ == "0.11.209"
    assert "dashboard.js?v=0.11.209" in HTML
