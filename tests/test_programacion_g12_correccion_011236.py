"""Corrección G1.2 (0.11.236): defecto p4 de la re-QA 0.11.235.

El plural de todas las raíces ya tapaba, pero la frase de
raíz de credencial solo casaba si el cualificador estaba
enumerado y no llevaba palabras detrás: «claves del
router: …», «contraseñas del portal: …», «passwords of the
router: …», «secretos de familia: …», «claves de sol: …» y
la frase larga «claves de acceso al portal principal: …» o
«contraseñas del servidor central de la oficina: …»
filtraban el valor entero en texto, detalle y lectura de
un hecho guardado, en plural y en singular. Ahora la raíz,
en singular y en plural, admite cualquier frase
cualificadora tras «de»/«del»/«of»/«for»/«para» hasta el
separador, como la frase de «codigo»/«code», y solo tapa
con valor de aspecto credencial: la palabra llana en esas
mismas frases («claves del router: constancia», «claves de
sol: do mayor») se queda.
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
    repo = crear_repositorio(f"sqlite:///{tmp_path}/g12c8.db")

    def notificador(titulo, mensaje):
        return {"intentada": True, "entregada": True, "motivo": ""}

    yield Servicio(
        repo, retencion_cargas=0, reloj=lambda: AHORA,
        notificador=notificador)
    repo.cerrar()


def test_version_011236():
    assert __version__ == "0.11.263"
    assert 'version = "0.11.263"' in (
        RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.263" in HTML


def test_cualificador_no_enumerado_tapa_su_valor():
    # Los casos de la re-QA, en plural y en singular, con
    # separador, con verbo y sin separador.
    frases = [
        "claves del router", "contraseñas del portal",
        "claves del navegador", "passwords of the router",
        "tokens del portal", "secretos de familia",
        "claves de sol", "clave del router",
        "contraseña del portal", "llaves de la impresora",
        "sesiones del navegador", "credentials for the portal",
        "api keys del router", "cookies del navegador",
        "claves para el portal", "claves de Carmen",
    ]
    for frase in frases:
        for caso in (f"{frase}: {SECRETO}", f"{frase}={SECRETO}",
                     f"{frase} {SECRETO}", f"{frase} son {SECRETO}"):
            limpio = limpiar_texto_registro(caso)
            assert SECRETO not in limpio, caso
            assert "[secreto omitido]" in limpio, caso
            assert limpiar_texto_registro(limpio) == limpio, caso
    for caso in [
            f'"claves del router": "{SECRETO}"',
            f"CLAVES DEL ROUTER: {SECRETO}",
            f"contrasenas del portal: {SECRETO}",
            f"passwords of the router are {SECRETO}"]:
        limpio = limpiar_texto_registro(caso)
        assert SECRETO not in limpio, caso
        assert "[secreto omitido]" in limpio, caso
        assert limpiar_texto_registro(limpio) == limpio, caso


def test_frase_larga_tras_cualificador_tapa_su_valor():
    frases = [
        "claves de acceso al portal principal",
        "contraseñas del servidor central de la oficina",
        "clave de acceso al portal principal",
        "contraseña del servidor central de la oficina",
        "passwords of the main office router",
        "tokens de la impresora de la planta baja",
        "llaves de la puerta trasera del garaje",
        "claves para acceder al portal principal",
        # Cualificador pelado conocido con frase detrás y
        # sufijo numérico en la frase cualificadora.
        "claves privadas del servidor central",
        "clave privada del router",
        "claves del router2", "claves de la oficina 2",
        "claves de la planta-2",
    ]
    for frase in frases:
        for caso in (f"{frase}: {SECRETO}", f"{frase}={SECRETO}",
                     f"{frase} {SECRETO}", f"{frase} son {SECRETO}"):
            limpio = limpiar_texto_registro(caso)
            assert SECRETO not in limpio, caso
            assert "[secreto omitido]" in limpio, caso
            assert limpiar_texto_registro(limpio) == limpio, caso


def test_palabra_llana_en_frase_libre_se_queda():
    normales = [
        "claves del router: constancia",
        "contraseñas del servidor central: constancia",
        "claves de sol: do mayor",
        "secretos de familia: la receta",
        "claves de acceso al portal principal: constancia",
        "passwords of the router are constancia",
        "claves del router son constancia",
        "claves para el portal: constancia",
        "claves privadas del servidor: constancia",
        "las llaves de casa están en el cajón",
        "La clave de la mañana es la constancia",
        "secreto familiar, clave de la mañana: café y tostada",
        "el token caducado y la contraseña cambiada correctamente",
        "la clave es la constancia",
        "el token es válido",
        # Lo que ya se quedaba: whitelist y código de negocio.
        "clave_principal=cliente_id",
        "clave principal: cliente_id",
        "código postal: 41001",
        "códigos de barras: 8412345678905",
        "codigos=ABC123",
        "code_postal=41001",
        "secretaria=Carmen pintura=roja llavero=rojo",
    ]
    for normal in normales:
        assert limpiar_texto_registro(normal) == normal, normal


def test_detalle_y_lectura_de_hecho_antiguo_sin_secreto():
    detalle = limpiar_detalle_registro(
        {"programacion": (
            f"Pasada claves del router: {SECRETO} "
            "contraseñas del servidor central de la oficina: "
            f"{SECRETO} claves de sol: do mayor"),
         "estado_pasada": "terminada"})
    assert SECRETO not in str(detalle)
    assert detalle["programacion"].startswith(
        "una programación de este proyecto")
    # El detalle ya no repite el nombre: genérico (0.11.237).
    payload = payload_hecho_registro({
        "id": 1, "tipo": "pasada_programada", "resultado": "hecho",
        "fecha": AHORA,
        "texto": (
            f"Pasada tokens del portal: {SECRETO} "
            f"secretos de familia: {SECRETO}"),
        "detalle": {
            "programacion": f"claves del navegador: {SECRETO}",
            "estado_pasada": "terminada"},
        "actor_tipo": "programacion",
    })
    assert SECRETO not in payload["texto"]
    assert SECRETO not in str(payload["detalle"])


def test_pasada_con_frase_libre_en_nombre_no_entra_en_registro(
        servicio, tmp_path):
    pid, _fid, _salida, _panel, ruta = _escenario(servicio, tmp_path)
    ruta.write_bytes(_xlsx(RENOVADO))
    programacion = servicio.crear_programacion(pid, {
        "nombre": (
            f"Pasada claves del router: {SECRETO} "
            "contraseñas del servidor central de la oficina: "
            f"{SECRETO}"),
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
