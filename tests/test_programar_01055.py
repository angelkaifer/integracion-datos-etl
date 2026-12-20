"""Programar en pestaña aparte tras Informes (0.10.55, punto 13).

«Programar irá en una pestaña aparte después de informes de datos»:
«6 · Programar» con horario en lenguaje llano en hora del
sistema (0.10.62; aquí el equipo se simula en Europe/Madrid, como
el de Angel, y la zona distinta se prueba en el test de 0.10.62),
activar/pausar, próxima vez visible, historial con resultado y
errores en llano y «Ejecutar ahora» para probar. Solo con la
aplicación en marcha, declarado en la propia pestaña: lo que tocaba
con la aplicación cerrada queda omitido en el historial, sin fingir.
Cada vez ejecuta el proyecto entero como la ejecución manual, sin
enviar nada fuera. Proyectos existentes intactos (migración 0013).
"""

import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.persistencia import crear_repositorio
from etlmaster.programacion import Horario, proxima_ejecucion

RAIZ = Path(__file__).resolve().parent.parent
INTERFAZ = (RAIZ / "src" / "etlmaster" / "interfaz.html").read_text(encoding="utf-8")

AHORA = datetime(2026, 12, 13, 10, 0, tzinfo=UTC)  # domingo, 11:00 en Madrid
MADRID = ZoneInfo("Europe/Madrid")


@pytest.fixture(autouse=True)
def equipo_en_madrid(monkeypatch):
    """El equipo donde corre ETLMaster está en Europe/Madrid."""
    monkeypatch.setattr("etlmaster.programacion.zona_sistema", lambda: MADRID)
    monkeypatch.setattr("etlmaster.aplicacion.zona_sistema", lambda: MADRID)


@pytest.fixture()
def servicio(tmp_path):
    """Servicio con reloj fijo y un proyecto de ejemplo listo."""
    repo = crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db")
    servicio = Servicio(repo, reloj=lambda: AHORA)
    proyecto = servicio.crear_proyecto_ejemplo()
    servicio._proyecto_prueba = proyecto["id"]
    # G1.1 (D4): la pasada trae las fuentes o no ejecuta; el ejemplo
    # declara su ruta vigilada sobre una copia temporal del CSV.
    ruta = tmp_path / "ventas_sucias.csv"
    ruta.write_bytes(
        (RAIZ / "src/etlmaster/examples/ventas_sucias.csv").read_bytes())
    fuente = servicio.repo.listar_fuentes(proyecto["id"])[0]
    servicio.declarar_ruta_vigilada(proyecto["id"], fuente.id, str(ruta))
    yield servicio
    servicio.detener_programador()
    repo.cerrar()


def _crear(servicio, **cambios):
    datos = {"nombre": "Ventas de cada mañana", "frecuencia": "diaria", "hora": "07:30"}
    datos.update(cambios)
    return servicio.crear_programacion(servicio._proyecto_prueba, datos)


def _esperar_historial(servicio, programacion_id, estado):
    """Espera a que la prueba en segundo plano cierre su vez."""
    for _ in range(100):
        datos = servicio.listar_programaciones(servicio._proyecto_prueba)
        programacion = next(p for p in datos["programaciones"] if p["id"] == programacion_id)
        if programacion["historial"] and programacion["historial"][0]["estado"] == estado:
            return programacion
        time.sleep(0.05)
    raise AssertionError(f"La vez no llegó a «{estado}»: {programacion['historial']}")


# --- Horario en llano y próxima vez (sistema en Madrid) -----------------


def test_horario_descripcion_en_llano_con_zona_declarada():
    assert (
        Horario("diaria", 7, 30).descripcion()
        == "Cada día a las 07:30, hora del sistema (Europe/Madrid)"
    )
    assert Horario("semanal", 9, 0, dia_semana=0).descripcion() == (
        "Cada lunes a las 09:00, hora del sistema (Europe/Madrid)"
    )
    assert Horario("mensual", 8, 0, dia_mes=31).descripcion() == (
        "El día 31 de cada mes (en los meses más cortos, el último día) "
        "a las 08:00, hora del sistema (Europe/Madrid)"
    )


