"""G4.1 llaves desatendidas (0.11.260, Fase 4).

Matriz fase4/matriz-g41.md: llave BD/API guardada fuera de la base
(llavero del sistema en local, cifrada por cuenta en servidor),
pasada desatendida completa o nada con aviso qué/motivo, sin
reintento de credencial rechazada, copia/exportación sin llave y
centinela ausente de todos los artefactos. API local real
protegida por token; BD con lector sustituido solo en el driver
(no hay servidor BD en la VM) comprobando la contraseña que llega.
Llavero real Windows/macOS/Secret Service no probable en la VM:
backend falso inyectado y camino sin backend real declarado.
"""

import io
import json
import threading
import time
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from tests.test_programacion_g11_ruta_vigilada import _conectar

from etlmaster import __version__, aplicacion
from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.llaves import ErrorLlave, LlaveroSistema
from etlmaster.persistencia import crear_repositorio
from etlmaster.servidor import GestorServidor

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
SECURITY = (RAIZ / "SECURITY.md").read_text(encoding="utf-8")
CENTINELA = "llave-centinela-g41-9f3e"
MAESTRA = "maestra-servidor-g41-larga"


class LlaveroFalso:
    """Backend de llavero en memoria, con bloqueo simulable."""

    def __init__(self):
        self.valores = {}
        self.bloqueado = False

    def _comprobar(self):
        if self.bloqueado:
            raise ErrorLlave(
                "llavero bloqueado de prueba", clase="bloqueado")

    def guardar(self, referencia, valor):
        self._comprobar()
        self.valores[referencia] = valor

    def leer(self, referencia):
        self._comprobar()
        return self.valores.get(referencia)

    def borrar(self, referencia):
        self._comprobar()
        self.valores.pop(referencia, None)

    def tiene(self, referencia):
        self._comprobar()
        return referencia in self.valores

    def descripcion(self):
        return "En el llavero falso de prueba."


@pytest.fixture()
def avisos():
    grabadas = []

    def notificador(titulo, mensaje):
        grabadas.append((titulo, mensaje))
        return {"intentada": True, "entregada": True, "motivo": ""}

    notificador.grabadas = grabadas
    return notificador


@pytest.fixture()
def llavero():
    return LlaveroFalso()


@pytest.fixture()
def servicio(tmp_path, avisos, llavero):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/g41.db")
    yield Servicio(
        repo, retencion_cargas=0, notificador=avisos, llavero=llavero,
        dormir_pasada=lambda segundos: None)
    repo.cerrar()


def _ejecutar_ahora(servicio, pid, programacion_id):
    servicio.ejecutar_programacion_ahora(pid, programacion_id)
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


def _suma(servicio, pid, salida_id):
    filas = servicio.resultado_salida(pid, salida_id).get("filas") or []
    return sum(float(f["importe"]) for f in filas), len(filas)


def _programacion(servicio, pid, destino=None):
    datos = {"nombre": "Ventas de cada mañana", "frecuencia": "diaria",
             "hora": "07:30"}
    if destino:
        datos["destino"] = destino
    return servicio.crear_programacion(pid, datos)


class _ApiProtegida:
    """API local real que exige Bearer y cuenta peticiones."""

    def __init__(self):
        self.token = CENTINELA
        self.filas = [{"fecha": "2026-12-01", "importe": 10},
                      {"fecha": "2026-12-02", "importe": 20}]
        self.peticiones = 0
        dueno = self

        class Manejador(BaseHTTPRequestHandler):
            def do_GET(self):
                dueno.peticiones += 1
                if self.headers.get("Authorization") != \
                        f"Bearer {dueno.token}":
                    self.send_response(401)
                    self.end_headers()
                    self.wfile.write(b'{"error":"sin permiso"}')
                    return
                cuerpo = json.dumps(dueno.filas).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(cuerpo)))
                self.end_headers()
                self.wfile.write(cuerpo)

            def log_message(self, *args):
                pass

        self.servidor = ThreadingHTTPServer(("127.0.0.1", 0), Manejador)
        self.hilo = threading.Thread(
            target=self.servidor.serve_forever, daemon=True)
        self.hilo.start()
        self.direccion = (
            f"http://127.0.0.1:{self.servidor.server_address[1]}/ventas")

    def cerrar(self):
        self.servidor.shutdown()
        self.servidor.server_close()


