"""G3.2 segundo plano local (0.11.253): independencia de la ventana.

Decisiones Angel: D1 traer+ejecutar+resultado en carpeta, D2 segundo
plano + servidor, D4 pasada completa o nada, D10 correo fuera.
Matriz previa: fase3/matriz-g32.md. El registro de arranque al
iniciar sesión lo hará el instalador Windows posterior: aquí se
declara, no se simula. Las pruebas de instancia única, parada y
negativas usan procesos reales y cerrojo real entre procesos.
"""

import hashlib
import json
import os
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from etlmaster import __version__
from etlmaster.aplicacion import Servicio
from etlmaster.cerrojo_programador import (
    intentar_cerrojo_programador,
    ruta_cerrojo_programador,
)
from etlmaster.cli import _vigilar_relevo_programador
from etlmaster.config import Config
from etlmaster.dominio import Columna, Ejecucion, EjecucionProgramada, Tabla
from etlmaster.formatos import escribir_xlsx
from etlmaster.persistencia import crear_repositorio

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
FILAS3 = [
    {"fecha": "2026-12-01", "importe": 10},
    {"fecha": "2026-12-02", "importe": 20},
    {"fecha": "2026-12-03", "importe": 30},
]
FILAS4 = FILAS3 + [{"fecha": "2026-12-04", "importe": 40}]


def _xlsx(filas):
    return escribir_xlsx(Tabla(
        columnas=(Columna("fecha", "texto"), Columna("importe", "numero")),
        filas=tuple(filas)))


def _servicio(tmp_path, nombre="g32.db", **kwargs):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/{nombre}")
    return Servicio(
        repo, retencion_cargas=0,
        notificador=lambda titulo, mensaje: {
            "intentada": True, "entregada": True, "motivo": ""},
        dormir_pasada=lambda segundos: None, **kwargs)


def _proyecto_excel(servicio, tmp_path):
    """Proyecto con ventas.xlsx (suma 60) y ruta vigilada declarada."""
    pid = servicio.crear_proyecto("Tienda")["id"]
    ruta = tmp_path / "carpeta" / "ventas.xlsx"
    ruta.parent.mkdir(exist_ok=True)
    ruta.write_bytes(_xlsx(FILAS3))
    fuente = servicio.subir_fuente(pid, "ventas.xlsx", ruta.read_bytes())
    flujo = servicio.obtener_flujo(pid)
    nodos = [n for n in flujo["nodos"] if n["tipo"] == "fuente"]
    if not any(n.get("fuente_id") == fuente["id"] for n in nodos):
        nodos.append({
            "id": "nodo-fuente-0", "tipo": "fuente", "accion": None,
            "fuente_id": fuente["id"], "nombre": "fuente",
            "parametros": {}, "x": 40, "y": 40})
    nodo_fuente = next(
        n["id"] for n in nodos if n.get("fuente_id") == fuente["id"])
    nodos.append({
        "id": "salida-1", "tipo": "salida", "accion": None,
        "fuente_id": None, "nombre": "resultado", "parametros": {},
        "x": 640, "y": 40})
    servicio.guardar_flujo(pid, nodos, [{
        "id": "c-0", "origen_id": nodo_fuente, "destino_id": "salida-1",
        "salida": "correcta", "puerto": 0}])
    servicio.ejecutar_transformacion(pid)
    servicio.declarar_ruta_vigilada(pid, fuente["id"], str(ruta))
    salida_id = servicio.repo.listar_salidas(pid)[0].id
    return pid, fuente["id"], salida_id, ruta


def _suma(servicio, pid, salida_id):
    filas = servicio.resultado_salida(pid, salida_id).get("filas") or []
    return sum(float(f["importe"]) for f in filas), len(filas)


def _programacion_vencida(servicio, pid, hace_segundos=30):
    creada = servicio.crear_programacion(pid, {
        "nombre": "Ventas de cada mañana", "frecuencia": "diaria",
        "hora": "07:30"})
    guardada = servicio.repo.listar_programaciones(pid)[0]
    servicio.repo.guardar_programacion(replace(
        guardada,
        proxima_en=datetime.now(UTC) - timedelta(seconds=hace_segundos)))
    return creada["id"]


def _entorno(tmp_path, **extra):
    entorno = dict(os.environ)
    entorno["PYTHONPATH"] = str(RAIZ / "src")
    entorno["ETLMASTER_DATABASE_URL"] = f"sqlite:///{tmp_path}/g32.db"
    entorno.pop("ETLMASTER_MODO_SERVIDOR", None)
    entorno.update(extra)
    return entorno


def _lanzar(tmp_path, nombre, argumentos, **extra):
    # Vive lo que vive el proceso lanzado; se cierra en _parar.
    salida = open(  # noqa: SIM115
        tmp_path / nombre, "w", encoding="utf-8")
    proceso = subprocess.Popen(
        [sys.executable, "-m", "etlmaster.cli", *argumentos],
        cwd=tmp_path, env=_entorno(tmp_path, **extra),
        stdout=salida, stderr=subprocess.STDOUT, text=True)
    proceso._salida = salida
    proceso._ruta_salida = tmp_path / nombre
    return proceso


def _texto(proceso):
    proceso._salida.flush()
    return proceso._ruta_salida.read_text(encoding="utf-8")


def _esperar_texto(proceso, fragmento, segundos=30):
    limite = time.monotonic() + segundos
    while time.monotonic() < limite:
        if fragmento in _texto(proceso):
            return
        if proceso.poll() is not None:
            break
        time.sleep(0.1)
    raise AssertionError(
        f"no apareció {fragmento!r}; salida:\n{_texto(proceso)}")


def _parar(proceso, senal=signal.SIGTERM):
    if proceso.poll() is None:
        proceso.send_signal(senal)
    try:
        return proceso.wait(timeout=30)
    finally:
        proceso._salida.close()


