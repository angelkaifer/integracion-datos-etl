"""G3.1 corrección 2 (0.11.247): parcial p4 de la QA de 0.11.246.

Un enlace duro con nombre inocente dentro de datos/ a cuentas.db,
al token o a la base de otra cuenta, o a un archivo externo del
servidor, pasaba el guard de contención: la comparación por inode
solo cubría los reservados y la base de la propia cuenta. Ahora,
si el archivo tiene más de un nombre, todos tienen que constar
dentro de datos/ y fuera de los reservados, contados por inode;
si falta alguno, hay un nombre fuera —sea cual sea— y no entra.
El enlace duro entre datos de la propia cuenta sigue entrando,
porque todos sus nombres están dentro y se puede comprobar.
"""

import os
from pathlib import Path

import pytest
from tests.test_programacion_g11_ruta_vigilada import FILAS3, _xlsx
from tests.test_programacion_g31_servidor_cliente import (
    _crear,
    _esperar_historial,
    _proyecto_con_ruta,
)

from etlmaster import __version__
from etlmaster.servidor import GestorServidor

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(
    encoding="utf-8")


def test_version():
    assert __version__ == "0.11.263"
    assert 'version = "0.11.263"' in (
        RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.263" in HTML


def _enlace_duro(origen, destino):
    try:
        os.link(origen, destino)
    except (OSError, NotImplementedError):
        pytest.skip("sin enlaces duros en este sistema")


def test_enlace_duro_fuera_de_los_datos_no_pasa_el_guard(tmp_path):
    gestor = GestorServidor(
        tmp_path / "servidor", registro_abierto=True,
        iniciar_programadores=False)
    gestor.registrar("admin@empresa.es", "frase larga de prueba")
    carmen, _token = gestor.registrar(
        "carmen@empresa.es", "otra frase larga de prueba")
    otra, _token = gestor.registrar(
        "otra@empresa.es", "otra frase larga distinta")
    servicio = gestor.servicio_de(carmen)
    gestor.servicio_de(otra)
    datos = gestor.carpeta_cuenta(carmen.id) / "datos"
    pid, fuente_id, _salida_id, ruta = _proyecto_con_ruta(
        servicio, datos)
    buena = datos / "buena"
    buena.mkdir()

    # cuentas.db del servidor, el archivo más sensible, con
    # nombre inocente de Excel dentro de datos/.
    disfraz = buena / "cuentas.xlsx"
    _enlace_duro(gestor.raiz / "cuentas.db", disfraz)
    with pytest.raises(ValueError, match="archivos internos"):
        servicio.declarar_ruta_vigilada(pid, fuente_id, str(disfraz))

    # Token y base de una cuenta hermana.
    datos_otra = gestor.carpeta_cuenta(otra.id) / "datos"
    token_otra = datos_otra / "google_token.json"
    token_otra.write_text(
        '{"access_token": "secreto-ajeno"}', encoding="utf-8")
    for origen, nombre in (
            (token_otra, "token-ajeno.xlsx"),
            (gestor.carpeta_cuenta(otra.id) / "etlmaster.db",
             "base-ajena.xlsx")):
        disfraz = buena / nombre
        _enlace_duro(origen, disfraz)
        with pytest.raises(ValueError, match="archivos internos"):
            servicio.declarar_ruta_vigilada(
                pid, fuente_id, str(disfraz))

    # Archivo externo del mismo sistema de archivos, sin relación
    # con ninguna cuenta: tampoco es enumerable y tampoco entra.
    externo = tmp_path / "externo.xlsx"
    externo.write_bytes(_xlsx(FILAS3))
    disfraz = buena / "externo-disfraz.xlsx"
    _enlace_duro(externo, disfraz)
    with pytest.raises(ValueError, match="archivos internos"):
        servicio.declarar_ruta_vigilada(pid, fuente_id, str(disfraz))

    # Un enlace simbólico dentro de datos/ no cuenta como nombre
    # dentro: no tapa que el otro nombre vive fuera.
    try:
        os.symlink(disfraz, buena / "atajo.xlsx")
    except (OSError, NotImplementedError):
        pass
    else:
        with pytest.raises(ValueError, match="archivos internos"):
            servicio.declarar_ruta_vigilada(
                pid, fuente_id, str(disfraz))

    # Enlace duro entre datos de la cuenta: sí entra, todos sus
    # nombres están dentro y se puede comprobar.
    original = buena / "original.xlsx"
    original.write_bytes(_xlsx(FILAS3))
    renovado = buena / "renovado.xlsx"
    _enlace_duro(original, renovado)
    resultado = servicio.declarar_ruta_vigilada(
        pid, fuente_id, str(renovado))
    assert resultado["ruta_vigilada"] == str(renovado)

    # Si además gana un nombre fuera, deja de entrar aunque dos
    # nombres sigan dentro; al quitar el de fuera, vuelve a entrar.
    fuera = tmp_path / "nombre-fuera.xlsx"
    _enlace_duro(original, fuera)
    with pytest.raises(ValueError, match="archivos internos"):
        servicio.declarar_ruta_vigilada(pid, fuente_id, str(renovado))
    fuera.unlink()
    resultado = servicio.declarar_ruta_vigilada(
        pid, fuente_id, str(renovado))
    assert resultado["ruta_vigilada"] == str(renovado)

    # Y si la ruta guardada se sustituye después por un enlace
    # duro a cuentas.db, al leer tampoco se lee.
    creada = _crear(servicio, pid)
    renovado.unlink()
    _enlace_duro(gestor.raiz / "cuentas.db", renovado)
    servicio.ejecutar_programacion_ahora(pid, creada["id"])
    _datos, vez = _esperar_historial(servicio, pid, creada["id"])
    assert vez["estado"] == "con_error"
