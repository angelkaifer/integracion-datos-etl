"""G2.1 horarios de empresa (0.11.240, corrección 0.11.242).

Matriz G2.1: 1) laborables L-V con próxima correcta en fin de
semana y cambio de hora, descripción en llano; 2) varias horas el
mismo día en la misma programación, próxima e historial por vez y
sin doble traída a la misma hora prevista; 3) compatibilidad con lo
guardado antes (una sola hora, sin horas_json) y migración,
editar/pausar; 4) UI Programar declara las opciones con objetivos
accesibles, sin visual nuevo; 5) omitidas con la app cerrada
cuentan bien las veces laborables y de varias horas; 6) vecinos
hora del sistema, cambio de hora y mensual intactos.
"""

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from tests.test_programacion_g11_ruta_vigilada import (
    _proyecto_excel,
    _suma,
)

from etlmaster import __version__
from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.persistencia import crear_repositorio
from etlmaster.programacion import MAX_HORAS_DIA, Horario, proxima_ejecucion

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
MADRID = ZoneInfo("Europe/Madrid")
# Viernes 18/12/2026 06:00 en Madrid (05:00 UTC), antes de las 07:30.
VIERNES_TEMPRANO = datetime(2026, 12, 18, 5, 0, tzinfo=UTC)


@pytest.fixture()
def entorno(tmp_path):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/g21.db")
    reloj = {"ahora": VIERNES_TEMPRANO}
    servicio = Servicio(
        repo, retencion_cargas=0, reloj=lambda: reloj["ahora"],
        zona_programar=MADRID,
        notificador=lambda titulo, mensaje: {
            "intentada": True, "entregada": True, "motivo": ""},
        dormir_pasada=lambda segundos: None)
    yield servicio, reloj
    repo.cerrar()


def _crear(servicio, pid, **cambios):
    datos = {
        "nombre": "Ventas de la empresa", "frecuencia": "laborables",
        "hora": "07:30", "horas": ["07:30", "14:00"],
    }
    datos.update(cambios)
    return servicio.crear_programacion(pid, datos)


# --- 1 y 2: dominio, próxima y descripción -------------------------------


def test_version():
    assert __version__ == "0.11.263"
    assert 'version = "0.11.263"' in (RAIZ / "pyproject.toml").read_text(
        encoding="utf-8")
    assert "dashboard.js?v=0.11.263" in HTML


def test_laborables_descripcion_y_fin_de_semana():
    horario = Horario("laborables", 7, 30, horas=[(14, 0), (7, 30)])
    assert horario.descripcion(MADRID) == (
        "De lunes a viernes a las 07:30 y a las 14:00, "
        "hora del sistema (Europe/Madrid)")
    # Viernes antes de la primera: hoy a las 07:30 Madrid.
    assert proxima_ejecucion(horario, VIERNES_TEMPRANO, MADRID) == (
        datetime(2026, 12, 18, 6, 30, tzinfo=UTC))
    # Viernes entre horas: hoy a las 14:00 Madrid.
    assert proxima_ejecucion(
        horario, datetime(2026, 12, 18, 7, 0, tzinfo=UTC), MADRID) == (
        datetime(2026, 12, 18, 13, 0, tzinfo=UTC))
    # Viernes tras la última: lunes 07:30, sábado y domingo no toca.
    assert proxima_ejecucion(
        horario, datetime(2026, 12, 18, 13, 0, tzinfo=UTC), MADRID) == (
        datetime(2026, 12, 21, 6, 30, tzinfo=UTC))
    # Sábado y domingo: lunes.
    for dia in (19, 20):
        assert proxima_ejecucion(
            horario, datetime(2026, 12, dia, 5, 0, tzinfo=UTC), MADRID) == (
            datetime(2026, 12, 21, 6, 30, tzinfo=UTC))
    # Una sola hora laborables también salta el fin de semana.
    assert Horario("laborables", 7, 30).descripcion(MADRID).startswith(
        "De lunes a viernes a las 07:30,")


