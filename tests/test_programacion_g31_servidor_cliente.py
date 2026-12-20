"""G3.1 servidor cliente (0.11.247, Fase 3).

Matriz G3.1: 1) programador por cuenta corre sin ventana mientras
el servidor está encendido, cuenta desactivada no ejecuta y se
revalida; 2) textos modo servidor honestos: corre el servidor,
ruta/carpeta del servidor no del disco de Carmen, servidor parado
= omitida declarada; 3) cuotas/serialización de pasadas por
cuenta/proyecto, muchas cuentas a la misma hora no pican sin
control, declarado; 4) seguridad servidor: defensas internas, BD
de archivo, ruta vigilada/destino contenidos en la cuenta;
5) aviso de fallo en el proyecto al entrar en la cuenta,
notificación del sistema no disponible declarada, correo fuera;
6) vecinos servidor/cuentas/F7, tests, bump, autor Angel.
"""

import os
import stat
import threading
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from tests.test_programacion_g11_ruta_vigilada import (
    FILAS3,
    _conectar,
    _xlsx,
)

from etlmaster import __version__
from etlmaster.aplicacion import Servicio
from etlmaster.persistencia import crear_repositorio
from etlmaster.servidor import GestorServidor

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
MADRID = ZoneInfo("Europe/Madrid")
AHORA = datetime(2026, 12, 19, 6, 30, tzinfo=UTC)


def _servicio_servidor(tmp_path, cuenta_dir=None, **extra):
    cuenta_dir = cuenta_dir or (tmp_path / "cuenta" / "datos")
    cuenta_dir.mkdir(parents=True, exist_ok=True)
    repo = crear_repositorio(f"sqlite:///{tmp_path}/srv.db")
    servicio = Servicio(
        repo, retencion_cargas=0, reloj=lambda: AHORA,
        zona_programar=MADRID, modo_servidor=True,
        datos_dir=cuenta_dir, dormir_pasada=lambda segundos: None,
        **extra)
    return servicio, repo, cuenta_dir


def _proyecto_con_ruta(servicio, cuenta_dir):
    pid = servicio.crear_proyecto("Tienda")["id"]
    ruta = cuenta_dir / "ventas.xlsx"
    ruta.write_bytes(_xlsx(FILAS3))
    fuente = servicio.subir_fuente(pid, "ventas.xlsx", ruta.read_bytes())
    salida_id = _conectar(servicio, pid, [fuente["id"]])
    servicio.ejecutar_transformacion(pid)
    servicio.declarar_ruta_vigilada(pid, fuente["id"], str(ruta))
    return pid, fuente["id"], salida_id, ruta


def _crear(servicio, pid, **cambios):
    datos = {"nombre": "Ventas", "frecuencia": "diaria", "hora": "07:30"}
    datos.update(cambios)
    return servicio.crear_programacion(pid, datos)


def _esperar_historial(servicio, pid, programacion_id):
    for _ in range(300):
        datos = servicio.listar_programaciones(pid)
        programacion = next(
            p for p in datos["programaciones"]
            if p["id"] == programacion_id)
        if programacion["historial"] and \
                programacion["historial"][0]["estado"] != "en_curso":
            return datos, programacion["historial"][0]
        time.sleep(0.02)
    raise AssertionError("la pasada no terminó a tiempo")


# --- 6: versión y vecinos ----------------------------------------------