def _puerto_libre():
    with socket.socket() as sonda:
        sonda.bind(("127.0.0.1", 0))
        return sonda.getsockname()[1]


def _esperar_http(puerto, segundos=30):
    limite = time.monotonic() + segundos
    while time.monotonic() < limite:
        try:
            with urllib.request.urlopen(
                    f"http://127.0.0.1:{puerto}/", timeout=2) as respuesta:
                return respuesta.status
        except OSError:
            time.sleep(0.2)
    raise AssertionError("la aplicación no respondió por HTTP")


# --- Versión y textos ---------------------------------------------------


def test_version_y_textos_verdad_nueva(tmp_path):
    assert __version__ == "0.11.263"
    assert 'version = "0.11.263"' in (
        RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.263" in HTML
    servicio = _servicio(tmp_path)
    try:
        pid = servicio.crear_proyecto("Tienda")["id"]
        datos = servicio.listar_programaciones(pid)
        for texto in (datos["limite"], datos["que_hace"]):
            assert "segundo plano" in texto
            assert "etlmaster programador" in texto
            assert "cerrar la ventana no para" in texto.lower()
            assert "equipo apagado" in texto
            assert "sesión cerrada" in texto
            assert "2 minutos" in texto
            assert "instalador" in texto
            assert "se arranca a mano" in texto
            assert "otro equipo" in texto
            assert "otro usuario del sistema" in texto
        assert datos["segundo_plano"]["corre_sin_ventana"] is True
        assert datos["segundo_plano"]["comando"] == "etlmaster programador"
        assert datos["segundo_plano"][
            "un_solo_programador_por_base"] is True
        assert datos["segundo_plano"][
            "programador_externo_en_marcha"] is False
        assert datos["segundo_plano"][
            "arranque_automatico_sesion"] is False
        assert datos["segundo_plano"]["correo"] is False
        assert datos["servidor"] is None
    finally:
        servicio.repo.cerrar()
    # Ninguna promesa vieja queda en la interfaz ni en el README.
    for viejo in ("solo con ETLMaster en marcha",
                  "Solo se ejecuta con ETLMaster en marcha",
                  "ningún servicio en segundo plano",
                  "todavía no hay servicio en segundo plano"):
        assert viejo not in HTML
    readme = (RAIZ / "README.md").read_text(encoding="utf-8")
    assert "etlmaster programador" in readme
    assert "instalador" in readme


def test_limite_declara_programador_externo_en_marcha(tmp_path):
    servicio = _servicio(tmp_path, programador_externo=True)
    try:
        pid = servicio.crear_proyecto("Tienda")["id"]
        datos = servicio.listar_programaciones(pid)
        assert datos["segundo_plano"][
            "programador_externo_en_marcha"] is True
        assert "ya está en marcha en segundo plano" in datos["limite"]
        assert "esta ventana no arranca otro" in datos["limite"]
    finally:
        servicio.repo.cerrar()


# --- Cerrojo: dónde vive y unicidad -------------------------------------


def test_ruta_cerrojo_por_base(tmp_path, monkeypatch):
    absoluta = ruta_cerrojo_programador(f"sqlite:///{tmp_path}/base.db")
    assert absoluta == tmp_path / "base.db.programador.lock"
    monkeypatch.chdir(tmp_path)
    relativa = ruta_cerrojo_programador("sqlite:///base.db")
    assert relativa == absoluta
    otra = ruta_cerrojo_programador(f"sqlite:///{tmp_path}/otra.db")
    assert otra != absoluta
    assert ruta_cerrojo_programador("sqlite:///:memory:") is None
    # Base remota: cerrojo en sitio estable por usuario del sistema;
    # la carpeta de datos no lo mueve y la credencial no se escribe.
    monkeypatch.setenv("HOME", str(tmp_path / "casa"))
    remota = ruta_cerrojo_programador(
        "postgresql+psycopg://usuaria:secreto@host:5432/etlmaster",
        tmp_path / "datos")
    assert remota.parent == tmp_path / "casa" / ".etlmaster"
    assert "secreto" not in remota.name
    assert "usuaria" not in remota.name


def test_cerrojo_segundo_intento_denegado_y_liberado(tmp_path):
    url = f"sqlite:///{tmp_path}/base.db"
    primero = intentar_cerrojo_programador(url)
    assert primero is not None and primero.tomado
    try:
        assert intentar_cerrojo_programador(url) is None
        # Otra base en la misma carpeta no queda bloqueada.
        otro = intentar_cerrojo_programador(
            f"sqlite:///{tmp_path}/otra.db")
        assert otro is not None
        otro.liberar()
    finally:
        primero.liberar()
    # Liberado: el siguiente lo toma; el archivo queda, vacío de datos.
    siguiente = intentar_cerrojo_programador(url)
    assert siguiente is not None
    siguiente.liberar()
    assert (tmp_path / "base.db.programador.lock").exists()


def test_cerrojo_misma_base_otro_nombre_no_duplica(tmp_path):
    # Enlace duro: dos nombres, la misma base. El segundo nombre
    # tampoco puede llevarse el programador.
    base = tmp_path / "base.db"
    base.touch()
    alias = tmp_path / "alias.db"
    os.link(base, alias)
    primero = intentar_cerrojo_programador(f"sqlite:///{base}")
    assert primero is not None
    try:
        assert intentar_cerrojo_programador(f"sqlite:///{alias}") is None
    finally:
        primero.liberar()
    por_alias = intentar_cerrojo_programador(f"sqlite:///{alias}")
    assert por_alias is not None
    por_alias.liberar()


def test_servicio_externo_no_cierra_en_curso_ajena(tmp_path):
    servicio = _servicio(tmp_path)
    pid, _fuente, _salida, _ruta = _proyecto_excel(servicio, tmp_path)
    programacion_id = _programacion_vencida(
        servicio, pid, hace_segundos=-3600)
    servicio.repo.guardar_ejecucion_programada(EjecucionProgramada(
        id="vez-en-curso", programacion_id=programacion_id,
        proyecto_id=pid, origen="programada",
        prevista_para=datetime.now(UTC), estado="en_curso",
        iniciada_en=datetime.now(UTC)))
    servicio.repo.cerrar()
    # Con el programador en otro proceso, abrir no marca interrumpida
    # la pasada viva de ese proceso.
    externo = _servicio(tmp_path, programador_externo=True)
    try:
        veces = externo.repo.listar_ejecuciones_programadas(
            programacion_id)
        assert [v.estado for v in veces] == ["en_curso"]
    finally:
        externo.repo.cerrar()
    # Sin programador externo, la interrumpida se cierra en llano.
    propio = _servicio(tmp_path)
    try:
        veces = propio.repo.listar_ejecuciones_programadas(
            programacion_id)
        assert [v.estado for v in veces] == ["con_error"]
        assert "se paró mientras esta ejecución" in veces[0].error
    finally:
        propio.repo.cerrar()


def test_relevo_al_morir_el_externo_declara_omitida(tmp_path):
    servicio = _servicio(tmp_path, programador_externo=True)
    pid, _fuente, _salida, _ruta = _proyecto_excel(servicio, tmp_path)
    # Venció hace 10 minutos: al tomar el relevo queda omitida
    # declarada, sin ejecutarse de golpe.
    _programacion_vencida(servicio, pid, hace_segundos=600)
    url = f"sqlite:///{tmp_path}/g32.db"
    externo = intentar_cerrojo_programador(url)
    assert externo is not None
    titular = {"cerrojo": None}
    parar = threading.Event()
    config = Config(database_url=url)
    _vigilar_relevo_programador(servicio, config, titular, parar)
    try:
        time.sleep(1)
        assert servicio.programador_externo is True
        externo.liberar()
        limite = time.monotonic() + 20
        while servicio.programador_externo and \
                time.monotonic() < limite:
            time.sleep(0.1)
        assert servicio.programador_externo is False
        # La primera revisión tras el relevo declara la omitida.
        historial = []
        limite = time.monotonic() + 20
        while time.monotonic() < limite:
            datos = servicio.listar_programaciones(pid)
            historial = datos["programaciones"][0]["historial"]
            if historial:
                break
            time.sleep(0.1)
        assert historial and historial[0]["estado"] == "omitida"
        assert "segundo plano" in historial[0]["error"]
    finally:
        parar.set()
        servicio.detener_programador(timeout=None)
        if titular["cerrojo"] is not None:
            titular["cerrojo"].liberar()
        servicio.repo.cerrar()


def test_detener_espera_la_pasada_en_curso(tmp_path):
    servicio = _servicio(tmp_path)
    pid = servicio.crear_proyecto("Tienda")["id"]
    assert pid
    dentro = threading.Event()
    soltar = threading.Event()

    def revisar_lento(al_arrancar=False):
        dentro.set()
        soltar.wait(timeout=30)
        return []

    servicio.revisar_programaciones = revisar_lento
    servicio.iniciar_programador(intervalo_segundos=60)
    try:
        assert dentro.wait(timeout=10)
        parado = threading.Event()

        def detener():
            servicio.detener_programador(timeout=None)
            parado.set()

        hilo = threading.Thread(target=detener)
        hilo.start()
        # Mientras la pasada sigue, la parada no termina.
        assert not parado.wait(timeout=1)
        soltar.set()
        assert parado.wait(timeout=10)
        hilo.join(timeout=10)
    finally:
        soltar.set()
        servicio.detener_programador(timeout=None)
        servicio.repo.cerrar()


# --- Procesos reales ------------------------------------------------------


def test_segundo_plano_arranca_sin_puerto_y_para_limpio(tmp_path):
    puerto = _puerto_libre()
    proceso = _lanzar(
        tmp_path, "segundo-plano.txt", ["programador"],
        ETLMASTER_PUERTO=str(puerto))
    try:
        _esperar_texto(proceso, "en segundo plano en marcha, sin ventana")
        texto = _texto(proceso)
        assert "equipo esté encendido" in texto
        assert "sesión abierta" in texto
        assert "2 minutos o menos" in texto
        assert "omitida declarada al volver" in texto
        assert "instalador" in texto
        assert "se arranca a mano" in texto
        assert "Ctrl+C" in texto
        assert "Nunca se avisa por correo" in texto
        # Sin servidor web: el puerto de la app no escucha.
        with pytest.raises(OSError):
            socket.create_connection(("127.0.0.1", puerto), timeout=1)
        # Segundo proceso sobre la misma base: denegado, salida != 0.
        segundo = subprocess.run(
            [sys.executable, "-m", "etlmaster.cli", "programador"],
            cwd=tmp_path, env=_entorno(tmp_path),
            capture_output=True, text=True, timeout=30)
        assert segundo.returncode == 1
        assert "ya hay un programador en marcha" in segundo.stdout
        assert "No se ha tocado nada" in segundo.stdout
        assert proceso.poll() is None
    finally:
        codigo = _parar(proceso)
    assert codigo == 0
    texto = (tmp_path / "segundo-plano.txt").read_text(encoding="utf-8")
    assert "Programador en segundo plano parado" in texto


def test_segunda_senal_no_corrompe_la_parada(tmp_path):
    proceso = _lanzar(tmp_path, "segundo-plano.txt", ["programador"])
    _esperar_texto(proceso, "en segundo plano en marcha")
    proceso.send_signal(signal.SIGTERM)
    proceso.send_signal(signal.SIGTERM)
    assert _parar(proceso) == 0


def test_cerrojo_liberado_tras_cierre_brusco(tmp_path):
    proceso = _lanzar(tmp_path, "primero.txt", ["programador"])
    _esperar_texto(proceso, "en segundo plano en marcha")
    proceso.kill()  # SIGKILL: el SO libera el cerrojo.
    assert proceso.wait(timeout=30) != 0
    proceso._salida.close()
    # El archivo cerrojo queda, pero no bloquea al siguiente.
    assert (tmp_path / "g32.db.programador.lock").exists()
    siguiente = _lanzar(tmp_path, "segundo.txt", ["programador"])
    try:
        _esperar_texto(siguiente, "en segundo plano en marcha")
    finally:
        assert _parar(siguiente) == 0


def test_app_primero_segundo_plano_denegado_sin_tocar(tmp_path):
    servicio = _servicio(tmp_path)
    pid, _fuente, _salida, _ruta = _proyecto_excel(servicio, tmp_path)
    programacion_id = _programacion_vencida(
        servicio, pid, hace_segundos=-3600)
    servicio.repo.guardar_ejecucion_programada(EjecucionProgramada(
        id="vez-en-curso", programacion_id=programacion_id,
        proyecto_id=pid, origen="programada",
        prevista_para=datetime.now(UTC), estado="en_curso",
        iniciada_en=datetime.now(UTC)))
    servicio.repo.cerrar()
    puerto = _puerto_libre()
    app = _lanzar(tmp_path, "app.txt", [], ETLMASTER_PUERTO=str(puerto))
    try:
        assert _esperar_http(puerto) == 200
        denegado = subprocess.run(
            [sys.executable, "-m", "etlmaster.cli", "programador"],
            cwd=tmp_path, env=_entorno(tmp_path),
            capture_output=True, text=True, timeout=30)
        assert denegado.returncode == 1
        assert "ya hay un programador en marcha" in denegado.stdout
        assert "cierra antes la aplicación" in denegado.stdout
    finally:
        _parar(app)
    # La negativa no tocó nada: la vez que la app cerró al arrancar
    # como interrumpida sigue siendo la única y no nació otra.
    repo = crear_repositorio(f"sqlite:///{tmp_path}/g32.db")
    try:
        veces = repo.listar_ejecuciones_programadas(programacion_id)
        assert [v.estado for v in veces] == ["con_error"]
    finally:
        repo.cerrar()


def test_segundo_plano_primero_app_abre_sin_duplicar(tmp_path):
    servicio = _servicio(tmp_path)
    pid, _fuente, _salida, _ruta = _proyecto_excel(servicio, tmp_path)
    programacion_id = _programacion_vencida(
        servicio, pid, hace_segundos=-3600)
    servicio.repo.cerrar()
    segundo = _lanzar(tmp_path, "segundo-plano.txt", ["programador"])
    try:
        _esperar_texto(segundo, "en segundo plano en marcha")
        # Pasada «en curso» del segundo plano: abrir la app no puede
        # marcarla interrumpida ni arrancar otro programador.
        repo = crear_repositorio(f"sqlite:///{tmp_path}/g32.db")
        repo.guardar_ejecucion_programada(EjecucionProgramada(
            id="vez-en-curso", programacion_id=programacion_id,
            proyecto_id=pid, origen="programada",
            prevista_para=datetime.now(UTC), estado="en_curso",
            iniciada_en=datetime.now(UTC)))
        repo.cerrar()
        puerto = _puerto_libre()
        app = _lanzar(
            tmp_path, "app.txt", [], ETLMASTER_PUERTO=str(puerto))
        try:
            assert _esperar_http(puerto) == 200
            _esperar_texto(app, "esta ventana no arranca otro")
            with urllib.request.urlopen(
                    f"http://127.0.0.1:{puerto}/api/proyectos/{pid}"
                    "/programaciones", timeout=5) as respuesta:
                datos = json.loads(respuesta.read())
            assert datos["segundo_plano"][
                "programador_externo_en_marcha"] is True
            assert "ya está en marcha en segundo plano" in datos["limite"]
        finally:
            _parar(app)
        repo = crear_repositorio(f"sqlite:///{tmp_path}/g32.db")
        try:
            veces = repo.listar_ejecuciones_programadas(programacion_id)
            assert [v.estado for v in veces] == ["en_curso"]
        finally:
            repo.cerrar()
        assert segundo.poll() is None
    finally:
        assert _parar(segundo) == 0


def test_pasada_real_del_segundo_plano_trae_y_ejecuta(tmp_path):
    servicio = _servicio(tmp_path)
    pid, _fuente, salida_id, ruta = _proyecto_excel(servicio, tmp_path)
    assert _suma(servicio, pid, salida_id) == (60, 3)
    programacion_id = _programacion_vencida(servicio, pid, hace_segundos=30)
    servicio.repo.cerrar()
    # Excel renovado en la misma carpeta y con el mismo nombre.
    ruta.write_bytes(_xlsx(FILAS4))
    proceso = _lanzar(tmp_path, "segundo-plano.txt", ["programador"])
    try:
        _esperar_texto(proceso, "en segundo plano en marcha")
        limite = time.monotonic() + 60
        estado = None
        while time.monotonic() < limite:
            repo = crear_repositorio(f"sqlite:///{tmp_path}/g32.db")
            try:
                veces = repo.listar_ejecuciones_programadas(
                    programacion_id)
                if veces and veces[0].estado != "en_curso":
                    estado = veces[0].estado
                    break
            finally:
                repo.cerrar()
            time.sleep(0.5)
        assert estado == "terminada"
    finally:
        assert _parar(proceso) == 0
    comprobacion = _servicio(tmp_path, programador_externo=True)
    try:
        assert _suma(comprobacion, pid, salida_id) == (100, 4)
        datos = comprobacion.listar_programaciones(pid)
        historial = datos["programaciones"][0]["historial"]
        assert len(historial) == 1
        assert historial[0]["estado"] == "terminada"
    finally:
        comprobacion.repo.cerrar()


def test_modo_servidor_se_niega_sin_arrancar_nada(tmp_path):
    servidor_dir = tmp_path / "servidor"
    resultado = subprocess.run(
        [sys.executable, "-m", "etlmaster.cli", "programador"],
        cwd=tmp_path,
        env=_entorno(
            tmp_path, ETLMASTER_MODO_SERVIDOR="1",
            ETLMASTER_SERVIDOR_DIR=str(servidor_dir)),
        capture_output=True, text=True, timeout=30)
    assert resultado.returncode == 1
    assert "ya corre con el servidor" in resultado.stdout
    assert "No se ha arrancado nada" in resultado.stdout
    assert not servidor_dir.exists()


def test_programador_con_argumentos_no_arranca_nada(tmp_path):
    resultado = subprocess.run(
        [sys.executable, "-m", "etlmaster.cli", "programador", "ahora"],
        cwd=tmp_path, env=_entorno(tmp_path),
        capture_output=True, text=True, timeout=30)
    assert resultado.returncode == 2
    assert "Uso: etlmaster programador" in resultado.stdout
    assert not (tmp_path / "g32.db").exists()
    ayuda = subprocess.run(
        [sys.executable, "-m", "etlmaster.cli", "--help"],
        cwd=tmp_path, env=_entorno(tmp_path),
        capture_output=True, text=True, timeout=30)
    assert ayuda.returncode == 0
    assert "etlmaster programador" in ayuda.stdout
    assert "sin ventana" in ayuda.stdout


# --- Corrección tras QA ciega 0.11.250 (D-1, P-1 a P-5) -----------------


def test_ruta_cerrojo_uri_file_es_la_misma_base(tmp_path, monkeypatch):
    # D-1: la misma base SQLite escrita como URI file: lleva el
    # mismo cerrojo que la forma normal, en todas sus escrituras.
    normal = ruta_cerrojo_programador(f"sqlite:///{tmp_path}/base.db")
    assert ruta_cerrojo_programador(
        f"sqlite:///file:{tmp_path}/base.db?uri=true") == normal
    assert ruta_cerrojo_programador(
        f"sqlite:///file:{tmp_path}/base.db?uri=true&mode=ro") == normal
    assert ruta_cerrojo_programador(
        f"sqlite:///file://localhost{tmp_path}/base.db?uri=true") == normal
    monkeypatch.chdir(tmp_path)
    assert ruta_cerrojo_programador(
        "sqlite:///file:base.db?uri=true") == normal
    assert ruta_cerrojo_programador(
        "sqlite:///file:./base.db?uri=true") == normal
    assert ruta_cerrojo_programador(
        "sqlite:///file:otra.db?uri=true") != normal
    # Codificación %XX en el nombre: mismo archivo, mismo cerrojo.
    con_espacio = ruta_cerrojo_programador(
        f"sqlite:///{tmp_path}/mi base.db")
    assert ruta_cerrojo_programador(
        f"sqlite:///file:{tmp_path}/mi%20base.db?uri=true") == con_espacio
    # En memoria por URI: cada proceso la suya, sin cerrojo.
    assert ruta_cerrojo_programador(
        "sqlite:///file::memory:?cache=shared&uri=true") is None
    assert ruta_cerrojo_programador(
        "sqlite:///file:base.db?mode=memory&cache=shared&uri=true") is None
    # Sin uri=true, «file:base.db» es un archivo literal distinto,
    # como lo abre SQLite: no se confunde con base.db.
    assert ruta_cerrojo_programador("sqlite:///file:base.db") != normal


def test_uri_file_no_duplica_programador_procesos_reales(tmp_path):
    # D-1/P-5: segundo plano normal + URI denegado sin tocar la
    # base, y al revés; app por URI + programador normal denegado.
    uri_absoluta = f"sqlite:///file:{tmp_path}/g32.db?uri=true"
    segundo = _lanzar(tmp_path, "segundo-plano.txt", ["programador"])
    try:
        _esperar_texto(segundo, "en segundo plano en marcha")
        base = tmp_path / "g32.db"
        huella_antes = hashlib.sha256(base.read_bytes()).hexdigest()
        mtime_antes = base.stat().st_mtime_ns
        for uri in (uri_absoluta, "sqlite:///file:g32.db?uri=true"):
            denegado = subprocess.run(
                [sys.executable, "-m", "etlmaster.cli", "programador"],
                cwd=tmp_path,
                env=_entorno(tmp_path, ETLMASTER_DATABASE_URL=uri),
                capture_output=True, text=True, timeout=30)
            assert denegado.returncode == 1
            assert "ya hay un programador en marcha" in denegado.stdout
            assert "No se ha tocado nada" in denegado.stdout
        # La negativa por URI no tocó la base.
        assert hashlib.sha256(base.read_bytes()).hexdigest() == huella_antes
        assert base.stat().st_mtime_ns == mtime_antes
        assert segundo.poll() is None
    finally:
        assert _parar(segundo) == 0
    # Al revés: dueño por URI, el de la forma normal se niega.
    dueno_uri = _lanzar(
        tmp_path, "segundo-uri.txt", ["programador"],
        ETLMASTER_DATABASE_URL=uri_absoluta)
    try:
        _esperar_texto(dueno_uri, "en segundo plano en marcha")
        denegado = subprocess.run(
            [sys.executable, "-m", "etlmaster.cli", "programador"],
            cwd=tmp_path, env=_entorno(tmp_path),
            capture_output=True, text=True, timeout=30)
        assert denegado.returncode == 1
        assert "ya hay un programador en marcha" in denegado.stdout
    finally:
        assert _parar(dueno_uri) == 0
    # App abierta por URI: el segundo plano normal tampoco duplica.
    puerto = _puerto_libre()
    app = _lanzar(
        tmp_path, "app-uri.txt", [], ETLMASTER_PUERTO=str(puerto),
        ETLMASTER_DATABASE_URL=uri_absoluta)
    try:
        assert _esperar_http(puerto) == 200
        denegado = subprocess.run(
            [sys.executable, "-m", "etlmaster.cli", "programador"],
            cwd=tmp_path, env=_entorno(tmp_path),
            capture_output=True, text=True, timeout=30)
        assert denegado.returncode == 1
        assert "ya hay un programador en marcha" in denegado.stdout
    finally:
        assert _parar(app) == 0
    # La URI no creó carpetas basura en el directorio de trabajo.
    assert not (tmp_path / "file:").exists()


def test_huella_remota_sin_credenciales_ni_datos_dir(tmp_path, monkeypatch):
    # P-1: misma base remota con otra credencial, otro driver, el
    # puerto por defecto sin escribir, alias de este equipo u otra
    # carpeta de datos: mismo cerrojo, y se excluyen de verdad.
    monkeypatch.setenv("HOME", str(tmp_path / "casa"))
    centinela = "CENTINELA-SECRETO-P1"
    primera = ruta_cerrojo_programador(
        f"postgresql://carmen:{centinela}@127.0.0.1:5432/tienda",
        tmp_path / "datos-uno")
    segunda = ruta_cerrojo_programador(
        "postgresql+psycopg://otro:otra-clave@localhost/tienda"
        "?sslmode=require",
        tmp_path / "datos-dos")
    assert primera == segunda
    assert primera.parent == tmp_path / "casa" / ".etlmaster"
    assert centinela not in primera.name
    assert "carmen" not in primera.name
    # Otra base, otro puerto u otro equipo: otro cerrojo.
    assert ruta_cerrojo_programador(
        "postgresql://carmen:x@127.0.0.1:5432/otra") != primera
    assert ruta_cerrojo_programador(
        "postgresql://carmen:x@127.0.0.1:5433/tienda") != primera
    assert ruta_cerrojo_programador(
        "postgresql://carmen:x@servidor.local:5432/tienda") != primera
    tomado = intentar_cerrojo_programador(
        f"postgresql://carmen:{centinela}@127.0.0.1:5432/tienda",
        tmp_path / "datos-uno")
    assert tomado is not None
    try:
        assert intentar_cerrojo_programador(
            "postgresql://otro:otra-clave@localhost/tienda",
            tmp_path / "datos-dos") is None
    finally:
        tomado.liberar()
    # Ni el nombre ni el contenido del cerrojo llevan la credencial.
    assert centinela.encode() not in primera.read_bytes()
    siguiente = intentar_cerrojo_programador(
        "postgresql://otro:otra-clave@localhost/tienda")
    assert siguiente is not None
    siguiente.liberar()


def test_base_inalcanzable_mensaje_llano_sin_traceback(tmp_path):
    # P-2: programador, aplicación y migrar con la base remota
    # inalcanzable salen en llano, salida 1, sin traceback, sin la
    # credencial y sin dejar cerrojo tomado ni estado a medias.
    centinela = "CENTINELA-SECRETO-P2"
    entorno = _entorno(
        tmp_path,
        ETLMASTER_DATABASE_URL=(
            f"postgresql://carmen:{centinela}@127.0.0.1:1/tienda"),
        HOME=str(tmp_path / "casa"))
    for argumentos, que in (
            (["programador"], "el programador en segundo plano"),
            ([], "la aplicación"),
            (["migrar"], "No se ha migrado")):
        resultado = subprocess.run(
            [sys.executable, "-m", "etlmaster.cli", *argumentos],
            cwd=tmp_path, env=entorno,
            capture_output=True, text=True, timeout=60)
        salida = resultado.stdout + resultado.stderr
        assert resultado.returncode == 1
        assert que in salida
        assert "no se ha podido abrir la base de datos" in salida
        assert "Revisa" in salida
        assert "ETLMASTER_DATABASE_URL" in salida
        assert "Traceback" not in salida
        assert centinela not in salida
    # Sin estado a medias: solo el archivo cerrojo vacío en su sitio
    # estable, y liberado (el siguiente intento no dice que ya hay
    # un programador en marcha).
    archivos = sorted(
        str(ruta.relative_to(tmp_path))
        for ruta in tmp_path.rglob("*") if ruta.is_file())
    assert len(archivos) == 1
    assert archivos[0].startswith("casa/.etlmaster/programador-")
    assert archivos[0].endswith(".lock")


def _ejecucion_ejecutando(servicio, proyecto_id, ejecucion_id):
    servicio.repo.guardar_ejecucion(Ejecucion(
        id=ejecucion_id, proyecto_id=proyecto_id, estado="ejecutando",
        iniciada_en=datetime.now(UTC), terminada_en=None,
        duracion_ms=0, resumen={}, registro=()), [])


def test_relevo_no_marca_detenida_la_manual_propia_en_curso(tmp_path):
    # P-3 residual: Carmen ejecuta a mano en la app que toma el
    # relevo; la exclusión es por ejecución concreta (su id), no
    # por proyecto: su manual propia sigue ejecutando y termina
    # entera, y las filas huérfanas «ejecutando» se cierran
    # detenidas tanto la de otro proyecto como la del MISMO
    # proyecto que la manual propia.
    servicio = _servicio(tmp_path, programador_externo=True)
    pid, _fuente, _salida, _ruta = _proyecto_excel(servicio, tmp_path)
    ajeno = servicio.crear_proyecto("Ajeno")["id"]
    programacion_id = _programacion_vencida(
        servicio, pid, hace_segundos=-3600)
    servicio.repo.guardar_ejecucion_programada(EjecucionProgramada(
        id="vez-ajena", programacion_id=programacion_id,
        proyecto_id=pid, origen="programada",
        prevista_para=datetime.now(UTC), estado="en_curso",
        iniciada_en=datetime.now(UTC)))
    _ejecucion_ejecutando(servicio, pid, "huerfana-mismo-proyecto")
    _ejecucion_ejecutando(servicio, ajeno, "huerfana-otro-proyecto")
    # Ejecución manual propia de verdad en curso en esta ventana,
    # retenida al guardar su resultado hasta soltarla.
    dentro = threading.Event()
    soltar = threading.Event()
    guardar_original = servicio.repo.guardar_ejecucion

    def guardar_retenido(ejecucion, resultados):
        dentro.set()
        soltar.wait(timeout=30)
        return guardar_original(ejecucion, resultados)

    servicio.repo.guardar_ejecucion = guardar_retenido
    hilo_manual = threading.Thread(
        target=lambda: servicio.ejecutar_transformacion(pid),
        daemon=True)
    hilo_manual.start()
    url = f"sqlite:///{tmp_path}/g32.db"
    externo = intentar_cerrojo_programador(url)
    assert externo is not None
    titular = {"cerrojo": None}
    parar = threading.Event()
    _vigilar_relevo_programador(
        servicio, Config(database_url=url), titular, parar)
    try:
        assert dentro.wait(timeout=30)
        externo.liberar()
        limite = time.monotonic() + 20
        while servicio.programador_externo and \
                time.monotonic() < limite:
            time.sleep(0.1)
        assert servicio.programador_externo is False
        # La manual propia sigue ejecutando (por su id concreto);
        # ambas huérfanas, detenidas, también la del mismo
        # proyecto; la vez ajena del segundo plano muerto,
        # cerrada en llano.
        id_propia = servicio._ejecuciones_en_curso[pid]["ejecucion_id"]
        assert id_propia in servicio._ejecuciones_propias_en_curso
        assert servicio.estado_ejecucion(pid)["ejecutando"] is True
        del_mismo = {
            e.id: e.estado
            for e in servicio.repo.listar_ejecuciones(pid)}
        assert del_mismo["huerfana-mismo-proyecto"] == "detenida"
        del_otro = {
            e.id: e.estado
            for e in servicio.repo.listar_ejecuciones(ajeno)}
        assert del_otro["huerfana-otro-proyecto"] == "detenida"
        veces = servicio.repo.listar_ejecuciones_programadas(
            programacion_id)
        assert [v.estado for v in veces] == ["con_error"]
        # Al soltarla, la manual propia termina entera con su id
        # y se da de baja: ningún id propio queda dado de alta.
        soltar.set()
        hilo_manual.join(timeout=30)
        assert not hilo_manual.is_alive()
        del_mismo = {
            e.id: e.estado
            for e in servicio.repo.listar_ejecuciones(pid)}
        assert del_mismo[id_propia] == "completada"
        assert del_mismo["huerfana-mismo-proyecto"] == "detenida"
        assert servicio._ejecuciones_propias_en_curso == set()
        assert servicio._veces_en_curso_propias == set()
    finally:
        soltar.set()
        hilo_manual.join(timeout=30)
        parar.set()
        servicio.detener_programador(timeout=None)
        if titular["cerrojo"] is not None:
            titular["cerrojo"].liberar()
        servicio.repo.cerrar()
    assert not hilo_manual.is_alive()


def test_cerrar_interrumpidas_no_cierra_la_pasada_propia(tmp_path):
    # P-3 residual: pasada propia en curso en este proceso
    # (espera del reintento con el Excel truncado): cerrar
    # interrumpidas excluye solo su vez concreta por id; la vez
    # huérfana «en_curso» del mismo proyecto y la ejecución
    # huérfana «ejecutando» del mismo proyecto sí se cierran.
    servicio = _servicio(tmp_path)
    pid, _fuente, _salida, ruta = _proyecto_excel(servicio, tmp_path)
    ajeno = servicio.crear_proyecto("Ajeno")["id"]
    programacion_id = _programacion_vencida(
        servicio, pid, hace_segundos=-3600)
    dentro = threading.Event()
    soltar = threading.Event()

    def dormir_retenido(_segundos):
        dentro.set()
        soltar.wait(timeout=30)

    servicio._dormir_pasada = dormir_retenido
    ruta.write_bytes(b"esto no es un excel")
    servicio.ejecutar_programacion_ahora(pid, programacion_id)
    try:
        assert dentro.wait(timeout=30)
        _ejecucion_ejecutando(servicio, pid, "huerfana-mismo-proyecto")
        _ejecucion_ejecutando(servicio, ajeno, "huerfana-otro-proyecto")
        servicio.repo.guardar_ejecucion_programada(EjecucionProgramada(
            id="vez-ajena", programacion_id=programacion_id,
            proyecto_id=pid, origen="programada",
            prevista_para=datetime.now(UTC), estado="en_curso",
            iniciada_en=datetime.now(UTC)))
        servicio.cerrar_interrumpidas()
        veces = {
            v.id: v.estado
            for v in servicio.repo.listar_ejecuciones_programadas(
                programacion_id, limite=10)}
        # La propia sigue en curso por su id; la vez huérfana del
        # mismo proyecto se cierra en llano, y las ejecuciones
        # huérfanas también, la del mismo proyecto incluida.
        assert veces["vez-ajena"] == "con_error"
        propias_en_curso = [
            v.id for v in servicio.repo.listar_ejecuciones_programadas(
                programacion_id, limite=10)
            if v.estado == "en_curso"]
        assert len(propias_en_curso) == 1
        assert propias_en_curso[0] in servicio._veces_en_curso_propias
        del_mismo = {
            e.id: e.estado
            for e in servicio.repo.listar_ejecuciones(pid)}
        assert del_mismo["huerfana-mismo-proyecto"] == "detenida"
        del_otro = {
            e.id: e.estado
            for e in servicio.repo.listar_ejecuciones(ajeno)}
        assert del_otro["huerfana-otro-proyecto"] == "detenida"
    finally:
        soltar.set()
    # Al soltar, la pasada propia termina entera (con error, el
    # Excel sigue truncado) y ya no consta en curso.
    limite = time.monotonic() + 30
    estados = []
    while time.monotonic() < limite:
        estados = [
            v.estado
            for v in servicio.repo.listar_ejecuciones_programadas(
                programacion_id, limite=10)]
        if "en_curso" not in estados:
            break
        time.sleep(0.2)
    # Y sus ids propios se dan de baja al terminar.
    limite = time.monotonic() + 10
    while time.monotonic() < limite and (
            servicio._ejecuciones_propias_en_curso
            or servicio._veces_en_curso_propias):
        time.sleep(0.1)
    assert servicio._ejecuciones_propias_en_curso == set()
    assert servicio._veces_en_curso_propias == set()
    servicio.repo.cerrar()
    assert "en_curso" not in estados
    assert estados.count("con_error") == 2


def test_baja_por_id_al_terminar_tambien_con_excepcion(tmp_path):
    # P-3 residual: el registro por id se da de baja al terminar
    # en todos los caminos propios, también con excepción, para
    # que ningún id quede excluyendo en un relevo posterior.
    # Manual que falla al guardar su ejecución.
    servicio = _servicio(tmp_path, nombre="manual.db")
    pid, _fuente, _salida, _ruta = _proyecto_excel(servicio, tmp_path)
    assert servicio._ejecuciones_propias_en_curso == set()

    def guardar_que_falla(ejecucion, resultados):
        raise RuntimeError("disco de mentira")

    servicio.repo.guardar_ejecucion = guardar_que_falla
    with pytest.raises(RuntimeError):
        servicio.ejecutar_transformacion(pid)
    assert servicio._ejecuciones_propias_en_curso == set()
    assert pid not in servicio._ejecuciones_en_curso
    servicio.repo.cerrar()

    # Pasada programada por horario, entera y buena.
    servicio = _servicio(tmp_path, nombre="pasada.db")
    pid, _fuente, _salida, _ruta = _proyecto_excel(servicio, tmp_path)
    programacion_id = _programacion_vencida(
        servicio, pid, hace_segundos=30)
    servicio.revisar_programaciones()
    veces = servicio.repo.listar_ejecuciones_programadas(
        programacion_id)
    assert [v.estado for v in veces] == ["terminada"]
    assert servicio._ejecuciones_propias_en_curso == set()
    assert servicio._veces_en_curso_propias == set()
    servicio.repo.cerrar()

    # «Actualizar ahora» que no trae nada (Excel truncado) y no
    # llega a reejecutar: su id también se da de baja.
    servicio = _servicio(tmp_path, nombre="actualizar.db")
    pid, _fuente, salida_id, ruta = _proyecto_excel(servicio, tmp_path)
    ruta.write_bytes(b"esto no es un excel")
    servicio.iniciar_actualizacion(pid, salida_id)
    limite = time.monotonic() + 30
    estado = {}
    while time.monotonic() < limite:
        estado = servicio.estado_actualizacion(pid)
        if not estado["actualizando"] and estado["fase"] == "terminada":
            break
        time.sleep(0.1)
    assert estado["fase"] == "terminada"
    assert estado["ejecutado"] is False
    assert servicio._ejecuciones_propias_en_curso == set()
    assert servicio._veces_en_curso_propias == set()
    servicio.repo.cerrar()


def test_app_duena_sigterm_espera_la_pasada_entera(tmp_path):
    # P-4: SIGTERM a la aplicación dueña a mitad de pasada (espera
    # del reintento, Excel truncado) espera la pasada entera como
    # SIGINT, con parada declarada; la segunda señal no corrompe.
    servicio = _servicio(tmp_path)
    pid, _fuente, salida_id, ruta = _proyecto_excel(servicio, tmp_path)
    assert _suma(servicio, pid, salida_id) == (60, 3)
    programacion_id = _programacion_vencida(servicio, pid, hace_segundos=30)
    servicio.repo.cerrar()
    ruta.write_bytes(b"esto no es un excel")
    puerto = _puerto_libre()
    app = _lanzar(tmp_path, "app.txt", [], ETLMASTER_PUERTO=str(puerto))
    try:
        assert _esperar_http(puerto) == 200
        limite = time.monotonic() + 60
        en_curso = False
        while time.monotonic() < limite:
            repo = crear_repositorio(f"sqlite:///{tmp_path}/g32.db")
            try:
                veces = repo.listar_ejecuciones_programadas(
                    programacion_id)
                en_curso = bool(veces) and veces[0].estado == "en_curso"
            finally:
                repo.cerrar()
            if en_curso:
                break
            time.sleep(0.2)
        assert en_curso
        app.send_signal(signal.SIGTERM)
        # La pasada sigue en su espera: la app no muere de golpe.
        time.sleep(3)
        assert app.poll() is None
        app.send_signal(signal.SIGTERM)
        codigo = app.wait(timeout=70)
    finally:
        if app.poll() is None:
            app.kill()
            app.wait(timeout=30)
        app._salida.close()
    assert codigo == 0
    texto = (tmp_path / "app.txt").read_text(encoding="utf-8")
    assert "Parando la aplicación" in texto
    assert "Ya se está parando" in texto
    comprobacion = _servicio(tmp_path, programador_externo=True)
    try:
        veces = comprobacion.repo.listar_ejecuciones_programadas(
            programacion_id)
        assert [v.estado for v in veces] == ["con_error"]
        # Completa o nada: las últimas cifras quedan intactas.
        assert _suma(comprobacion, pid, salida_id) == (60, 3)
    finally:
        comprobacion.repo.cerrar()
