"""G3.1 corrección 4 (0.11.250): 3 parciales latentes de la QA de 0.11.250.

P1-a la vigilancia no reconciliaba una cuenta borrada fuera del
proceso: su servicio y su hilo quedaban vivos para siempre. P1-b
reactivar directo no respetaba la exclusiva de restaurar/borrar,
a diferencia de la vigilancia. P3-a ``cuota_superada`` no
comprobaba el id y heredaba la cuota de quien hoy tuviera el
correo, a diferencia de ``comprobar_cuota``.
"""

import time
from pathlib import Path

import pytest

from etlmaster import __version__
from etlmaster.servidor import Cuenta, ErrorServidor, GestorServidor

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


def _hilo_vivo(gestor, cuenta):
    servicio = gestor._servicios.get(cuenta.id)
    hilo = getattr(servicio, "_hilo_programador", None)
    return hilo is not None and hilo.is_alive()


def _servidor_con_dos(tmp_path):
    servidor = GestorServidor(
        tmp_path / "servidor", registro_abierto=True,
        iniciar_programadores=True)
    admin, _t = servidor.registrar(
        "admin@empresa.es", "frase larga de prueba")
    carmen, _t = servidor.registrar(
        "carmen@empresa.es", "otra frase larga de prueba")
    assert servidor.iniciar_todos_los_programadores() == 2
    # Vigilancia parada: cada revisión la pide el test, para que
    # lo que pase sea de la vía que se está probando.
    servidor.detener_vigilancia_programadores()
    assert _hilo_vivo(servidor, carmen)
    return servidor, admin, carmen


def test_vigilancia_descarta_cuenta_borrada_fuera(tmp_path):
    servidor, admin, carmen = _servidor_con_dos(tmp_path)
    try:
        servicio = servidor._servicios[carmen.id]
        hilo = servicio._hilo_programador
        # Borrada la fila fuera del proceso (otro proceso con la
        # misma raíz o la base tocada a mano): el panel, mismo
        # proceso, sí descarta al borrar.
        with servidor._conectar() as conexion:
            conexion.execute(
                "DELETE FROM sesiones WHERE cuenta_id = ?",
                (carmen.id,))
            conexion.execute(
                "DELETE FROM cuentas WHERE id = ?", (carmen.id,))
        servidor.revisar_programadores()
        # Servicio descartado e hilo parado; la otra cuenta sigue.
        assert carmen.id not in servidor._servicios
        limite = time.monotonic() + 5.0
        while hilo.is_alive():
            assert time.monotonic() < limite, (
                "el hilo de la cuenta borrada sigue vivo")
            time.sleep(0.05)
        assert _hilo_vivo(servidor, admin)
    finally:
        _parar(servidor)


def test_vigilancia_no_descarta_borrada_en_exclusiva(tmp_path):
    servidor, _admin, carmen = _servidor_con_dos(tmp_path)
    try:
        with servidor._conectar() as conexion:
            conexion.execute(
                "DELETE FROM sesiones WHERE cuenta_id = ?",
                (carmen.id,))
            conexion.execute(
                "DELETE FROM cuentas WHERE id = ?", (carmen.id,))
        # En exclusiva (borrar/restaurar en curso en este proceso)
        # no se toca: la siguiente revisión lo recoge.
        servidor._cuentas_en_exclusiva.add(carmen.id)
        servidor.revisar_programadores()
        assert carmen.id in servidor._servicios
        servidor._cuentas_en_exclusiva.discard(carmen.id)
        servidor.revisar_programadores()
        assert carmen.id not in servidor._servicios
    finally:
        _parar(servidor)


