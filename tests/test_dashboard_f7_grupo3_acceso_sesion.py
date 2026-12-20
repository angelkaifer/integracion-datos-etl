"""F7 Grupo 3: acceso y sesión honestos (matriz 18, D2/D3/D4).

Cierre sin uso 30 min con aviso 2 min antes y «seguir dentro»,
registro público solo hasta la primera cuenta salvo apertura
expresa, recuperación restableciendo administración sin correo y
declaración de modos sin fingir HTTPS. Local sin cuentas intacto.
Siembra F7: sofia.admin/carmen/javier de ejemplo. Sin tocar
Programar y sin declarar 0/0/0: eso lo juzga la QA ciega.
"""
import sqlite3
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from etlmaster import __version__
from etlmaster.api import crear_app
from etlmaster.config import Config
from etlmaster.servidor import ErrorServidor, GestorServidor

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(
    encoding="utf-8")
SECURITY = (RAIZ / "SECURITY.md").read_text(encoding="utf-8")
GUIA = (RAIZ / "docs/modo-servidor.md").read_text(encoding="utf-8")
CONTRASENA = "frase larga y segura de siembra"
SOFIA = "sofia.admin@ejemplo.invalid"
CARMEN = "carmen@ejemplo.invalid"
JAVIER = "javier@ejemplo.invalid"


def _gestor(tmp_path, **kwargs):
    kwargs.setdefault("iniciar_programadores", False)
    return GestorServidor(tmp_path / "servidor", **kwargs)


def _sembrar(gestor):
    """Sofía admin (primera), Carmen y Javier creados por admin."""
    sofia, token_sofia = gestor.registrar(SOFIA, CONTRASENA)
    carmen = gestor.crear_cuenta_admin(sofia, CARMEN, CONTRASENA)
    javier = gestor.crear_cuenta_admin(sofia, JAVIER, CONTRASENA)
    return sofia, token_sofia, carmen, javier


def _cliente(app, correo, contrasena=CONTRASENA):
    cliente = TestClient(app)
    respuesta = cliente.post(
        "/api/cuenta/login",
        json={"correo": correo, "contrasena": contrasena})
    assert respuesta.status_code == 200, respuesta.text
    return cliente, {"X-CSRF-Token": respuesta.json()["csrf"]}


def _mover_actividad(gestor, minutos):
    instante = (datetime.now(UTC) - timedelta(minutes=minutos)).isoformat()
    with sqlite3.connect(gestor.raiz / "cuentas.db") as conexion:
        conexion.execute(
            "UPDATE sesiones SET ultima_actividad_en = ?", (instante,))


# -- P1/P2: cierre sin uso, aviso y seguir dentro --------------------


def test_p1_cierre_sin_uso_30_y_uso_renueva(tmp_path):
    gestor = _gestor(tmp_path)
    assert gestor.sesion_inactividad_minutos == 30
    _sofia, token, _c, _j = _sembrar(gestor)
    info = gestor.info_sesion(token)
    cierre = datetime.fromisoformat(info["cierra_sin_uso_en"])
    actividad = datetime.fromisoformat(info["ultima_actividad_en"])
    assert cierre - actividad == timedelta(minutes=30)
    aviso = datetime.fromisoformat(info["aviso_en"])
    assert cierre - aviso == timedelta(minutes=2)
    # Comprobar la sesión (fondo) no renueva: 29 min sin uso sigue
    # viva, y sigue cerrando a los 30 aunque se la mire.
    _mover_actividad(gestor, 29)
    assert gestor.cuenta_de_sesion(token) is not None
    _mover_actividad(gestor, 31)
    assert gestor.cuenta_de_sesion(token) is None
    # Cerrada en el servidor, no solo la cookie.
    with sqlite3.connect(gestor.raiz / "cuentas.db") as conexion:
        quedan = conexion.execute(
            "SELECT COUNT(*) FROM sesiones").fetchone()[0]
    assert quedan == 0
    # Uso real renueva; caducada no resucita.
    _cuenta, token2 = gestor.iniciar_sesion(SOFIA, CONTRASENA)
    _mover_actividad(gestor, 29)
    renovada = gestor.renovar_sesion(token2)
    assert renovada is not None
    _mover_actividad(gestor, 29)
    assert gestor.cuenta_de_sesion(token2) is not None
    _mover_actividad(gestor, 31)
    assert gestor.renovar_sesion(token2) is None
    assert gestor.cuenta_de_sesion(token2) is None


