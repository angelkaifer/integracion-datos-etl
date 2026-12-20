"""Corrección G1.2 (0.11.231): parcial p4 de la re-QA 0.11.230.

La limpieza del registro solo tapaba claves de credencial
conocidas tramo a tramo: ``pass=``, ``sessionid=``,
``miClave=``, ``claveacceso=``, ``secretkey=``, ``llave=`` o
con sufijo numérico (``clave2=``, ``token2=``) quedaban tal
cual, y la frase larga se comía texto normal («clave de sol:
do mayor»). Ahora la clave normalizada que contiene una raíz
de credencial tapa su valor (whitelist exacta
``clave_principal``, ``primary_key``, ``pide_clave``,
``foreign_key``) y la frase suelta solo tapa si el valor tiene
aspecto de credencial, nunca una palabra llana.
"""

from datetime import UTC, datetime
from pathlib import Path

import pytest
from tests.test_programacion_g11_ruta_vigilada import _ejecutar_ahora, _xlsx
from tests.test_programacion_g12_verdad_tras_pasada import (
    RENOVADO,
    _escenario,
    _hechos_pasada,
)

from etlmaster import __version__
from etlmaster.aplicacion import Servicio
from etlmaster.persistencia import crear_repositorio
from etlmaster.registro import (
    limpiar_detalle_registro,
    limpiar_texto_registro,
    payload_hecho_registro,
)

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
AHORA = datetime(2026, 4, 10, 10, 0, tzinfo=UTC)
SECRETO = "abc123secreto"


@pytest.fixture()
def servicio(tmp_path):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/g12c3.db")

    def notificador(titulo, mensaje):
        return {"intentada": True, "entregada": True, "motivo": ""}

    yield Servicio(
        repo, retencion_cargas=0, reloj=lambda: AHORA,
        notificador=notificador)
    repo.cerrar()


def test_version_011231():
    assert __version__ == "0.11.263"
    assert 'version = "0.11.263"' in (
        RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.263" in HTML


def test_clave_con_raiz_credencial_tapa_su_valor():
    # Las claves plausibles que la re-QA 0.11.230 dejó sin tapar.
    claves = [
        "pass", "user_pass", "pass_word", "sessionid",
        "sessionkey", "miClave", "clavePersonal", "claveacceso",
        "clave-de-acceso", "secretkey", "authkey", "llave",
        "llave_api", "clave2", "token2", "apikey2", "contrasena1",
        # Y las que ya tapaba la corrección anterior.
        "clave", "contraseña", "contrasena", "password", "passwd",
        "token", "auth_token", "refresh_token", "api-key",
        "x-api-key", "session_id", "cookie", "pin", "api_key",
        "client_secret", "mi_token", "accessToken", "clave_api",
        "secreto", "secret", "sesión", "credenciales", "otp",
        "credential", "credentials",
    ]
    for clave in claves:
        limpio = limpiar_texto_registro(f"Pasada {clave}={SECRETO}")
        assert SECRETO not in limpio, clave
        assert "[secreto omitido]" in limpio, clave
        # Limpiar dos veces (guardar y leer) no degrada el marcador.
        assert limpiar_texto_registro(limpio) == limpio, clave


def test_whitelist_exacta_y_texto_normal_se_quedan():
    normales = [
        "clave_principal=cliente_id primary_key=id",
        "pide_clave=true foreign_key=cliente_id",
        "enclave=algo compass=north author=Angel",
        "secretaria=Carmen pintura=roja llavero=rojo",
        "clave de sol: do mayor",
        "la clave del éxito: constancia",
        "secreto de familia: la receta",
        "La clave de la mañana es la constancia",
        "el token caducado y la contraseña cambiada correctamente",
        "secreto familiar, clave de la mañana: café y tostada",
        "versión 0.11.230 a las 07:30:00, firma=Angel",
        "basic information here",
    ]
    for normal in normales:
        assert limpiar_texto_registro(normal) == normal, normal


def test_frase_suelta_solo_con_aspecto_credencial():
    # Palabra llana en frase suelta o larga: texto normal.
    for normal in [
        "la contraseña es constancia",
        "contraseña del servidor: constancia",
        "token de acceso=constancia",
        "el token es válido",
    ]:
        assert limpiar_texto_registro(normal) == normal, normal
    # Mezcla letras+dígitos, solo dígitos o largo: se tapa.
    for caso in [
        f"la contraseña es {SECRETO}",
        "la contraseña es 123456",
        "la contraseña es unaClaveMuyLargaSinDigitos",
        "contraseña del servidor: secreta2",
        "token de acceso=tok123456",
        "contraseña de Carmen: secreta9",
        f"la llave es {SECRETO}",
        "Authorization: Bearer abc.def123",
    ]:
        limpio = limpiar_texto_registro(caso)
        assert "[secreto omitido]" in limpio, caso
        assert SECRETO not in limpio, caso
        assert limpiar_texto_registro(limpio) == limpio, caso
    assert "secreta2" not in limpiar_texto_registro(
        "contraseña del servidor: secreta2")
    assert "tok123456" not in limpiar_texto_registro(
        "token de acceso=tok123456")
    assert "abc.def123" not in limpiar_texto_registro(
        "Authorization: Bearer abc.def123")


def test_detalle_y_lectura_de_hecho_antiguo_sin_secreto():
    detalle = limpiar_detalle_registro(
        {"programacion": f"Pasada pass={SECRETO} llave={SECRETO}",
         "estado_pasada": "terminada"})
    assert SECRETO not in str(detalle)
    assert detalle["programacion"].startswith(
        "una programación de este proyecto")
    payload = payload_hecho_registro({
        "id": 1, "tipo": "pasada_programada", "resultado": "hecho",
        "fecha": AHORA,
        "texto": f"Pasada «sessionid={SECRETO}» terminada",
        "detalle": {"programacion": f"clave2={SECRETO}",
                    "estado_pasada": "terminada"},
        "actor_tipo": "programacion",
    })
    assert SECRETO not in payload["texto"]
    assert SECRETO not in str(payload["detalle"])


def test_pasada_con_secreto_en_nombre_no_entra_en_registro(
        servicio, tmp_path):
    pid, _fid, _salida, _panel, ruta = _escenario(servicio, tmp_path)
    ruta.write_bytes(_xlsx(RENOVADO))
    programacion = servicio.crear_programacion(pid, {
        "nombre": f"Pasada pass={SECRETO} llave={SECRETO}",
        "frecuencia": "diaria", "hora": "07:30"})
    _datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "terminada"
    hechos = _hechos_pasada(servicio, pid)
    assert len(hechos) == 1
    assert SECRETO not in hechos[0]["texto"]
    assert SECRETO not in str(hechos[0]["detalle"])
    assert hechos[0]["texto"].startswith(
        "Pasada programada terminada bien:")
    assert hechos[0]["detalle"]["programacion"].startswith(
        "una programación de este proyecto")