@pytest.fixture()
def api_protegida():
    api = _ApiProtegida()
    yield api
    api.cerrar()


def _proyecto_api(servicio, api, monkeypatch):
    """Proyecto con API protegida cargada con clave de entorno."""
    monkeypatch.setenv("ETLMASTER_FUENTE_API_CLAVE", CENTINELA)
    pid = servicio.crear_proyecto("Tienda")["id"]
    fuente = servicio.cargar_api(pid, api.direccion, pide_clave=True)
    salida_id = _conectar(servicio, pid, [fuente["id"]])
    servicio.ejecutar_transformacion(pid)
    assert _suma(servicio, pid, salida_id) == (30, 2)
    return pid, fuente["id"], salida_id


def _proyecto_bd(servicio):
    """Proyecto con fuente BD de servidor y carga inicial 30."""
    pid = servicio.crear_proyecto("Tienda BD")["id"]
    detalle = servicio._registrar_fuente(
        pid, "ventas_bd", "base_datos", "base_datos",
        "bd|postgres|93.184.216.34|5432|demo|ventas_bd",
        {"tipo": "postgres", "tipo_nombre": "PostgreSQL",
         "servidor": "93.184.216.34", "puerto": 5432, "base_datos": "demo",
         "usuario": "lectura", "tabla": "ventas_bd"},
        ["fecha", "importe"],
        [{"fecha": "2026-12-01", "importe": 10},
         {"fecha": "2026-12-02", "importe": 20}],
        "duplicada")
    salida_id = _conectar(servicio, pid, [detalle["id"]])
    servicio.ejecutar_transformacion(pid)
    assert _suma(servicio, pid, salida_id) == (30, 2)
    return pid, detalle["id"], salida_id


# --- 16: versión y textos verdad --------------------------------------


