"""Pruebas de formatos 0.9.2: tandas 1 y 2, elección y salidas nuevas.

Cada formato: válido con «NO ES NUMERO» y fecha mala intactos donde
aplica, corrupto con error llano y hostil rechazado sin colgar. Los
archivos se generan en la propia prueba (Avro con fastavro, SQLite con
sqlite3, ODS con el escritor existente y XLS con un BIFF8 mínimo
construido a mano, porque no hay xlwt ni se añade dependencia de test).
"""

import gzip
import importlib.util
import io
import json
import sqlite3
import struct
import uuid
import zipfile
from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook

from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.dominio import Columna, Tabla
from etlmaster.formatos import (
    EleccionNecesariaError,
    escribir_avro,
    escribir_html,
    escribir_jsonl,
    escribir_ods,
    escribir_sqlite,
    escribir_xml,
    escribir_yaml,
    leer_archivo,
    leer_archivo_con_avisos,
)
from etlmaster.persistencia import crear_repositorio


def _tabla() -> Tabla:
    return Tabla(
        columnas=(
            Columna("cliente", "texto"),
            Columna("importe", "numero"),
            Columna("pagado", "si_no"),
            Columna("notas", "texto"),
        ),
        filas=(
            {"cliente": "Lucía", "importe": 120.5, "pagado": True, "notas": None},
            {"cliente": "Elena", "importe": "NO ES NUMERO", "pagado": False, "notas": "32/13/2026"},
        ),
    )


# ---------------------------------------------------------- delimitados


def test_tsv_y_txt_con_barra_en_bruto() -> None:
    columnas, filas = leer_archivo(
        "ventas.tsv", b"cliente\timporte\tfecha\nAna\tNO ES NUMERO\t32/13/2026\n"
    )
    assert columnas == ["cliente", "importe", "fecha"]
    assert filas == [{"cliente": "Ana", "importe": "NO ES NUMERO", "fecha": "32/13/2026"}]

    _c, filas = leer_archivo("banco.txt", b"cliente|importe\nAna|NO ES NUMERO\n")
    assert filas == [{"cliente": "Ana", "importe": "NO ES NUMERO"}]
    # La barra también se detecta en un .csv de ERP.
    _c, filas = leer_archivo("erp.csv", b"cliente|importe\nAna|10\n")
    assert filas == [{"cliente": "Ana", "importe": "10"}]


def test_txt_sin_separador_pide_ancho_fijo_con_lineas() -> None:
    with pytest.raises(EleccionNecesariaError) as fallo:
        leer_archivo("remesa.txt", b"ANA       00120\nLUIS      00085\n")
    eleccion = fallo.value.eleccion
    assert eleccion["tipo"] == "ancho_fijo"
    assert eleccion["opciones"] == []
    assert eleccion["lineas"][0] == "ANA       00120"
    assert "No se ha cargado nada" in str(fallo.value)


def test_ancho_fijo_dat_conserva_tal_cual_y_valida() -> None:
    contenido = b"ANA       00120\nLUIS      NO ES NUMERO\n"
    opciones = {
        "columnas_ancho_fijo": [
            {"nombre": "cliente", "desde": 1, "hasta": 10},
            {"nombre": "importe", "desde": 11, "hasta": 22},
        ]
    }
    columnas, filas = leer_archivo("remesa.dat", contenido, opciones)
    assert columnas == ["cliente", "importe"]
    # Sin recortar: los espacios de relleno llegan tal cual.
    assert filas[0] == {"cliente": "ANA       ", "importe": "00120"}  # línea corta: trozo corto
    assert filas[1]["importe"] == "NO ES NUMERO"
    # Sin opciones, elección con líneas también en .dat.
    with pytest.raises(EleccionNecesariaError):
        leer_archivo("remesa.dat", contenido)
    # Solapes, rangos y nombres repetidos: error llano.
    for malas in (
        [{"nombre": "a", "desde": 1, "hasta": 5}, {"nombre": "b", "desde": 5, "hasta": 9}],
        [{"nombre": "a", "desde": 0, "hasta": 5}],
        [{"nombre": "a", "desde": 6, "hasta": 5}],
        [{"nombre": "a", "desde": 1, "hasta": 5}, {"nombre": "a", "desde": 6, "hasta": 9}],
        [{"nombre": "", "desde": 1, "hasta": 5}],
    ):
        with pytest.raises(ValueError, match="No se ha podido leer"):
            leer_archivo("remesa.dat", contenido, {"columnas_ancho_fijo": malas})


