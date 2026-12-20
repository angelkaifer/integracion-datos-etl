"""Corrección G4.1 tras QA ciega 0.11.257 (1 defecto / 5 parciales).

D1 purgar con almacén bloqueado no deja llave huérfana en
silencio (bloquea; forzar declarado), P1 estado comprueba
apertura, P2 backend servidor concurrente entre instancias y
procesos, P3 ayuda BD/Access matizada, P4 token API no ASCII
rechazado en llano, P5 uv.lock regenerado y coherente.
"""

import json
import os
import subprocess
import sys
import threading
from datetime import timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from tests.test_programacion_g11_ruta_vigilada import _conectar

from etlmaster import __version__, fuentes_web
from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.llaves import (
    ErrorLlave,
    ErrorPurgaLlaves,
    LlavesCifradasServidor,
    referencia_fuente,
)
from etlmaster.persistencia import crear_repositorio

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
CENTINELA = "llave-centinela-g41-correccion"
MAESTRA = "maestra-servidor-g41-larga"


class LlaveroFalso:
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
        return self.leer(referencia) is not None

    def descripcion(self):
        return "En el llavero falso de prueba."


@pytest.fixture()
def llavero():
    return LlaveroFalso()


@pytest.fixture()
def servicio(tmp_path, llavero):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/g41c.db")
    yield Servicio(
        repo, retencion_cargas=0, llavero=llavero,
        dormir_pasada=lambda segundos: None)
    repo.cerrar()


def _proyecto_bd(servicio):
    pid = servicio.crear_proyecto("Tienda BD")["id"]
    detalle = servicio._registrar_fuente(
        pid, "ventas_bd", "base_datos", "base_datos",
        "bd|postgres|93.184.216.34|5432|demo|ventas_bd",
        {"tipo": "postgres", "tipo_nombre": "PostgreSQL",
         "servidor": "93.184.216.34", "puerto": 5432,
         "base_datos": "demo", "usuario": "lectura",
         "tabla": "ventas_bd"},
        ["fecha", "importe"],
        [{"fecha": "2026-12-01", "importe": 10}],
        "duplicada")
    _conectar(servicio, pid, [detalle["id"]])
    return pid, detalle["id"]


def _proyecto_api(servicio):
    pid = servicio.crear_proyecto("Tienda API")["id"]
    detalle = servicio._registrar_fuente(
        pid, "ventas_api", "api", "api",
        "api|https://ejemplo.invalid/ventas",
        {"direccion": "https://ejemplo.invalid/ventas",
         "pide_clave": True},
        ["fecha", "importe"],
        [{"fecha": "2026-12-01", "importe": 10}],
        "duplicada")
    _conectar(servicio, pid, [detalle["id"]])
    return pid, detalle["id"]


