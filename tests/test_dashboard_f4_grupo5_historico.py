"""F4 Grupo 5: histórico, fotos del panel (matriz 20 puntos).

D3 A (Angel, 2026-12-18): foto automática al cerrar cada periodo de
comparación + botón «Guardar foto de hoy» en el detalle C; foto del
panel (definición + agregados + procedencia/frescura), retención de
13 meses, comprobación perezosa al abrir/ejecutar/actualizar con
fecha real de toma declarada. Sin Programar ni fondo nuevo.
Cuentas a mano: marzo 10+20+30 = 60; corregido 10+20+90 = 120.
"""
import json
import sqlite3
import time
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from etlmaster import aplicacion
from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio, _sumar_meses
from etlmaster.dashboard_arranque import periodo_cerrado_para_foto
from etlmaster.persistencia import crear_repositorio

RAIZ = Path(__file__).resolve().parents[1]
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(encoding="utf-8")
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
API = (RAIZ / "src/etlmaster/api.py").read_text(encoding="utf-8")
PROGRAMACION = (RAIZ / "src/etlmaster/programacion.py").read_text(
    encoding="utf-8")

CSV_MARZO = (
    b"fecha,canal,importe\n"
    b"2026-01-10,web,3\n"
    b"2026-02-10,web,5\n"
    b"2026-03-05,web,10\n"
    b"2026-03-12,tienda,20\n"
    b"2026-03-20,web,30\n"
)
CSV_CORREGIDO = CSV_MARZO.replace(b"2026-03-20,web,30", b"2026-03-20,web,90")
CSV_ABRIL = CSV_MARZO + b"2026-04-15,web,7\n"
AHORA = datetime(2026, 4, 10, 10, 0, tzinfo=UTC)


@pytest.fixture()
def entorno(tmp_path):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/f4g5.db")
    reloj = {"ahora": AHORA}
    servicio = Servicio(
        repo, retencion_cargas=0, reloj=lambda: reloj["ahora"])
    yield servicio, reloj
    repo.cerrar()


def _proyecto(servicio, csv=CSV_MARZO, ejecutar=True):
    pid = servicio.crear_proyecto("Tienda")["id"]
    servicio.subir_fuente(pid, "ventas.csv", csv)
    flujo = servicio.obtener_flujo(pid)
    fuente = next(n for n in flujo["nodos"] if n["tipo"] == "fuente")
    salida_nodo = f"salida-{pid[:8]}"
    nodos = list(flujo["nodos"]) + [{
        "id": salida_nodo, "tipo": "salida", "accion": None,
        "fuente_id": None, "nombre": "resultado", "parametros": {},
        "x": 600, "y": 40}]
    servicio.guardar_flujo(pid, nodos, [{
        "id": f"c-{pid[:8]}", "origen_id": fuente["id"],
        "destino_id": salida_nodo,
        "salida": "correcta", "puerto": 0}])
    if ejecutar:
        servicio.ejecutar_transformacion(pid)
    salida_id = servicio.repo.listar_salidas(pid)[0].id
    return pid, fuente["fuente_id"], salida_id


def _panel_marzo(servicio, pid):
    """Panel de arranque mirando marzo: cifra principal 10+20+30=60."""
    panel = servicio.crear_panel_arranque(pid)
    definicion = deepcopy(panel["definicion"])
    for filtro in definicion["filtros"]:
        receta = (filtro.get("opciones") or {}).get("arranque") or {}
        if receta.get("rol") == "filtro_periodo":
            filtro["datos"]["seleccion"] = "2026-03"
    return servicio.guardar_panel_dashboard(
        pid, panel["id"], definicion=definicion)


def _cifra_principal(piezas):
    pieza = next(p for p in piezas if p["id"] == "arranque-medida")
    return pieza["cifra"]["valor"]


def _fotos(servicio, pid, panel_id):
    return servicio.listar_fotos_panel(pid, panel_id)["fotos"]


