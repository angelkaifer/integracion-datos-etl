"""0.11.15: tabla sin filas no pierde columnas en silencio al descargar,
HTML conserva espacios extremos, cuerpos JSON de la API sin claves
duplicadas y «excel» encuentra en el catálogo."""

import pytest
from fastapi.testclient import TestClient

from etlmaster import __version__
from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.catalogo_fase2 import buscar_catalogo
from etlmaster.formatos import (
    escribir_html,
    escribir_json,
    escribir_jsonl,
    escribir_xml,
    escribir_yaml,
    leer_archivo_con_avisos,
)
from etlmaster.persistencia import crear_repositorio
from etlmaster.tipos import Columna, Tabla

VACIA = Tabla([Columna("nombre", "texto"), Columna("importe", "numero")], [])


@pytest.mark.parametrize(
    "escribir,formato",
    [
        (escribir_json, "JSON"),
        (escribir_jsonl, "JSONL"),
        (escribir_yaml, "YAML"),
        (escribir_xml, "XML"),
    ],
)
def test_sin_filas_no_pierde_columnas_en_silencio(escribir, formato):
    with pytest.raises(ValueError, match="sin filas") as fallo:
        escribir(VACIA)
    assert formato in str(fallo.value)
    assert "CSV" in str(fallo.value)


def test_html_conserva_espacios_extremos_ida_y_vuelta():
    tabla = Tabla([Columna("nombre", "texto")], [{"nombre": "  Ana  "}])
    columnas, filas, avisos = leer_archivo_con_avisos("x.html", escribir_html(tabla))
    assert columnas == ["nombre"]
    assert filas == [{"nombre": "  Ana  "}]
    assert not any("recortado" in aviso for aviso in avisos)


def test_html_externo_sin_pre_wrap_sigue_avisando_recorte():
    contenido = b"<table><tr><th>nombre</th></tr><tr><td>  Ana  </td></tr></table>"
    _columnas, filas, avisos = leer_archivo_con_avisos("x.html", contenido)
    assert filas == [{"nombre": "Ana"}]
    assert any("recortado" in aviso for aviso in avisos)


def test_api_cuerpo_json_clave_duplicada_se_rechaza(tmp_path):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/s.db")
    cliente = TestClient(crear_app(Servicio(repo)), raise_server_exceptions=False)
    respuesta = cliente.post(
        "/api/proyectos",
        content=b'{"nombre": "Primero", "nombre": "Segundo"}',
        headers={"content-type": "application/json"},
    )
    assert respuesta.status_code == 422
    assert "repetida" in respuesta.text
    assert cliente.get("/api/proyectos").json() == []


def test_api_cuerpo_json_limpio_sigue_funcionando(tmp_path):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/s.db")
    cliente = TestClient(crear_app(Servicio(repo)), raise_server_exceptions=False)
    respuesta = cliente.post("/api/proyectos", json={"nombre": "Limpio"})
    assert respuesta.status_code in (200, 201)


@pytest.mark.parametrize("texto", ["excel", "hoja de cálculo", "archivo excel"])
def test_catalogo_excel_encuentra_general(texto):
    resultados = buscar_catalogo(texto)
    assert resultados
    # Desde 0.11.42 «Limpiar un Excel» es la general de Excel.
    assert resultados[0]["plantilla_id"] == "gen-limpiar-excel"


def test_version_01115():
    assert __version__ == "0.11.105"
