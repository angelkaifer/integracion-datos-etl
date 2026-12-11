"""Pruebas de formatos: llegada en bruto y escritura CSV/JSON/XLSX."""

import io
import json
from datetime import date, datetime

import pytest
from openpyxl import Workbook

from etlmaster.dominio import Columna, Tabla
from etlmaster.formatos import escribir_csv, escribir_json, escribir_xlsx, leer_archivo


def test_leer_csv_en_bruto_conserva_valores_malos_y_espacios() -> None:
    contenido = (
        "cliente,email,fecha_compra,importe,notas\n"
        " Lucía Fernández ,lucia@example.com,2026-01-05,120.50,primera compra\n"
        "Elena Sanz,juan@email,32/13/2026,NO ES UN NÚMERO,fecha imposible\n"
        'Marcos  Ruiz,marcos@example.com,05/02/2026,"45,99","  con espacios  "\n'
    ).encode()

    columnas, filas = leer_archivo("ventas.csv", contenido)

    assert columnas == ["cliente", "email", "fecha_compra", "importe", "notas"]
    # El espacio tras la coma es formato; el resto llega tal cual.
    assert filas[0]["cliente"] == " Lucía Fernández "
    assert filas[0]["email"] == "lucia@example.com"
    assert filas[1]["email"] == "juan@email"
    assert filas[1]["fecha_compra"] == "32/13/2026"
    assert filas[1]["importe"] == "NO ES UN NÚMERO"
    assert filas[2]["cliente"] == "Marcos  Ruiz"
    assert filas[2]["importe"] == "45,99"
    assert filas[2]["notas"] == "  con espacios  "


def test_leer_csv_fila_corta_rellena_none_y_fila_vacia_se_conserva() -> None:
    contenido = b"nombre,email,importe\nAna,ana@example.com\n,,\nLuis,luis@example.com,10\n"

    _columnas, filas = leer_archivo("clientes.csv", contenido)

    assert filas[0] == {"nombre": "Ana", "email": "ana@example.com", "importe": None}
    assert filas[1] == {"nombre": "", "email": "", "importe": ""}
    assert filas[2]["importe"] == "10"


def test_leer_csv_con_mas_campos_que_la_cabecera_es_error_de_fuente() -> None:
    with pytest.raises(ValueError, match="No se ha podido leer el archivo"):
        leer_archivo("malo.csv", b"nombre,email\nAna,ana@example.com,sobra\n")


def test_leer_csv_cabeceras_vacias_y_duplicadas_se_renombran() -> None:
    columnas, filas = leer_archivo("raro.csv", b"nombre,,nombre\nAna,x,otra\n")

    assert columnas == ["nombre", "columna 2", "nombre (2)"]
    assert filas == [{"nombre": "Ana", "columna 2": "x", "nombre (2)": "otra"}]


def test_leer_json_en_bruto_union_de_claves_y_valores_tal_cual() -> None:
    contenido = json.dumps(
        [
            {"cliente": "Ana", "importe": 85, "pagado": True},
            {"cliente": "Luis", "importe": "45,99", "email": "juan@email"},
            {"cliente": "Elena", "importe": None, "fecha": "32/13/2026"},
        ]
    ).encode()

    columnas, filas = leer_archivo("pedidos.json", contenido)

    assert columnas == ["cliente", "importe", "pagado", "email", "fecha"]
    assert filas[0] == {
        "cliente": "Ana",
        "importe": 85,
        "pagado": True,
        "email": None,
        "fecha": None,
    }
    assert filas[1]["importe"] == "45,99"
    assert filas[1]["email"] == "juan@email"
    assert filas[2]["importe"] is None
    assert filas[2]["fecha"] == "32/13/2026"