def test_p1_p2_p10_manual_inmutable_y_diferencia_a_mano(entorno):
    servicio, _reloj = entorno
    pid, fuente_id, _salida = _proyecto(servicio)
    panel = _panel_marzo(servicio, pid)
    manual = servicio.guardar_foto_panel(pid, panel["id"])
    assert "Foto de hoy guardada" in manual["anuncio"]
    assert "10/04/2026" in manual["anuncio"]
    assert manual["periodo_etiqueta"] == "marzo de 2026"
    assert _cifra_principal(manual["piezas"]) == 60
    # Corregir el origen: marzo pasa a 10+20+90 = 120 y se reejecuta.
    servicio.recargar_fuente(pid, fuente_id, "ventas.csv", CSV_CORREGIDO)
    servicio.ejecutar_transformacion(pid)
    vivo = servicio.dashboard(pid)["paneles"][0]
    medida = next(p for p in vivo["definicion"]["piezas"]
                  if p["id"] == "arranque-medida")
    assert medida["datos"]["valor"] == 120
    comparacion = servicio.comparar_foto_panel(pid, panel["id"], manual["id"])
    fila = next(f for f in comparacion["filas"]
                if f["pieza_id"] == "arranque-medida")
    assert fila["hoy"]["cifra"]["valor"] == 120
    assert fila["foto"]["cifra"]["valor"] == 60
    assert fila["diferencia"] == {"valor": 60.0, "texto": "+60 €"}
    assert fila["hoy"]["periodo"] == "marzo de 2026"
    assert fila["foto"]["periodo"] == "marzo de 2026"


def test_p3_payload_entero_sin_secretos_ni_ids(entorno):
    servicio, _reloj = entorno
    pid, _fuente, salida_id = _proyecto(servicio)
    panel = _panel_marzo(servicio, pid)
    manual = servicio.guardar_foto_panel(pid, panel["id"])
    foto = servicio.repo.obtener_foto_panel_dashboard(manual["id"])
    # Definición: piezas con receta y filtro de periodo puesto.
    piezas_def = foto["definicion"]["piezas"]
    assert any((p["opciones"]["arranque"]["rol"] == "indicador_medida")
               for p in piezas_def)
    filtro_periodo = next(
        f for f in foto["definicion"]["filtros"]
        if (f["opciones"]["arranque"]["rol"] == "filtro_periodo"))
    assert filtro_periodo["datos"]["seleccion"] == "2026-03"
    # Agregados: cifra, comparación y serie/desglose agregados.
    medida = next(a for a in foto["agregados"]
                  if a["id"] == "arranque-medida")
    assert medida["cifra"]["valor"] == 60
    assert medida["cifra"]["comparacion"] is not None
    desglose = next(a for a in foto["agregados"]
                    if a["id"] == "arranque-desglose")
    assert desglose["datos"]["puntos"]
    # Procedencia: salida, periodo, llegada por fuente y ejecución.
    procedencia = foto["procedencia"]
    assert procedencia["salidas"][0]["salida"] == "resultado"
    assert procedencia["salidas"][0]["ejecutado_en"]
    assert procedencia["salidas"][0]["fuentes"][0]["nombre"] == "ventas.csv"
    assert procedencia["salidas"][0]["fuentes"][0]["llegada_en"]
    texto = json.dumps(procedencia, ensure_ascii=False)
    assert salida_id not in texto
    assert "detalle" not in texto
    assert "salida_id" not in texto


def test_p4_detalle_sin_filas_y_tamano_acotado(entorno):
    servicio, _reloj = entorno
    filas = [b"fecha,canal,importe"]
    for indice in range(3000):
        filas.append(
            f"2026-0{1 + indice % 3}-15,web,1".encode())
    pid, _fuente, _salida = _proyecto(servicio, b"\n".join(filas) + b"\n")
    panel = servicio.crear_panel_arranque(pid)
    manual = servicio.guardar_foto_panel(pid, panel["id"])
    foto = servicio.repo.obtener_foto_panel_dashboard(manual["id"])
    detalle = next(a for a in foto["agregados"]
                   if a["id"] == "arranque-detalle")
    assert detalle["sin_filas"] is True
    assert "filas fila a fila no se conservan" in detalle["declaracion"]
    assert "filas" not in detalle["datos"]
    # Último periodo (marzo): 1.000 de las 3.000 filas.
    assert detalle["cifra"]["valor"] == 1000
    # 3.000 filas en la salida y la foto sigue acotada.
    assert foto["tamano_bytes"] < 300_000