def test_version_y_textos_llaves():
    assert __version__ == "0.11.263"
    assert 'version = "0.11.263"' in (
        RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.263" in HTML
    assert "data-guardar-llave" in HTML
    assert "data-borrar-llave" in HTML
    assert "llavero del" in SECURITY and "Credential Manager" in SECURITY
    assert "ETLMASTER_LLAVE_MAESTRA" in SECURITY
    assert "ni cifrada" not in SECURITY


# --- 1/5: guardar en llavero y pasada API real desatendida ------------


def test_api_real_pasada_con_llave_guardada_y_centinela(
        servicio, api_protegida, llavero, monkeypatch, tmp_path, avisos):
    pid, fuente_id, salida_id = _proyecto_api(
        servicio, api_protegida, monkeypatch)
    resultado = servicio.guardar_llave_fuente(pid, fuente_id, CENTINELA)
    assert resultado["guardada"] is True
    assert CENTINELA not in json.dumps(resultado)
    assert list(llavero.valores.values()) == [CENTINELA]
    # Sin clave de entorno ya: manda la llave propia guardada.
    monkeypatch.delenv("ETLMASTER_FUENTE_API_CLAVE")
    estado = servicio.estado_llaves_fuentes()
    fila = next(f for f in estado["fuentes"] if f["fuente_id"] == fuente_id)
    assert fila["guardada"] is True and fila["guardada_en"]
    assert CENTINELA not in json.dumps(estado)
    # Datos nuevos en destino y pasada desatendida con destino carpeta.
    api_protegida.filas.append({"fecha": "2026-12-03", "importe": 70})
    carpeta = tmp_path / "destino"
    carpeta.mkdir()
    programacion = _programacion(servicio, pid, destino={
        "carpeta": str(carpeta), "salida_id": salida_id,
        "formato": "csv", "incluir_personales": False})
    datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "terminada", vez
    assert _suma(servicio, pid, salida_id) == (100, 3)
    assert list(carpeta.iterdir()), "sin archivo destino de la pasada buena"
    assert avisos.grabadas == []
    # Centinela fuera de BD, registro, historial y exportación.
    assert CENTINELA.encode() not in (tmp_path / "g41.db").read_bytes()
    assert CENTINELA not in json.dumps(
        servicio.listar_registro(), default=str)
    assert CENTINELA not in json.dumps(datos, default=str)
    exportado, _nombre, _mime = servicio.exportar_proyecto(pid)
    assert CENTINELA.encode() not in exportado
    assert b"llave_guardada" not in exportado
    assert b'"necesita_llave": true' in exportado


# --- 7/8/9/11: borrada, bloqueado, rechazada sin reintento ------------


def test_llave_borrada_bloqueada_y_rechazada_completa_o_nada(
        servicio, api_protegida, llavero, monkeypatch, tmp_path, avisos):
    pid, fuente_id, salida_id = _proyecto_api(
        servicio, api_protegida, monkeypatch)
    servicio.guardar_llave_fuente(pid, fuente_id, CENTINELA)
    monkeypatch.delenv("ETLMASTER_FUENTE_API_CLAVE")
    carpeta = tmp_path / "destino"
    carpeta.mkdir()
    programacion = _programacion(servicio, pid, destino={
        "carpeta": str(carpeta), "salida_id": salida_id,
        "formato": "csv", "incluir_personales": False})
    api_protegida.filas.append({"fecha": "2026-12-03", "importe": 70})

    # Rechazada por destino: un solo intento, sin reintento G1.3.
    api_protegida.token = "otro-token-distinto"
    antes = api_protegida.peticiones
    datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "con_error"
    assert api_protegida.peticiones == antes + 1
    assert "llave guardada" in vez["error"]
    assert "no es un corte de conexión" in vez["error"]
    assert CENTINELA not in vez["error"]
    assert _suma(servicio, pid, salida_id) == (30, 2)
    assert list(carpeta.iterdir()) == []
    assert datos["aviso_ultima_pasada"] is not None
    assert len(avisos.grabadas) == 1
    assert CENTINELA not in avisos.grabadas[0][1]

    # Llavero bloqueado: mismo completa o nada, sin llegar a destino.
    api_protegida.token = CENTINELA
    llavero.bloqueado = True
    antes = api_protegida.peticiones
    _datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "con_error"
    assert "bloqueado" in vez["error"]
    assert api_protegida.peticiones == antes
    assert _suma(servicio, pid, salida_id) == (30, 2)
    llavero.bloqueado = False

    # Borrada: la pasada avisa de que falta y no pisa cifras.
    servicio.borrar_llave_fuente(pid, fuente_id)
    estado = servicio.estado_llaves_fuentes()
    fila = next(f for f in estado["fuentes"] if f["fuente_id"] == fuente_id)
    assert fila["guardada"] is False
    _datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "con_error"
    assert "no tiene llave" in vez["error"] or "falta" in vez["error"]
    assert "Llaves de fuentes" in vez["error"]
    assert _suma(servicio, pid, salida_id) == (30, 2)
    assert list(carpeta.iterdir()) == []
    assert CENTINELA not in json.dumps(
        servicio.listar_registro(), default=str)


# --- 2: sin llavero no guarda en claro --------------------------------


def test_sin_llavero_no_guarda_en_claro(servicio, llavero, tmp_path):
    pid, fuente_id, _salida = _proyecto_bd(servicio)
    llavero.bloqueado = True
    with pytest.raises(ValueError, match="bloqueado"):
        servicio.guardar_llave_fuente(pid, fuente_id, CENTINELA)
    fuente = servicio.repo.obtener_fuente(fuente_id)
    assert not (fuente.detalle or {}).get("llave_guardada")
    assert CENTINELA.encode() not in (tmp_path / "g41.db").read_bytes()


def test_llavero_real_ausente_en_vm_declarado():
    """Sin backend real en la VM: error llano, nunca claro."""
    try:
        import keyring
    except ImportError:
        with pytest.raises(ErrorLlave, match="llavero"):
            LlaveroSistema().guardar("fuente:prueba", CENTINELA)
        return
    backend = keyring.get_keyring()
    if type(backend).__module__.endswith((".fail", ".null")):
        with pytest.raises(ErrorLlave, match="llavero"):
            LlaveroSistema().guardar("fuente:prueba", CENTINELA)
    else:
        pytest.skip("esta máquina sí tiene llavero real; no se toca")


# --- 5/9/10/15: BD pasada, cambiar llave, manual manda ----------------


def test_bd_pasada_llave_guardada_cambiar_y_rechazada(
        servicio, monkeypatch):
    pid, fuente_id, salida_id = _proyecto_bd(servicio)
    recibidas = []

    def leer_falso(tipo, servidor, puerto, base, usuario, contrasena,
                   tabla, direccion_fijada=None):
        recibidas.append(contrasena)
        if contrasena != CENTINELA:
            raise ValueError(
                "La base de datos no acepta ese usuario o esa "
                "contraseña. Revisa el usuario y la contraseña.")
        return (["fecha", "importe"],
                [{"fecha": "2026-12-01", "importe": 10},
                 {"fecha": "2026-12-02", "importe": 20},
                 {"fecha": "2026-12-03", "importe": 70}])

    monkeypatch.setattr(
        aplicacion.bases_datos, "leer_tabla_bd", leer_falso)
    # Sin llave: bloquea declarando la salida de guardarla.
    programacion = _programacion(servicio, pid)
    datos = servicio.listar_programaciones(pid)
    assert datos["fuentes"][0]["clase_pasada"] == "contrasena"
    assert "Llaves de fuentes" in datos["fuentes"][0]["texto_pasada"]
    _datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "con_error" and recibidas == []
    # Con llave guardada: trae sola.
    servicio.guardar_llave_fuente(pid, fuente_id, CENTINELA)
    datos = servicio.listar_programaciones(pid)
    assert datos["fuentes"][0]["clase_pasada"] == "llave_guardada"
    _datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "terminada", vez
    assert recibidas == [CENTINELA]
    assert _suma(servicio, pid, salida_id) == (100, 3)
    # Cambiar a una mala: rechazada, un intento, cifras intactas.
    servicio.guardar_llave_fuente(pid, fuente_id, "llave-ya-no-vale")
    _datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "con_error"
    assert recibidas == [CENTINELA, "llave-ya-no-vale"]
    assert "llave guardada" in vez["error"]
    assert "llave-ya-no-vale" not in vez["error"]
    assert _suma(servicio, pid, salida_id) == (100, 3)


def test_actualizar_ahora_con_llave_y_manual_manda(
        servicio, monkeypatch):
    pid, fuente_id, salida_id = _proyecto_bd(servicio)
    recibidas = []

    def leer_falso(tipo, servidor, puerto, base, usuario, contrasena,
                   tabla, direccion_fijada=None):
        recibidas.append(contrasena)
        return (["fecha", "importe"],
                [{"fecha": "2026-12-01", "importe": 10},
                 {"fecha": "2026-12-02", "importe": 20},
                 {"fecha": "2026-12-03", "importe": 70}])

    monkeypatch.setattr(
        aplicacion.bases_datos, "leer_tabla_bd", leer_falso)
    servicio.guardar_llave_fuente(pid, fuente_id, CENTINELA)
    # Sin teclear: usa la guardada.
    servicio.iniciar_actualizacion(pid, salida_id, [])
    for _ in range(300):
        estado = servicio.estado_actualizacion(pid)
        if not estado["actualizando"]:
            break
        time.sleep(0.02)
    assert recibidas == [CENTINELA]
    assert _suma(servicio, pid, salida_id) == (100, 3)
    # Tecleada manda sobre la guardada (manual asistida como siempre).
    fuente = servicio.repo.obtener_fuente(fuente_id)
    servicio.iniciar_actualizacion(pid, salida_id, [{
        "nombre": fuente.nombre, "tabla": "ventas_bd",
        "contrasena": "tecleada-en-el-momento"}])
    for _ in range(300):
        estado = servicio.estado_actualizacion(pid)
        if not estado["actualizando"]:
            break
        time.sleep(0.02)
    assert recibidas[-1] == "tecleada-en-el-momento"


# --- 12: exportar/importar declara falta ------------------------------


def test_exportar_importar_sin_llave_y_declara_falta(servicio):
    pid, fuente_id, _salida = _proyecto_bd(servicio)
    servicio.guardar_llave_fuente(pid, fuente_id, CENTINELA)
    exportado, _n, _m = servicio.exportar_proyecto(pid, con_datos=True)
    assert CENTINELA.encode() not in exportado
    assert b"llave_guardada" not in exportado
    revision = servicio.revisar_importacion(exportado)
    assert any("falta su llave" in aviso for aviso in revision["avisos"])
    importado = servicio.importar_proyecto(exportado)
    fuentes = servicio.repo.listar_fuentes(importado["id"])
    assert fuentes and not (fuentes[0].detalle or {}).get("llave_guardada")
    assert CENTINELA not in json.dumps(importado, default=str)


# --- API guardar/borrar sin devolver valor ----------------------------


def test_api_llaves_sin_valor(servicio):
    pid, fuente_id, _salida = _proyecto_bd(servicio)
    cliente = TestClient(crear_app(servicio))
    respuesta = cliente.post(
        f"/api/llaves-fuentes/{pid}/{fuente_id}",
        json={"llave": CENTINELA})
    assert respuesta.status_code == 200, respuesta.text
    assert CENTINELA not in respuesta.text
    estado = cliente.get("/api/llaves-fuentes")
    assert CENTINELA not in estado.text
    assert estado.json()["fuentes"][0]["guardada"] is True
    respuesta = cliente.delete(f"/api/llaves-fuentes/{pid}/{fuente_id}")
    assert respuesta.status_code == 200, respuesta.text
    assert CENTINELA not in respuesta.text
    estado = cliente.get("/api/llaves-fuentes")
    assert estado.json()["fuentes"][0]["guardada"] is False


# --- 3/4/6/13: servidor cifrado, aislamiento, copia sin llave --------


def test_servidor_cifrado_aislamiento_copia_y_restaurar(
        tmp_path, monkeypatch):
    monkeypatch.setenv("ETLMASTER_LLAVE_MAESTRA", MAESTRA)
    gestor = GestorServidor(
        tmp_path / "servidor", registro_abierto=True,
        iniciar_programadores=False)
    cuenta_a, _ = gestor.registrar("a@ejemplo.invalid", "clave-a-123456")
    cuenta_b, _ = gestor.registrar("b@ejemplo.invalid", "clave-b-123456")
    servicio_a = gestor.servicio_de(cuenta_a)
    servicio_a._dormir_pasada = lambda segundos: None
    pid, fuente_id, salida_id = _proyecto_bd(servicio_a)
    servicio_a.guardar_llave_fuente(pid, fuente_id, CENTINELA)
    # Cifrado en reposo: ni valor ni maestra en el archivo ni en BD.
    carpeta_a = gestor.carpeta_cuenta(cuenta_a.id)
    archivo = carpeta_a / "datos" / "llaves_cifradas.json"
    assert archivo.is_file()
    assert CENTINELA.encode() not in archivo.read_bytes()
    assert MAESTRA.encode() not in archivo.read_bytes()
    assert CENTINELA.encode() not in (carpeta_a / "etlmaster.db").read_bytes()
    # Aislamiento: B no ve la llave de A ni en estado ni en cuentas.
    servicio_b = gestor.servicio_de(cuenta_b)
    assert CENTINELA not in json.dumps(
        servicio_b.estado_llaves_fuentes(), default=str)
    assert all(
        f["fuente_id"] != fuente_id
        for f in servicio_b.estado_llaves_fuentes()["fuentes"])
    assert CENTINELA not in json.dumps(
        gestor.listar_cuentas_admin(cuenta_a), default=str)
    # Pasada servidor desatendida con la llave cifrada de A.
    recibidas = []

    def leer_falso(tipo, servidor, puerto, base, usuario, contrasena,
                   tabla, direccion_fijada=None):
        recibidas.append(contrasena)
        return (["fecha", "importe"],
                [{"fecha": "2026-12-01", "importe": 10},
                 {"fecha": "2026-12-02", "importe": 20},
                 {"fecha": "2026-12-03", "importe": 70}])

    monkeypatch.setattr(
        aplicacion.bases_datos, "leer_tabla_bd", leer_falso)
    programacion = _programacion(servicio_a, pid)
    _datos, vez = _ejecutar_ahora(servicio_a, pid, programacion["id"])
    assert vez["estado"] == "terminada", vez
    assert recibidas == [CENTINELA]
    assert _suma(servicio_a, pid, salida_id) == (100, 3)
    # Copia sin llave ni cifrado; manifiesto lo declara.
    copia = gestor.copia_cuenta(cuenta_a)
    assert CENTINELA.encode() not in copia
    with zipfile.ZipFile(io.BytesIO(copia)) as archivo_zip:
        nombres = archivo_zip.namelist()
        manifiesto = json.loads(archivo_zip.read("manifiesto.json"))
    assert not any("llaves_cifradas" in nombre for nombre in nombres)
    assert "llaves guardadas" in manifiesto["no_lleva"]
    # Restaurar: declara volver a meterlas y la pasada avisa falta.
    resultado = gestor.restaurar_cuenta(
        cuenta_a, copia, max_bytes=50 * 1024 * 1024)
    assert "vuelve a meter cada llave" in resultado["mensaje"]
    servicio_a2 = gestor.servicio_de(cuenta_a)
    servicio_a2._dormir_pasada = lambda segundos: None
    assert not archivo.exists()
    estado = servicio_a2.estado_llaves_fuentes()
    fila = next(f for f in estado["fuentes"] if f["fuente_id"] == fuente_id)
    assert fila["guardada"] is False
    assert "vuelve a guardarla" in fila["estado"]
    programaciones = servicio_a2.listar_programaciones(pid)["programaciones"]
    _datos, vez = _ejecutar_ahora(
        servicio_a2, pid, programaciones[0]["id"])
    assert vez["estado"] == "con_error"
    assert "no consta guardada" in vez["error"]
    assert _suma(servicio_a2, pid, salida_id) == (100, 3)
    assert CENTINELA not in json.dumps(
        servicio_a2.listar_registro(), default=str)


def test_servidor_sin_maestra_no_guarda_y_declara(tmp_path, monkeypatch):
    monkeypatch.delenv("ETLMASTER_LLAVE_MAESTRA", raising=False)
    datos = tmp_path / "cuenta" / "datos"
    datos.mkdir(parents=True)
    repo = crear_repositorio(f"sqlite:///{tmp_path}/srv.db")
    servicio = Servicio(
        repo, retencion_cargas=0, modo_servidor=True, datos_dir=datos,
        cuenta_id="cuenta-prueba", llave_maestra="",
        dormir_pasada=lambda segundos: None)
    try:
        pid, fuente_id, _salida = _proyecto_bd(servicio)
        with pytest.raises(ValueError, match="ETLMASTER_LLAVE_MAESTRA"):
            servicio.guardar_llave_fuente(pid, fuente_id, CENTINELA)
        assert not (datos / "llaves_cifradas.json").exists()
        estado = servicio.estado_llaves_fuentes()
        assert "ETLMASTER_LLAVE_MAESTRA" in estado["declaracion"]
        assert CENTINELA not in json.dumps(estado)
        # Al arrancar servidor también se declara (texto en cli.py).
        cli = (RAIZ / "src/etlmaster/cli.py").read_text(encoding="utf-8")
        assert "AVISO llaves guardadas" in cli
    finally:
        repo.cerrar()


def test_cargar_api_con_token_tecleado_y_guardado(
        servicio, api_protegida, monkeypatch):
    """Sin clave de entorno: token en formulario y llave guardada."""
    monkeypatch.delenv("ETLMASTER_FUENTE_API_CLAVE", raising=False)
    pid = servicio.crear_proyecto("Tienda token")["id"]
    previa = servicio.vista_previa_api(
        api_protegida.direccion, pide_clave=True, clave=CENTINELA)
    assert previa["total"] == 2
    assert CENTINELA not in json.dumps(previa)
    fuente = servicio.cargar_api(
        pid, api_protegida.direccion, pide_clave=True,
        clave=CENTINELA, guardar_llave=True)
    assert "aviso_llave" not in fuente
    estado = servicio.estado_llaves_fuentes()
    fila = next(
        f for f in estado["fuentes"] if f["fuente_id"] == fuente["id"])
    assert fila["guardada"] is True
    assert CENTINELA not in json.dumps(fuente)
