"""Bucle 0.11.35: formatos (saltos Unicode, YAML NEL, sep=, duración, CR)."""

import io
import zipfile

import pytest

from etlmaster.formatos import (
    EleccionNecesariaError,
    escribir_csv,
    escribir_html,
    escribir_ods,
    escribir_tsv,
    escribir_xlsx,
    escribir_xml,
    escribir_yaml,
    leer_archivo_con_avisos,
)
from etlmaster.tipos import Columna, Tabla, formatear_duracion, minutos_desde_texto

SALTOS_UNICODE = ["\u2028", "\u2029", "\x85"]


def _tabla(columnas, filas):
    return Tabla(
        columnas=tuple(Columna(nombre, tipo) for nombre, tipo in columnas),
        filas=filas,
    )


# -- JSONL y ancho fijo: solo parten \n y \r\n -------------------------------


@pytest.mark.parametrize("salto", ["\u2028", "\u2029"])
def test_jsonl_salto_unicode_dentro_del_valor_no_parte_la_linea(salto):
    datos = ('{"a": "x' + salto + 'y"}\r\n{"a": "z"}\n').encode("utf-8")
    columnas, filas, avisos = leer_archivo_con_avisos("x.jsonl", datos)
    assert columnas == ["a"]
    assert filas == [{"a": f"x{salto}y"}, {"a": "z"}]
    assert avisos == []


def test_jsonl_nel_es_control_c1_y_se_rechaza_en_llano():
    # Corrección P-3 (0.11.256): U+0085 es Cc (C1) como los demás
    # controles; ya no entra como dato JSONL, rechazo llano con
    # línea, campo y salida (antes este test lo dejaba pasar).
    datos = '{"a": "x\x85y"}\n'.encode("utf-8")
    with pytest.raises(ValueError) as fallo:
        leer_archivo_con_avisos("x.jsonl", datos)
    assert "la línea 1" in str(fallo.value)
    assert "caracteres que no se pueden guardar" in str(fallo.value)


def test_jsonl_cr_suelto_no_es_separador_de_lineas():
    datos = b'{"a": 1}\r{"a": 2}\n'
    with pytest.raises(ValueError, match="la línea 1 no es un objeto JSON válido"):
        leer_archivo_con_avisos("x.jsonl", datos)


def test_jsonl_lineas_en_blanco_y_crlf_como_siempre():
    datos = b'{"a": 1}\r\n\r\n{"a": 2}\r\n'
    _columnas, filas, avisos = leer_archivo_con_avisos("x.jsonl", datos)
    assert filas == [{"a": 1}, {"a": 2}]
    assert any("1 línea en blanco" in aviso for aviso in avisos)


@pytest.mark.parametrize("salto", SALTOS_UNICODE)
def test_ancho_fijo_salto_unicode_dentro_del_campo_no_parte_la_linea(salto):
    datos = (f"x{salto}yAB\r\np{salto}qCD\n").encode()
    opciones = {
        "columnas_ancho_fijo": [
            {"nombre": "a", "desde": 1, "hasta": 3},
            {"nombre": "b", "desde": 4, "hasta": 5},
        ]
    }
    columnas, filas, _avisos = leer_archivo_con_avisos("x.dat", datos, opciones)
    assert columnas == ["a", "b"]
    assert filas == [
        {"a": f"x{salto}y", "b": "AB"},
        {"a": f"p{salto}q", "b": "CD"},
    ]


@pytest.mark.parametrize("salto", SALTOS_UNICODE)
def test_ancho_fijo_eleccion_ensena_lineas_sin_partir_por_salto_unicode(salto):
    datos = (f"uno{salto}dos\ndos\n").encode()
    with pytest.raises(EleccionNecesariaError) as fallo:
        leer_archivo_con_avisos("x.dat", datos)
    assert fallo.value.eleccion["lineas"] == [f"uno{salto}dos", "dos"]


# -- YAML: NEL escapado, no convertido en espacio ----------------------------


def test_yaml_nel_sale_escapado_y_al_releer_se_rechaza_en_llano():
    tabla = _tabla(
        [("cla\x85ve", "texto"), ("valor", "texto")],
        [{"cla\x85ve": "a\x85b", "valor": "c\x85\x85d"}],
    )
    datos = escribir_yaml(tabla)
    # Escapado como \N en doble comilla: el NEL literal, al releer,
    # YAML lo pliega a un espacio y el dato se pierde.
    assert b"\\N" in datos
    assert "\x85".encode() not in datos
    # Corrección P-3 (0.11.256): U+0085 es Cc (C1); como dato que
    # entra se rechaza en llano igual que el resto de controles,
    # ya no vuelve exacto (antes este test lo dejaba pasar).
    with pytest.raises(ValueError) as fallo:
        leer_archivo_con_avisos("x.yaml", datos)
    assert "caracteres que no se pueden guardar" in str(fallo.value)