def test_p5_p6_automatica_idempotente_y_siguiente_cierre(entorno):
    servicio, reloj = entorno
    pid, fuente_id, salida_id = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    tablero = servicio.dashboard(pid)
    creadas = tablero["fotos_historicas_creadas"]
    assert len(creadas) == 1
    assert creadas[0]["periodo_etiqueta"] == "marzo de 2026"
    assert creadas[0]["disparador"] == "cierre"
    assert "fecha real de toma" in creadas[0]["anuncio"]
    # Abrir, ejecutar y actualizar varias veces no duplica.
    servicio.dashboard(pid)
    servicio.ejecutar_transformacion(pid)
    servicio.iniciar_actualizacion(pid, salida_id,
                                  solo_recalcular=True)
    limite = time.time() + 15
    while servicio.estado_actualizacion(pid)["actualizando"]:
        assert time.time() < limite
        time.sleep(0.02)
    servicio.dashboard(pid)
    fotos = _fotos(servicio, pid, panel["id"])
    assert [f["disparador"] for f in fotos] == ["cierre"]
    # El siguiente cierre crea la suya: datos de abril, hoy en mayo.
    reloj["ahora"] = datetime(2026, 5, 10, 10, 0, tzinfo=UTC)
    servicio.recargar_fuente(pid, fuente_id, "ventas.csv", CSV_ABRIL)
    servicio.ejecutar_transformacion(pid)
    fotos = _fotos(servicio, pid, panel["id"])
    assert [f["periodo_etiqueta"] for f in fotos] == [
        "abril de 2026", "marzo de 2026"]


def test_p7_sin_periodo_fiable_no_se_inventa(entorno):
    servicio, _reloj = entorno
    # Sin columna de tiempo.
    pid, _f, _s = _proyecto(
        servicio, b"canal,importe\nweb,10\ntienda,20\nweb,30\n")
    panel = servicio.crear_panel_arranque(pid)
    tablero = servicio.dashboard(pid)
    assert tablero["fotos_historicas_creadas"] == []
    historico = servicio.listar_fotos_panel(pid, panel["id"])
    assert historico["fotos"] == []
    assert "no tiene columna de tiempo" in historico["automatica"]["texto"]
    manual = servicio.guardar_foto_panel(pid, panel["id"])
    assert manual["disparador"] == "manual"
    # Un solo periodo.
    pid2, _f2, _s2 = _proyecto(
        servicio,
        b"fecha,canal,importe\n2026-03-05,web,10\n"
        b"2026-03-05,tienda,20\n2026-03-05,web,30\n")
    panel2 = servicio.crear_panel_arranque(pid2)
    assert servicio.dashboard(pid2)["fotos_historicas_creadas"] == []
    historico2 = servicio.listar_fotos_panel(pid2, panel2["id"])
    assert "Solo hay un periodo" in historico2["automatica"]["texto"]
    # Sin ejecutar (unidad del periodo cerrado).
    perfil = {
        "temporal": "fecha", "periodos": [
            {"valor": "2026-02"}, {"valor": "2026-03"}],
        "rango_tiempo": {"granularidad_comparacion": "mes"},
        "estado_datos": {"codigo": "sin_ejecutar", "ejecutado_en": None},
    }
    resultado = periodo_cerrado_para_foto(perfil, AHORA.replace(tzinfo=None))
    assert "aún no se ha ejecutado" in resultado["motivo"]