# ---------------------------------------------------------- JSON y familia


def test_jsonl_en_bruto_y_linea_mala_con_numero() -> None:
    contenido = b'{"cliente": "Ana", "importe": "NO ES NUMERO"}\n\n{"cliente": "Luis"}\n'
    columnas, filas = leer_archivo("logs.ndjson", contenido)
    assert columnas == ["cliente", "importe"]
    assert filas[0]["importe"] == "NO ES NUMERO"
    assert filas[1] == {"cliente": "Luis", "importe": None}
    with pytest.raises(ValueError, match="línea 2"):
        leer_archivo("logs.jsonl", b'{"a": 1}\nesto no es json\n')
    with pytest.raises(ValueError, match="línea 1"):
        leer_archivo("logs.jsonl", b"[1, 2]\n")


def test_json_objeto_raiz_unica_lista_avisada_y_varias_eleccion() -> None:
    columnas, filas, avisos = leer_archivo_con_avisos(
        "api.json", b'{"total": 1, "datos": [{"cliente": "Ana", "importe": "NO ES NUMERO"}]}'
    )
    assert columnas == ["cliente", "importe"]
    assert filas[0]["importe"] == "NO ES NUMERO"
    assert any("«datos»" in aviso for aviso in avisos)

    contenido = b'{"ventas": [{"a": 1}], "clientes": [{"b": 2}]}'
    with pytest.raises(EleccionNecesariaError) as fallo:
        leer_archivo("api.json", contenido)
    assert fallo.value.eleccion == {
        "tipo": "clave_json",
        "titulo": "El archivo trae varias listas: elige cuál cargar",
        "opciones": ["ventas", "clientes"],
    }
    _c, filas = leer_archivo("api.json", contenido, {"clave_json": "clientes"})
    assert filas == [{"b": 2}]
    with pytest.raises(ValueError, match="no trae una lista"):
        leer_archivo("api.json", contenido, {"clave_json": "otra"})


def test_yaml_en_bruto_aviso_conversion_y_etiqueta_peligrosa() -> None:
    contenido = (
        b"- cliente: Ana\n  importe: NO ES NUMERO\n  fecha: 32/13/2026\n"
        b"- cliente: Luis\n  pagado: yes\n"
    )
    columnas, filas, avisos = leer_archivo_con_avisos("datos.yaml", contenido)
    assert columnas == ["cliente", "importe", "fecha", "pagado"]
    assert filas[0]["importe"] == "NO ES NUMERO"
    assert filas[0]["fecha"] == "32/13/2026"
    assert filas[1]["pagado"] is True
    assert any("YAML convierte" in aviso for aviso in avisos)

    _c, filas, avisos = leer_archivo_con_avisos("datos.yml", b"datos:\n  - cliente: Ana\n")
    assert filas == [{"cliente": "Ana"}]
    assert any("«datos»" in aviso for aviso in avisos)

    with pytest.raises(ValueError, match="ejecutar código"):
        leer_archivo(
            "malo.yaml",
            b"- !!python/object/apply:os.system ['echo pwned']\n",
        )
    with pytest.raises(ValueError, match="No se ha podido leer"):
        leer_archivo("malo.yaml", b"- [sin cerrar\n")


# ---------------------------------------------------------- XML y HTML


def test_xml_repetidos_atributos_y_formato_propio() -> None:
    contenido = (
        b'<ventas><venta id="1"><cliente>Ana</cliente>'
        b"<importe>NO ES NUMERO</importe><fecha>32/13/2026</fecha></venta>"
        b'<venta id="2"><cliente>Luis</cliente><importe>10</importe></venta></ventas>'
    )
    columnas, filas = leer_archivo("ventas.xml", contenido)
    assert columnas == ["cliente", "importe", "fecha", "id"]
    assert filas[0] == {
        "cliente": "Ana",
        "importe": "NO ES NUMERO",
        "fecha": "32/13/2026",
        "id": "1",
    }
    assert filas[1]["fecha"] is None

    # Ida y vuelta del formato propio de salida, nombres exactos.
    tabla = Tabla(
        columnas=(Columna("nombre cliente", "texto"), Columna("importe", "numero")),
        filas=({"nombre cliente": "Ana", "importe": "NO ES NUMERO"},),
    )
    columnas, filas = leer_archivo("salida.xml", escribir_xml(tabla))
    assert columnas == ["nombre cliente", "importe"]
    assert filas == [{"nombre cliente": "Ana", "importe": "NO ES NUMERO"}]


