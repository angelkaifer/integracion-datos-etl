"""F6 Grupo 5: resumen diario y silencio (matriz 18, D8 A).

Lo menor se agrupa en el resumen del día en vez de gotear al chip
y el silencio del proyecto ordena qué sube, salvo lo urgente, que
siempre se ve; el centro enseña todo. Siembra S12 con reloj
inyectado en Europe/Madrid: 2 menores nuevos abiertos, 1 urgente,
1 menor que abre y se resuelve en el tramo (nuevo y resuelto,
QA G5 P4), 1 fuente tarde conocida y 1 pospuesto que sigue pasando.
Sin histórico (G6), sin correo y sin tocar Programar.
"""
import json
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from etlmaster import __version__
from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.dashboard_avisos import en_silencio
from etlmaster.persistencia import crear_repositorio

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(
    encoding="utf-8")
# 18/12/2026 10:00 UTC = 11:00 en Madrid.
AHORA = datetime(2026, 12, 18, 10, 0, tzinfo=UTC)

CSV_S1 = (
    b"fecha,provincia,canal,cliente_nombre,importe\n"
    b"2026-12-07,Sevilla,web,Cliente Secreto,32\n"
    b"2026-12-13,Sevilla,web,Cliente Secreto,33\n"
    b"2026-12-13,Cadiz,web,Otro Secreto,100\n"
)


@pytest.fixture()
def entorno(tmp_path):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/f6g5.db")
    reloj = {"ahora": AHORA}
    servicio = Servicio(repo, retencion_cargas=0,
                        reloj=lambda: reloj["ahora"])
    yield servicio, reloj
    repo.cerrar()


def _proyecto(servicio, nombre="Tienda"):
    pid = servicio.crear_proyecto(nombre)["id"]
    servicio.subir_fuente(pid, "ventas.csv", CSV_S1)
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


def _regla(salida_id, titulo, urgencia="menor", umbral=90, **cambios):
    regla = {
        "salida_id": salida_id,
        "titulo_cifra": titulo,
        "receta": {"rol": "indicador_media", "medida": "importe",
                   "agregacion": "media", "formato": "moneda"},
        "recorte": {"filtros": [
            {"columna": "provincia", "valores": ["Sevilla"]}]},
        "ventana": {"granularidad": "dia"},
        "condicion": {"tipo": "umbral", "comparador": "mayor",
                      "umbral": umbral, "persistencia": 1},
        "urgencia": urgencia,
        "silencio": {"desde": "22:00", "hasta": "08:00"},
    }
    regla.update(cambios)
    return regla


def _episodio(servicio, pid, regla_id, tipo="umbral",
              urgencia="menor", nivel="ambar", estado="abierto",
              abierta=None, resuelta=None, detalle=None):
    abierta = abierta or AHORA
    episodio = {
        "id": uuid.uuid4().hex, "proyecto_id": pid,
        "regla_id": regla_id, "clave": f"siembra-{uuid.uuid4().hex[:8]}",
        "tipo": tipo, "estado": estado, "nivel": nivel,
        "urgencia": urgencia, "cifra": 20.0, "umbral": 30.0,
        "desde_clave": "2026-12-18", "desde_etiqueta": "18/12/2026",
        "periodo_clave": "2026-12-18",
        "periodo_etiqueta": "18/12/2026",
        "abierta_en": abierta, "ultima_comprobacion_en": abierta,
        "resuelta_en": resuelta,
        "cifra_resolucion": 35.0 if resuelta else None,
        "anterior_id": None,
        "detalle": {
            "frase": "Avísame si la cifra sembrada pasa",
            "declaracion": "Episodio sembrado para el resumen.",
            "cifra_texto": "20 €", "umbral_texto": "30 €",
            "frescura": "Datos de la última ejecución.",
            "recorte": "con provincia = Sevilla",
            **(detalle or {}),
        },
        "version_esquema": 1, "orden": 0,
    }
    servicio.repo.guardar_episodio_aviso_dashboard(episodio)
    return episodio["id"]


def _siembra_s12(servicio, pid, salida_id):
    """2 menores + 1 urgente + 1 resuelto + fuente + pospuesto."""
    reglas = {}
    for indice, (titulo, urgencia) in enumerate((
            ("menor uno", "menor"), ("menor dos", "menor"),
            ("urgente uno", "urgente"), ("resuelto uno", "menor"),
            ("fuente vigilada", "menor"), ("pospuesto uno", "menor"))):
        reglas[titulo] = servicio.crear_regla_aviso(
            pid, _regla(salida_id, titulo, urgencia,
                        umbral=90 + indice))["id"]
    ids = {}
    ids["menor1"] = _episodio(servicio, pid, reglas["menor uno"])
    ids["menor2"] = _episodio(servicio, pid, reglas["menor dos"])
    ids["urgente"] = _episodio(
        servicio, pid, reglas["urgente uno"], urgencia="urgente",
        nivel="rojo")
    ids["resuelto"] = _episodio(
        servicio, pid, reglas["resuelto uno"], estado="resuelto",
        abierta=AHORA - timedelta(hours=2),
        resuelta=AHORA + timedelta(hours=1))
    ids["fuente"] = _episodio(
        servicio, pid, reglas["fuente vigilada"], tipo="fuente",
        detalle={"fuente": {"nombre": "ventas.csv", "tarde": True,
                            "cadencia_dias": 1,
                            "llegada_texto": "15/12/2026",
                            "dias_sin_actualizar": 3}})
    ids["pospuesto"] = _episodio(
        servicio, pid, reglas["pospuesto uno"],
        detalle={
            "pospuesto_hasta": (AHORA + timedelta(days=3)).isoformat(),
            "pospuesto_en": AHORA.isoformat()})
    return reglas, ids


