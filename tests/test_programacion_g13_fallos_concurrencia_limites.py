"""G1.3 programación automática (0.11.239): fallos y límites.

Matriz G1.3: 1 reintento acotado solo al traer (conexión o
archivo bloqueado/a medio guardar, espera declarada testeable
sin esperas reales, nunca escritura/ejecución empezada, consta
en historial, completa o nada + aviso/notificación), concurrencia
manda la persona y sin doble traída, límites F8 desatendidos
declarados sin totales fingidos, PC apagado omitida declarada,
tope de duración entre pasos y fallo de una sin tumbar otra.
"""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from tests.test_programacion_g11_ruta_vigilada import (
    FILAS3,
    FILAS4,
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
    repo = crear_repositorio(f"sqlite:///{tmp_path}/g13.db")
    dormidas = []
    notificaciones = []
    reloj_mono = {"t": 1000.0}

    def notificador(titulo, mensaje):
        notificaciones.append((titulo, mensaje))
        return {"intentada": True, "entregada": True, "motivo": ""}

    servicio = Servicio(
        repo, retencion_cargas=0, reloj=lambda: AHORA,
        notificador=notificador,
        dormir_pasada=lambda segundos: dormidas.append(segundos),
        reloj_monotonico=lambda: reloj_mono["t"])
    yield servicio, dormidas, notificaciones, reloj_mono
    repo.cerrar()


def _vencer(servicio, pid, programacion_id, prevista):
    actual = next(
        p for p in servicio.repo.listar_programaciones(pid)
        if p.id == programacion_id)
    servicio.repo.guardar_programacion(
        replace(actual, proxima_en=prevista))
    return actual


def _historial(servicio, pid, programacion_id):
    datos = servicio.listar_programaciones(pid)
    programacion = next(
        p for p in datos["programaciones"]
        if p["id"] == programacion_id)
    return datos, programacion


def test_version_y_declaraciones_g13(entorno, tmp_path):
    servicio, _d, _n, _r = entorno
    assert __version__ == "0.11.263"
    assert 'version = "0.11.263"' in (
        RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.263" in HTML
    pid, _fid, _sid, _ruta = _proyecto_excel(servicio, tmp_path)
    datos = servicio.listar_programaciones(pid)
    assert datos["reintento"]["veces"] == 1
    assert datos["reintento"]["espera_segundos"] == 30
    assert "una sola vez en toda la pasada tras esperar 30 segundos" in datos["que_hace"]
    assert "nunca se reintenta una escritura ni una ejecución" \
        in datos["que_hace"]
    assert "manda la persona" in datos["que_hace"]
    assert "sin tocar los cambios sin guardar" in datos["que_hace"]
    assert "no traen dos veces" in datos["que_hace"]
    assert datos["duracion_maxima"]["segundos"] == 3600
    assert "tope de duración" in datos["que_hace"]
    assert "60 minutos" in datos["que_hace"]
    assert "muestra guardada declarada de 1.000" in datos["que_hace"]
    assert "sin fingir totales" in datos["que_hace"]


def test_archivo_a_medio_guardar_reintenta_una_vez(entorno, tmp_path):
    servicio, dormidas, _n, _r = entorno
    pid, fuente_id, salida_id, ruta = _proyecto_excel(servicio, tmp_path)
    # A medio guardar: bytes truncados; al esperar, ya está entero.
    ruta.write_bytes(b"PK\x03\x04truncado")
    dormir_real = servicio._dormir_pasada

    def dormir_y_terminar_de_guardar(segundos):
        dormir_real(segundos)
        ruta.write_bytes(_xlsx(FILAS4))

    servicio._dormir_pasada = dormir_y_terminar_de_guardar
    programacion = _programacion(servicio, pid)
    _datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert dormidas == [30]
    assert vez["estado"] == "terminada"
    pasos = "\n".join(vez["pasos"])
    assert "Reintento:" in pasos
    assert "una sola vez en toda la pasada tras esperar 30 segundos" in pasos
    assert _suma(servicio, pid, salida_id) == (100, 4)
    assert len(servicio.repo.listar_cargas(fuente_id)) == 2


def test_conexion_sigue_fallando_completa_o_nada_y_aviso(
        entorno, tmp_path):
    servicio, dormidas, notificaciones, _r = entorno
    pid, fuente_id, salida_id, _ruta = _proyecto_excel(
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
    datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert llamadas == [fuente_id, fuente_id]
    assert dormidas == [30]
    assert vez["estado"] == "con_error"
    pasos = "\n".join(vez["pasos"])
    assert "Reintento:" in pasos
    assert "siguió fallando: no hay más reintentos" in pasos
    assert "completa o nada" in pasos
    assert _suma(servicio, pid, salida_id) == (60, 3)
    assert len(servicio.repo.listar_cargas(fuente_id)) == 1
    assert datos["aviso_ultima_pasada"] is not None
    assert len(notificaciones) == 1
    assert "notificación del sistema" in pasos
    assert all("correo" not in m for _t, m in notificaciones)


def test_fallo_no_transitorio_no_reintenta(entorno, tmp_path):
    servicio, dormidas, _n, _r = entorno
    pid, fuente_id, _sid, _ruta = _proyecto_excel(servicio, tmp_path)
    llamadas = []

    def no_existe(fuente, contrasena):
        llamadas.append(fuente.id)
        raise ValueError(
            "En esa dirección no hay nada: revisa que sigue "
            "publicada ahí.")

    servicio._clase_pasada = lambda fuente: "directa"
    servicio._leer_origen_conectado = no_existe
    programacion = _programacion(servicio, pid)
    _datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert llamadas == [fuente_id]
    assert dormidas == []
    assert vez["estado"] == "con_error"
    assert "Reintento:" not in "\n".join(vez["pasos"])


def test_persona_ejecutando_manda_y_pasada_omitida(entorno, tmp_path):
    servicio, _d, _n, _r = entorno
    pid, fuente_id, salida_id, ruta = _proyecto_excel(
        servicio, tmp_path)
    ruta.write_bytes(_xlsx(FILAS4))
    programacion = _programacion(servicio, pid)
    _vencer(servicio, pid, programacion["id"],
            AHORA - timedelta(seconds=30))
    servicio._ejecuciones_en_curso[pid] = servicio._registro_en_curso(
        {"tipo": "completa"})
    cerradas = servicio.revisar_programaciones(AHORA)
    assert len(cerradas) == 1
    assert cerradas[0]["estado"] == "omitida"
    pasos = "\n".join(cerradas[0]["pasos"])
    assert "manda la persona" in pasos
    assert "sin pisar su ejecución ni su edición" in pasos
    assert _suma(servicio, pid, salida_id) == (60, 3)
    assert len(servicio.repo.listar_cargas(fuente_id)) == 1
    _datos, guardada = _historial(servicio, pid, programacion["id"])
    assert guardada["proxima_en"] is not None


def test_edicion_guardada_durante_traida_manda(entorno, tmp_path):
    servicio, _d, _n, _r = entorno
    pid, fuente_id, salida_id, ruta = _proyecto_excel(
        servicio, tmp_path)
    ruta.write_bytes(_xlsx(FILAS4))
    leer_real = servicio._leer_ruta_vigilada

    def leer_y_editar(fuente):
        resultado = leer_real(fuente)
        nodos, conexiones = servicio.repo.cargar_flujo(pid)
        for nodo in nodos:
            if nodo.tipo == "salida":
                nodo.parametros = {"marca_persona": True}
        servicio.repo.guardar_flujo(pid, nodos, conexiones)
        return resultado

    servicio._leer_ruta_vigilada = leer_y_editar
    programacion = _programacion(servicio, pid)
    _datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "omitida"
    pasos = "\n".join(vez["pasos"])
    assert "manda tu edición" in pasos
    assert "no se ha registrado ninguna carga" in pasos
    assert _suma(servicio, pid, salida_id) == (60, 3)
    assert len(servicio.repo.listar_cargas(fuente_id)) == 1
    nodos, _c = servicio.repo.cargar_flujo(pid)
    assert any(
        nodo.parametros.get("marca_persona") for nodo in nodos)


def test_dos_programaciones_mismo_proyecto_no_doble_traida(
        entorno, tmp_path):
    servicio, _d, _n, _r = entorno
    pid, fuente_id, salida_id, ruta = _proyecto_excel(
        servicio, tmp_path)
    ruta.write_bytes(_xlsx(FILAS4))
    primera = _programacion(servicio, pid)
    segunda = servicio.crear_programacion(pid, {
        "nombre": "Otra a la misma hora", "frecuencia": "diaria",
        "hora": "07:30"})
    for programacion in (primera, segunda):
        _vencer(servicio, pid, programacion["id"],
                AHORA - timedelta(seconds=30))
    cerradas = servicio.revisar_programaciones(AHORA)
    assert [vez["estado"] for vez in cerradas] == [
        "terminada", "omitida"]
    assert "no se trae dos veces" in "\n".join(cerradas[1]["pasos"])
    assert _suma(servicio, pid, salida_id) == (100, 4)
    assert len(servicio.repo.listar_cargas(fuente_id)) == 2
    for programacion in (primera, segunda):
        _datos, guardada = _historial(
            servicio, pid, programacion["id"])
        assert guardada["proxima_en"] is not None


def test_tope_duracion_antes_de_registrar_conserva_anterior(
        entorno, tmp_path):
    servicio, _d, _n, reloj_mono = entorno
    servicio.duracion_maxima_pasada_segundos = 10
    pid, fuente_id, salida_id, ruta = _proyecto_excel(
        servicio, tmp_path)
    ruta.write_bytes(_xlsx(FILAS4))
    leer_real = servicio._leer_ruta_vigilada

    def leer_lento(fuente):
        resultado = leer_real(fuente)
        reloj_mono["t"] += 11
        return resultado

    servicio._leer_ruta_vigilada = leer_lento
    programacion = _programacion(servicio, pid)
    _datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "con_error"
    pasos = "\n".join(vez["pasos"])
    assert "tope de duración declarado" in pasos
    assert "antes de registrar ninguna carga nueva" in pasos
    assert "resultado anterior se conserva" in pasos
    assert _suma(servicio, pid, salida_id) == (60, 3)
    assert len(servicio.repo.listar_cargas(fuente_id)) == 1


def test_tope_duracion_detiene_ejecucion_entre_pasos(
        entorno, tmp_path):
    servicio, _d, _n, _r = entorno
    # Reloj real y tope corto: el temporizador pide detener.
    import time as _time

    servicio._reloj_monotonico = _time.monotonic
    servicio.duracion_maxima_pasada_segundos = 0.5
    pid, _fid, salida_id, ruta = _proyecto_excel(servicio, tmp_path)
    ruta.write_bytes(_xlsx(FILAS4))

    def ejecutar_lento(proyecto_id, _registro_previo=None,
                       _desde_programacion=False):
        _registro_previo["detener"].wait(timeout=5)
        return {
            "resumen": "Ejecución detenida: el resto conserva su "
                       "resultado anterior.",
            "ejecucion": {"estado": "detenida"},
        }

    servicio.ejecutar_transformacion = ejecutar_lento
    programacion = _programacion(servicio, pid)
    _datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "terminada_con_errores"
    pasos = "\n".join(vez["pasos"])
    assert "Tope de duración" in pasos
    assert "se detuvo entre pasos" in pasos
    assert "conservan su resultado anterior" in pasos
    assert _suma(servicio, pid, salida_id) == (60, 3)


def test_limite_f8_desatendido_declarado_sin_total_fingido(
        entorno, tmp_path):
    servicio, _d, _n, _r = entorno
    pid, _fid, _sid, ruta = _proyecto_excel(servicio, tmp_path)
    ruta.write_bytes(_xlsx(FILAS4))
    ejecutar_real = servicio.ejecutar_transformacion

    def ejecutar_y_superar_limite(*args, **kwargs):
        resultado = ejecutar_real(*args, **kwargs)
        servicio.repo.listar_resultados_paso = lambda proyecto_id: [
            SimpleNamespace(
                salida_id="salida-1", nodo_id="salida-1",
                filas_salida=200_001)]
        return resultado

    servicio.ejecutar_transformacion = ejecutar_y_superar_limite
    programacion = _programacion(servicio, pid)
    _datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "terminada"
    pasos = "\n".join(vez["pasos"])
    assert "Límite del Dashboard sin persona delante" in pasos
    assert "200.001 filas" in pasos
    assert "no ha esperado ninguna elección" in pasos
    assert "muestra guardada declarada de 1.000" in pasos
    assert "ninguna cifra de la muestra es el total" in pasos


def _proyecto_excel_unico(servicio, carpeta, sufijo):
    """Como _proyecto_excel pero con ids de nodo propios."""
    pid = servicio.crear_proyecto(f"Tienda {sufijo}")["id"]
    ruta = carpeta / "carpeta" / "ventas.xlsx"
    ruta.parent.mkdir(parents=True)
    ruta.write_bytes(_xlsx(FILAS3))
    fuente = servicio.subir_fuente(pid, "ventas.xlsx", ruta.read_bytes())
    flujo = servicio.obtener_flujo(pid)
    nodos = [n for n in flujo["nodos"] if n["tipo"] == "fuente"]
    if not any(n.get("fuente_id") == fuente["id"] for n in nodos):
        nodos.append({
            "id": f"nodo-fuente-{sufijo}", "tipo": "fuente",
            "accion": None, "fuente_id": fuente["id"],
            "nombre": "fuente", "parametros": {}, "x": 40, "y": 40})
    nodo_fuente = next(
        n["id"] for n in nodos if n.get("fuente_id") == fuente["id"])
    nodos.append({
        "id": f"salida-{sufijo}", "tipo": "salida", "accion": None,
        "fuente_id": None, "nombre": "resultado", "parametros": {},
        "x": 640, "y": 40})
    servicio.guardar_flujo(pid, nodos, [{
        "id": f"c-{sufijo}", "origen_id": nodo_fuente,
        "destino_id": f"salida-{sufijo}", "salida": "correcta",
        "puerto": 0}])
    salida_id = servicio.repo.listar_salidas(pid)[0].id
    servicio.ejecutar_transformacion(pid)
    assert _suma(servicio, pid, salida_id) == (60, 3)
    servicio.declarar_ruta_vigilada(pid, fuente["id"], str(ruta))
    return pid, fuente["id"], salida_id, ruta


def test_pc_apagado_omitida_y_fallo_una_no_tumba_otra(
        entorno, tmp_path):
    servicio, _d, _n, _r = entorno
    # Proyecto A: tocaba con la app cerrada hace 1 hora.
    pid_a, _fa, _sa, ruta_a = _proyecto_excel(servicio, tmp_path)
    ruta_a.write_bytes(_xlsx(FILAS4))
    prog_a = _programacion(servicio, pid_a)
    _vencer(servicio, pid_a, prog_a["id"], AHORA - timedelta(hours=1))
    cerradas = servicio.revisar_programaciones(
        AHORA, al_arrancar=True)
    assert [vez["estado"] for vez in cerradas] == ["omitida"]
    assert "no estaba en marcha" in "\n".join(cerradas[0]["pasos"])
    _datos, guardada = _historial(servicio, pid_a, prog_a["id"])
    assert guardada["proxima_en"] is not None

    # Proyecto B roto y C bueno, a la vez: B falla, C pasa.
    pid_b, _fb, _sb, ruta_b = _proyecto_excel_unico(
        servicio, tmp_path / "b", "b")
    ruta_b.unlink()
    prog_b = _programacion(servicio, pid_b)
    _vencer(servicio, pid_b, prog_b["id"],
            AHORA - timedelta(seconds=30))
    pid_c, _fc, salida_c, ruta_c = _proyecto_excel_unico(
        servicio, tmp_path / "c", "c")
    ruta_c.write_bytes(_xlsx(FILAS4))
    prog_c = _programacion(servicio, pid_c)
    _vencer(servicio, pid_c, prog_c["id"],
            AHORA - timedelta(seconds=30))
    cerradas = servicio.revisar_programaciones(AHORA)
    estados = {vez["programacion_id"]: vez["estado"]
               for vez in cerradas}
    assert estados[prog_b["id"]] == "con_error"
    assert estados[prog_c["id"]] == "terminada"
    assert _suma(servicio, pid_c, salida_c) == (100, 4)
    for pid, prog in ((pid_b, prog_b), (pid_c, prog_c)):
        _datos, guardada = _historial(servicio, pid, prog["id"])
        assert guardada["proxima_en"] is not None