def test_p1_expiracion_absoluta_manda_aunque_haya_uso(tmp_path):
    gestor = _gestor(tmp_path, sesion_horas=1)
    _sofia, token, _c, _j = _sembrar(gestor)
    with sqlite3.connect(gestor.raiz / "cuentas.db") as conexion:
        conexion.execute(
            "UPDATE sesiones SET expira_en = ?",
            ((datetime.now(UTC) - timedelta(minutes=1)).isoformat(),))
    assert gestor.renovar_sesion(token) is None
    assert gestor.cuenta_de_sesion(token) is None


def test_p2_aviso_y_seguir_dentro_en_interfaz():
    assert 'id="aviso-sesion"' in HTML
    assert "Tu sesión se cierra en" in HTML
    assert 'id="sesion-seguir-dentro"' in HTML
    assert "Seguir dentro" in HTML
    assert "/api/cuenta/sesion/actividad" in HTML
    # Solo uso real renueva: tocar/teclear, no un temporizador de fondo.
    assert '"pointerdown", "keydown", "touchstart"' in HTML
    assert "setInterval(renovarSesionUsoReal" not in HTML


def test_p1_p2_actividad_por_api_y_401_llano(tmp_path):
    gestor = _gestor(tmp_path)
    _sembrar(gestor)
    app = crear_app(servidor=gestor)
    cliente, cabeceras = _cliente(app, CARMEN)
    estado = cliente.get("/api/servidor/estado").json()
    assert estado["sesion"]["inactividad_minutos"] == 30
    assert estado["sesion"]["aviso_segundos_antes"] == 120
    _mover_actividad(gestor, 29)
    respuesta = cliente.post(
        "/api/cuenta/sesion/actividad", json={}, headers=cabeceras)
    assert respuesta.status_code == 200
    _mover_actividad(gestor, 31)
    respuesta = cliente.post(
        "/api/cuenta/sesion/actividad", json={}, headers=cabeceras)
    assert respuesta.status_code == 401
    assert "se ha cerrado por seguridad" in respuesta.json()["detail"]
    assert "no se ha guardado" in respuesta.json()["detail"]
    assert cliente.get("/api/proyectos").status_code == 401


def test_migracion_sesiones_vivas_no_echa_a_nadie(tmp_path):
    gestor = _gestor(tmp_path)
    _sofia, token, _c, _j = _sembrar(gestor)
    # Simula cuentas.db anterior a G3: sin la columna nueva.
    with sqlite3.connect(gestor.raiz / "cuentas.db") as conexion:
        conexion.execute(
            "ALTER TABLE sesiones DROP COLUMN ultima_actividad_en")
    gestor2 = _gestor(tmp_path)
    assert gestor2.cuenta_de_sesion(token) is not None
    assert gestor2.info_sesion(token) is not None


# -- P3: volver sin perder el trabajo ---------------------------------


def test_p3_vuelta_al_proyecto_panel_y_no_guardado_declarado():
    assert "mostrarAccesoCaducada" in HTML
    assert "seguirás en el proyecto y el panel donde" in HTML
    assert "sigue sin guardar hasta que pulses «Guardar»" in HTML
    assert "datos.correo === correoServidor" in HTML
    # Panel recordado por proyecto, sin datos del trabajo; el blanco
    # sin guardar no se recuerda ni se finge guardado.
    assert "etlmaster-panel-" in JS
    assert "blancoSinGuardar" in JS


# -- P4/P5: contraseña nunca en claro, intentos -----------------------


