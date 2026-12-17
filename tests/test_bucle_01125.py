"""0.11.26: restaurar en uso, cuota al traer datos y Sheets servidor."""

import pytest
from fastapi.testclient import TestClient

from etlmaster import __version__
from etlmaster.api import crear_app
from etlmaster.google_oauth import GoogleOAuth
from etlmaster.servidor import ErrorServidor, GestorServidor


@pytest.fixture()
def gestor(tmp_path):
    g = GestorServidor(tmp_path / "servidor", iniciar_programadores=False)
    yield g
    for cuenta in g.todas_las_cuentas():
        g._descartar_servicio(cuenta.id)


def test_version():
    assert __version__ == "0.11.105"


def test_restaurar_rechaza_cuenta_en_uso_y_ejecutando(gestor):
    cuenta, _ = gestor.registrar("a@empresa.es", "frase larga segura", "1.1.1.1")
    copia = gestor.copia_cuenta(cuenta)
    with gestor.cuenta_en_uso(cuenta), pytest.raises(ErrorServidor) as fallo:
        gestor.restaurar_cuenta(cuenta, copia, max_bytes=10_000_000)
    assert fallo.value.codigo == 409 and "en uso" in str(fallo.value)
    servicio = gestor.servicio_de(cuenta)
    servicio._ejecuciones_en_curso["p"] = {}
    with pytest.raises(ErrorServidor) as fallo:
        gestor.restaurar_cuenta(cuenta, copia, max_bytes=10_000_000)
    assert fallo.value.codigo == 409 and "ejecutando" in str(fallo.value)
    servicio._ejecuciones_en_curso.clear()
    assert gestor.restaurar_cuenta(cuenta, copia, max_bytes=10_000_000)["restaurada"]


def test_uso_rechazado_mientras_restaura(gestor):
    cuenta, _ = gestor.registrar("a@empresa.es", "frase larga segura", "1.1.1.1")
    with (
        gestor._cuenta_en_exclusiva(cuenta, "restaurar"),
        pytest.raises(ErrorServidor),
        gestor.cuenta_en_uso(cuenta),
    ):
        pass


def test_cuota_sheets_deshace_fuente_que_supera(gestor, monkeypatch):
    cliente = TestClient(crear_app(servidor=gestor), raise_server_exceptions=False)
    r = cliente.post(
        "/api/cuenta/registro", json={"correo": "a@empresa.es", "contrasena": "frase larga segura"}
    )
    csrf = r.json()["csrf"]
    cuenta = gestor.cuenta_por_correo("a@empresa.es")
    gestor.fijar_cuota_admin(cuenta, cuenta.correo, 1)
    proyecto = cliente.post(
        "/api/proyectos", headers={"x-csrf-token": csrf}, json={"nombre": "P"}
    ).json()
    servicio = gestor.servicio_de(cuenta)

    class GoogleFalso:
        def pestanas(self, hoja_id):
            return {"titulo": "Grande", "pestanas": ["Hoja"]}

        def leer_hoja(self, hoja_id, pestana):
            return ["texto"], [{"texto": "x" * 2000} for _ in range(1000)]

    monkeypatch.setattr(servicio, "_google", lambda: GoogleFalso())
    r = cliente.post(
        f"/api/proyectos/{proyecto['id']}/fuentes/sheets",
        headers={"x-csrf-token": csrf},
        json={"hoja_id": "x" * 30, "direccion": "", "pestana": "Hoja"},
    )
    assert r.status_code == 413, r.text
    detalle = cliente.get(f"/api/proyectos/{proyecto['id']}").json()
    assert detalle["fuentes"] == []
    assert not gestor.cuota_superada(cuenta)


def test_sheets_servidor_exige_redireccion_propia(tmp_path):
    sin = GoogleOAuth("id", "secreto", tmp_path / "t.json", exigir_redireccion=True)
    assert sin.configurado is False
    with pytest.raises(ValueError, match="no está preparado"):
        sin.url_login()
    con = GoogleOAuth(
        "id",
        "secreto",
        tmp_path / "t.json",
        redirect_uri="https://etl.example.com/auth/google/callback",
        exigir_redireccion=True,
    )
    assert con.configurado is True
    assert "etl.example.com" in con.url_login()
    mala = GoogleOAuth(
        "id",
        "secreto",
        tmp_path / "t.json",
        redirect_uri="http://etl.example.com/auth/google/callback",
        exigir_redireccion=True,
    )
    assert mala.configurado is False