def test_p8_fecha_real_nunca_fechada_atras(entorno):
    servicio, reloj = entorno
    pid, fuente_id, _salida = _proyecto(servicio)
    panel = _panel_marzo(servicio, pid)
    # La aplicación estaba cerrada en el cierre: el origen se corrige
    # antes de la primera comprobación, días después (20/04).
    reloj["ahora"] = datetime(2026, 4, 20, 10, 0, tzinfo=UTC)
    servicio.recargar_fuente(pid, fuente_id, "ventas.csv", CSV_CORREGIDO)
    servicio.ejecutar_transformacion(pid)
    fotos = _fotos(servicio, pid, panel["id"])
    automatica = next(f for f in fotos if f["disparador"] == "cierre")
    assert automatica["periodo_etiqueta"] == "marzo de 2026"
    assert automatica["tomada_texto"].startswith("20/04/2026")
    # Refleja lo corregido (120) y la procedencia lo deja ver.
    assert _cifra_principal(automatica["piezas"]) == 120
    nota = automatica["procedencia"]["nota"]
    assert "nunca se fecha atrás" in nota
    assert "20/04/2026" in nota
    llegada = automatica["procedencia"]["salidas"][0]["fuentes"][0][
        "llegada_en"]
    assert llegada.startswith("2026-04-20")


def test_p9_orden_y_aislamiento_entre_paneles_y_proyectos(entorno):
    servicio, reloj = entorno
    pid, _f, _s = _proyecto(servicio)
    panel = _panel_marzo(servicio, pid)
    otro = servicio.duplicar_panel_dashboard(pid, panel["id"])
    primera = servicio.guardar_foto_panel(pid, panel["id"])
    reloj["ahora"] = AHORA + timedelta(days=1)
    segunda = servicio.guardar_foto_panel(pid, panel["id"])
    servicio.guardar_foto_panel(pid, otro["id"])
    fotos = _fotos(servicio, pid, panel["id"])
    assert [f["id"] for f in fotos] == [segunda["id"], primera["id"]]
    assert all(f["periodo_etiqueta"] for f in fotos)
    assert len(_fotos(servicio, pid, otro["id"])) == 1
    # Otro proyecto: ni se lista ni se compara la foto ajena.
    pid2, _f2, _s2 = _proyecto(servicio)
    panel2 = servicio.crear_panel_arranque(pid2)
    assert _fotos(servicio, pid2, panel2["id"]) == []
    with pytest.raises(ValueError, match="no existe en este panel"):
        servicio.comparar_foto_panel(pid2, panel2["id"], primera["id"])


def test_p11_sin_pareja_se_declara(entorno):
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio)
    panel = _panel_marzo(servicio, pid)
    manual = servicio.guardar_foto_panel(pid, panel["id"])
    definicion = deepcopy(panel["definicion"])
    definicion["piezas"] = [
        p for p in definicion["piezas"] if p["id"] != "arranque-media"]
    definicion["piezas"].append({
        "id": "manual-nueva", "tipo": "indicador", "titulo": "Objetivo",
        "posicion": {"x": 0, "y": 9, "ancho": 3, "alto": 2},
        "bloqueada": False, "informe_id": None,
        "datos": {"valor": 7, "valor_formateado": "7"},
        "opciones": {}})
    servicio.guardar_panel_dashboard(pid, panel["id"], definicion=definicion)
    comparacion = servicio.comparar_foto_panel(pid, panel["id"], manual["id"])
    estados = {f["pieza_id"]: f["estado"] for f in comparacion["filas"]}
    assert estados["manual-nueva"] == "sin_pareja_en_foto"
    assert estados["arranque-media"] == "sin_pareja_hoy"
    for fila in comparacion["filas"]:
        if fila["estado"] != "pareja":
            assert fila["diferencia"] is None
            assert "no se inventa" in fila["declaracion"] or \
                "sin inventar" in fila["declaracion"]


def test_p12_p19_ui_detalle_c_y_salir(entorno):
    for texto in (
            "Guardar foto de hoy del panel",
            "Histórico del panel",
            "Comparar con hoy",
            "Salir de la comparación",
            "la vista viva queda intacta",
            "data-historico-panel",
            "historicoFocoPendiente"):
        assert texto in JS
    assert "data-historico-panel" in HTML
    assert "historico-fotos" in HTML
    assert "overflow-wrap:anywhere" in HTML
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio)
    panel = _panel_marzo(servicio, pid)
    manual = servicio.guardar_foto_panel(pid, panel["id"])
    comparacion = servicio.comparar_foto_panel(pid, panel["id"], manual["id"])
    assert "reloj siguen diciendo la frescura viva" in \
        comparacion["declaracion"]
    assert "no sustituye" in comparacion["declaracion"]


