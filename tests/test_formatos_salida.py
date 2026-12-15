"""Pruebas de salida: ida y vuelta de los seis formatos de descarga.

CSV, JSON y XLSX ya existían; ODS, XML y TSV son los nuevos. En todos, los
valores salen tal como están en la salida, sin limpiar nada: un importe
guardado como texto «20.00» sale «20.00», los booleanos como «sí»/«no»
(``true``/``false`` en JSON) y None vacío (``null`` en JSON).
"""

import csv
import io
import json
import xml.etree.ElementTree as ET

import pytest

from odf.opendocument import load
from odf.table import Table, TableCell, TableRow
from odf.text import P

from etlmaster.formatos import (
    escribir_csv,
    escribir_json,
    escribir_ods,
    escribir_tsv,
    escribir_xlsx,
    escribir_xml,
    leer_archivo,
)
from etlmaster.tipos import Tabla
from fabricas import hacer_tabla

COLUMNAS = [
    "cliente",
    "importe texto",
    "importe número",
    "pagado",
    "notas & <varias>",
    "fecha",
]


def _tabla_de_prueba() -> Tabla:
    """Tabla con acentos, especiales, «20.00» texto, None y booleanos."""
    return hacer_tabla(
        [
            ("cliente", "texto"),
            ("importe texto", "numero"),
            ("importe número", "numero"),
            ("pagado", "si_no"),
            ("notas & <varias>", "texto"),
            ("fecha", "fecha"),
        ],
        [
            {
                "cliente": 'Lucía Fernández & <Hijos> "S.A."',
                "importe texto": "20.00",
                "importe número": 120.5,
                "pagado": True,
                "notas & <varias>": "con\ttabulador",
                "fecha": "2026-01-05",
            },
            {
                "cliente": "Marcos",
                "importe texto": "45,99",
                "importe número": 85,
                "pagado": False,
                "notas & <varias>": None,
                "fecha": "32/13/2026",
            },
            {
                "cliente": None,
                "importe texto": None,
                "importe número": None,
                "pagado": None,
                "notas & <varias>": "",
                "fecha": None,
            },
        ],
    )


def _leer_ods(datos: bytes) -> tuple[str, list[list[tuple[str | None, str | None, str | None]]]]:
    """Lee un ODS con odfpy: (nombre de hoja, filas de (tipo, valor, texto))."""
    documento = load(io.BytesIO(datos))
    hoja = documento.spreadsheet.getElementsByType(Table)[0]
    filas = []
    for fila in hoja.getElementsByType(TableRow):
        celdas = []
        for celda in fila.getElementsByType(TableCell):
            parrafos = celda.getElementsByType(P)
            texto = str(parrafos[0]) if parrafos else None
            celdas.append((celda.getAttribute("valuetype"), celda.getAttribute("value"), texto))
        filas.append(celdas)
    return hoja.getAttribute("name"), filas


def _leer_xml(datos: bytes) -> list[list[tuple[str, str | None]]]:
    """Lee el XML con ElementTree: filas de (nombre de columna, texto)."""
    raiz = ET.fromstring(datos)
    assert raiz.tag == "tabla"
    return [[(celda.get("nombre"), celda.text) for celda in fila] for fila in raiz.findall("fila")]


def _leer_tsv(datos: bytes) -> list[list[str]]:
    """Lee el TSV con el módulo csv y tabulador como separador."""
    lector = csv.reader(io.StringIO(datos.decode("utf-8"), newline=""), delimiter="\t")
    return list(lector)