def test_reactivar_directo_respeta_exclusiva(tmp_path):
    servidor, admin, carmen = _servidor_con_dos(tmp_path)
    try:
        # Vía fijar_activa_admin: con exclusiva no se crea el
        # servicio; la reactivación queda guardada y la
        # vigilancia lo arranca al terminar la exclusiva.
        servidor.fijar_activa_admin(admin, carmen.correo, False)
        assert carmen.id not in servidor._servicios
        servidor._cuentas_en_exclusiva.add(carmen.id)
        servidor.fijar_activa_admin(admin, carmen.correo, True)
        assert servidor.cuenta_por_correo(carmen.correo).activa
        assert carmen.id not in servidor._servicios
        servidor._cuentas_en_exclusiva.discard(carmen.id)
        assert servidor.revisar_programadores() >= 1
        assert _hilo_vivo(servidor, carmen)

        # Vía fijar_cuenta_activa (CLI/panel): misma guarda.
        servidor.fijar_activa_admin(admin, carmen.correo, False)
        servidor._cuentas_en_exclusiva.add(carmen.id)
        servidor.fijar_cuenta_activa(carmen, True)
        assert carmen.id not in servidor._servicios
        servidor._cuentas_en_exclusiva.discard(carmen.id)
        servidor.revisar_programadores()
        assert _hilo_vivo(servidor, carmen)

        # Vía accion_admin: con exclusiva no crea; sin ella,
        # reactivar arranca en el acto sin esperar a la vigilancia.
        servidor.fijar_activa_admin(admin, carmen.correo, False)
        servidor._cuentas_en_exclusiva.add(carmen.id)
        servidor.accion_admin(admin, carmen.correo, activa=True)
        assert carmen.id not in servidor._servicios
        servidor._cuentas_en_exclusiva.discard(carmen.id)
        servidor.accion_admin(admin, carmen.correo, activa=True)
        assert _hilo_vivo(servidor, carmen)
    finally:
        _parar(servidor)


def test_cuota_superada_comprueba_el_id(tmp_path):
    gestor = GestorServidor(
        tmp_path / "servidor", registro_abierto=True,
        iniciar_programadores=False)
    try:
        carmen, _t = gestor.registrar(
            "carmen@empresa.es", "frase larga de prueba")
        # La cuenta que hoy tiene el correo: cuota 1 MB llena.
        with gestor._conectar() as conexion:
            conexion.execute(
                "UPDATE cuentas SET cuota_mb = 1 WHERE id = ?",
                (carmen.id,))
        datos = gestor.carpeta_cuenta(carmen.id) / "datos"
        datos.mkdir(parents=True, exist_ok=True)
        (datos / "ventas.bin").write_bytes(b"x" * (2 * 1024 * 1024))
        actual = gestor.cuenta_por_correo(carmen.correo)
        assert gestor.cuota_superada(actual)
        with pytest.raises(ErrorServidor):
            gestor.comprobar_cuota(actual, 1)

        # Una Cuenta de id viejo con cuota 0 no hereda la cuota
        # ajena: misma guarda que comprobar_cuota.
        vieja = Cuenta(
            id="0" * 31 + "1", correo=carmen.correo,
            cuota_mb=0)
        assert not gestor.cuota_superada(vieja)
        gestor.comprobar_cuota(vieja, 1)

        # Y al revés: la de id viejo con cuota llena manda por su
        # id aunque el correo hoy sea de una cuenta sin límite.
        with gestor._conectar() as conexion:
            conexion.execute(
                "UPDATE cuentas SET cuota_mb = 0 WHERE id = ?",
                (carmen.id,))
        datos_viejos = (
            gestor.carpeta_cuenta(vieja.id) / "datos")
        datos_viejos.mkdir(parents=True, exist_ok=True)
        (datos_viejos / "ventas.bin").write_bytes(
            b"x" * (2 * 1024 * 1024))
        vieja_con_cuota = Cuenta(
            id=vieja.id, correo=carmen.correo, cuota_mb=1)
        assert gestor.cuota_superada(vieja_con_cuota)
        with pytest.raises(ErrorServidor):
            gestor.comprobar_cuota(vieja_con_cuota, 1)
        assert not gestor.cuota_superada(
            gestor.cuenta_por_correo(carmen.correo))
    finally:
        _parar(gestor)
