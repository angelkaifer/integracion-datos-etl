"""Corrección P-3 re-QA Fase 3 (0.11.256): controles C1 y Cf que suplantan.

La re-QA de 0.11.256 dejó un parcial: los controles C1
(U+0080–U+009F, categoría Cc como los C0) se colaban en el texto
sano —``hoja_excel: "Datos\\u0085"`` importaba y creaba, revisar
lo daba por bueno, un valor JSON con C1 subía y la recarga con C1
solo caía por hoja ausente sin la salida de elegir de nuevo—.
Ahora ``texto_sano`` rechaza todo Cc (C0+C1+DEL) salvo tabulador
y saltos ya permitidos, en todos los caminos de P-2.

Decisión sobre los Cf de suplantación visual (justificación
completa junto al patrón en ``validaciones``): se rechazan igual,
en nombres/elecciones y en datos, bidi U+202A–U+202E y
U+2066–U+2069 (invierten lo que se lee), BOM U+FEFF en cualquier
posición del campo (el de archivo lo quita el decodificador) y
guion suave U+00AD (invisible). ZWJ/ZWNJ (emoji compuestos,
idiomas), marcas LRM/RLM, texto RTL y demás unicode legítimo
siguen entrando tal cual. Aviso llano igual que P-2, nada a
medias: campo nombrado y salida, sin crear ni tocar nada.
"""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from etlmaster import __version__
from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.formatos import leer_archivo_con_avisos
from etlmaster.persistencia import crear_repositorio
from etlmaster.validaciones import (
    TextoNoSanoError,
    texto_sano,
    validar_texto_sano_profundo,
)

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
CSV3 = b"fecha;importe\n2026-12-01;10\n2026-12-02;20\n2026-12-03;30\n"
C1 = [chr(codigo) for codigo in range(0x80, 0xA0)]
CF_SUPLANTAN = (
    [chr(codigo) for codigo in range(0x202A, 0x202F)]
    + [chr(codigo) for codigo in range(0x2066, 0x206A)]
    + ["\ufeff", "\u00ad"]
)


@pytest.fixture()
def servicio(tmp_path):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/p3.db")
    yield Servicio(repo, retencion_cargas=0)
    repo.cerrar()


@pytest.fixture()
def cliente(servicio):
    return TestClient(crear_app(servicio))


def _exportado(servicio):
    pid = servicio.crear_proyecto("Tienda")["id"]
    servicio.subir_fuente(pid, "ventas.csv", CSV3, {"separador_csv": ";"})
    contenido, _nombre, _tipo = servicio.exportar_proyecto(pid, con_datos=True)
    return pid, json.loads(contenido.decode("utf-8"))


def _bytes(datos):
    return json.dumps(datos).encode("utf-8")


def test_version_011256():
    assert __version__ == "0.11.263"
    assert 'version = "0.11.263"' in (RAIZ / "pyproject.toml").read_text(
        encoding="utf-8")
    assert "dashboard.js?v=0.11.263" in HTML


# --- El validador central: todo C1 y los Cf decididos -------------------


@pytest.mark.parametrize("caracter", C1,
                         ids=[f"U+{ord(c):04X}" for c in C1])
def test_validador_rechaza_todo_c1(caracter):
    assert not texto_sano(f"Datos{caracter}")
    with pytest.raises(TextoNoSanoError) as fallo:
        validar_texto_sano_profundo({"hoja_excel": f"Datos{caracter}"})
    assert fallo.value.ruta == "hoja_excel"


@pytest.mark.parametrize("caracter", CF_SUPLANTAN,
                         ids=[f"U+{ord(c):04X}" for c in CF_SUPLANTAN])
def test_validador_rechaza_cf_que_suplantan(caracter):
    # En medio y al principio del campo: el BOM al principio de un
    # valor no es el BOM de un archivo (ese lo quita el
    # decodificador), es un invisible que suplanta igual.
    assert not texto_sano(f"Datos{caracter}x")
    assert not texto_sano(f"{caracter}Datos")
    with pytest.raises(TextoNoSanoError):
        validar_texto_sano_profundo({"nombre": f"Tienda{caracter}"})
    # La ruta enseñable tampoco lleva el carácter: el aviso no se
    # puede leer al revés ni esconder lo que lo tumbó.
    with pytest.raises(TextoNoSanoError) as fallo:
        validar_texto_sano_profundo({f"clave{caracter}": 1})
    assert caracter not in fallo.value.ruta


