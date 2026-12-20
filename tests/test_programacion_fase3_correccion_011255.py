"""Corrección P-2 re-QA Fase 3 (0.11.256): texto no guardable importado.

Una elección importada con un surrogate suelto («hoja_excel»:
«Datos\\ud800» en el .etlmaster) caía en la importación con el error
crudo del códec UTF-8, sin motivo llano ni salida; la misma raíz en
cualquier texto importado. Ahora todo lo que entra de fuera como
JSON/texto (importación .etlmaster entera, cuerpo JSON de la API,
opciones de lectura de una subida, parámetros estructurados,
manifiesto de copia, datos JSON/YAML/JSONL y respuesta de una API)
valida texto sano —sin surrogates sueltos, sin nulo ni demás
controles salvo tabulador y saltos— antes de tocar nada: rechazo
entero y atómico, en llano, nombrando el campo y la salida, sin
sanear en silencio ningún nombre ni elección. El unicode legítimo
(tildes, emoji —también como par surrogate válido en el JSON—, CJK)
entra tal cual.
"""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from etlmaster import __version__
from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.formatos import cargar_json_sin_duplicadas, leer_archivo_con_avisos
from etlmaster.persistencia import crear_repositorio
from etlmaster.validaciones import TextoNoSanoError, validar_texto_sano_profundo

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
CSV3 = b"fecha;importe\n2026-12-01;10\n2026-12-02;20\n2026-12-03;30\n"


@pytest.fixture()
def servicio(tmp_path):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/p2.db")
    yield Servicio(repo, retencion_cargas=0)
    repo.cerrar()


@pytest.fixture()
def cliente(servicio):
    return TestClient(crear_app(servicio))


def _exportado(servicio):
    """Proyecto con datos exportado, listo para corromper y reimportar."""
    pid = servicio.crear_proyecto("Tienda")["id"]
    servicio.subir_fuente(pid, "ventas.csv", CSV3, {"separador_csv": ";"})
    contenido, _nombre, _tipo = servicio.exportar_proyecto(pid, con_datos=True)
    return pid, json.loads(contenido.decode("utf-8"))


def _bytes(datos):
    # ensure_ascii escapa el surrogate suelto como «\ud800», igual
    # que el archivo artesanal de la QA; el emoji sale como par válido.
    return json.dumps(datos).encode("utf-8")


def test_version_011255():
    assert __version__ == "0.11.263"
    assert 'version = "0.11.263"' in (RAIZ / "pyproject.toml").read_text(
        encoding="utf-8")
    assert "dashboard.js?v=0.11.263" in HTML


# --- El validador central ----------------------------------------------


@pytest.mark.parametrize("valor,ruta", [
    ({"hoja_excel": "Datos\ud800"}, "hoja_excel"),
    ({"a": [{"b": "x\x00y"}]}, "a[0].b"),
    ({"a": "x\x01y"}, "a"),
    ({"a": "x\x7fy"}, "a"),
    ({"clave\ud800": 1}, "«clave�»"),
    ("suelto\udc00", "el texto"),
])
def test_validador_rechaza_nombrando_el_campo(valor, ruta):
    with pytest.raises(TextoNoSanoError) as fallo:
        validar_texto_sano_profundo(valor)
    assert fallo.value.ruta == ruta
    # La ruta enseñable nunca lleva el carácter malo dentro.
    fallo.value.ruta.encode("utf-8")


@pytest.mark.parametrize("valor", [
    {"nombre": "Café, eñe y €"},
    {"nombre": "Emoji 😀 y CJK 中文"},
    {"texto": "tabulador\ty saltos\nde línea\r\n"},
    {"a": [1, 2.5, True, None, {"b": "vale"}]},
])
def test_validador_deja_pasar_unicode_legitimo(valor):
    assert validar_texto_sano_profundo(valor) is valor


def test_par_surrogate_valido_en_json_es_el_caracter():
    datos = cargar_json_sin_duplicadas(
        r'{"nombre": "Café \ud83d\ude00 中文"}')
    assert datos == {"nombre": "Café 😀 中文"}


# --- Importación .etlmaster: rechazo entero, atómico y llano -----------


def _corromper_hoja(datos):
    datos["fuentes"][0]["detalle"]["opciones_lectura"] = {
        "hoja_excel": "Datos\ud800"}