def test_laborables_cambio_de_hora():
    horario = Horario("laborables", 7, 30)
    # Primavera: viernes 26/03/2027 tras la hora -> lunes 29 ya en
    # horario de verano, 07:30 de pared = 05:30 UTC.
    assert proxima_ejecucion(
        horario, datetime(2027, 3, 26, 7, 0, tzinfo=UTC), MADRID) == (
        datetime(2027, 3, 29, 5, 30, tzinfo=UTC))
    # Otoño: viernes 23/10/2026 tras la hora -> lunes 26 ya en
    # horario de invierno, 07:30 de pared = 06:30 UTC.
    assert proxima_ejecucion(
        horario, datetime(2026, 10, 23, 6, 0, tzinfo=UTC), MADRID) == (
        datetime(2026, 10, 26, 6, 30, tzinfo=UTC))


def test_varias_horas_orden_sin_repetir_y_vecinos():
    horario = Horario(
        "diaria", 14, 0, horas=[(14, 0), (7, 30), (14, 0), (11, 0)])
    assert horario.horas_texto == ["07:30", "11:00", "14:00"]
    assert horario.hora_texto == "07:30"
    assert horario.descripcion(MADRID) == (
        "Cada día a las 07:30, a las 11:00 y a las 14:00, "
        "hora del sistema (Europe/Madrid)")
    # Semanal y mensual también admiten varias horas el mismo día.
    semanal = Horario("semanal", 9, 0, dia_semana=0, horas=[(9, 0), (18, 0)])
    assert proxima_ejecucion(
        semanal, datetime(2026, 12, 21, 9, 0, tzinfo=UTC), MADRID) == (
        datetime(2026, 12, 21, 17, 0, tzinfo=UTC))
    mensual = Horario("mensual", 8, 0, dia_mes=31, horas=[(8, 0), (20, 0)])
    # Febrero corto: último día, segunda hora.
    assert proxima_ejecucion(
        mensual, datetime(2027, 2, 28, 8, 0, tzinfo=UTC), MADRID) == (
        datetime(2027, 2, 28, 19, 0, tzinfo=UTC))
    with pytest.raises(ValueError, match="Como mucho"):
        Horario("diaria", 0, 0, horas=[
            (hora, minuto) for hora in range(24)
            for minuto in (0, 15, 30)][:MAX_HORAS_DIA + 1])
    with pytest.raises(ValueError):
        Horario("laborables", 7, 30, horas=[(25, 0)])


# --- 2, 3 y 5: servicio, historial por vez, omitidas ---------------------


def test_crear_editar_pausar_laborables_varias_horas(entorno):
    servicio, reloj = entorno
    pid = servicio.crear_proyecto("Tienda")["id"]
    creada = _crear(servicio, pid)
    assert creada["frecuencia"] == "laborables"
    assert creada["horas"] == ["07:30", "14:00"]
    assert creada["hora"] == "07:30"
    assert creada["proxima_texto"].startswith("viernes 18/12/2026 a las 07:30")
    # Editar a una sola hora diaria: compatible con lo de antes.
    editada = servicio.editar_programacion(pid, creada["id"], {
        "nombre": "Ventas", "frecuencia": "diaria", "hora": "09:00"})
    assert editada["horas"] == ["09:00"]
    assert editada["descripcion"].startswith("Cada día a las 09:00")
    # Volver a laborables y pausar en viernes: al activar el sábado,
    # la próxima es el lunes, sin omitidas por la pausa.
    servicio.editar_programacion(pid, creada["id"], {
        "nombre": "Ventas", "frecuencia": "laborables",
        "hora": "07:30", "horas": ["14:00", "07:30", "14:00"]})
    pausada = servicio.activar_programacion(pid, creada["id"], False)
    assert pausada["proxima_en"] is None
    reloj["ahora"] = datetime(2026, 12, 19, 10, 0, tzinfo=UTC)  # sábado
    activada = servicio.activar_programacion(pid, creada["id"], True)
    assert activada["horas"] == ["07:30", "14:00"]
    assert activada["proxima_texto"].startswith("lunes 21/12/2026 a las 07:30")
    assert activada["historial"] == []


