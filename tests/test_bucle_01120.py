"""0.11.26: elección de hoja, sep= de Excel, YAML sexagesimal, tfoot
HTML, XML de un registro y fechas reales en XLSX/ODS."""

import io

import pytest
from openpyxl import Workbook, load_workbook

from etlmaster import __version__
from etlmaster.formatos import (
    EleccionNecesariaError,
    escribir_ods,
    escribir_xlsx,
    leer_archivo_con_avisos,
)
from etlmaster.tipos import Columna, Tabla


def test_version() -> None:
    assert __version__ == "0.11.113"


def test_xlsx_varias_hojas_pide_elegir_y_carga_la_elegida() -> None:
    libro = Workbook()
    libro.active.title = "Portada"
    libro.active.append(["Informe 2026"])
    datos = libro.create_sheet("Datos")
    datos.append(["ciudad", "venta"])
    datos.append(["Sevilla", 10])
    destino = io.BytesIO()
    libro.save(destino)
    with pytest.raises(EleccionNecesariaError) as error:
        leer_archivo_con_avisos("a.xlsx", destino.getvalue())
    assert error.value.eleccion["tipo"] == "hoja"
    assert error.value.eleccion["opciones"] == ["Portada", "Datos"]
    columnas, filas, avisos = leer_archivo_con_avisos(
        "a.xlsx", destino.getvalue(), {"hoja_excel": "Datos"}
    )
    assert columnas == ["ciudad", "venta"]
    assert filas == [{"ciudad": "Sevilla", "venta": 10}]
    assert any("Datos" in aviso for aviso in avisos)


def test_csv_sep_de_excel() -> None:
    columnas, filas, avisos = leer_archivo_con_avisos("a.csv", b"sep=;\nnombre;importe\nAna;10\n")
    assert columnas == ["nombre", "importe"]
    assert filas == [{"nombre": "Ana", "importe": "10"}]
    assert any("sep=" in aviso for aviso in avisos)


def test_yaml_hora_sexagesimal_e_inf_avisados() -> None:
    _c, filas, avisos = leer_archivo_con_avisos("a.yaml", b"- hora: 7:30\n")
    assert filas == [{"hora": 450}]
    assert any("450" in aviso for aviso in avisos)
    _c, _f, avisos = leer_archivo_con_avisos("a.yaml", b"- a: .inf\n")
    assert avisos


def test_html_tfoot_no_es_dato_y_avisa() -> None:
    html = (
        b"<table><thead><tr><th>ciudad</th><th>venta</th></tr></thead>"
        b"<tbody><tr><td>Sevilla</td><td>1</td></tr>"
        b"<tr><td>Cadiz</td><td>2</td></tr></tbody>"
        b"<tfoot><tr><td>Total</td><td>3</td></tr></tfoot></table>"
    )
    _columnas, filas, avisos = leer_archivo_con_avisos("a.html", html)
    assert len(filas) == 2
    assert any("pie" in aviso for aviso in avisos)


def test_xml_un_registro_envuelto_es_tabla() -> None:
    columnas, filas, _avisos = leer_archivo_con_avisos(
        "a.xml", b"<datos><fila><nombre>Ana</nombre><edad>30</edad></fila></datos>"
    )
    assert columnas == ["nombre", "edad"]
    assert filas == [{"nombre": "Ana", "edad": "30"}]


def test_fechas_reales_xlsx_y_ods() -> None:
    tabla = Tabla(
        [
            Columna("fecha", "fecha"),
            Columna("fh", "fecha_hora"),
            Columna("hora", "hora"),
        ],
        [{"fecha": "2026-01-02", "fh": "2026-01-02T09:30:00", "hora": "07:30"}],
    )
    hoja = load_workbook(io.BytesIO(escribir_xlsx(tabla))).active
    assert [celda.data_type for celda in hoja[2]] == ["d", "d", "d"]
    ods = escribir_ods(tabla)
    import zipfile

    with zipfile.ZipFile(io.BytesIO(ods)) as paquete:
        contenido = paquete.read("content.xml").decode()
    assert 'office:date-value="2026-01-02"' in contenido
    assert 'office:date-value="2026-01-02T09:30:00"' in contenido
    assert 'office:time-value="PT7H30M00S"' in contenido
    # Ida y vuelta ODS: fecha y hora vuelven como fecha y hora.
    _c, filas, _a = leer_archivo_con_avisos("a.ods", ods)
    assert filas[0]["fecha"] == "2026-01-02"
    assert filas[0]["hora"] == "7:30"
