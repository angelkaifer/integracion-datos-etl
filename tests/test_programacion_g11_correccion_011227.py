"""Corrección QA G1.1 (0.11.227): 1 defecto + 4 parciales.

p4 atomicidad del registro (compensación si guardar una carga
falla a mitad: ninguna renovada vigente mezclada), p3 tipos
incompatibles y vaciado a 0 filas bloquean la pasada completa o
nada sin matar el aviso de tipos legítimo, p5 sin cambio no
rejuvenece la llegada, p6 aviso al entrar en proyecto/Dashboard
y omitida posterior no lo borra. Observaciones: guard servidor
sin datos_dir cerrado y «Actualizar ahora» reconoce la ruta
vigilada si encaja.
"""

import time
from pathlib import Path

import pytest

from etlmaster import __version__
from etlmaster.aplicacion import Servicio
from etlmaster.dominio import Columna, Tabla
from etlmaster.formatos import escribir_xlsx
from etlmaster.persistencia import crear_repositorio

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(encoding="utf-8")
FILAS3 = [
    {"fecha": "2026-12-01", "importe": 10},
    {"fecha": "2026-12-02", "importe": 20},
    {"fecha": "2026-12-03", "importe": 30},
]
FILAS4 = FILAS3 + [{"fecha": "2026-12-04", "importe": 40}]


@pytest.fixture()
def servicio(tmp_path):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/g11c.db")
    grabadas = []

    def notificador(titulo, mensaje):
        grabadas.append((titulo, mensaje))
        return {"intentada": True, "entregada": True, "motivo": ""}

    yield Servicio(repo, retencion_cargas=0, notificador=notificador)
    repo.cerrar()


def _xlsx(filas, columnas=("fecha", "importe")):
    tabla = Tabla(
        columnas=tuple(
            Columna(nombre, "texto" if nombre == "fecha" else "numero")
            for nombre in columnas
        ),
        filas=tuple(filas),
    )
    return escribir_xlsx(tabla)


def _conectar(servicio, pid, fuente_ids):
    flujo = servicio.obtener_flujo(pid)
    nodos = [n for n in flujo["nodos"] if n["tipo"] == "fuente"]
    conocidos = {n.get("fuente_id") for n in nodos}
    for indice, fuente_id in enumerate(fuente_ids):
        if fuente_id not in conocidos:
            nodos.append({
                "id": f"nodo-fuente-{indice}", "tipo": "fuente",
                "accion": None, "fuente_id": fuente_id,
                "nombre": "fuente", "parametros": {},
                "x": 40, "y": 40 + indice * 120})
    por_fuente = {n["fuente_id"]: n["id"] for n in nodos if n.get("fuente_id")}
    destino = "salida-1"
    if len(fuente_ids) > 1:
        nodos.append({
            "id": "apilar-1", "tipo": "accion", "accion": "apilar",
            "fuente_id": None, "nombre": "Apilar", "parametros": {},
            "x": 400, "y": 40})
        destino = "apilar-1"
    nodos.append({
        "id": "salida-1", "tipo": "salida", "accion": None,
        "fuente_id": None, "nombre": "resultado", "parametros": {},
        "x": 640, "y": 40})
    conexiones = [{
        "id": f"c-{indice}", "origen_id": por_fuente[fuente_id],
        "destino_id": destino, "salida": "correcta", "puerto": indice,
    } for indice, fuente_id in enumerate(fuente_ids)]
    if destino == "apilar-1":
        conexiones.append({
            "id": "c-salida", "origen_id": "apilar-1",
            "destino_id": "salida-1", "salida": "correcta", "puerto": 0})
    servicio.guardar_flujo(pid, nodos, conexiones)
    return servicio.repo.listar_salidas(pid)[0].id


def _suma(servicio, pid, salida_id):
    filas = servicio.resultado_salida(pid, salida_id).get("filas") or []
    return sum(float(f["importe"]) for f in filas), len(filas)


def _programacion(servicio, pid):
    return servicio.crear_programacion(pid, {
        "nombre": "Ventas de cada mañana", "frecuencia": "diaria",
        "hora": "07:30"})