def test_p4_contrasena_nunca_en_claro(tmp_path):
    gestor = _gestor(tmp_path)
    _sembrar(gestor)
    app = crear_app(servidor=gestor)
    cliente, _cab = _cliente(app, CARMEN)
    crudo = (gestor.raiz / "cuentas.db").read_bytes()
    wal = gestor.raiz / "cuentas.db-wal"
    if wal.exists():
        crudo += wal.read_bytes()
    assert CONTRASENA.encode() not in crudo
    with sqlite3.connect(gestor.raiz / "cuentas.db") as conexion:
        huellas = [fila[0] for fila in conexion.execute(
            "SELECT huella FROM cuentas")]
    assert huellas and all(h.startswith("scrypt$") for h in huellas)
    for ruta in ("/api/servidor/estado", "/api/registro",
                 "/api/cuenta/copia"):
        respuesta = cliente.get(ruta)
        assert CONTRASENA not in respuesta.text
    assert CONTRASENA not in HTML


def test_p5_intentos_429_con_espera_sin_filtrar_existencia(tmp_path):
    gestor = _gestor(tmp_path, max_intentos=3)
    _sembrar(gestor)
    mensajes = []
    for correo in (CARMEN, "nadie@ejemplo.invalid"):
        for _ in range(3):
            with pytest.raises(ErrorServidor) as fallo:
                gestor.iniciar_sesion(correo, "clave mala larga", "10.0.0.1")
            mensajes.append(str(fallo.value))
        with pytest.raises(ErrorServidor) as freno:
            gestor.iniciar_sesion(correo, CONTRASENA, "10.0.0.1")
        assert freno.value.codigo == 429
        assert "Espera" in str(freno.value)
        assert "minuto" in str(freno.value) or "segundos" in str(freno.value)
    # El fallo no dice si la cuenta existe: mismo mensaje.
    assert len(set(mensajes)) == 1
    # Y queda registrado sin la contraseña probada.
    sofia = gestor.cuenta_por_correo(SOFIA)
    registro = gestor.listar_registro_admin(sofia)
    textos = " ".join(h["texto"] for h in registro["hechos"])
    assert "clave mala larga" not in textos


# -- P6: registro solo hasta la primera cuenta ------------------------


def test_p6_registro_hasta_primera_y_apertura_expresa(tmp_path):
    gestor = _gestor(tmp_path)
    estado = gestor.estado_registro()
    assert estado["registro_abierto"] is True
    assert estado["primera_cuenta_pendiente"] is True
    sofia, _token = gestor.registrar(SOFIA, CONTRASENA)
    assert sofia.es_admin
    estado = gestor.estado_registro()
    assert estado["registro_abierto"] is False
    assert estado["primera_cuenta_pendiente"] is False
    with pytest.raises(ErrorServidor) as cerrado:
        gestor.registrar(CARMEN, CONTRASENA)
    assert cerrado.value.codigo == 403
    assert "pide a quien administra" in str(cerrado.value).lower()
    # Administración sí crea; apertura expresa también.
    gestor.crear_cuenta_admin(sofia, CARMEN, CONTRASENA)
    gestor.registro_abierto = True
    javier, _t = gestor.registrar(JAVIER, CONTRASENA)
    assert not javier.es_admin
    # Cierre expreso: ni la primera.
    gestor2 = GestorServidor(
        tmp_path / "otro", registro_abierto=False,
        iniciar_programadores=False)
    with pytest.raises(ErrorServidor):
        gestor2.registrar(SOFIA, CONTRASENA)


def test_p6_dos_primeras_a_la_vez_solo_una(tmp_path):
    gestor = _gestor(tmp_path)
    resultados = []

    def registrar(correo):
        try:
            cuenta, _t = gestor.registrar(correo, CONTRASENA)
            resultados.append(("ok", cuenta.rol))
        except ErrorServidor as error:
            resultados.append(("error", error.codigo))

    hilos = [threading.Thread(target=registrar, args=(correo,))
             for correo in (SOFIA, CARMEN)]
    for hilo in hilos:
        hilo.start()
    for hilo in hilos:
        hilo.join()
    assert sorted(resultados) == [("error", 403), ("ok", "admin")]