def test_p13_filtro_declarado_y_recorte_distinto_no_resta(entorno):
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio)
    panel = _panel_marzo(servicio, pid)
    definicion = deepcopy(panel["definicion"])
    for filtro in definicion["filtros"]:
        receta = (filtro.get("opciones") or {}).get("arranque") or {}
        if receta.get("rol") == "filtro_categoria":
            filtro["datos"]["seleccion"] = ["web"]
    panel = servicio.guardar_panel_dashboard(
        pid, panel["id"], definicion=definicion)
    manual = servicio.guardar_foto_panel(pid, panel["id"])
    # Marzo web: 10+30 = 40, declarado con su filtro.
    assert _cifra_principal(manual["piezas"]) == 40
    assert any("web" in texto for texto in manual["filtros_declarados"])
    # Hoy sin filtro: no se resta como si fuera el mismo recorte.
    definicion = deepcopy(panel["definicion"])
    for filtro in definicion["filtros"]:
        receta = (filtro.get("opciones") or {}).get("arranque") or {}
        if receta.get("rol") == "filtro_categoria":
            filtro["datos"]["seleccion"] = None
    servicio.guardar_panel_dashboard(pid, panel["id"], definicion=definicion)
    comparacion = servicio.comparar_foto_panel(pid, panel["id"], manual["id"])
    assert comparacion["recorte_distinto"] is True
    fila = next(f for f in comparacion["filas"]
                if f["pieza_id"] == "arranque-medida")
    assert fila["hoy"]["cifra"]["valor"] == 60
    assert fila["foto"]["cifra"]["valor"] == 40
    assert fila["diferencia"] is None
    assert "no son del mismo recorte" in fila["declaracion"]


def _foto_sembrada(panel_id, pid, tomada_en, disparador="manual",
                   sufijo=""):
    return {
        "id": f"foto-{tomada_en.isoformat()}-{disparador}{sufijo}",
        "panel_id": panel_id, "proyecto_id": pid,
        "disparador": disparador, "clave_periodo": None,
        "granularidad": None, "periodo_etiqueta": "marzo de 2026",
        "tomada_en": tomada_en, "definicion": {"piezas": []},
        "agregados": [], "procedencia": {"nota": "sembrada"},
        "version_esquema": 1, "tamano_bytes": 10,
    }


def test_p14_retencion_13_meses_en_el_borde(entorno):
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    conserva = _sumar_meses(AHORA, -13) + timedelta(days=1)
    caduca = _sumar_meses(AHORA, -13) - timedelta(days=1)
    servicio.repo.guardar_foto_panel_dashboard(
        _foto_sembrada(panel["id"], pid, conserva))
    servicio.repo.guardar_foto_panel_dashboard(
        _foto_sembrada(panel["id"], pid, caduca))
    historico = servicio.listar_fotos_panel(pid, panel["id"])
    assert [f["tomada_en"] for f in historico["fotos"]] == [
        conserva.isoformat()]
    assert "últimos 13 meses" in historico["retencion"]["texto"]
    assert "La más antigua se conserva hasta" in \
        historico["retencion"]["texto"]
    assert historico["retencion"]["mas_antigua_hasta"] == \
        _sumar_meses(conserva, 13).isoformat()


