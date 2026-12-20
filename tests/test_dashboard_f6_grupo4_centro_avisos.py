"""F6 Grupo 4: centro de avisos B + chip (matriz 20).

Visual B elegida por Angel: chip en la barra con cuenta verdadera,
tarjetas semáforo, ver en el panel reaplicando el recorte fijo,
visto/posponer/ajustar (D7) y «Avisos que vigilas». El resumen y
el silencio de G5 se re-juzgan aquí solo como vecinos del chip;
sin histórico (G6), sin correo y sin
tocar Programar.
Cuentas a mano S1: ticket medio Sevilla 32/31/29/28,40/29,50/
30,50/33; umbral 34 cada día pasa el 13/12 con 33 €.
"""
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from etlmaster import __version__
from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.persistencia import crear_repositorio

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(
    encoding="utf-8")
AHORA = datetime(2026, 12, 18, 10, 0, tzinfo=UTC)

CSV_S1 = (
    b"fecha,provincia,canal,cliente_nombre,importe\n"
    b"2026-12-07,Sevilla,web,Cliente Secreto,32\n"
    b"2026-12-08,Sevilla,web,Cliente Secreto,31\n"
    b"2026-12-09,Sevilla,web,Cliente Secreto,29\n"
    b"2026-12-10,Sevilla,web,Cliente Secreto,28.4\n"
    b"2026-12-11,Sevilla,web,Cliente Secreto,29.5\n"
    b"2026-12-12,Sevilla,web,Cliente Secreto,30.5\n"
    b"2026-12-13,Sevilla,web,Cliente Secreto,33\n"
    b"2026-12-13,Cadiz,web,Otro Secreto,100\n"
)


@pytest.fixture()
def entorno(tmp_path):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/f6g4.db")
    reloj = {"ahora": AHORA}
    servicio = Servicio(repo, retencion_cargas=0,
                        reloj=lambda: reloj["ahora"])
    yield servicio, reloj
    repo.cerrar()


def _proyecto(servicio, csv=CSV_S1, nombre="Tienda"):
    pid = servicio.crear_proyecto(nombre)["id"]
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
        "destino_id": salida_nodo, "salida": "correcta", "puerto": 0}])
    servicio.ejecutar_transformacion(pid)
    salida_id = servicio.repo.listar_salidas(pid)[0].id
    return pid, salida_id


def _regla(salida_id, **cambios):
    regla = {
        "salida_id": salida_id,
        "titulo_cifra": "ticket medio",
        "receta": {"rol": "indicador_media", "medida": "importe",
                   "agregacion": "media", "formato": "moneda"},
        "recorte": {"filtros": [
            {"columna": "provincia", "valores": ["Sevilla"]}]},
        "ventana": {"granularidad": "dia"},
        "condicion": {"tipo": "umbral", "comparador": "menor",
                      "umbral": 34, "persistencia": 1},
        "urgencia": "menor",
        "silencio": {"desde": "22:00", "hasta": "08:00"},
    }
    regla.update(cambios)
    return regla


def test_p1_p2_chip_cuenta_verdadera_y_tarjeta(entorno):
    servicio, _ = entorno
    pid, salida_id = _proyecto(servicio)
    # Sin avisos el chip no grita y el centro enseña (G4-1/11).
    centro = servicio.centro_avisos(pid)
    assert centro["chip"]["cuenta"] == 0
    assert centro["chip"]["texto"] == "Avisos: ninguno sin ver"
    assert centro["vacio"]["es_vacio"] is True
    assert "Avisarme cuando" in centro["vacio"]["declaracion"]
    servicio.crear_regla_aviso(pid, _regla(salida_id))
    centro = servicio.centro_avisos(pid)
    assert centro["chip"]["cuenta"] == 1
    # G5 vecino: lo menor no gotea; el chip lo declara agrupado
    # para el resumen sin contarlo como urgente.
    assert centro["chip"]["texto"] == (
        "1 aviso menor agrupado para el resumen de mañana "
        "(ticket medio)")
    assert centro["chip"]["cuenta_urgentes"] == 0
    assert centro["chip"]["cuenta_menores_agrupados"] == 1
    tarjeta = centro["tarjetas"][0]
    assert tarjeta["cifra_texto"] == "33 €"
    assert tarjeta["umbral_texto"] == "34 €"
    assert tarjeta["periodo"] == "13/12/2026"
    assert tarjeta["desde_cuando"]
    assert tarjeta["nivel_texto"] in ("Aviso", "Urgente")
    assert "frescura" in tarjeta["frescura_texto"].lower() or \
        "ejecución" in tarjeta["frescura_texto"]
    assert tarjeta["ultima_comprobacion_texto"]
    assert tarjeta["en_chip"] is True