def test_varias_horas_historial_por_vez_sin_doble(entorno, tmp_path):
    servicio, _reloj = entorno
    pid, _fid, salida_id, _ruta = _proyecto_excel(servicio, tmp_path)
    creada = _crear(servicio, pid)
    # Primera vez del viernes.
    cerradas = servicio.revisar_programaciones(
        datetime(2026, 12, 18, 6, 31, tzinfo=UTC))
    assert [c["estado"] for c in cerradas] == ["terminada"]
    datos = servicio.listar_programaciones(pid)
    programacion = datos["programaciones"][0]
    assert programacion["proxima_texto"].startswith(
        "viernes 18/12/2026 a las 14:00")
    # Revisar otra vez sin que toque la segunda no repite la primera.
    assert servicio.revisar_programaciones(
        datetime(2026, 12, 18, 7, 0, tzinfo=UTC)) == []
    # Segunda vez del mismo día: historial propio por vez.
    cerradas = servicio.revisar_programaciones(
        datetime(2026, 12, 18, 13, 1, tzinfo=UTC))
    assert [c["estado"] for c in cerradas] == ["terminada"]
    programacion = servicio.listar_programaciones(pid)["programaciones"][0]
    previstas = [v["prevista_texto"] for v in programacion["historial"]]
    assert len(previstas) == 2 and previstas[0] != previstas[1]
    assert programacion["proxima_texto"].startswith(
        "lunes 21/12/2026 a las 07:30")
    assert _suma(servicio, pid, salida_id) == (60, 3)
    assert creada["id"] == programacion["id"]


def test_dos_programaciones_misma_prevista_no_traen_dos_veces(
        entorno, tmp_path):
    servicio, _reloj = entorno
    pid, _fid, salida_id, _ruta = _proyecto_excel(servicio, tmp_path)
    _crear(servicio, pid, nombre="Primera")
    _crear(servicio, pid, nombre="Segunda")
    cerradas = servicio.revisar_programaciones(
        datetime(2026, 12, 18, 6, 31, tzinfo=UTC))
    assert sorted(c["estado"] for c in cerradas) == ["omitida", "terminada"]
    assert _suma(servicio, pid, salida_id) == (60, 3)


def test_omitidas_app_cerrada_cuentan_laborables_y_horas(entorno):
    servicio, _reloj = entorno
    pid = servicio.crear_proyecto("Tienda")["id"]
    _crear(servicio, pid)
    # App cerrada desde el viernes temprano hasta el lunes a las
    # 15:00 de Madrid: tocaba vie 07:30, vie 14:00, lun 07:30 y
    # lun 14:00 (sábado y domingo no cuentan) = 4 veces.
    cerradas = servicio.revisar_programaciones(
        datetime(2026, 12, 21, 14, 0, tzinfo=UTC), al_arrancar=True)
    assert len(cerradas) == 1
    assert cerradas[0]["estado"] == "omitida"
    assert "Tocaba 4 veces en ese tiempo" in cerradas[0]["error"]
    programacion = servicio.listar_programaciones(pid)["programaciones"][0]
    assert programacion["proxima_texto"].startswith(
        "martes 22/12/2026 a las 07:30")


# --- 3: compatibilidad guardada, migración, archivo de proyecto ----------


def test_fila_antigua_sin_horas_y_migracion(tmp_path):
    ruta_db = tmp_path / "antigua.db"
    conexion = sqlite3.connect(ruta_db)
    conexion.executescript(
        """
        CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL);
        INSERT INTO alembic_version VALUES ('0024');
        CREATE TABLE programaciones (
            id VARCHAR PRIMARY KEY, proyecto_id VARCHAR NOT NULL,
            nombre VARCHAR NOT NULL, frecuencia VARCHAR NOT NULL,
            hora INTEGER NOT NULL, minuto INTEGER NOT NULL,
            dia_semana INTEGER, dia_mes INTEGER,
            activa INTEGER NOT NULL DEFAULT 1,
            creada_en VARCHAR NOT NULL, proxima_en VARCHAR,
            ultima_en VARCHAR, orden INTEGER NOT NULL);
        INSERT INTO programaciones VALUES (
            'prog-vieja', 'proy-1', 'La de siempre', 'diaria', 7, 30,
            NULL, NULL, 1, '2026-12-01T06:30:00+00:00',
            '2026-12-22T06:30:00+00:00', NULL, 1);
        """)
    conexion.commit()
    conexion.close()
    repo = crear_repositorio(f"sqlite:///{ruta_db}")
    try:
        guardadas = repo.listar_programaciones("proy-1")
        assert len(guardadas) == 1
        assert guardadas[0].horario.horas_texto == ["07:30"]
        assert guardadas[0].horario.frecuencia == "diaria"
        columnas = {
            fila[1] for fila in sqlite3.connect(ruta_db).execute(
                "PRAGMA table_info(programaciones)")}
        assert "horas_json" in columnas
        # Guardar de nuevo ya escribe las horas y se releen igual.
        repo.guardar_programacion(guardadas[0])
        assert repo.listar_programaciones("proy-1")[0].horario.horas_texto == [
            "07:30"]
    finally:
        repo.cerrar()