@pytest.mark.parametrize("salto", ["\u2028", "\u2029"])
def test_yaml_saltos_unicode_vuelven_exactos(salto):
    tabla = _tabla([("x", "texto")], [{"x": f"a{salto}b"}])
    _columnas, filas, _avisos = leer_archivo_con_avisos("x.yaml", escribir_yaml(tabla))
    assert filas == [{"x": f"a{salto}b"}]


def test_yaml_sin_nel_no_cambia_de_estilo():
    tabla = _tabla([("x", "texto")], [{"x": "Ana"}])
    assert escribir_yaml(tabla) == b"- x: Ana\n"


# -- CSV/TSV: cabecera «sep=…» entrecomillada --------------------------------


@pytest.mark.parametrize(
    ("nombre", "escribir"),
    [("x.csv", escribir_csv), ("x.tsv", escribir_tsv)],
)
@pytest.mark.parametrize("cabecera", ["sep=;", "sep=,", "sep=|", "sep=\t", "SEP=;"])
def test_delimitado_cabecera_sep_entrecomillada_y_vuelve(nombre, escribir, cabecera):
    tabla = _tabla([(cabecera, "texto")], [{cabecera: "v"}])
    datos = escribir(tabla)
    primera = datos.decode("utf-8-sig").split("\r\n")[0]
    assert primera == f'"{cabecera}"'
    columnas, filas, avisos = leer_archivo_con_avisos(nombre, datos)
    assert columnas == [cabecera]
    assert filas == [{cabecera: "v"}]
    assert not any("directiva" in aviso for aviso in avisos)


@pytest.mark.parametrize(
    ("nombre", "escribir", "cabecera", "primera"),
    [
        ("x.csv", escribir_csv, "sep=,", "sep=,;b"),
        ("x.tsv", escribir_tsv, "sep=;", "sep=;\tb"),
    ],
)
def test_delimitado_sep_con_mas_columnas_no_se_entrecomilla_de_mas(
    nombre, escribir, cabecera, primera
):
    tabla = _tabla([(cabecera, "texto"), ("b", "texto")], [{cabecera: "v", "b": "w"}])
    datos = escribir(tabla)
    assert datos.decode("utf-8-sig").split("\r\n")[0] == primera
    columnas, filas, _avisos = leer_archivo_con_avisos(nombre, datos)
    assert columnas == [cabecera, "b"]
    assert filas == [{cabecera: "v", "b": "w"}]


# -- Duración enorme: texto exacto, sin cifras inventadas --------------------


def test_duracion_enorme_entera_texto_exacto():
    minutos = 10**25 * 60 + 30
    tabla = _tabla([("d", "duracion")], [{"d": minutos}])
    esperado = f"{10**25}h 30min"
    assert esperado.encode() in escribir_csv(tabla)
    assert esperado.encode() in escribir_tsv(tabla)
    assert esperado.encode() in escribir_xml(tabla)
    assert esperado.encode() in escribir_html(tabla)
    assert formatear_duracion(minutos) == f"{10**25}:30"
    assert minutos_desde_texto(esperado) == minutos
    assert minutos_desde_texto(f"{10**25}:30") == minutos


def test_duracion_enorme_negativa_y_mas_alla_de_float_texto_exacto():
    minutos = -(10**400 + 61)
    horas, resto = divmod(abs(minutos), 60)
    tabla = _tabla([("d", "duracion")], [{"d": minutos}])
    assert f"-{horas}h {resto}min".encode() in escribir_csv(tabla)
    assert formatear_duracion(minutos) == f"-{horas}:{resto:02d}"


def test_duracion_enorme_float_sin_cifras_inventadas():
    # 1e20 minutos exactos: 1666666666666666666 h y 40 min; pasando por
    # float salía «1666666666666666752h 0min», cifras que no estaban.
    tabla = _tabla([("d", "duracion")], [{"d": 1e20}])
    assert b"1666666666666666666h 40min" in escribir_csv(tabla)
    assert formatear_duracion(1e20) == "1666666666666666666:40"


