"""Instalar R con ayuda guiada de verdad (0.10.41, punto 13 del testeo).

Angel pulsó, concedió el permiso y no se instalaba, por más que
repitiera y comprobara. El flujo Windows se prueba aquí con simulación
completa (descarga, huella, firma, instalador, detección) porque en
esta máquina no hay Windows; el camino Docker se prueba tal cual. La
prueba en Windows real queda para el PC de Angel, con guía en el
documento de entrega.
"""

import hashlib
import stat
import subprocess
import sys
import time
import types
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from etlmaster import r_externo
from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.persistencia import crear_repositorio
from etlmaster.r_externo import MotorRscript, en_contenedor

CONTENIDO = b"x" * (11 * 1024 * 1024)
MD5_CONTENIDO = hashlib.md5(CONTENIDO, usedforsecurity=False).hexdigest()
SHA256_CONTENIDO = hashlib.sha256(CONTENIDO).hexdigest()


class _RespuestaFalsa:
    """Respuesta de httpx simulada para la descarga del instalador."""

    def __init__(self, contenido=CONTENIDO, estado_http=200, url=None):
        self._contenido = contenido
        self.status_code = estado_http
        self.url = httpx.URL(url or r_externo.url_instalador_r())
        self.headers = {"content-length": str(len(contenido))}

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def raise_for_status(self):
        if self.status_code >= 400:
            peticion = httpx.Request("GET", str(self.url))
            raise httpx.HTTPStatusError(
                "error",
                request=peticion,
                response=httpx.Response(self.status_code, request=peticion),
            )

    def iter_bytes(self, chunk_size=8192):
        for inicio in range(0, len(self._contenido), chunk_size):
            yield self._contenido[inicio : inicio + chunk_size]


def _motor_windows(tmp_path, monkeypatch) -> MotorRscript:
    """Motor como si corriera en el Windows de Angel, sin R previo."""
    monkeypatch.setenv("PATH", str(tmp_path / "sin-r-en-path"))
    for variable in ("LOCALAPPDATA", "ProgramFiles", "ProgramFiles(x86)"):
        monkeypatch.delenv(variable, raising=False)
    monkeypatch.setattr(r_externo, "MD5_INSTALADOR_R_GUIADA", MD5_CONTENIDO)
    monkeypatch.setattr(r_externo, "SHA256_INSTALADOR_R_GUIADA", SHA256_CONTENIDO)
    return MotorRscript(datos_dir=tmp_path / "datos", plataforma="win32", contenedor=False)


def _simular_descarga(monkeypatch, respuesta=None, error=None) -> dict:
    """Sustituye httpx.stream y cuenta las descargas."""
    contador = {"descargas": 0}

    def stream_falso(metodo, url, **kwargs):
        contador["descargas"] += 1
        if error is not None:
            raise error
        return respuesta or _RespuestaFalsa()

    monkeypatch.setattr(httpx, "stream", stream_falso)
    return contador


def _simular_firma(monkeypatch, motor, valida=True, detalle="firma válida de «R Foundation»"):
    monkeypatch.setattr(motor, "_verificar_firma", lambda instalador: (valida, detalle))


def _rscript_falso(ruta: Path) -> Path:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text("#!/bin/sh\necho 'R version 4.6.2 (simulada)'\n", encoding="utf-8")
    ruta.chmod(ruta.stat().st_mode | stat.S_IXUSR)
    return ruta


def _simular_instalador(monkeypatch, codigo=0, crea_rscript=True, registro=None) -> dict:
    """Sustituye el instalador Inno: anota argumentos y entorno."""
    visto = {}

    def run_falso(argumentos, **kwargs):
        visto["argumentos"] = argumentos
        visto["env"] = kwargs.get("env") or {}
        destino = Path(next(arg[5:] for arg in argumentos if arg.startswith("/DIR=")))
        if registro is not None:
            ruta_log = Path(next(arg[5:] for arg in argumentos if arg.startswith("/LOG=")))
            ruta_log.write_text(registro, encoding="utf-8")
        if crea_rscript:
            _rscript_falso(destino / "bin" / "x64" / "Rscript.exe")
        return subprocess.CompletedProcess(argumentos, codigo, stdout="", stderr="")

    monkeypatch.setattr(r_externo.subprocess, "run", run_falso)
    return visto


