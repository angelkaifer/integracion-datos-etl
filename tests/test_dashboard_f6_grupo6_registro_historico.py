"""F6 Grupo 6: registro, histórico y retención (matriz 18, D9/D10).

La memoria de la fase: qué avisó, cuándo, con qué cifra y umbral,
cuándo se vio, se pospuso, se ajustó y cuándo se resolvió, quién
sin inventar personas, histórico con filtros desde el centro,
actividad sin personales y retención de 13 meses con purga
honesta (lo abierto nunca). Siembra con reloj inyectado: Sevilla
vale 33 el 13/12/2026, así que «baja de 34» pasa al crear y
ajustar a 30 lo resuelve. Sin correo y sin tocar Programar.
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
from etlmaster.persistencia import crear_repositorio

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(
    encoding="utf-8")
AHORA = datetime(2026, 12, 18, 10, 0, tzinfo=UTC)
CSV = (
    b"fecha,provincia,canal,cliente_nombre,importe\n"
    b"2026-12-07,Sevilla,web,Cliente Secreto,32\n"
    b"2026-12-13,Sevilla,web,Cliente Secreto,33\n"
    b"2026-12-13,Cadiz,web,Otro Secreto,100\n"
)


@pytest.fixture()
def entorno(tmp_path):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/f6g6.db")
    reloj = {"ahora": AHORA}
    servicio = Servicio(repo, retencion_cargas=0,
                        reloj=lambda: reloj["ahora"])
    yield servicio, reloj
    repo.cerrar()


def _proyecto(servicio, nombre="Tienda"):
    pid = servicio.crear_proyecto(nombre)["id"]
    servicio.subir_fuente(pid, "ventas.csv", CSV)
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


def _regla(salida_id, titulo="ticket medio", umbral=34, **cambios):
    regla = {
        "salida_id": salida_id,
        "titulo_cifra": titulo,
        "receta": {"rol": "indicador_media", "medida": "importe",
                   "agregacion": "media", "formato": "moneda"},
        "recorte": {"filtros": [
            {"columna": "provincia", "valores": ["Sevilla"]}]},
        "ventana": {"granularidad": "dia"},
        "condicion": {"tipo": "umbral", "comparador": "menor",
                      "umbral": umbral, "persistencia": 1},
        "urgencia": "menor",
        "silencio": {"desde": "22:00", "hasta": "08:00"},
    }
    regla.update(cambios)
    return regla


def _episodio(servicio, pid, regla_id, tipo="umbral",
              estado="abierto", abierta=None, resuelta=None,
              detalle=None):
    abierta = abierta or AHORA
    episodio = {
        "id": uuid.uuid4().hex, "proyecto_id": pid,
        "regla_id": regla_id, "clave": f"siembra-{uuid.uuid4().hex[:8]}",
        "tipo": tipo, "estado": estado, "nivel": "ambar",
        "urgencia": "menor", "cifra": 20.0, "umbral": 30.0,
        "desde_clave": "2026-12-18", "desde_etiqueta": "18/12/2026",
        "periodo_clave": "2026-12-18",
        "periodo_etiqueta": "18/12/2026",
        "abierta_en": abierta, "ultima_comprobacion_en": abierta,
        "resuelta_en": resuelta,
        "cifra_resolucion": 35.0 if resuelta else None,
        "anterior_id": None,
        "detalle": {
            "frase": "Avísame si la cifra sembrada pasa",
            "declaracion": "Episodio sembrado.",
            "cifra_texto": "20 €", "umbral_texto": "30 €",
            "recorte": "con provincia = Sevilla",
            **(detalle or {}),
        },
        "version_esquema": 1, "orden": 0,
    }
    servicio.repo.guardar_episodio_aviso_dashboard(episodio)
    return episodio["id"]


def _tipos(historico):
    return [e["tipo"] for e in reversed(historico["eventos"])]


def test_p1_p2_p5_p6_vida_completa_y_frase_de_entonces(entorno):
    servicio, reloj = entorno
    pid, salida_id = _proyecto(servicio)
    creada = servicio.crear_regla_aviso(pid, _regla(salida_id))
    assert creada["pasando_ahora"] is True
    centro = servicio.centro_avisos(pid)
    episodio_id = centro["tarjetas"][0]["id"]
    servicio.marcar_visto_aviso(pid, episodio_id)
    servicio.deshacer_presentacion_aviso(pid, episodio_id)
    servicio.posponer_aviso(pid, episodio_id, "manana")
    servicio.deshacer_presentacion_aviso(pid, episodio_id)
    servicio.cambiar_estado_regla_aviso(pid, creada["id"], "pausada")
    servicio.cambiar_estado_regla_aviso(pid, creada["id"], "activa")
    # Ajustar a 30: 33 ya no baja de 30 y se resuelve al ajustar.
    payload = servicio.obtener_regla_aviso(pid, creada["id"])
    datos = payload["regla"]
    datos["condicion"]["umbral"] = 30
    servicio.editar_regla_aviso(pid, creada["id"], datos)

    historico = servicio.historico_avisos(pid)
    assert historico["cuentas"]["resueltos"] == 1
    episodio = historico["episodios"][0]
    assert episodio["estado"] == "resuelto"
    assert "34" in episodio["frase_entonces"]
    assert episodio["cifra_texto"] == "33 €"
    assert "34" in episodio["umbral_texto"]
    assert episodio["recorte_texto"]
    assert episodio["abierta_texto"].endswith("(hora de Madrid)")
    assert episodio["resuelta_texto"]
    assert "Se conserva hasta el" in episodio["conserva_hasta_texto"]
    assert "Resuelto" in episodio["lectura_lector"]
    tipos = _tipos(historico)
    for esperado in (
            "regla_creada", "episodio_abierto", "episodio_visto",
            "presentacion_deshacha", "episodio_pospuesto",
            "regla_pausada", "regla_reactivada", "regla_ajustada",
            "episodio_resuelto"):
        assert esperado in tipos, tipos
    ajustada = next(
        e for e in historico["eventos"]
        if e["tipo"] == "regla_ajustada")
    assert ajustada["detalle"]["umbral_antes"] == 34
    assert ajustada["detalle"]["umbral_despues"] == 30
    assert all(e["quien"] == "en este equipo"
               for e in historico["eventos"])
    # Reevaluar lo mismo no duplica hechos ni líneas.
    antes = len(historico["eventos"])
    servicio.evaluar_avisos_dashboard(pid, "al abrir el centro")
    servicio.evaluar_avisos_dashboard(pid, "al abrir el centro")
    assert len(servicio.historico_avisos(pid)["eventos"]) == antes
    actividad = [h["texto"] for h in
                 servicio.repo.listar_actividad(pid, limite=100)]
    assert any(t.startswith("Aviso creado") for t in actividad)
    assert any(t.startswith("Aviso abierto") for t in actividad)
    assert any(t.startswith("Aviso resuelto") for t in actividad)
    assert not any("Cliente Secreto" in t for t in actividad)
    assert reloj["ahora"] == AHORA


def test_p3_p16_quien_sin_inventar_y_sin_historico_ajeno(entorno):
    servicio, reloj = entorno
    pid, salida_id = _proyecto(servicio)
    servicio.crear_regla_aviso(pid, _regla(salida_id))
    otro_pid, _ = _proyecto(servicio, "Otro")
    historico_otro = servicio.historico_avisos(otro_pid)
    assert historico_otro["vacio"]["es_vacio"] is True
    assert historico_otro["episodios"] == []
    # En servidor manda la cuenta dueña, sin nombre inventado, y
    # el registro de este proyecto no se lee desde otro.
    servidor = Servicio(
        servicio.repo, retencion_cargas=0,
        reloj=lambda: reloj["ahora"], modo_servidor=True)
    historico = servidor.historico_avisos(pid)
    assert historico["quien"] == "la cuenta dueña de este proyecto"
    assert "cuenta dueña" in historico["declaracion"]
    with pytest.raises(ValueError):
        servicio.historico_avisos("no-existe")


def test_p4_filtros_orden_y_vacio_declarado(entorno):
    servicio, _ = entorno
    pid, salida_id = _proyecto(servicio)
    vacio = servicio.historico_avisos(pid)
    assert vacio["vacio"]["es_vacio"] is True
    assert "histórico está vacío" in vacio["vacio"]["declaracion"]
    regla = servicio.crear_regla_aviso(
        pid, _regla(salida_id, umbral=10))  # no pasa
    _episodio(servicio, pid, regla["id"],
              abierta=AHORA - timedelta(days=2))
    _episodio(servicio, pid, regla["id"], estado="resuelto",
              abierta=AHORA - timedelta(days=1),
              resuelta=AHORA - timedelta(hours=1))
    _episodio(servicio, pid, regla["id"], tipo="fuente",
              abierta=AHORA)
    todos = servicio.historico_avisos(pid, "todos")
    assert todos["cuentas"]["abiertos"] == 2
    assert todos["cuentas"]["resueltos"] == 1
    assert todos["cuentas"]["fuente"] == 1
    # Apertura más reciente primero, declarado.
    aperturas = [e["abierta_en"] for e in todos["episodios"]]
    assert aperturas == sorted(aperturas, reverse=True)
    assert "más reciente primero" in todos["orden_declarado"]
    abiertos = servicio.historico_avisos(pid, "abiertos")
    assert all(e["estado"] == "abierto"
               for e in abiertos["episodios"])
    resueltos = servicio.historico_avisos(pid, "resueltos")
    assert [e["estado"] for e in resueltos["episodios"]] == ["resuelto"]
    fuente = servicio.historico_avisos(pid, "fuente")
    assert [e["tipo"] for e in fuente["episodios"]] == ["fuente"]
    with pytest.raises(ValueError, match="filtro del histórico"):
        servicio.historico_avisos(pid, "ayer")


def test_p7_personales_cero_en_registro_e_historico(entorno):
    servicio, _ = entorno
    pid, salida_id = _proyecto(servicio)
    regla = _regla(salida_id, recorte={"filtros": [
        {"columna": "cliente_nombre",
         "valores": ["Cliente Secreto"]}]})
    servicio.crear_regla_aviso(pid, regla)
    historico = servicio.historico_avisos(pid)
    centro = servicio.centro_avisos(pid)
    actividad = servicio.repo.listar_actividad(pid, limite=100)
    volcado = json.dumps(
        {"historico": historico, "centro": centro,
         "actividad": actividad},
        ensure_ascii=False, default=str)
    assert "Cliente Secreto" not in volcado
    assert "Otro Secreto" not in volcado
    assert "dato personal oculto" in volcado


def test_p8_p9_retencion_purga_solo_caducado(entorno):
    servicio, _ = entorno
    pid, salida_id = _proyecto(servicio)
    regla = servicio.crear_regla_aviso(
        pid, _regla(salida_id, umbral=10))
    viejo = datetime(2025, 11, 1, 10, 0, tzinfo=UTC)
    _episodio(servicio, pid, regla["id"], estado="resuelto",
              abierta=viejo - timedelta(days=1), resuelta=viejo)
    reciente = _episodio(
        servicio, pid, regla["id"], estado="resuelto",
        abierta=AHORA - timedelta(days=2),
        resuelta=AHORA - timedelta(days=1))
    abierto_viejo = _episodio(
        servicio, pid, regla["id"],
        abierta=datetime(2025, 1, 1, 10, 0, tzinfo=UTC),
        detalle={"pospuesto_hasta": (
            AHORA + timedelta(days=7)).isoformat(),
            "pospuesto_en": AHORA.isoformat()})
    servicio.repo.guardar_resumen_aviso_dashboard({
        "id": uuid.uuid4().hex, "proyecto_id": pid,
        "dia": "2025-01-02", "tramo_desde": None,
        "tramo_hasta": datetime(2025, 1, 2, tzinfo=UTC),
        "compuesto_en": datetime(2025, 1, 2, 8, 0, tzinfo=UTC),
        "visto_en": None, "contenido": {"cuentas": {}},
        "version_esquema": 1})
    servicio.repo.guardar_registro_aviso_dashboard({
        "proyecto_id": pid, "regla_id": None, "episodio_id": None,
        "tipo": "silencio_guardado",
        "fecha": datetime(2025, 1, 1, tzinfo=UTC),
        "quien": "en este equipo", "texto": "Evento viejo.",
        "detalle": {}})
    historico = servicio.historico_avisos(pid)
    ids = {e["id"] for e in historico["episodios"]}
    assert reciente in ids
    assert abierto_viejo in ids
    assert historico["cuentas"]["resueltos"] == 1
    purga = historico["retencion"]["purga"]
    assert purga["episodios"] == 1
    assert purga["resumenes"] == 1
    assert purga["eventos"] >= 1
    assert "lo abierto no se ha tocado" in purga["declaracion"]
    abierto = next(e for e in historico["episodios"]
                   if e["id"] == abierto_viejo)
    assert abierto["antiguedad_dias"] > 365
    assert "no se purga" in abierto["antiguedad_texto"]
    assert historico["resumenes"] == []
    # Al evaluar también purga, sin tocar lo abierto.
    _episodio(servicio, pid, regla["id"], estado="resuelto",
              abierta=viejo, resuelta=viejo)
    evaluacion = servicio.evaluar_avisos_dashboard(pid)
    assert evaluacion["purga_historico"]["episodios"] == 1
    assert abierto_viejo in {
        e["id"] for e in servicio.historico_avisos(pid)["episodios"]}


def test_p10_limite_declarado_sin_corte_silencioso(entorno):
    servicio, _ = entorno
    pid, salida_id = _proyecto(servicio)
    servicio.crear_regla_aviso(pid, _regla(salida_id, umbral=10))
    for indice in range(501):
        servicio.repo.guardar_registro_aviso_dashboard({
            "proyecto_id": pid, "regla_id": None,
            "episodio_id": None, "tipo": "silencio_guardado",
            "fecha": AHORA, "quien": "en este equipo",
            "texto": f"Hecho sembrado {indice}.", "detalle": {}})
    historico = servicio.historico_avisos(pid)
    assert historico["limite"]["alcanzado"] is True
    assert len(historico["eventos"]) == 500
    assert historico["cuentas"]["eventos"] > 500
    assert "nada se corta en silencio" in (
        historico["limite"]["declaracion"])
    assert "Exportar el panel no es salida" in (
        historico["limite"]["declaracion"])
    assert "50" in historico["limite"]["reglas_declaracion"]


def test_p11_borrar_regla_deja_historia_declarada(entorno):
    servicio, _ = entorno
    pid, salida_id = _proyecto(servicio)
    creada = servicio.crear_regla_aviso(pid, _regla(salida_id))
    borrada = servicio.borrar_regla_aviso(
        pid, creada["id"], confirmar=True)
    assert "historia queda en el histórico" in borrada["declaracion"]
    historico = servicio.historico_avisos(pid)
    assert historico["cuentas"]["de_regla_borrada"] == 1
    episodio = historico["episodios"][0]
    assert episodio["regla_borrada"] is True
    assert "de regla borrada" in episodio["estado_texto"]
    assert "34" in episodio["frase_entonces"]
    assert "regla_borrada" in _tipos(historico)
    # Deshacer restaura y también deja su verdad.
    servicio.deshacer_borrado_regla_aviso(
        pid, borrada["deshacer_token"])
    historico = servicio.historico_avisos(pid)
    assert "borrado_deshacho" in _tipos(historico)
    assert historico["cuentas"]["de_regla_borrada"] == 0
    assert historico["cuentas"]["abiertos"] == 1


def test_p12_borrar_copiar_y_exportar_proyecto(entorno):
    servicio, _ = entorno
    pid, salida_id = _proyecto(servicio)
    servicio.crear_regla_aviso(pid, _regla(salida_id))
    copia = servicio.duplicar_proyecto(pid)
    assert "Los avisos no viajan a la copia" in (
        copia["avisos_declaracion"])
    assert servicio.historico_avisos(copia["id"])["vacio"][
        "es_vacio"] is True
    datos, _nombre, _mime = servicio.exportar_proyecto(pid)
    archivo = json.loads(datos)
    assert archivo["avisos"]["viajan"] is False
    assert "no viajan" in archivo["avisos"]["declaracion"]
    assert b"Cliente Secreto" not in datos
    importado = servicio.importar_proyecto(datos)
    assert "empieza sin vigilar" in importado["avisos_declaracion"]
    assert servicio.historico_avisos(importado["id"])["vacio"][
        "es_vacio"] is True
    # Borrar del todo el proyecto se lleva reglas, episodios y
    # registro en cascada.
    servicio.borrar_proyecto(pid)
    servicio.purgar_proyecto(pid)
    assert servicio.repo.listar_registro_aviso_dashboard(pid) == []
    assert servicio.repo.listar_episodios_aviso_dashboard(pid) == []
    assert servicio.repo.listar_reglas_aviso_dashboard(pid) == []


def test_p13_registro_que_falla_no_finge(entorno, monkeypatch):
    servicio, _ = entorno
    pid, salida_id = _proyecto(servicio)
    creada = servicio.crear_regla_aviso(pid, _regla(salida_id))
    episodio_id = servicio.centro_avisos(pid)["tarjetas"][0]["id"]
    original = servicio.repo.guardar_registro_aviso_dashboard

    def falla(evento):
        raise OSError("disco lleno")

    monkeypatch.setattr(
        servicio.repo, "guardar_registro_aviso_dashboard", falla)
    with pytest.raises(ValueError, match="no se da por hecha"):
        servicio.marcar_visto_aviso(pid, episodio_id)
    monkeypatch.setattr(
        servicio.repo, "guardar_registro_aviso_dashboard", original)
    centro = servicio.centro_avisos(pid)
    assert centro["tarjetas"][0]["estado_presentacion"] == "sin_ver"
    # Al reintentar queda coherente y registrado una vez.
    servicio.marcar_visto_aviso(pid, episodio_id)
    tipos = _tipos(servicio.historico_avisos(pid))
    assert tipos.count("episodio_visto") == 1
    # Crear con el registro caído no deja la regla fingida.
    monkeypatch.setattr(
        servicio.repo, "guardar_registro_aviso_dashboard", falla)
    with pytest.raises(ValueError, match="no se da por hecha"):
        servicio.crear_regla_aviso(
            pid, _regla(salida_id, titulo="otra", umbral=20))
    monkeypatch.setattr(
        servicio.repo, "guardar_registro_aviso_dashboard", original)
    assert len(servicio.listar_reglas_aviso(pid)) == 1
    assert creada["id"]


def test_p14_orden_mismo_instante_y_zonas(entorno):
    servicio, _ = entorno
    pid, _salida = _proyecto(servicio)
    for indice in range(3):
        servicio.repo.guardar_registro_aviso_dashboard({
            "proyecto_id": pid, "regla_id": None,
            "episodio_id": None, "tipo": "silencio_guardado",
            "fecha": AHORA, "quien": "en este equipo",
            "texto": f"Hecho {indice} en el mismo instante.",
            "detalle": {}})
    historico = servicio.historico_avisos(pid)
    textos = [e["texto"] for e in historico["eventos"]]
    assert textos[:3] == [
        "Hecho 2 en el mismo instante.",
        "Hecho 1 en el mismo instante.",
        "Hecho 0 en el mismo instante."]
    assert historico["eventos"][0]["fecha"].endswith("+00:00")
    assert "11:00 (hora de Madrid)" in (
        historico["eventos"][0]["fecha_texto"])


def test_p15_resumen_en_historico_tal_cual(entorno):
    servicio, reloj = entorno
    pid, salida_id = _proyecto(servicio)
    servicio.crear_regla_aviso(pid, _regla(salida_id))
    reloj["ahora"] = datetime(2026, 12, 19, 7, 30, tzinfo=UTC)
    centro = servicio.centro_avisos(pid)
    resumen = centro["resumen"]
    historico = servicio.historico_avisos(pid)
    assert len(historico["resumenes"]) == 1
    assert historico["resumenes"][0]["declaracion"] == (
        resumen["declaracion"])
    assert historico["resumenes"][0]["compuesto_texto"] == (
        resumen["compuesto_texto"])
    assert "resumen_compuesto" in _tipos(historico)
    servicio.marcar_visto_resumen_aviso(pid, resumen["id"])
    # Mañana se relee tal como se compuso, no recomputado.
    reloj["ahora"] = datetime(2026, 12, 21, 7, 30, tzinfo=UTC)
    historico = servicio.historico_avisos(pid)
    anterior = next(
        r for r in historico["resumenes"]
        if r["id"] == resumen["id"])
    assert anterior["declaracion"] == resumen["declaracion"]
    assert anterior["visto"] is True
    assert "resumen_visto" in _tipos(historico)


def test_p17_p18_interfaz_y_exportar_panel_sin_centro(entorno):
    assert __version__ == "0.11.263"
    assert 'version = "0.11.263"' in (
        RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.263" in HTML
    assert "Histórico y registro" in JS
    assert "data-centro-historico-filtro" in JS
    assert "aria-pressed" in JS
    assert "lectura_lector" in JS
    assert "centro-historico-lista" in HTML
    assert "/historico?filtro=" in JS
    servicio, _ = entorno
    pid, salida_id = _proyecto(servicio)
    creada = servicio.crear_regla_aviso(pid, _regla(salida_id))
    panel = servicio.crear_panel_arranque(pid)
    foto = servicio.componer_foto_exportacion(pid, panel["id"])
    volcado = json.dumps(foto, ensure_ascii=False, default=str)
    assert creada["frase"] not in volcado
    assert "Histórico y registro" not in volcado
    assert "episodio_abierto" not in volcado
    assert "Cliente Secreto" not in volcado
    cliente = TestClient(crear_app(servicio))
    respuesta = cliente.get(
        f"/api/proyectos/{pid}/dashboard/avisos/historico",
        params={"filtro": "abiertos"})
    assert respuesta.status_code == 200
    datos = respuesta.json()
    assert datos["filtro"] == "abiertos"
    assert datos["cuentas"]["abiertos"] == 1
    assert datos["retencion"]["meses"] == 13


def test_p8_actividad_de_aviso_caducada_se_purga(entorno):
    # Corrección tras QA 0.11.180: la purga de 13 meses también
    # llega a las líneas de aviso de la actividad del proyecto,
    # incluidas las huérfanas cuyo evento ya se purgó; lo abierto
    # y la actividad ajena a los avisos se quedan.
    servicio, _ = entorno
    pid, salida_id = _proyecto(servicio)
    regla = servicio.crear_regla_aviso(
        pid, _regla(salida_id, umbral=10))
    viejo = datetime(2025, 11, 1, 10, 0, tzinfo=UTC)
    for texto in (
            "Aviso creado: «aviso viejo» Se comprobará.",
            "Resumen de ayer compuesto el 01/11/2025: nada."):
        servicio.repo.registrar_actividad(pid, texto, viejo)
    servicio.repo.registrar_actividad(
        pid, "Fuente «ventas.csv» subida.", viejo)
    # Abierto viejo: su evento y su línea nunca se purgan (P9).
    abierto_viejo = _episodio(
        servicio, pid, regla["id"],
        abierta=datetime(2025, 1, 1, 10, 0, tzinfo=UTC))
    texto_abierto = "Aviso abierto: «viejo abierto» Valía 20 €."
    servicio.repo.guardar_registro_aviso_dashboard({
        "proyecto_id": pid, "regla_id": regla["id"],
        "episodio_id": abierto_viejo, "tipo": "episodio_abierto",
        "fecha": datetime(2025, 1, 1, 10, 0, tzinfo=UTC),
        "quien": "en este equipo", "texto": texto_abierto,
        "detalle": {}})
    servicio.repo.registrar_actividad(
        pid, texto_abierto, datetime(2025, 1, 1, 10, 0, tzinfo=UTC))
    # Resuelto hace poco abierto hace mucho: su evento se conserva
    # desde la resolución y su línea de apertura también.
    resuelto = _episodio(
        servicio, pid, regla["id"], estado="resuelto",
        abierta=datetime(2025, 1, 2, 10, 0, tzinfo=UTC),
        resuelta=AHORA - timedelta(days=1))
    texto_resuelto = "Aviso abierto: «resuelto reciente» Valía 20 €."
    servicio.repo.guardar_registro_aviso_dashboard({
        "proyecto_id": pid, "regla_id": regla["id"],
        "episodio_id": resuelto, "tipo": "episodio_abierto",
        "fecha": datetime(2025, 1, 2, 10, 0, tzinfo=UTC),
        "quien": "en este equipo", "texto": texto_resuelto,
        "detalle": {}})
    servicio.repo.registrar_actividad(
        pid, texto_resuelto, datetime(2025, 1, 2, 10, 0, tzinfo=UTC))

    historico = servicio.historico_avisos(pid)
    purga = historico["retencion"]["purga"]
    assert purga["actividad"] == 2
    assert "líneas de aviso de la actividad" in purga["declaracion"]
    actividad = [h["texto"] for h in
                 servicio.repo.listar_actividad(pid, limite=100)]
    assert not any("aviso viejo" in t for t in actividad)
    assert not any(t.startswith("Resumen de ayer compuesto")
                   for t in actividad)
    assert "Fuente «ventas.csv» subida." in actividad
    assert texto_abierto in actividad
    assert texto_resuelto in actividad
    # Al evaluar también purga la línea caducada.
    servicio.repo.registrar_actividad(
        pid, "Aviso visto: «huérfana» Sigue pasando.", viejo)
    evaluacion = servicio.evaluar_avisos_dashboard(pid)
    assert evaluacion["purga_historico"]["actividad"] == 1
    actividad = [h["texto"] for h in
                 servicio.repo.listar_actividad(pid, limite=100)]
    assert not any("huérfana" in t for t in actividad)
    assert texto_abierto in actividad


def test_p13_actividad_que_falla_no_deja_evento_falso(entorno, monkeypatch):
    # Corrección tras QA 0.11.180: si la escritura que falla es la
    # de la actividad (la segunda huella), el evento recién
    # guardado se retira: ni visto falso ni «regla creada» de una
    # regla inexistente, y al reintentar se registra una vez.
    servicio, _ = entorno
    pid, salida_id = _proyecto(servicio)
    servicio.crear_regla_aviso(pid, _regla(salida_id))
    episodio_id = servicio.centro_avisos(pid)["tarjetas"][0]["id"]
    original = servicio.repo.registrar_actividad

    def falla(proyecto_id, texto, fecha):
        raise OSError("disco lleno")

    monkeypatch.setattr(servicio.repo, "registrar_actividad", falla)
    with pytest.raises(ValueError, match="no se da por hecha"):
        servicio.marcar_visto_aviso(pid, episodio_id)
    tipos = _tipos(servicio.historico_avisos(pid))
    assert "episodio_visto" not in tipos
    with pytest.raises(ValueError, match="no se da por hecha"):
        servicio.crear_regla_aviso(
            pid, _regla(salida_id, titulo="otra", umbral=20))
    tipos = _tipos(servicio.historico_avisos(pid))
    assert tipos.count("regla_creada") == 1
    assert len(servicio.listar_reglas_aviso(pid)) == 1
    monkeypatch.setattr(servicio.repo, "registrar_actividad", original)
    centro = servicio.centro_avisos(pid)
    assert centro["tarjetas"][0]["estado_presentacion"] == "sin_ver"
    servicio.marcar_visto_aviso(pid, episodio_id)
    servicio.crear_regla_aviso(
        pid, _regla(salida_id, titulo="otra", umbral=20))
    tipos = _tipos(servicio.historico_avisos(pid))
    assert tipos.count("episodio_visto") == 1
    assert tipos.count("regla_creada") == 2
    actividad = [h["texto"] for h in
                 servicio.repo.listar_actividad(pid, limite=100)]
    assert sum(t.startswith("Aviso visto") for t in actividad) == 1


def test_p13_vecinos_borrar_deshacer_y_resumen_visto(entorno, monkeypatch):
    # Mismo patrón sin deshacer propio: borrar regla, deshacer el
    # borrado y marcar visto el resumen tampoco fingen si la
    # actividad no se puede guardar.
    servicio, reloj = entorno
    pid, salida_id = _proyecto(servicio)
    creada = servicio.crear_regla_aviso(pid, _regla(salida_id))
    original = servicio.repo.registrar_actividad

    def falla(proyecto_id, texto, fecha):
        raise OSError("disco lleno")

    monkeypatch.setattr(servicio.repo, "registrar_actividad", falla)
    with pytest.raises(ValueError, match="no se da por hecha"):
        servicio.borrar_regla_aviso(pid, creada["id"], confirmar=True)
    assert len(servicio.listar_reglas_aviso(pid)) == 1
    assert "regla_borrada" not in _tipos(servicio.historico_avisos(pid))
    monkeypatch.setattr(servicio.repo, "registrar_actividad", original)
    borrada = servicio.borrar_regla_aviso(
        pid, creada["id"], confirmar=True)
    monkeypatch.setattr(servicio.repo, "registrar_actividad", falla)
    with pytest.raises(ValueError, match="no se da por hecha"):
        servicio.deshacer_borrado_regla_aviso(
            pid, borrada["deshacer_token"])
    assert servicio.listar_reglas_aviso(pid) == []
    assert "borrado_deshacho" not in _tipos(
        servicio.historico_avisos(pid))
    monkeypatch.setattr(servicio.repo, "registrar_actividad", original)
    servicio.deshacer_borrado_regla_aviso(pid, borrada["deshacer_token"])
    tipos = _tipos(servicio.historico_avisos(pid))
    assert tipos.count("regla_borrada") == 1
    assert tipos.count("borrado_deshacho") == 1
    # Resumen visto con la actividad rota: ni marcado ni registrado.
    reloj["ahora"] = datetime(2026, 12, 19, 7, 30, tzinfo=UTC)
    resumen = servicio.centro_avisos(pid)["resumen"]
    monkeypatch.setattr(servicio.repo, "registrar_actividad", falla)
    with pytest.raises(ValueError, match="no se da por hecha"):
        servicio.marcar_visto_resumen_aviso(pid, resumen["id"])
    historico = servicio.historico_avisos(pid)
    assert historico["resumenes"][0]["visto"] is False
    assert "resumen_visto" not in _tipos(historico)
    monkeypatch.setattr(servicio.repo, "registrar_actividad", original)
    servicio.marcar_visto_resumen_aviso(pid, resumen["id"])
    tipos = _tipos(servicio.historico_avisos(pid))
    assert tipos.count("resumen_visto") == 1
