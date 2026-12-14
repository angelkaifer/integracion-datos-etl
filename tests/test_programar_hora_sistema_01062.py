"""Programar en hora del sistema, no Hora Madrid (0.10.62, punto 21).

«Que no sea Hora madrid que sea hora sistema»: la pestaña
«6 · Programar» usa la zona horaria del sistema operativo del
equipo donde corre ETLMaster, detectada en el servidor y etiquetada
con su nombre («Hora del sistema (Europe/Madrid)» o la que sea).
Próxima vez, historial y descripciones van en hora del sistema;
los instantes se guardan en UTC consciente y el cambio de hora de
la zona del sistema se respeta. Las demás fechas de negocio
(tipos, informes) siguen en Europe/Madrid: solo cambia Programar.

Compatibilidad: lo guardado era solo hora de pared, sin zona; ahora
se interpreta en hora del sistema. Si el sistema es Europe/Madrid
(el equipo de Angel) no cambia nada.
"""

from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.persistencia import crear_repositorio
from etlmaster.programacion import (
    Horario,
    etiqueta_hora_sistema,
    proxima_ejecucion,
    texto_instante,
    zona_sistema,
)

RAIZ = Path(__file__).resolve().parent.parent
INTERFAZ = (RAIZ / "src" / "etlmaster" / "interfaz.html").read_text(encoding="utf-8")

AHORA = datetime(2026, 12, 13, 10, 0, tzinfo=UTC)  # domingo
MADRID = ZoneInfo("Europe/Madrid")  # 11:00 en Madrid
CANARIAS = ZoneInfo("Atlantic/Canary")  # 10:00 en Canarias (UTC+0)
NUEVA_YORK = ZoneInfo("America/New_York")  # 05:00 en Nueva York (UTC-5)


@pytest.fixture()
def servicio_canarias(tmp_path):
    """Servicio con el equipo simulado en Atlantic/Canary."""
    repo = crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db")
    servicio = Servicio(repo, reloj=lambda: AHORA, zona_programar=CANARIAS)
    servicio._proyecto_prueba = servicio.crear_proyecto_ejemplo()["id"]
    yield servicio
    servicio.detener_programador()
    repo.cerrar()


def _crear(servicio, **cambios):
    datos = {"nombre": "Ventas de cada mañana", "frecuencia": "diaria", "hora": "07:30"}
    datos.update(cambios)
    return servicio.crear_programacion(servicio._proyecto_prueba, datos)


# --- Etiqueta y descripción siguen a la zona del sistema -----------------


def test_etiqueta_y_descripcion_con_la_zona_del_equipo():
    assert etiqueta_hora_sistema(MADRID) == "hora del sistema (Europe/Madrid)"
    assert etiqueta_hora_sistema(CANARIAS) == "hora del sistema (Atlantic/Canary)"
    assert Horario("diaria", 7, 30).descripcion(CANARIAS) == (
        "Cada día a las 07:30, hora del sistema (Atlantic/Canary)"
    )
    assert Horario("semanal", 9, 0, dia_semana=0).descripcion(NUEVA_YORK) == (
        "Cada lunes a las 09:00, hora del sistema (America/New_York)"
    )
    assert Horario("mensual", 8, 0, dia_mes=31).descripcion(CANARIAS) == (
        "El día 31 de cada mes (en los meses más cortos, el último día) "
        "a las 08:00, hora del sistema (Atlantic/Canary)"
    )
    # El mismo instante se enseña en la hora de cada equipo.
    instante = datetime(2026, 12, 14, 6, 30, tzinfo=UTC)
    assert texto_instante(instante, MADRID) == (
        "lunes 14/12/2026 a las 07:30, hora del sistema (Europe/Madrid)"
    )
    assert texto_instante(instante, CANARIAS) == (
        "lunes 14/12/2026 a las 06:30, hora del sistema (Atlantic/Canary)"
    )


def test_proxima_sigue_al_sistema_no_a_madrid():
    # 07:30 de pared: en Madrid son las 06:30 UTC; en Canarias, 07:30 UTC.
    assert proxima_ejecucion(Horario("diaria", 7, 30), AHORA, MADRID) == datetime(
        2026, 12, 14, 6, 30, tzinfo=UTC
    )
    assert proxima_ejecucion(Horario("diaria", 7, 30), AHORA, CANARIAS) == datetime(
        2026, 12, 14, 7, 30, tzinfo=UTC
    )
    # En Nueva York aún no han dado las 07:30: toca hoy mismo.
    assert proxima_ejecucion(Horario("diaria", 7, 30), AHORA, NUEVA_YORK) == datetime(
        2026, 12, 13, 12, 30, tzinfo=UTC
    )
    # Semanal y mensual también en hora del sistema.
    assert proxima_ejecucion(Horario("semanal", 9, 0, dia_semana=0), AHORA, CANARIAS) == datetime(
        2026, 12, 14, 9, 0, tzinfo=UTC
    )
    # Día 31 en febrero: último día, misma hora de pared del sistema.
    assert proxima_ejecucion(
        Horario("mensual", 8, 0, dia_mes=31), datetime(2027, 2, 1, tzinfo=UTC), CANARIAS
    ) == datetime(2027, 2, 28, 8, 0, tzinfo=UTC)