def test_p6_pantalla_registro_cerrado_en_llano(tmp_path):
    gestor = _gestor(tmp_path)
    _sembrar(gestor)
    app = crear_app(servidor=gestor)
    estado = TestClient(app).get("/api/servidor/estado").json()
    assert estado["registro_abierto"] is False
    assert "administra que te cree una cuenta" in HTML
    assert "crea la primera y será" in HTML


def test_config_registro_sin_definir_solo_primera(monkeypatch):
    monkeypatch.delenv("ETLMASTER_REGISTRO_ABIERTO", raising=False)
    assert Config().registro_abierto is None
    monkeypatch.setenv("ETLMASTER_REGISTRO_ABIERTO", "1")
    assert Config().registro_abierto is True
    monkeypatch.setenv("ETLMASTER_REGISTRO_ABIERTO", "0")
    assert Config().registro_abierto is False
    monkeypatch.setenv("ETLMASTER_REGISTRO_ABIERTO", "  ")
    assert Config().registro_abierto is None
    assert Config().sesion_inactividad_minutos == 30


# -- P7/P8: recuperación y cambio de contraseña -----------------------


def test_p7_restablecer_panel_y_cli_cierra_sesiones(tmp_path):
    gestor = _gestor(tmp_path)
    _sembrar(gestor)
    app = crear_app(servidor=gestor)
    carmen, _cab = _cliente(app, CARMEN)
    sofia, cab_sofia = _cliente(app, SOFIA)
    nueva = "otra frase larga distinta"
    respuesta = sofia.post(
        "/api/admin/cuentas/restablecer-contrasena",
        json={"correo": CARMEN, "contrasena": nueva},
        headers=cab_sofia)
    assert respuesta.status_code == 200, respuesta.text
    assert nueva not in respuesta.text
    # Las sesiones de Carmen se cerraron; entra con la nueva.
    assert carmen.get("/api/proyectos").status_code == 401
    _cliente(app, CARMEN, nueva)
    # CLI local también, y queda registrado sin la contraseña.
    gestor.restablecer_contrasena_local(CARMEN, CONTRASENA)
    registro = gestor.listar_registro_admin(
        gestor.cuenta_por_correo(SOFIA))
    textos = " ".join(h["texto"] for h in registro["hechos"])
    assert nueva not in textos and CONTRASENA not in textos
    # La pantalla lo explica y el panel tiene el botón.
    assert "No hay correo de recuperación" in HTML
    assert 'id="admin-restablecer"' in HTML
    assert "Restablecer la contraseña de una cuenta" in HTML


def test_p8_cambiar_contrasena_exige_actual_y_cierra_demas(tmp_path):
    gestor = _gestor(tmp_path)
    _sembrar(gestor)
    app = crear_app(servidor=gestor)
    cliente, cabeceras = _cliente(app, CARMEN)
    otro, _cab = _cliente(app, CARMEN)
    mala = cliente.post(
        "/api/cuenta/contrasena",
        json={"actual": "no es esta frase", "nueva": "frase nueva larga"},
        headers=cabeceras)
    assert mala.status_code == 401
    corta = cliente.post(
        "/api/cuenta/contrasena",
        json={"actual": CONTRASENA, "nueva": "corta"},
        headers=cabeceras)
    assert corta.status_code == 422
    buena = cliente.post(
        "/api/cuenta/contrasena",
        json={"actual": CONTRASENA, "nueva": "frase nueva larga"},
        headers=cabeceras)
    assert buena.status_code == 200
    assert "frase nueva larga" not in buena.text
    assert cliente.get("/api/proyectos").status_code == 200
    assert otro.get("/api/proyectos").status_code == 401


# -- P9/P10/P16: roles, aislamiento, sesiones acotadas ----------------