def test_horario_valida_en_llano():
    with pytest.raises(ValueError, match="día de la semana"):
        Horario("semanal", 9, 0)
    with pytest.raises(ValueError, match="día del mes"):
        Horario("mensual", 9, 0)
    with pytest.raises(ValueError):
        Horario("diaria", 24, 0)
    with pytest.raises(ValueError):
        Horario("cada hora", 9, 0)


def test_proxima_diaria_en_hora_de_madrid_invierno_y_verano():
    # Invierno (UTC+1): 07:30 en Madrid son las 06:30 UTC.
    assert proxima_ejecucion(Horario("diaria", 7, 30), AHORA) == datetime(
        2026, 12, 14, 6, 30, tzinfo=UTC
    )
    # Verano (UTC+2): la misma hora de pared, una hora UTC antes.
    assert proxima_ejecucion(
        Horario("diaria", 7, 30), datetime(2026, 7, 1, 4, 0, tzinfo=UTC)
    ) == datetime(2026, 7, 1, 5, 30, tzinfo=UTC)
    # Estrictamente posterior: a la hora exacta ya toca mañana.
    assert proxima_ejecucion(Horario("diaria", 11, 0), AHORA) == datetime(
        2026, 12, 14, 10, 0, tzinfo=UTC
    )


def test_proxima_semanal_y_mensual_con_recorte():
    # Domingo 13/12/2026 -> lunes 14 a las 09:00 de Madrid.
    assert proxima_ejecucion(Horario("semanal", 9, 0, dia_semana=0), AHORA) == datetime(
        2026, 12, 14, 8, 0, tzinfo=UTC
    )
    # Día 31 en febrero: último día del mes, misma hora.
    assert proxima_ejecucion(
        Horario("mensual", 8, 0, dia_mes=31), datetime(2027, 2, 1, tzinfo=UTC)
    ) == datetime(2027, 2, 28, 7, 0, tzinfo=UTC)
    assert proxima_ejecucion(Horario("mensual", 8, 0, dia_mes=1), AHORA) == datetime(
        2027, 1, 1, 7, 0, tzinfo=UTC
    )


def test_proxima_con_cambio_de_hora_primavera_y_otono():
    # Primavera 2027 (28/03, 02:00 -> 03:00): las 02:30 no existen y
    # cae justo después del salto, 03:30 en Madrid = 01:30 UTC.
    assert proxima_ejecucion(
        Horario("diaria", 2, 30), datetime(2027, 3, 27, 12, 0, tzinfo=UTC)
    ) == datetime(2027, 3, 28, 1, 30, tzinfo=UTC)
    # Otoño 2026 (25/10, 03:00 -> 02:00): las 02:30 repetidas caen a
    # la primera, con hora de verano = 00:30 UTC.
    assert proxima_ejecucion(
        Horario("diaria", 2, 30), datetime(2026, 10, 24, 12, 0, tzinfo=UTC)
    ) == datetime(2026, 10, 25, 0, 30, tzinfo=UTC)


# --- Servicio: crear, pausar, editar, borrar ----------------------------


def test_crear_programacion_con_proxima_visible(servicio):
    creada = _crear(servicio)
    assert creada["estado_texto"] == "Activa"
    assert creada["descripcion"] == "Cada día a las 07:30, hora del sistema (Europe/Madrid)"
    assert (
        creada["proxima_texto"] == "lunes 14/12/2026 a las 07:30, hora del sistema (Europe/Madrid)"
    )
    assert creada["historial"] == []
    datos = servicio.listar_programaciones(servicio._proyecto_prueba)
    assert "segundo plano" in datos["limite"]
    assert "etlmaster programador" in datos["limite"]
    assert "Sin carpeta destino" in datos["que_hace"]


def test_crear_con_hora_mala_falla_en_llano(servicio):
    with pytest.raises(ValueError, match="HH:MM"):
        _crear(servicio, hora="7 y media")
    with pytest.raises(ValueError, match="día de la semana"):
        _crear(servicio, frecuencia="semanal")


def test_pausar_y_activar_recalcula_sin_omitidas(servicio):
    creada = _crear(servicio)
    pausada = servicio.activar_programacion(servicio._proyecto_prueba, creada["id"], False)
    assert pausada["estado_texto"] == "Pausada"
    assert pausada["proxima_en"] is None
    assert "Pausada" in pausada["proxima_texto"]
    # Pausada no toca ni consta como omitida aunque pase su hora.
    assert servicio.revisar_programaciones(AHORA + timedelta(days=3)) == []
    activada = servicio.activar_programacion(servicio._proyecto_prueba, creada["id"], True)
    assert activada["estado_texto"] == "Activa"
    assert (
        activada["proxima_texto"]
        == "lunes 14/12/2026 a las 07:30, hora del sistema (Europe/Madrid)"
    )
    assert activada["historial"] == []