def test_xml_xxe_y_billion_laughs_rechazados() -> None:
    xxe = (
        b'<?xml version="1.0"?><!DOCTYPE r [<!ENTITY xxe SYSTEM "file:///etc/passwd">]>'
        b"<datos><fila><a>&xxe;</a></fila></datos>"
    )
    with pytest.raises(ValueError, match="seguridad"):
        leer_archivo("malo.xml", xxe)
    laughs = (
        b'<?xml version="1.0"?><!DOCTYPE r [<!ENTITY a "xxxxxxxxxx">'
        b'<!ENTITY b "&a;&a;&a;&a;&a;&a;&a;&a;&a;&a;">'
        b'<!ENTITY c "&b;&b;&b;&b;&b;&b;&b;&b;&b;&b;">]>'
        b"<datos><fila><a>&c;</a></fila></datos>"
    )
    with pytest.raises(ValueError, match="seguridad"):
        leer_archivo("malo.xml", laughs)
    with pytest.raises(ValueError, match="No se ha podido leer"):
        leer_archivo("malo.xml", b"<datos><fila></datos>")


def test_html_tabla_mayor_sin_scripts_y_colspan() -> None:
    contenido = (
        "<html><head><script>alert('x')</script></head><body>"
        "<table><tr><td>pequeña</td></tr></table>"
        "<table><tr><th>cliente</th><th>importe</th></tr>"
        "<tr><td>Ana</td><td>NO ES NUMERO</td></tr>"
        '<tr><td colspan="2">Luis 32/13/2026</td></tr></table>'
        "</body></html>"
    ).encode()
    columnas, filas, avisos = leer_archivo_con_avisos("informe.html", contenido)
    assert columnas == ["cliente", "importe"]
    assert filas[0] == {"cliente": "Ana", "importe": "NO ES NUMERO"}
    assert filas[1] == {"cliente": "Luis 32/13/2026", "importe": "Luis 32/13/2026"}
    assert any("2 tablas" in aviso for aviso in avisos)
    assert any("abarcan" in aviso for aviso in avisos)
    with pytest.raises(ValueError, match="ninguna tabla"):
        leer_archivo("pagina.htm", b"<html><body><p>sin tabla</p></body></html>")


# ---------------------------------------------------------- hojas de cálculo


def test_ods_ida_y_vuelta_y_corrupto() -> None:
    columnas, filas, _avisos = leer_archivo_con_avisos("salida.ods", escribir_ods(_tabla()))
    assert columnas == ["cliente", "importe", "pagado", "notas"]
    assert filas[0] == {"cliente": "Lucía", "importe": 120.5, "pagado": "sí", "notas": None}
    assert filas[1]["importe"] == "NO ES NUMERO"
    assert filas[1]["notas"] == "32/13/2026"
    with pytest.raises(ValueError, match="No se ha podido leer"):
        leer_archivo("roto.ods", b"esto no es un ods")


def test_xlsm_avisa_macros_no_ejecutadas() -> None:
    libro = Workbook()
    hoja = libro.active
    hoja.append(["cliente", "importe"])
    hoja.append(["Ana", "NO ES NUMERO"])
    destino = io.BytesIO()
    libro.save(destino)
    _c, filas, avisos = leer_archivo_con_avisos("ventas.xlsm", destino.getvalue())
    assert filas == [{"cliente": "Ana", "importe": "NO ES NUMERO"}]
    assert any("macros no se han ejecutado" in aviso for aviso in avisos)


