"""Modo servidor multi-cliente (0.11.6): cuentas y aislamiento.

Cubre registro/login/logout, hash de contraseña, sesiones, CSRF,
límite de intentos, aislamiento real entre cuentas (proyectos,
Google, R, programaciones), copia/restauración por cuenta, matriz de
formatos/BD contrastada con el código y que el modo local sin cuentas
sigue intacto por defecto.
"""

import io
import re
import sqlite3
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from etlmaster.api import crear_app
from etlmaster.aplicacion import FORMATOS_SALIDA, Servicio
from etlmaster.bases_datos import TIPOS_BD
from etlmaster.formatos import EXTENSIONES_DATOS
from etlmaster.persistencia import crear_repositorio
from etlmaster.servidor import GestorServidor

RAIZ = Path(__file__).resolve().parent.parent
CONTRASENA = "frase larga y segura"


@pytest.fixture()
def gestor(tmp_path):
    # Apertura expresa: estos escenarios registran varias cuentas
    # por la vía pública (F7 G3 D2: sin ella, solo la primera).
    return GestorServidor(tmp_path / "servidor", registro_abierto=True)


@pytest.fixture()
def app(gestor):
    return crear_app(servidor=gestor)


def _registrar(app, correo):
    cliente = TestClient(app)
    respuesta = cliente.post(
        "/api/cuenta/registro", json={"correo": correo, "contrasena": CONTRASENA}
    )
    assert respuesta.status_code == 201, respuesta.text
    return cliente, {"X-CSRF-Token": respuesta.json()["csrf"]}


def test_modo_local_sin_cuentas_intacto(tmp_path):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/local.db")
    cliente = TestClient(crear_app(Servicio(repo)))
    assert cliente.get("/api/servidor/estado").json()["modo_servidor"] is False
    assert cliente.get("/api/proyectos").status_code == 200
    assert cliente.post("/api/proyectos", json={"nombre": "Local"}).status_code == 201
    registro = cliente.post(
        "/api/cuenta/registro", json={"correo": "a@empresa.es", "contrasena": CONTRASENA}
    )
    assert registro.status_code == 404


def test_sin_sesion_401_y_pantalla_acceso(app):
    anonimo = TestClient(app)
    assert anonimo.get("/api/proyectos").status_code == 401
    assert anonimo.post("/api/proyectos", json={"nombre": "X"}).status_code == 401
    assert anonimo.get("/api/salud").status_code == 200
    estado = anonimo.get("/api/servidor/estado").json()
    assert estado["modo_servidor"] is True and estado["autenticado"] is False
    interfaz = anonimo.get("/")
    assert interfaz.status_code == 200
    assert 'id="formulario-acceso"' in interfaz.text
    assert 'id="cerrar-sesion"' in interfaz.text
    assert 'id="descargar-copia-cuenta"' in interfaz.text


def test_host_no_permitido_en_servidor(app):
    cliente = TestClient(app, base_url="http://evil.example.com")
    respuesta = cliente.get("/api/servidor/estado")
    assert respuesta.status_code == 403
    assert "ETLMASTER_HOSTS_PERMITIDOS" in respuesta.json()["detail"]


def test_registro_login_logout_y_cookie(app, gestor):
    cliente, cabeceras = _registrar(app, "Ana@Empresa.es")
    estado = cliente.get("/api/servidor/estado").json()
    assert estado["autenticado"] is True and estado["correo"] == "ana@empresa.es"
    # La contraseña no está en claro en ninguna parte de cuentas.db.
    crudo = (gestor.raiz / "cuentas.db").read_bytes()
    assert CONTRASENA.encode() not in crudo
    with sqlite3.connect(gestor.raiz / "cuentas.db") as conexion:
        huella = conexion.execute("SELECT huella FROM cuentas").fetchone()[0]
    assert huella.startswith("scrypt$")
    # Logout exige CSRF y luego la sesión deja de valer en el servidor.
    assert cliente.post("/api/cuenta/logout").status_code == 403
    assert cliente.post("/api/cuenta/logout", headers=cabeceras).status_code == 200
    assert cliente.get("/api/proyectos").status_code == 401
    # Login de nuevo: cookie HttpOnly + SameSite.
    respuesta = cliente.post(
        "/api/cuenta/login",
        json={"correo": "ana@empresa.es", "contrasena": CONTRASENA},
    )
    assert respuesta.status_code == 200
    cookie = respuesta.headers["set-cookie"]
    assert "HttpOnly" in cookie and "SameSite=lax" in cookie
    assert cliente.get("/api/proyectos").status_code == 200