@pytest.mark.parametrize("valor", [
    {"nombre": "Café, eñe y €"},
    {"nombre": "Familia 👨\u200d👩\u200d👧 y bandera 🏳\u200d🌈"},
    {"nombre": "می\u200cخواهم"},  # ZWNJ que el persa exige
    {"nombre": "שלום مرحبا"},  # RTL sin controles bidi explícitos
    {"nombre": "precio\u200e 10 \u200f€"},  # marcas LRM/RLM
    {"texto": "tabulador\ty saltos\nde línea\r\n"},
    {"texto": "salto\u2028y párrafo\u2029"},
])
def test_validador_deja_pasar_unicode_legitimo(valor):
    assert validar_texto_sano_profundo(valor) is valor


# --- Importación .etlmaster: rechazo entero, atómico y llano -----------


@pytest.mark.parametrize("corromper,ruta", [
    (lambda d: d["fuentes"][0]["detalle"].update(
        opciones_lectura={"hoja_excel": "Datos\u0085"}),
     "fuentes[0].detalle.opciones_lectura.hoja_excel"),
    (lambda d: d["proyecto"].update(nombre="Tienda\u0080"),
     "proyecto.nombre"),
    (lambda d: d["proyecto"].update(nombre="Tienda\u009f"),
     "proyecto.nombre"),
    (lambda d: d["fuentes"][0]["detalle"].update(
        opciones_lectura={"hoja_excel": "Datos\u202e"}),
     "fuentes[0].detalle.opciones_lectura.hoja_excel"),
    (lambda d: d["proyecto"].update(nombre="\ufeffTienda"),
     "proyecto.nombre"),
    (lambda d: d["fuentes"][0].update(nombre="ven\u00adtas.csv"),
     "fuentes[0].nombre"),
    (lambda d: d["fuentes"][0]["cargas"][0]["filas"][0].update(
        fecha="2026\u0085"),
     "fuentes[0].cargas[0].filas[0].fecha"),
    (lambda d: d["fuentes"][0]["cargas"][0]["filas"][0].update(
        fecha="2026\u2066"),
     "fuentes[0].cargas[0].filas[0].fecha"),
], ids=["hoja-c1-nel", "nombre-c1-0080", "nombre-c1-009f",
        "hoja-bidi", "nombre-bom", "fuente-guion-suave",
        "dato-c1", "dato-bidi"])
def test_importar_c1_y_cf_rechazo_llano_y_atomico(servicio, corromper, ruta):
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
    # Atómico y revisar igual de llano, sin crear nada.
    assert servicio.listar_proyectos() == antes
    fuente_despues = servicio.repo.listar_fuentes(pid)[0]
    assert fuente_despues.nombre == fuente_antes.nombre
    assert fuente_despues.detalle == fuente_antes.detalle
    with pytest.raises(ValueError, match="No se ha importado nada"):
        servicio.revisar_importacion(_bytes(datos))
    assert servicio.listar_proyectos() == antes


def test_importar_unicode_legitimo_con_zwj_entra_tal_cual(servicio):
    _pid, datos = _exportado(servicio)
    datos["proyecto"]["nombre"] = "Familia 👨\u200d👩\u200d👧 שלום"
    datos["fuentes"][0]["detalle"]["opciones_lectura"] = {
        "hoja_excel": "Datos 😀"}
    importado = servicio.importar_proyecto(_bytes(datos))
    assert importado["nombre"] == "Familia 👨\u200d👩\u200d👧 שלום"
    fuente = servicio.repo.listar_fuentes(importado["id"])[0]
    assert fuente.detalle["opciones_lectura"]["hoja_excel"] == "Datos 😀"


# --- API: importar 400, cuerpo 422, recarga con salida de elegir -------