@pytest.mark.parametrize("corromper,ruta", [
    (_corromper_hoja,
     "fuentes[0].detalle.opciones_lectura.hoja_excel"),
    (lambda d: d["proyecto"].update(nombre="Tienda\ud800"),
     "proyecto.nombre"),
    (lambda d: d["proyecto"].update(descripcion="mal\x01"),
     "proyecto.descripcion"),
    (lambda d: d["fuentes"][0].update(nombre="ventas\x00.csv"),
     "fuentes[0].nombre"),
    (lambda d: d["fuentes"][0]["detalle"].update(direccion="x\udfff"),
     "fuentes[0].detalle.direccion"),
    (lambda d: d["fuentes"][0]["detalle"].update({"clave\ud800": 1}),
     "fuentes[0].detalle[«clave�»]"),
    (lambda d: d["nodos"][0].update(nombre="paso\x02"),
     "nodos[0].nombre"),
    (lambda d: d["fuentes"][0]["cargas"][0]["filas"][0].update(
        fecha="2026\ud800"),
     "fuentes[0].cargas[0].filas[0].fecha"),
    (lambda d: d["fuentes"][0]["cargas"][0]["filas"][0].update(
        fecha="2026\x00"),
     "fuentes[0].cargas[0].filas[0].fecha"),
], ids=["hoja_excel", "nombre-proyecto", "descripcion", "nombre-fuente",
        "detalle", "clave-detalle", "nombre-nodo", "dato-surrogate",
        "dato-nulo"])
def test_importar_texto_no_sano_rechazo_llano_y_atomico(
        servicio, corromper, ruta):
    pid, datos = _exportado(servicio)
    antes = servicio.listar_proyectos()
    fuente_antes = servicio.repo.listar_fuentes(pid)[0]
    corromper(datos)
    with pytest.raises(ValueError) as fallo:
        servicio.importar_proyecto(_bytes(datos))
    mensaje = str(fallo.value)
    assert ruta in mensaje
    assert "caracteres que no se pueden guardar" in mensaje
    assert "Vuelve a exportar el proyecto desde el equipo de origen" in mensaje
    assert "No se ha importado nada" in mensaje
    # Nada del error crudo del códec.
    assert "codec" not in mensaje.lower()
    assert "surrogate" not in mensaje.lower()
    assert "utf-8" not in mensaje.lower()
    # Atómico: ni proyecto creado ni la fuente que ya había tocada.
    assert servicio.listar_proyectos() == antes
    fuente_despues = servicio.repo.listar_fuentes(pid)[0]
    assert fuente_despues.nombre == fuente_antes.nombre
    assert fuente_despues.detalle == fuente_antes.detalle
    # Revisar (sin crear) rechaza igual de llano.
    with pytest.raises(ValueError, match="No se ha importado nada"):
        servicio.revisar_importacion(_bytes(datos))
    assert servicio.listar_proyectos() == antes


def test_importar_unicode_legitimo_entra_tal_cual(servicio):
    _pid, datos = _exportado(servicio)
    datos["proyecto"]["nombre"] = "Café 😀 中文"
    datos["fuentes"][0]["nombre"] = "ventas-ñandú.csv"
    datos["fuentes"][0]["detalle"]["opciones_lectura"] = {
        "hoja_excel": "Datos 😀"}
    importado = servicio.importar_proyecto(_bytes(datos))
    assert importado["nombre"] == "Café 😀 中文"
    fuente = servicio.repo.listar_fuentes(importado["id"])[0]
    assert fuente.nombre == "ventas-ñandú.csv"
    assert fuente.detalle["opciones_lectura"]["hoja_excel"] == "Datos 😀"


# --- API: importar, cuerpo JSON y opciones, todo llano -----------------


def test_api_importar_surrogate_400_llano_sin_crear(servicio, cliente):
    _pid, datos = _exportado(servicio)
    _corromper_hoja(datos)
    antes = len(servicio.listar_proyectos())
    for ruta in ("/api/proyectos/importar/revisar",
                 "/api/proyectos/importar"):
        respuesta = cliente.post(
            ruta,
            files={"archivo": ("copia.etlmaster", _bytes(datos),
                               "application/json")})
        assert respuesta.status_code == 400, respuesta.text
        detalle = respuesta.json()["detail"]
        assert "fuentes[0].detalle.opciones_lectura.hoja_excel" in detalle
        assert "No se ha importado nada" in detalle
        assert "codec" not in detalle.lower()
    assert len(servicio.listar_proyectos()) == antes