def test_api_y_archivo_de_proyecto(entorno):
    servicio, _reloj = entorno
    pid = servicio.crear_proyecto("Tienda")["id"]
    cliente = TestClient(crear_app(servicio))
    respuesta = cliente.post(
        f"/api/proyectos/{pid}/programaciones", json={
            "nombre": "Empresa", "frecuencia": "laborables",
            "hora": "07:30", "horas": ["07:30", "14:00"]})
    assert respuesta.status_code == 201, respuesta.text
    assert respuesta.json()["horas"] == ["07:30", "14:00"]
    # Cliente anterior, solo «hora»: sigue valiendo.
    respuesta = cliente.post(
        f"/api/proyectos/{pid}/programaciones", json={
            "nombre": "La de siempre", "frecuencia": "diaria",
            "hora": "09:00"})
    assert respuesta.status_code == 201, respuesta.text
    assert respuesta.json()["horas"] == ["09:00"]
    # Hora mala en la lista: error en llano, nada guardado a medias.
    respuesta = cliente.post(
        f"/api/proyectos/{pid}/programaciones", json={
            "nombre": "Mala", "frecuencia": "laborables",
            "hora": "07:30", "horas": ["07:30", "tarde"]})
    assert respuesta.status_code == 422, respuesta.text
    assert "HH:MM" in respuesta.text
    # El archivo de proyecto lleva las horas y al importar entran
    # pausadas con su horario entero.
    contenido, _nombre, _tipo = servicio.exportar_proyecto(pid)
    datos = json.loads(contenido)
    por_nombre = {p["nombre"]: p for p in datos["programaciones"]}
    assert por_nombre["Empresa"]["horas"] == ["07:30", "14:00"]
    importado = servicio.importar_proyecto(contenido)
    programaciones = servicio.listar_programaciones(
        importado["id"])["programaciones"]
    empresa = next(p for p in programaciones if p["nombre"] == "Empresa")
    assert empresa["frecuencia"] == "laborables"
    assert empresa["horas"] == ["07:30", "14:00"]
    assert empresa["activa"] is False


# --- 4: UI declara las opciones, objetivos accesibles --------------------


def test_ui_programar_declara_opciones(entorno):
    servicio, _reloj = entorno
    pid = servicio.crear_proyecto("Tienda")["id"]
    que_hace = servicio.listar_programaciones(pid)["que_hace"]
    assert "de lunes a viernes" in que_hace
    assert "varias horas el mismo día" in que_hace
    assert '<option value="laborables">De lunes a viernes</option>' in HTML
    assert 'id="anadir-hora-programacion"' in HTML
    assert "Añadir otra hora el mismo día" in " ".join(HTML.split())
    # Corrección 0.11.242 (parcial QA): el tope de 48 se declara en
    # la ayuda antes de chocar con él y el botón de añadir se apaga
    # al llegar a 48 campos, contando la primera hora.
    assert "Como mucho 48 horas el mismo día" in " ".join(HTML.split())
    assert 'aria-describedby="ayuda-varias-horas-programacion"' in HTML
    assert 'id="ayuda-varias-horas-programacion"' in HTML
    assert "const MAX_HORAS_DIA_PROGRAMACION = 48;" in HTML
    assert "camposHoraProgramacion() >= MAX_HORAS_DIA_PROGRAMACION" in HTML
    assert '$("anadir-hora-programacion").disabled' in HTML
    assert 'id="horas-extra-programacion"' in HTML
    assert "cada\n            hora es una vez" in HTML or (
        "cada hora es una vez" in " ".join(HTML.split()))
    assert "sábado ni el domingo" in " ".join(HTML.split())
    # Objetivos accesibles: etiqueta por hora extra, botón quitar
    # con nombre y foco al añadir; estilos de campo/botón de siempre.
    assert 'etiqueta.textContent = "Otra hora el mismo día"' in HTML
    assert '"Quitar la hora "' in HTML
    assert "const campo = anadirHoraExtraProgramacion();" in HTML
    assert "if (campo) campo.focus();" in HTML
    assert "#formulario-programacion input" in HTML
    assert "min-height:44px" in HTML
    # Resumen y datos del formulario con todas las horas.
    assert "horasFormularioProgramacion" in HTML
    assert '"De lunes a viernes"' in HTML