def test_s12_silencio_2300_y_resumen_0830(entorno):
    servicio, reloj = entorno
    pid, salida_id = _proyecto(servicio)
    _siembra_s12(servicio, pid, salida_id)
    # 23:00 Madrid: urgente en el chip, menores no suben ni se
    # anuncian; el centro enseña todo con el silencio declarado.
    reloj["ahora"] = datetime(2026, 12, 18, 22, 0, tzinfo=UTC)
    centro = servicio.centro_avisos(pid)
    assert centro["silencio_vigente"] is True
    assert centro["silencio_fin"] == "08:00"
    assert centro["chip"]["cuenta_urgentes"] == 1
    assert centro["chip"]["cuenta_menores_agrupados"] == 0
    assert centro["chip"]["cuenta_menores_silenciados"] == 3
    assert centro["chip"]["cuenta"] == 1
    assert "urgente" in centro["chip"]["texto"]
    assert len(centro["tarjetas"]) == 5
    assert "hora de silencio" in centro["silencio_declarado"]
    # Primer acceso del día siguiente 08:30 Madrid: un solo
    # resumen compuesto entonces, cuadrado con la siembra.
    reloj["ahora"] = datetime(2026, 12, 19, 7, 30, tzinfo=UTC)
    centro = servicio.centro_avisos(pid)
    resumen = centro["resumen"]
    assert resumen["titulo"] == "Resumen de ayer"
    assert "19/12/2026 a las 08:30" in resumen["compuesto_texto"]
    assert "18/12/2026" in resumen["declaracion"]
    assert "no se envió nada" in resumen["declaracion"]
    assert resumen["cuentas"] == {
        "menores_nuevos": 3, "menores_pendientes": 0,
        "fuente_tarde": 1, "resueltos": 1, "urgentes_nuevos": 1,
        "no_evaluables": 0}
    assert resumen["nada_urgente"] is False
    # Chip: urgente al momento + menores agrupados en el resumen,
    # sin contarlos como urgentes; el pospuesto no es novedad.
    assert centro["chip"]["cuenta"] == 4
    assert centro["chip"]["cuenta_urgentes"] == 1
    assert centro["chip"]["cuenta_menores_agrupados"] == 3
    assert "resumen con 3 avisos menores" in centro["chip"]["texto"]
    # Entrar 10 veces más: sigue habiendo un resumen de hoy.
    for _ in range(10):
        servicio.centro_avisos(pid)
    de_hoy = [r for r in servicio.repo.listar_resumenes_aviso_dashboard(pid)
              if r["dia"] == "2026-12-19"]
    assert len(de_hoy) == 1
    # Marcarlo visto lo quita del chip; no reavisa al reevaluar.
    respuesta = servicio.marcar_visto_resumen_aviso(pid, resumen["id"])
    assert respuesta["chip"]["cuenta"] == 1
    servicio.evaluar_avisos_dashboard(pid, "al abrir el centro")
    centro = servicio.centro_avisos(pid)
    # Lo menor del resumen visto no vuelve; el urgente sembrado se
    # resuelve al comprobar de verdad que ya no pasa.
    assert centro["chip"]["cuenta_menores_agrupados"] == 0
    assert centro["chip"]["cuenta"] == 0
    assert centro["resumen"]["visto"] is True
    # Un urgente nuevo posterior sí sube aunque el resumen se vio.
    regla = servicio.crear_regla_aviso(
        pid, _regla(salida_id, "urgente nuevo", "urgente", umbral=99))
    _episodio(servicio, pid, regla["id"], urgencia="urgente",
              nivel="rojo", abierta=reloj["ahora"])
    centro = servicio.centro_avisos(pid)
    assert centro["chip"]["cuenta_urgentes"] == 1
    assert centro["chip"]["cuenta"] == 1


def test_p1_menor_hoy_agrupado_sin_anuncio_suelto(entorno):
    servicio, _ = entorno
    pid, salida_id = _proyecto(servicio)
    regla = servicio.crear_regla_aviso(
        pid, _regla(salida_id, "ticket medio", umbral=34,
                    condicion={"tipo": "umbral", "comparador": "menor",
                               "umbral": 34, "persistencia": 1}))
    centro = servicio.centro_avisos(pid)
    assert centro["chip"]["cuenta"] == 1
    assert centro["chip"]["cuenta_urgentes"] == 0
    assert "agrupado para el resumen de mañana" in \
        centro["chip"]["texto"]
    # No se anuncia suelto: lo anunciable es solo el resumen.
    assert centro["chip"]["anuncio_texto"] is None or \
        "Resumen" in centro["chip"]["anuncio_texto"]
    tarjeta = centro["tarjetas"][0]
    assert tarjeta["anuncio_chip"] == "menor_agrupado"
    assert "no gotea" in tarjeta["presentacion_texto"]
    assert regla["silencio_proyecto"] == {
        "desde": "22:00", "hasta": "08:00"}


def test_p2_empeorado_menor_suba_en_silencio(entorno):
    servicio, reloj = entorno
    pid, salida_id = _proyecto(servicio)
    regla = servicio.crear_regla_aviso(
        pid, _regla(salida_id, "menor empeorado"))
    _episodio(servicio, pid, regla["id"], detalle={
        "visto_en": AHORA.isoformat(),
        "empeorado_para_reavisar": True,
        "empeorado_desde": (AHORA + timedelta(hours=1)).isoformat(),
        "motivo_reaviso": "Ha empeorado de forma declarada."})
    reloj["ahora"] = datetime(2026, 12, 18, 22, 0, tzinfo=UTC)
    centro = servicio.centro_avisos(pid)
    assert centro["chip"]["cuenta_empeorados"] == 1
    assert centro["chip"]["cuenta"] == 1
    assert "ha empeorado" in centro["chip"]["texto"]


def test_p5_p14_verde_honesta_y_sin_reglas_sin_resumen(entorno):
    servicio, reloj = entorno
    pid, salida_id = _proyecto(servicio)
    centro = servicio.centro_avisos(pid)
    assert centro["resumen"] is None
    assert centro["chip"]["cuenta"] == 0
    assert centro["vacio"]["es_vacio"] is True
    servicio.crear_regla_aviso(pid, _regla(salida_id, "ticket medio"))
    reloj["ahora"] = AHORA + timedelta(days=1)
    centro = servicio.centro_avisos(pid)
    resumen = centro["resumen"]
    assert resumen["nivel"] == "verde"
    assert resumen["nada_urgente"] is True
    assert "Nada urgente" in resumen["declaracion"]
    assert resumen["cuentas"]["menores_nuevos"] == 0
    # Resumen vacío no grita en el chip.
    assert centro["chip"]["cuenta"] == 0
    assert centro["chip"]["texto"] == "Avisos: ninguno sin ver"


