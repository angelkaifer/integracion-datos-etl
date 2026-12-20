"""F7 Grupo 1: marca persistente de personales (matriz 18, D1 A).

Por proyecto y nombre de columna normalizado; sin marca manda la
detección F5, con marca manda la marca en los dos sentidos, en
foto y en los cinco formatos, frase de aviso F6 y viaje en
.etlmaster/copia. Sin pantalla nueva (asistente G6) y sin tocar
Programar. Siembra de datos-siembra-qa-f7.md: total 1.000,
Sevilla 550, Málaga 250, Córdoba 200, 6 pedidos.
"""
import json
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from etlmaster import __version__
from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.dashboard_exportacion import (
    normalizar_nombre_columna,
    resolver_personales,
)
from etlmaster.persistencia import crear_repositorio

RAIZ = Path(__file__).resolve().parents[1]
AHORA = datetime(2026, 12, 18, 10, 0, tzinfo=UTC)

CSV = (
    "fecha,provincia,nombre_producto,cliente_nombre,"
    "contacto_principal,cliente_email,documento,observaciones,"
    "importe\n"
    "2026-01-05,Sevilla,Café de ejemplo,Persona Ficticia Uno,"
    "600000001,persona1@ejemplo.invalid,00000001X,sin nota,100\n"
    "2026-01-12,Málaga,Té de ejemplo,Persona Ficticia Dos,"
    "600000002,persona2@ejemplo.invalid,00000002X,"
    "llamar al 600000002 por la mañana,200\n"
    "2026-02-03,Sevilla,Café de ejemplo,Persona Ficticia Tres,"
    "600000003,persona3@ejemplo.invalid,00000003X,sin nota,300\n"
    "2026-02-18,Málaga,Té de ejemplo,Persona Ficticia Cuatro,"
    "600000004,persona4@ejemplo.invalid,00000004X,sin nota,50\n"
    "2026-03-02,Sevilla,Café de ejemplo,Persona Ficticia Cinco,"
    "600000005,persona5@ejemplo.invalid,00000005X,sin nota,150\n"
    "2026-03-20,Córdoba,Café de ejemplo,Persona Ficticia Seis,"
    "600000006,persona6@ejemplo.invalid,00000006X,sin nota,200\n"
).encode()

SECRETOS = (
    "600000001", "600000002", "persona1@ejemplo.invalid",
    "Persona Ficticia", "00000001X",
)


@pytest.fixture()
def entorno(tmp_path):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/f7g1.db")
    reloj = {"ahora": AHORA}
    servicio = Servicio(
        repo, retencion_cargas=0, reloj=lambda: reloj["ahora"])
    yield servicio, reloj, tmp_path
    repo.cerrar()


def _proyecto(servicio, nombre="Ventas de ejemplo F7", csv=CSV):
    pid = servicio.crear_proyecto(nombre)["id"]
    servicio.subir_fuente(pid, "ventas-ejemplo.csv", csv)
    flujo = servicio.obtener_flujo(pid)
    fuente = next(n for n in flujo["nodos"] if n["tipo"] == "fuente")
    salida_nodo = f"salida-{pid[:8]}"
    nodos = list(flujo["nodos"]) + [{
        "id": salida_nodo, "tipo": "salida", "accion": None,
        "fuente_id": None, "nombre": "resultado", "parametros": {},
        "x": 600, "y": 40}]
    servicio.guardar_flujo(pid, nodos, [{
        "id": f"c-{pid[:8]}", "origen_id": fuente["id"],
        "destino_id": salida_nodo, "salida": "correcta",
        "puerto": 0}])
    servicio.ejecutar_transformacion(pid)
    return pid


def _marcar(servicio, pid, *marcas, confirmar_ensenar=False):
    return servicio.confirmar_marcas_personales(pid, {
        "marcas": [
            {"columna": columna, "estado": estado,
             **({"origen": origen} if origen else {})}
            for columna, estado, *resto in marcas
            for origen in [resto[0] if resto else None]],
        "confirmar_ensenar": confirmar_ensenar})