def test_escribir_ods_ida_y_vuelta_valores_fieles() -> None:
    nombre_hoja, filas = _leer_ods(escribir_ods(_tabla_de_prueba()))

    assert nombre_hoja == "Datos"
    assert [celda[2] for celda in filas[0]] == COLUMNAS
    # Texto tal cual: «20.00» sigue siendo texto, con sus ceros.
    assert filas[1][0] == ("string", None, 'Lucía Fernández & <Hijos> "S.A."')
    assert filas[1][1] == ("string", None, "20.00")
    # Número como número, booleano «sí», tabulador y fecha tal cual.
    assert filas[1][2][0] == "float"
    assert float(filas[1][2][1]) == 120.5
    assert filas[1][3] == ("string", None, "sí")
    assert filas[1][4] == ("string", None, "con\ttabulador")
    assert filas[1][5] == ("date", None, "2026-01-05")  # fecha real (0.11.26)
    # «45,99» en columna número sale como celda operable (0.11.32).
    assert filas[2][1][0] == "float"
    assert float(filas[2][1][1]) == 45.99
    assert filas[2][2][0] == "float"
    assert float(filas[2][2][1]) == 85
    assert filas[2][3] == ("string", None, "no")
    assert filas[2][4] == (None, None, None)  # None: celda vacía
    assert filas[2][5] == ("string", None, "32/13/2026")  # fecha mala, tal cual
    assert filas[3] == [(None, None, None)] * 4 + [("string", None, "")] + [(None, None, None)]


def test_escribir_xml_ida_y_vuelta_nombres_exactos_y_escape() -> None:
    datos = escribir_xml(_tabla_de_prueba())

    assert datos.startswith(b"<?xml version='1.0' encoding='utf-8'?>")
    # &, < y las comillas del atributo salen escapados, no rompen el XML.
    assert b"&amp;" in datos
    assert b"&lt;Hijos&gt;" in datos
    assert b"notas &amp; &lt;varias&gt;" in datos

    filas = _leer_xml(datos)
    # Nombres exactos, con espacio y acento, en el atributo nombre.
    assert [nombre for nombre, _texto in filas[0]] == COLUMNAS
    assert filas[0] == [
        ("cliente", 'Lucía Fernández & <Hijos> "S.A."'),
        ("importe texto", "20.00"),
        ("importe número", "120.5"),
        ("pagado", "sí"),
        ("notas & <varias>", "con\ttabulador"),
        ("fecha", "2026-01-05"),
    ]
    assert filas[1][1] == ("importe texto", "45,99")
    assert filas[1][2] == ("importe número", "85")
    assert filas[1][3] == ("pagado", "no")
    assert filas[1][4] == ("notas & <varias>", None)  # None: celda vacía
    assert filas[1][5] == ("fecha", "32/13/2026")
    assert [texto for _nombre, texto in filas[2]] == [None] * 6


def test_escribir_tsv_ida_y_vuelta_y_tabulador_entrecomillado() -> None:
    datos = escribir_tsv(_tabla_de_prueba())

    assert not datos.startswith(b"\xef\xbb\xbf")  # UTF-8 sin BOM
    # El tabulador dentro de un valor va entrecomillado, no parte la fila.
    assert b'"con\ttabulador"' in datos

    filas = _leer_tsv(datos)
    assert filas[0] == COLUMNAS
    assert filas[1] == [
        'Lucía Fernández & <Hijos> "S.A."',
        "20.00",
        "120.5",
        "sí",
        "con\ttabulador",
        "2026-01-05",
    ]
    assert filas[2] == ["Marcos", "45,99", "85", "no", "", "32/13/2026"]
    assert filas[3] == ["", "", "", "", "", ""]


def test_importe_texto_20_00_se_conserva_salvo_csv_espanol() -> None:
    tabla = _tabla_de_prueba()

    _columnas, filas_csv = leer_archivo("salida.csv", escribir_csv(tabla))
    assert filas_csv[0]["importe texto"] == "20,00"  # CSV español

    datos_json = json.loads(escribir_json(tabla).decode("utf-8"))
    assert datos_json[0]["importe texto"] == "20.00"

    _columnas, filas_xlsx = leer_archivo("salida.xlsx", escribir_xlsx(tabla))
    assert filas_xlsx[0]["importe texto"] == "20.00"

    _hoja, filas_ods = _leer_ods(escribir_ods(tabla))
    assert filas_ods[1][1] == ("string", None, "20.00")

    assert _leer_xml(escribir_xml(tabla))[0][1] == ("importe texto", "20.00")
    assert _leer_tsv(escribir_tsv(tabla))[1][1] == "20.00"


