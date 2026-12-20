"""Corrección G1.2 (0.11.233): parcial p4 de la re-QA 0.11.232.

La raíz compuesta solo cubría codigo+acceso/access+code y
fugaban ``codigo_seguridad=``, ``codigo_verificacion=``,
``codigo_recuperacion=``, ``codigo_temporal=``,
``security/verification/recovery/backup_code=`` y sus
frases («código de seguridad: …», «el código de
verificación es …», «security code: …»). Ahora todo
compuesto codigo/code tapa su valor salvo la whitelist de
negocio (``codigo_postal``, ``codigo_producto``,
``codigo_barras``, ``codigo_cliente``, ``codigo_pais``,
``zip_code``, ``product_code``, ``bar_code`` y equivalentes
directos) y la frase «código de X» / «X code» tapa solo
con valor de aspecto credencial, sin comerse «código
postal», «código de barras», «código de producto» ni la
palabra llana.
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
SECRETO = "SegurSec9"


@pytest.fixture()
def servicio(tmp_path):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/g12c5.db")

    def notificador(titulo, mensaje):
        return {"intentada": True, "entregada": True, "motivo": ""}

    yield Servicio(
        repo, retencion_cargas=0, reloj=lambda: AHORA,
        notificador=notificador)
    repo.cerrar()


def test_version_011233():
    assert __version__ == "0.11.263"
    assert 'version = "0.11.263"' in (
        RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.263" in HTML


def test_codigo_compuesto_tapa_su_valor():
    # Las claves que la re-QA 0.11.232 dejó sin tapar y afines:
    # cualquier otro tramo o pegado, no una lista de
    # cualificadores de credencial.
    claves = [
        "codigo_seguridad", "codigo_verificacion",
        "codigo_recuperacion", "codigo_temporal",
        "security_code", "verification_code", "recovery_code",
        "backup_code", "codigoSeguridad", "securityCode",
        "codigoseguridad", "securitycode", "backupcode",
        "codigo-de-seguridad", "CODIGO_SEGURIDAD",
        "Código_Seguridad", "miCodigoSeguridad", "mi_codigo",
        "codigo_seguridad_personal", "codigo_de_seguridad",
        "seguridad_codigo", "code_security", "codigo_accesorio",
        "access_codebase", "codigo_seguridad2",
        "codigo_seguridad_social",
    ]
    for clave in claves:
        limpio = limpiar_texto_registro(f"Pasada {clave}={SECRETO}")
        assert SECRETO not in limpio, clave
        assert "[secreto omitido]" in limpio, clave
        # Limpiar dos veces (guardar y leer) no degrada el marcador.
        assert limpiar_texto_registro(limpio) == limpio, clave
    # Pares JSON y con comillas, y clave compuesta sin «=».
    for caso in [
            f'"codigo_seguridad": "{SECRETO}"',
            f"'security_code': '{SECRETO}'",
            f"«codigo_temporal={SECRETO}»",
            f"codigo_seguridad {SECRETO}",
            f"security_code {SECRETO}",
            f"codigoseguridad {SECRETO}",
            f"backupcode {SECRETO}"]:
        limpio = limpiar_texto_registro(caso)
        assert SECRETO not in limpio, caso
        assert "[secreto omitido]" in limpio, caso
        assert limpiar_texto_registro(limpio) == limpio, caso


def test_frase_codigo_de_x_solo_con_aspecto_credencial():
    for caso in [
            f"código de seguridad: {SECRETO}",
            f"el código de verificación es {SECRETO}",
            f"código de recuperación: {SECRETO}",
            f"security code: {SECRETO}",
            f"verification code is {SECRETO}",
            f"backup code {SECRETO}",
            f"código seguridad: {SECRETO}",
            f"código de seguridad {SECRETO}",
            f"código de seguridad social: {SECRETO}",
            f"código de seguridad del servidor: {SECRETO}",
            f"código de la seguridad: {SECRETO}",
            f"the security code is {SECRETO}",
            f"code security: {SECRETO}",
            f'"código de seguridad": "{SECRETO}"',
            "código de seguridad: 123456"]:
        limpio = limpiar_texto_registro(caso)
        assert SECRETO not in limpio, caso
        assert "123456" not in limpio, caso
        assert "[secreto omitido]" in limpio, caso
        assert limpiar_texto_registro(limpio) == limpio, caso
    # Palabra llana en la frase: texto normal.
    for normal in [
            "código de seguridad: constancia",
            "el código de verificación es la constancia",
            "security code: constancia",
            "código de seguridad caducado",
            "codigo_seguridad caducado",
            "código de seguridad social: constancia"]:
        assert limpiar_texto_registro(normal) == normal, normal


def test_whitelist_y_texto_normal_se_quedan():
    normales = [
        "codigo=ABC123",
        "code=ABC123",
        "codigo_postal=41001",
        "codigo_producto=ABC123",
        "codigo_barras=8412345678905",
        "codigo_cliente=ABC123",
        "codigo_pais=ES",
        "zip_code=41001",
        "product_code=ABC123",
        "bar_code=8412345678905",
        "postal_code=41001",
        "client_code=ABC123",
        "country_code=ES",
        "codigoPostal=41001",
        "zipCode=41001",
        "product-code=ABC123",
        "barCode=8412345678905",
        "codigo_de_barras=8412345678905",
        "barcode=8412345678905",
        "codigo postal=41001",
        "codigo producto=ABC123",
        "código postal: 41001",
        "código de barras: 8412345678905",
        "código de las barras: 8412345678905",
        "código de producto: ABC123",
        "zip code: 41001",
        "product code: ABC123",
        "bar code: 8412345678905",
        "el código es ABC123",
        "the code is ABC123",
        "codigos=ABC123",
        "codes=ABC123",
        "codigo2=ABC123",
        # Y lo que ya se quedaba en correcciones anteriores.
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
            f"Pasada codigo_seguridad={SECRETO} "
            f"código de seguridad: {SECRETO}"),
         "estado_pasada": "terminada"})
    assert SECRETO not in str(detalle)
    assert detalle["programacion"].startswith(
        "una programación de este proyecto")
    payload = payload_hecho_registro({
        "id": 1, "tipo": "pasada_programada", "resultado": "hecho",
        "fecha": AHORA,
        "texto": f"Pasada «security_code={SECRETO}» terminada",
        "detalle": {
            "programacion": f"el código de verificación es {SECRETO}",
            "estado_pasada": "terminada"},
        "actor_tipo": "programacion",
    })
    assert SECRETO not in payload["texto"]
    assert SECRETO not in str(payload["detalle"])


def test_pasada_con_codigo_seguridad_en_nombre_no_entra_en_registro(
        servicio, tmp_path):
    pid, _fid, _salida, _panel, ruta = _escenario(servicio, tmp_path)
    ruta.write_bytes(_xlsx(RENOVADO))
    programacion = servicio.crear_programacion(pid, {
        "nombre": (
            f"Pasada codigo_seguridad={SECRETO} "
            f"security_code={SECRETO}"),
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