def test_p1_p2_marca_guarda_y_sin_marca_manda_deteccion(entorno):
    servicio, _reloj, _tmp = entorno
    pid = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    foto = servicio.componer_foto_exportacion(pid, panel["id"])
    # Sin marca: detección F5 y declarada como detección.
    assert set(foto["personales"]["ocultadas"]) == {
        "cliente_nombre", "cliente_email"}
    detalle = {d["columna"]: d
               for d in foto["personales"]["detalle_por_columna"]}
    assert detalle["cliente_email"]["mando"] == "deteccion"
    assert "sin confirmar" in detalle["cliente_email"]["declaracion"]
    # Propuesta: detectadas propuestas, nombre raro sin propuesta.
    listado = servicio.listar_marcas_personales(pid)
    propuestas = {p["columna"]: p for p in listado["propuestas"]}
    assert propuestas["cliente_email"]["propuesta"] == "personal"
    assert propuestas["contacto_principal"]["propuesta"] is None
    assert propuestas["nombre_producto"]["personal"] is False
    # La marca guarda proyecto/columna/estado/origen/fecha tal cual.
    _marcar(servicio, pid,
            ("contacto_principal", "personal", "puesta_a_mano"))
    marcas = servicio.listar_marcas_personales(pid)["marcas"]
    assert marcas == [{
        "columna": "contacto_principal",
        "nombre_normalizado": "contacto_principal",
        "estado": "personal",
        "origen": "puesta_a_mano",
        "fecha": AHORA.isoformat(),
        "creada_en": AHORA.isoformat(),
        "corrupta": False,
        "aviso": None,
    }]
    # API: listar y cambiar por la puerta real.
    cliente = TestClient(crear_app(servicio))
    respuesta = cliente.get(
        f"/api/proyectos/{pid}/dashboard/personales/marcas")
    assert respuesta.status_code == 200
    assert respuesta.json()["marcas"][0]["columna"] == \
        "contacto_principal"
    respuesta = cliente.put(
        f"/api/proyectos/{pid}/dashboard/personales/marcas",
        json={"columna": "documento", "estado": "personal"})
    assert respuesta.status_code == 200
    assert {m["columna"] for m in
            servicio.listar_marcas_personales(pid)["marcas"]} == {
                "contacto_principal", "documento"}


def test_p3_p12_marca_tapa_nombre_raro_en_los_cinco_formatos(entorno):
    servicio, _reloj, _tmp = entorno
    pid = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    _marcar(servicio, pid,
            ("contacto_principal", "personal"),
            ("documento", "personal"))
    foto = servicio.componer_foto_exportacion(pid, panel["id"])
    texto_foto = json.dumps(foto, ensure_ascii=False)
    for secreto in SECRETOS:
        assert secreto not in texto_foto
    assert "1.000" in texto_foto or "1000" in texto_foto
    # Observaciones sin marcar: el teléfono dentro se tapa igual.
    assert "llamar al" in texto_foto
    titulo = "Informe 600000001 persona1@ejemplo.invalid"
    artefactos = {
        "pdf": servicio.exportar_panel_pdf(
            pid, panel["id"], titulo=titulo),
        "png": servicio.exportar_panel_png(
            pid, panel["id"], titulo=titulo),
        "html": servicio.exportar_panel_html(
            pid, panel["id"], titulo=titulo),
        "csv": servicio.exportar_panel_datos(
            pid, panel["id"], formato_datos="csv", titulo=titulo),
        "xlsx": servicio.exportar_panel_datos(
            pid, panel["id"], formato_datos="xlsx", titulo=titulo),
    }
    for formato, (contenido, nombre, _mime) in artefactos.items():
        for secreto in SECRETOS:
            assert secreto.encode() not in contenido, formato
            assert secreto not in nombre, formato
    actividad = " ".join(
        hecho["texto"] for hecho in
        servicio.repo.listar_actividad(pid, limite=100))
    for secreto in SECRETOS:
        assert secreto not in actividad


