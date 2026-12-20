"""Corrección QA G1.3 (0.11.239): 1 defecto y 3 parciales.

Tope de duración atómico al registrar y entre fuentes, textos
honestos y temporizador que no finge detención; un solo
reintento por pasada y solo por conexión real; NaN/infinito
rechazados; archivo corrupto sin causa afirmada ni doble punto;
edición durante registro omite retirando cargas y durante
ejecución se declara sin pisarla; dos programaciones con la
misma hora prevista no traen dos veces en revisiones separadas.
"""

import math
import time as _time
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from tests.test_programacion_g11_ruta_vigilada import (
    FILAS4,
    _conectar,
    _ejecutar_ahora,
    _programacion,
    _proyecto_excel,
    _suma,
    _xlsx,
)

from etlmaster import __version__
from etlmaster.aplicacion import Servicio
from etlmaster.persistencia import crear_repositorio

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
AHORA = datetime(2026, 12, 19, 10, 0, tzinfo=UTC)


@pytest.fixture()
def entorno(tmp_path):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/g13c.db")
    dormidas = []
    reloj_mono = {"t": 1000.0}
    servicio = Servicio(
        repo, retencion_cargas=0, reloj=lambda: AHORA,
        notificador=lambda titulo, mensaje: {
            "intentada": True, "entregada": True, "motivo": ""},
        dormir_pasada=lambda segundos: dormidas.append(segundos),
        reloj_monotonico=lambda: reloj_mono["t"])
    yield servicio, dormidas, reloj_mono
    repo.cerrar()


def _hechos_pasada(servicio, pid):
    return [
        hecho for hecho in servicio.listar_registro(pid)["hechos"]
        if hecho["tipo"] == "pasada_programada"
    ]


def _editar_flujo(servicio, pid):
    nodos, conexiones = servicio.repo.cargar_flujo(pid)
    for nodo in nodos:
        if nodo.tipo == "salida":
            nodo.parametros = {"marca_persona": True}
    servicio.repo.guardar_flujo(pid, nodos, conexiones)


def _marca_persona(servicio, pid):
    nodos, _c = servicio.repo.cargar_flujo(pid)
    return any(nodo.parametros.get("marca_persona") for nodo in nodos)


def _proyecto_dos_fuentes(servicio, tmp_path):
    pid, fuente1, _sid, ruta = _proyecto_excel(servicio, tmp_path)
    fuente2 = servicio.subir_fuente(
        pid, "ventas2.xlsx", _xlsx([
            {"fecha": "2026-12-01", "importe": 1},
            {"fecha": "2026-12-02", "importe": 2},
            {"fecha": "2026-12-03", "importe": 3},
        ]))
    salida_id = _conectar(servicio, pid, [fuente1, fuente2["id"]])
    servicio.ejecutar_transformacion(pid)
    return pid, [fuente1, fuente2["id"]], salida_id, ruta