def test_p8_p18_silencio_configurable_misma_verdad(entorno):
    servicio, reloj = entorno
    pid, salida_id = _proyecto(servicio)
    _siembra_s12(servicio, pid, salida_id)
    reloj["ahora"] = datetime(2026, 12, 18, 22, 0, tzinfo=UTC)
    assert servicio.centro_avisos(pid)["chip"]["cuenta"] == 1
    # Sin silencio guardado desde el centro: lo menor agrupado
    # sube y el efecto se declara; el urgente no se esconde.
    respuesta = servicio.guardar_silencio_aviso(pid, None)
    assert "desde hoy, sin silencio" in respuesta["declaracion"]
    assert respuesta["chip"]["cuenta"] == 4
    assert respuesta["chip"]["cuenta_urgentes"] == 1
    # El editor lee la misma verdad en su contexto.
    contexto = servicio.contexto_editor_aviso(pid, {
        "salida_id": salida_id,
        "receta": {"rol": "indicador_media", "medida": "importe",
                   "agregacion": "media", "formato": "moneda"},
        "recorte": {"filtros": []}})
    assert contexto["silencio_proyecto"] is None
    # Horas nuevas a mitad de día: no reavisa lo ya resumido.
    respuesta = servicio.guardar_silencio_aviso(
        pid, {"desde": "21:00", "hasta": "07:00"})
    assert "desde hoy, silencio de 21:00 a 07:00" in \
        respuesta["declaracion"]
    assert respuesta["chip"]["cuenta"] == 1
    centro = servicio.centro_avisos(pid)
    assert centro["silencio"] == {"desde": "21:00", "hasta": "07:00"}
    assert centro["silencio_origen"] == "elegido"
    with pytest.raises(ValueError, match="silencio"):
        servicio.guardar_silencio_aviso(
            pid, {"desde": "22:00", "hasta": "22:00"})


def test_p9_cambio_de_hora_sin_duplicar_ni_comer_dia(entorno):
    servicio, reloj = entorno
    pid, salida_id = _proyecto(servicio)
    # 28/03/2026 11:00 Madrid (CET); el 29 se adelanta el reloj.
    reloj["ahora"] = datetime(2026, 3, 28, 10, 0, tzinfo=UTC)
    servicio.crear_regla_aviso(pid, _regla(salida_id, "ticket medio"))
    servicio.centro_avisos(pid)
    # 29/03 08:30 Madrid ya es CEST (UTC+2).
    reloj["ahora"] = datetime(2026, 3, 29, 6, 30, tzinfo=UTC)
    centro = servicio.centro_avisos(pid)
    assert centro["resumen"]["dia"] == "2026-03-29"
    assert "29/03/2026 a las 08:30" in \
        centro["resumen"]["compuesto_texto"]
    servicio.centro_avisos(pid)
    dias = [r["dia"] for r in
            servicio.repo.listar_resumenes_aviso_dashboard(pid)]
    assert dias == ["2026-03-28", "2026-03-29"]
    # Silencio puro: inicio entra, fin no, cruza medianoche.
    silencio = {"desde": "22:00", "hasta": "08:00"}
    assert en_silencio(silencio, "22:00") is True
    assert en_silencio(silencio, "07:59") is True
    assert en_silencio(silencio, "08:00") is False
    assert en_silencio(None, "23:00") is False


def test_p12_pospuesto_vencido_entra_una_vez(entorno):
    servicio, reloj = entorno
    pid, salida_id = _proyecto(servicio)
    regla = servicio.crear_regla_aviso(
        pid, _regla(salida_id, "pospuesto vencido"))
    _episodio(
        servicio, pid, regla["id"],
        abierta=AHORA - timedelta(days=2),
        detalle={
            "pospuesto_hasta": (AHORA - timedelta(hours=1)).isoformat(),
            "pospuesto_en": (AHORA - timedelta(days=2)).isoformat()})
    reloj["ahora"] = AHORA + timedelta(days=1)
    centro = servicio.centro_avisos(pid)
    assert centro["resumen"]["cuentas"]["menores_nuevos"] == 1
    assert centro["resumen"]["menores"][0]["titulo_corto"] == \
        "pospuesto vencido"


def test_p13_fuente_bloquea_urgente_sin_ser_urgente(entorno):
    servicio, reloj = entorno
    pid, salida_id = _proyecto(servicio)
    reglas, ids = _siembra_s12(servicio, pid, salida_id)
    # La regla urgente no se pudo comprobar por la fuente tarde.
    servicio.repo.guardar_comprobacion_aviso_dashboard({
        "regla_id": reglas["urgente uno"], "proyecto_id": pid,
        "comprobada_en": AHORA, "resultado": "no_evaluable",
        "motivo": "La fuente «ventas.csv» va tarde: no se avisa de "
                  "cifras con datos viejos.",
        "detalle": {"episodios_fuente_abiertos": [ids["fuente"]]}})
    reloj["ahora"] = AHORA + timedelta(days=1)
    centro = servicio.centro_avisos(pid)
    resumen = centro["resumen"]
    assert resumen["cuentas"]["fuente_tarde"] == 1
    assert resumen["cuentas"]["no_evaluables"] == 1
    fuente = resumen["fuente_tarde"][0]
    assert fuente["bloquea_reglas_urgentes"]
    assert "no un urgente encubierto" in fuente["bloqueo_texto"]
    # La tarjeta de fuente no cuenta como urgente en el chip.
    tarjeta_fuente = next(
        t for t in centro["tarjetas"] if t["id"] == ids["fuente"])
    assert tarjeta_fuente["anuncio_chip"] == "resumen"