def test_login_no_filtra_existencia_ni_registro_duplicado(app):
    _registrar(app, "ana@empresa.es")
    anonimo = TestClient(app)
    existente = anonimo.post(
        "/api/cuenta/login",
        json={"correo": "ana@empresa.es", "contrasena": "otra frase distinta"},
    )
    inexistente = anonimo.post(
        "/api/cuenta/login",
        json={"correo": "nadie@empresa.es", "contrasena": "otra frase distinta"},
    )
    assert existente.status_code == inexistente.status_code == 401
    assert existente.json() == inexistente.json()
    duplicado = anonimo.post(
        "/api/cuenta/registro",
        json={"correo": "ana@empresa.es", "contrasena": CONTRASENA},
    )
    assert duplicado.status_code == 409
    assert "ya existe" not in duplicado.json()["detail"]


def test_contrasena_corta_y_correo_malo(app):
    anonimo = TestClient(app)
    corta = anonimo.post(
        "/api/cuenta/registro", json={"correo": "a@empresa.es", "contrasena": "corta"}
    )
    assert corta.status_code == 422 and "10 caracteres" in corta.json()["detail"]
    malo = anonimo.post(
        "/api/cuenta/registro", json={"correo": "sin-arroba", "contrasena": CONTRASENA}
    )
    assert malo.status_code == 422


def test_limite_de_intentos(tmp_path):
    gestor = GestorServidor(tmp_path / "s", max_intentos=3)
    app = crear_app(servidor=gestor)
    _registrar(app, "ana@empresa.es")
    anonimo = TestClient(app)
    for _ in range(3):
        respuesta = anonimo.post(
            "/api/cuenta/login",
            json={"correo": "ana@empresa.es", "contrasena": "frase equivocada"},
        )
        assert respuesta.status_code == 401
    bloqueado = anonimo.post(
        "/api/cuenta/login",
        json={"correo": "ana@empresa.es", "contrasena": CONTRASENA},
    )
    assert bloqueado.status_code == 429


def test_sesion_expirada(app, gestor):
    cliente, _ = _registrar(app, "ana@empresa.es")
    with sqlite3.connect(gestor.raiz / "cuentas.db") as conexion:
        conexion.execute("UPDATE sesiones SET expira_en = '2000-01-01T00:00:00+00:00'")
    assert cliente.get("/api/proyectos").status_code == 401


def test_registro_cerrado(tmp_path):
    app = crear_app(servidor=GestorServidor(tmp_path / "s", registro_abierto=False))
    respuesta = TestClient(app).post(
        "/api/cuenta/registro", json={"correo": "a@empresa.es", "contrasena": CONTRASENA}
    )
    assert respuesta.status_code == 403
    assert "cerrado" in respuesta.json()["detail"]


def test_csrf_en_mutaciones(app):
    cliente, cabeceras = _registrar(app, "ana@empresa.es")
    assert cliente.post("/api/proyectos", json={"nombre": "X"}).status_code == 403
    falso = cliente.post("/api/proyectos", json={"nombre": "X"}, headers={"X-CSRF-Token": "falso"})
    assert falso.status_code == 403
    assert (
        cliente.post("/api/proyectos", json={"nombre": "X"}, headers=cabeceras).status_code == 201
    )


def test_aislamiento_entre_cuentas(app, gestor):
    cliente_a, cab_a = _registrar(app, "ana@empresa.es")
    cliente_b, cab_b = _registrar(app, "borja@empresa.es")
    creado = cliente_a.post(
        "/api/proyectos", json={"nombre": "Proyecto de Ana"}, headers=cab_a
    ).json()
    assert [p["nombre"] for p in cliente_a.get("/api/proyectos").json()] == ["Proyecto de Ana"]
    assert cliente_b.get("/api/proyectos").json() == []
    # B no ve ni toca el proyecto de A: para B no existe.
    assert cliente_b.get(f"/api/proyectos/{creado['id']}").status_code == 404
    assert cliente_b.delete(f"/api/proyectos/{creado['id']}", headers=cab_b).status_code == 404
    # Bases y carpetas distintas, servicios cacheados distintos.
    cuenta_a = gestor.cuenta_por_correo("ana@empresa.es")
    cuenta_b = gestor.cuenta_por_correo("borja@empresa.es")
    assert gestor.carpeta_cuenta(cuenta_a.id) != gestor.carpeta_cuenta(cuenta_b.id)
    assert (gestor.carpeta_cuenta(cuenta_a.id) / "etlmaster.db").exists()
    servicio_a, servicio_b = gestor.servicio_de(cuenta_a), gestor.servicio_de(cuenta_b)
    assert servicio_a is not servicio_b
    assert gestor.servicio_de(cuenta_a) is servicio_a  # cacheado
    assert servicio_a.datos_dir != servicio_b.datos_dir
    # Token de Google por cuenta.
    assert servicio_a._google()._ruta_token.parent == servicio_a.datos_dir
    assert servicio_b._google()._ruta_token.parent == servicio_b.datos_dir
    # Programación de A invisible para B y programador por cuenta vivo.
    programacion = cliente_a.post(
        f"/api/proyectos/{creado['id']}/programaciones",
        json={"nombre": "Cierre", "frecuencia": "diaria", "hora": "23:59"},
        headers=cab_a,
    )
    assert programacion.status_code == 201, programacion.text
    assert cliente_b.get(f"/api/proyectos/{creado['id']}/programaciones").status_code == 404
    assert servicio_a._hilo_programador.is_alive()
    assert servicio_b._hilo_programador.is_alive()