def test_p4_p5_p6_desmarcar_con_confirmacion_e_incluir_pidiendo(
        entorno):
    servicio, _reloj, _tmp = entorno
    pid = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    # Destapar sin confirmación expresa: rechazo que nombra qué
    # se va a enseñar y nada guardado.
    with pytest.raises(ValueError, match="cliente_email"):
        _marcar(servicio, pid,
                ("cliente_email", "se_puede_ensenar"))
    assert servicio.listar_marcas_personales(pid)["marcas"] == []
    _marcar(servicio, pid,
            ("cliente_email", "se_puede_ensenar"),
            confirmar_ensenar=True)
    foto = servicio.componer_foto_exportacion(pid, panel["id"])
    assert "cliente_email" not in foto["personales"]["ocultadas"]
    assert foto["personales"]["ensenadas_por_marca"] == [
        "cliente_email"]
    detalle = {d["columna"]: d
               for d in foto["personales"]["detalle_por_columna"]}
    assert detalle["cliente_email"]["mando"] == "marca"
    assert "persona1@ejemplo.invalid" in json.dumps(foto)
    # Incluir personales sigue exigiendo pedirlo: la marca sola
    # nunca incluye; con petición expresa se declara incluida.
    _marcar(servicio, pid, ("contacto_principal", "personal"))
    foto = servicio.componer_foto_exportacion(pid, panel["id"])
    assert "600000001" not in json.dumps(foto)
    foto_incluida = servicio.componer_foto_exportacion(
        pid, panel["id"], incluir_personales=True)
    assert "contacto_principal" in \
        foto_incluida["personales"]["incluidas"]
    assert "600000001" in json.dumps(foto_incluida)
    assert "porque se pidió expresamente" in \
        foto_incluida["personales"]["declaracion"]


def test_p7_p8_lote_y_cambiar_de_opinion_sin_gemelas(entorno):
    servicio, reloj, _tmp = entorno
    pid = _proyecto(servicio)
    # Confirmar propuesta en lote quitando una: la quitada sigue
    # oculta por detección, sin marca.
    _marcar(servicio, pid,
            ("cliente_nombre", "personal", "propuesta_confirmada"))
    listado = servicio.listar_marcas_personales(pid)
    assert [m["origen"] for m in listado["marcas"]] == [
        "propuesta_confirmada"]
    propuestas = {p["columna"]: p for p in listado["propuestas"]}
    assert propuestas["cliente_email"]["mando"] == "deteccion"
    assert propuestas["cliente_email"]["personal"] is True
    # Cambiar de opinión actualiza la misma marca, con fecha y
    # origen del cambio, sin gemelas.
    reloj["ahora"] = AHORA + timedelta(days=1)
    _marcar(servicio, pid,
            ("cliente_nombre", "se_puede_ensenar"),
            confirmar_ensenar=True)
    marcas = servicio.listar_marcas_personales(pid)["marcas"]
    assert len(marcas) == 1
    assert marcas[0]["estado"] == "se_puede_ensenar"
    assert marcas[0]["fecha"] == reloj["ahora"].isoformat()
    assert marcas[0]["creada_en"] == AHORA.isoformat()
    reloj["ahora"] = AHORA + timedelta(days=2)
    _marcar(servicio, pid, ("cliente_nombre", "personal"))
    marcas = servicio.listar_marcas_personales(pid)["marcas"]
    assert len(marcas) == 1
    assert marcas[0]["estado"] == "personal"
    panel = servicio.crear_panel_arranque(pid)
    foto = servicio.componer_foto_exportacion(pid, panel["id"])
    assert "Persona Ficticia" not in json.dumps(foto)