def test_editar_y_borrar_programacion(servicio):
    creada = _crear(servicio)
    editada = servicio.editar_programacion(
        servicio._proyecto_prueba,
        creada["id"],
        {
            "nombre": "Lunes a primera hora",
            "frecuencia": "semanal",
            "hora": "09:00",
            "dia_semana": 0,
        },
    )
    assert editada["descripcion"] == "Cada lunes a las 09:00, hora del sistema (Europe/Madrid)"
    assert (
        editada["proxima_texto"] == "lunes 14/12/2026 a las 09:00, hora del sistema (Europe/Madrid)"
    )
    respuesta = servicio.borrar_programacion(servicio._proyecto_prueba, creada["id"])
    assert "eliminada" in respuesta["mensaje"]
    assert servicio.listar_programaciones(servicio._proyecto_prueba)["programaciones"] == []
    with pytest.raises(ValueError, match="no existe"):
        servicio.borrar_programacion(servicio._proyecto_prueba, creada["id"])


# --- Ejecución: ahora, por horario, omitidas y errores -------------------


def test_ejecutar_ahora_prueba_sin_mover_la_proxima(servicio):
    creada = _crear(servicio)
    servicio.ejecutar_programacion_ahora(servicio._proyecto_prueba, creada["id"])
    programacion = _esperar_historial(servicio, creada["id"], "terminada")
    vez = programacion["historial"][0]
    assert vez["origen_texto"] == "Prueba con «Ejecutar ahora»"
    assert vez["etiqueta"] == "✓ Terminada"
    assert "Ejecutado" in vez["resumen"]
    # La próxima por horario sigue donde estaba.
    assert programacion["proxima_texto"] == creada["proxima_texto"]


def test_revisar_ejecuta_lo_que_toca_y_avanza_el_horario(servicio):
    _crear(servicio)
    cerradas = servicio.revisar_programaciones(datetime(2026, 12, 14, 6, 31, tzinfo=UTC))
    assert len(cerradas) == 1
    assert cerradas[0]["estado"] == "terminada"
    assert cerradas[0]["origen_texto"] == "Por horario"
    datos = servicio.listar_programaciones(servicio._proyecto_prueba)
    programacion = datos["programaciones"][0]
    assert (
        programacion["proxima_texto"]
        == "martes 15/12/2026 a las 07:30, hora del sistema (Europe/Madrid)"
    )
    assert (
        programacion["ultima_texto"]
        == "lunes 14/12/2026 a las 07:30, hora del sistema (Europe/Madrid)"
    )
    # Revisar otra vez sin que toque no repite nada.
    assert servicio.revisar_programaciones(datetime(2026, 12, 14, 7, 0, tzinfo=UTC)) == []


def test_al_arrancar_lo_vencido_con_la_app_cerrada_queda_omitido(servicio):
    _crear(servicio)
    # La app vuelve tres días después: no se ejecuta de golpe.
    cerradas = servicio.revisar_programaciones(
        datetime(2026, 12, 17, 10, 0, tzinfo=UTC), al_arrancar=True
    )
    assert len(cerradas) == 1
    assert cerradas[0]["estado"] == "omitida"
    assert cerradas[0]["etiqueta"] == "○ No se ejecutó"
    assert "no estaba en marcha" in cerradas[0]["error"]
    datos = servicio.listar_programaciones(servicio._proyecto_prueba)
    assert datos["programaciones"][0]["proxima_texto"] == (
        "viernes 18/12/2026 a las 07:30, hora del sistema (Europe/Madrid)"
    )


def test_omitida_si_el_proyecto_ya_se_esta_ejecutando(servicio):
    creada = _crear(servicio)
    servicio._ejecuciones_en_curso[servicio._proyecto_prueba] = {}
    try:
        cerradas = servicio.revisar_programaciones(datetime(2026, 12, 14, 6, 31, tzinfo=UTC))
    finally:
        servicio._ejecuciones_en_curso.pop(servicio._proyecto_prueba, None)
    assert cerradas[0]["estado"] == "omitida"
    assert "ya se estaba ejecutando" in cerradas[0]["error"]
    assert creada["id"]


