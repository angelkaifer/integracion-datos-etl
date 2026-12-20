"""Corrección G1.2 (0.11.235): defecto p4 de la re-QA 0.11.234.

El plural compuesto de ``codigo``/``code`` ya tapaba, pero
la frase y el suelto de las demás raíces solo enumeraban el
singular: «claves de acceso: …», «contraseñas del
servidor: …», «las claves son …» y «claves de acceso …»
filtraban el valor entero en texto, detalle y lectura de
un hecho guardado. Ahora todas las raíces de credencial
casan en singular y en plural en la frase larga y en el
suelto (una sola definición compartida), con el
cualificador también en plural («claves de los
servidores», «claves privadas») y el verbo en plural
(«son»/«are»), solo con valor de aspecto credencial: la
palabra llana en plural («claves de sol: do mayor»,
«claves de acceso: constancia») se queda.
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
SECRETO = "ABC123xyz"


@pytest.fixture()
def servicio(tmp_path):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/g12c7.db")

    def notificador(titulo, mensaje):
        return {"intentada": True, "entregada": True, "motivo": ""}

    yield Servicio(
        repo, retencion_cargas=0, reloj=lambda: AHORA,
        notificador=notificador)
    repo.cerrar()


def test_version_011235():
    assert __version__ == "0.11.263"
    assert 'version = "0.11.263"' in (
        RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.263" in HTML


def test_plural_frase_todas_las_raices_tapa_su_valor():
    # Las ocho raíces de la re-QA y el resto de raíces de
    # credencial, en frase con separador.
    frases = [
        "claves de acceso", "contraseñas del servidor",
        "llaves de acceso", "passwords del servidor",
        "tokens de acceso", "secretos del servidor",
        "credenciales del servidor", "sesiones del servidor",
        "credentials del servidor", "passphrases del servidor",
        "cookies del servidor", "pins del servidor",
        "pines del servidor", "otps del servidor",
        "api keys del servidor", "apikeys del servidor",
        "secrets del servidor", "sessions del servidor",
        "passes del servidor", "passwds del servidor",
        "auths del servidor", "pwds del servidor",
        "signatures del servidor", "contrasenas del servidor",
        "autorizaciones del servidor",
        "authorizations del servidor", "oauths del servidor",
        "totps del servidor",
        # Cualificador también en plural y nombre propio.
        "claves privadas", "contraseñas personales",
        "llaves maestras", "claves de los servidores",
        "llaves de las oficinas", "credenciales para las cuentas",
        "secretos de las bases de datos", "claves de Carmen",
        "contraseñas de Carmen", "passwords for the servers",
        "password of the server",
    ]
    for frase in frases:
        for caso in (f"{frase}: {SECRETO}", f"{frase}={SECRETO}",
                     f"{frase} {SECRETO}"):
            limpio = limpiar_texto_registro(caso)
            assert SECRETO not in limpio, caso
            assert "[secreto omitido]" in limpio, caso
            assert limpiar_texto_registro(limpio) == limpio, caso
    for caso in [
            f'"claves de acceso": "{SECRETO}"',
            f"CLAVES DE ACCESO: {SECRETO}",
            f"clave de acceso {SECRETO}",
            f"contraseña del servidor {SECRETO}"]:
        limpio = limpiar_texto_registro(caso)
        assert SECRETO not in limpio, caso
        assert "[secreto omitido]" in limpio, caso
        assert limpiar_texto_registro(limpio) == limpio, caso


def test_plural_suelto_y_verbo_plural_tapa_su_valor():
    for caso in [
            f"claves {SECRETO}", f"contraseñas son {SECRETO}",
            f"las claves son {SECRETO}",
            f"claves de acceso {SECRETO}",
            f"passwords are {SECRETO}", f"tokens son {SECRETO}",
            f"claves de acceso son {SECRETO}",
            f"llaves {SECRETO}", f"secretos {SECRETO}",
            f"credenciales {SECRETO}", f"sesiones {SECRETO}",
            f"cookies {SECRETO}", f"api keys {SECRETO}",
            # La raíz siguiente no se consume como valor llano.
            f"clave token {SECRETO}", f"claves token {SECRETO}",
            f"clave de acceso token {SECRETO}"]:
        limpio = limpiar_texto_registro(caso)
        assert SECRETO not in limpio, caso
        assert "[secreto omitido]" in limpio, caso
        assert limpiar_texto_registro(limpio) == limpio, caso
    # PIN en plural con tres dígitos, como el singular.
    for caso in ("pins 123", "pines 123"):
        assert "123" not in limpiar_texto_registro(caso), caso


def test_palabra_llana_en_plural_se_queda():
    normales = [
        "claves de sol: do mayor",
        "claves de acceso: constancia",
        "contraseñas del servidor: constancia",
        "las claves son constancia",
        "secretos de familia: la receta",
        "llaves de casa: constancia",
        "passwords are constancia",
        "tokens son constancia",
        "claves privadas: constancia",
        "claves de los servidores: constancia",
        "api keys del servidor: constancia",
        "cookies del servidor: constancia",
        "claves de sol do mayor",
        "secretos de familia la receta",
        "las llaves de casa están en el cajón",
        # Lo que ya se quedaba: llano singular y whitelist.
        "la clave de la mañana es la constancia",
        "códigos de seguridad: constancia",
        "codigos=ABC123",
        "code_postal=41001",
        "clave_principal=cliente_id",
    ]
    for normal in normales:
        assert limpiar_texto_registro(normal) == normal, normal


def test_detalle_y_lectura_de_hecho_antiguo_sin_secreto():
    detalle = limpiar_detalle_registro(
        {"programacion": (
            f"Pasada claves de acceso: {SECRETO} "
            f"contraseñas del servidor: {SECRETO} "
            "claves de sol: do mayor"),
         "estado_pasada": "terminada"})
    assert SECRETO not in str(detalle)
    assert detalle["programacion"].startswith(
        "una programación de este proyecto")
    # El detalle ya no repite el nombre: genérico (0.11.237).
    payload = payload_hecho_registro({
        "id": 1, "tipo": "pasada_programada", "resultado": "hecho",
        "fecha": AHORA,
        "texto": (
            f"Pasada llaves de acceso: {SECRETO} "
            f"las claves son {SECRETO}"),
        "detalle": {
            "programacion": f"sesiones del servidor: {SECRETO}",
            "estado_pasada": "terminada"},
        "actor_tipo": "programacion",
    })
    assert SECRETO not in payload["texto"]
    assert SECRETO not in str(payload["detalle"])


def test_pasada_con_plural_en_nombre_no_entra_en_registro(
        servicio, tmp_path):
    pid, _fid, _salida, _panel, ruta = _escenario(servicio, tmp_path)
    ruta.write_bytes(_xlsx(RENOVADO))
    programacion = servicio.crear_programacion(pid, {
        "nombre": (
            f"Pasada claves de acceso: {SECRETO} "
            f"contraseñas son {SECRETO}"),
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