def test_p4_visto_no_cierra_ni_reavisa_y_deshacer(entorno):
    servicio, _ = entorno
    pid, salida_id = _proyecto(servicio)
    servicio.crear_regla_aviso(pid, _regla(salida_id))
    ep = servicio.centro_avisos(pid)["tarjetas"][0]["id"]
    respuesta = servicio.marcar_visto_aviso(pid, ep)
    assert respuesta["chip"]["cuenta"] == 0
    centro = servicio.centro_avisos(pid)
    assert centro["tarjetas"][0]["estado_presentacion"] == "visto"
    assert "sigue pasando" in centro["tarjetas"][0][
        "presentacion_texto"]
    # Reevaluar lo mismo no lo devuelve al chip ni duplica.
    servicio.evaluar_avisos_dashboard(pid, "al abrir el centro")
    centro = servicio.centro_avisos(pid)
    assert centro["chip"]["cuenta"] == 0
    assert len(centro["tarjetas"]) == 1
    # Deshacer deja chip y centro como estaban (G4-14/15).
    respuesta = servicio.deshacer_presentacion_aviso(pid, ep)
    assert respuesta["chip"]["cuenta"] == 1
    assert servicio.centro_avisos(pid)["tarjetas"][0][
        "estado_presentacion"] == "sin_ver"


def test_p5_posponer_con_fecha_y_reaparece_al_vencer(entorno):
    servicio, reloj = entorno
    pid, salida_id = _proyecto(servicio)
    servicio.crear_regla_aviso(pid, _regla(salida_id))
    ep = servicio.centro_avisos(pid)["tarjetas"][0]["id"]
    respuesta = servicio.posponer_aviso(pid, ep, "manana")
    # 18/12 10:00 UTC = 11:00 Madrid; mañana 08:00 Madrid.
    assert "19/12/2026 a las 08:00" in respuesta["declaracion"]
    centro = servicio.centro_avisos(pid)
    assert centro["chip"]["cuenta"] == 0
    assert centro["tarjetas"][0]["estado_presentacion"] == "pospuesto"
    assert "19/12/2026" in centro["tarjetas"][0]["pospuesto_texto"]
    # Al vencer, si sigue pasando, vuelve al chip.
    reloj["ahora"] = AHORA + timedelta(days=1)
    centro = servicio.centro_avisos(pid)
    assert centro["chip"]["cuenta"] == 1
    # Una semana también escribe su fecha; otra cosa se rechaza.
    respuesta = servicio.posponer_aviso(pid, ep, "semana")
    assert "26/12/2026 a las 08:00" in respuesta["declaracion"]
    with pytest.raises(ValueError, match="Posponer"):
        servicio.posponer_aviso(pid, ep, "luego")


def test_p6_ajustar_reevalua_sin_duplicar_ni_perder_desde(entorno):
    servicio, _ = entorno
    pid, salida_id = _proyecto(servicio)
    creada = servicio.crear_regla_aviso(pid, _regla(salida_id))
    antes = servicio.centro_avisos(pid)["tarjetas"][0]
    # Ajustar a 35: sigue pasando, mismo episodio y desde cuándo.
    servicio.editar_regla_aviso(pid, creada["id"], _regla(
        salida_id,
        condicion={"tipo": "umbral", "comparador": "menor",
                   "umbral": 35, "persistencia": 1}))
    centro = servicio.centro_avisos(pid)
    assert len(centro["tarjetas"]) == 1
    assert centro["tarjetas"][0]["id"] == antes["id"]
    assert centro["tarjetas"][0]["desde_cuando"] == antes["desde_cuando"]
    # Ajustar a 30: se resuelve y el chip baja a cero (G4-15).
    servicio.editar_regla_aviso(pid, creada["id"], _regla(
        salida_id,
        condicion={"tipo": "umbral", "comparador": "menor",
                   "umbral": 30, "persistencia": 1}))
    centro = servicio.centro_avisos(pid)
    assert centro["tarjetas"] == []
    assert centro["chip"]["cuenta"] == 0
    assert centro["hay_resueltos"] is True
    assert "resueltos" in centro["vacio"]["declaracion"]


def test_p3_ver_en_panel_recorte_declarado(entorno):
    servicio, _ = entorno
    pid, salida_id = _proyecto(servicio)
    servicio.crear_regla_aviso(pid, _regla(salida_id))
    centro = servicio.centro_avisos(pid)
    tarjeta = centro["tarjetas"][0]
    assert tarjeta["ver_en_panel"]["recorte_texto"] == \
        "con provincia = Sevilla"
    assert "deshacer" in tarjeta["ver_en_panel"]["declaracion"]
    datos = servicio.ver_en_panel_aviso(pid, tarjeta["id"])
    assert datos["recorte"]["filtros"] == [
        {"columna": "provincia", "valores": ["Sevilla"]}]
    assert datos["periodo_clave"] == "2026-12-13"
    assert datos["cifra_texto"] == "33 €"
    assert "No se guarda" in datos["declaracion"]