# --- Corrección 0.11.242: horas_json corrupta y revisión robusta --------


def _corromper(tmp_path, programacion_id, columna, valor):
    conexion = sqlite3.connect(tmp_path / "g21.db")
    conexion.execute(
        f"UPDATE programaciones SET {columna} = ? WHERE id = ?",
        (valor, programacion_id))
    conexion.commit()
    conexion.close()


@pytest.mark.parametrize("horas_json", [
    '["99:99"]', '["07:60"]', '["24:00"]', '["-1:00"]', '["07:-5"]',
    '["07:30", "99:99"]', '["07:30:00"]', "[730]", "no-es-json",
    "[]", '"07:30"', json.dumps([
        f"{hora:02d}:{minuto:02d}" for hora in range(24)
        for minuto in (0, 15, 30)][:MAX_HORAS_DIA + 1]),
])
def test_horas_json_corrupta_cae_a_la_primera_hora(
        entorno, tmp_path, horas_json):
    # Defecto QA 0.11.242: fuera de rango tumbaba listar en vez de
    # caer a la primera hora guardada en hora/minuto.
    servicio, _reloj = entorno
    pid = servicio.crear_proyecto("Tienda")["id"]
    creada = _crear(servicio, pid)
    _corromper(tmp_path, creada["id"], "horas_json", horas_json)
    guardadas = servicio.repo.listar_programaciones(pid)
    assert guardadas[0].horario.horas == ((7, 30),)
    assert guardadas[0].horario.horas_texto == ["07:30"]
    listadas = servicio.listar_programaciones(pid)["programaciones"]
    assert listadas[0]["horas"] == ["07:30"]
    assert listadas[0]["hora"] == "07:30"


def test_revision_con_horas_json_corrupta_ejecuta_la_primera_hora(
        entorno, tmp_path):
    servicio, _reloj = entorno
    pid, _fid, salida_id, _ruta = _proyecto_excel(servicio, tmp_path)
    creada = _crear(servicio, pid)
    _corromper(tmp_path, creada["id"], "horas_json", '["99:99"]')
    cerradas = servicio.revisar_programaciones(
        datetime(2026, 12, 18, 6, 31, tzinfo=UTC))
    assert [c["estado"] for c in cerradas] == ["terminada"]
    assert _suma(servicio, pid, salida_id) == (60, 3)
    # Con la lista rota manda solo la primera hora: la próxima es el
    # lunes a las 07:30, no el viernes a las 14:00.
    programacion = servicio.listar_programaciones(pid)["programaciones"][0]
    assert programacion["proxima_texto"].startswith(
        "lunes 21/12/2026 a las 07:30")


