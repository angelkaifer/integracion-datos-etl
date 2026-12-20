"""G3.1 corrección (0.11.247): QA ciega de 0.11.245.

Defecto: reactivar una cuenta no arrancaba su programador (solo
revivía con login o al reiniciar el servidor) en ninguna de las
tres vías. Parcial: un enlace duro al token con nombre inocente
dentro de datos/ pasaba el guard de reservados. Parcial vecino:
test F7 de copias atado a la fecha fija 2026-12-18 (corregido a
fecha dinámica en su propio archivo).
"""

import os
from pathlib import Path

import pytest
from tests.test_programacion_g11_ruta_vigilada import FILAS3, _xlsx
from tests.test_programacion_g31_servidor_cliente import (
    _crear,
    _esperar_historial,
    _proyecto_con_ruta,
    _servicio_servidor,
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


def _parar_todos(gestor):
    for servicio in list(gestor._servicios.values()):
        servicio.detener_programador()


def _sin_programador(gestor, cuenta):
    assert cuenta.id not in gestor._servicios


def _con_programador_vivo(gestor, cuenta):
    # Sin login ni servicio_de: la reactivación sola lo arranca.
    servicio = gestor._servicios[cuenta.id]
    assert servicio._hilo_programador is not None
    assert servicio._hilo_programador.is_alive()


def test_reactivar_arranca_programador_en_las_tres_vias(tmp_path):
    gestor = GestorServidor(
        tmp_path / "servidor", registro_abierto=True,
        iniciar_programadores=True)
    try:
        admin, _token = gestor.registrar(
            "admin@empresa.es", "frase larga de prueba")
        carmen, _token = gestor.registrar(
            "carmen@empresa.es", "otra frase larga de prueba")
        _con_programador_vivo(gestor, carmen)

        # Vía 1: fijar_cuenta_activa (CLI local / base común).
        gestor.fijar_cuenta_activa(carmen, False)
        _sin_programador(gestor, carmen)
        gestor.fijar_cuenta_activa(carmen, True)
        _con_programador_vivo(gestor, carmen)

        # Vía 2: fijar_activa_admin (panel).
        gestor.fijar_activa_admin(admin, carmen.correo, False)
        _sin_programador(gestor, carmen)
        gestor.fijar_activa_admin(admin, carmen.correo, True)
        _con_programador_vivo(gestor, carmen)

        # Vía 3: accion_admin combinada del panel.
        gestor.accion_admin(admin, carmen.correo, activa=False)
        _sin_programador(gestor, carmen)
        gestor.accion_admin(admin, carmen.correo, activa=True)
        _con_programador_vivo(gestor, carmen)
    finally:
        _parar_todos(gestor)


def test_reactivar_sin_programadores_en_el_proceso_no_crea(tmp_path):
    # La CLI local pone iniciar_programadores=False: reactivar
    # desde ahí no crea servicio ni hilo en el proceso de la CLI.
    gestor = GestorServidor(
        tmp_path / "servidor", registro_abierto=True,
        iniciar_programadores=False)
    try:
        gestor.registrar("admin@empresa.es", "frase larga de prueba")
        carmen, _token = gestor.registrar(
            "carmen@empresa.es", "otra frase larga de prueba")
        gestor.fijar_cuenta_activa(carmen, False)
        gestor.fijar_cuenta_activa(carmen, True)
        _sin_programador(gestor, carmen)
        assert gestor.cuenta_por_correo(carmen.correo).activa
    finally:
        _parar_todos(gestor)


def _enlace_duro(origen, destino):
    try:
        os.link(origen, destino)
    except (OSError, NotImplementedError):
        pytest.skip("sin enlaces duros en este sistema")


def test_enlace_duro_a_reservados_no_pasa_el_guard(tmp_path):
    servicio, repo, cuenta = _servicio_servidor(tmp_path)
    try:
        pid, fuente_id, _salida_id, _ruta = _proyecto_con_ruta(
            servicio, cuenta)
        buena = cuenta / "buena"
        buena.mkdir()

        # Enlace duro al token con nombre inocente de Excel.
        token = cuenta / "google_token.json"
        token.write_text(
            '{"access_token": "secreto"}', encoding="utf-8")
        disfraz = buena / "ventas.xlsx"
        _enlace_duro(token, disfraz)
        with pytest.raises(ValueError, match="archivos internos"):
            servicio.declarar_ruta_vigilada(
                pid, fuente_id, str(disfraz))

        # Enlace duro a un archivo de copias/ (árbol reservado).
        copias = cuenta / "copias"
        copias.mkdir()
        copia = copias / "copia.zip"
        copia.write_bytes(b"copia")
        disfraz2 = buena / "otra.xlsx"
        _enlace_duro(copia, disfraz2)
        with pytest.raises(ValueError, match="archivos internos"):
            servicio.declarar_ruta_vigilada(
                pid, fuente_id, str(disfraz2))

        # Enlace duro a la base de la cuenta, junto a datos/.
        base_cuenta = cuenta.parent / "etlmaster.db"
        base_cuenta.write_bytes(b"base")
        disfraz3 = buena / "tercera.xlsx"
        _enlace_duro(base_cuenta, disfraz3)
        with pytest.raises(ValueError, match="archivos internos"):
            servicio.declarar_ruta_vigilada(
                pid, fuente_id, str(disfraz3))

        # Enlace duro entre datos de la cuenta: sí entra, no es
        # reservado aunque tenga más de un nombre.
        original = buena / "original.xlsx"
        original.write_bytes(_xlsx(FILAS3))
        renovado = buena / "renovado.xlsx"
        _enlace_duro(original, renovado)
        resultado = servicio.declarar_ruta_vigilada(
            pid, fuente_id, str(renovado))
        assert resultado["ruta_vigilada"] == str(renovado)

        # Y si la ruta guardada se sustituye después por un
        # enlace duro al token, al leer tampoco se lee.
        renovado.unlink()
        _enlace_duro(token, renovado)
        creada = _crear(servicio, pid)
        servicio.ejecutar_programacion_ahora(pid, creada["id"])
        _datos, vez = _esperar_historial(servicio, pid, creada["id"])
        assert vez["estado"] == "con_error"
        assert "secreto" not in vez["error"]
    finally:
        repo.cerrar()