def test_correccion_orden_y_mas_antigua_por_tomada_en(entorno):
    """QA 0.11.143: inserción desordenada no manda sobre tomada_en.

    Se siembra primero la más reciente, después la más antigua y
    luego una intermedia (reloj/restauración/inserción fuera de
    orden): la lista va por fecha de toma descendente y «la más
    antigua se conserva hasta» se calcula desde la toma más antigua
    real, no desde la primera insertada.
    """
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    reciente = datetime(2026, 4, 9, 10, 0, tzinfo=UTC)
    antigua = datetime(2025, 6, 1, 10, 0, tzinfo=UTC)
    intermedia = datetime(2026, 1, 15, 10, 0, tzinfo=UTC)
    for tomada_en, sufijo in (
            (reciente, "-a"), (antigua, ""), (intermedia, ""),
            (reciente, "-b")):
        servicio.repo.guardar_foto_panel_dashboard(_foto_sembrada(
            panel["id"], pid, tomada_en, sufijo=sufijo))
    historico = servicio.listar_fotos_panel(pid, panel["id"])
    # Por tomada_en descendente; a igual toma, la insertada después
    # primero (desempate determinista por orden de inserción).
    assert [f["id"] for f in historico["fotos"]] == [
        f"foto-{reciente.isoformat()}-manual-b",
        f"foto-{reciente.isoformat()}-manual-a",
        f"foto-{intermedia.isoformat()}-manual",
        f"foto-{antigua.isoformat()}-manual",
    ]
    assert [f["tomada_en"] for f in historico["fotos"]] == [
        reciente.isoformat(), reciente.isoformat(),
        intermedia.isoformat(), antigua.isoformat()]
    # La más antigua real es la de 2025-06-01: se conserva hasta
    # 13 meses después (2026-07-01), no hasta la fecha de la
    # primera insertada (2026-04-09 + 13 meses).
    assert historico["retencion"]["mas_antigua_hasta"] == \
        _sumar_meses(antigua, 13).isoformat()
    assert "01/07/2026" in historico["retencion"]["texto"]
    assert "09/05/2027" not in historico["retencion"]["texto"]


def test_p15_inmutable_sin_restaurar(entorno):
    servicio, _reloj = entorno
    pid, fuente_id, salida_id = _proyecto(servicio)
    panel = _panel_marzo(servicio, pid)
    manual = servicio.guardar_foto_panel(pid, panel["id"])
    antes = servicio.repo.obtener_foto_panel_dashboard(manual["id"])
    servicio.recargar_fuente(pid, fuente_id, "ventas.csv", CSV_CORREGIDO)
    servicio.ejecutar_transformacion(pid)
    servicio.iniciar_actualizacion(pid, salida_id,
                                  solo_recalcular=True)
    limite = time.time() + 15
    while servicio.estado_actualizacion(pid)["actualizando"]:
        assert time.time() < limite
        time.sleep(0.02)
    definicion = deepcopy(panel["definicion"])
    definicion["piezas"] = definicion["piezas"][:2]
    servicio.guardar_panel_dashboard(pid, panel["id"], definicion=definicion)
    versiones = servicio.versiones_panel_dashboard(pid, panel["id"])
    if versiones:
        servicio.restaurar_version_panel_dashboard(
            pid, panel["id"], versiones[0]["id"])
    despues = servicio.repo.obtener_foto_panel_dashboard(manual["id"])
    assert despues == antes
    # Sin ruta de edición ni de restauración de foto.
    assert "/fotos/{foto_id}/restaurar" not in API
    assert "guardar_foto_panel" in API


def test_p16_borrar_se_lleva_fotos_y_copiar_no_las_copia(entorno):
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio)
    panel = _panel_marzo(servicio, pid)
    otro = servicio.duplicar_panel_dashboard(pid, panel["id"])
    servicio.guardar_foto_panel(pid, panel["id"])
    pid2 = servicio.crear_proyecto("Destino")["id"]
    copia = servicio.copiar_panel_a_proyecto(pid, panel["id"], pid2)
    assert _fotos(servicio, pid2, copia["id"]) == []
    assert "sus fotos " in JS and "históricas se van con él" in JS
    assert "no viajan cifras ni fotos históricas" in JS
    servicio.borrar_panel_dashboard(pid, panel["id"])
    assert servicio.repo.listar_fotos_panel_dashboard(panel["id"]) == []
    assert otro["id"] != panel["id"]


def test_p17_migracion_desde_bd_anterior(entorno, tmp_path):
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    ruta = tmp_path / "f4g5.db"
    servicio.repo.cerrar()
    conexion = sqlite3.connect(ruta)
    conexion.execute("DROP TABLE dashboard_fotos_panel")
    conexion.execute("UPDATE alembic_version SET version_num = '0015'")
    conexion.commit()
    conexion.close()
    repo = crear_repositorio(f"sqlite:///{ruta}")
    try:
        servicio2 = Servicio(repo, retencion_cargas=0,
                             reloj=lambda: AHORA)
        paneles = servicio2.listar_paneles_dashboard(pid)
        assert [p["id"] for p in paneles] == [panel["id"]]
        historico = servicio2.listar_fotos_panel(pid, panel["id"])
        assert historico["fotos"] == []
        assert "histórico nace vacío" in historico["retencion"]["texto"]
        conexion = sqlite3.connect(ruta)
        version = conexion.execute(
            "SELECT version_num FROM alembic_version").fetchone()[0]
        conexion.close()
        assert version == "0027"  # head actual (0027 destino version, G2.2)
    finally:
        repo.cerrar()