def test_version_011258():
    assert __version__ == "0.11.263"
    assert 'version = "0.11.263"' in (
        RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.263" in HTML


# --- D1: purgar no deja llave huérfana en silencio --------------------


def test_d1_purgar_bloqueado_se_detiene_y_reintenta(servicio, llavero):
    pid, fuente_id = _proyecto_bd(servicio)
    servicio.guardar_llave_fuente(pid, fuente_id, CENTINELA)
    servicio.borrar_proyecto(pid)
    llavero.bloqueado = True
    with pytest.raises(ErrorPurgaLlaves) as error:
        servicio.purgar_proyecto(pid)
    assert error.value.llaves_no_borradas == ["ventas_bd"]
    assert "ventas_bd" in str(error.value)
    assert "No se ha borrado el proyecto" in str(error.value)
    assert CENTINELA not in str(error.value)
    # Proyecto sigue en la papelera y la llave sigue referenciada.
    proyecto = servicio.repo.obtener_proyecto(pid)
    assert proyecto is not None and proyecto.eliminado_en is not None
    assert llavero.valores[referencia_fuente(fuente_id)] == CENTINELA
    # Al desbloquear, la purga borra llave y proyecto.
    llavero.bloqueado = False
    resultado = servicio.purgar_proyecto(pid)
    assert resultado == {
        "purgado": True, "llaves_no_borradas": [], "aviso": ""}
    assert servicio.repo.obtener_proyecto(pid) is None
    assert llavero.valores == {}


def test_d1_purgar_forzado_declara_llave_en_almacen(servicio, llavero):
    pid, fuente_id = _proyecto_bd(servicio)
    servicio.guardar_llave_fuente(pid, fuente_id, CENTINELA)
    servicio.borrar_proyecto(pid)
    llavero.bloqueado = True
    resultado = servicio.purgar_proyecto(pid, forzar=True)
    assert resultado["llaves_no_borradas"] == ["ventas_bd"]
    assert "ventas_bd" in resultado["aviso"]
    assert "queda en el almacén" in resultado["aviso"]
    assert CENTINELA not in json.dumps(resultado)
    assert servicio.repo.obtener_proyecto(pid) is None
    # La llave queda, pero declarada también en el registro.
    assert llavero.valores[referencia_fuente(fuente_id)] == CENTINELA
    registro = json.dumps(servicio.listar_registro(), default=str)
    assert "ventas_bd" in registro and CENTINELA not in registro


def test_d1_api_purgar_409_y_forzar_200_con_aviso(servicio, llavero):
    pid, fuente_id = _proyecto_bd(servicio)
    servicio.guardar_llave_fuente(pid, fuente_id, CENTINELA)
    servicio.borrar_proyecto(pid)
    llavero.bloqueado = True
    cliente = TestClient(crear_app(servicio))
    respuesta = cliente.post(f"/api/proyectos/{pid}/purgar")
    assert respuesta.status_code == 409, respuesta.text
    assert respuesta.json()["llaves_no_borradas"] == ["ventas_bd"]
    assert CENTINELA not in respuesta.text
    respuesta = cliente.post(f"/api/proyectos/{pid}/purgar?forzar=true")
    assert respuesta.status_code == 200, respuesta.text
    assert "ventas_bd" in respuesta.json()["aviso"]
    assert CENTINELA not in respuesta.text


def test_d1_papelera_caducada_no_purga_con_llavero_bloqueado(
        servicio, llavero):
    pid, fuente_id = _proyecto_bd(servicio)
    servicio.guardar_llave_fuente(pid, fuente_id, CENTINELA)
    servicio.borrar_proyecto(pid)
    proyecto = servicio.repo.obtener_proyecto(pid)
    proyecto.eliminado_en = servicio._ahora() - timedelta(days=31)
    servicio.repo.guardar_proyecto(proyecto)
    llavero.bloqueado = True
    servicio._purgar_papelera_caducada()
    assert servicio.repo.obtener_proyecto(pid) is not None
    assert referencia_fuente(fuente_id) in llavero.valores
    llavero.bloqueado = False
    servicio._purgar_papelera_caducada()
    assert servicio.repo.obtener_proyecto(pid) is None
    assert llavero.valores == {}


def test_d1_borrar_fuente_bloqueado_declara_en_respuesta(
        servicio, llavero):
    pid, fuente_id = _proyecto_bd(servicio)
    servicio.guardar_llave_fuente(pid, fuente_id, CENTINELA)
    llavero.bloqueado = True
    cliente = TestClient(crear_app(servicio))
    respuesta = cliente.delete(
        f"/api/proyectos/{pid}/fuentes/{fuente_id}")
    assert respuesta.status_code == 200, respuesta.text
    assert respuesta.json()["llave_no_borrada"] is True
    assert "ventas_bd" in respuesta.json()["aviso"]
    assert CENTINELA not in respuesta.text
    assert referencia_fuente(fuente_id) in llavero.valores


# --- P1: estado comprueba apertura -------------------------------------


def test_p1_backend_servidor_tiene_comprueba_apertura(tmp_path):
    ruta = tmp_path / "datos" / "llaves_cifradas.json"
    backend = LlavesCifradasServidor(ruta, MAESTRA, "cuenta-1")
    backend.guardar("fuente:1", CENTINELA)
    assert backend.tiene("fuente:1") is True
    assert backend.tiene("fuente:ausente") is False
    sin_maestra = LlavesCifradasServidor(ruta, "", "cuenta-1")
    with pytest.raises(ErrorLlave) as error:
        sin_maestra.tiene("fuente:1")
    assert error.value.clase == "sin_maestra"
    cambiada = LlavesCifradasServidor(
        ruta, "otra-maestra-distinta-larga", "cuenta-1")
    with pytest.raises(ErrorLlave, match="no se puede abrir"):
        cambiada.tiene("fuente:1")


def test_p1_estado_servidor_sin_maestra_no_promete_sola(
        tmp_path, monkeypatch):
    monkeypatch.setenv("ETLMASTER_LLAVE_MAESTRA", MAESTRA)
    datos = tmp_path / "cuenta" / "datos"
    datos.mkdir(parents=True)
    repo = crear_repositorio(f"sqlite:///{tmp_path}/srv.db")
    try:
        servicio = Servicio(
            repo, retencion_cargas=0, modo_servidor=True,
            datos_dir=datos, cuenta_id="cuenta-1",
            llave_maestra=MAESTRA,
            dormir_pasada=lambda segundos: None)
        pid, fuente_id = _proyecto_bd(servicio)
        servicio.guardar_llave_fuente(pid, fuente_id, CENTINELA)
        for maestra in ("", "otra-maestra-distinta-larga"):
            otro = Servicio(
                repo, retencion_cargas=0, modo_servidor=True,
                datos_dir=datos, cuenta_id="cuenta-1",
                llave_maestra=maestra,
                dormir_pasada=lambda segundos: None)
            estado = otro.estado_llaves_fuentes()
            fila = next(
                f for f in estado["fuentes"]
                if f["fuente_id"] == fuente_id)
            assert fila["guardada"] is False
            assert "no se puede abrir" in fila["estado"]
            assert "la trae sola" not in fila["estado"]
            assert CENTINELA not in json.dumps(estado)
    finally:
        repo.cerrar()


def test_p1_estado_local_llavero_bloqueado_honesto(servicio, llavero):
    pid, fuente_id = _proyecto_bd(servicio)
    servicio.guardar_llave_fuente(pid, fuente_id, CENTINELA)
    llavero.bloqueado = True
    estado = servicio.estado_llaves_fuentes()
    fila = next(
        f for f in estado["fuentes"] if f["fuente_id"] == fuente_id)
    assert fila["guardada"] is False
    assert "no se puede abrir" in fila["estado"]
    assert "la trae sola" not in fila["estado"]


# --- P2: concurrencia instancias/procesos, error llano -----------------


def test_p2_dos_instancias_concurrentes_no_pierden_llaves(tmp_path):
    ruta = tmp_path / "datos" / "llaves_cifradas.json"
    instancias = [
        LlavesCifradasServidor(ruta, MAESTRA, "cuenta-1"),
        LlavesCifradasServidor(ruta, MAESTRA, "cuenta-1"),
    ]
    errores = []

    def guardar_muchas(instancia, prefijo):
        try:
            for numero in range(20):
                instancia.guardar(
                    f"fuente:{prefijo}-{numero}",
                    f"valor-{prefijo}-{numero}")
                instancia.guardar(
                    "fuente:compartida", f"valor-{prefijo}")
        except Exception as error:  # noqa: BLE001 - se afirma abajo
            errores.append(error)

    hilos = [
        threading.Thread(
            target=guardar_muchas, args=(instancias[0], "a")),
        threading.Thread(
            target=guardar_muchas, args=(instancias[1], "b")),
    ]
    for hilo in hilos:
        hilo.start()
    for hilo in hilos:
        hilo.join()
    assert errores == []
    for prefijo in ("a", "b"):
        for numero in range(20):
            assert instancias[0].leer(
                f"fuente:{prefijo}-{numero}") == \
                f"valor-{prefijo}-{numero}"
    assert instancias[0].leer("fuente:compartida") in (
        "valor-a", "valor-b")


def test_p2_dos_procesos_concurrentes_no_pierden_llaves(tmp_path):
    ruta = tmp_path / "datos" / "llaves_cifradas.json"
    guion = (
        "import sys\n"
        "from etlmaster.llaves import LlavesCifradasServidor\n"
        "backend = LlavesCifradasServidor(sys.argv[1], sys.argv[2],"
        " 'cuenta-1')\n"
        "for numero in range(15):\n"
        "    backend.guardar(f'fuente:{sys.argv[3]}-{numero}',"
        " f'valor-{sys.argv[3]}-{numero}')\n"
        "    backend.guardar('fuente:compartida',"
        " f'valor-{sys.argv[3]}')\n"
    )
    entorno = dict(os.environ)
    entorno["PYTHONPATH"] = str(RAIZ / "src")
    procesos = [
        subprocess.Popen(
            [sys.executable, "-c", guion, str(ruta), MAESTRA, prefijo],
            env=entorno, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, text=True)
        for prefijo in ("a", "b")
    ]
    for proceso in procesos:
        _salida, errores = proceso.communicate(timeout=60)
        assert proceso.returncode == 0, errores
    backend = LlavesCifradasServidor(ruta, MAESTRA, "cuenta-1")
    for prefijo in ("a", "b"):
        for numero in range(15):
            assert backend.leer(f"fuente:{prefijo}-{numero}") == \
                f"valor-{prefijo}-{numero}"
    assert backend.leer("fuente:compartida") in ("valor-a", "valor-b")


def test_p2_fallo_escritura_error_llano_sin_ruta(tmp_path):
    ruta = tmp_path / "datos" / "llaves_cifradas.json"
    ruta.mkdir(parents=True)  # el destino es una carpeta: replace falla
    backend = LlavesCifradasServidor(ruta, MAESTRA, "cuenta-1")
    with pytest.raises(ErrorLlave) as error:
        backend.guardar("fuente:1", CENTINELA)
    assert str(tmp_path) not in str(error.value)
    assert CENTINELA not in str(error.value)
    assert "llaves cifradas" in str(error.value)


# --- P3: ayuda campos BD/Access matizada -------------------------------


def test_p3_ayuda_bd_y_access_matiza_casilla_guardar_llave():
    texto = " ".join(HTML.split())
    assert texto.count(
        "No se guarda salvo que marques abajo") >= 2
    assert "Guardar la contraseña como llave de esta fuente" in HTML


# --- P4: token API no ASCII ---------------------------------------------


def test_p4_guardar_token_no_ascii_rechaza_nombrando_fuente(
        servicio, llavero):
    pid, fuente_id = _proyecto_api(servicio)
    token_malo = "token-con-eñe-y-acento-á"
    with pytest.raises(ValueError) as error:
        servicio.guardar_llave_fuente(pid, fuente_id, token_malo)
    assert "ventas_api" in str(error.value)
    assert token_malo not in str(error.value)
    assert llavero.valores == {}
    fuente = servicio.repo.obtener_fuente(fuente_id)
    assert not (fuente.detalle or {}).get("llave_guardada")
    # La anterior buena queda intacta si el cambio es malo.
    servicio.guardar_llave_fuente(pid, fuente_id, CENTINELA)
    with pytest.raises(ValueError, match="ventas_api"):
        servicio.guardar_llave_fuente(pid, fuente_id, token_malo)
    assert llavero.valores[referencia_fuente(fuente_id)] == CENTINELA


def test_p4_usar_token_no_ascii_error_llano_sin_enviar(
        servicio, llavero):
    pid, fuente_id = _proyecto_api(servicio)
    token_malo = "token-con-eñe"
    # Llave guardada antes de la comprobación: al usarla, error
    # llano que nombra la fuente, sin filtrar el valor.
    llavero.valores[referencia_fuente(fuente_id)] = token_malo
    fuente = servicio.repo.obtener_fuente(fuente_id)
    detalle = dict(fuente.detalle or {})
    detalle["llave_guardada"] = True
    fuente.detalle = detalle
    servicio.repo.guardar_fuente(fuente)
    with pytest.raises(ValueError) as error:
        servicio._leer_origen_conectado(fuente, None)
    assert "ventas_api" in str(error.value)
    assert "Llaves de fuentes" in str(error.value)
    assert token_malo not in str(error.value)
    # Y el lector directo también declara en llano, sin genérico.
    with pytest.raises(ValueError, match="cabecera de acceso"):
        fuentes_web.leer_api(
            "https://ejemplo.invalid/ventas", token_malo)
    assert fuentes_web.token_api_enviable(CENTINELA)
    assert not fuentes_web.token_api_enviable(token_malo)
    assert not fuentes_web.token_api_enviable("con espacio")


# --- P5: uv.lock coherente ----------------------------------------------


def test_p5_uv_lock_regenerado_con_llaves():
    bloqueo = (RAIZ / "uv.lock").read_text(encoding="utf-8")
    assert 'name = "keyring"' in bloqueo
    assert 'name = "cryptography"' in bloqueo
    # La raíz del lock es la versión vigente, no la antigua 0.11.90.
    assert 'name = "etlmaster"\nversion = "0.11.263"' in bloqueo