def test_revision_robusta_otra_fila_corrupta_no_bloquea(entorno, tmp_path):
    servicio, _reloj = entorno
    pid, _fid, salida_id, _ruta = _proyecto_excel(servicio, tmp_path)
    _crear(servicio, pid)
    otro_pid = servicio.crear_proyecto("Otra tienda")["id"]
    corrupta = _crear(servicio, otro_pid, nombre="Corrupta")
    _corromper(tmp_path, corrupta["id"], "hora", 99)
    # La fila ilegible se salta en la revisión; la buena ejecuta.
    activas = servicio.repo.listar_programaciones_activas()
    assert [p.id for p in activas] != [corrupta["id"]]
    assert corrupta["id"] not in [p.id for p in activas]
    cerradas = servicio.revisar_programaciones(
        datetime(2026, 12, 18, 6, 31, tzinfo=UTC))
    assert [c["estado"] for c in cerradas] == ["terminada"]
    assert _suma(servicio, pid, salida_id) == (60, 3)


def test_ilegible_mismo_proyecto_no_bloquea_y_se_puede_borrar(
        entorno, tmp_path):
    """D1' QA 0.11.242: frecuencia inventada en el mismo proyecto."""
    servicio, _reloj = entorno
    pid, _fid, salida_id, _ruta = _proyecto_excel(servicio, tmp_path)
    buena = _crear(servicio, pid, nombre="Buena")
    corrupta = _crear(servicio, pid, nombre="Corrupta")
    _corromper(tmp_path, corrupta["id"], "frecuencia", "inventada")
    # El listado del proyecto no lanza: salta la ilegible y la
    # declara con nombre y texto en llano para poder borrarla.
    assert [p.id for p in servicio.repo.listar_programaciones(pid)] == [
        buena["id"]]
    datos = servicio.listar_programaciones(pid)
    assert [p["id"] for p in datos["programaciones"]] == [buena["id"]]
    assert datos["programaciones_ilegibles"] == [{
        "id": corrupta["id"], "nombre": "Corrupta",
        "texto": datos["programaciones_ilegibles"][0]["texto"]}]
    assert "no se puede leer" in datos["programaciones_ilegibles"][0]["texto"]
    assert "no bloquea" in datos["programaciones_ilegibles"][0]["texto"]
    # La UI la pinta declarada con el mismo botón Eliminar.
    assert "programaciones_ilegibles" in HTML
    # La buena ejecuta a su hora pese a la corrupta del proyecto.
    cerradas = servicio.revisar_programaciones(
        datetime(2026, 12, 18, 6, 31, tzinfo=UTC))
    assert [c["estado"] for c in cerradas] == ["terminada"]
    assert _suma(servicio, pid, salida_id) == (60, 3)
    # Borrar la corrupta desde el servicio (la vía de la UI) sale
    # del bloqueo sin tocar la buena.
    respuesta = servicio.borrar_programacion(pid, corrupta["id"])
    assert respuesta["ok"] is True
    assert "Corrupta" in respuesta["mensaje"]
    datos = servicio.listar_programaciones(pid)
    assert [p["id"] for p in datos["programaciones"]] == [buena["id"]]
    assert datos["programaciones_ilegibles"] == []


def test_borrar_ilegible_de_otro_proyecto_o_inventada_falla(
        entorno, tmp_path):
    servicio, _reloj = entorno
    pid = servicio.crear_proyecto("Tienda")["id"]
    otro_pid = servicio.crear_proyecto("Otra tienda")["id"]
    corrupta = _crear(servicio, otro_pid, nombre="Corrupta")
    _corromper(tmp_path, corrupta["id"], "hora", 99)
    # Ni la ilegible de otro proyecto ni una id inventada se borran
    # desde este proyecto.
    with pytest.raises(ValueError, match="no existe"):
        servicio.borrar_programacion(pid, corrupta["id"])
    with pytest.raises(ValueError, match="no existe"):
        servicio.borrar_programacion(pid, "no-existe")
    assert servicio.listar_programaciones(
        otro_pid)["programaciones_ilegibles"][0]["id"] == corrupta["id"]


def test_revision_robusta_si_el_listado_de_activas_falla(entorno):
    servicio, _reloj = entorno
    pid = servicio.crear_proyecto("Tienda")["id"]
    _crear(servicio, pid)

    def listar_roto():
        raise RuntimeError("listado roto")

    servicio.repo.listar_programaciones_activas = listar_roto
    assert servicio.revisar_programaciones(
        datetime(2026, 12, 18, 6, 31, tzinfo=UTC)) == []