def test_version_y_textos_correccion(entorno, tmp_path):
    servicio, _d, _r = entorno
    assert __version__ == "0.11.263"
    assert 'version = "0.11.263"' in (
        RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.263" in HTML
    pid, _fid, _sid, _ruta = _proyecto_excel(servicio, tmp_path)
    datos = servicio.listar_programaciones(pid)
    assert "una sola vez en toda la pasada" in datos["que_hace"]
    assert "misma hora prevista no traen dos veces" in datos["que_hace"]
    assert "aunque se revisen por separado" in datos["que_hace"]
    assert "entre fuentes" in datos["que_hace"]
    assert "entre registros de carga" in datos["que_hace"]
    assert "durante la ejecución ya empezada" in datos["que_hace"]


def test_reintento_una_sola_vez_en_toda_la_pasada(entorno, tmp_path):
    servicio, dormidas, _r = entorno
    pid, fuente_ids, _sid, _ruta = _proyecto_dos_fuentes(
        servicio, tmp_path)
    llamadas = []

    def sin_conexion(fuente, contrasena):
        llamadas.append(fuente.id)
        raise ValueError(
            "No se ha podido conectar con esa dirección. Comprueba "
            "que hay conexión a internet.")

    servicio._clase_pasada = lambda fuente: "directa"
    servicio._leer_origen_conectado = sin_conexion
    programacion = _programacion(servicio, pid)
    _datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    # Primera fuente: intento + único reintento. Segunda: un intento.
    assert len(llamadas) == 3
    assert llamadas.count(fuente_ids[0]) == 2
    assert llamadas.count(fuente_ids[1]) == 1
    assert dormidas == [30]
    assert vez["estado"] == "con_error"
    pasos = "\n".join(vez["pasos"])
    assert pasos.count("Reintento:") == 1
    assert "único reintento de la pasada ya se usó" in pasos


@pytest.mark.parametrize("error", [
    KeyError("clave"),
    ValueError(
        "El servidor de esa dirección ha fallado. Inténtalo de "
        "nuevo dentro de un rato."),
    ValueError(
        "No se ha podido conectar con PostgreSQL. Comprueba el "
        "servidor, el puerto, la base de datos, el usuario y la "
        "contraseña, y vuelve a intentarlo."),
])
def test_solo_conexion_real_reintenta(entorno, tmp_path, error):
    servicio, dormidas, _r = entorno
    pid, fuente_id, _sid, _ruta = _proyecto_excel(servicio, tmp_path)
    llamadas = []

    def falla(fuente, contrasena):
        llamadas.append(fuente.id)
        raise error

    servicio._clase_pasada = lambda fuente: "directa"
    servicio._leer_origen_conectado = falla
    programacion = _programacion(servicio, pid)
    _datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert llamadas == [fuente_id]
    assert dormidas == []
    pasos = "\n".join(vez["pasos"])
    assert "Reintento:" not in pasos
    if isinstance(error, KeyError):
        assert "ha fallado la conexión" not in pasos
        assert "no consta la causa" in pasos


@pytest.mark.parametrize("error", [
    ConnectionError("caída"),
    ValueError(
        "No se puede llegar a db.local:5432. Comprueba que la base "
        "de datos está en marcha y que el servidor y el puerto "
        "son correctos."),
])
def test_conexion_real_si_reintenta(entorno, tmp_path, error):
    servicio, dormidas, _r = entorno
    pid, fuente_id, _sid, _ruta = _proyecto_excel(servicio, tmp_path)
    llamadas = []

    def falla(fuente, contrasena):
        llamadas.append(fuente.id)
        raise error

    servicio._clase_pasada = lambda fuente: "directa"
    servicio._leer_origen_conectado = falla
    programacion = _programacion(servicio, pid)
    _datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert llamadas == [fuente_id, fuente_id]
    assert dormidas == [30]
    assert "fallo de conexión al traerla" in "\n".join(vez["pasos"])


@pytest.mark.parametrize("campo,valor", [
    ("espera_reintento_pasada_segundos", math.nan),
    ("espera_reintento_pasada_segundos", math.inf),
    ("duracion_maxima_pasada_segundos", math.nan),
    ("duracion_maxima_pasada_segundos", math.inf),
    ("duracion_maxima_pasada_segundos", 0),
    ("espera_reintento_pasada_segundos", -1),
])
def test_espera_y_tope_finitos(entorno, campo, valor):
    servicio, _d, _r = entorno
    with pytest.raises(ValueError):
        Servicio(servicio.repo, **{campo: valor})


def test_corrupto_permanente_causa_honesta_sin_doble_punto(
        entorno, tmp_path):
    servicio, dormidas, _r = entorno
    pid, fuente_id, salida_id, ruta = _proyecto_excel(
        servicio, tmp_path)
    ruta.write_bytes(b"esto ya no es un excel")
    programacion = _programacion(servicio, pid)
    _datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert dormidas == [30]
    assert vez["estado"] == "con_error"
    pasos = "\n".join(vez["pasos"])
    assert "no consta que esa fuera la causa" in pasos
    assert "no consta cuál de las dos" in pasos
    assert "(conexión o archivo bloqueado" not in pasos
    assert ".." not in pasos
    assert _suma(servicio, pid, salida_id) == (60, 3)
    assert len(servicio.repo.listar_cargas(fuente_id)) == 1


def test_tope_registrando_retira_carga_y_registro_honesto(
        entorno, tmp_path):
    servicio, _d, reloj_mono = entorno
    pid, fuente_id, salida_id, ruta = _proyecto_excel(
        servicio, tmp_path)
    ruta.write_bytes(_xlsx(FILAS4))
    registrar_real = servicio._registrar_carga_conectada

    def registrar_lento(*args, **kwargs):
        resultado = registrar_real(*args, **kwargs)
        reloj_mono["t"] += 4000
        return resultado

    servicio._registrar_carga_conectada = registrar_lento
    programacion = _programacion(servicio, pid)
    _datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "con_error"
    pasos = "\n".join(vez["pasos"])
    assert "tope de duración" in pasos
    assert "retirado cualquier carga nueva" in pasos
    assert "ninguna renovada queda vigente" in pasos
    assert "resultado anterior se conserva" in pasos
    assert _suma(servicio, pid, salida_id) == (60, 3)
    assert len(servicio.repo.listar_cargas(fuente_id)) == 1
    hechos = _hechos_pasada(servicio, pid)
    assert len(hechos) == 1
    assert "retirado cualquier carga nueva" in hechos[0]["texto"]
    assert "no se ha importado ninguna fuente" not in hechos[0]["texto"]


def test_tope_entre_fuentes_no_trae_la_segunda(entorno, tmp_path):
    servicio, _d, reloj_mono = entorno
    servicio.duracion_maxima_pasada_segundos = 10
    pid, fuente_ids, _sid, _ruta = _proyecto_dos_fuentes(
        servicio, tmp_path)
    llamadas = []

    def leer_lento(fuente, contrasena):
        llamadas.append(fuente.id)
        reloj_mono["t"] += 11
        return ["fecha", "importe"], list(FILAS4), {}

    servicio._clase_pasada = lambda fuente: "directa"
    servicio._leer_origen_conectado = leer_lento
    programacion = _programacion(servicio, pid)
    _datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert llamadas == [fuente_ids[0]]
    assert vez["estado"] == "con_error"
    pasos = "\n".join(vez["pasos"])
    assert "tope de duración" in pasos
    assert "no se han traído en esta pasada" in pasos
    for fuente_id in fuente_ids:
        assert len(servicio.repo.listar_cargas(fuente_id)) == 1


def test_temporizador_salta_pero_ejecucion_completa_no_finge(
        entorno, tmp_path):
    servicio, _d, _r = entorno
    servicio._reloj_monotonico = _time.monotonic
    servicio.duracion_maxima_pasada_segundos = 0.5
    pid, _fid, salida_id, ruta = _proyecto_excel(servicio, tmp_path)
    ruta.write_bytes(_xlsx(FILAS4))

    def ejecutar_completa(proyecto_id, _registro_previo=None,
                          _desde_programacion=False):
        _registro_previo["detener"].wait(timeout=5)
        return {
            "resumen": "Ejecución completa: 1 salida al día.",
            "ejecucion": {"estado": "completada"},
        }

    servicio.ejecutar_transformacion = ejecutar_completa
    programacion = _programacion(servicio, pid)
    _datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "terminada"
    pasos = "\n".join(vez["pasos"])
    assert "no se detuvo ningún paso por el tope" in pasos
    assert "se detuvo entre pasos; los pasos que faltaban" not in pasos


def test_edicion_durante_registro_omite_sin_pisar(entorno, tmp_path):
    servicio, _d, _r = entorno
    pid, fuente_id, salida_id, ruta = _proyecto_excel(
        servicio, tmp_path)
    ruta.write_bytes(_xlsx(FILAS4))
    registrar_real = servicio._registrar_carga_conectada

    def registrar_y_editar(*args, **kwargs):
        resultado = registrar_real(*args, **kwargs)
        _editar_flujo(servicio, pid)
        return resultado

    servicio._registrar_carga_conectada = registrar_y_editar
    programacion = _programacion(servicio, pid)
    _datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "omitida"
    pasos = "\n".join(vez["pasos"])
    assert "manda tu edición" in pasos
    assert "retirado cualquier carga nueva" in pasos
    assert _suma(servicio, pid, salida_id) == (60, 3)
    assert len(servicio.repo.listar_cargas(fuente_id)) == 1
    assert _marca_persona(servicio, pid)
    hechos = _hechos_pasada(servicio, pid)
    assert "edición queda intacta" in hechos[0]["texto"]


def test_edicion_durante_ejecucion_declara_sin_pisar(
        entorno, tmp_path):
    servicio, _d, _r = entorno
    pid, fuente_id, salida_id, ruta = _proyecto_excel(
        servicio, tmp_path)
    ruta.write_bytes(_xlsx(FILAS4))
    ejecutar_real = servicio.ejecutar_transformacion

    def ejecutar_y_editar(*args, **kwargs):
        _editar_flujo(servicio, pid)
        return ejecutar_real(*args, **kwargs)

    servicio.ejecutar_transformacion = ejecutar_y_editar
    programacion = _programacion(servicio, pid)
    _datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "terminada"
    pasos = "\n".join(vez["pasos"])
    assert "Edición durante la ejecución" in pasos
    assert "manda tu edición" in pasos
    assert "no incluyen tu cambio" in pasos
    assert _suma(servicio, pid, salida_id) == (100, 4)
    assert len(servicio.repo.listar_cargas(fuente_id)) == 2
    assert _marca_persona(servicio, pid)
    hechos = _hechos_pasada(servicio, pid)
    assert "flujo anterior" in hechos[0]["texto"]
    assert "no se ha pisado" in hechos[0]["texto"]


def test_ejecucion_falla_tras_registrar_registro_honesto(
        entorno, tmp_path):
    servicio, _d, _r = entorno
    pid, fuente_id, salida_id, ruta = _proyecto_excel(
        servicio, tmp_path)
    ruta.write_bytes(_xlsx(FILAS4))

    def ejecutar_falla(*args, **kwargs):
        raise ValueError("La ejecución ha fallado en un paso.")

    servicio.ejecutar_transformacion = ejecutar_falla
    programacion = _programacion(servicio, pid)
    _datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "con_error"
    assert len(servicio.repo.listar_cargas(fuente_id)) == 2
    pasos = "\n".join(vez["pasos"])
    assert "cargas nuevas de esta pasada sí quedaron registradas" \
        in pasos
    hechos = _hechos_pasada(servicio, pid)
    assert "quedaron registradas y vigentes" in hechos[0]["texto"]
    assert "no se ha importado ninguna fuente" not in hechos[0]["texto"]


def test_dos_programaciones_revisiones_separadas_misma_prevista(
        entorno, tmp_path):
    servicio, _d, _r = entorno
    pid, fuente_id, salida_id, ruta = _proyecto_excel(
        servicio, tmp_path)
    ruta.write_bytes(_xlsx(FILAS4))
    primera = _programacion(servicio, pid)
    segunda = servicio.crear_programacion(pid, {
        "nombre": "Otra a la misma hora", "frecuencia": "diaria",
        "hora": "07:30"})
    prevista = AHORA - timedelta(seconds=30)
    guardadas = {
        p.id: p for p in servicio.repo.listar_programaciones(pid)}
    servicio.repo.guardar_programacion(replace(
        guardadas[primera["id"]], proxima_en=prevista))
    # En la primera revisión la segunda aún no consta activa.
    servicio.repo.guardar_programacion(replace(
        guardadas[segunda["id"]], activa=False, proxima_en=prevista))
    lecturas = []
    leer_real = servicio._leer_ruta_vigilada

    def leer_contando(fuente):
        lecturas.append(fuente.id)
        return leer_real(fuente)

    servicio._leer_ruta_vigilada = leer_contando
    cerradas = servicio.revisar_programaciones(AHORA)
    assert [vez["estado"] for vez in cerradas] == ["terminada"]
    # Revisión separada, 30 s después, misma hora prevista.
    actual = next(
        p for p in servicio.repo.listar_programaciones(pid)
        if p.id == segunda["id"])
    servicio.repo.guardar_programacion(replace(
        actual, activa=True, proxima_en=prevista))
    cerradas = servicio.revisar_programaciones(
        AHORA + timedelta(seconds=30))
    assert [vez["estado"] for vez in cerradas] == ["omitida"]
    pasos = "\n".join(cerradas[0]["pasos"])
    assert "misma hora prevista" in pasos
    assert "no se trae dos veces" in pasos
    assert lecturas == [fuente_id]
    assert _suma(servicio, pid, salida_id) == (100, 4)
    assert len(servicio.repo.listar_cargas(fuente_id)) == 2