def _xlsx_de_prueba() -> bytes:
    libro = Workbook()
    hoja = libro.active
    hoja.append(["cliente", "fecha", "importe", "pagado", "notas"])
    hoja.append([" Lucía ", date(2026, 1, 5), 120.5, True, "NO ES UN NÚMERO"])
    hoja.append(["Elena", datetime(2026, 2, 3, 10, 30), "45,99", False, None])
    destino = io.BytesIO()
    libro.save(destino)
    return destino.getvalue()


def test_leer_xlsx_en_bruto_fechas_iso_y_valores_tal_cual() -> None:
    columnas, filas = leer_archivo("ventas.xlsx", _xlsx_de_prueba())

    assert columnas == ["cliente", "fecha", "importe", "pagado", "notas"]
    assert filas[0]["cliente"] == " Lucía "
    assert filas[0]["fecha"] == "2026-01-05"
    assert filas[0]["importe"] == 120.5
    assert filas[0]["pagado"] is True
    assert filas[0]["notas"] == "NO ES UN NÚMERO"
    assert filas[1]["fecha"] == "2026-02-03T10:30:00"
    assert filas[1]["importe"] == "45,99"
    assert filas[1]["pagado"] is False
    assert filas[1]["notas"] is None


@pytest.mark.parametrize(
    ("nombre", "contenido"),
    [
        ("roto.xlsx", b"esto no es un excel"),
        ("roto.json", b"{sin cerrar"),
        ("roto.json", b'{"no": "es una lista"}'),
        ("roto.json", b"[1, 2, 3]"),
        ("vacio.csv", b""),
        ("datos.txt", b"nombre\nAna\n"),
        ("sin-extension", b"nombre\nAna\n"),
    ],
)
def test_archivo_corrupto_o_no_admitido_es_value_error_llano(nombre: str, contenido: bytes) -> None:
    with pytest.raises(ValueError, match="No se ha podido leer el archivo"):
        leer_archivo(nombre, contenido)


def _tabla_de_prueba() -> Tabla:
    return Tabla(
        columnas=(
            Columna(nombre="cliente", tipo="texto"),
            Columna(nombre="importe", tipo="numero"),
            Columna(nombre="pagado", tipo="si_no"),
            Columna(nombre="notas", tipo="texto"),
        ),
        filas=(
            {"cliente": "Lucía", "importe": 120.5, "pagado": True, "notas": None},
            {"cliente": "Marcos", "importe": 85, "pagado": False, "notas": "sin prisa"},
        ),
    )


def test_escribir_csv_con_bom_y_releer() -> None:
    datos = escribir_csv(_tabla_de_prueba())

    assert datos.startswith(b"\xef\xbb\xbf")  # BOM para que Excel lea bien los acentos
    columnas, filas = leer_archivo("salida.csv", datos)
    assert columnas == ["cliente", "importe", "pagado", "notas"]
    assert filas[0] == {
        "cliente": "Lucía",
        "importe": "120,5",  # CSV español: coma decimal
        "pagado": "sí",
        "notas": "",
    }
    assert filas[1]["pagado"] == "no"
    assert filas[1]["importe"] == "85"


def test_escribir_json_y_releer_valores_tal_cual() -> None:
    datos = escribir_json(_tabla_de_prueba())

    assert json.loads(datos.decode("utf-8"))[0]["notas"] is None
    _columnas, filas = leer_archivo("salida.json", datos)
    assert filas[0]["importe"] == 120.5
    assert filas[0]["pagado"] is True
    assert filas[1]["importe"] == 85
    assert filas[1]["pagado"] is False


def test_escribir_xlsx_y_releer() -> None:
    datos = escribir_xlsx(_tabla_de_prueba())

    columnas, filas = leer_archivo("salida.xlsx", datos)
    assert columnas == ["cliente", "importe", "pagado", "notas"]
    assert filas[0]["cliente"] == "Lucía"
    assert filas[0]["importe"] == 120.5
    assert filas[0]["pagado"] == "sí"
    assert filas[0]["notas"] is None
    assert filas[1]["importe"] == 85
    assert filas[1]["pagado"] == "no"
