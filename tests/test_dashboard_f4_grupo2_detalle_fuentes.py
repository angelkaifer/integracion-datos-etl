"""F4 Grupo 2: detalle de fuentes e historial de cargas (matriz 16).

Panel C al pulsar el reloj: alimentadoras de la
salida, quién/de dónde en llano sin secretos, última carga e
historial (≤20 con total declarado), retención declarada. El chip de tarde y el editor de cadencia
llegan en G3; sin actualizar (G4/D2), sin tocar Programar.
"""
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from etlmaster import __version__
from etlmaster.aplicacion import Servicio, _de_donde_fuente
from etlmaster.dominio import Carga, Columna, Fuente
from etlmaster.persistencia import crear_repositorio

RAIZ = Path(__file__).resolve().parents[1]
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(encoding="utf-8")
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
AHORA = datetime(2026, 12, 18, 12, 0, tzinfo=UTC)
CSV = b"fecha,importe\n2026-12-01,100\n2026-12-02,50\n"


def _fuente(origen, detalle, nombre="ventas"):
    return Fuente(
        id="f1", proyecto_id="p1", nombre=nombre,
        tipo_archivo=origen if origen != "archivo" else "csv",
        huella_sha256="huella-secreta",
        columnas=(Columna(nombre="importe", tipo="numero"),),
        creado_en=AHORA, origen=origen, identidad="identidad-secreta",
        detalle=detalle)


def test_p3_p9_de_donde_lista_blanca_sin_secretos():
    casos = [
        (_fuente("archivo", {}, "ventas.csv"), "el archivo «ventas.csv»"),
        (_fuente("base_datos", {
            "tipo": "postgres", "tipo_nombre": "PostgreSQL",
            "servidor": "srv-secreto", "puerto": 5432,
            "base_datos": "tienda", "usuario": "usuario-secreto",
            "contrasena": "clave-secreta", "tabla": "ventas"}),
         "la tabla «ventas» de la base de datos «tienda» (PostgreSQL)"),
        (_fuente("api", {
            "direccion": "https://user:pass-secreta@api.example.com/v1"
                         "?api_key=token-secreto&zona=norte",
            "pide_clave": True}),
         "la dirección https://api.example.com/v1?zona=norte"),
        (_fuente("url", {"direccion": "https://example.com/datos.csv",
                         "formato": "csv"}),
         "la dirección https://example.com/datos.csv"),
        (_fuente("sheets", {"hoja_id": "hoja-id-secreto",
                            "titulo": "Ventas 2026", "pestana": "Diciembre"}),
         "la hoja «Ventas 2026» de Sheets, pestaña «Diciembre»"),
        (_fuente("foto", {"foto": True, "salida_id": "salida-id-secreta",
                          "salida_nombre": "Ventas",
                          "fecha_foto": "2026-11-30",
                          "totales_foto": {"importe": 150}}),
         "una foto fija de la salida «Ventas» con fecha 30/11/2026"),
    ]
    for fuente, esperado in casos:
        texto = _de_donde_fuente(fuente)
        assert texto == esperado
        for secreto in ("secreto", "secreta", "huella", "identidad",
                        "srv-", "usuario", "5432"):
            assert secreto not in texto


@pytest.fixture()
def servicio(tmp_path):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/f4g2.db")
    yield Servicio(repo, retencion_cargas=0)
    repo.cerrar()


def _proyecto(servicio):
    proyecto = servicio.crear_proyecto("Tienda")
    servicio.subir_fuente(proyecto["id"], "ventas.csv", CSV)
    flujo = servicio.obtener_flujo(proyecto["id"])
    fuente = next(n for n in flujo["nodos"] if n["tipo"] == "fuente")
    nodos = list(flujo["nodos"]) + [{
        "id": "salida-1", "tipo": "salida", "accion": None,
        "fuente_id": None, "nombre": "resultado", "parametros": {},
        "x": 600, "y": 40}]
    servicio.guardar_flujo(proyecto["id"], nodos, [{
        "id": "c-1", "origen_id": fuente["id"], "destino_id": "salida-1",
        "salida": "correcta", "puerto": 0}])
    servicio.ejecutar_transformacion(proyecto["id"])
    return proyecto["id"], fuente["fuente_id"]