def test_p16_personales_fuera_de_resumen_y_chip(entorno):
    servicio, reloj = entorno
    pid, salida_id = _proyecto(servicio)
    regla = servicio.crear_regla_aviso(pid, _regla(
        salida_id, "ticket de un cliente",
        recorte={"filtros": [{
            "columna": "cliente_nombre",
            "valores": ["Cliente Secreto"]}]}))
    _episodio(servicio, pid, regla["id"])
    reloj["ahora"] = AHORA + timedelta(days=1)
    centro = servicio.centro_avisos(pid)
    volcado = json.dumps(
        {"resumen": centro["resumen"], "chip": centro["chip"]},
        ensure_ascii=False)
    assert "Cliente Secreto" not in volcado
    assert centro["resumen"]["cuentas"]["menores_nuevos"] == 1


def test_api_silencio_y_resumen_visto(entorno):
    servicio, reloj = entorno
    pid, salida_id = _proyecto(servicio)
    _siembra_s12(servicio, pid, salida_id)
    cliente = TestClient(crear_app(servicio))
    reloj["ahora"] = AHORA + timedelta(days=1)
    centro = cliente.get(
        f"/api/proyectos/{pid}/dashboard/avisos/centro").json()
    assert centro["resumen"]["cuentas"]["menores_nuevos"] == 3
    respuesta = cliente.post(
        f"/api/proyectos/{pid}/dashboard/avisos/resumen/"
        f"{centro['resumen']['id']}/visto")
    assert respuesta.status_code == 200
    assert respuesta.json()["chip"]["cuenta"] == 1
    respuesta = cliente.put(
        f"/api/proyectos/{pid}/dashboard/avisos/silencio",
        json={"datos": {"silencio": None}})
    assert respuesta.status_code == 200
    assert respuesta.json()["silencio"] is None
    # Resumen ajeno no se marca visto desde otro proyecto.
    pid2, _ = _proyecto(servicio, nombre="Otra")
    respuesta = cliente.post(
        f"/api/proyectos/{pid2}/dashboard/avisos/resumen/"
        f"{centro['resumen']['id']}/visto")
    assert respuesta.status_code in (400, 404, 422)


