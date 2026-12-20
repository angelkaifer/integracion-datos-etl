"""Corrección G1.2 (0.11.232): parcial p4 de la re-QA 0.11.231.

La familia «código de acceso» quedaba sin tapar en el
registro: ``codigo_acceso=``, ``codigoAcceso=``,
``codigo_de_acceso=``, ``access_code=``, «código de acceso:
…» y «el código de acceso es …». Ahora la raíz compuesta
codigo+acceso / access+code tapa su valor en la clave y la
frase solo con valor de aspecto credencial; ``codigo=`` a
secas, ``codigo_postal=``, ``codigo_producto=`` y «código de
barras» son texto normal y se quedan.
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
    repo = crear_repositorio(f"sqlite:///{tmp_path}/g12c4.db")

    def notificador(titulo, mensaje):
        return {"intentada": True, "entregada": True, "motivo": ""}

    yield Servicio(
        repo, retencion_cargas=0, reloj=lambda: AHORA,
        notificador=notificador)
    repo.cerrar()


def test_version_011232():
    assert __version__ == "0.11.263"
    assert 'version = "0.11.263"' in (
        RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.263" in HTML


def test_raiz_compuesta_codigo_acceso_tapa_su_valor():
    # Las claves que la re-QA 0.11.231 dejó sin tapar y afines.
    claves = [
        "codigo_acceso", "codigoAcceso", "codigo_de_acceso",
        "access_code", "accessCode", "codigoacceso", "accesscode",
        "acceso_codigo", "code_access", "codigo-acceso",
        "access-code", "codigo.acceso", "CODIGO_ACCESO",
        "Código_Acceso", "codigo_acceso2", "miCodigoAcceso",
        "codigo_acceso_personal", "codigoaccesopersonal",
        "micodigoacceso",
    ]
    for clave in claves:
        limpio = limpiar_texto_registro(f"Pasada {clave}={SECRETO}")
        assert SECRETO not in limpio, clave
        assert "[secreto omitido]" in limpio, clave
        # Limpiar dos veces (guardar y leer) no degrada el marcador.
        assert limpiar_texto_registro(limpio) == limpio, clave
    # Pares JSON y con comillas, y clave compuesta sin «=».
    for caso in [
            f'"codigo_acceso": "{SECRETO}"',
            f"'access_code': '{SECRETO}'",
            f"«codigo_acceso={SECRETO}»",
            f"codigo_acceso {SECRETO}",
            f"access_code {SECRETO}"]:
        limpio = limpiar_texto_registro(caso)
        assert SECRETO not in limpio, caso
        assert "[secreto omitido]" in limpio, caso
        assert limpiar_texto_registro(limpio) == limpio, caso


def test_frase_codigo_de_acceso_solo_con_aspecto_credencial():
    for caso in [
            f"código de acceso: {SECRETO}",
            f"el código de acceso es {SECRETO}",
            f"codigo de acceso: {SECRETO}",
            f"access code: {SECRETO}",
            f"the access code is {SECRETO}",
            f"código de acceso {SECRETO}",
            "código de acceso=tok123456",
            "código de acceso: 123456",
            "el código de acceso es 123456",
            f"código de acceso del servidor: {SECRETO}",
            f"código de acceso de Carmen: {SECRETO}",
            f'"código de acceso": "{SECRETO}"']:
        limpio = limpiar_texto_registro(caso)
        assert SECRETO not in limpio, caso
        assert "tok123456" not in limpio, caso
        assert "123456" not in limpio, caso
        assert "[secreto omitido]" in limpio, caso
        assert limpiar_texto_registro(limpio) == limpio, caso
    # Palabra llana en la frase: texto normal.
    for normal in [
            "código de acceso: constancia",
            "el código de acceso es la constancia",
            "access code: constancia",
            "código de acceso caducado",
            "codigo_acceso caducado"]:
        assert limpiar_texto_registro(normal) == normal, normal


def test_codigo_sin_acceso_y_texto_normal_se_quedan():
    normales = [
        "codigo=ABC123",
        "codigo_postal=41001",
        "codigo postal=41001",
        "codigo_producto=ABC123",
        "codigo producto=ABC123",
        "código postal: 41001",
        "código de barras: 8412345678905",
        "codigo_barras=8412345678905",
        # «codigo_accesorio», «access_codebase»,
        # «code_accessible» y «codigo de Carmen» se quedaban
        # aquí; desde 0.11.235 todo compuesto codigo/code
        # fuera de la whitelist tapa (ver corrección 011233).
        "el código es ABC123",
        # Y lo que ya se quedaba en la corrección anterior.
        "clave_principal=cliente_id primary_key=id",
        "clave de sol: do mayor",
        "la clave del éxito: constancia",
        "secreto de familia: la receta",
        "enclave=algo compass=north author=Angel",
        "la contraseña es constancia",
        "token de acceso=constancia",
    ]
    for normal in normales:
        assert limpiar_texto_registro(normal) == normal, normal


def test_detalle_y_lectura_de_hecho_antiguo_sin_secreto():
    detalle = limpiar_detalle_registro(
        {"programacion": (
            f"Pasada codigo_acceso={SECRETO} "
            f"código de acceso: {SECRETO}"),
         "estado_pasada": "terminada"})
    assert SECRETO not in str(detalle)
    assert detalle["programacion"].startswith(
        "una programación de este proyecto")
    payload = payload_hecho_registro({
        "id": 1, "tipo": "pasada_programada", "resultado": "hecho",
        "fecha": AHORA,
        "texto": f"Pasada «access_code={SECRETO}» terminada",
        "detalle": {
            "programacion": f"el código de acceso es {SECRETO}",
            "estado_pasada": "terminada"},
        "actor_tipo": "programacion",
    })
    assert SECRETO not in payload["texto"]
    assert SECRETO not in str(payload["detalle"])


def test_pasada_con_codigo_acceso_en_nombre_no_entra_en_registro(
        servicio, tmp_path):
    pid, _fid, _salida, _panel, ruta = _escenario(servicio, tmp_path)
    ruta.write_bytes(_xlsx(RENOVADO))
    programacion = servicio.crear_programacion(pid, {
        "nombre": f"Pasada codigo_acceso={SECRETO} access_code={SECRETO}",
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