def test_cambio_de_hora_de_la_zona_del_sistema():
    # Canarias, primavera 2027 (28/03, 01:00 -> 02:00): las 01:30 no
    # existen y cae justo después del salto, 02:30 = 01:30 UTC.
    assert proxima_ejecucion(
        Horario("diaria", 1, 30), datetime(2027, 3, 27, 12, 0, tzinfo=UTC), CANARIAS
    ) == datetime(2027, 3, 28, 1, 30, tzinfo=UTC)
    # Canarias, otoño 2026 (25/10, 02:00 -> 01:00): las 01:30
    # repetidas caen a la primera, con hora de verano = 00:30 UTC.
    assert proxima_ejecucion(
        Horario("diaria", 1, 30), datetime(2026, 10, 24, 12, 0, tzinfo=UTC), CANARIAS
    ) == datetime(2026, 10, 25, 0, 30, tzinfo=UTC)
    # Nueva York cambia en otras fechas (14/03/2027, 02:00 -> 03:00):
    # las 02:30 caen a las 03:30 EDT = 07:30 UTC.
    assert proxima_ejecucion(
        Horario("diaria", 2, 30), datetime(2027, 3, 13, 12, 0, tzinfo=UTC), NUEVA_YORK
    ) == datetime(2027, 3, 14, 7, 30, tzinfo=UTC)
    # Verano en Canarias (UTC+1): la misma pared, una hora UTC antes.
    assert proxima_ejecucion(
        Horario("diaria", 7, 30), datetime(2026, 7, 1, 4, 0, tzinfo=UTC), CANARIAS
    ) == datetime(2026, 7, 1, 6, 30, tzinfo=UTC)


# --- Detección en el servidor, sin dependencias nuevas --------------------


def test_deteccion_desde_la_variable_tz(monkeypatch):
    monkeypatch.setenv("TZ", "Atlantic/Canary")
    assert zona_sistema().key == "Atlantic/Canary"
    monkeypatch.setenv("TZ", ":Europe/Madrid")
    assert zona_sistema().key == "Europe/Madrid"


def test_deteccion_sin_tz_no_falla_y_da_una_zona(monkeypatch):
    monkeypatch.delenv("TZ", raising=False)
    zona = zona_sistema()
    assert zona is not None
    assert etiqueta_hora_sistema(zona).startswith("hora del sistema")
    # Un TZ que no nombra una zona IANA no rompe la detección.
    monkeypatch.setenv("TZ", "no-es-una-zona")
    assert zona_sistema() is not None


def test_nombre_windows_de_espana_es_europe_madrid():
    from etlmaster.programacion import _ZONAS_WINDOWS

    assert _ZONAS_WINDOWS["Romance Standard Time"] == "Europe/Madrid"


# --- Servicio: próxima vez, historial y zona declarada --------------------


def test_servicio_en_canarias_etiqueta_y_calcula_en_su_hora(servicio_canarias):
    creada = _crear(servicio_canarias)
    assert creada["descripcion"] == ("Cada día a las 07:30, hora del sistema (Atlantic/Canary)")
    assert creada["proxima_texto"] == (
        "lunes 14/12/2026 a las 07:30, hora del sistema (Atlantic/Canary)"
    )
    assert creada["proxima_en"] == "2026-12-14T07:30:00+00:00"
    datos = servicio_canarias.listar_programaciones(servicio_canarias._proyecto_prueba)
    assert datos["zona_horaria"] == "Atlantic/Canary"
    assert datos["etiqueta_hora"] == "hora del sistema (Atlantic/Canary)"


def test_historial_en_hora_del_sistema(servicio_canarias):
    _crear(servicio_canarias)
    cerradas = servicio_canarias.revisar_programaciones(datetime(2026, 12, 14, 7, 31, tzinfo=UTC))
    assert len(cerradas) == 1
    assert cerradas[0]["prevista_texto"] == (
        "lunes 14/12/2026 a las 07:30, hora del sistema (Atlantic/Canary)"
    )
    datos = servicio_canarias.listar_programaciones(servicio_canarias._proyecto_prueba)
    programacion = datos["programaciones"][0]
    assert programacion["ultima_texto"] == cerradas[0]["prevista_texto"]
    assert programacion["proxima_texto"] == (
        "martes 15/12/2026 a las 07:30, hora del sistema (Atlantic/Canary)"
    )
    assert programacion["historial"][0]["prevista_texto"] == cerradas[0]["prevista_texto"]