def test_p15_p17_interfaz_resumen_silencio_y_version():
    assert __version__ == "0.11.263"
    assert 'version = "0.11.263"' in (
        RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.263" in HTML
    for texto in ("htmlResumenCentro", "data-centro-resumen-visto",
                  "centro-guardar-silencio", "lectura_lector",
                  "cuenta_anunciable", "silencio_proyecto"):
        assert texto in JS
    assert ".centro-resumen" in HTML


def test_p7_fin_de_silencio_resumen_agrupado_sin_avalancha(entorno):
    servicio, reloj = entorno
    pid, salida_id = _proyecto(servicio)
    regla = servicio.crear_regla_aviso(
        pid, _regla(salida_id, "menor de ayer"))
    _episodio(servicio, pid, regla["id"])
    # 07:00 Madrid, aún silencio: resumen compuesto pero no sube
    # ni se anuncia; el centro lo enseña entero.
    reloj["ahora"] = datetime(2026, 12, 19, 6, 0, tzinfo=UTC)
    centro = servicio.centro_avisos(pid)
    assert centro["resumen"]["cuentas"]["menores_nuevos"] == 1
    assert centro["chip"]["cuenta"] == 0
    assert centro["chip"]["cuenta_anunciable"] == 0
    assert centro["chip"]["anuncio_texto"] is None
    # 08:00 en punto: llega como un resumen agrupado, un anuncio.
    reloj["ahora"] = datetime(2026, 12, 19, 7, 0, tzinfo=UTC)
    centro = servicio.centro_avisos(pid)
    assert centro["silencio_vigente"] is False
    assert centro["chip"]["cuenta"] == 1
    assert centro["chip"]["cuenta_anunciable"] == 1
    assert "Resumen de avisos listo" in centro["chip"]["anuncio_texto"]


def test_p10_p11_pendiente_de_resumen_anterior_no_se_pierde(entorno):
    servicio, reloj = entorno
    pid, salida_id = _proyecto(servicio)
    regla = servicio.crear_regla_aviso(
        pid, _regla(salida_id, "menor pendiente"))
    _episodio(servicio, pid, regla["id"])
    reloj["ahora"] = AHORA + timedelta(days=1)
    centro = servicio.centro_avisos(pid)
    assert centro["resumen"]["cuentas"]["menores_nuevos"] == 1
    # Sin verlo, al día siguiente no se cuenta como nuevo otra
    # vez ni se pierde: queda pendiente y sigue en el chip.
    reloj["ahora"] = AHORA + timedelta(days=2)
    centro = servicio.centro_avisos(pid)
    assert centro["resumen"]["cuentas"]["menores_nuevos"] == 0
    assert centro["resumen"]["cuentas"]["menores_pendientes"] == 1
    assert centro["chip"]["cuenta_menores_agrupados"] == 1
    servicio.marcar_visto_resumen_aviso(pid, centro["resumen"]["id"])
    reloj["ahora"] = AHORA + timedelta(days=3)
    centro = servicio.centro_avisos(pid)
    assert centro["resumen"]["cuentas"]["menores_pendientes"] == 0
    assert centro["chip"]["cuenta"] == 0


def test_p8_editor_sin_silencio_manda_en_el_proyecto(entorno):
    servicio, reloj = entorno
    pid, salida_id = _proyecto(servicio)
    servicio.crear_regla_aviso(
        pid, _regla(salida_id, "sin silencio", silencio=None))
    reloj["ahora"] = datetime(2026, 12, 18, 22, 0, tzinfo=UTC)
    centro = servicio.centro_avisos(pid)
    assert centro["silencio"] is None
    assert centro["silencio_vigente"] is False
    assert "Sin silencio" in centro["silencio_declarado"]


def test_p4_p5_fuente_y_no_evaluable_fuera_de_tramo_no_repiten(entorno):
    servicio, reloj = entorno
    pid, salida_id = _proyecto(servicio)
    regla_fuente = servicio.crear_regla_aviso(
        pid, _regla(salida_id, "fuente vigilada", umbral=91))
    regla_urgente = servicio.crear_regla_aviso(
        pid, _regla(salida_id, "urgente bloqueada", "urgente",
                    umbral=92))
    fuente_id = _episodio(
        servicio, pid, regla_fuente["id"], tipo="fuente",
        detalle={"fuente": {"nombre": "ventas.csv", "tarde": True,
                            "cadencia_dias": 1,
                            "llegada_texto": "15/12/2026",
                            "dias_sin_actualizar": 3}})
    servicio.repo.guardar_comprobacion_aviso_dashboard({
        "regla_id": regla_urgente["id"], "proyecto_id": pid,
        "comprobada_en": AHORA, "resultado": "no_evaluable",
        "motivo": "La fuente «ventas.csv» va tarde: no se avisa de "
                  "cifras con datos viejos.",
        "detalle": {"episodios_fuente_abiertos": [fuente_id]}})
    # Hoy 18/12 el resumen habla de lo acumulado hasta ayer: la
    # fuente y el no evaluable nacidos hoy no entran (P4), pero
    # tampoco se dice «nada urgente» de la urgente sin comprobar
    # (P5), ni en la declaración ni en el lector (P17).
    centro = servicio.centro_avisos(pid)
    resumen = centro["resumen"]
    assert resumen["cuentas"]["fuente_tarde"] == 0
    assert resumen["cuentas"]["no_evaluables"] == 0
    assert resumen["nada_urgente"] is False
    assert resumen["urgentes_sin_comprobar"] == 1
    assert "Nada urgente en lo que vigilas" not in \
        resumen["declaracion"]
    assert "No se puede decir que no haya nada urgente" in \
        resumen["declaracion"]
    assert "No se sabe si hay algo urgente" in \
        resumen["lectura_lector"]
    assert "Menores pendientes del resumen anterior sin ver: 0" \
        in resumen["lectura_lector"]
    assert "Avisos que no se han podido comprobar: 0" in \
        resumen["lectura_lector"]
    # Mañana sí entran, en su tramo, con el bloqueo declarado.
    reloj["ahora"] = AHORA + timedelta(days=1)
    centro = servicio.centro_avisos(pid)
    resumen = centro["resumen"]
    assert resumen["cuentas"]["fuente_tarde"] == 1
    assert resumen["cuentas"]["no_evaluables"] == 1
    assert "no un urgente encubierto" in \
        resumen["fuente_tarde"][0]["bloqueo_texto"]
    assert resumen["nada_urgente"] is False
    # Visto el resumen, al día siguiente ni la fuente ni el no
    # evaluable se repiten; la urgente sigue sin comprobar y se
    # sigue sin decir «nada urgente».
    servicio.marcar_visto_resumen_aviso(pid, resumen["id"])
    reloj["ahora"] = AHORA + timedelta(days=2)
    centro = servicio.centro_avisos(pid)
    resumen = centro["resumen"]
    assert resumen["cuentas"]["fuente_tarde"] == 0
    assert resumen["cuentas"]["no_evaluables"] == 0
    assert resumen["cuentas"]["menores_pendientes"] == 0
    assert resumen["nada_urgente"] is False
    assert centro["chip"]["cuenta"] == 0


def test_p4_menor_fugaz_cuenta_nuevo_y_resuelto(entorno):
    servicio, reloj = entorno
    pid, salida_id = _proyecto(servicio)
    regla_fugaz = servicio.crear_regla_aviso(
        pid, _regla(salida_id, "menor fugaz", umbral=91))
    regla_manana = servicio.crear_regla_aviso(
        pid, _regla(salida_id, "menor de ayer", umbral=92))
    # Abre y se resuelve dentro del tramo: nuevo y resuelto.
    _episodio(servicio, pid, regla_fugaz["id"], estado="resuelto",
              abierta=AHORA, resuelta=AHORA + timedelta(hours=1))
    # Abre en el tramo y se resuelve ya hoy: nuevo de ayer, su
    # resolución no es de ayer.
    _episodio(servicio, pid, regla_manana["id"], estado="resuelto",
              abierta=AHORA,
              resuelta=datetime(2026, 12, 19, 7, 0, tzinfo=UTC))
    reloj["ahora"] = AHORA + timedelta(days=1)
    resumen = servicio.centro_avisos(pid)["resumen"]
    assert resumen["cuentas"]["menores_nuevos"] == 2
    assert resumen["cuentas"]["resueltos"] == 1
    # Al día siguiente la segunda resolución entra como resuelto
    # de su tramo y ninguno se cuenta otra vez como nuevo.
    reloj["ahora"] = AHORA + timedelta(days=2)
    resumen = servicio.centro_avisos(pid)["resumen"]
    assert resumen["cuentas"]["menores_nuevos"] == 0
    assert resumen["cuentas"]["resueltos"] == 1


def test_p17_lector_anuncia_pendientes_y_no_evaluables(entorno):
    servicio, reloj = entorno
    pid, salida_id = _proyecto(servicio)
    regla_menor = servicio.crear_regla_aviso(
        pid, _regla(salida_id, "menor pendiente", umbral=91))
    regla_no_eval = servicio.crear_regla_aviso(
        pid, _regla(salida_id, "sin comprobar", umbral=92))
    _episodio(servicio, pid, regla_menor["id"])
    servicio.repo.guardar_comprobacion_aviso_dashboard({
        "regla_id": regla_no_eval["id"], "proyecto_id": pid,
        "comprobada_en": AHORA, "resultado": "no_evaluable",
        "motivo": "La salida ya no está.", "detalle": {}})
    reloj["ahora"] = AHORA + timedelta(days=1)
    resumen = servicio.centro_avisos(pid)["resumen"]
    assert resumen["cuentas"]["menores_nuevos"] == 1
    assert resumen["cuentas"]["no_evaluables"] == 1
    assert "Avisos que no se han podido comprobar: 1" in \
        resumen["lectura_lector"]
    # Sin verlo, mañana el menor es pendiente (no nuevo) y el
    # lector lo dice aunque los nuevos sean cero.
    reloj["ahora"] = AHORA + timedelta(days=2)
    resumen = servicio.centro_avisos(pid)["resumen"]
    assert resumen["cuentas"]["menores_nuevos"] == 0
    assert resumen["cuentas"]["menores_pendientes"] == 1
    assert resumen["cuentas"]["no_evaluables"] == 0
    assert "Menores nuevos: 0" in resumen["lectura_lector"]
    assert "Menores pendientes del resumen anterior sin ver: 1" \
        in resumen["lectura_lector"]


def test_p4_no_evaluable_desde_se_conserva_al_recomprobar(entorno):
    servicio, _ = entorno
    pid, salida_id = _proyecto(servicio)
    regla = servicio.crear_regla_aviso(
        pid, _regla(salida_id, "sin comprobar", umbral=91))
    primera = servicio._guardar_comprobacion_aviso(
        pid, regla["id"], AHORA, "no_evaluable", "Datos viejos.", {})
    assert primera["detalle"]["no_evaluable_desde"] == \
        AHORA.isoformat()
    segunda = servicio._guardar_comprobacion_aviso(
        pid, regla["id"], AHORA + timedelta(days=1),
        "no_evaluable", "Datos viejos.", {})
    assert segunda["detalle"]["no_evaluable_desde"] == \
        AHORA.isoformat()
    # Si vuelve a poder comprobarse y luego deja de poder, el
    # nacimiento es el nuevo, no el viejo.
    servicio._guardar_comprobacion_aviso(
        pid, regla["id"], AHORA + timedelta(days=2), "no_pasa", "", {})
    tercera = servicio._guardar_comprobacion_aviso(
        pid, regla["id"], AHORA + timedelta(days=3),
        "no_evaluable", "Datos viejos.", {})
    assert tercera["detalle"]["no_evaluable_desde"] == (
        AHORA + timedelta(days=3)).isoformat()


def test_p5_urgente_bloqueada_en_flujo_real_sin_nada_urgente(entorno):
    # Flujo real, sin siembra de comprobación: fuente con
    # cadencia diaria y datos de hace 5 días bloquea la urgente;
    # su único episodio abierto es el de la fuente.
    servicio, reloj = entorno
    pid, salida_id = _proyecto(servicio)
    servicio.guardar_cadencia_fuente(pid, salida_id, "ventas.csv", 1)
    reloj["ahora"] = AHORA + timedelta(days=5)
    servicio.crear_regla_aviso(pid, _regla(
        salida_id, "ticket urgente", "urgente", umbral=34,
        condicion={"tipo": "umbral", "comparador": "menor",
                   "umbral": 34, "persistencia": 1}))
    centro = servicio.centro_avisos(pid)
    resumen = centro["resumen"]
    # Hoy no entra en el resumen de ayer, pero no se dice «nada
    # urgente» de una urgente que no se ha podido comprobar.
    assert resumen["cuentas"]["fuente_tarde"] == 0
    assert resumen["cuentas"]["no_evaluables"] == 0
    assert resumen["nada_urgente"] is False
    assert resumen["urgentes_sin_comprobar"] == 1
    assert "No se sabe si hay algo urgente" in \
        resumen["lectura_lector"]
    # Mañana entran fuente y no evaluable en su tramo, con el
    # bloqueo declarado sin convertir la fuente en urgente.
    reloj["ahora"] = AHORA + timedelta(days=6)
    servicio.evaluar_avisos_dashboard(pid, "al abrir el centro")
    resumen = servicio.centro_avisos(pid)["resumen"]
    assert resumen["cuentas"]["fuente_tarde"] == 1
    assert resumen["cuentas"]["no_evaluables"] == 1
    assert "no un urgente encubierto" in \
        resumen["fuente_tarde"][0]["bloqueo_texto"]
    assert resumen["nada_urgente"] is False


def _segunda_salida_y_borrar_primera(servicio, pid):
    """Dos salidas reales; devuelve ids y borra «resultado»."""
    flujo = servicio.obtener_flujo(pid)
    fuente = next(n for n in flujo["nodos"] if n["tipo"] == "fuente")
    nodo_otra = f"salida2-{pid[:8]}"
    nodos = list(flujo["nodos"]) + [{
        "id": nodo_otra, "tipo": "salida", "accion": None,
        "fuente_id": None, "nombre": "otra", "parametros": {},
        "x": 600, "y": 200}]
    conexiones = list(flujo["conexiones"]) + [{
        "id": f"c2-{pid[:8]}", "origen_id": fuente["id"],
        "destino_id": nodo_otra, "salida": "correcta", "puerto": 0}]
    servicio.guardar_flujo(pid, nodos, conexiones)
    servicio.ejecutar_transformacion(pid)
    salidas = {s.nombre: s.id
               for s in servicio.repo.listar_salidas(pid)}
    return salidas, nodos, conexiones, nodo_otra


def test_p5_p4_p17_huerfana_urgente_salida_borrada_sin_verde(entorno):
    # Flujo real (QA G5 P5 defecto): urgente activa cuya salida
    # se borra + menor sana en otra salida. Ni el día que nace
    # la huérfana ni los dos siguientes el resumen dice «nada
    # urgente» en verde; en su tramo cuenta como no evaluable.
    servicio, reloj = entorno
    pid, _salida_id = _proyecto(servicio)
    salidas, nodos, conexiones, nodo_otra = \
        _segunda_salida_y_borrar_primera(servicio, pid)
    servicio.crear_regla_aviso(pid, _regla(
        salidas["resultado"], "urgente huérfana", "urgente",
        umbral=91))
    servicio.crear_regla_aviso(pid, _regla(
        salidas["otra"], "menor sana", umbral=92))
    servicio.guardar_flujo(
        pid,
        [n for n in nodos if n["nombre"] != "resultado"],
        [c for c in conexiones if c["destino_id"] == nodo_otra])
    servicio.ejecutar_transformacion(pid)
    huerfana = next(r for r in servicio.listar_reglas_aviso(pid)
                    if r["corrupta"])
    assert huerfana["urgencia"] == "urgente"
    for dias, no_evaluables in ((0, 0), (1, 1), (2, 0)):
        reloj["ahora"] = AHORA + timedelta(days=dias)
        servicio.evaluar_avisos_dashboard(pid, "al abrir el centro")
        centro = servicio.centro_avisos(pid)
        resumen = centro["resumen"]
        assert resumen is not None
        assert resumen["cuentas"]["no_evaluables"] == no_evaluables
        assert resumen["nada_urgente"] is False
        assert resumen["nivel"] == "ambar"
        assert resumen["urgentes_sin_comprobar"] == 1
        assert "Nada urgente en lo que vigilas" not in \
            resumen["declaracion"]
        assert "No se sabe si hay algo urgente" in \
            resumen["lectura_lector"]
        assert not resumen["lectura_lector"].endswith(
            "Nada urgente.")
        assert centro["chip"]["nivel"] == "ambar"
        assert "sin poder comprobar" in centro["chip"]["texto"]
        assert centro["chip"]["cuenta_urgentes"] == 0


def test_p14_todas_huerfanas_sin_vacio_tranquilo(entorno):
    # Todas las reglas huérfanas: hay resumen que declara que no
    # se sabe, no vacío «no está pasando» ni chip verde (P14).
    servicio, reloj = entorno
    pid, salida_id = _proyecto(servicio)
    servicio.crear_regla_aviso(pid, _regla(
        salida_id, "única urgente", "urgente", umbral=91))
    flujo = servicio.obtener_flujo(pid)
    servicio.guardar_flujo(
        pid,
        [n for n in flujo["nodos"] if n["tipo"] != "salida"],
        [])
    servicio.ejecutar_transformacion(pid)
    centro = servicio.centro_avisos(pid)
    assert centro["resumen"] is not None
    assert centro["resumen"]["nada_urgente"] is False
    assert centro["resumen"]["urgentes_sin_comprobar"] == 1
    assert centro["tarjetas"] == []
    assert "no está pasando" not in centro["vacio"]["declaracion"]
    assert "no se sabe si está pasando" in \
        centro["vacio"]["declaracion"]
    assert centro["chip"]["texto"] != "Avisos: ninguno sin ver"
    assert centro["chip"]["nivel"] == "ambar"
    assert centro["chip"]["cuenta"] == 0
    # Al día siguiente la huérfana cuenta en su tramo.
    reloj["ahora"] = AHORA + timedelta(days=1)
    servicio.evaluar_avisos_dashboard(pid, "al abrir el centro")
    resumen = servicio.centro_avisos(pid)["resumen"]
    assert resumen["cuentas"]["no_evaluables"] == 1
    assert resumen["nada_urgente"] is False


def test_p13_bloqueo_con_ciega_anterior_al_tramo(entorno):
    # Fuente nacida en el tramo bloqueando una urgente ciega
    # desde antes del tramo: el bloqueo se declara igual (P13),
    # sin contar la ciega otra vez como no evaluable del tramo.
    servicio, reloj = entorno
    pid, salida_id = _proyecto(servicio)
    regla_fuente = servicio.crear_regla_aviso(
        pid, _regla(salida_id, "fuente vigilada", umbral=91))
    regla_urgente = servicio.crear_regla_aviso(
        pid, _regla(salida_id, "urgente ciega", "urgente",
                    umbral=92))
    # Resumen de hoy ya compuesto: el de mañana habla solo de
    # hoy, y la ciega nació ayer, fuera de ese tramo.
    servicio.centro_avisos(pid)
    fuente_id = _episodio(
        servicio, pid, regla_fuente["id"], tipo="fuente",
        detalle={"fuente": {"nombre": "ventas.csv", "tarde": True,
                            "cadencia_dias": 1,
                            "llegada_texto": "15/12/2026",
                            "dias_sin_actualizar": 3}})
    servicio.repo.guardar_comprobacion_aviso_dashboard({
        "regla_id": regla_urgente["id"], "proyecto_id": pid,
        "comprobada_en": AHORA, "resultado": "no_evaluable",
        "motivo": "La fuente «ventas.csv» va tarde: no se avisa "
                  "de cifras con datos viejos.",
        "detalle": {
            "episodios_fuente_abiertos": [fuente_id],
            "no_evaluable_desde": (
                AHORA - timedelta(days=1)).isoformat()}})
    reloj["ahora"] = AHORA + timedelta(days=1)
    resumen = servicio.centro_avisos(pid)["resumen"]
    assert resumen["cuentas"]["fuente_tarde"] == 1
    assert resumen["cuentas"]["no_evaluables"] == 0
    assert resumen["nada_urgente"] is False
    assert len(resumen["fuente_tarde"][0][
        "bloquea_reglas_urgentes"]) == 1
    assert "bloquea avisos urgentes" in \
        resumen["fuente_tarde"][0]["bloqueo_texto"]
    assert "no un urgente encubierto" in \
        resumen["fuente_tarde"][0]["bloqueo_texto"]


def test_p8_fila_editor_lee_silencio_del_proyecto(entorno):
    # Guardado un silencio nuevo, la fila de la regla en el
    # editor declara ese, no el de al crearla (P8): una verdad.
    servicio, _reloj = entorno
    pid, salida_id = _proyecto(servicio)
    servicio.crear_regla_aviso(
        pid, _regla(salida_id, "ticket medio"))
    servicio.guardar_silencio_aviso(
        pid, {"desde": "21:45", "hasta": "07:15"})
    regla = servicio.listar_reglas_aviso(pid)[0]
    assert regla["silencio_proyecto"] == {
        "desde": "21:45", "hasta": "07:15"}
    assert "Silencio de 21:45 a 07:15" in \
        regla["silencio_declarado"]
    assert "22:00 a 08:00" not in regla["silencio_declarado"]
    contexto = servicio.contexto_editor_aviso(pid, {
        "salida_id": salida_id,
        "receta": {"rol": "indicador_media", "medida": "importe",
                   "agregacion": "media", "formato": "moneda"},
        "recorte": {"filtros": [
            {"columna": "provincia", "valores": ["Sevilla"]}]}})
    filas = contexto["reglas_de_esta_cifra"]
    assert filas and "21:45" in filas[0]["silencio_declarado"]
    assert "silencioFila" in JS
    assert "regla.silencio_proyecto" in JS


def test_p4_p17_huerfana_sin_ejecutar_entra_en_su_tramo(entorno):
    # QA G5 P4/P17 (corrección 3): salida borrada en el lienzo
    # SIN ejecutar y sin pasada de evaluación. Chip y centro ya
    # la declaran el día que nace; el resumen de mañana debe
    # contarla como no evaluable de su tramo y el lector
    # anunciarla, y pasado mañana no repetirla.
    servicio, reloj = entorno
    pid, _salida_id = _proyecto(servicio)
    salidas, nodos, conexiones, nodo_otra = \
        _segunda_salida_y_borrar_primera(servicio, pid)
    servicio.crear_regla_aviso(pid, _regla(
        salidas["resultado"], "urgente huérfana", "urgente",
        umbral=91))
    servicio.crear_regla_aviso(pid, _regla(
        salidas["otra"], "menor sana", umbral=92))
    # Borrado en el lienzo, sin ejecutar: estado real «cambios
    # sin ejecutar» y la salida ya no está en el repo.
    servicio.guardar_flujo(
        pid,
        [n for n in nodos if n["nombre"] != "resultado"],
        [c for c in conexiones if c["destino_id"] == nodo_otra])
    assert "resultado" not in {
        s.nombre for s in servicio.repo.listar_salidas(pid)}
    huerfana = next(r for r in servicio.listar_reglas_aviso(pid)
                    if r["corrupta"])
    assert huerfana["urgencia"] == "urgente"
    # El nacimiento ya consta guardado sin haber ejecutado ni
    # evaluado: es el día del borrado en el lienzo.
    comprobacion = huerfana["ultima_comprobacion"]
    assert comprobacion["resultado"] == "no_evaluable"
    assert comprobacion["detalle"]["no_evaluable_desde"] == \
        AHORA.isoformat()
    for dias, no_evaluables in ((0, 0), (1, 1), (2, 0)):
        reloj["ahora"] = AHORA + timedelta(days=dias)
        # Sin ejecutar y sin evaluar: solo el centro/chip.
        centro = servicio.centro_avisos(pid)
        resumen = centro["resumen"]
        assert resumen is not None
        assert resumen["cuentas"]["no_evaluables"] == no_evaluables
        assert (f"Avisos que no se han podido comprobar: "
                f"{no_evaluables}.") in resumen["lectura_lector"]
        assert resumen["nada_urgente"] is False
        assert resumen["nivel"] == "ambar"
        assert resumen["urgentes_sin_comprobar"] == 1
        assert "No se sabe si hay algo urgente" in \
            resumen["lectura_lector"]
        assert centro["chip"]["nivel"] == "ambar"
        assert "sin poder comprobar" in centro["chip"]["texto"]
        assert centro["chip"]["cuenta_urgentes"] == 0


def test_p4_menor_unica_sin_ejecutar_sin_abrir_centro(entorno):
    # Menor única huérfana sin ejecutar (QA G5 P4, caso G) y sin
    # abrir el centro el día del borrado: el nacimiento se
    # guarda al guardar el lienzo, así que al día siguiente
    # cuenta en su tramo aunque nadie la declarara ese día.
    servicio, reloj = entorno
    pid, salida_id = _proyecto(servicio)
    servicio.crear_regla_aviso(pid, _regla(
        salida_id, "única menor", umbral=91))
    flujo = servicio.obtener_flujo(pid)
    servicio.guardar_flujo(
        pid,
        [n for n in flujo["nodos"] if n["tipo"] != "salida"],
        [])
    reloj["ahora"] = AHORA + timedelta(days=1)
    centro = servicio.centro_avisos(pid)
    resumen = centro["resumen"]
    assert resumen is not None
    assert resumen["cuentas"]["no_evaluables"] == 1
    assert "Avisos que no se han podido comprobar: 1." in \
        resumen["lectura_lector"]
    assert "sin poder comprobar" in centro["chip"]["texto"]
    assert "no está pasando" not in centro["vacio"]["declaracion"]
    reloj["ahora"] = AHORA + timedelta(days=2)
    resumen = servicio.centro_avisos(pid)["resumen"]
    assert resumen["cuentas"]["no_evaluables"] == 0


def test_p4_nacimiento_no_se_mueve_al_guardar_ni_ejecutar(entorno):
    # El nacimiento de la huérfana sin ejecutar no se mueve:
    # guardar el lienzo otro día (arrastrar nodos también
    # guarda) ni ejecutar después lo re-fechan, y el resumen de
    # su tramo la cuenta una sola vez.
    servicio, reloj = entorno
    pid, salida_id = _proyecto(servicio)
    servicio.crear_regla_aviso(pid, _regla(
        salida_id, "única urgente", "urgente", umbral=91))
    flujo = servicio.obtener_flujo(pid)
    sin_salida = [n for n in flujo["nodos"]
                  if n["tipo"] != "salida"]
    servicio.guardar_flujo(pid, sin_salida, [])
    reloj["ahora"] = AHORA + timedelta(days=1)
    servicio.guardar_flujo(pid, sin_salida, [])
    servicio.ejecutar_transformacion(pid)
    huerfana = next(r for r in servicio.listar_reglas_aviso(pid)
                    if r["corrupta"])
    comprobacion = huerfana["ultima_comprobacion"]
    assert comprobacion["resultado"] == "no_evaluable"
    assert comprobacion["detalle"]["no_evaluable_desde"] == \
        AHORA.isoformat()
    resumen = servicio.centro_avisos(pid)["resumen"]
    assert resumen["cuentas"]["no_evaluables"] == 1
    assert resumen["nada_urgente"] is False
    reloj["ahora"] = AHORA + timedelta(days=2)
    resumen = servicio.centro_avisos(pid)["resumen"]
    assert resumen["cuentas"]["no_evaluables"] == 0
    assert resumen["nada_urgente"] is False
