"""Docker pasa el .env al contenedor (0.10.31).

Regresión: docker-compose.yml no pasaba ETLMASTER_GOOGLE_CLIENT_ID ni
ETLMASTER_GOOGLE_CLIENT_SECRET, así que Google Sheets aparecía sin
configurar en Docker aunque el .env del equipo las tuviera. De paso se
comprueba el resto de variables de .env.example: todas llegan al
contenedor, host y puerto quedan fijos dentro, y el token de Google y
los datos de la app viven por defecto en el volumen.
"""

import re
from pathlib import Path

import yaml

RAIZ = Path(__file__).resolve().parent.parent


def _entorno_compose() -> dict[str, str]:
    compose = yaml.safe_load((RAIZ / "docker-compose.yml").read_text(encoding="utf-8"))
    return compose["services"]["app"]["environment"]


def _variables_env_example() -> set[str]:
    texto = (RAIZ / ".env.example").read_text(encoding="utf-8")
    return set(re.findall(r"^# (ETLMASTER_[A-Z_]+)=", texto, flags=re.MULTILINE))


def test_google_llega_al_contenedor_desde_el_env():
    entorno = _entorno_compose()
    # Interpolación con defecto vacío: sin .env la app arranca igual y
    # Sheets queda sin configurar, sin secreto escrito en el compose.
    assert entorno["ETLMASTER_GOOGLE_CLIENT_ID"] == "${ETLMASTER_GOOGLE_CLIENT_ID:-}"
    assert entorno["ETLMASTER_GOOGLE_CLIENT_SECRET"] == "${ETLMASTER_GOOGLE_CLIENT_SECRET:-}"


def test_todas_las_variables_del_env_example_llegan_al_contenedor():
    entorno = _entorno_compose()
    faltan = _variables_env_example() - set(entorno)
    assert not faltan, f"variables de .env.example sin pasar en compose: {sorted(faltan)}"


def test_host_y_puerto_fijos_dentro_del_contenedor():
    # El puerto publicado es 127.0.0.1:8103; heredar host/puerto del
    # .env del equipo rompería ese mapeo o expondría la app en la red.
    entorno = _entorno_compose()
    assert entorno["ETLMASTER_HOST"] == "0.0.0.0"
    assert entorno["ETLMASTER_PUERTO"] == "8103"


def test_token_y_datos_en_el_volumen_por_defecto():
    entorno = _entorno_compose()
    assert entorno["ETLMASTER_GOOGLE_TOKEN_PATH"] == (
        "${ETLMASTER_GOOGLE_TOKEN_PATH:-/datos/google_token.json}"
    )
    assert entorno["ETLMASTER_DATOS_DIR"] == "${ETLMASTER_DATOS_DIR:-/datos/datos-app}"


def test_ningun_secreto_escrito_en_el_compose():
    texto = (RAIZ / "docker-compose.yml").read_text(encoding="utf-8")
    for variable in ("ETLMASTER_GOOGLE_CLIENT_SECRET", "ETLMASTER_FUENTE_API_CLAVE"):
        linea = next(
            texto_linea
            for texto_linea in texto.splitlines()
            if texto_linea.strip().startswith(f"{variable}:")
        )
        assert "${" + variable + ":-}" in linea
