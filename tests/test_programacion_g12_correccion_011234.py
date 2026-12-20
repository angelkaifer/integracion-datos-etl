"""Corrección G1.2 (0.11.234): defecto p4 de la re-QA 0.11.233.

El compuesto en singular tapaba, pero el plural compuesto
filtraba entero (``codigos_seguridad=``, ``security_codes=``,
``códigos de seguridad:``, ``security codes:``,
``codes of security:``) y la frase con cuatro palabras tras
el cualificador también («código de seguridad personal del
servidor central: …», «code for the main office server:
…»). Ahora el plural compuesto tapa igual que el singular
y tras el cualificador de la frase caben las palabras que
hagan falta, solo con valor de aspecto credencial. Y la
whitelist de negocio deja de sobre-tapar las mezclas
(``code_postal``, ``postal_codigo``, ``codigo_zip``), su
plural (``codigos_postales``, ``postal_codes``) y el sufijo
numérico (``codigo_barras2``), sin comerse la palabra llana
ni «codigos»/«codes» a secas.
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
    repo = crear_repositorio(f"sqlite:///{tmp_path}/g12c6.db")

    def notificador(titulo, mensaje):
        return {"intentada": True, "entregada": True, "motivo": ""}

    yield Servicio(
        repo, retencion_cargas=0, reloj=lambda: AHORA,
        notificador=notificador)
    repo.cerrar()


def test_version_011234():
    assert __version__ == "0.11.263"
    assert 'version = "0.11.263"' in (
        RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.263" in HTML


def test_plural_compuesto_tapa_su_valor():
    claves = [
        "codigos_seguridad", "security_codes",
        "codigos_de_seguridad", "codes_seguridad",
        "seguridad_codigos", "codes_security",
        "codigosSeguridad", "securityCodes",
        "codigosseguridad", "securitycodes",
        "codigos-seguridad", "CODIGOS_SEGURIDAD",
        "mis_codigos", "personal_codes", "codigos_personales",
        "codigos_seguridad2",
    ]
    for clave in claves:
        limpio = limpiar_texto_registro(f"Pasada {clave}={SECRETO}")
        assert SECRETO not in limpio, clave
        assert "[secreto omitido]" in limpio, clave
        assert limpiar_texto_registro(limpio) == limpio, clave
    for caso in [
            f'"codigos_seguridad": "{SECRETO}"',
            f"'security_codes': '{SECRETO}'",
            f"codigos_seguridad {SECRETO}",
            f"security_codes {SECRETO}"]:
        limpio = limpiar_texto_registro(caso)
        assert SECRETO not in limpio, caso
        assert "[secreto omitido]" in limpio, caso
        assert limpiar_texto_registro(limpio) == limpio, caso


def test_frase_plural_y_larga_solo_con_aspecto_credencial():
    for caso in [
            f"códigos de seguridad: {SECRETO}",
            f"códigos de acceso: {SECRETO}",
            f"security codes: {SECRETO}",
            f"access codes: {SECRETO}",
            f"codes of security: {SECRETO}",
            f"códigos de seguridad {SECRETO}",
            f"security codes {SECRETO}",
            f"codes of security {SECRETO}",
            # Cuatro palabras tras el cualificador y más: sin tope.
            f"código de seguridad personal del servidor central: {SECRETO}",
            f"code for the main office server: {SECRETO}",
            f"código de seguridad personal del servidor central "
            f"de la oficina principal: {SECRETO}",
            f"código de acceso personal para el servidor central "
            f"de la oficina: {SECRETO}",
            f"security codes for the main office server room "
            f"upstairs: {SECRETO}",
            f"codes for the main office server: {SECRETO}",
            f"códigos para el servidor central: {SECRETO}",
            f"el código de verificación personal del servidor "
            f"central es {SECRETO}",
            f"código de seguridad personal del servidor central {SECRETO}",
            f"code for the main office server {SECRETO}"]:
        limpio = limpiar_texto_registro(caso)
        assert SECRETO not in limpio, caso
        assert "[secreto omitido]" in limpio, caso
        assert limpiar_texto_registro(limpio) == limpio, caso
    # Palabra llana en la frase plural o larga: texto normal.
    for normal in [
            "códigos de seguridad: constancia",
            "security codes: constancia",
            "código de seguridad personal del servidor central: "
            "constancia",
            "code for the main office server: constancia",
            "código de seguridad caducado ayer por la mañana en "
            "la oficina central"]:
        assert limpiar_texto_registro(normal) == normal, normal


def test_whitelist_mezcla_plural_y_sufijo_numerico_se_quedan():
    normales = [
        # Mezclas que la re-QA 0.11.233 sobre-tapaba.
        "code_postal=41001",
        "postal_codigo=41001",
        "codigo_zip=41001",
        "codigo_barras2=8412345678905",
        # Plural de negocio, en par, frase y suelto.
        "codigos_postales=41001",
        "postal_codes=41001",
        "zip_codes=41001",
        "codigos_de_barras=8412345678905",
        "códigos postales: 41001",
        "códigos de barras: 8412345678905",
        "postal codes: 41001",
        "zip codes: 41001",
        "code postal: 41001",
        "código zip: 41001",
        "codigos_postales 41001",
        "postal codes 41001",
        # Sufijo numérico de la whitelist.
        "codigo_postal2=41001",
        "zip_code2=41001",
        "code_postal2=41001",
        "barcode2=8412345678905",
        "codigoBarras2=8412345678905",
        "codigo_barras_2=8412345678905",
        "codigo_postal_2=41001",
        "codigos_postales2=41001",
        "postal_codes2=41001",
        "codigo_barras2 8412345678905",
        # Mezclas pegadas y camelCase.
        "codePostal=41001",
        "postalCodigo=41001",
        "codigoZip=41001",
        "codepostal=41001",
        "postalcodigo=41001",
        "codigozip=41001",
        "codigospostales=41001",
        "postalcodes=41001",
        "code_postal 41001",
        "postal_codigo 41001",
        "codigo_zip 41001",
        # Plural a secas y lo que ya se quedaba.
        "codigos=ABC123",
        "codes=ABC123",
        "codigos2=ABC123",
        "codigo_postal=41001",
        "código postal: 41001",
        "código de barras: 8412345678905",
        "zip code: 41001",
        "el código es ABC123",
        "the code is ABC123",
        "clave_principal2=cliente_id",
        "clave de sol: do mayor",
    ]
    for normal in normales:
        assert limpiar_texto_registro(normal) == normal, normal
    # La whitelist suelta no se come la raíz siguiente.
    limpio = limpiar_texto_registro(
        f"codigo_barras2 token {SECRETO}")
    assert SECRETO not in limpio
    assert "codigo_barras2" in limpio


def test_detalle_y_lectura_de_hecho_antiguo_sin_secreto():
    detalle = limpiar_detalle_registro(
        {"programacion": (
            f"Pasada codigos_seguridad={SECRETO} "
            f"códigos de seguridad: {SECRETO} code_postal=41001"),
         "estado_pasada": "terminada"})
    assert SECRETO not in str(detalle)
    assert detalle["programacion"].startswith(
        "una programación de este proyecto")
    # El detalle ya no repite el nombre: genérico (0.11.237).
    payload = payload_hecho_registro({
        "id": 1, "tipo": "pasada_programada", "resultado": "hecho",
        "fecha": AHORA,
        "texto": (
            f"Pasada security_codes={SECRETO} código de seguridad "
            f"personal del servidor central: {SECRETO}"),
        "detalle": {
            "programacion": f"codes of security: {SECRETO}",
            "estado_pasada": "terminada"},
        "actor_tipo": "programacion",
    })
    assert SECRETO not in payload["texto"]
    assert SECRETO not in str(payload["detalle"])


def test_pasada_con_plural_compuesto_en_nombre_no_entra_en_registro(
        servicio, tmp_path):
    pid, _fid, _salida, _panel, ruta = _escenario(servicio, tmp_path)
    ruta.write_bytes(_xlsx(RENOVADO))
    programacion = servicio.crear_programacion(pid, {
        "nombre": (
            f"Pasada codigos_seguridad={SECRETO} "
            f"security_codes={SECRETO}"),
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