def test_omitida_si_el_proyecto_esta_archivado(servicio):
    _crear(servicio)
    servicio.archivar_proyecto(servicio._proyecto_prueba, True)
    cerradas = servicio.revisar_programaciones(datetime(2026, 12, 14, 6, 31, tzinfo=UTC))
    assert cerradas[0]["estado"] == "omitida"
    assert "archivado" in cerradas[0]["error"]


def test_error_de_ejecucion_queda_en_llano_en_el_historial(servicio, monkeypatch):
    _crear(servicio)

    def fallar(proyecto_id, **_kwargs):
        raise ValueError("El flujo no es válido: hay un paso sin conectar.")

    monkeypatch.setattr(servicio, "ejecutar_transformacion", fallar)
    cerradas = servicio.revisar_programaciones(datetime(2026, 12, 14, 6, 31, tzinfo=UTC))
    assert cerradas[0]["estado"] == "con_error"
    assert cerradas[0]["etiqueta"] == "✕ No se pudo ejecutar"
    assert "sin conectar" in cerradas[0]["error"]


def test_programador_en_hilo_ejecuta_y_se_detiene(servicio):
    creada = _crear(servicio, hora="11:00")
    # Con el reloj fijo en las 11:00 de Madrid, la próxima es mañana;
    # se adelanta a mano para que toque ya en la primera revisión.
    programacion = servicio.repo.listar_programaciones(servicio._proyecto_prueba)[0]
    from dataclasses import replace

    servicio.repo.guardar_programacion(
        replace(programacion, proxima_en=AHORA - timedelta(seconds=30))
    )
    servicio.iniciar_programador(intervalo_segundos=0.05)
    try:
        _esperar_historial(servicio, creada["id"], "terminada")
    finally:
        servicio.detener_programador()


# --- API ------------------------------------------------------------------


def test_api_programaciones_crud_y_errores(tmp_path):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db")
    cliente = TestClient(crear_app(Servicio(repo, reloj=lambda: AHORA)))
    proyecto = cliente.post("/api/proyectos/ejemplo").json()
    base = f"/api/proyectos/{proyecto['id']}/programaciones"

    creada = cliente.post(
        base,
        json={"nombre": "Cada lunes", "frecuencia": "semanal", "hora": "09:00", "dia_semana": 0},
    )
    assert creada.status_code == 201, creada.text
    programacion_id = creada.json()["id"]
    assert creada.json()["proxima_texto"].startswith("lunes 14/12/2026")

    lista = cliente.get(base).json()
    assert len(lista["programaciones"]) == 1
    assert "en marcha" in lista["limite"]

    pausada = cliente.post(f"{base}/{programacion_id}/activar", json={"activa": False})
    assert pausada.json()["estado_texto"] == "Pausada"

    mala = cliente.post(base, json={"nombre": "X", "frecuencia": "diaria", "hora": "25:00"})
    assert mala.status_code == 422
    assert "hora" in mala.json()["detail"]

    no_esta = cliente.delete(f"{base}/no-existe")
    assert no_esta.status_code == 404

    borrada = cliente.delete(f"{base}/{programacion_id}")
    assert borrada.status_code == 200
    assert cliente.get(base).json()["programaciones"] == []
    repo.cerrar()


# --- Migración y compatibilidad -------------------------------------------


def test_migracion_0013_conserva_proyectos_existentes(tmp_path):
    from alembic import command
    from sqlalchemy import inspect as inspeccionar

    from etlmaster.persistencia import _configuracion_alembic

    repo = crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db")
    servicio = Servicio(repo, reloj=lambda: AHORA)
    proyecto = servicio.crear_proyecto_ejemplo()
    creada = servicio.crear_programacion(
        proyecto["id"], {"nombre": "Diaria", "frecuencia": "diaria", "hora": "07:30"}
    )
    tablas = set(inspeccionar(repo.motor).get_table_names())
    assert {"programaciones", "ejecuciones_programadas"} <= tablas

    # Bajar a 0012 y volver a subir: el proyecto sigue intacto y la
    # programación se puede crear de nuevo sobre el esquema nuevo.
    configuracion = _configuracion_alembic()
    with repo.motor.begin() as conexion:
        configuracion.attributes["connection"] = conexion
        command.downgrade(configuracion, "0012")
    tablas = set(inspeccionar(repo.motor).get_table_names())
    assert "programaciones" not in tablas
    assert servicio.detalle_proyecto(proyecto["id"])["nombre"] == proyecto["nombre"]
    with repo.motor.begin() as conexion:
        configuracion.attributes["connection"] = conexion
        command.upgrade(configuracion, "head")
    assert servicio.listar_programaciones(proyecto["id"])["programaciones"] == []
    assert creada["nombre"] == "Diaria"
    repo.cerrar()