def _contexto(servicio, proyecto):
    return servicio.dashboard(proyecto)["arranque"]["contexto"]


def test_p2_p4_p7_una_carga_y_no_conectada_no_aparece(servicio):
    proyecto, _ = _proyecto(servicio)
    servicio.subir_fuente(proyecto, "otra.csv",
                          b"fecha,importe\n2026-12-03,9\n")
    contexto = _contexto(servicio, proyecto)
    assert [f["nombre"] for f in contexto["fuentes"]] == ["ventas.csv"]
    fuente = contexto["fuentes"][0]
    assert fuente["de_donde"] == "el archivo «ventas.csv»"
    assert fuente["historial_total"] == 1
    assert len(fuente["historial"]) == 1
    unica = fuente["historial"][0]
    assert unica["es_ultima"] is True
    assert unica["num_filas"] == 2 and unica["aviso_total"] == 0
    assert unica["fecha"] == fuente["llegada_en"]
    assert contexto["reloj"]["retencion_cargas"] == 0


def test_p5_historial_orden_de_llegada_no_de_fecha(servicio):
    proyecto, fuente_id = _proyecto(servicio)
    # Fechas editadas que desordenan fecha y llegada: manda la llegada.
    for indice, (dias, filas, avisos) in enumerate(
            [(1, 5, 2), (30, 7, 0)]):
        servicio.repo.guardar_carga(Carga(
            id=f"carga-extra-{indice}", fuente_id=fuente_id,
            fecha=AHORA - timedelta(days=dias),
            num_filas=filas, aviso_total=avisos),
            [{"fecha": "2026-12-01", "importe": 1}] * filas)
    fuente = _contexto(servicio, proyecto)["fuentes"][0]
    assert fuente["historial_total"] == 3
    assert [(c["num_filas"], c["aviso_total"], c["es_ultima"])
            for c in fuente["historial"]] == [
        (7, 0, True), (5, 2, False), (2, 0, False)]
    assert fuente["llegada_en"] == fuente["historial"][0]["fecha"]


def test_p8_historial_acotado_con_total_y_retencion(tmp_path):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/f4g2r.db")
    servicio = Servicio(repo, retencion_cargas=5)
    try:
        proyecto, fuente_id = _proyecto(servicio)
        for indice in range(20):
            servicio.repo.guardar_carga(Carga(
                id=f"carga-{indice}", fuente_id=fuente_id,
                fecha=AHORA - timedelta(days=indice),
                num_filas=indice, aviso_total=0),
                [{"fecha": "2026-12-01", "importe": 1}])
        contexto = _contexto(servicio, proyecto)
        fuente = contexto["fuentes"][0]
        assert fuente["historial_total"] == 21
        assert len(fuente["historial"]) == 20
        assert fuente["historial"][0]["es_ultima"] is True
        assert contexto["reloj"]["retencion_cargas"] == 5
    finally:
        repo.cerrar()


def test_p6_sin_cargar_historial_vacio_sin_inventar(servicio):
    # Huecos de plantilla sin cargar, conectados a su salida.
    plantilla = servicio.listar_plantillas()[0]
    proyecto = servicio.crear_proyecto_desde_plantilla(plantilla["id"])
    contexto = servicio.dashboard(proyecto["id"])["arranque"]["contexto"]
    assert contexto is not None
    sin_cargar = [f for f in contexto["fuentes"] if f["sin_cargar"]]
    assert sin_cargar
    for fuente in sin_cargar:
        assert fuente["historial"] == []
        assert fuente["historial_total"] == 0
        assert fuente["llegada_en"] is None
        assert fuente["num_filas"] is None


