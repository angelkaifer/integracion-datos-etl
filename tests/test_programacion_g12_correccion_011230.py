"""Corrección G1.2 (0.11.230): parcial p4 de la re-QA 0.11.229.

Un secreto escrito en el nombre de la programación
(``clave=…``) quedaba tal cual en el texto del registro: la
limpieza tapaba enlace, ruta e IP, no pares de credencial.
Ahora ``limpiar_texto_registro`` tapa el valor de los pares
clave/contraseña/password/token/secreto/api_key y afines en
texto y detalle, al guardar y al leer un hecho antiguo, sin
comerse el texto normal («clave_principal=…», «la clave de la
mañana», «el token caducado»).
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
    repo = crear_repositorio(f"sqlite:///{tmp_path}/g12c2.db")

    def notificador(titulo, mensaje):
        return {"intentada": True, "entregada": True, "motivo": ""}

    yield Servicio(
        repo, retencion_cargas=0, reloj=lambda: AHORA,
        notificador=notificador)
    repo.cerrar()


def test_version_011230():
    assert __version__ == "0.11.263"
    assert 'version = "0.11.263"' in (
        RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.263" in HTML


def test_limpieza_tapa_pares_de_credencial():
    casos = [
        f"Pasada clave={SECRETO} de la mañana",
        "contraseña: verano2024",
        "contrasena=verano2024",
        "password=hunter2; token: xyz789",
        "secreto=shh123 y secret=shh456",
        "api_key=sk-123456",
        "API_KEY = 'con espacios 123'",
        '"client_secret": "shh123"',
        "mi_token=abc123 accessToken=def456 clave_api=ghi789",
        "Server=db;User Id=carmen;Password=secreta1;Database=ventas",
        "contraseña del servidor: secreta2",
        "token de acceso=tok123456",
        "pin=1234",
    ]
    for caso in casos:
        limpio = limpiar_texto_registro(caso)
        assert "[secreto omitido]" in limpio, caso
        # Limpiar dos veces (guardar y leer) no degrada el marcador.
        assert limpiar_texto_registro(limpio) == limpio, caso
    assert SECRETO not in limpiar_texto_registro(casos[0])
    assert "verano2024" not in limpiar_texto_registro(casos[1])
    assert "hunter2" not in limpiar_texto_registro(casos[3])
    assert "xyz789" not in limpiar_texto_registro(casos[3])
    assert "sk-123456" not in limpiar_texto_registro(casos[5])
    assert "con espacios 123" not in limpiar_texto_registro(casos[6])
    assert "secreta1" not in limpiar_texto_registro(casos[9])
    # Lo que no es secreto de la cadena de conexión se queda.
    assert "Database=ventas" in limpiar_texto_registro(casos[9])
    # La puntuación de la frase se devuelve, el secreto no.
    assert limpiar_texto_registro(f"clave={SECRETO}.") == (
        "clave=[secreto omitido].")


def test_limpieza_tapa_esquema_y_suelto_con_aspecto_credencial():
    limpio = limpiar_texto_registro("Authorization: Bearer abc.def123")
    assert "abc.def123" not in limpio
    assert limpio.count("[secreto omitido]") == 1
    assert limpiar_texto_registro(limpio) == limpio
    assert SECRETO not in limpiar_texto_registro(
        f"la contraseña es {SECRETO}")
    assert SECRETO not in limpiar_texto_registro(f"token {SECRETO}")


def test_limpieza_no_se_come_texto_normal():
    normales = [
        "La clave de la mañana es la constancia",
        "el token caducado y la contraseña cambiada correctamente",
        "clave_principal=cliente_id pide_clave=true primary_key=id",
        "secreto familiar, clave de la mañana: café y tostada",
        "versión 0.11.230 a las 07:30:00, firma=Angel",
        "basic information here",
    ]
    for normal in normales:
        assert limpiar_texto_registro(normal) == normal


def test_detalle_y_lectura_de_hecho_antiguo_sin_secreto():
    detalle = limpiar_detalle_registro(
        {"programacion": f"Pasada clave={SECRETO}",
         "estado_pasada": "terminada"})
    assert SECRETO not in str(detalle)
    assert detalle["programacion"].startswith(
        "una programación de este proyecto")
    # Hecho guardado antes de la corrección, con el secreto en
    # crudo: al leerlo tampoco se enseña, ni en texto ni detalle.
    payload = payload_hecho_registro({
        "id": 1, "tipo": "pasada_programada", "resultado": "hecho",
        "fecha": AHORA,
        "texto": f"Pasada programada «clave={SECRETO}» terminada",
        "detalle": {"programacion": f"clave={SECRETO}",
                    "estado_pasada": "terminada"},
        "actor_tipo": "programacion",
    })
    assert SECRETO not in payload["texto"]
    assert SECRETO not in str(payload["detalle"])
    assert payload["texto"].startswith("Pasada programada terminada")
    assert payload["detalle"]["programacion"].startswith(
        "una programación de este proyecto")


def test_pasada_con_secreto_en_nombre_no_entra_en_registro(
        servicio, tmp_path):
    pid, _fid, _salida, _panel, ruta = _escenario(servicio, tmp_path)
    ruta.write_bytes(_xlsx(RENOVADO))
    programacion = servicio.crear_programacion(pid, {
        "nombre": f"Pasada clave={SECRETO} de la mañana",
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