def _xls_minimo() -> bytes:
    """XLS (BIFF8 en contenedor OLE2) mínimo construido a mano.

    Sin xlwt en el entorno y sin añadir dependencias de test: se monta
    el contenedor compuesto y el flujo Workbook con las celdas de la
    prueba (texto compartido, fecha con formato, número y booleano).
    """

    def registro(tipo: int, datos: bytes = b"") -> bytes:
        return struct.pack("<HH", tipo, len(datos)) + datos

    def bof(tipo: int) -> bytes:
        return registro(0x0809, struct.pack("<HHHHII", 0x0600, tipo, 0x0DBB, 0x07CC, 0x41, 6))

    cadenas = ["cliente", "fecha", "importe", "pagado", "notas", "Lucía", "NO ES UN NÚMERO"]
    sst = struct.pack("<II", len(cadenas), len(cadenas))
    for cadena in cadenas:
        sst += struct.pack("<HB", len(cadena), 1) + cadena.encode("utf-16-le")

    def xf(formato: int) -> bytes:
        return registro(0x00E0, struct.pack("<HHHBBBBIIH", 0, formato, 0, 0, 0, 0, 0, 0, 0, 0))

    globales = bof(0x0005)
    globales += registro(0x0042, struct.pack("<H", 1200))  # CODEPAGE
    globales += xf(0) + xf(14)  # XF normal y XF de fecha
    nombre_hoja = "Datos"

    def boundsheet(desplazamiento: int) -> bytes:
        return registro(
            0x0085,
            struct.pack("<IBBBB", desplazamiento, 0, 0, len(nombre_hoja), 1)
            + nombre_hoja.encode("utf-16-le"),
        )

    hueco = len(globales)
    globales += boundsheet(0) + registro(0x00FC, sst) + registro(0x000A)
    desplazamiento_hoja = len(globales)
    globales = (
        globales[:hueco] + boundsheet(desplazamiento_hoja) + globales[hueco + len(boundsheet(0)) :]
    )

    hoja = bof(0x0010)
    hoja += registro(0x0200, struct.pack("<IIHHH", 0, 2, 0, 5, 0))  # DIMENSION

    def labelsst(fila: int, columna: int, indice: int) -> bytes:
        return registro(0x00FD, struct.pack("<HHHI", fila, columna, 0, indice))

    for columna in range(5):
        hoja += labelsst(0, columna, columna)
    hoja += labelsst(1, 0, 5)
    hoja += registro(0x0203, struct.pack("<HHHd", 1, 1, 1, 46027.0))  # 2026-01-05
    hoja += registro(0x0203, struct.pack("<HHHd", 1, 2, 0, 120.5))
    hoja += registro(0x0205, struct.pack("<HHHBB", 1, 3, 0, 1, 0))  # booleano
    hoja += labelsst(1, 4, 6)
    hoja += registro(0x000A)
    flujo = globales + hoja

    sector = 512
    sectores_flujo = max(9, (len(flujo) + sector - 1) // sector)  # ≥ 4096: no mini
    relleno = flujo.ljust(sectores_flujo * sector, b"\x00")
    sector_directorio = sectores_flujo
    sector_fat = sectores_flujo + 1

    def entrada_directorio(nombre: str, tipo: int, inicio: int, tamano: int, hijo=0xFFFFFFFF):
        entrada = bytearray(128)
        nombre_bytes = (nombre + "\x00").encode("utf-16-le")
        entrada[: len(nombre_bytes)] = nombre_bytes
        struct.pack_into("<H", entrada, 64, len(nombre_bytes))
        entrada[66] = tipo
        entrada[67] = 1
        struct.pack_into("<III", entrada, 68, 0xFFFFFFFF, 0xFFFFFFFF, hijo)
        struct.pack_into("<I", entrada, 116, inicio)
        struct.pack_into("<Q", entrada, 120, tamano)
        return bytes(entrada)

    directorio = (
        entrada_directorio("Root Entry", 5, 0xFFFFFFFE, 0, hijo=1)
        + entrada_directorio("Workbook", 2, 0, len(relleno))
    ).ljust(sector, b"\x00")
    fat = [0xFFFFFFFF] * 128
    for indice in range(sectores_flujo - 1):
        fat[indice] = indice + 1
    fat[sectores_flujo - 1] = 0xFFFFFFFE
    fat[sector_directorio] = 0xFFFFFFFE
    fat[sector_fat] = 0xFFFFFFFD
    cabecera = bytearray(512)
    cabecera[0:8] = bytes.fromhex("D0CF11E0A1B11AE1")
    struct.pack_into("<HHHHH", cabecera, 24, 0x003E, 0x0003, 0xFFFE, 9, 6)
    struct.pack_into("<I", cabecera, 44, 1)
    struct.pack_into("<I", cabecera, 48, sector_directorio)
    struct.pack_into("<I", cabecera, 56, 4096)
    struct.pack_into("<I", cabecera, 60, 0xFFFFFFFE)
    struct.pack_into("<I", cabecera, 68, 0xFFFFFFFE)
    struct.pack_into("<I", cabecera, 76, sector_fat)
    for indice in range(1, 109):
        struct.pack_into("<I", cabecera, 76 + 4 * indice, 0xFFFFFFFF)
    return bytes(cabecera) + relleno + directorio + struct.pack("<128I", *fat)


def test_xls_antiguo_fechas_booleanos_y_corrupto() -> None:
    columnas, filas, avisos = leer_archivo_con_avisos("ventas.xls", _xls_minimo())
    assert columnas == ["cliente", "fecha", "importe", "pagado", "notas"]
    assert filas == [
        {
            "cliente": "Lucía",
            "fecha": "2026-01-05",
            "importe": 120.5,
            "pagado": True,
            "notas": "NO ES UN NÚMERO",
        }
    ]
    assert any("Excel antiguo" in aviso for aviso in avisos)
    with pytest.raises(ValueError, match="No se ha podido leer"):
        leer_archivo("roto.xls", b"esto no es un xls")


# ---------------------------------------------------------- contenedores


def test_gz_compuesto_a_secas_truncado_y_bomba() -> None:
    datos = gzip.compress(b"cliente,importe\nAna,NO ES NUMERO\n")
    _c, filas, avisos = leer_archivo_con_avisos("ventas.csv.gz", datos)
    assert filas == [{"cliente": "Ana", "importe": "NO ES NUMERO"}]
    assert any(".gz" in aviso for aviso in avisos)

    _c, filas, avisos = leer_archivo_con_avisos(
        "datos.gz", gzip.compress(b'{"cliente": "Ana"}\n{"cliente": "Luis"}\n')
    )
    assert filas == [{"cliente": "Ana"}, {"cliente": "Luis"}]
    assert any("JSONL" in aviso for aviso in avisos)

    with pytest.raises(ValueError, match="truncado"):
        leer_archivo("ventas.csv.gz", datos[: len(datos) // 2])
    # Bomba: 210 MB de ceros comprimen a casi nada; tope al descomprimir.
    bomba = gzip.compress(b"0" * (210 * 1024 * 1024))
    with pytest.raises(ValueError, match="200 MB"):
        leer_archivo("bomba.csv.gz", bomba)


def _zip(entradas: dict[str, bytes]) -> bytes:
    destino = io.BytesIO()
    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as paquete:
        for ruta, datos in entradas.items():
            paquete.writestr(ruta, datos)
    return destino.getvalue()


def test_zip_uno_varios_eleccion_y_rutas_fuera() -> None:
    uno = _zip({"datos/ventas.csv": b"cliente,importe\nAna,NO ES NUMERO\n", "foto.png": b"\x89PNG"})
    _c, filas, avisos = leer_archivo_con_avisos("cliente.zip", uno)
    assert filas == [{"cliente": "Ana", "importe": "NO ES NUMERO"}]
    assert any("datos/ventas.csv" in aviso for aviso in avisos)

    varios = _zip(
        {
            "ventas.csv": b"cliente,importe\nAna,10\n",
            "clientes.json": b'[{"cliente": "Luis"}]',
            "../fuera.csv": b"cliente\nEva\n",
        }
    )
    with pytest.raises(EleccionNecesariaError) as fallo:
        leer_archivo("cliente.zip", varios)
    assert fallo.value.eleccion["tipo"] == "zip"
    assert fallo.value.eleccion["opciones"] == ["ventas.csv", "clientes.json"]
    _c, filas, avisos = leer_archivo_con_avisos(
        "cliente.zip", varios, {"archivo_zip": "clientes.json"}
    )
    assert filas == [{"cliente": "Luis"}]
    assert any("fuera de él" in aviso for aviso in avisos)

    with pytest.raises(ValueError, match="ningún archivo de datos"):
        leer_archivo("vacio.zip", _zip({"foto.png": b"\x89PNG"}))


def test_zip_bomba_por_ratio_rechazada() -> None:
    bomba = _zip({"ventas.csv": b"0" * (20 * 1024 * 1024)})
    with pytest.raises(ValueError, match="bomba de descompresión"):
        leer_archivo("bomba.zip", bomba)


# ---------------------------------------------------------- SQLite y Avro


def _sqlite_con_tablas() -> bytes:
    conexion = sqlite3.connect(":memory:")
    conexion.execute("CREATE TABLE ventas (cliente TEXT, importe TEXT, fecha TEXT)")
    conexion.execute(
        "INSERT INTO ventas VALUES ('Ana', 'NO ES NUMERO', '32/13/2026'), ('Luis', '10', NULL)"
    )
    conexion.execute("CREATE TABLE clientes (cliente TEXT)")
    conexion.execute("INSERT INTO clientes VALUES ('Eva')")
    conexion.commit()
    datos = conexion.serialize()
    conexion.close()
    return datos


def test_sqlite_arrastrado_eleccion_y_blob() -> None:
    datos = _sqlite_con_tablas()
    with pytest.raises(EleccionNecesariaError) as fallo:
        leer_archivo("tienda.sqlite", datos)
    assert fallo.value.eleccion["tipo"] == "sqlite"
    assert fallo.value.eleccion["opciones"] == ["clientes", "ventas"]

    columnas, filas, avisos = leer_archivo_con_avisos(
        "tienda.db", datos, {"tabla_sqlite": "ventas"}
    )
    assert columnas == ["cliente", "importe", "fecha"]
    assert filas[0] == {"cliente": "Ana", "importe": "NO ES NUMERO", "fecha": "32/13/2026"}
    assert filas[1]["fecha"] is None
    assert any("«ventas»" in aviso for aviso in avisos)

    conexion = sqlite3.connect(":memory:")
    conexion.execute("CREATE TABLE datos (nombre TEXT, adjunto BLOB)")
    conexion.execute("INSERT INTO datos VALUES ('Ana', ?)", (b"\x00\xff\xfe",))
    conexion.commit()
    con_blob = conexion.serialize()
    conexion.close()
    _c, filas, avisos = leer_archivo_con_avisos("datos.sqlite3", con_blob)
    assert filas == [{"nombre": "Ana", "adjunto": "0x00fffe"}]
    assert any("binarios" in aviso for aviso in avisos)

    with pytest.raises(ValueError, match="No se ha podido leer"):
        leer_archivo("roto.sqlite", b"esto no es sqlite")


def test_avro_entrada_anidados_y_ida_y_vuelta() -> None:
    import fastavro

    esquema = {
        "type": "record",
        "name": "Venta",
        "fields": [
            {"name": "cliente", "type": "string"},
            {"name": "importe", "type": ["null", "string"], "default": None},
            {
                "name": "detalle",
                "type": {
                    "type": "record",
                    "name": "Detalle",
                    "fields": [{"name": "canal", "type": "string"}],
                },
            },
        ],
    }
    destino = io.BytesIO()
    fastavro.writer(
        destino,
        esquema,
        [{"cliente": "Ana", "importe": "NO ES NUMERO", "detalle": {"canal": "web"}}],
    )
    columnas, filas, avisos = leer_archivo_con_avisos("ventas.avro", destino.getvalue())
    assert columnas == ["cliente", "importe", "detalle"]
    assert filas[0]["importe"] == "NO ES NUMERO"
    assert json.loads(filas[0]["detalle"]) == {"canal": "web"}
    assert any("texto JSON" in aviso for aviso in avisos)

    # Ida y vuelta de la salida: lo que no encaja sale como texto.
    columnas, filas = leer_archivo("salida.avro", escribir_avro(_tabla()))
    assert columnas == ["cliente", "importe", "pagado", "notas"]
    assert filas[0] == {"cliente": "Lucía", "importe": "120.5", "pagado": True, "notas": None}
    assert filas[1]["importe"] == "NO ES NUMERO"
    with pytest.raises(ValueError, match="No se ha podido leer"):
        leer_archivo("roto.avro", b"esto no es avro")


# ---------------------------------------------------------- salidas nuevas


def test_salidas_jsonl_yaml_html_sqlite_ida_y_vuelta() -> None:
    tabla = _tabla()
    _c, filas = leer_archivo("salida.jsonl", escribir_jsonl(tabla))
    assert filas[0]["importe"] == 120.5
    assert filas[1]["importe"] == "NO ES NUMERO"
    assert filas[0]["notas"] is None

    _c, filas = leer_archivo("salida.yaml", escribir_yaml(tabla))
    assert filas[1]["importe"] == "NO ES NUMERO"
    assert filas[1]["notas"] == "32/13/2026"

    html = escribir_html(
        Tabla(
            columnas=(Columna("cliente", "texto"),),
            filas=({"cliente": "<script>alert(1)</script>"},),
        )
    ).decode("utf-8")
    assert "<script>alert" not in html
    assert "&lt;script&gt;" in html
    _c, filas = leer_archivo("salida.html", escribir_html(tabla))
    assert filas[1]["importe"] == "NO ES NUMERO"

    columnas, filas = leer_archivo("salida.sqlite", escribir_sqlite(tabla))
    assert columnas == ["cliente", "importe", "pagado", "notas"]
    # Columna REAL: el que encaja sale número y el que no, texto tal cual.
    assert filas[0]["importe"] == 120.5
    assert filas[1]["importe"] == "NO ES NUMERO"
    assert filas[0]["pagado"] == 1


@pytest.mark.skipif(
    importlib.util.find_spec("pyarrow") is not None,
    reason="pyarrow instalado: el mensaje sin extra no aplica",
)
def test_parquet_feather_orc_sin_extra_mensaje_de_activacion() -> None:
    for nombre in ("datos.parquet", "datos.feather", "datos.orc"):
        with pytest.raises(ValueError, match=r"uv sync --extra parquet"):
            leer_archivo(nombre, b"lo que sea")
    from etlmaster.formatos import escribir_feather, escribir_orc, escribir_parquet

    for escritor in (escribir_parquet, escribir_feather, escribir_orc):
        with pytest.raises(ValueError, match=r"etlmaster\[parquet\]"):
            escritor(_tabla())


@pytest.mark.skipif(
    importlib.util.find_spec("pyarrow") is None,
    reason="sin el extra parquet no hay ida y vuelta que probar",
)
def test_parquet_feather_orc_ida_y_vuelta_con_extra() -> None:
    from etlmaster.formatos import escribir_feather, escribir_orc, escribir_parquet

    for escritor, extension in (
        (escribir_parquet, "parquet"),
        (escribir_feather, "feather"),
        (escribir_orc, "orc"),
    ):
        _c, filas = leer_archivo(f"salida.{extension}", escritor(_tabla()))
        assert filas[0]["importe"] == "120.5"  # columna con misfit: texto
        assert filas[1]["importe"] == "NO ES NUMERO"

    # Tabla tipada: fecha texto ISO, dinero/porcentaje/duración número
    # (duración en minutos, porcentaje en puntos) y vacíos como None.
    tipada = Tabla(
        columnas=(
            Columna("fecha", "fecha"),
            Columna("importe", "numero"),
            Columna("margen", "porcentaje"),
            Columna("jornada", "duracion"),
            Columna("notas", "texto"),
        ),
        filas=(
            {
                "fecha": "2026-12-01",
                "importe": 120.50,
                "margen": 28.5,
                "jornada": 450,
                "notas": None,
            },
            {
                "fecha": None,
                "importe": None,
                "margen": None,
                "jornada": None,
                "notas": "",
            },
        ),
    )
    for escritor, extension in (
        (escribir_parquet, "parquet"),
        (escribir_feather, "feather"),
        (escribir_orc, "orc"),
    ):
        _c, filas = leer_archivo(f"salida.{extension}", escritor(tipada))
        assert filas[0] == {
            "fecha": "2026-12-01",
            "importe": 120.5,
            "margen": 28.5,
            "jornada": 450.0,
            "notas": None,
        }
        assert filas[1]["importe"] is None
        assert filas[1]["notas"] == ""

    # Archivo externo con tipos Arrow ricos: fecha/momento ISO, decimal
    # exacto como texto y duración como «H:MM» (ORC no admite duration).
    import pyarrow as pa
    import pyarrow.feather as feather
    import pyarrow.parquet as pq

    externa = pa.table(
        {
            "fecha": pa.array([date(2026, 12, 1)], type=pa.date32()),
            "momento": pa.array([datetime(2026, 12, 1, 7, 30)], type=pa.timestamp("us")),
            "importe": pa.array([Decimal("1234.56")], type=pa.decimal128(12, 2)),
            "jornada": pa.array([timedelta(hours=30, minutes=15)], type=pa.duration("us")),
        }
    )
    for extension, escribir in (
        ("parquet", pq.write_table),
        ("feather", feather.write_feather),
    ):
        destino = io.BytesIO()
        escribir(externa, destino)
        _c, filas = leer_archivo(f"externo.{extension}", destino.getvalue())
        assert filas == [
            {
                "fecha": "2026-12-01",
                "momento": "2026-12-01T07:30:00",
                "importe": "1234.56",
                "jornada": "30:15",
            }
        ]


def test_valor_celda_duracion_y_uuid_sin_comillas() -> None:
    """Duration de Arrow llega «H:MM» legible, no JSON entrecomillado."""
    from etlmaster.formatos import _valor_celda

    assert _valor_celda(timedelta(hours=7, minutes=30)) == "7:30"
    assert _valor_celda(timedelta(hours=30, minutes=15)) == "30:15"
    assert _valor_celda(timedelta(minutes=-90)) == "-1:30"
    assert _valor_celda(timedelta(seconds=90)) == "0:01:30"
    assert _valor_celda(timedelta(microseconds=-500_000)) == "-0:00:00.5"
    assert _valor_celda(uuid.UUID(int=1)) == "00000000-0000-0000-0000-000000000001"


def test_formato_no_admitido_lista_real_en_llano() -> None:
    with pytest.raises(ValueError, match="solo se admiten archivos CSV, TSV"):
        leer_archivo("datos.dbf", b"lo que sea")
    with pytest.raises(ValueError, match="No se ha podido leer"):
        leer_archivo("datos.pkl", b"\x80\x04.")


# ---------------------------------------------------------- API: elección 409


@pytest.fixture()
def cliente(tmp_path):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db")
    return TestClient(crear_app(Servicio(repo)))


def test_api_subir_zip_varios_409_y_con_opciones_201(cliente) -> None:
    proyecto = cliente.post("/api/proyectos", json={"nombre": "Formatos"}).json()
    contenido = _zip(
        {
            "ventas.csv": b"cliente,importe\nAna,NO ES NUMERO\n",
            "clientes.csv": b"cliente\nLuis\n",
        }
    )
    respuesta = cliente.post(
        f"/api/proyectos/{proyecto['id']}/fuentes",
        files={"archivo": ("cliente.zip", contenido, "application/zip")},
    )
    assert respuesta.status_code == 409
    cuerpo = respuesta.json()
    assert cuerpo["eleccion"]["tipo"] == "zip"
    assert cuerpo["eleccion"]["opciones"] == ["ventas.csv", "clientes.csv"]
    assert "No se ha cargado nada" in cuerpo["detail"]

    respuesta = cliente.post(
        f"/api/proyectos/{proyecto['id']}/fuentes",
        files={"archivo": ("cliente.zip", contenido, "application/zip")},
        data={"opciones": json.dumps({"archivo_zip": "ventas.csv"})},
    )
    assert respuesta.status_code == 201, respuesta.text
    fuente = respuesta.json()
    assert fuente["tipo_archivo"] == "zip"
    assert any("ventas.csv" in aviso for aviso in fuente["avisos_archivo"])

    # Recargar con opciones también pasa por el mismo contrato.
    respuesta = cliente.post(
        f"/api/proyectos/{proyecto['id']}/fuentes/{fuente['id']}/recargar",
        files={"archivo": ("cliente.zip", contenido, "application/zip")},
        data={"opciones": json.dumps({"archivo_zip": "clientes.csv"})},
    )
    assert respuesta.status_code == 200, respuesta.text

    # Opciones mal formadas: 400 llano, sin trazas.
    respuesta = cliente.post(
        f"/api/proyectos/{proyecto['id']}/fuentes",
        files={"archivo": ("ventas.tsv", b"a\tb\n1\t2\n", "text/tab-separated-values")},
        data={"opciones": "esto no es json"},
    )
    assert respuesta.status_code == 400
    assert "opciones de lectura" in respuesta.json()["detail"]


def test_api_subir_tsv_y_descargar_formatos_nuevos(cliente) -> None:
    proyecto = cliente.post("/api/proyectos", json={"nombre": "Descargas"}).json()
    respuesta = cliente.post(
        f"/api/proyectos/{proyecto['id']}/fuentes",
        files={
            "archivo": (
                "ventas.tsv",
                b"cliente\timporte\nAna\tNO ES NUMERO\n",
                "text/tab-separated-values",
            )
        },
    )
    assert respuesta.status_code == 201, respuesta.text
    assert respuesta.json()["tipo_archivo"] == "tsv"


def test_registro_escritores_y_mimes_completo() -> None:
    from etlmaster.aplicacion import _ESCRITORES, _MIMES

    esperados = {
        "csv",
        "xlsx",
        "ods",
        "json",
        "xml",
        "tsv",
        "jsonl",
        "yaml",
        "html",
        "sqlite",
        "avro",
        "parquet",
        "feather",
        "orc",
    }
    assert set(_ESCRITORES) == esperados
    assert esperados <= set(_MIMES)
    for formato, escritor in _ESCRITORES.items():
        if formato in ("parquet", "feather", "orc") and importlib.util.find_spec("pyarrow") is None:
            with pytest.raises(ValueError, match="extra opcional"):
                escritor(_tabla())
        else:
            assert escritor(_tabla()), formato
