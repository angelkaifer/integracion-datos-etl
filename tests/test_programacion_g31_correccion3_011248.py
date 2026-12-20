"""G3.1 corrección 3 (0.11.248): QA ciega entera de 0.11.247.

Defecto p1: reactivar por CLI tras desactivar por panel dejaba la
cuenta activa sin programador en el proceso servidor. Parciales:
p2a ``que_hace`` en servidor prometía notificación del sistema que
el mismo texto declaraba no disponible; p2b el margen de 2 minutos
de parada breve no se declaraba; p3 la cuota contaba dos veces el
mismo inode (enlace duro propio); p5 tarjeta y franja decían «no se
ejecutó» también con pasada buena y destino no dejado; p6 vecino F7
esperaba revisión de migración 0024 caducada (en su propio archivo).
"""

import os
import time
from pathlib import Path

import pytest
from tests.test_programacion_g31_servidor_cliente import (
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


def _parar(gestor):
    detener = getattr(
        gestor, "detener_vigilancia_programadores", None)
    if detener is not None:
        detener()
    for servicio in list(gestor._servicios.values()):
        servicio.detener_programador()


def _esperar_programador(gestor, cuenta, segundos=6.0):
    limite = time.monotonic() + segundos
    while time.monotonic() < limite:
        servicio = gestor._servicios.get(cuenta.id)
        hilo = getattr(servicio, "_hilo_programador", None)
        if hilo is not None and hilo.is_alive():
            return servicio
        time.sleep(0.05)
    raise AssertionError(
        "la cuenta activa sigue sin programador en el servidor")


def test_reactivar_por_cli_tras_desactivar_por_panel(tmp_path):
    # Dos gestores sobre la misma raíz: servidor y CLI local.
    servidor = GestorServidor(
        tmp_path / "servidor", registro_abierto=True,
        iniciar_programadores=True)
    cli = GestorServidor(
        tmp_path / "servidor", registro_abierto=True,
        iniciar_programadores=False)
    try:
        admin, _t = servidor.registrar(
            "admin@empresa.es", "frase larga de prueba")
        carmen, _t = servidor.registrar(
            "carmen@empresa.es", "otra frase larga de prueba")
        assert servidor.iniciar_todos_los_programadores() == 2
        _esperar_programador(servidor, carmen)

        # El panel desactiva y descarta el servicio del servidor.
        servidor.fijar_activa_admin(admin, carmen.correo, False)
        assert carmen.id not in servidor._servicios

        # La CLI reactiva en BD sin crear nada en su proceso; el
        # servidor lo detecta solo, sin login ni reinicio.
        cli.fijar_cuenta_activa(carmen, True)
        assert carmen.id not in cli._servicios
        _esperar_programador(servidor, carmen)

        # Y al revés: desactivar por CLI para el programador del
        # servidor sin esperar a que entre nadie.
        cli.fijar_cuenta_activa(carmen, False)
        limite = time.monotonic() + 6.0
        while carmen.id in servidor._servicios:
            assert time.monotonic() < limite, (
                "la cuenta desactivada conserva servicio en el "
                "servidor")
            time.sleep(0.05)
    finally:
        _parar(servidor)
        _parar(cli)


def test_revisar_programadores_arranca_sin_servicio(tmp_path):
    servidor = GestorServidor(
        tmp_path / "servidor", registro_abierto=True,
        iniciar_programadores=True)
    cli = GestorServidor(
        tmp_path / "servidor", registro_abierto=True,
        iniciar_programadores=False)
    try:
        admin, _t = servidor.registrar(
            "admin@empresa.es", "frase larga de prueba")
        carmen, _t = servidor.registrar(
            "carmen@empresa.es", "otra frase larga de prueba")
        servidor.iniciar_todos_los_programadores()
        servidor.detener_vigilancia_programadores()
        servidor.fijar_activa_admin(admin, carmen.correo, False)
        cli.fijar_cuenta_activa(carmen, True)
        assert carmen.id not in servidor._servicios
        # Al revisar, la activa sin servicio arranca en el acto.
        assert servidor.revisar_programadores() >= 1
        _esperar_programador(servidor, carmen, segundos=1.0)
        # La desactivada no resucita al revisar.
        cli.fijar_cuenta_activa(carmen, False)
        servidor.revisar_programadores()
        assert carmen.id not in servidor._servicios
    finally:
        _parar(servidor)
        _parar(cli)


def test_textos_servidor_notificacion_y_margen(tmp_path):
    servicio, repo, cuenta = _servicio_servidor(tmp_path)
    try:
        pid, _fid, _sid, _ruta = _proyecto_con_ruta(servicio, cuenta)
        datos = servicio.listar_programaciones(pid)
        # p2a: en servidor no se promete notificación del sistema.
        assert "se intenta una notificación" not in datos["que_hace"]
        assert "notificación del sistema no está disponible" in (
            datos["que_hace"])
        assert "nunca un correo" in datos["que_hace"]
        # p2b: el margen de parada breve se declara donde se
        # promete la omitida al volver.
        for texto in (datos["limite"], datos["que_hace"],
                      datos["servidor"]["texto"]):
            assert "2 minutos" in texto
            assert "omitida" in texto
        assert "2 minutos" in HTML
        docs = (RAIZ / "docs/modo-servidor.md").read_text(
            encoding="utf-8")
        assert "2 minutos" in docs
    finally:
        repo.cerrar()


def test_cuota_no_cuenta_dos_veces_el_mismo_inode(tmp_path):
    gestor = GestorServidor(
        tmp_path / "servidor", registro_abierto=True,
        iniciar_programadores=False)
    try:
        cuenta, _t = gestor.registrar(
            "carmen@empresa.es", "frase larga de prueba")
        datos = gestor.carpeta_cuenta(cuenta.id) / "datos"
        original = datos / "ventas.bin"
        original.write_bytes(b"x" * 100_000)
        antes = gestor._uso_bytes(cuenta.id)
        enlace = datos / "ventas-copia.bin"
        try:
            os.link(original, enlace)
        except (OSError, NotImplementedError):
            pytest.skip("sin enlaces duros en este sistema")
        # Mismo inode, dos nombres: el uso no sube.
        assert gestor._uso_bytes(cuenta.id) == antes
        # Un archivo distinto sí suma.
        (datos / "otro.bin").write_bytes(b"y" * 50_000)
        assert gestor._uso_bytes(cuenta.id) == antes + 50_000
    finally:
        _parar(gestor)


def test_tarjeta_y_franja_segun_tipo_de_aviso(tmp_path):
    servicio, repo, cuenta = _servicio_servidor(tmp_path)
    try:
        pid, _fid, salida_id, _ruta = _proyecto_con_ruta(
            servicio, cuenta)
        destino = cuenta / "destino"
        destino.mkdir()
        servicio.crear_programacion(pid, {
            "nombre": "Ventas", "frecuencia": "diaria",
            "hora": "07:30",
            "destino": {"carpeta": str(destino),
                        "salida_id": salida_id, "formato": "csv"}})
        # Pasada buena pero destino desaparecido: no se deja.
        destino.rmdir()
        programacion = servicio.repo.listar_programaciones(pid)[0]
        servicio.ejecutar_programacion_ahora(pid, programacion.id)
        _datos, vez = _esperar_historial(
            servicio, pid, programacion.id)
        assert vez["estado"] == "terminada"
        aviso = servicio._aviso_ultima_pasada(pid)
        assert aviso is not None
        assert aviso["tipo"] == "destino_no_dejado"
        assert "fue buena" in aviso["titulo"]
    finally:
        repo.cerrar()
    # La tarjeta y la franja eligen el texto por el tipo de aviso,
    # no «no se ejecutó» para todo.
    assert "destino_no_dejado" in HTML
    assert "resultado no se dejó en la carpeta destino" in HTML