def test_sin_consentimiento_no_se_instala_nada(tmp_path, monkeypatch):
    motor = _motor_windows(tmp_path, monkeypatch)
    with pytest.raises(ValueError, match="permiso expreso"):
        motor.instalar_r(False)
    with pytest.raises(ValueError, match="permiso expreso"):
        motor.iniciar_instalacion_r(False)


def test_en_docker_no_hay_boton_que_prometa_lo_imposible(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path / "sin-r"))
    motor = MotorRscript(datos_dir=tmp_path / "datos", plataforma="linux", contenedor=True)
    estado = motor.estado()
    assert estado["entorno"] == "docker"
    assert estado["instalacion_guiada_posible"] is False
    assert estado["arreglo"] is None
    assert "Docker" in estado["mensaje"]
    assert "iniciar.bat" in estado["mensaje"]
    assert "funciona perfecto sin R" in estado["mensaje"]
    with pytest.raises(ValueError, match="Docker"):
        motor.instalar_r(True)
    with pytest.raises(ValueError, match="Docker"):
        motor.iniciar_instalacion_r(True)


def test_deteccion_de_contenedor_por_entorno(monkeypatch):
    monkeypatch.setenv("ETLMASTER_EN_CONTENEDOR", "1")
    assert en_contenedor() is True
    monkeypatch.setenv("ETLMASTER_EN_CONTENEDOR", "0")
    assert en_contenedor() is False


@pytest.mark.skipif(sys.platform == "win32", reason="Rscript falso con guion sh")
def test_flujo_windows_completo_instala_y_se_comprueba(tmp_path, monkeypatch):
    motor = _motor_windows(tmp_path, monkeypatch)
    monkeypatch.setenv("APPDATA", str(tmp_path / "AppData" / "Roaming"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "AppData" / "Local"))
    _simular_descarga(monkeypatch)
    _simular_firma(monkeypatch, motor)
    visto = _simular_instalador(monkeypatch)
    resultado = motor.instalar_r(True)
    assert resultado["disponible"] is True
    assert resultado["estado"] == "listo"
    assert resultado["origen"] == "portable de ETLMaster"
    assert resultado["ruta"].endswith("Rscript.exe")
    # Sin administrador ni elevación, con registro para diagnosticar.
    assert "/CURRENTUSER" in visto["argumentos"]
    assert "/VERYSILENT" in visto["argumentos"]
    assert any(arg.startswith("/LOG=") for arg in visto["argumentos"])
    # El instalador recibe las carpetas del usuario, no un entorno vacío.
    assert visto["env"]["APPDATA"].endswith("Roaming")
    progreso = motor.progreso_instalacion_r()
    assert progreso["fase"] == "listo"
    assert progreso["en_curso"] is False
    assert progreso["error"] is None


def test_descarga_con_fallo_de_red_se_dice_y_limpia(tmp_path, monkeypatch):
    motor = _motor_windows(tmp_path, monkeypatch)
    peticion = httpx.Request("GET", r_externo.url_instalador_r())
    _simular_descarga(monkeypatch, error=httpx.ConnectError("sin red", request=peticion))
    with pytest.raises(ValueError, match="problema de red"):
        motor.instalar_r(True)
    assert not list((tmp_path / "datos").glob("*.part"))
    progreso = motor.progreso_instalacion_r()
    assert progreso["fase"] == "error"
    assert "problema de red" in progreso["error"]


def test_descarga_con_error_http_dice_el_codigo(tmp_path, monkeypatch):
    motor = _motor_windows(tmp_path, monkeypatch)
    _simular_descarga(monkeypatch, respuesta=_RespuestaFalsa(estado_http=503))
    with pytest.raises(ValueError, match="código HTTP 503"):
        motor.instalar_r(True)


def test_huella_mala_no_ejecuta_nada_y_lo_dice(tmp_path, monkeypatch):
    motor = _motor_windows(tmp_path, monkeypatch)
    # La huella fijada no es la del contenido simulado.
    monkeypatch.setattr(r_externo, "MD5_INSTALADOR_R_GUIADA", "0" * 32)
    _simular_descarga(monkeypatch)
    _simular_firma(monkeypatch, motor)
    visto = _simular_instalador(monkeypatch)
    with pytest.raises(ValueError, match="huella MD5"):
        motor.instalar_r(True)
    assert "argumentos" not in visto
    assert not list((tmp_path / "datos").glob("*.exe*"))