def test_p9_acentos_mayusculas_separadores_casan_igual(entorno):
    # La misma normalización en marca y detección.
    assert normalizar_nombre_columna("Teléfono contacto") == \
        normalizar_nombre_columna("TELEFONO-CONTACTO") == \
        "telefono_contacto"
    decisiones = resolver_personales(
        ["telefono_contacto", "TELEFONO-CONTACTO", "telefono_tienda"],
        [{"nombre": "Teléfono contacto",
          "nombre_normalizado": "telefono_contacto",
          "estado": "personal", "origen": "puesta_a_mano",
          "fecha": AHORA.isoformat(), "version_esquema": 1},
         {"nombre": "telefono_tienda",
          "nombre_normalizado": "telefono_tienda",
          "estado": "se_puede_ensenar", "origen": "puesta_a_mano",
          "fecha": AHORA.isoformat(), "version_esquema": 1}])
    por_columna = {d["columna"]: d for d in decisiones}
    assert por_columna["telefono_contacto"]["personal"] is True
    assert por_columna["telefono_contacto"]["mando"] == "marca"
    # La parecida declarada enseñable no cae por parecido.
    assert por_columna["telefono_tienda"]["personal"] is False
    # En app real: marcar con acentos tapa la columna con guiones.
    servicio, _reloj, _tmp = entorno
    csv = (
        "fecha,provincia,telefono_contacto,telefono_tienda,importe\n"
        "2026-01-05,Sevilla,600000001,910000001,100\n"
        "2026-01-12,Málaga,600000002,910000002,200\n").encode()
    pid = _proyecto(servicio, csv=csv)
    _marcar(servicio, pid, ("Teléfono contacto", "personal"))
    _marcar(servicio, pid,
            ("telefono_tienda", "se_puede_ensenar"),
            confirmar_ensenar=True)
    panel = servicio.crear_panel_arranque(pid)
    foto = servicio.componer_foto_exportacion(pid, panel["id"])
    texto = json.dumps(foto)
    assert "600000001" not in texto
    assert "910000001" in texto
    assert foto["personales"]["ensenadas_por_marca"] == [
        "telefono_tienda"]


def test_p10_columna_que_no_existe_se_rechaza_en_llano(entorno):
    servicio, _reloj, _tmp = entorno
    pid = _proyecto(servicio)
    with pytest.raises(ValueError, match="no es una columna"):
        _marcar(servicio, pid, ("columna_inventada", "personal"))
    assert servicio.listar_marcas_personales(pid)["marcas"] == []


def test_p11_renombrar_en_el_lienzo_no_destapa(entorno):
    servicio, _reloj, _tmp = entorno
    pid = _proyecto(servicio)
    _marcar(servicio, pid, ("contacto_principal", "personal"))
    flujo = servicio.obtener_flujo(pid)
    fuente = next(n for n in flujo["nodos"] if n["tipo"] == "fuente")
    salida = next(n for n in flujo["nodos"] if n["tipo"] == "salida")
    columnas = [
        "fecha", "provincia", "nombre_producto", "cliente_nombre",
        "contacto_principal", "cliente_email", "documento",
        "observaciones", "importe"]
    renombrar = {
        "id": "renombrar-1", "tipo": "accion",
        "accion": "seleccionar_renombrar", "fuente_id": None,
        "nombre": "renombrar", "x": 300, "y": 40,
        "parametros": {"columnas": [
            {"origen": columna,
             "destino": "contacto"
             if columna == "contacto_principal" else columna}
            for columna in columnas]}}
    servicio.guardar_flujo(
        pid, list(flujo["nodos"]) + [renombrar], [
            {"id": "c-ren-1", "origen_id": fuente["id"],
             "destino_id": "renombrar-1", "salida": "correcta",
             "puerto": 0},
            {"id": "c-ren-2", "origen_id": "renombrar-1",
             "destino_id": salida["id"], "salida": "correcta",
             "puerto": 0}])
    servicio.ejecutar_transformacion(pid)
    panel = servicio.crear_panel_arranque(pid)
    foto = servicio.componer_foto_exportacion(pid, panel["id"])
    texto = json.dumps(foto, ensure_ascii=False)
    assert "600000001" not in texto
    assert "contacto" in foto["personales"]["ocultadas"]
    # Corrección QA 0.11.182 P11: la seguida tapa «contacto» y
    # lo declara; la original no queda como «sin columna» con un
    # «no tapa ni destapa» contradictorio, y el listado dice lo
    # mismo que la foto. La detección sigue tapando correo.
    assert foto["personales"]["marcas_sin_columna"] == []
    assert servicio.listar_marcas_personales(
        pid)["marcas_sin_columna"] == []
    assert not any(
        "no tapa ni destapa" in aviso
        for aviso in foto["personales"]["avisos_marcas"])
    detalle = {d["columna"]: d
               for d in foto["personales"]["detalle_por_columna"]}
    assert detalle["contacto"]["renombrada_desde"] == \
        "contacto_principal"
    assert detalle["cliente_email"]["mando"] == "deteccion"


