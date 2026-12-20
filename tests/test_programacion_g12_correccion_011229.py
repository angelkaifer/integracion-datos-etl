"""Corrección G1.2 (0.11.229): los 3 parciales de la QA 0.11.228.

1. Fallo interno de avisos en pasada buena: el paso del historial
   declara el fallo, nunca «sin reglas» habiendo reglas.
2. IP en el nombre de la programación: limpiada en texto y detalle
   del registro (y en la limpieza general, sin comerse versiones
   ni horas).
3. Línea de registro: no afirma foto/avisos comprobados si
   fallaron por dentro, en cada combinación.
Menor: la 2ª pasada sin cambios no anuncia cambio de avisos si
solo hubo re-comprobación.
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
from etlmaster.registro import limpiar_detalle_registro, limpiar_texto_registro

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
AHORA = datetime(2026, 4, 10, 10, 0, tzinfo=UTC)


@pytest.fixture()
def servicio(tmp_path):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/g12c.db")

    def notificador(titulo, mensaje):
        return {"intentada": True, "entregada": True, "motivo": ""}

    yield Servicio(
        repo, retencion_cargas=0, reloj=lambda: AHORA,
        notificador=notificador)
    repo.cerrar()


def _programacion_ip(servicio, pid):
    return servicio.crear_programacion(pid, {
        "nombre": "Pasada 192.168.1.50 de la mañana",
        "frecuencia": "diaria", "hora": "07:30"})


def test_version_011229():
    assert __version__ == "0.11.263"
    assert 'version = "0.11.263"' in (
        RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.263" in HTML


def test_limpieza_registro_tapa_ip_sin_comerse_version_ni_hora():
    assert limpiar_texto_registro(
        "Pasada 192.168.1.50 de la mañana") == (
        "Pasada [dirección de red omitida] de la mañana")
    assert "10.0.0.5" not in limpiar_texto_registro("en 10.0.0.5:5432")
    assert "fd00::1" not in limpiar_texto_registro("en [fd00::1]:8080")
    assert "fd00::1" not in limpiar_texto_registro("en fd00::1 suelto")
    detalle = limpiar_detalle_registro(
        {"programacion": "Pasada 192.168.1.50"})
    assert "192.168.1.50" not in str(detalle)
    assert detalle["programacion"].startswith(
        "una programación de este proyecto")
    # Una versión y una hora no son direcciones de red.
    assert limpiar_texto_registro("versión 0.11.229 a las 07:30:00") == (
        "versión 0.11.229 a las 07:30:00")


def test_fallo_interno_avisos_se_declara_y_registro_no_afirma(
        servicio, tmp_path):
    pid, _fid, _salida, _panel, ruta = _escenario(servicio, tmp_path)
    ruta.write_bytes(_xlsx(RENOVADO))
    programacion = _programacion_ip(servicio, pid)

    def avisos_rotos(*_args, **_kwargs):
        raise RuntimeError("fallo interno forzado")

    servicio.evaluar_avisos_dashboard = avisos_rotos
    _datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "terminada"
    pasos = "\n".join(vez["pasos"])
    assert "No se han podido comprobar los avisos en esta pasada" in pasos
    assert "sin reglas de aviso" not in pasos
    # La foto sí se comprobó y así consta; los avisos, no.
    hechos = _hechos_pasada(servicio, pid)
    assert len(hechos) == 1
    assert "foto de cierre comprobada en la misma pasada" in (
        hechos[0]["texto"])
    assert "los avisos no se han podido comprobar" in hechos[0]["texto"]
    assert "avisos comprobados" not in hechos[0]["texto"]
    # La IP del nombre no entra ni en texto ni en detalle.
    assert "192.168.1.50" not in hechos[0]["texto"]
    assert "192.168.1.50" not in str(hechos[0]["detalle"])
    assert "Pasada 192" not in hechos[0]["texto"]
    assert hechos[0]["detalle"]["programacion"].startswith(
        "una programación de este proyecto")


def test_fallo_interno_foto_y_avisos_registro_no_afirma_ninguno(
        servicio, tmp_path):
    pid, _fid, _salida, _panel, ruta = _escenario(servicio, tmp_path)
    ruta.write_bytes(_xlsx(RENOVADO))
    programacion = _programacion_ip(servicio, pid)

    def roto(*_args, **_kwargs):
        raise RuntimeError("fallo interno forzado")

    servicio.comprobar_fotos_cierre = roto
    servicio.evaluar_avisos_dashboard = roto
    _datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "terminada"
    pasos = "\n".join(vez["pasos"])
    assert "No se ha podido comprobar la foto de cierre" in pasos
    assert "No se han podido comprobar los avisos en esta pasada" in pasos
    assert "sin reglas de aviso" not in pasos
    hechos = _hechos_pasada(servicio, pid)
    assert len(hechos) == 1
    assert "la foto de cierre y los avisos no se han podido comprobar" in (
        hechos[0]["texto"])
    assert "comprobados en la misma pasada" not in hechos[0]["texto"]
    assert "192.168.1.50" not in hechos[0]["texto"]
    assert "192.168.1.50" not in str(hechos[0]["detalle"])


def test_fallo_interno_solo_foto_registro_afirma_solo_avisos(
        servicio, tmp_path):
    pid, _fid, _salida, _panel, ruta = _escenario(servicio, tmp_path)
    ruta.write_bytes(_xlsx(RENOVADO))
    programacion = _programacion_ip(servicio, pid)

    def foto_rota(*_args, **_kwargs):
        raise RuntimeError("fallo interno forzado")

    servicio.comprobar_fotos_cierre = foto_rota
    _datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "terminada"
    pasos = "\n".join(vez["pasos"])
    assert "No se ha podido comprobar la foto de cierre" in pasos
    assert "Avisos comprobados en esta misma pasada" in pasos
    hechos = _hechos_pasada(servicio, pid)
    assert len(hechos) == 1
    assert "avisos comprobados en la misma pasada" in hechos[0]["texto"]
    assert "la foto de cierre no se ha podido comprobar" in (
        hechos[0]["texto"])
    assert "foto de cierre y avisos comprobados" not in hechos[0]["texto"]


def test_segunda_pasada_sin_cambios_no_anuncia_cambio_avisos(
        servicio, tmp_path):
    pid, _fid, _salida, _panel, ruta = _escenario(servicio, tmp_path)
    ruta.write_bytes(_xlsx(RENOVADO))
    programacion = _programacion_ip(servicio, pid)
    _datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    pasos = "\n".join(vez["pasos"])
    assert "1 cambio de episodio en esta pasada" in pasos
    # Segunda sin cambios: re-comprobación, ningún cambio anunciado.
    _datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "terminada"
    pasos = "\n".join(vez["pasos"])
    assert "ningún episodio nuevo ni resuelto" in pasos
    assert "1 cambio" not in pasos
    assert len(servicio.listar_episodios_aviso(pid)) == 1
    # Y la línea de registro de la buena sigue afirmando lo hecho,
    # con la IP del nombre tapada en las dos líneas.
    hechos = _hechos_pasada(servicio, pid)
    assert len(hechos) == 2
    for hecho in hechos:
        assert "foto de cierre y avisos comprobados en la misma pasada" in (
            hecho["texto"])
        assert "192.168.1.50" not in hecho["texto"]
        assert "192.168.1.50" not in str(hecho["detalle"])