def test_numero_20_0_sale_como_numero_sin_ceros_que_conservar() -> None:
    """Comportamiento documentado: si ya es número, no hay «20.00» que guardar.

    El texto «20.00» se conserva como texto salvo en el CSV español,
    donde sale «20,00» (test anterior); el número 20.0 sale como número
    (20.0 en JSON, celda numérica en XLSX/ODS, «20,0» en CSV y «20.0»
    en TSV/XML).
    """
    tabla = hacer_tabla(
        [("importe texto", "numero"), ("importe número", "numero")],
        [{"importe texto": "20.00", "importe número": 20.0}],
    )

    datos_json = json.loads(escribir_json(tabla).decode("utf-8"))
    assert datos_json[0]["importe texto"] == "20.00"
    assert datos_json[0]["importe número"] == 20.0
    assert isinstance(datos_json[0]["importe número"], float)

    _columnas, filas_xlsx = leer_archivo("salida.xlsx", escribir_xlsx(tabla))
    assert filas_xlsx[0]["importe texto"] == "20.00"
    assert filas_xlsx[0]["importe número"] == 20
    assert not isinstance(filas_xlsx[0]["importe número"], str)

    _hoja, filas_ods = _leer_ods(escribir_ods(tabla))
    assert filas_ods[1][0] == ("string", None, "20.00")
    assert filas_ods[1][1][0] == "float"
    assert float(filas_ods[1][1][1]) == 20.0

    _columnas, filas_csv = leer_archivo("salida.csv", escribir_csv(tabla))
    assert filas_csv[0] == {"importe texto": "20,00", "importe número": "20,0"}
    assert _leer_tsv(escribir_tsv(tabla))[1] == ["20.00", "20.0"]
    assert _leer_xml(escribir_xml(tabla))[0] == [
        ("importe texto", "20.00"),
        ("importe número", "20.0"),
    ]


def test_tabla_sin_filas_solo_cabecera_en_los_seis_formatos() -> None:
    tabla = hacer_tabla([("cliente", "texto"), ("importe", "numero")], [])

    _columnas, filas_csv = leer_archivo("salida.csv", escribir_csv(tabla))
    assert filas_csv == []
    # 0.11.17: JSON/XML sin filas perderían las columnas; se rechaza
    # en llano en vez de salir [] vacío imposible de releer.
    with pytest.raises(ValueError, match="sin filas"):
        escribir_json(tabla)
    columnas_xlsx, filas_xlsx = leer_archivo("salida.xlsx", escribir_xlsx(tabla))
    assert columnas_xlsx == ["cliente", "importe"]
    assert filas_xlsx == []

    nombre_hoja, filas_ods = _leer_ods(escribir_ods(tabla))
    assert nombre_hoja == "Datos"
    assert filas_ods == [[("string", None, "cliente"), ("string", None, "importe")]]

    with pytest.raises(ValueError, match="sin filas"):
        escribir_xml(tabla)
    assert _leer_tsv(escribir_tsv(tabla)) == [["cliente", "importe"]]


def test_tabla_vacia_sin_columnas_no_rompe_ods_xml_ni_tsv() -> None:
    tabla = Tabla()

    nombre_hoja, filas_ods = _leer_ods(escribir_ods(tabla))
    assert nombre_hoja == "Datos"
    assert filas_ods == [[]]  # solo la fila de cabecera, sin celdas
    with pytest.raises(ValueError, match="sin filas"):
        escribir_xml(tabla)
    assert _leer_tsv(escribir_tsv(tabla)) == [[]]
