"""Testeo 6, punto 18: probar en el móvil por la red local.

La guardia local impedía la prueba en el móvil. Ahora hay opt-in
explícito (ETLMASTER_RED_LOCAL=1), apagado por defecto: solo IP
privada de casa, solo con código de sesión, nunca internet y lo
sensible (instalar R/Parquet, Google) solo desde el propio equipo.
"""

import pytest
from fastapi.testclient import TestClient

from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.persistencia import crear_repositorio

HOST_LAN = {"host": "192.168.1.10:8103"}


@pytest.fixture()
def app(tmp_path):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db")
    return crear_app(Servicio(repo))


def _movil(app):
    return TestClient(
        app, raise_server_exceptions=False, client=("192.168.1.20", 50000)
    )


def test_apagado_por_defecto_el_movil_no_entra(app, monkeypatch):
    monkeypatch.delenv("ETLMASTER_RED_LOCAL", raising=False)
    monkeypatch.delenv("ETLMASTER_CODIGO_RED_LOCAL", raising=False)
    respuesta = _movil(app).get("/", headers=HOST_LAN)
    assert respuesta.status_code == 403
    assert "red local" in respuesta.json()["detail"]


def test_activado_con_codigo_entra_y_sin_codigo_no(app, monkeypatch):
    monkeypatch.setenv("ETLMASTER_RED_LOCAL", "1")
    monkeypatch.setenv("ETLMASTER_CODIGO_RED_LOCAL", "codigo-prueba")
    movil = _movil(app)
    assert movil.get("/", headers=HOST_LAN).status_code == 403
    entrada = movil.get(
        "/?codigo=codigo-prueba", headers=HOST_LAN, follow_redirects=False
    )
    assert entrada.status_code == 303
    assert "etlmaster_red_local=codigo-prueba" in entrada.headers["set-cookie"]
    # Con la cookie de sesión ya navega y usa la API.
    assert movil.get("/", headers=HOST_LAN).status_code == 200
    assert movil.get("/api/proyectos", headers=HOST_LAN).status_code == 200


def test_internet_nunca_y_lo_sensible_solo_local(app, monkeypatch):
    monkeypatch.setenv("ETLMASTER_RED_LOCAL", "1")
    monkeypatch.setenv("ETLMASTER_CODIGO_RED_LOCAL", "codigo-prueba")
    publico = TestClient(
        app, raise_server_exceptions=False, client=("8.8.8.8", 50000)
    )
    respuesta = publico.get(
        "/?codigo=codigo-prueba", headers={"host": "203.0.113.5:8103"}
    )
    assert respuesta.status_code == 403
    movil = _movil(app)
    movil.get("/?codigo=codigo-prueba", headers=HOST_LAN, follow_redirects=False)
    for ruta in ("/api/r/estado", "/api/red-local", "/auth/google/estado"):
        assert movil.get(ruta, headers=HOST_LAN).status_code == 403, ruta


def test_estado_solo_visible_desde_el_equipo(app, monkeypatch):
    monkeypatch.setenv("ETLMASTER_RED_LOCAL", "1")
    monkeypatch.setenv("ETLMASTER_CODIGO_RED_LOCAL", "codigo-prueba")
    local = TestClient(app, raise_server_exceptions=False)
    estado = local.get("/api/red-local").json()
    assert estado["activada"] is True
    assert estado["codigo"] == "codigo-prueba"
    assert estado["urls"] and "codigo=codigo-prueba" in estado["urls"][0]