def test_firma_mala_no_ejecuta_y_dice_el_estado(tmp_path, monkeypatch):
    motor = _motor_windows(tmp_path, monkeypatch)
    _simular_descarga(monkeypatch)
    _simular_firma(
        monkeypatch, motor, valida=False, detalle="estado de la firma: NotSigned, sin firmante"
    )
    visto = _simular_instalador(monkeypatch)
    with pytest.raises(ValueError, match="NotSigned"):
        motor.instalar_r(True)
    assert "argumentos" not in visto
    assert not list((tmp_path / "datos").glob("*.exe"))


@pytest.mark.skipif(sys.platform == "win32", reason="Rscript falso con guion sh")
def test_instalador_con_error_dice_codigo_y_reintento_funciona(tmp_path, monkeypatch):
    motor = _motor_windows(tmp_path, monkeypatch)
    contador = _simular_descarga(monkeypatch)
    _simular_firma(monkeypatch, motor)
    _simular_instalador(
        monkeypatch, codigo=4, crea_rscript=False, registro="línea uno\nError: no se pudo copiar\n"
    )
    with pytest.raises(ValueError, match="código 4.*error grave durante la instalación"):
        motor.instalar_r(True)
    assert "no se pudo copiar" in motor.progreso_instalacion_r()["error"]
    # Parcial que deja un intento fallido: el reintento lo limpia.
    parcial = tmp_path / "datos" / "r" / "basura.txt"
    parcial.parent.mkdir(parents=True, exist_ok=True)
    parcial.write_text("a medias", encoding="utf-8")
    _simular_instalador(monkeypatch, codigo=0, crea_rscript=True)
    resultado = motor.instalar_r(True)
    assert resultado["disponible"] is True
    assert not parcial.exists()
    # No se vuelve a descargar lo ya verificado.
    assert contador["descargas"] == 1


def test_instalador_ok_pero_rscript_no_aparece_se_dice_donde_se_busco(tmp_path, monkeypatch):
    motor = _motor_windows(tmp_path, monkeypatch)
    _simular_descarga(monkeypatch)
    _simular_firma(monkeypatch, motor)
    _simular_instalador(monkeypatch, codigo=0, crea_rscript=False)
    with pytest.raises(ValueError, match="R no aparece donde la app lo busca"):
        motor.instalar_r(True)
    assert "Rscript.exe" in motor.progreso_instalacion_r()["error"]


def test_segundo_clic_no_lanza_otra_instalacion_encima(tmp_path, monkeypatch):
    motor = _motor_windows(tmp_path, monkeypatch)
    motor._fijar_progreso("descargando", "Descargando R…", porcentaje=40)
    progreso = motor.iniciar_instalacion_r(True)
    assert progreso["en_curso"] is True
    assert progreso["porcentaje"] == 40
    assert motor._bloqueo_instalacion.acquire(blocking=False)
    try:
        with pytest.raises(ValueError, match="Ya hay una instalación de R en curso"):
            motor.instalar_r(True)
    finally:
        motor._bloqueo_instalacion.release()


@pytest.mark.skipif(sys.platform == "win32", reason="Rscript falso con guion sh")
def test_iniciar_en_segundo_plano_y_progreso_por_api(tmp_path, monkeypatch):
    motor = _motor_windows(tmp_path, monkeypatch)
    _simular_descarga(monkeypatch)
    _simular_firma(monkeypatch, motor)
    _simular_instalador(monkeypatch)
    repo = crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db")
    cliente = TestClient(crear_app(Servicio(repo, motor_r=motor)))
    sin_permiso = cliente.post("/api/r/instalar", json={"consentimiento": False})
    assert sin_permiso.status_code == 400
    arranque = cliente.post("/api/r/instalar", json={"consentimiento": True})
    assert arranque.status_code == 200, arranque.text
    limite = time.monotonic() + 30
    progreso = arranque.json()
    while progreso["en_curso"] and time.monotonic() < limite:
        time.sleep(0.05)
        progreso = cliente.get("/api/r/instalacion").json()
    assert progreso["fase"] == "listo"
    assert progreso["resultado"]["disponible"] is True
    assert progreso["resultado"]["origen"] == "portable de ETLMaster"
    estado = cliente.get("/api/r/estado").json()
    assert estado["estado"] == "listo"
    assert estado["entorno"] == "windows"
    assert estado["instalacion_guiada_posible"] is True