def test_p9_p12_vigilas_completo_y_no_evaluable(entorno):
    servicio, _ = entorno
    pid, salida_id = _proyecto(servicio)
    creada = servicio.crear_regla_aviso(pid, _regla(salida_id))
    pausada = servicio.crear_regla_aviso(pid, _regla(
        salida_id, estado="pausada",
        condicion={"tipo": "umbral", "comparador": "mayor",
                   "umbral": 90, "persistencia": 1}))
    centro = servicio.centro_avisos(pid)
    vigilas = {r["id"]: r for r in centro["avisos_que_vigilas"]}
    assert set(vigilas) == {creada["id"], pausada["id"]}
    assert "pasando ahora" in vigilas[creada["id"]]["estado_texto"]
    assert "Pausada" in vigilas[pausada["id"]]["estado_texto"]
    # Otro proyecto no ve reglas ajenas (G4-16).
    pid2, _ = _proyecto(servicio, nombre="Otra")
    centro2 = servicio.centro_avisos(pid2)
    assert centro2["avisos_que_vigilas"] == []
    assert centro2["chip"]["cuenta"] == 0
    with pytest.raises(ValueError, match="no existe"):
        servicio.marcar_visto_aviso(
            pid2, centro["tarjetas"][0]["id"])


def test_p17_personales_fuera_de_tarjeta_chip_y_payload(entorno):
    servicio, _ = entorno
    pid, salida_id = _proyecto(servicio)
    servicio.crear_regla_aviso(pid, _regla(
        salida_id,
        recorte={"filtros": [
            {"columna": "cliente_nombre",
             "valores": ["Cliente Secreto"]}]},
        condicion={"tipo": "umbral", "comparador": "menor",
                   "umbral": 34, "persistencia": 1}))
    centro = servicio.centro_avisos(pid)
    texto = json.dumps(centro, ensure_ascii=False, default=str)
    assert "Cliente Secreto" not in texto
    assert "dato personal oculto" in texto
    assert centro["chip"]["cuenta"] == 1


def test_p2_orden_urgente_primero(entorno):
    servicio, _ = entorno
    pid, salida_id = _proyecto(servicio)
    servicio.crear_regla_aviso(pid, _regla(salida_id))
    servicio.crear_regla_aviso(pid, _regla(
        salida_id, titulo_cifra="ticket urgente", urgencia="urgente",
        condicion={"tipo": "umbral", "comparador": "menor",
                   "umbral": 40, "persistencia": 1}))
    centro = servicio.centro_avisos(pid)
    assert centro["chip"]["cuenta"] == 2
    # G5 vecino: urgente al momento y menor agrupado, distinguidos.
    assert centro["chip"]["texto"] == (
        "1 aviso urgente: ticket urgente; 1 aviso menor agrupado "
        "para el resumen de mañana (ticket medio)")
    assert centro["tarjetas"][0]["urgencia"] == "urgente"
    assert centro["tarjetas"][0]["nivel_texto"] == "Urgente"


def test_api_centro_y_acciones(entorno, tmp_path):
    servicio, _ = entorno
    pid, salida_id = _proyecto(servicio)
    servicio.crear_regla_aviso(pid, _regla(salida_id))
    cliente = TestClient(crear_app(servicio))
    base = f"/api/proyectos/{pid}/dashboard/avisos"
    centro = cliente.get(f"{base}/centro")
    assert centro.status_code == 200
    assert centro.json()["chip"]["cuenta"] == 1
    ep = centro.json()["tarjetas"][0]["id"]
    visto = cliente.post(f"{base}/episodios/{ep}/visto", json={})
    assert visto.status_code == 200
    assert visto.json()["chip"]["cuenta"] == 0
    deshecho = cliente.post(
        f"{base}/episodios/{ep}/deshacer-presentacion", json={})
    assert deshecho.json()["chip"]["cuenta"] == 1
    pospuesto = cliente.post(
        f"{base}/episodios/{ep}/posponer",
        json={"datos": {"hasta": "semana"}})
    assert pospuesto.json()["chip"]["cuenta"] == 0
    ver = cliente.post(f"{base}/episodios/{ep}/ver-en-panel", json={})
    assert ver.status_code == 200
    assert ver.json()["periodo_clave"] == "2026-12-13"
    ajeno = cliente.get(
        "/api/proyectos/no-existe/dashboard/avisos/centro")
    assert ajeno.status_code in (400, 404, 422)