def test_p13_marca_viaja_en_etlmaster_y_en_la_base(entorno):
    servicio, _reloj, tmp_path = entorno
    pid = _proyecto(servicio)
    _marcar(servicio, pid,
            ("contacto_principal", "personal", "puesta_a_mano"),
            ("documento", "personal", "propuesta_confirmada"))
    contenido, _nombre, _mime = servicio.exportar_proyecto(pid)
    datos = json.loads(contenido)
    assert datos["version"] == 6
    assert {(m["nombre"], m["estado"], m["origen"])
            for m in datos["marcas_personales"]} == {
                ("contacto_principal", "personal", "puesta_a_mano"),
                ("documento", "personal", "propuesta_confirmada")}
    for secreto in SECRETOS:
        assert secreto.encode() not in contenido
    revision = servicio.revisar_importacion(contenido)
    assert revision["num_marcas_personales"] == 2
    importado = servicio.importar_proyecto(contenido)
    marcas = servicio.listar_marcas_personales(
        importado["id"])["marcas"]
    assert {m["columna"] for m in marcas} == {
        "contacto_principal", "documento"}
    # El proyecto original no se mezcla ni se sobrescribe.
    assert len(servicio.listar_marcas_personales(pid)["marcas"]) == 2
    # Copia de cuenta = SQLite entera: la tabla viaja en el archivo
    # y al reabrir la base las marcas se leen tal cual.
    conexion = sqlite3.connect(tmp_path / "f7g1.db")
    filas = conexion.execute(
        "SELECT nombre, estado FROM dashboard_marcas_personales "
        "WHERE proyecto_id = ? ORDER BY nombre", (pid,)).fetchall()
    conexion.close()
    assert filas == [("contacto_principal", "personal"),
                     ("documento", "personal")]
    # Archivo antiguo sin marcas: importa y manda la detección.
    datos["version"] = 5
    datos.pop("marcas_personales")
    antiguo = servicio.importar_proyecto(
        json.dumps(datos).encode())
    assert servicio.listar_marcas_personales(
        antiguo["id"])["marcas"] == []


def test_p14_p15_sin_marca_ajena_y_borrar_proyecto(entorno):
    servicio, _reloj, _tmp = entorno
    pid = _proyecto(servicio)
    otro = _proyecto(servicio, nombre="Proyecto de Javier")
    _marcar(servicio, pid, ("contacto_principal", "personal"))
    # La marca ajena no se lista ni tapa columnas propias.
    assert servicio.listar_marcas_personales(otro)["marcas"] == []
    panel_otro = servicio.crear_panel_arranque(otro)
    foto_otro = servicio.componer_foto_exportacion(
        otro, panel_otro["id"])
    assert "contacto_principal" not in \
        foto_otro["personales"]["ocultadas"]
    with pytest.raises(ValueError, match="no existe"):
        servicio.listar_marcas_personales("proyecto-que-no-esta")
    # Papelera conserva y restaurar devuelve; purgar borra.
    servicio.borrar_proyecto(pid)
    with pytest.raises(ValueError, match="papelera"):
        servicio.listar_marcas_personales(pid)
    servicio.restaurar_proyecto(pid)
    assert len(servicio.listar_marcas_personales(pid)["marcas"]) == 1
    servicio.borrar_proyecto(pid)
    servicio.purgar_proyecto(pid)
    assert servicio.repo.listar_marcas_personales_dashboard(pid) == []