def test_duracion_float_enorme_no_revienta_en_tecnico():
    tabla = _tabla([("d", "duracion")], [{"d": 1e308}])
    datos = escribir_csv(tabla)
    horas, resto = divmod(int(1e308), 60)
    assert f"{horas}h {resto}min".encode() in datos


def test_duracion_normal_como_siempre():
    assert formatear_duracion(450) == "7:30"
    assert formatear_duracion(-90) == "-1:30"
    assert formatear_duracion(450.5) == "7:30:30"
    tabla = _tabla([("d", "duracion")], [{"d": 450.5}])
    assert b"7h 30min 30s" in escribir_csv(tabla)


def test_xlsx_duracion_fuera_de_rango_se_rechaza_en_llano():
    # Más allá del 31/12/9999 (serial 2958466) Excel no guarda la
    # duración: se dice en llano en vez de descargar una cifra que
    # Excel enseña cambiada o como ####.
    for valor in (2958466 * 1440, 1e20, -2958466 * 1440, "71022784:00"):
        tabla = _tabla([("d", "duracion")], [{"d": valor}])
        with pytest.raises(ValueError, match="Excel") as fallo:
            escribir_xlsx(tabla)
        assert "CSV" in str(fallo.value)


def test_xlsx_duracion_en_el_limite_de_excel_sale():
    minutos = 2958466 * 1440 - 1  # 31/12/9999 23:59
    tabla = _tabla([("d", "duracion")], [{"d": minutos}])
    _columnas, filas, _avisos = leer_archivo_con_avisos("x.xlsx", escribir_xlsx(tabla))
    horas, resto = divmod(minutos, 60)
    assert filas == [{"d": f"{horas}h {resto}min"}]


def test_ods_duracion_enorme_no_revienta_en_tecnico():
    tabla = _tabla([("d", "duracion")], [{"d": 1e20}])
    datos = escribir_ods(tabla)
    with zipfile.ZipFile(io.BytesIO(datos)) as libro:
        contenido = libro.read("content.xml").decode("utf-8")
    assert 'office:time-value="PT1666666666666666666H40M00S"' in contenido
    _columnas, filas, _avisos = leer_archivo_con_avisos("x.ods", datos)
    assert filas == [{"d": "1666666666666666666h 40min"}]


# -- \r en XML/XLSX/ODS: &#xD; para que no se normalice a \n -----------------


def _tabla_cr():
    return _tabla(
        [("x\rcol", "texto"), ("y", "texto")],
        [{"x\rcol": "a\rb\r\nc\nd", "y": "solo\r"}],
    )


def test_xml_cr_preservado_con_referencia():
    datos = escribir_xml(_tabla_cr())
    assert b"a&#xD;b&#xD;\nc\nd" in datos
    columnas, filas, _avisos = leer_archivo_con_avisos("x.xml", datos)
    assert columnas == ["x\rcol", "y"]
    assert filas == [{"x\rcol": "a\rb\r\nc\nd", "y": "solo\r"}]


def test_xlsx_cr_preservado_con_referencia():
    datos = escribir_xlsx(_tabla_cr())
    with zipfile.ZipFile(io.BytesIO(datos)) as libro:
        hojas = [
            libro.read(nombre)
            for nombre in libro.namelist()
            if nombre.endswith(".xml") and b"&#xD;" in libro.read(nombre)
        ]
    assert hojas
    columnas, filas, _avisos = leer_archivo_con_avisos("x.xlsx", datos)
    assert columnas == ["x\rcol", "y"]
    assert filas == [{"x\rcol": "a\rb\r\nc\nd", "y": "solo\r"}]


def test_xlsx_cr_preservado_en_tabla_grande():
    tabla = _tabla([("x", "texto")], [{"x": "a\rb"}] * 5001)
    _columnas, filas, _avisos = leer_archivo_con_avisos("x.xlsx", escribir_xlsx(tabla))
    assert filas[0] == {"x": "a\rb"}
    assert filas[-1] == {"x": "a\rb"}


def test_ods_cr_preservado_con_referencia():
    datos = escribir_ods(_tabla_cr())
    with zipfile.ZipFile(io.BytesIO(datos)) as libro:
        contenido = libro.read("content.xml")
    assert b"a&#xD;b&#xD;\nc\nd" in contenido
    columnas, filas, _avisos = leer_archivo_con_avisos("x.ods", datos)
    assert columnas == ["x\rcol", "y"]
    assert filas == [{"x\rcol": "a\rb\r\nc\nd", "y": "solo\r"}]