def test_interfaz_centro_b_chip_y_sin_promesas_falsas():
    assert 'id="dashboard-avisos-chip"' in HTML
    assert 'id="dialogo-centro-avisos"' in HTML
    assert "centro-aviso-tarjeta" in HTML
    for texto in ("Ver en el panel", "Posponer hasta mañana",
                  "Posponer una semana", "Ajustar aviso",
                  "Avisos que vigilas",
                  "+ Nuevo aviso desde un indicador",
                  "Un aviso por problema"):
        assert texto in JS, texto
    # Sin correo ni enlace para compartir el aviso (G4-16).
    aplicacion = (RAIZ / "src/etlmaster/aplicacion.py").read_text(
        encoding="utf-8")
    assert "sin enlace para compartir el aviso" in aplicacion
    assert "Todavía no hay centro de avisos" not in JS


def test_version_0_11_175():
    assert __version__ == "0.11.263"
    assert 'version = "0.11.263"' in (
        RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.263" in HTML


# -- Corrección tras QA ciega 0.11.172 (13+7+0): P2/P5/P7/P12/P13/
# P14/P20, con cuentas a mano sobre la misma siembra S1. ----------


def test_correccion_p2_menores_ordenados_por_desde_cuando(entorno):
    servicio, _ = entorno
    pid, salida_id = _proyecto(servicio)
    # Creada primero la reciente: mayor de 32 solo pasa el 13/12
    # (33 €; el 12/12 vale 30,50 y no pasa), desde 13/12.
    servicio.crear_regla_aviso(pid, _regla(
        salida_id, titulo_cifra="ticket reciente",
        condicion={"tipo": "umbral", "comparador": "mayor",
                   "umbral": 32, "persistencia": 1}))
    # Creada después la antigua: menor de 34 pasa toda la semana
    # (32…33, siempre bajo 34), desde 07/12.
    servicio.crear_regla_aviso(pid, _regla(salida_id))
    centro = servicio.centro_avisos(pid)
    assert centro["chip"]["cuenta"] == 2
    assert [t["desde_cuando"] for t in centro["tarjetas"]] == [
        "07/12/2026", "13/12/2026"]
    assert centro["tarjetas"][0]["titulo_corto"] == "ticket medio"


def test_correccion_p5_pospuesto_que_empeora_reaparece(entorno):
    servicio, reloj = entorno
    pid, salida_id = _proyecto(servicio)
    servicio.crear_regla_aviso(pid, _regla(salida_id))
    ep = servicio.centro_avisos(pid)["tarjetas"][0]["id"]
    # 33 frente a 34: alejamiento 2,9 %, pospuesto una semana.
    servicio.posponer_aviso(pid, ep, "semana")
    centro = servicio.centro_avisos(pid)
    assert centro["chip"]["cuenta"] == 0
    assert centro["tarjetas"][0]["estado_presentacion"] == "pospuesto"
    assert centro["tarjetas"][0]["pospuesto_en"]
    # Día nuevo 14/12 con 20 €: alejamiento 41 % (≥10 % declarado),
    # reaparece antes de vencer, como el visto (G4-5).
    flujo = servicio.obtener_flujo(pid)
    fuente = next(n for n in flujo["nodos"] if n["tipo"] == "fuente")
    reloj["ahora"] = AHORA + timedelta(days=1)
    servicio.recargar_fuente(
        pid, fuente["fuente_id"], "ventas.csv",
        CSV_S1 + b"2026-12-14,Sevilla,web,Cliente Secreto,20\n")
    servicio.ejecutar_transformacion(pid)
    centro = servicio.centro_avisos(pid)
    assert centro["chip"]["cuenta"] == 1
    tarjeta = centro["tarjetas"][0]
    assert tarjeta["id"] == ep
    assert tarjeta["estado_presentacion"] == "empeorado"
    assert "empeorado de forma declarada" in tarjeta[
        "presentacion_texto"]


def test_correccion_p7_p20_fuente_tarde_cifra_no_cuenta(entorno):
    servicio, reloj = entorno
    pid, salida_id = _proyecto(servicio)
    servicio.crear_regla_aviso(pid, _regla(salida_id))
    centro = servicio.centro_avisos(pid)
    assert centro["chip"]["cuenta"] == 1
    assert "Sin cadencia declarada" in centro["tarjetas"][0][
        "frescura_texto"]
    # Cadencia de 1 día declarada y 10 días sin llegada: al abrir
    # el centro se avisa de la fuente, no de la cifra vieja.
    servicio.guardar_cadencia_fuente(pid, salida_id, "ventas.csv", 1)
    reloj["ahora"] = AHORA + timedelta(days=10)
    servicio.evaluar_avisos_dashboard(pid, "al abrir el centro")
    centro = servicio.centro_avisos(pid)
    # Chip 1 = solo la fuente; la cifra no se cuenta dos veces.
    assert centro["chip"]["cuenta"] == 1
    assert "fuente" in centro["chip"]["texto"]
    por_tipo = {t["tipo"]: t for t in centro["tarjetas"]}
    cifra = por_tipo["cifra"]
    assert cifra["en_chip"] is False
    assert cifra["no_evaluable"] is True
    assert cifra["estado_presentacion"] == "no_evaluable"
    assert "Sin cadencia declarada" not in cifra["frescura_texto"]
    assert "Sin cadencia declarada" not in json.dumps(
        cifra, ensure_ascii=False, default=str)
    assert "tarde" in cifra["frescura_texto"]
    assert "28/12/2026" in cifra["ultima_comprobacion_texto"]
    fuente = por_tipo["fuente"]
    assert fuente["en_chip"] is True
    assert "Última llegada" in fuente["frescura_texto"]
    assert "cadencia esperada: cada día" in fuente["frescura_texto"]
    assert "Frescura no declarada" not in fuente["frescura_texto"]
    vigilas = centro["avisos_que_vigilas"][0]
    assert "no se ha podido comprobar" in vigilas["estado_texto"]
    assert "28/12/2026" in vigilas["ultima_comprobacion_texto"]


def test_correccion_p12_no_evaluable_no_cuenta_y_se_dice(entorno):
    servicio, reloj = entorno
    pid, salida_id = _proyecto(servicio)
    creada = servicio.crear_regla_aviso(pid, _regla(salida_id))
    assert servicio.centro_avisos(pid)["chip"]["cuenta"] == 1
    # La salida vigilada desaparece del proyecto.
    fila = servicio.repo.obtener_regla_aviso_dashboard(creada["id"])
    fila["salida_id"] = "salida-que-ya-no-existe"
    servicio.repo.guardar_regla_aviso_dashboard(fila)
    reloj["ahora"] = AHORA + timedelta(days=1)
    servicio.evaluar_avisos_dashboard(pid, "al abrir el centro")
    centro = servicio.centro_avisos(pid)
    # La tarjeta anterior no sigue contando con comprobación vieja.
    assert centro["chip"]["cuenta"] == 0
    tarjeta = centro["tarjetas"][0]
    assert tarjeta["no_evaluable"] is True
    assert tarjeta["en_chip"] is False
    assert tarjeta["nivel_texto"] == "No se ha podido comprobar"
    assert "19/12/2026" in tarjeta["ultima_comprobacion_texto"]
    assert "ni es un «no pasa nada»" in tarjeta["presentacion_texto"]
    vigilas = centro["avisos_que_vigilas"][0]
    assert "No se puede vigilar" in vigilas["estado_texto"]
    assert "19/12/2026" in vigilas["ultima_comprobacion_texto"]


def test_correccion_p14_deshacer_borrado_deja_como_estaba(entorno):
    servicio, _ = entorno
    pid, salida_id = _proyecto(servicio)
    creada = servicio.crear_regla_aviso(pid, _regla(salida_id))
    antes = servicio.centro_avisos(pid)["tarjetas"][0]
    servicio.marcar_visto_aviso(pid, antes["id"])
    assert servicio.centro_avisos(pid)["chip"]["cuenta"] == 0
    borrada = servicio.borrar_regla_aviso(pid, creada["id"], True)
    assert "episodios" in borrada["declaracion"]
    assert "tal cual" in borrada["declaracion"]
    assert servicio.centro_avisos(pid)["tarjetas"] == []
    vuelta = servicio.deshacer_borrado_regla_aviso(
        pid, borrada["deshacer_token"])
    assert vuelta["id"] == creada["id"]
    centro = servicio.centro_avisos(pid)
    # Mismo episodio visto, mismo desde cuándo y mismo chip (0).
    assert centro["chip"]["cuenta"] == 0
    tarjeta = centro["tarjetas"][0]
    assert tarjeta["id"] == antes["id"]
    assert tarjeta["desde_cuando"] == antes["desde_cuando"]
    assert tarjeta["estado_presentacion"] == "visto"


def test_correccion_p13_p14_interfaz_chip_vivo_y_confirmacion():
    # Chip vivo con el panel abierto, sin robar foco (G4-13).
    assert "arrancarSondeoChipAvisos" in JS
    assert "refrescarChipAvisos(true)" in JS
    assert "document.hidden" in JS
    # Confirmación de borrado declara los episodios antes (G4-14)
    # y la tarjeta no evaluable dice última cifra conocida.
    assert "Se borra con sus" in JS
    assert "volverá tal cual estaba" in JS
    assert "Última cifra conocida" in JS
    assert "Última comprobación: " in JS


# -- Corrección 2 tras QA ciega 0.11.173 (16+3+1): P3/P10/P14/P19,
# con cuentas a mano sobre la misma siembra S1. -------------------


def _definicion_con_filtro_provincia(servicio, pid, salida_id,
                                     excluir):
    """Panel que ya tiene filtro de provincia, como el de la QA.

    El 13/12 Sevilla vale 33 € y Cadiz 100 €: sin filtrar la media
    es 66,50 €; con provincia = Sevilla cuadra con la tarjeta
    (33 €) y con «el resto» vale 100 €.
    """
    panel = servicio.crear_panel_arranque(pid)
    definicion = panel["definicion"]
    definicion["filtros"] = [
        f for f in definicion["filtros"]
        if (f.get("opciones") or {}).get("arranque", {}).get("rol")
        != "filtro_categoria"]
    definicion["filtros"].append({
        "id": "arranque-categoria", "tipo": "filtro",
        "titulo": "Provincia",
        "posicion": {"x": 0, "y": 0, "ancho": 3, "alto": 2},
        "bloqueada": False, "informe_id": None,
        "datos": {
            "avisos": [], "tipo_filtro": "categoria",
            "seleccion": ["Sevilla"], "excluir": excluir,
            "opciones": [
                {"valor": "Sevilla", "etiqueta": "Sevilla"},
                {"valor": "Cadiz", "etiqueta": "Cadiz"}],
            "limites": None,
            "afectadas": ["arranque-media", "arranque-detalle"]},
        "opciones": {"arranque": {
            "rol": "filtro_categoria", "salida_id": salida_id,
            "columna": "provincia"}}})
    definicion["arranque"]["interaccion"] = {
        "periodo_exacto": {
            "columna": "fecha", "desde": "2026-12-13",
            "hasta": "2026-12-14", "etiqueta": "13/12/2026"}}
    return definicion


def test_correccion2_p3_ver_en_panel_sin_origen_filtra_y_cuadra(
        entorno):
    servicio, _ = entorno
    pid, salida_id = _proyecto(servicio)
    # Regla sin panel ni pieza de origen, como la de la QA.
    servicio.crear_regla_aviso(pid, _regla(salida_id))
    tarjeta = servicio.centro_avisos(pid)["tarjetas"][0]
    datos = servicio.ver_en_panel_aviso(pid, tarjeta["id"])
    assert datos["panel_id"] is None
    assert datos["pieza_id"] is None
    assert datos["cifra_texto"] == "33 €"
    # Reaplicado sobre el filtro que ya tiene el panel (con el
    # excluir a false que ponía el cliente): la media vista es
    # 33 €, la de la tarjeta, no 66,50 € sin filtrar.
    definicion = _definicion_con_filtro_provincia(
        servicio, pid, salida_id, excluir=False)
    respuesta = servicio.recalcular_interaccion_dashboard(
        pid, definicion, ["arranque-media", "arranque-detalle"])
    por_id = {p["id"]: p["datos"] for p in respuesta["piezas"]}
    assert por_id["arranque-media"]["valor"] == 33
    # «El resto» excluye las nombradas: solo Cadiz, 100 €.
    definicion = _definicion_con_filtro_provincia(
        servicio, pid, salida_id, excluir=True)
    respuesta = servicio.recalcular_interaccion_dashboard(
        pid, definicion, ["arranque-media"])
    assert respuesta["piezas"][0]["datos"]["valor"] == 100
    # Excluir no booleano se rechaza en llano, no se ignora.
    definicion = _definicion_con_filtro_provincia(
        servicio, pid, salida_id, excluir="si")
    with pytest.raises(ValueError, match="sí o no"):
        servicio.recalcular_interaccion_dashboard(
            pid, definicion, ["arranque-media"])


def test_correccion2_p3_rango_nuevo_reaplicado_recorta(entorno):
    servicio, _ = entorno
    pid, salida_id = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    definicion = panel["definicion"]
    # Filtro de rango recién creado al reaplicar, sin límites
    # conocidos: importe desde 90 solo deja Cadiz (100 €).
    definicion["filtros"].append({
        "id": "aviso-filtro-importe", "tipo": "filtro",
        "titulo": "Importe",
        "posicion": {"x": 0, "y": 0, "ancho": 3, "alto": 2},
        "bloqueada": False, "informe_id": None,
        "datos": {"tipo_filtro": "rango",
                  "seleccion": {"desde": 90, "hasta": None},
                  "opciones": [],
                  "afectadas": ["arranque-media"]},
        "opciones": {"arranque": {
            "rol": "filtro_rango", "salida_id": salida_id,
            "columna": "importe"}}})
    respuesta = servicio.recalcular_interaccion_dashboard(
        pid, definicion, ["arranque-media"])
    assert respuesta["piezas"][0]["datos"]["valor"] == 100


def test_correccion2_p14_deshacer_no_es_de_otro_proyecto(entorno):
    servicio, _ = entorno
    pid, salida_id = _proyecto(servicio)
    creada = servicio.crear_regla_aviso(pid, _regla(salida_id))
    borrada = servicio.borrar_regla_aviso(pid, creada["id"], True)
    pid2, _ = _proyecto(servicio, nombre="Otra")
    # Pedirlo desde otro proyecto no lo restaura ni lo consume.
    with pytest.raises(ValueError, match="Ya no se puede deshacer"):
        servicio.deshacer_borrado_regla_aviso(
            pid2, borrada["deshacer_token"])
    assert servicio.centro_avisos(pid2)["avisos_que_vigilas"] == []
    vuelta = servicio.deshacer_borrado_regla_aviso(
        pid, borrada["deshacer_token"])
    assert vuelta["id"] == creada["id"]
    assert servicio.centro_avisos(pid)["chip"]["cuenta"] == 1


def test_correccion2_p10_p14_p19_interfaz():
    # P10: sin cifras alertables se declara qué falta y dónde se
    # añade, sin botón que finge.
    assert "no tiene ninguna cifra que pueda" in JS
    assert "falta un indicador" in JS
    assert "no se finge un aviso sin cifra" in JS
    # P14: el deshacer solo se pinta en su proyecto, en el centro
    # y en el editor.
    assert "centroAvisos.deshacerProyectoId === estado.proyectoId" \
        in JS
    assert "editorAviso.deshacerProyectoId === estado.proyectoId" \
        in JS
    # P3 cliente: excluir solo viaja si es «el resto».
    assert "delete piezaFiltro.datos.excluir" in JS
    assert "excluir: Boolean(filtro.excluir)" not in JS
    # P19: a 320 el pie del centro no flota sobre el texto.
    assert "#dialogo-centro-avisos .aviso-pie{position:static}" \
        in HTML


# -- Corrección 3 tras QA ciega 0.11.174 (17+2+1): P3/P14/P17,
# con cuentas a mano sobre la misma siembra S1. -------------------


def _definicion_vista_aviso(servicio, pid, interaccion):
    panel = servicio.crear_panel_arranque(pid)
    definicion = panel["definicion"]
    definicion.setdefault("arranque", {})["interaccion"] = interaccion
    return definicion


def test_correccion3_p17_ver_en_panel_sin_valor_personal(entorno):
    servicio, _ = entorno
    pid, salida_id = _proyecto(servicio)
    servicio.crear_regla_aviso(pid, _regla(
        salida_id,
        recorte={"filtros": [
            {"columna": "cliente_nombre",
             "valores": ["Cliente Secreto"]}]}))
    tarjeta = servicio.centro_avisos(pid)["tarjetas"][0]
    assert tarjeta["cifra_texto"] == "33 €"
    datos = servicio.ver_en_panel_aviso(pid, tarjeta["id"])
    # Ni filtro ni título ni declaración llevan el valor exacto.
    assert "Cliente Secreto" not in json.dumps(
        datos, ensure_ascii=False, default=str)
    assert datos["recorte"]["filtros"] == [{
        "columna": "cliente_nombre",
        "valores": ["(dato personal oculto)"],
        "personal_oculto": True}]
    assert "se aplica por dentro" in datos["declaracion"]
    # La vista lleva solo la referencia y la cifra cuadra: el
    # 13/12 Cliente Secreto vale 33 € y Otro Secreto 100 € queda
    # fuera por dentro, sin que el valor viaje en la definición.
    definicion = _definicion_vista_aviso(servicio, pid, {
        "periodo_exacto": {
            "columna": "fecha", "desde": "2026-12-13",
            "hasta": "2026-12-14", "etiqueta": "13/12/2026"},
        "aviso_recorte": {"episodio_id": tarjeta["id"]}})
    # La interacción solo lleva la referencia (el catálogo de
    # opciones del filtro de arranque es dato del propio panel).
    assert "Cliente Secreto" not in json.dumps(
        definicion["arranque"]["interaccion"], ensure_ascii=False)
    respuesta = servicio.recalcular_interaccion_dashboard(
        pid, definicion, ["arranque-media"])
    assert respuesta["piezas"][0]["datos"]["valor"] == 33
    detalle = servicio.detalle_interaccion_dashboard(
        pid, definicion, "arranque-detalle")
    assert detalle["total_filas"] == 1
    # Guardar esa vista tampoco guarda el valor: solo la
    # referencia, y al recargar la cifra sigue cuadrando.
    panel = servicio.crear_panel_dashboard(
        pid, nombre="Vista aviso", definicion=definicion)
    assert panel["definicion"]["arranque"]["interaccion"][
        "aviso_recorte"] == {"episodio_id": tarjeta["id"]}
    # Referencia de otro proyecto: se rechaza, no se finge.
    pid2, _ = _proyecto(servicio, nombre="Otra")
    definicion2 = _definicion_vista_aviso(servicio, pid2, {
        "aviso_recorte": {"episodio_id": tarjeta["id"]}})
    with pytest.raises(ValueError, match="no existe"):
        servicio.recalcular_interaccion_dashboard(
            pid2, definicion2, ["arranque-media"])


def test_correccion3_p17_cruce_personal_sin_valor(entorno):
    servicio, _ = entorno
    pid, salida_id = _proyecto(servicio)
    servicio.crear_regla_aviso(pid, _regla(
        salida_id,
        recorte={"filtros": [], "cruce": {
            "columna": "cliente_nombre",
            "valores": ["Cliente Secreto"]}}))
    tarjeta = servicio.centro_avisos(pid)["tarjetas"][0]
    datos = servicio.ver_en_panel_aviso(pid, tarjeta["id"])
    assert "Cliente Secreto" not in json.dumps(
        datos, ensure_ascii=False, default=str)
    assert datos["recorte"]["cruce"]["valores"] == [
        "(dato personal oculto)"]
    assert datos["recorte"]["cruce"]["personal_oculto"] is True
    definicion = _definicion_vista_aviso(servicio, pid, {
        "periodo_exacto": {
            "columna": "fecha", "desde": "2026-12-13",
            "hasta": "2026-12-14", "etiqueta": "13/12/2026"},
        "aviso_recorte": {"episodio_id": tarjeta["id"]}})
    respuesta = servicio.recalcular_interaccion_dashboard(
        pid, definicion, ["arranque-media"])
    assert respuesta["piezas"][0]["datos"]["valor"] == 33


def test_correccion3_p3_rango_previo_retirado_cuadra(entorno):
    servicio, _ = entorno
    pid, salida_id = _proyecto(servicio)
    servicio.crear_regla_aviso(pid, _regla(salida_id))
    tarjeta = servicio.centro_avisos(pid)["tarjetas"][0]
    assert tarjeta["cifra_texto"] == "33 €"
    # Con el rango previo «importe desde 100» puesto, la vista
    # reaplicada enseñaba 100 € (solo Cadiz), no la tarjeta: por
    # eso el cliente lo retira y lo declara al saltar (P3).
    definicion = _definicion_con_filtro_provincia(
        servicio, pid, salida_id, excluir=False)
    definicion["filtros"].append({
        "id": "filtro-importe-previo", "tipo": "filtro",
        "titulo": "Importe",
        "posicion": {"x": 0, "y": 0, "ancho": 3, "alto": 2},
        "bloqueada": False, "informe_id": None,
        "datos": {"avisos": [], "tipo_filtro": "rango",
                  "seleccion": {"desde": 100, "hasta": None},
                  "opciones": [],
                  "limites": {"minimo": 28.4, "maximo": 100,
                              "paso": None},
                  "afectadas": ["arranque-media"]},
        "opciones": {"arranque": {
            "rol": "filtro_rango", "salida_id": salida_id,
            "columna": "importe"}}})
    respuesta = servicio.recalcular_interaccion_dashboard(
        pid, definicion, ["arranque-media"])
    assert respuesta["piezas"][0]["datos"]["valor"] != 33
    # Retirado el rango previo (selección a sin límites, como
    # hace el cliente), la media vista es la de la tarjeta.
    for filtro in definicion["filtros"]:
        if filtro["id"] == "filtro-importe-previo":
            filtro["datos"]["seleccion"] = {
                "desde": None, "hasta": None}
    respuesta = servicio.recalcular_interaccion_dashboard(
        pid, definicion, ["arranque-media"])
    assert respuesta["piezas"][0]["datos"]["valor"] == 33


def test_correccion3_p3_p14_p17_interfaz():
    # P3: todo filtro previo que no sea del recorte se retira y
    # se declara en la banda; deshacer devuelve la vista.
    assert "se ha retirado mientras miras el aviso" in JS
    assert "Para que la cifra vista sea la de la " in JS
    assert "el cruce que tenías puesto" in JS
    assert "la comparación que tenías puesta" in JS
    assert "Deshacer devuelve tu vista anterior tal cual" in JS
    # P17 cliente: solo la referencia al episodio, nunca el valor.
    assert "personal_oculto" in JS
    assert "aviso_recorte = {" in JS
    assert "episodio_id: datos.episodio_id" in JS
    # P14: el botón vive en el pie, junto al resultado que lo
    # promete y junto a Cerrar; ya no se pinta en el cuerpo.
    pie = HTML.split('id="dialogo-centro-avisos"')[1]
    assert pie.index('id="centro-avisos-resultado"') < \
        pie.index('id="centro-deshacer-borrado"') < \
        pie.index('id="centro-avisos-cerrar"')
    assert 'id="centro-deshacer-borrado">Deshacer borrado</button></p>' \
        not in JS
    assert "botonDeshacerBorrado.hidden" in JS
    assert "deshacer.scrollIntoView" in JS