def test_p9_roles_ultimo_admin_y_desactivada(tmp_path):
    gestor = _gestor(tmp_path)
    sofia, _t, carmen, _j = _sembrar(gestor)
    app = crear_app(servidor=gestor)
    cliente_carmen, cab_carmen = _cliente(app, CARMEN)
    assert cliente_carmen.get("/api/admin/cuentas").status_code == 403
    respuesta = cliente_carmen.post(
        "/api/admin/cuentas/restablecer-contrasena",
        json={"correo": SOFIA, "contrasena": "frase larga distinta"},
        headers=cab_carmen)
    assert respuesta.status_code == 403
    # Degradar o desactivar al último admin activo: imposible.
    with pytest.raises(ErrorServidor):
        gestor.accion_admin(sofia, SOFIA, rol="usuario")
    with pytest.raises(ErrorServidor):
        gestor.accion_admin(sofia, SOFIA, activa=False)
    # Desactivada no entra y su sesión viva se cierra.
    gestor.accion_admin(sofia, CARMEN, activa=False)
    assert cliente_carmen.get("/api/proyectos").status_code == 401
    with pytest.raises(ErrorServidor):
        gestor.iniciar_sesion(CARMEN, CONTRASENA)


def test_p10_aislamiento_entre_cuentas(tmp_path):
    gestor = _gestor(tmp_path)
    _sembrar(gestor)
    app = crear_app(servidor=gestor)
    carmen, cab_carmen = _cliente(app, CARMEN)
    javier, _cab = _cliente(app, JAVIER)
    creado = carmen.post(
        "/api/proyectos", json={"nombre": "Ventas de ejemplo F7"},
        headers=cab_carmen)
    assert creado.status_code == 201, creado.text
    proyecto_id = creado.json()["id"]
    assert javier.get("/api/proyectos").json() == []
    respuesta = javier.get(f"/api/proyectos/{proyecto_id}")
    assert respuesta.status_code in (404, 422)
    assert "Ventas de ejemplo F7" not in respuesta.text


def test_p16_sesiones_acotadas_y_cierre_inmediato(tmp_path):
    gestor = _gestor(tmp_path, max_sesiones_por_cuenta=2)
    _sembrar(gestor)
    tokens = [gestor.iniciar_sesion(CARMEN, CONTRASENA)[1]
              for _ in range(3)]
    assert gestor.cuenta_de_sesion(tokens[0]) is None
    assert gestor.cuenta_de_sesion(tokens[2]) is not None
    gestor.cerrar_sesion(tokens[2])
    assert gestor.cuenta_de_sesion(tokens[2]) is None


# -- P11: cookie y CSRF ------------------------------------------------


def test_p11_cookie_csrf_y_https_tras_proxy(tmp_path):
    gestor = _gestor(tmp_path)
    _sembrar(gestor)
    app = crear_app(servidor=gestor)
    cliente = TestClient(app)
    respuesta = cliente.post(
        "/api/cuenta/login",
        json={"correo": CARMEN, "contrasena": CONTRASENA})
    cookie = respuesta.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie
    assert "secure" not in cookie  # HTTP local: no se finge
    # Tras proxy de confianza con HTTPS, Secure sí.
    cliente2 = TestClient(app)
    respuesta2 = cliente2.post(
        "/api/cuenta/login",
        json={"correo": CARMEN, "contrasena": CONTRASENA},
        headers={"X-Forwarded-Proto": "https"})
    assert "secure" in respuesta2.headers["set-cookie"].lower()
    estado = cliente2.get(
        "/api/servidor/estado",
        headers={"X-Forwarded-Proto": "https"}).json()
    assert estado["https"] is True
    # Sin confirmación de seguridad no se aplica nada.
    sin_csrf = cliente.post("/api/proyectos", json={"nombre": "X"})
    assert sin_csrf.status_code == 403
    assert cliente.get("/api/proyectos").json() == []


# -- P12/P13/P18: declaración de modos y verdad completa --------------