def test_api_cuerpo_json_surrogate_422_llano_sin_crear(servicio, cliente):
    antes = len(servicio.listar_proyectos())
    respuesta = cliente.post(
        "/api/proyectos",
        content=rb'{"nombre": "Tienda\ud800"}',
        headers={"Content-Type": "application/json"})
    assert respuesta.status_code == 422, respuesta.text
    detalle = respuesta.json()["detail"]
    assert "«nombre»" in detalle
    assert "No se ha guardado nada" in detalle
    assert "codec" not in detalle.lower()
    assert len(servicio.listar_proyectos()) == antes
    # Nulo y control en el detalle de una fuente, igual de llano.
    pid = servicio.crear_proyecto("Tienda")["id"]
    respuesta = cliente.post(
        f"/api/proyectos/{pid}/fuentes/api",
        content=rb'{"direccion": "https://ejemplo.test/datos\u0000"}',
        headers={"Content-Type": "application/json"})
    assert respuesta.status_code == 422, respuesta.text
    assert "«direccion»" in respuesta.json()["detail"]
    assert servicio.repo.listar_fuentes(pid) == []


def test_api_cuerpo_json_unicode_legitimo_entra(cliente):
    respuesta = cliente.post(
        "/api/proyectos",
        content=rb'{"nombre": "Caf\u00e9 \ud83d\ude00 \u4e2d\u6587"}',
        headers={"Content-Type": "application/json"})
    assert respuesta.status_code == 201, respuesta.text
    assert respuesta.json()["nombre"] == "Café 😀 中文"


def test_api_opciones_surrogate_llano_sin_tocar_la_fuente(servicio, cliente):
    pid = servicio.crear_proyecto("Tienda")["id"]
    fuente = servicio.subir_fuente(
        pid, "ventas.csv", CSV3, {"separador_csv": ";"})
    detalle_antes = dict(
        servicio.repo.obtener_fuente(fuente["id"]).detalle)
    respuesta = cliente.post(
        f"/api/proyectos/{pid}/fuentes/{fuente['id']}/recargar",
        files={"archivo": ("ventas.csv", CSV3, "text/csv")},
        data={"opciones": r'{"hoja_excel": "Datos\ud800"}'})
    assert respuesta.status_code == 400, respuesta.text
    detalle = respuesta.json()["detail"]
    assert "hoja_excel" in detalle
    assert "Elige de nuevo" in detalle
    assert "No se ha subido nada" in detalle
    assert "codec" not in detalle.lower()
    # La elección guardada no se ha tocado ni saneado en silencio.
    assert servicio.repo.obtener_fuente(fuente["id"]).detalle == detalle_antes


# --- Datos JSON/YAML/JSONL: la misma raíz, el mismo rechazo ------------


@pytest.mark.parametrize("nombre,contenido", [
    ("x.json", rb'[{"a": "x\ud800y"}]'),
    ("x.json", rb'[{"a": "x\u0000y"}]'),
    ("x.json", rb'[{"a": "x\u0001y"}]'),
    ("x.jsonl", rb'{"a": "x\u0000y"}' + b"\n"),
    ("x.yaml", b'- a: "x\\u0000y"\n'),
], ids=["json-surrogate", "json-nulo", "json-control",
        "jsonl-nulo", "yaml-nulo"])
def test_datos_texto_no_sano_rechazo_llano(nombre, contenido):
    with pytest.raises(ValueError) as fallo:
        leer_archivo_con_avisos(nombre, contenido)
    assert "caracteres que no se pueden guardar" in str(fallo.value)
    assert "codec" not in str(fallo.value).lower()


def test_datos_unicode_legitimo_entra():
    columnas, filas, _avisos = leer_archivo_con_avisos(
        "x.json", '[{"a": "Café 😀 中文"}]'.encode())
    assert columnas == ["a"]
    assert filas == [{"a": "Café 😀 中文"}]