def test_sin_inyeccion_manda_la_zona_detectada(tmp_path, monkeypatch):
    monkeypatch.setattr("etlmaster.aplicacion.zona_sistema", lambda: NUEVA_YORK)
    repo = crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db")
    servicio = Servicio(repo, reloj=lambda: AHORA)
    proyecto = servicio.crear_proyecto_ejemplo()
    creada = servicio.crear_programacion(
        proyecto["id"], {"nombre": "Diaria", "frecuencia": "diaria", "hora": "07:30"}
    )
    assert creada["descripcion"].endswith("hora del sistema (America/New_York)")
    assert creada["proxima_texto"] == (
        "domingo 13/12/2026 a las 07:30, hora del sistema (America/New_York)"
    )
    assert servicio.listar_programaciones(proyecto["id"])["zona_horaria"] == ("America/New_York")
    repo.cerrar()


def test_compatibilidad_la_pared_guardada_se_reinterpreta(tmp_path):
    """Creada con el sistema en Madrid; al abrir en Canarias se declara.

    El instante guardado no se mueve solo: se enseña en la nueva hora
    del sistema y la próxima se recalcula al reactivar (o editar, o
    tras tocar). En un equipo en Europe/Madrid no cambia nada.
    """
    repo = crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db")
    en_madrid = Servicio(repo, reloj=lambda: AHORA, zona_programar=MADRID)
    proyecto = en_madrid.crear_proyecto_ejemplo()
    creada = en_madrid.crear_programacion(
        proyecto["id"], {"nombre": "Diaria", "frecuencia": "diaria", "hora": "07:30"}
    )
    assert creada["proxima_en"] == "2026-12-14T06:30:00+00:00"

    en_canarias = Servicio(repo, reloj=lambda: AHORA, zona_programar=CANARIAS)
    datos = en_canarias.listar_programaciones(proyecto["id"])
    programacion = datos["programaciones"][0]
    assert programacion["descripcion"].endswith("hora del sistema (Atlantic/Canary)")
    assert programacion["proxima_en"] == creada["proxima_en"]
    assert programacion["proxima_texto"] == (
        "lunes 14/12/2026 a las 06:30, hora del sistema (Atlantic/Canary)"
    )
    reactivada = en_canarias.activar_programacion(proyecto["id"], creada["id"], True)
    assert reactivada["proxima_en"] == "2026-12-14T07:30:00+00:00"
    repo.cerrar()


def test_api_declara_la_zona_del_sistema(tmp_path):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db")
    cliente = TestClient(crear_app(Servicio(repo, reloj=lambda: AHORA, zona_programar=CANARIAS)))
    proyecto = cliente.post("/api/proyectos/ejemplo").json()
    base = f"/api/proyectos/{proyecto['id']}/programaciones"
    creada = cliente.post(base, json={"nombre": "Diaria", "frecuencia": "diaria", "hora": "07:30"})
    assert creada.status_code == 201, creada.text
    assert "Atlantic/Canary" in creada.json()["proxima_texto"]
    lista = cliente.get(base).json()
    assert lista["zona_horaria"] == "Atlantic/Canary"
    assert lista["etiqueta_hora"] == "hora del sistema (Atlantic/Canary)"
    mala = cliente.post(base, json={"nombre": "X", "frecuencia": "diaria", "hora": "7 y media"})
    assert mala.status_code == 422
    assert "hora del sistema" in mala.json()["detail"]
    repo.cerrar()


# --- Interfaz y resto de la app -------------------------------------------


def test_interfaz_dice_hora_del_sistema_y_recibe_la_zona():
    assert "hora de Madrid" not in INTERFAZ
    # 0.10.65 (testeo 5, punto 15): título «Hora» a secas; la zona
    # detectada se enseña en el subtexto de debajo, sin duplicar.
    assert 'id="etiqueta-hora-programacion">Hora</label>' in INTERFAZ
    assert "Hora (hora del sistema)" not in INTERFAZ
    assert 'id="ayuda-hora-programacion"' in INTERFAZ
    # La zona llega del servidor y se enseña tal cual; sin suponerla.
    assert "datos.etiqueta_hora" in INTERFAZ
    assert "etiquetaHoraSistema" in INTERFAZ
    seccion = INTERFAZ.split('id="etapa-programar"')[1].split('id="etapa-herramientas"')[0]
    assert "hora del sistema" in seccion


def test_las_demas_fechas_de_negocio_siguen_en_madrid():
    # Solo Programar cambia: tipos/informes y demás siguen Europe/Madrid.
    tipos = (RAIZ / "src" / "etlmaster" / "tipos.py").read_text(encoding="utf-8")
    nodos = (RAIZ / "src" / "etlmaster" / "nodos.py").read_text(encoding="utf-8")
    assert 'ZoneInfo("Europe/Madrid")' in tipos
    assert 'ZONA_NEGOCIO = ZoneInfo("Europe/Madrid")' in nodos
    assert 'timeZone: "Europe/Madrid"' in INTERFAZ


def test_version_01062_en_todo():
    assert 'version = "0.10.80"' in (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert '__version__ = "0.10.80"' in (RAIZ / "src/etlmaster/__init__.py").read_text(
        encoding="utf-8"
    )
    assert "## Estado (0.10.80)" in (RAIZ / "README.md").read_text(encoding="utf-8")
    assert "## [0.10.62]" in (RAIZ / "CHANGELOG.md").read_text(encoding="utf-8")