def test_p12_declaracion_modos_en_app(tmp_path):
    gestor = _gestor(tmp_path)
    _sembrar(gestor)
    app = crear_app(servidor=gestor)
    estado = TestClient(app).get("/api/servidor/estado").json()
    assert estado["modo"] == "servidor"
    assert estado["https"] is False
    assert "sin conexión cifrada delante no salgas de casa" in \
        estado["declaracion"]
    assert "HTTPS" not in estado["declaracion"]
    assert "correo de recuperación" in estado["declaracion"]
    assert 'id="tarjeta-acceso-modo"' in HTML
    assert 'id="acceso-modo"' in HTML
    assert "solo tu wifi de casa" in HTML
    assert "protegido" not in estado["declaracion"]


def test_p13_security_y_ayuda_verdad_completa():
    for texto in ("sin cuentas", "red local", "primera cuenta",
                  "30 minutos sin uso", "restablecer-contrasena",
                  "proxy HTTPS", "no se finge", "wifi de casa"):
        assert texto.lower() in SECURITY.lower(), texto
    assert "no tiene cuentas de usuario" not in SECURITY
    assert "reverse_proxy" in GUIA
    assert "ETLMASTER_REGISTRO_ABIERTO=1" in GUIA
    assert "sin HTTPS delante no salgas" in GUIA


def test_p18_sin_gasto_ni_publicacion():
    assert "puede costar dinero" in GUIA
    assert "no se\n     compra nada sin decidirlo" in GUIA or "compra nada sin decidirlo" in GUIA


# -- P14/P15/P17: local intacto, red local, errores que enseñan --------


def test_p14_local_sin_cuentas_intacto(tmp_path, monkeypatch):
    monkeypatch.delenv("ETLMASTER_MODO_SERVIDOR", raising=False)
    monkeypatch.delenv("ETLMASTER_RED_LOCAL", raising=False)
    from etlmaster.aplicacion import Servicio
    from etlmaster.persistencia import crear_repositorio

    repo = crear_repositorio(f"sqlite:///{tmp_path}/local.db")
    try:
        app = crear_app(servicio=Servicio(repo))
        cliente = TestClient(app)
        estado = cliente.get("/api/servidor/estado").json()
        assert estado["modo_servidor"] is False
        assert estado["modo"] == "este_equipo"
        assert "sin cuentas ni contraseña" in estado["declaracion"]
        # Sin pedir cuenta: proyectos responden directamente.
        assert cliente.get("/api/proyectos").status_code == 200
        interfaz = cliente.get("/").text
        assert 'id="acceso-servidor" hidden' in interfaz
    finally:
        repo.cerrar()


def test_p15_red_local_declarada_y_sin_regresion():
    assert "solo tu wifi de casa, nunca" in HTML
    assert "Viaja sin cifrar por tu wifi" in HTML
    assert "código de sesión que se genera en cada arranque" in HTML
    assert "solo desde este equipo" in HTML


def test_p17_errores_de_acceso_que_ensenan(tmp_path):
    gestor = _gestor(tmp_path)
    _sembrar(gestor)
    app = crear_app(servidor=gestor)
    cliente = TestClient(app)
    registro = cliente.post(
        "/api/cuenta/registro",
        json={"correo": "nueva@ejemplo.invalid",
              "contrasena": CONTRASENA})
    assert registro.status_code == 403
    assert "pide a quien administra" in registro.json()["detail"].lower()
    fallo = cliente.post(
        "/api/cuenta/login",
        json={"correo": CARMEN, "contrasena": "clave mala larga"})
    assert fallo.status_code == 401
    assert "Revisa los datos" in fallo.json()["detail"]
    for detalle in (registro.json()["detail"], fallo.json()["detail"]):
        for jerga in ("scrypt", "cookie", "TLS", "token", "401", "403"):
            assert jerga not in detalle