def test_p16_marca_corrupta_tapa_y_se_declara(entorno):
    servicio, _reloj, tmp_path = entorno
    pid = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    conexion = sqlite3.connect(tmp_path / "f7g1.db")
    conexion.execute(
        "INSERT INTO dashboard_marcas_personales (id, proyecto_id, "
        "nombre, nombre_normalizado, estado, origen, fecha, "
        "creada_en, version_esquema) VALUES (?, ?, ?, ?, ?, ?, ?, "
        "?, ?)",
        ("corrupta-1", pid, "contacto_principal",
         "contacto_principal", "estado-roto", "puesta_a_mano",
         "no-es-una-fecha", "no-es-una-fecha", 99))
    conexion.commit()
    conexion.close()
    listado = servicio.listar_marcas_personales(pid)
    assert listado["marcas"][0]["corrupta"] is True
    assert "se trata como personal" in listado["marcas"][0]["aviso"]
    foto = servicio.componer_foto_exportacion(pid, panel["id"])
    assert "600000001" not in json.dumps(foto)
    detalle = {d["columna"]: d
               for d in foto["personales"]["detalle_por_columna"]}
    assert detalle["contacto_principal"]["mando"] == "marca_corrupta"
    assert foto["personales"]["avisos_marcas"]


def test_p17_limite_declarado_sin_guardar_a_medias(entorno):
    servicio, _reloj, tmp_path = entorno
    pid = _proyecto(servicio)
    conexion = sqlite3.connect(tmp_path / "f7g1.db")
    conexion.executemany(
        "INSERT INTO dashboard_marcas_personales (id, proyecto_id, "
        "nombre, nombre_normalizado, estado, origen, fecha, "
        "creada_en, version_esquema) VALUES (?, ?, ?, ?, "
        "'personal', 'puesta_a_mano', ?, ?, 1)",
        [(f"m-{i}", pid, f"columna_{i}", f"columna_{i}",
          AHORA.isoformat(), AHORA.isoformat())
         for i in range(200)])
    conexion.commit()
    conexion.close()
    with pytest.raises(ValueError, match="límite es 200"):
        _marcar(servicio, pid, ("documento", "personal"))
    assert len(servicio.repo.listar_marcas_personales_dashboard(
        pid)) == 200


def test_p18_sin_valores_en_marca_payload_ni_actividad(entorno):
    servicio, _reloj, _tmp = entorno
    pid = _proyecto(servicio)
    respuesta = _marcar(
        servicio, pid, ("contacto_principal", "personal"))
    listado = servicio.listar_marcas_personales(pid)
    actividad = " ".join(
        hecho["texto"] for hecho in
        servicio.repo.listar_actividad(pid, limite=100))
    for texto in (json.dumps(respuesta), json.dumps(listado),
                  actividad):
        for secreto in SECRETOS:
            assert secreto not in texto
    assert "contacto_principal" in actividad


def test_f6_frase_aviso_respeta_la_marca(entorno):
    servicio, _reloj, _tmp = entorno
    pid = _proyecto(servicio)
    _marcar(servicio, pid, ("contacto_principal", "personal"))
    salida_id = servicio.repo.listar_salidas(pid)[0].id
    _salida, _perfil, personales = servicio._salida_para_aviso(
        pid, salida_id)
    assert "contacto_principal" in personales
    assert "cliente_email" in personales