def test_estado_docker_por_api_sin_arreglo(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path / "sin-r"))
    motor = MotorRscript(datos_dir=tmp_path / "datos", plataforma="linux", contenedor=True)
    repo = crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db")
    cliente = TestClient(crear_app(Servicio(repo, motor_r=motor)))
    estado = cliente.get("/api/r/estado").json()
    assert estado["entorno"] == "docker"
    assert estado["arreglo"] is None
    respuesta = cliente.post("/api/r/instalar", json={"consentimiento": True})
    assert respuesta.status_code == 400
    assert "Docker" in respuesta.json()["detail"]


@pytest.mark.skipif(sys.platform == "win32", reason="winreg falso")
def test_registro_windows_lee_la_subclave_de_version(tmp_path, monkeypatch):
    """InstallPath cuelga de R\\<versión>, no de R a secas."""
    instalacion = tmp_path / "R-4.6.2"
    _rscript_falso(instalacion / "bin" / "x64" / "Rscript.exe")
    valores = {
        (r"SOFTWARE\R-core\R", "Current Version"): "4.6.2",
        (r"SOFTWARE\R-core\R\4.6.2", "InstallPath"): str(instalacion),
    }

    class Clave:
        def __init__(self, ruta):
            self.ruta = ruta

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def abrir(raiz, ruta):
        if raiz != "HKLM" or ruta not in {clave for clave, _ in valores}:
            raise OSError("no existe")
        return Clave(ruta)

    def consultar(clave, nombre):
        try:
            return valores[(clave.ruta, nombre)], 1
        except KeyError:
            raise OSError("sin valor") from None

    def enumerar(clave, indice):
        if clave.ruta == r"SOFTWARE\R-core\R" and indice == 0:
            return "4.6.2"
        raise OSError("fin")

    winreg_falso = types.SimpleNamespace(
        HKEY_LOCAL_MACHINE="HKLM",
        HKEY_CURRENT_USER="HKCU",
        OpenKey=abrir,
        QueryValueEx=consultar,
        EnumKey=enumerar,
    )
    monkeypatch.setitem(sys.modules, "winreg", winreg_falso)
    monkeypatch.setenv("PATH", str(tmp_path / "sin-r"))
    for variable in ("LOCALAPPDATA", "ProgramFiles", "ProgramFiles(x86)"):
        monkeypatch.delenv(variable, raising=False)
    motor = MotorRscript(datos_dir=tmp_path / "datos", plataforma="win32", contenedor=False)
    estado = motor.estado()
    assert estado["disponible"] is True
    assert estado["origen"] == "del registro de Windows"


@pytest.mark.skipif(sys.platform == "win32", reason="Rscript falso con guion sh")
def test_carpeta_habitual_windows_sin_registro(tmp_path, monkeypatch):
    """R instalado a mano sin marcar el registro también se detecta."""
    local = tmp_path / "AppData" / "Local"
    _rscript_falso(local / "Programs" / "R" / "R-4.6.2" / "bin" / "x64" / "Rscript.exe")
    monkeypatch.setenv("PATH", str(tmp_path / "sin-r"))
    monkeypatch.setenv("LOCALAPPDATA", str(local))
    for variable in ("ProgramFiles", "ProgramFiles(x86)"):
        monkeypatch.delenv(variable, raising=False)
    motor = MotorRscript(datos_dir=tmp_path / "datos", plataforma="win32", contenedor=False)
    estado = motor.estado()
    assert estado["disponible"] is True
    assert estado["origen"] == "instalado en Windows"


def test_interfaz_cuenta_progreso_y_reintento(tmp_path):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db")
    cliente = TestClient(crear_app(Servicio(repo)))
    html = cliente.get("/").text
    assert 'id="progreso-r"' in html
    assert 'id="barra-r"' in html
    assert "/api/r/instalacion" in html
    # 0.10.90: el reintento dice la acción tal cual, en el aviso.
    assert "Reintentar: instalación automática de R" in html
    assert "instalar R con ayuda" not in html
    assert "desde el contenedor no se puede instalar R en tu Windows" in html