def test_p9_payload_sin_secretos_de_detalle(servicio):
    proyecto, fuente_id = _proyecto(servicio)
    fuente = next(f for f in servicio.repo.listar_fuentes(proyecto)
                  if f.id == fuente_id)
    fuente.detalle = {**fuente.detalle,
                      "contrasena": "clave-secreta",
                      "api_key": "token-secreto"}
    servicio.repo.guardar_fuente(fuente)
    tablero = servicio.dashboard(proyecto)
    payload = json.dumps(tablero, ensure_ascii=False)
    assert "clave-secreta" not in payload
    assert "token-secreto" not in payload
    # Corrección QA 0.11.136 P9: ni el id técnico de la fuente ni
    # clave "id" en ninguna alimentadora del payload (contexto,
    # reloj, perfil y por_salida comparten la misma lista).
    assert fuente_id not in payload
    arranque = tablero["arranque"]
    listas = [arranque["contexto"]["fuentes"],
              arranque["contexto"]["reloj"]["fuentes"],
              arranque["perfil"]["fuentes_alimentadoras"]]
    listas += [s["contexto"]["fuentes"]
               for s in arranque["por_salida"].values()
               if s.get("contexto")]
    for lista in listas:
        assert lista
        for alimentadora in lista:
            assert "id" not in alimentadora


def test_p1_p13_p15_js_reloj_boton_panel_lectura():
    assert "function abrirDetalleFuentes" in JS
    assert "function detalleFuentesHtml" in JS
    assert "'<button type=\"button\" class=\"reloj-llegada\" " \
           "data-reloj-llegada" in JS
    assert "Ver fuentes e historial de cargas" in JS
    assert "Fuentes e historial de cargas" in JS
    assert "Historial de cargas" in JS
    assert "se enseñan las " in JS
    assert "Retención configurada" in JS
    assert "Se conservan todas las cargas" in JS
    assert "Aún sin cargar" in JS
    assert "Solo consta esta carga" in JS
    assert "aún no está en las cifras" in JS
    # Corrección QA 0.11.136 P11: sin ejecutar se declara por
    # fuente y el historial no marca vigente sin ejecución.
    assert "const sinEjecutar = Number.isNaN(ejecutado);" in JS
    assert "La salida aún no se ha ejecutado, así que " in JS
    assert "esta carga aún no está en ninguna cifra" in JS
    assert "aún no hay cifras de esta fuente" in JS
    detalle = JS.split("function detalleFuentesHtml")[1]
    assert detalle.index("sinEjecutar") < detalle.index(
        "Última carga (la vigente)")
    # Foco: entra en Cerrar y vuelve al reloj o al botón que abrió.
    assert '"[data-reloj-llegada]"' in JS
    assert "selectorFocoProcedencia" in JS.split(
        "function abrirDetalleFuentes")[1][:900]
    # G3 añade chip de tarde y editor de cadencia al panel C;
    # «Actualizar ahora» llega en G4 (0.11.138).
    assert "data-chip-tarde" in JS
    assert "data-cadencia-guardar" in JS
    assert "Actualizar ahora" in JS  # G4 ya lo trae (0.11.138)
    assert "detalle-fuente" in HTML
    assert "historial-cargas" in HTML
    assert "button.reloj-llegada" in HTML


def test_p11_sin_ejecutar_contexto_sin_ejecutado(servicio):
    # Salida conectada y cargada pero nunca ejecutada: el reloj
    # no trae ejecutado_en (el panel declara por fuente en JS).
    proyecto = servicio.crear_proyecto("Sin ejecutar")
    servicio.subir_fuente(proyecto["id"], "sinejecutar.csv", CSV)
    flujo = servicio.obtener_flujo(proyecto["id"])
    fuente = next(n for n in flujo["nodos"] if n["tipo"] == "fuente")
    nodos = list(flujo["nodos"]) + [{
        "id": "salida-1", "tipo": "salida", "accion": None,
        "fuente_id": None, "nombre": "salida sin ejecutar",
        "parametros": {}, "x": 600, "y": 40}]
    servicio.guardar_flujo(proyecto["id"], nodos, [{
        "id": "c-1", "origen_id": fuente["id"], "destino_id": "salida-1",
        "salida": "correcta", "puerto": 0}])
    contexto = _contexto(servicio, proyecto["id"])
    assert contexto["reloj"]["ejecutado_en"] is None
    assert contexto["reloj"]["estado_codigo"] == "sin_ejecutar"
    assert [f["nombre"] for f in contexto["fuentes"]] == [
        "sinejecutar.csv"]
    assert contexto["fuentes"][0]["historial_total"] == 1


def test_version_01136():
    assert __version__ == "0.11.148"
    assert 'version = "0.11.148"' in \
        (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.148" in HTML