def test_version_y_migracion_0021(entorno):
    assert __version__ == "0.11.263"
    assert 'version = "0.11.263"' in (
        RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    html = (RAIZ / "src/etlmaster/interfaz.html").read_text(
        encoding="utf-8")
    assert "dashboard.js?v=0.11.263" in html
    migracion = (
        RAIZ / "src/etlmaster/migraciones/versions/"
        "0021_dashboard_marcas_personales.py").read_text(
            encoding="utf-8")
    assert 'revision = "0021"' in migracion
    assert 'down_revision = "0020"' in migracion


def test_correccion_p5_declaracion_fiel_segun_deteccion(entorno):
    # QA 0.11.182 P5: «parecía personal» solo si la detección lo
    # habría tapado; nombre_producto no parecía personal.
    servicio, _reloj, _tmp = entorno
    pid = _proyecto(servicio)
    _marcar(servicio, pid, ("nombre_producto", "se_puede_ensenar"))
    _marcar(servicio, pid, ("cliente_email", "se_puede_ensenar"),
            confirmar_ensenar=True)
    panel = servicio.crear_panel_arranque(pid)
    foto = servicio.componer_foto_exportacion(pid, panel["id"])
    detalle = {d["columna"]: d
               for d in foto["personales"]["detalle_por_columna"]}
    assert detalle["nombre_producto"]["detectada"] is False
    assert "parecía personal" not in \
        detalle["nombre_producto"]["declaracion"]
    assert "no es de los personales conocidos" in \
        detalle["nombre_producto"]["declaracion"]
    assert detalle["cliente_email"]["detectada"] is True
    assert "parecía personal" in \
        detalle["cliente_email"]["declaracion"]


def test_correccion_p6_preparar_respeta_el_si_sin_entregar(entorno):
    # QA 0.11.182 P6: preparar con incluir_personales declara
    # las incluidas como la foto que se descargará, sin entregar
    # valores en lo preparado.
    servicio, _reloj, _tmp = entorno
    pid = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    _marcar(servicio, pid,
            ("contacto_principal", "personal"),
            ("documento", "personal"))
    cliente = TestClient(crear_app(servicio))
    base = (f"/api/proyectos/{pid}/dashboard/paneles/"
            f"{panel['id']}/preparar-exportacion")
    sin = cliente.post(base, json={}).json()
    assert set(sin["personales"]["ocultadas"]) == {
        "cliente_nombre", "contacto_principal", "cliente_email",
        "documento"}
    assert sin["personales"]["incluidas"] == []
    con = cliente.post(
        base, json={"incluir_personales": True}).json()
    foto_incluida = servicio.componer_foto_exportacion(
        pid, panel["id"], incluir_personales=True)
    assert con["personales"]["incluidas"] == \
        foto_incluida["personales"]["incluidas"]
    assert con["personales"]["ocultadas"] == []
    assert "porque se pidió expresamente" in \
        con["personales"]["declaracion"]
    texto = json.dumps(con, ensure_ascii=False)
    for secreto in SECRETOS:
        assert secreto not in texto
    with pytest.raises(ValueError, match="sí o no"):
        servicio.preparar_exportacion_panel(
            pid, panel["id"], incluir_personales="si")
    # La ventana pinta las incluidas sin decir «sin personales».
    js = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(
        encoding="utf-8")
    assert "datos.personales.incluidas" in js
    assert "Personales incluidos porque se pidió" in js


def test_correccion_p9_variantes_nombradas_y_nombre_confirmado(
        entorno):
    # QA 0.11.182 P9/P5: marcar «Teléfono contacto» guarda ese
    # nombre, tapa y nombra las dos variantes; la tienda
    # enseñable se enseña también incrustada en una nota.
    servicio, _reloj, _tmp = entorno
    csv = (
        "fecha,provincia,telefono_contacto,TELEFONO-CONTACTO,"
        "telefono_tienda,observaciones,importe\n"
        "2026-01-05,Sevilla,600000001,600000001,910000001,"
        "llamar a la tienda al 910000001 o al 600000001,100\n"
        "2026-01-12,Málaga,600000002,600000002,910000002,"
        "sin nota,200\n").encode()
    pid = _proyecto(servicio, csv=csv)
    _marcar(servicio, pid, ("Teléfono contacto", "personal"))
    _marcar(servicio, pid,
            ("telefono_tienda", "se_puede_ensenar"),
            confirmar_ensenar=True)
    marcas = servicio.listar_marcas_personales(pid)["marcas"]
    assert "Teléfono contacto" in {m["columna"] for m in marcas}
    propuestas = {p["columna"] for p in
                  servicio.listar_marcas_personales(pid)["propuestas"]}
    assert {"telefono_contacto", "TELEFONO-CONTACTO"} <= propuestas
    panel = servicio.crear_panel_arranque(pid)
    foto = servicio.componer_foto_exportacion(pid, panel["id"])
    assert {"telefono_contacto", "TELEFONO-CONTACTO"} <= set(
        foto["personales"]["ocultadas"])
    detalle = {d["columna"]: d
               for d in foto["personales"]["detalle_por_columna"]}
    assert detalle["TELEFONO-CONTACTO"]["mando"] == "marca"
    texto = json.dumps(foto, ensure_ascii=False)
    assert "600000001" not in texto
    assert "910000001" in texto
    contenido, _nombre, _mime = servicio.exportar_panel_datos(
        pid, panel["id"], formato_datos="csv", titulo="Datos")
    assert b"600000001" not in contenido
    # La variante va nombrada en la declaración del CSV, pero
    # no como columna de datos.
    assert b"TELEFONO-CONTACTO" in contenido
    assert b";TELEFONO-CONTACTO;" not in contenido
    assert b"910000001" in contenido


def test_correccion_p12_telefono_en_texto_libre_siempre(entorno):
    # QA 0.11.182 P12 (defecto): sin marca sobre
    # contacto_principal, el teléfono y el correo dentro de
    # observaciones se tapan en foto y CSV; la celda propia sin
    # marca queda como residual declarado, y con inclusión
    # pedida el texto sale entero.
    servicio, _reloj, _tmp = entorno
    csv = (
        "fecha,provincia,contacto_principal,observaciones,"
        "importe\n"
        "2026-01-05,Sevilla,600000001,"
        "llamar al 600000001 o escribir a "
        "alguien@ejemplo.invalid hoy,100\n"
        "2026-01-12,Málaga,600000002,sin nota,200\n").encode()
    pid = _proyecto(servicio, csv=csv)
    panel = servicio.crear_panel_arranque(pid)
    foto = servicio.componer_foto_exportacion(pid, panel["id"])
    assert foto["personales"]["ocultadas"] == []
    filas = foto["detalle"]["filas"]
    nota = next(f["observaciones"] for f in filas
                if "llamar" in str(f.get("observaciones")))
    assert "600000001" not in nota
    assert "alguien@ejemplo.invalid" not in nota
    assert "dato personal oculto" in nota
    assert any(f.get("contacto_principal") == "600000001"
               for f in filas)
    assert "texto libre se tapa siempre" in \
        foto["personales"]["criterio"]
    contenido, nombre, _mime = servicio.exportar_panel_datos(
        pid, panel["id"], formato_datos="csv",
        titulo="Informe 600000099")
    assert b"alguien@ejemplo.invalid" not in contenido
    assert b"llamar al 600000001" not in contenido
    assert b"600000099" not in contenido
    assert "600000099" not in nombre
    foto_incluida = servicio.componer_foto_exportacion(
        pid, panel["id"], incluir_personales=True)
    assert "llamar al 600000001" in json.dumps(foto_incluida)