def test_p18_servidor_aislamiento_y_limites(entorno, monkeypatch):
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio)
    panel = _panel_marzo(servicio, pid)
    servidor = Servicio(servicio.repo, retencion_cargas=0,
                        reloj=lambda: AHORA, modo_servidor=True)
    manual = servidor.guardar_foto_panel(pid, panel["id"])
    pid2, _f2, _s2 = _proyecto(servicio)
    panel2 = servicio.crear_panel_arranque(pid2)
    assert _fotos(servidor, pid2, panel2["id"]) == []
    with pytest.raises(ValueError, match="no existe en este panel"):
        servidor.comparar_foto_panel(pid2, panel2["id"], manual["id"])
    monkeypatch.setattr(aplicacion, "MAX_FOTOS_PANEL", 1)
    with pytest.raises(ValueError, match="límite por panel"):
        servidor.guardar_foto_panel(pid, panel["id"])
    monkeypatch.setattr(aplicacion, "MAX_FOTOS_PANEL", 200)
    monkeypatch.setattr(aplicacion, "MAX_BYTES_FOTO_PANEL", 10)
    with pytest.raises(ValueError, match="límite por foto"):
        servidor.guardar_foto_panel(pid, panel["id"])


def test_p20_nada_mas_se_mueve_y_programar_intacto(entorno):
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    ejecuciones_antes = len(servicio.repo.listar_ejecuciones(pid)) \
        if hasattr(servicio.repo, "listar_ejecuciones") else None
    tablero = servicio.dashboard(pid)
    assert len(tablero["fotos_historicas_creadas"]) == 1
    if ejecuciones_antes is not None:
        assert len(servicio.repo.listar_ejecuciones(pid)) == \
            ejecuciones_antes
    # Reloj/historial G1/G2 siguen diciendo su verdad con fotos.
    contexto = tablero["arranque"]["contexto"]
    assert contexto["reloj"]["fuentes"][0]["historial_total"] == 1
    assert "comprobar_fotos_cierre" not in PROGRAMACION
    # G1.2 retira la exclusión: la pasada programada buena
    # comprueba la foto en la misma pasada, idempotente.
    pid2, _f2, _s2 = _proyecto(servicio)
    panel2 = servicio.crear_panel_arranque(pid2)
    servicio.ejecutar_transformacion(pid2, _desde_programacion=True)
    assert len(_fotos(servicio, pid2, panel2["id"])) == 1
    assert servicio.dashboard(pid2)["fotos_historicas_creadas"] == []
    assert panel["id"] != panel2["id"]


def test_api_fotos_listar_guardar_comparar(entorno):
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio)
    panel = _panel_marzo(servicio, pid)
    cliente = TestClient(crear_app(servicio))
    base = f"/api/proyectos/{pid}/dashboard/paneles/{panel['id']}/fotos"
    respuesta = cliente.post(base)
    assert respuesta.status_code == 201
    manual = respuesta.json()
    assert manual["disparador"] == "manual"
    listado = cliente.get(base)
    assert listado.status_code == 200
    assert any(f["id"] == manual["id"] for f in listado.json()["fotos"])
    comparacion = cliente.get(f"{base}/{manual['id']}/comparar")
    assert comparacion.status_code == 200
    fila = next(f for f in comparacion.json()["filas"]
                if f["pieza_id"] == "arranque-medida")
    assert fila["diferencia"]["texto"] == "0 €"
    assert cliente.get(f"{base}/no-existe/comparar").status_code in (400, 404)


def test_version_01144():
    from etlmaster import __version__

    assert __version__ == "0.11.263"
    assert 'version = "0.11.263"' in \
        (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.263" in HTML