def test_r_en_servidor_sin_instalacion_y_aislado(app, gestor):
    cliente, cabeceras = _registrar(app, "ana@empresa.es")
    estado = cliente.get("/api/r/estado").json()
    assert estado["modo_servidor"] is True
    assert estado["instalacion_automatica"] is False
    assert estado["instalacion_guiada_posible"] is False
    assert estado["arreglo"] is None
    for ruta in ("/api/r/paquetes", "/api/parquet/instalar"):
        respuesta = cliente.post(ruta, json={"consentimiento": True}, headers=cabeceras)
        assert respuesta.status_code == 400, ruta
        if ruta == "/api/r/instalar":
            assert "no instala R automáticamente" in respuesta.json()["detail"]
        else:
            assert "administra el servidor" in respuesta.json()["detail"]
    cuenta = gestor.cuenta_por_correo("ana@empresa.es")
    motor = gestor.servicio_de(cuenta).motor_r
    assert motor.modo_servidor is True
    assert motor.carpeta_paquetes.parent == gestor.servicio_de(cuenta).datos_dir
    entorno = motor._entorno()
    assert entorno["HOME"] == str(gestor.servicio_de(cuenta).datos_dir)
    assert entorno["R_LIBS_USER"] == str(motor.carpeta_paquetes)
    with motor._temporal("etlmaster-r-") as carpeta:
        assert Path(carpeta).parent == motor.carpeta_temporales


def test_copia_y_restauracion_ida_y_vuelta(app, gestor):
    cliente, cabeceras = _registrar(app, "ana@empresa.es")
    cliente.post("/api/proyectos", json={"nombre": "Primero"}, headers=cabeceras)
    # El token de Google no viaja en la copia.
    cuenta = gestor.cuenta_por_correo("ana@empresa.es")
    datos = gestor.carpeta_cuenta(cuenta.id) / "datos"
    (datos / "google_token.json").write_text('{"token": "secreto"}', encoding="utf-8")
    copia = cliente.get("/api/cuenta/copia")
    assert copia.status_code == 200
    with zipfile.ZipFile(io.BytesIO(copia.content)) as archivo:
        nombres = archivo.namelist()
    assert "manifiesto.json" in nombres and "etlmaster.db" in nombres
    assert not any("google_token" in nombre for nombre in nombres)
    cliente.post("/api/proyectos", json={"nombre": "Segundo"}, headers=cabeceras)
    assert len(cliente.get("/api/proyectos").json()) == 2
    restaurada = cliente.post(
        "/api/cuenta/restaurar",
        files={"archivo": ("copia.zip", copia.content, "application/zip")},
        headers=cabeceras,
    )
    assert restaurada.status_code == 200, restaurada.text
    assert restaurada.json()["proyectos"] == 1
    assert [p["nombre"] for p in cliente.get("/api/proyectos").json()] == ["Primero"]
    # Restaurar no desconecta Google: el token actual se conserva.
    assert (datos / "google_token.json").exists()


def test_copia_de_otra_cuenta_no_se_restaura(app):
    cliente_a, _ = _registrar(app, "ana@empresa.es")
    cliente_b, cab_b = _registrar(app, "borja@empresa.es")
    copia_a = cliente_a.get("/api/cuenta/copia").content
    respuesta = cliente_b.post(
        "/api/cuenta/restaurar",
        files={"archivo": ("copia.zip", copia_a, "application/zip")},
        headers=cab_b,
    )
    assert respuesta.status_code == 403
    assert cliente_b.get("/api/proyectos").json() == []