def test_p13_ayuda_por_modo_verdad():
    """Corrección tras QA 0.11.189 (17+1): las tarjetas genéricas
    de Ajustes ya no dicen «todo en tu equipo» en servidor."""
    # Una sola fuente por modo, enganchada a la declaración.
    assert "const TEXTOS_POR_MODO" in HTML
    assert "pintarTextosPorModo(estadoServidor.modo)" in HTML
    for id_ in ("subtitulo-ajustes", "texto-que-es",
                "texto-que-viene-despues", "aviso-guardado-ayuda",
                "aviso-falta-r-ayuda", "titulo-red-local",
                "texto-red-local", "ayuda-red-local", "donde-r",
                "donde-parquet"):
        assert f'id="{id_}"' in HTML, id_
    # Servidor: dónde viven los datos, sin fingir tu equipo.
    for texto in ("Todo queda en el servidor, dentro de tu",
                  "necesariamente en tu equipo",
                  "cuenta ve solo lo suyo.",
                  "en hora del sistema del servidor",
                  "fuera del servidor",
                  "Guardado en tu cuenta",
                  "Acceso: manda tu cuenta",
                  "no hay código de red local",
                  "R vive en el servidor, no en tu equipo",
                  "El extra Parquet vive en el servidor"):
        assert texto in HTML, texto
    # Red local: el equipo anfitrión y el límite sin cifrar.
    for texto in ("equipo donde está abierto ETLMaster",
                  "viaja sin cifrar por tu wifi",
                  "Guardado en el equipo de casa"):
        assert texto in HTML, texto
    # Local intacto: el HTML estático sigue diciendo lo de hoy.
    assert "Todo queda en tu equipo" in HTML
    assert "Todo en tu equipo, en español llano" in HTML
    # En servidor no se ofrece descargar R en tu equipo ni la
    # guía de instalarlo allí: banda, cabecera y tarjeta.
    assert 'modoUso === "servidor"' in HTML
    assert "guiaNoVale" in HTML
    assert 'window.modoUsoETLMaster === "servidor"' in JS
    assert "R vive en el servidor: pide a quien administra" in JS


def test_p13_red_local_en_servidor_no_miente(tmp_path):
    gestor = _gestor(tmp_path)
    _sembrar(gestor)
    cliente, _csrf = _cliente(crear_app(servidor=gestor), CARMEN)
    estado = cliente.get("/api/red-local").json()
    assert estado["modo_servidor"] is True
    assert estado["activada"] is False
    # La interfaz pinta ese estado sin la frase falsa del local.
    assert "Sin código de red local: en servidor" in HTML
    assert "estado.modo_servidor" in HTML


def test_p3_acceso_caducado_sin_oclusion_del_dashboard():
    """Corrección 2 tras QA 0.11.190 (17+1 defecto P3): la franja
    de contexto del Dashboard (z 88) tapaba el campo Contraseña
    del acceso al caducar la sesión en el Dashboard."""
    import re

    acceso = re.search(
        r"\.acceso-servidor\{position:fixed;inset:0;z-index:(\d+)",
        HTML)
    assert acceso, "sin capa declarada para el acceso"
    capa_acceso = int(acceso.group(1))
    # La puerta supera a todas las demás capas de la interfaz
    # (contexto 88, guía 90, desplegables 92, inspector 96, vista
    # ampliada 120): ninguna capa del trabajo tapa el acceso.
    resto = HTML.replace(acceso.group(0), "", 1)
    capas = [int(n) for n in re.findall(r"z-index:(\d+)", resto)]
    assert capas and capa_acceso > max(capas), (
        capa_acceso, max(capas))
    # No se baja el contexto: su capa sostiene el clic del panel
    # de categorías sobre GridStack (F3 0.11.113).
    assert ".dashboard-contexto{position:relative;z-index:88}" in HTML
    # Un diálogo modal vive en la capa superior del navegador,
    # fuera del z-index: al pintar el acceso se cierran los
    # abiertos, también en el respaldo si falla el estado.
    assert "function cerrarDialogosParaAcceso()" in HTML
    assert HTML.count("cerrarDialogosParaAcceso();") == 2
    assert 'document.querySelectorAll("dialog[open]")' in HTML


def test_version_grupo3():
    assert __version__ == "0.11.263"
    assert "dashboard.js?v=0.11.263" in HTML