def test_api_importar_c1_400_llano_sin_crear(servicio, cliente):
    _pid, datos = _exportado(servicio)
    datos["fuentes"][0]["detalle"]["opciones_lectura"] = {
        "hoja_excel": "Datos\u0085"}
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
    assert len(servicio.listar_proyectos()) == antes


@pytest.mark.parametrize("cuerpo,campo", [
    (rb'{"nombre": "Tienda\u0085"}', "«nombre»"),
    (rb'{"nombre": "Tienda\u202e"}', "«nombre»"),
    (rb'{"nombre": "Tienda", "descripcion": "mal\ufeff"}',
     "«descripcion»"),
], ids=["cuerpo-c1", "cuerpo-bidi", "cuerpo-bom"])
def test_api_cuerpo_json_c1_y_cf_422_llano_sin_crear(
        servicio, cliente, cuerpo, campo):
    antes = len(servicio.listar_proyectos())
    respuesta = cliente.post(
        "/api/proyectos", content=cuerpo,
        headers={"Content-Type": "application/json"})
    assert respuesta.status_code == 422, respuesta.text
    detalle = respuesta.json()["detail"]
    assert campo in detalle
    assert "No se ha guardado nada" in detalle
    assert len(servicio.listar_proyectos()) == antes


@pytest.mark.parametrize("opciones", [
    r'{"hoja_excel": "Datos\u0085"}',
    r'{"hoja_excel": "Datos\u202e"}',
    r'{"hoja_excel": "Datos\u00ad"}',
], ids=["recarga-c1", "recarga-bidi", "recarga-guion-suave"])
def test_api_recarga_c1_y_cf_llano_con_salida_elegir(
        servicio, cliente, opciones):
    # El parcial: con C1 la recarga caía solo por hoja ausente, sin
    # la salida. Ahora es el mismo aviso llano que P-2.
    pid = servicio.crear_proyecto("Tienda")["id"]
    fuente = servicio.subir_fuente(
        pid, "ventas.csv", CSV3, {"separador_csv": ";"})
    detalle_antes = dict(servicio.repo.obtener_fuente(fuente["id"]).detalle)
    respuesta = cliente.post(
        f"/api/proyectos/{pid}/fuentes/{fuente['id']}/recargar",
        files={"archivo": ("ventas.csv", CSV3, "text/csv")},
        data={"opciones": opciones})
    assert respuesta.status_code == 400, respuesta.text
    detalle = respuesta.json()["detail"]
    assert "hoja_excel" in detalle
    assert "Elige de nuevo" in detalle
    assert "No se ha subido nada" in detalle
    assert servicio.repo.obtener_fuente(fuente["id"]).detalle == detalle_antes


# --- Datos JSON/YAML/JSONL: la misma raíz, el mismo rechazo ------------


@pytest.mark.parametrize("nombre,contenido", [
    ("x.json", rb'[{"a": "x\u0085y"}]'),
    ("x.json", rb'[{"a\u009f": "x"}]'),
    ("x.json", rb'[{"a": "x\u202ey"}]'),
    ("x.json", rb'[{"a": "x\ufeffy"}]'),
    ("x.jsonl", rb'{"a": "x\u0085y"}' + b"\n"),
    ("x.jsonl", rb'{"a": "x\u00ady"}' + b"\n"),
    ("x.yaml", b'- a: "x\\u0085y"\n'),
    ("x.yaml", b'- a: "x\\u202ey"\n'),
], ids=["json-c1-valor", "json-c1-clave", "json-bidi", "json-bom",
        "jsonl-c1", "jsonl-guion-suave", "yaml-c1", "yaml-bidi"])
def test_datos_c1_y_cf_rechazo_llano(nombre, contenido):
    with pytest.raises(ValueError) as fallo:
        leer_archivo_con_avisos(nombre, contenido)
    assert "caracteres que no se pueden guardar" in str(fallo.value)


def test_datos_unicode_legitimo_con_zwj_zwnj_entra():
    columnas, filas, _avisos = leer_archivo_con_avisos(
        "x.json",
        '[{"a": "👨\u200d👩\u200d👧 می\u200cخواهم שלום"}]'.encode())
    assert columnas == ["a"]
    assert filas == [{"a": "👨\u200d👩\u200d👧 می\u200cخواهم שלום"}]