def test_restaurar_archivo_invalido_no_toca_nada(app):
    cliente, cabeceras = _registrar(app, "ana@empresa.es")
    cliente.post("/api/proyectos", json={"nombre": "Intacto"}, headers=cabeceras)
    respuesta = cliente.post(
        "/api/cuenta/restaurar",
        files={"archivo": ("copia.zip", b"esto no es un zip", "application/zip")},
        headers=cabeceras,
    )
    assert respuesta.status_code == 422
    assert [p["nombre"] for p in cliente.get("/api/proyectos").json()] == ["Intacto"]


def test_cabeceras_seguridad_y_cookie_secure_tras_https(app):
    cliente = TestClient(app)
    respuesta = cliente.post(
        "/api/cuenta/registro",
        json={"correo": "ana@empresa.es", "contrasena": CONTRASENA},
        headers={"X-Forwarded-Proto": "https"},
    )
    assert respuesta.status_code == 201
    assert "Secure" in respuesta.headers["set-cookie"]
    assert respuesta.headers["strict-transport-security"].startswith("max-age=")
    assert respuesta.headers["x-frame-options"] == "DENY"
    assert respuesta.headers["x-content-type-options"] == "nosniff"
    assert "frame-ancestors 'none'" in respuesta.headers["content-security-policy"]
    assert respuesta.headers["cache-control"] == "no-store"


def test_cli_copia_y_restaurar(tmp_path, monkeypatch):
    from etlmaster import cli

    raiz = tmp_path / "servidor"
    monkeypatch.setenv("ETLMASTER_MODO_SERVIDOR", "1")
    monkeypatch.setenv("ETLMASTER_SERVIDOR_DIR", str(raiz))
    gestor = GestorServidor(raiz, iniciar_programadores=False)
    cuenta, _ = gestor.registrar("ana@empresa.es", CONTRASENA)
    gestor.servicio_de(cuenta).crear_proyecto("Desde CLI", "")
    destino = tmp_path / "copia.zip"
    monkeypatch.setattr("sys.argv", ["etlmaster", "copia", "ana@empresa.es", str(destino)])
    cli.main()
    assert destino.exists()
    monkeypatch.setattr("sys.argv", ["etlmaster", "restaurar", "ana@empresa.es", str(destino)])
    cli.main()


def test_cli_arranque_definido_antes_del_guard():
    # python -m etlmaster.cli ejecuta el guard al llegar a él: las
    # funciones de copia y servidor deben estar definidas antes.
    texto = (RAIZ / "src" / "etlmaster" / "cli.py").read_text(encoding="utf-8")
    assert texto.index("def _arrancar_servidor") < texto.index('if __name__ == "__main__"')


def test_config_modo_servidor_por_entorno(monkeypatch, tmp_path):
    monkeypatch.setenv("ETLMASTER_MODO_SERVIDOR", "1")
    monkeypatch.setenv("ETLMASTER_SERVIDOR_DIR", str(tmp_path / "s"))
    monkeypatch.setenv("ETLMASTER_REGISTRO_ABIERTO", "0")
    from etlmaster.config import obtener_config
    from etlmaster.servidor import modo_servidor_activado

    config = obtener_config()
    assert config.modo_servidor is True and config.registro_abierto is False
    assert modo_servidor_activado() is True
    cliente = TestClient(crear_app())
    assert cliente.get("/api/servidor/estado").json()["registro_abierto"] is False


def _seccion(texto: str, titulo: str) -> str:
    parte = texto.split(titulo, 1)[1]
    return parte.split("\n## ", 1)[0]


def test_matriz_formatos_y_bd_coincide_con_el_codigo():
    texto = (RAIZ / "docs" / "formatos-y-bases-de-datos.md").read_text(encoding="utf-8")
    entrada = set(re.findall(r"`(\.[a-z0-9]+)`", _seccion(texto, "## Formatos de entrada")))
    assert entrada == set(EXTENSIONES_DATOS) | {".zip"}
    salida = set(re.findall(r"`([a-z]+)`", _seccion(texto, "## Formatos de salida")))
    assert salida == set(FORMATOS_SALIDA) | {"pdf"}
    bd = _seccion(texto, "## Bases de datos")
    ids = set(re.findall(r"\| `([a-z0-9]+)` \|", bd))
    assert ids == {tipo["id"] for tipo in TIPOS_BD}
    assert len(ids) == 10
    assert "7 de 10 probadas" in texto
    for limite in ("Db2", "Access", "SAP ASE"):
        assert limite in bd