def test_borrar_proyecto_borra_sus_programaciones(servicio):
    _crear(servicio)
    servicio.repo.borrar_proyecto(servicio._proyecto_prueba)
    assert servicio.repo.listar_programaciones_activas() == []


# --- Interfaz: pestaña aparte tras Informes -------------------------------


def test_pestana_programar_despues_de_informes_en_nav_y_flechas():
    nav = INTERFAZ.split('<nav class="etapas"')[1].split("</nav>")[0]
    assert nav.index("5 · Dashboard") < nav.index("6 · Programar")
    assert nav.index("6 · Programar") < nav.index("Ajustes y ayuda")
    assert '<button type="button" data-etapa="programar">6 · Programar</button>' in INTERFAZ
    assert 'programar: "6 · Programar"' in INTERFAZ
    orden = INTERFAZ.split("const ORDEN_ETAPAS")[1].split("];")[0]
    assert orden.index('"informes"') < orden.index('"programar"')
    assert orden.index('"programar"') < orden.index('"herramientas"')
    # Sección propia, después de Informes y antes de Ajustes.
    assert INTERFAZ.index('id="etapa-informes"') < INTERFAZ.index('id="etapa-programar"')
    assert INTERFAZ.index('id="etapa-programar"') < INTERFAZ.index('id="etapa-herramientas"')
    assert '<p class="pastilla-etapa">6 · Programar</p>' in INTERFAZ


def test_programar_declara_el_limite_y_no_redirige():
    seccion = INTERFAZ.split('id="etapa-programar"')[1].split('id="etapa-herramientas"')[0]
    assert "segundo plano" in seccion
    assert "etlmaster programador" in seccion
    # G3.2: segundo plano sin ventana; arranque con la sesión, instalador.
    assert "cerrar la ventana no para" in seccion
    assert "instalador" in seccion
    assert "hora del sistema" in seccion
    assert "Ejecutar ahora" in INTERFAZ
    assert "Historial" in INTERFAZ
    # Crear/probar no mueve de pestaña: el JS de Programar no navega.
    js = INTERFAZ.split("/* ---------- 6 · Programar")[1].split("/* ---------- Navegación")[0]
    assert "mostrarEtapa(" not in js
    assert 'if (etapa === "programar") cargarProgramar()' in INTERFAZ
    # La guarda sin proyecto cubre también la etapa 6.
    assert "las etapas 2 a 6" in INTERFAZ
    # Ajustes ya no dice que no se puede usar.
    assert "ya está en «6 · Programar»" in INTERFAZ
    assert "Todavía no se puede usar" not in INTERFAZ


def test_programar_objetivos_44_y_estados_con_palabras():
    assert "#formulario-programacion input,#formulario-programacion select{" in INTERFAZ
    assert "min-height:44px;width:min(100%,26rem)" in INTERFAZ
    assert '"Estado: ' in INTERFAZ or "Estado: " in INTERFAZ
    assert "Próxima vez:" in INTERFAZ
    for texto in (
        "Cada día",
        "Cada semana, un día concreto",
        "Cada mes, un día concreto",
        "Día de la semana",
        "Día del mes",
        'id="etiqueta-hora-programacion">Hora</label>',
    ):
        assert texto in INTERFAZ


def test_version_01055_en_todo():
    assert 'version = "0.11.263"' in (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert '__version__ = "0.11.263"' in (RAIZ / "src" / "etlmaster" / "__init__.py").read_text(
        encoding="utf-8"
    )
    assert "## Estado" not in (RAIZ / "README.md").read_text(encoding="utf-8")
    assert "## [0.10.55]" in (RAIZ / "CHANGELOG.md").read_text(encoding="utf-8")