def test_version_y_textos_ui(tmp_path):
    assert __version__ == "0.11.263"
    assert 'version = "0.11.263"' in (
        RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.263" in HTML
    assert "aviso_ultima_pasada" in HTML
    assert "al entrar en la cuenta la tarjeta ya avisa" in HTML
    assert "esperan turno" in HTML
    assert "no está disponible" in HTML


# --- 1 y 2: corre sin ventana, desactivada no, textos -------------------


def test_textos_servidor_honestos_y_declaracion_en_datos(tmp_path):
    servicio, repo, cuenta = _servicio_servidor(tmp_path)
    try:
        pid, _fid, _sid, _ruta = _proyecto_con_ruta(servicio, cuenta)
        datos = servicio.listar_programaciones(pid)
        limite = datos["limite"]
        assert "sin ventana abierta" in limite
        assert "tu equipo esté apagado" in limite
        assert "cuenta activa" in limite
        assert "omitida declarada" in limite
        assert "no se ejecutará de golpe" in limite
        assert "hora es la del sistema del servidor" in limite
        assert "no son del disco de tu equipo" in limite
        assert "base de datos de archivo no" in limite
        assert "esperan turno" in limite
        assert "como mucho 2 a la vez" in limite
        assert "una por cuenta" in limite
        assert "cuota" in limite
        assert "no hay notificación del sistema disponible" in limite
        assert "nunca se avisa por correo" in limite
        assert datos["servidor"]["corre_sin_ventana"] is True
        assert datos["servidor"]["max_pasadas_simultaneas"] == 2
        assert datos["servidor"]["una_pasada_por_cuenta"] is True
        assert datos["servidor"]["espera_turno_no_omite"] is True
        assert datos["servidor"]["cuota_manda_en_pasada_y_destino"] is True
        assert datos["servidor"]["notificacion_sistema_disponible"] is False
        assert datos["servidor"]["correo"] is False
        assert "defensas del servidor" in datos["que_hace"]
        assert "destinos internos bloqueados" in datos["que_hace"]
    finally:
        repo.cerrar()


def test_omitida_al_arrancar_en_servidor_no_habla_de_tu_equipo(tmp_path):
    servicio, repo, cuenta = _servicio_servidor(tmp_path)
    try:
        pid, _fid, _sid, _ruta = _proyecto_con_ruta(servicio, cuenta)
        creada = _crear(servicio, pid)
        # Tocaba ayer y el servidor estaba parado: al arrancar
        # queda omitida declarada con texto de servidor.
        programacion = servicio.repo.listar_programaciones(pid)[0]
        from dataclasses import replace
        servicio.repo.guardar_programacion(replace(
            programacion,
            proxima_en=AHORA - timedelta(days=1)))
        cerradas = servicio.revisar_programaciones(
            AHORA, al_arrancar=True)
        assert len(cerradas) == 1
        assert cerradas[0]["estado"] == "omitida"
        assert "servidor o su equipo estaban parados" in cerradas[0]["error"]
        assert "aplicación abierta en este equipo" not in cerradas[0]["error"]
        assert creada["id"] == cerradas[0]["programacion_id"]
    finally:
        repo.cerrar()


def test_gestor_arranca_sin_login_y_desactivada_no_ejecuta(tmp_path):
    gestor = GestorServidor(
        tmp_path / "servidor", registro_abierto=True,
        iniciar_programadores=False)
    cuenta, _token = gestor.registrar(
        "carmen@empresa.es", "frase larga de prueba")
    otra, _t = gestor.registrar(
        "javier@empresa.es", "otra frase larga de prueba")
    servicio = gestor.servicio_de(cuenta)
    pid = servicio.crear_proyecto("Tienda")["id"]
    datos_dir = gestor.carpeta_cuenta(cuenta.id) / "datos"
    ruta = datos_dir / "ventas.xlsx"
    ruta.write_bytes(_xlsx(FILAS3))
    fuente = servicio.subir_fuente(pid, "ventas.xlsx", ruta.read_bytes())
    _conectar(servicio, pid, [fuente["id"]])
    servicio.ejecutar_transformacion(pid)
    servicio.declarar_ruta_vigilada(pid, fuente["id"], str(ruta))
    creada = _crear(servicio, pid)
    # Sin login: arrancar todos deja el programador de cada activa.
    gestor.iniciar_programadores = True
    try:
        assert gestor.iniciar_todos_los_programadores() == 2
        assert servicio._hilo_programador.is_alive()
        # Desactivada: ni revisión ni ejecutar ahora ejecutan.
        gestor.fijar_rol_admin(cuenta, otra.correo, "admin")
        gestor.fijar_cuenta_activa(cuenta, False)
        assert servicio.revisar_programaciones(
            AHORA + timedelta(days=2)) == []
        with pytest.raises(ValueError, match="desactivada"):
            servicio.ejecutar_programacion_ahora(pid, creada["id"])
        historial = servicio.listar_programaciones(
            pid)["programaciones"][0]["historial"]
        assert historial == []
        # Reactivada, la revisión vuelve a mandar.
        gestor.fijar_cuenta_activa(cuenta, True)
        assert gestor.servicio_de(otra) is not servicio
    finally:
        for serv in list(gestor._servicios.values()):
            serv.detener_programador()


def test_desalojo_cache_no_para_programador_vivo(tmp_path):
    gestor = GestorServidor(
        tmp_path / "servidor", registro_abierto=True,
        iniciar_programadores=True, max_servicios_cache=1)
    try:
        cuentas = [
            gestor.registrar(
                f"cuenta{n}@empresa.es", "frase larga de prueba")[0]
            for n in range(3)]
        assert gestor.iniciar_todos_los_programadores() == 3
        # La cota es 1 pero ningún programador vivo se desaloja.
        assert len(gestor._servicios) == 3
        assert all(
            s._hilo_programador.is_alive()
            for s in gestor._servicios.values())
        assert cuentas
    finally:
        for serv in list(gestor._servicios.values()):
            serv.detener_programador()


# --- 3: serialización y cuotas ------------------------------------------


def test_turno_global_maximo_y_una_por_cuenta(tmp_path):
    gestor = GestorServidor(
        tmp_path / "servidor", iniciar_programadores=False,
        max_pasadas_simultaneas=2)
    assert gestor.max_pasadas_simultaneas == 2
    dentro = []
    maximo = []
    cerrojo = threading.Lock()

    def ocupar():
        with gestor.turno_pasada():
            with cerrojo:
                dentro.append(1)
                maximo.append(len(dentro))
            time.sleep(0.15)
            with cerrojo:
                dentro.pop()

    hilos = [threading.Thread(target=ocupar) for _ in range(6)]
    for hilo in hilos:
        hilo.start()
    for hilo in hilos:
        hilo.join()
    assert max(maximo) == 2
    with pytest.raises(ValueError, match="entre 1 y 16"):
        GestorServidor(tmp_path / "otro", max_pasadas_simultaneas=0)


def test_pasada_espera_turno_y_desactivada_esperando_no_ejecuta(tmp_path):
    servicio, repo, cuenta = _servicio_servidor(tmp_path)
    try:
        pid, _fid, _sid, _ruta = _proyecto_con_ruta(servicio, cuenta)
        creada = _crear(servicio, pid)
        activa = {"si": True}
        servicio.comprobar_cuenta_activa = lambda: activa["si"]
        entro = threading.Event()
        soltar = threading.Event()

        import contextlib

        @contextlib.contextmanager
        def turno_lento():
            entro.set()
            soltar.wait(timeout=5)
            yield

        servicio.turno_pasada_servidor = turno_lento
        servicio.ejecutar_programacion_ahora(pid, creada["id"])
        assert entro.wait(timeout=5)
        # Se desactiva mientras espera turno: al llegar, no ejecuta
        # y la prueba consta omitida con su motivo.
        activa["si"] = False
        soltar.set()
        _datos, vez = _esperar_historial(servicio, pid, creada["id"])
        assert vez["estado"] == "omitida"
        assert "cuenta se desactivó" in vez["error"]
        assert "esperaba su turno" in vez["error"]
    finally:
        repo.cerrar()


def test_cuota_llena_no_trae_y_destino_no_deja_archivo(tmp_path):
    servicio, repo, cuenta = _servicio_servidor(tmp_path)
    try:
        pid, _fid, salida_id, _ruta = _proyecto_con_ruta(servicio, cuenta)
        destino = cuenta / "resultados"
        destino.mkdir()
        creada = _crear(servicio, pid, destino={
            "carpeta": str(destino), "salida_id": salida_id,
            "formato": "csv", "incluir_personales": False})
        contextos = []

        def cuota(bytes_extra, contexto):
            contextos.append(contexto)
            if contexto == "pasada":
                raise ValueError(
                    "Tu cuenta ha llegado a su cuota de 1 MB. "
                    "La pasada programada no se ha ejecutado.")

        servicio.comprobar_cuota_pasada = cuota
        servicio.ejecutar_programacion_ahora(pid, creada["id"])
        datos, vez = _esperar_historial(servicio, pid, creada["id"])
        assert vez["estado"] == "con_error"
        assert "cuota de 1 MB" in vez["error"]
        assert contextos == ["pasada"]  # ni traer ni destino
        assert list(destino.iterdir()) == []
        assert datos["aviso_ultima_pasada"] is not None

        # Cuota que solo bloquea el destino: cifras buenas, archivo
        # no dejado y declarado.
        def cuota_destino(bytes_extra, contexto):
            if contexto == "destino":
                raise ValueError(
                    "Tu cuenta ha llegado a su cuota de 1 MB. "
                    "El archivo de la carpeta destino no se ha "
                    "dejado; las cifras nuevas sí quedan guardadas.")

        servicio.comprobar_cuota_pasada = cuota_destino
        servicio.ejecutar_programacion_ahora(pid, creada["id"])
        _datos, vez = _esperar_historial(servicio, pid, creada["id"])
        assert vez["estado"] == "terminada"
        assert vez["destino_archivo"] is None
        assert "cuota de 1 MB" in (vez["destino_error"] or "")
        assert list(destino.iterdir()) == []
    finally:
        repo.cerrar()


def test_cuota_gestor_mensajes_por_contexto(tmp_path):
    gestor = GestorServidor(
        tmp_path / "servidor", registro_abierto=True,
        iniciar_programadores=False)
    cuenta, _token = gestor.registrar(
        "carmen@empresa.es", "frase larga de prueba")
    admin = cuenta
    gestor.fijar_cuota_admin(admin, cuenta.correo, 1)
    carpeta = gestor.carpeta_cuenta(cuenta.id) / "datos"
    (carpeta / "relleno.bin").write_bytes(b"x" * (2 * 1024 * 1024))
    for contexto, fragmento in (
            ("subida", "No se ha subido nada"),
            ("pasada", "no se ha ejecutado"),
            ("carga", "no ha registrado las cargas"),
            ("destino", "archivo de la carpeta destino no se ha dejado")):
        with pytest.raises(ValueError, match="cuota de 1 MB") as error:
            gestor.comprobar_cuota(cuenta, 1, contexto)
        assert fragmento in str(error.value)


# --- 4: seguridad servidor ----------------------------------------------


def test_ruta_y_destino_fuera_de_reservados_y_enlaces(tmp_path):
    servicio, repo, cuenta = _servicio_servidor(tmp_path)
    try:
        pid, fuente_id, salida_id, _ruta = _proyecto_con_ruta(
            servicio, cuenta)
        # El token de Google nunca es una fuente, aunque viva
        # dentro de datos/ y sea un .json legible.
        token = cuenta / "google_token.json"
        token.write_text('{"access_token": "secreto"}', encoding="utf-8")
        with pytest.raises(ValueError, match="archivos internos"):
            servicio.declarar_ruta_vigilada(pid, fuente_id, str(token))
        # Maquinaria interna tampoco como destino.
        interna = cuenta / "r-paquetes"
        interna.mkdir()
        with pytest.raises(ValueError, match="carpetas internas"):
            _crear(servicio, pid, destino={
                "carpeta": str(interna), "salida_id": salida_id,
                "formato": "csv", "incluir_personales": False})
        # Enlace dentro de la cuenta que apunta fuera: no entra.
        fuera = tmp_path / "fuera.xlsx"
        fuera.write_bytes(_xlsx(FILAS3))
        enlace = cuenta / "enlace.xlsx"
        try:
            enlace.symlink_to(fuera)
        except (OSError, NotImplementedError):
            pytest.skip("sin enlaces simbólicos en este sistema")
        with pytest.raises(ValueError, match="archivos internos"):
            servicio.declarar_ruta_vigilada(pid, fuente_id, str(enlace))
        # Y si la ruta guardada se sustituye por un enlace al
        # token, al leer tampoco se lee.
        ruta = cuenta / "ventas.xlsx"
        ruta.unlink()
        ruta.symlink_to(token)
        creada = _crear(servicio, pid)
        servicio.ejecutar_programacion_ahora(pid, creada["id"])
        _datos, vez = _esperar_historial(servicio, pid, creada["id"])
        assert vez["estado"] == "con_error"
        assert "secreto" not in vez["error"]
    finally:
        repo.cerrar()


def test_destino_servidor_solo_para_la_duena(tmp_path):
    if os.name == "nt":
        pytest.skip("permisos POSIX")
    servicio, repo, cuenta = _servicio_servidor(tmp_path)
    try:
        pid, _fid, salida_id, _ruta = _proyecto_con_ruta(servicio, cuenta)
        destino = cuenta / "resultados"
        destino.mkdir()
        creada = _crear(servicio, pid, destino={
            "carpeta": str(destino), "salida_id": salida_id,
            "formato": "csv", "incluir_personales": False})
        servicio.ejecutar_programacion_ahora(pid, creada["id"])
        _datos, vez = _esperar_historial(servicio, pid, creada["id"])
        assert vez["estado"] == "terminada"
        archivo = Path(vez["destino_archivo"])
        assert stat.S_IMODE(archivo.stat().st_mode) == 0o600
    finally:
        repo.cerrar()


def test_bd_archivo_en_servidor_bloquea_la_pasada(tmp_path):
    servicio, repo, cuenta = _servicio_servidor(tmp_path)
    try:
        pid = servicio.crear_proyecto("Tienda")["id"]
        # Fuente BD de archivo guardada (detalle de otra época):
        # en servidor ni se intenta conectar al archivo.
        from etlmaster.dominio import Fuente
        fuente = Fuente(
            id="f1", proyecto_id=pid, nombre="Ventas BD",
            origen="base_datos", tipo_archivo="base_datos",
            huella_sha256="0" * 64, columnas=(), creado_en=AHORA,
            detalle={"tipo": "sqlite", "tabla": "ventas",
                     "base_datos": str(cuenta / "otra.db")})
        servicio.repo.guardar_fuente(fuente)
        assert servicio._clase_pasada(fuente) == "no_en_servidor"
        texto = servicio._texto_clase_pasada(fuente)
        assert "en el servidor no se conecta a archivos" in texto
    finally:
        repo.cerrar()


# --- 5: aviso al entrar en la cuenta ------------------------------------


def test_aviso_en_tarjeta_al_entrar_y_sin_notificacion_ni_correo(tmp_path):
    servicio, repo, cuenta = _servicio_servidor(tmp_path)
    try:
        pid, _fid, _sid, ruta = _proyecto_con_ruta(servicio, cuenta)
        creada = _crear(servicio, pid)
        ruta.unlink()  # la pasada fallará: archivo renovado ausente
        servicio.ejecutar_programacion_ahora(pid, creada["id"])
        datos, vez = _esperar_historial(servicio, pid, creada["id"])
        assert vez["estado"] == "con_error"
        assert "notificación del sistema" in vez["error"]
        assert "en el servidor no hay notificación" in vez["error"]
        assert "Nunca se avisa por correo" in vez["error"]
        aviso = datos["aviso_ultima_pasada"]
        assert aviso is not None
        assert "al entrar en tu cuenta" in aviso["aviso_al_entrar_texto"]
        assert "no hay notificación del sistema disponible" in \
            aviso["aviso_al_entrar_texto"]
        assert "nunca se avisa por correo" in aviso["aviso_al_entrar_texto"]
        # Tarjeta de proyecto al entrar en la cuenta, sin abrirlo.
        tarjetas = servicio.listar_proyectos()
        tarjeta = next(t for t in tarjetas if t["id"] == pid)
        assert tarjeta["aviso_ultima_pasada"] is not None
        assert tarjeta["aviso_ultima_pasada"]["programacion_nombre"] == \
            "Ventas"
        # Y al entrar en el proyecto y en el Dashboard sigue ahí.
        assert servicio.detalle_proyecto(pid)["aviso_ultima_pasada"]
    finally:
        repo.cerrar()