def _ejecutar_ahora(servicio, pid, programacion_id):
    servicio.ejecutar_programacion_ahora(pid, programacion_id)
    for _ in range(300):
        datos = servicio.listar_programaciones(pid)
        programacion = next(
            p for p in datos["programaciones"] if p["id"] == programacion_id)
        if programacion["historial"] and \
                programacion["historial"][0]["estado"] != "en_curso":
            return datos, programacion["historial"][0]
        time.sleep(0.02)
    raise AssertionError("la pasada no terminó a tiempo")


def _proyecto_excel(servicio, tmp_path):
    pid = servicio.crear_proyecto("Tienda")["id"]
    ruta = tmp_path / "carpeta" / "ventas.xlsx"
    ruta.parent.mkdir()
    ruta.write_bytes(_xlsx(FILAS3))
    fuente = servicio.subir_fuente(pid, "ventas.xlsx", ruta.read_bytes())
    salida_id = _conectar(servicio, pid, [fuente["id"]])
    servicio.ejecutar_transformacion(pid)
    assert _suma(servicio, pid, salida_id) == (60, 3)
    servicio.declarar_ruta_vigilada(pid, fuente["id"], str(ruta))
    return pid, fuente["id"], salida_id, ruta


def test_version_011227():
    assert __version__ == "0.11.263"
    assert 'version = "0.11.263"' in (
        RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.263" in HTML


# --- p4: atomicidad del registro ---------------------------------------


def test_p4_fallo_al_guardar_segunda_carga_compensa_la_primera(
        servicio, tmp_path, monkeypatch):
    pid = servicio.crear_proyecto("Tienda")["id"]
    ids = []
    rutas = []
    for nombre, importe in (("a.csv", 10), ("b.csv", 20)):
        ruta = tmp_path / nombre
        ruta.write_text(
            f"fecha,importe\n2026-12-01,{importe}\n", encoding="utf-8")
        fuente = servicio.subir_fuente(pid, nombre, ruta.read_bytes())
        servicio.declarar_ruta_vigilada(pid, fuente["id"], str(ruta))
        ids.append(fuente["id"])
        rutas.append(ruta)
    salida_id = _conectar(servicio, pid, ids)
    servicio.ejecutar_transformacion(pid)
    assert _suma(servicio, pid, salida_id) == (30, 2)
    # Las dos se renuevan; guardar la segunda carga falla.
    rutas[0].write_text(
        "fecha,importe\n2026-12-01,111\n", encoding="utf-8")
    rutas[1].write_text(
        "fecha,importe\n2026-12-01,222\n", encoding="utf-8")
    guardar_original = servicio.repo.guardar_carga
    llamadas = {"n": 0}

    def guardar_fallando(carga, filas):
        llamadas["n"] += 1
        if llamadas["n"] == 2:
            raise OSError("disco simulado")
        return guardar_original(carga, filas)

    monkeypatch.setattr(servicio.repo, "guardar_carga", guardar_fallando)
    programacion = _programacion(servicio, pid)
    _datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "con_error"
    assert "ninguna renovada queda vigente mezclada" in vez["error"]
    assert "Quedaron registradas" not in vez["error"]
    # Ninguna carga nueva vigente: ni la primera renovada.
    assert [len(servicio.repo.listar_cargas(fid)) for fid in ids] == [1, 1]
    assert _suma(servicio, pid, salida_id) == (30, 2)
    # Una ejecución manual posterior no suma la mezcla 111+20.
    monkeypatch.setattr(servicio.repo, "guardar_carga", guardar_original)
    servicio.ejecutar_transformacion(pid)
    assert _suma(servicio, pid, salida_id) == (30, 2)


# --- p3: tipos incompatibles y vaciado ----------------------------------


def test_p3_tipo_incompatible_bloquea_completa_o_nada(servicio, tmp_path):
    pid, fuente_id, salida_id, ruta = _proyecto_excel(servicio, tmp_path)
    ruta.write_bytes(_xlsx([{"fecha": "2026-12-01", "importe": "diez"}]))
    programacion = _programacion(servicio, pid)
    datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "con_error"
    assert "«importe»" in vez["error"]
    assert "incompatible" in vez["error"]
    assert "no se ha importado ninguna fuente" in vez["error"]
    assert _suma(servicio, pid, salida_id) == (60, 3)
    assert len(servicio.repo.listar_cargas(fuente_id)) == 1
    assert datos["aviso_ultima_pasada"] is not None
    assert "tipos incompatibles" in datos["que_hace"]


def test_p3_vaciado_a_cero_filas_bloquea(servicio, tmp_path):
    pid, fuente_id, salida_id, ruta = _proyecto_excel(servicio, tmp_path)
    ruta.write_bytes(_xlsx([]))
    programacion = _programacion(servicio, pid)
    datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "con_error"
    assert "llega vacía (0 filas)" in vez["error"]
    assert _suma(servicio, pid, salida_id) == (60, 3)
    assert len(servicio.repo.listar_cargas(fuente_id)) == 1
    assert "llega vacía" in datos["que_hace"]


def test_p3_aviso_tipos_legitimo_no_bloquea(servicio, tmp_path):
    # Un valor malo entre números es el aviso de tipos de siempre,
    # no un cambio de tipo: la pasada importa y declara el aviso.
    pid, fuente_id, salida_id, ruta = _proyecto_excel(servicio, tmp_path)
    ruta.write_bytes(_xlsx([
        {"fecha": "2026-12-01", "importe": 10},
        {"fecha": "2026-12-02", "importe": "diez"},
        {"fecha": "2026-12-03", "importe": 30},
        {"fecha": "2026-12-04", "importe": 40},
    ]))
    programacion = _programacion(servicio, pid)
    _datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "terminada"
    assert "aviso de tipos" in vez["resumen"]
    assert len(servicio.repo.listar_cargas(fuente_id)) == 2


def test_p3_extra_y_reorden_siguen_importando(servicio, tmp_path):
    pid, _fid, salida_id, ruta = _proyecto_excel(servicio, tmp_path)
    ruta.write_bytes(_xlsx(
        [{"importe": 5, "nota": "x", "fecha": "2026-12-01"}],
        columnas=("importe", "nota", "fecha")))
    programacion = _programacion(servicio, pid)
    _datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "terminada"
    assert _suma(servicio, pid, salida_id) == (5, 1)


# --- p5: sin cambio no rejuvenece ---------------------------------------


def test_p5_sin_cambio_no_registra_ni_rejuvenece(servicio, tmp_path):
    pid, fuente_id, salida_id, _ruta = _proyecto_excel(servicio, tmp_path)
    llegada_antes = servicio.repo.ultima_carga(fuente_id).fecha
    programacion = _programacion(servicio, pid)
    _datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "terminada"
    assert "sin cambios" in vez["resumen"]
    assert "no se registra carga nueva" in vez["resumen"]
    assert "sin rejuvenecerla" in vez["resumen"]
    cargas = servicio.repo.listar_cargas(fuente_id)
    assert len(cargas) == 1
    assert cargas[0].fecha == llegada_antes
    assert _suma(servicio, pid, salida_id) == (60, 3)


# --- p6: aviso en proyecto/Dashboard, omitida no borra -------------------


def test_p6_aviso_en_proyecto_dashboard_y_omitida_no_borra(
        servicio, tmp_path):
    pid, _fid, salida_id, ruta = _proyecto_excel(servicio, tmp_path)
    ruta.unlink()
    programacion = _programacion(servicio, pid)
    datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "con_error"
    assert datos["aviso_ultima_pasada"] is not None
    # Al entrar en el proyecto y en el Dashboard también se ve.
    detalle = servicio.detalle_proyecto(pid)
    assert detalle["aviso_ultima_pasada"] is not None
    assert "ventas.xlsx" in detalle["aviso_ultima_pasada"]["texto"]
    panel = servicio.dashboard(pid)
    assert panel["aviso_ultima_pasada"] is not None
    assert "ventas.xlsx" in panel["aviso_ultima_pasada"]["texto"]
    assert "aviso-ultima-pasada-dashboard" in HTML
    assert "htmlAvisoUltimaPasada" in HTML
    # G3.1 corrección 3: franja y tarjeta eligen el texto por el
    # tipo de aviso (no_ejecutada / destino_no_dejado).
    assert "textoAvisoPasadaCorto" in HTML
    assert "Última pasada programada (" in HTML
    # Una omitida posterior (archivado) no borra el aviso.
    servicio.archivar_proyecto(pid, True)
    _datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "omitida"
    assert servicio.listar_programaciones(pid)["aviso_ultima_pasada"] \
        is not None
    assert servicio.detalle_proyecto(pid)["aviso_ultima_pasada"] is not None
    # Solo una pasada terminada posterior lo limpia.
    servicio.archivar_proyecto(pid, False)
    ruta.write_bytes(_xlsx(FILAS4))
    datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "terminada"
    assert datos["aviso_ultima_pasada"] is None
    assert servicio.detalle_proyecto(pid)["aviso_ultima_pasada"] is None
    assert servicio.dashboard(pid)["aviso_ultima_pasada"] is None
    assert _suma(servicio, pid, salida_id) == (100, 4)


# --- Observaciones --------------------------------------------------------


def test_guard_servidor_sin_datos_dir_cierra(tmp_path):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/srv.db")
    try:
        servidor = Servicio(
            repo, retencion_cargas=0, modo_servidor=True, datos_dir=None)
        pid = servidor.crear_proyecto("Tienda")["id"]
        fuente = servidor.subir_fuente(pid, "ventas.xlsx", _xlsx(FILAS3))
        ruta = tmp_path / "ventas.xlsx"
        ruta.write_bytes(_xlsx(FILAS3))
        with pytest.raises(ValueError, match="carpeta de datos de tu cuenta"):
            servidor.declarar_ruta_vigilada(pid, fuente["id"], str(ruta))
        # Y una ruta guardada antes tampoco se lee sin carpeta.
        local = Servicio(repo, retencion_cargas=0)
        local.declarar_ruta_vigilada(pid, fuente["id"], str(ruta))
        salida_id = _conectar(local, pid, [fuente["id"]])
        local.ejecutar_transformacion(pid)
        assert _suma(local, pid, salida_id) == (60, 3)
        ruta.write_bytes(_xlsx(FILAS4))
        programacion = _programacion(servidor, pid)
        _datos, vez = _ejecutar_ahora(servidor, pid, programacion["id"])
        assert vez["estado"] == "con_error"
        assert "carpeta de datos de tu cuenta" in vez["error"]
        assert _suma(local, pid, salida_id) == (60, 3)
    finally:
        repo.cerrar()


def _actualizar(servicio, pid, salida_id):
    servicio.iniciar_actualizacion(pid, salida_id)
    for _ in range(300):
        estado = servicio.estado_actualizacion(pid)
        if not estado["actualizando"]:
            return estado
        time.sleep(0.02)
    raise AssertionError("la actualización no terminó a tiempo")


def test_actualizar_ahora_reconoce_ruta_vigilada(servicio, tmp_path):
    pid, _fid, salida_id, ruta = _proyecto_excel(servicio, tmp_path)
    ruta.write_bytes(_xlsx(FILAS4))
    estado = _actualizar(servicio, pid, salida_id)
    assert estado["ejecutado"] is True
    assert _suma(servicio, pid, salida_id) == (100, 4)
    assert "ruta_vigilada" in JS
    assert "ruta vigilada declarada" in HTML


def test_actualizar_ahora_ruta_incompatible_no_importa(servicio, tmp_path):
    pid, fuente_id, salida_id, ruta = _proyecto_excel(servicio, tmp_path)
    ruta.write_bytes(_xlsx([{"fecha": "2026-12-01", "importe": "diez"}]))
    estado = _actualizar(servicio, pid, salida_id)
    assert estado["ejecutado"] is False
    assert "incompatible" in estado["resumen"] or any(
        "incompatible" in (f.get("texto") or "")
        for f in estado["fuentes"])
    assert _suma(servicio, pid, salida_id) == (60, 3)
    assert len(servicio.repo.listar_cargas(fuente_id)) == 1
