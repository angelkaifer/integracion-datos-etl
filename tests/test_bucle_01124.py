"""0.11.26: pérdidas silenciosas en la llegada (formatos) e informes.

Auditoría de los lectores de llegada: columnas duplicadas en
Parquet/Feather/ORC y colisión de nombre original en Avro que tapaban
una columna; empate de separador CSV resuelto mal en silencio;
conversiones YAML en flow/claves/anidados sin aviso; desbordamiento
JSON 1e400/1e-400 a infinito/cero y «Infinity» inválido anidado; resto
de claves de la raíz JSON/YAML desaparecido; tabla HTML anidada que
rompía la fila, bloques pegados y controles sin valor; binario anidado
como representación de Python; texto fuera de la definición de ancho
fijo; líneas en blanco y basura tras comilla en CSV. E informes cuyo
total en porcentaje salía 0 %/vacío sin aviso al desbordar la suma.
"""

import io
import json

import pytest

from etlmaster import __version__
from etlmaster.dominio import Columna, Tabla
from etlmaster.formatos import (
    EleccionNecesariaError,
    cargar_json_sin_duplicadas,
    leer_archivo_con_avisos,
)
from etlmaster.informes import calcular_informe


def _leer(nombre, datos, opciones=None):
    return leer_archivo_con_avisos(nombre, datos, opciones)


def _pyarrow():
    return pytest.importorskip("pyarrow")


def _tabla_duplicada(pa):
    return pa.Table.from_arrays(
        [pa.array([1, 2]), pa.array([3, 4]), pa.array([5, 6])],
        schema=pa.schema([("a", pa.int64()), ("a", pa.int64()), ("a (2)", pa.int64())]),
    )


# ------------------------------------------------- 1. Parquet/Feather/ORC


@pytest.mark.parametrize("formato", ["parquet", "feather", "orc"])
def test_pyarrow_columnas_duplicadas_no_se_pierden(formato):
    pa = _pyarrow()
    tabla = _tabla_duplicada(pa)
    bufer = io.BytesIO()
    if formato == "parquet":
        import pyarrow.parquet as pq

        pq.write_table(tabla, bufer)
    elif formato == "feather":
        import pyarrow.feather as feather

        feather.write_feather(tabla, bufer)
    else:
        import pyarrow.orc as orc

        orc.write_table(tabla, bufer)
    columnas, filas, avisos = _leer(f"x.{formato}", bufer.getvalue())
    assert columnas == ["a", "a (2)", "a (2) (2)"]
    assert filas == [
        {"a": 1, "a (2)": 3, "a (2) (2)": 5},
        {"a": 2, "a (2)": 4, "a (2) (2)": 6},
    ]
    assert any("renombrado" in aviso for aviso in avisos), avisos


def test_pyarrow_duplicadas_sin_filas_tambien_renombradas():
    pa = _pyarrow()
    import pyarrow.parquet as pq

    tabla = pa.Table.from_arrays(
        [pa.array([], type=pa.int64()), pa.array([], type=pa.int64())],
        schema=pa.schema([("a", pa.int64()), ("a", pa.int64())]),
    )
    bufer = io.BytesIO()
    pq.write_table(tabla, bufer)
    columnas, filas, avisos = _leer("vacio.parquet", bufer.getvalue())
    assert columnas == ["a", "a (2)"]
    assert filas == []
    assert any("renombrado" in aviso for aviso in avisos), avisos


@pytest.mark.parametrize(
    ("nombre", "datos", "formato"),
    [
        ("x.parquet", b"PAR1basura", "Parquet"),
        ("x.feather", b"basura", "Feather"),
        ("x.orc", b"basura", "ORC"),
    ],
)
def test_pyarrow_danado_error_llano(nombre, datos, formato):
    _pyarrow()
    with pytest.raises(ValueError, match=formato) as fallo:
        _leer(nombre, datos)
    assert "No se ha cargado nada" in str(fallo.value)


def test_pyarrow_valor_fuera_de_rango_error_llano_no_traza():
    pa = _pyarrow()
    import pyarrow.parquet as pq

    tabla = pa.Table.from_arrays(
        [pa.array([2**31 - 1], type=pa.date32())],
        schema=pa.schema([("fecha", pa.date32())]),
    )
    bufer = io.BytesIO()
    pq.write_table(tabla, bufer)
    with pytest.raises(ValueError, match="no se pueden convertir") as fallo:
        _leer("fecha.parquet", bufer.getvalue())
    assert "No se ha cargado nada" in str(fallo.value)


def test_pyarrow_fecha_vacia_nat_llega_vacia_avisada():
    pa = _pyarrow()
    import pyarrow.parquet as pq

    tabla = pa.Table.from_arrays(
        [pa.array([-(2**63)], type=pa.timestamp("ns"))],
        schema=pa.schema([("fecha", pa.timestamp("ns"))]),
    )
    bufer = io.BytesIO()
    pq.write_table(tabla, bufer)
    _columnas, filas, avisos = _leer("fecha.parquet", bufer.getvalue())
    assert filas == [{"fecha": None}]
    assert any("NaT" in aviso for aviso in avisos), avisos


def test_feather_en_flujo_y_v1_se_leen():
    pa = _pyarrow()
    import pyarrow.feather as feather
    import pyarrow.ipc as ipc

    tabla = pa.table({"a": [1, 2]})
    bufer = io.BytesIO()
    with ipc.new_stream(bufer, tabla.schema) as escritor:
        escritor.write_table(tabla)
    _c, filas, _a = _leer("flujo.feather", bufer.getvalue())
    assert filas == [{"a": 1}, {"a": 2}]

    bufer = io.BytesIO()
    with pytest.warns(DeprecationWarning):
        feather.write_feather(tabla, bufer, version=1)
    _c, filas, _a = _leer("antiguo.feather", bufer.getvalue())
    assert filas == [{"a": 1}, {"a": 2}]


def test_pyarrow_infinito_y_nan_avisados():
    pa = _pyarrow()
    import pyarrow.parquet as pq

    bufer = io.BytesIO()
    pq.write_table(pa.table({"a": [float("inf"), float("nan")]}), bufer)
    _c, filas, avisos = _leer("x.parquet", bufer.getvalue())
    assert filas[0]["a"] == float("inf")
    assert any("infinito o no-número" in aviso for aviso in avisos), avisos


# ------------------------------------------------------------ 2. Avro


def _avro(esquema, registros):
    import fastavro

    bufer = io.BytesIO()
    fastavro.writer(bufer, esquema, registros)
    return bufer.getvalue()


def test_avro_nombre_original_en_colision_no_pierde_columna():
    esquema = {
        "type": "record",
        "name": "R",
        "fields": [
            {"name": "a", "type": "int", "doc": 'etlmaster:nombre-original:"b"'},
            {"name": "b", "type": "int"},
        ],
    }
    columnas, filas, avisos = _leer("x.avro", _avro(esquema, [{"a": 1, "b": 2}]))
    assert columnas == ["b", "b (2)"]
    assert filas == [{"b": 1, "b (2)": 2}]
    assert any("renombrado" in aviso for aviso in avisos), avisos


def test_avro_dos_originales_iguales_no_se_pierden():
    esquema = {
        "type": "record",
        "name": "R",
        "fields": [
            {"name": "a", "type": "int", "doc": 'etlmaster:nombre-original:"nombre"'},
            {"name": "c", "type": "int", "doc": 'etlmaster:nombre-original:"nombre"'},
        ],
    }
    columnas, filas, _avisos = _leer("x.avro", _avro(esquema, [{"a": 1, "c": 2}]))
    assert columnas == ["nombre", "nombre (2)"]
    assert filas == [{"nombre": 1, "nombre (2)": 2}]


def test_avro_nombre_original_no_texto_avisado():
    esquema = {
        "type": "record",
        "name": "R",
        "fields": [
            {"name": "a", "type": "int", "doc": 'etlmaster:nombre-original:["x"]'},
            {"name": "b", "type": "int"},
        ],
    }
    columnas, filas, avisos = _leer("x.avro", _avro(esquema, [{"a": 1, "b": 2}]))
    assert columnas == ["a", "b"]
    assert filas == [{"a": 1, "b": 2}]
    assert any("nombre original" in aviso for aviso in avisos), avisos


# ------------------------------------------------- 3. Empate de separador


def test_csv_empate_separador_pide_elegir_y_respeta_la_eleccion():
    datos = b"a;b,c\n1;2,3\n4;5,6\n"
    with pytest.raises(EleccionNecesariaError) as fallo:
        _leer("x.csv", datos)
    assert fallo.value.eleccion["tipo"] == "separador_csv"
    assert fallo.value.eleccion["opciones"] == ["coma (,)", "punto y coma (;)"]

    columnas, filas, _a = _leer("x.csv", datos, {"separador_csv": "punto y coma (;)"})
    assert columnas == ["a", "b,c"]
    assert filas == [{"a": "1", "b,c": "2,3"}, {"a": "4", "b,c": "5,6"}]

    columnas, filas, _a = _leer("x.csv", datos, {"separador_csv": ","})
    assert columnas == ["a;b", "c"]
    assert filas[0] == {"a;b": "1;2", "c": "3"}


def test_csv_empate_en_txt_y_en_zip():
    with pytest.raises(EleccionNecesariaError):
        _leer("x.txt", b"a;b,c\n1;2,3\n")
    import zipfile

    bufer = io.BytesIO()
    with zipfile.ZipFile(bufer, "w") as paquete:
        paquete.writestr("datos.csv", b"a;b,c\n1;2,3\n")
    with pytest.raises(EleccionNecesariaError):
        _leer("x.zip", bufer.getvalue())
    columnas, _f, _a = _leer("x.zip", bufer.getvalue(), {"separador_csv": "punto y coma (;)"})
    assert columnas == ["a", "b,c"]


def test_csv_separador_en_cabecera_manda_sobre_datos():
    # La coma está en la cabecera y el punto y coma solo en los datos:
    # es coma, sin pedir elección ni partir por el punto y coma.
    columnas, filas, _a = _leer("x.csv", b"a,b\n1;2,3\n4;5,6\n")
    assert columnas == ["a", "b"]
    assert filas[0] == {"a": "1;2", "b": "3"}
    # Y el caso español de siempre sigue sin elección.
    columnas, filas, _a = _leer("x.csv", b"nombre;importe\nAna;1,5\nLuis;2,5\n")
    assert columnas == ["nombre", "importe"]
    assert filas[0]["importe"] == "1,5"


def test_csv_separador_elegido_invalido_error_llano():
    with pytest.raises(ValueError, match="separador elegido no vale"):
        _leer("x.csv", b"a,b\n1,2\n", {"separador_csv": "almohadilla"})


# ------------------------------------------- 4. Conversiones YAML


@pytest.mark.parametrize(
    "datos",
    [
        b"- {nombre: Ana, activo: yes, importe: 0123, hora: 7:30}\n",
        b"datos: [{nombre: Ana, activo: on}]\n",
        b"- yes: 1\n  nombre: Ana\n",
        b"- 0123: 1\n  nombre: Ana\n",
        b"- 2026-01-01: 1\n  nombre: Ana\n",
        b"- nombre: Ana\n  detalle: {activo: yes, importe: 0123}\n",
        b"- nombre: Ana\n  detalle: [yes, 0123, 7:30]\n",
        b"- {a: 0x10}\n",
        b"- a: 0b101\n",
        b"- a: 1_000\n",
        b"- a: 1.0e+400\n",
        b"- a: ~\n",
        b"base: &b {x: 1}\ndatos:\n  - <<: *b\n    y: 2\n",
        b"yes: [{nombre: Ana}]\n",
    ],
)
def test_yaml_conversiones_avisadas_en_flow_claves_y_anidados(datos):
    _c, _f, avisos = _leer("x.yaml", datos)
    assert any("YAML convierte" in aviso for aviso in avisos), avisos


@pytest.mark.parametrize(
    "datos",
    [
        "- nombre: sí\n  nota: 'yes'\n".encode(),
        b"- nombre: yesman\n  nota: 0123a\n",
        b"- a: true\n  b: 123\n  c: 1.5\n",
        b"- nombre: Ana # yes\n  nota: '0123'\n",
    ],
)
def test_yaml_sin_conversion_no_avisa(datos):
    _c, _f, avisos = _leer("x.yaml", datos)
    assert not any("YAML convierte" in aviso for aviso in avisos), avisos


def test_yaml_clave_raiz_convertida_no_explota():
    columnas, filas, avisos = _leer("x.yaml", b"yes: [{nombre: Ana}]\n")
    assert columnas == ["nombre"]
    assert filas == [{"nombre": "Ana"}]
    assert any("YAML convierte" in aviso for aviso in avisos), avisos


def test_yaml_clave_conjunto_error_llano():
    with pytest.raises(ValueError, match="clave que no se puede usar"):
        _leer("x.yaml", b"- ? !!set {uno: null}\n  : 1\n")


# --------------------------------------------- 5. Desbordamiento JSON


@pytest.mark.parametrize(
    ("nombre", "datos", "esperado"),
    [
        ("x.json", b'[{"a": 1e400}]', "1e400"),
        ("x.json", b'[{"a": -1e400}]', "-1e400"),
        ("x.json", b'[{"a": 1e-400}]', "1e-400"),
        ("x.jsonl", b'{"a": 1e400}\n', "1e400"),
    ],
)
def test_json_fuera_de_rango_llega_como_texto_avisado(nombre, datos, esperado):
    _c, filas, avisos = _leer(nombre, datos)
    assert filas == [{"a": esperado}]
    assert any("fuera" in aviso or "demasiado grande" in aviso for aviso in avisos)


def test_json_anidado_fuera_de_rango_es_json_valido():
    _c, filas, _a = _leer("x.json", b'[{"a": {"b": 1e400, "c": [1e-400]}}]')
    assert "Infinity" not in filas[0]["a"]
    assert json.loads(filas[0]["a"]) == {"b": "1e400", "c": ["1e-400"]}


def test_json_de_control_fuera_de_rango_se_rechaza():
    with pytest.raises(ValueError):
        cargar_json_sin_duplicadas('{"a": 1e400}')
    assert cargar_json_sin_duplicadas('{"a": 1.5}') == {"a": 1.5}


# -------------------------------------- 6. Resto de claves de la raíz


def test_json_raiz_resto_de_claves_avisado():
    _c, filas, avisos = _leer("x.json", b'{"datos":[{"a":1}],"total":99,"moneda":"EUR"}')
    assert filas == [{"a": 1}]
    assert any(
        "resto de claves" in aviso and "total" in aviso and "moneda" in aviso for aviso in avisos
    ), avisos


def test_yaml_raiz_resto_de_claves_avisado():
    _c, _f, avisos = _leer("x.yaml", b"datos:\n  - a: 1\ntotal: 99\n")
    assert any("resto de claves" in aviso and "total" in aviso for aviso in avisos)


def test_json_raiz_lista_no_elegida_tambien_en_el_resto():
    _c, _f, avisos = _leer(
        "x.json",
        b'{"datos":[{"a":1}],"otros":[{"b":2}],"total":99}',
        {"clave_json": "datos"},
    )
    assert any(
        "resto de claves" in aviso and "otros" in aviso and "total" in aviso for aviso in avisos
    ), avisos


# ------------------------------------------------------- 7 y 8. HTML


def test_html_tabla_anidada_no_rompe_la_fila():
    datos = (
        b"<table><tr><th>a</th><th>b</th></tr>"
        b"<tr><td>1<table><tr><td>inner1</td><td>inner2</td></tr></table></td>"
        b"<td>2</td></tr><tr><td>3</td><td>4</td></tr></table>"
    )
    columnas, filas, avisos = _leer("x.html", datos)
    assert columnas == ["a", "b"]
    assert filas == [
        {"a": "1\ninner1 | inner2", "b": "2"},
        {"a": "3", "b": "4"},
    ]
    assert any("tabla dentro de una celda" in aviso for aviso in avisos), avisos


def test_html_tabla_anidada_con_pie_llega_entera():
    datos = (
        b"<table><tr><th>a</th></tr><tr><td>"
        b"<table><tr><td>1</td></tr><tfoot><tr><td>total 1</td></tr></tfoot></table>"
        b"</td></tr></table>"
    )
    _c, filas, _a = _leer("x.html", datos)
    assert filas == [{"a": "1\ntotal 1"}]


def test_html_bloques_no_se_pegan():
    datos = (
        b"<table><tr><th>a</th></tr>"
        b"<tr><td><p>uno</p><p>dos</p></td></tr>"
        b"<tr><td><div>x</div><div>y</div></td></tr>"
        b"<tr><td>lista<ul><li>uno</li><li>dos</li></ul></td></tr></table>"
    )
    _c, filas, _a = _leer("x.html", datos)
    assert [fila["a"] for fila in filas] == ["uno\ndos", "x\ny", "lista\nuno\ndos"]


def test_html_select_input_e_img_alt_llegan_con_valor():
    datos = (
        b"<table><tr><th>a</th><th>b</th><th>c</th><th>d</th><th>e</th></tr>"
        b'<tr><td><select><option value="1">Uno</option>'
        b"<option selected>Dos</option></select></td>"
        b'<td><input value="valor"></td>'
        b'<td><img alt="foto producto"></td>'
        b'<td><input type="checkbox" checked></td>'
        b"<td><select multiple><option selected>Uno</option>"
        b"<option selected>Dos</option></select></td></tr></table>"
    )
    _c, filas, avisos = _leer("x.html", datos)
    assert filas == [
        {
            "a": "Dos",
            "b": "valor",
            "c": "foto producto",
            "d": "sí",
            "e": "Uno, Dos",
        }
    ]
    assert any("controles de formulario" in aviso for aviso in avisos), avisos
    assert any("texto alternativo" in aviso for aviso in avisos), avisos


def test_html_select_sin_marcada_llega_la_primera():
    datos = (
        b"<table><tr><th>a</th></tr><tr><td><select>"
        b"<option>Uno</option><option>Dos</option></select></td></tr></table>"
    )
    _c, filas, _a = _leer("x.html", datos)
    assert filas == [{"a": "Uno"}]


def test_html_unica_fila_vacia_avisada():
    datos = b"<table><tr><th>a</th><th>b</th></tr><tr><td></td><td></td></tr></table>"
    _c, filas, avisos = _leer("x.html", datos)
    assert filas == []
    assert any("última fila venía vacía" in aviso for aviso in avisos), avisos


def test_html_recorte_multilinea_avisado():
    datos = b"<table><tr><th>a</th></tr><tr><td>\n  linea1\n  linea2\n</td></tr></table>"
    _c, filas, avisos = _leer("x.html", datos)
    assert filas == [{"a": "linea1\n  linea2"}]
    assert any("recortado" in aviso for aviso in avisos), avisos


def test_html_titulo_caption_avisado():
    datos = b"<table><caption>Ventas 2026</caption><tr><th>a</th></tr><tr><td>1</td></tr></table>"
    _c, filas, avisos = _leer("x.html", datos)
    assert filas == [{"a": "1"}]
    assert any("Ventas 2026" in aviso for aviso in avisos), avisos


# ------------------------------------------- 9. Binario y conjuntos


def test_binario_anidado_sin_repr_de_python():
    _c, filas, avisos = _leer("x.yaml", b"- detalle: {foto: !!binary //8=}\n")
    assert json.loads(filas[0]["detalle"]) == {"foto": "0xffff"}
    assert "b'" not in filas[0]["detalle"]
    assert any("hexadecimal" in aviso for aviso in avisos), avisos


def test_binario_que_es_texto_avisado():
    _c, filas, avisos = _leer("x.yaml", b"- a: !!binary aG9sYQ==\n")
    assert filas == [{"a": "hola"}]
    assert any("binario que era texto" in aviso for aviso in avisos), avisos
    _c, filas, avisos = _leer("x.yaml", b"- detalle: {foto: !!binary aG9sYQ==}\n")
    assert json.loads(filas[0]["detalle"]) == {"foto": "hola"}
    assert any("binario que era texto" in aviso for aviso in avisos), avisos


def test_yaml_set_llega_como_lista_ordenada_avisada():
    _c, filas, avisos = _leer("x.yaml", b"- a: !!set {uno: null, dos: null}\n")
    assert json.loads(filas[0]["a"]) == ["dos", "uno"]
    assert any("conjunto" in aviso for aviso in avisos), avisos
    _c, filas, avisos = _leer("x.yaml", b"- detalle: !!set {uno: null}\n")
    assert json.loads(filas[0]["detalle"]) == ["uno"]
    assert any("conjunto" in aviso for aviso in avisos), avisos


def test_avro_binario_anidado_sin_repr():
    esquema = {
        "type": "record",
        "name": "R",
        "fields": [
            {"name": "a", "type": "bytes"},
            {"name": "b", "type": {"type": "array", "items": "bytes"}},
        ],
    }
    _c, filas, avisos = _leer("x.avro", _avro(esquema, [{"a": b"hola", "b": [b"\xff"]}]))
    assert filas[0]["a"] == "hola"
    assert json.loads(filas[0]["b"]) == ["0xff"]
    assert any("binario que era texto" in aviso for aviso in avisos), avisos
    assert any("hexadecimal" in aviso for aviso in avisos), avisos


# ------------------------------------------------- 10. Ancho fijo


def test_ancho_fijo_texto_fuera_de_la_definicion_avisado():
    opciones = {
        "columnas_ancho_fijo": [
            {"nombre": "nombre", "desde": 1, "hasta": 6},
            {"nombre": "codigo", "desde": 7, "hasta": 11},
        ]
    }
    _c, filas, avisos = _leer("x.dat", b"ANA   12345EXTRA\nLUIS  67890MAS\n", opciones)
    assert filas[0]["codigo"] == "12345"
    assert any(
        "fuera de las columnas definidas" in aviso and "EXTRA" in aviso for aviso in avisos
    ), avisos


def test_ancho_fijo_hueco_entre_columnas_avisado_y_espacios_no():
    opciones = {
        "columnas_ancho_fijo": [
            {"nombre": "a", "desde": 1, "hasta": 3},
            {"nombre": "b", "desde": 9, "hasta": 12},
        ]
    }
    _c, _f, avisos = _leer("x.dat", b"ANA 123 LUIS\n", opciones)
    assert any("fuera de las columnas" in aviso for aviso in avisos), avisos
    _c, _f, avisos = _leer("x.dat", b"ANA     LUIS\n", opciones)
    assert not any("fuera de las columnas" in aviso for aviso in avisos), avisos


# -------------------------------------- 11. CSV blanco y tras comilla


def test_csv_lineas_en_blanco_avisadas():
    _c, filas, avisos = _leer("x.csv", b"a,b\n1,2\n\n3,4\n")
    assert len(filas) == 2
    assert any("línea en blanco" in aviso for aviso in avisos), avisos
    _c, _f, avisos = _leer("x.csv", b"a,b\n1,2\n")
    assert not any("en blanco" in aviso for aviso in avisos), avisos


def test_csv_basura_tras_comilla_conservada_y_avisada():
    _c, filas, avisos = _leer("x.csv", b'a,b\n"x"basura,2\n')
    assert filas == [{"a": "xbasura", "b": "2"}]
    assert any("tras la comilla" in aviso for aviso in avisos), avisos
    _c, filas, avisos = _leer("x.tsv", b'a\tb\n"x"basura\t2\n')
    assert filas == [{"a": "xbasura", "b": "2"}]
    assert any("tras la comilla" in aviso for aviso in avisos), avisos


# ------------------------------------------------------- Informes


def _tabla_informe(filas, con_base=False):
    columnas = [Columna("grupo", "texto"), Columna("importe", "numero")]
    if con_base:
        columnas.append(Columna("base", "numero"))
    return Tabla(tuple(columnas), filas)


def test_informe_porcentaje_total_no_desborda_a_cero_ni_total_vacio():
    tabla = _tabla_informe([{"grupo": "a", "importe": 1e308}, {"grupo": "b", "importe": 1e308}])
    informe, avisos, total = calcular_informe(tabla, ("grupo",), "porcentaje_total", "importe")
    assert [fila["importe (% del total)"] for fila in informe.filas] == [50, 50]
    assert total == 100
    assert avisos == ()


def test_informe_porcentaje_total_general_no_desborda():
    tabla = _tabla_informe(
        [
            {"grupo": "a", "importe": 1e308, "base": 1e308},
            {"grupo": "b", "importe": 1e308, "base": 1e308},
        ],
        con_base=True,
    )
    informe, _avisos, total = calcular_informe(tabla, ("grupo",), "porcentaje", "importe", "base")
    assert [fila["importe como % de base"] for fila in informe.filas] == [100, 100]
    assert total == 100


def test_informe_media_y_mediana_enormes_no_son_infinito():
    tabla = _tabla_informe([{"grupo": "a", "importe": 1e308}, {"grupo": "a", "importe": 1e308}])
    for medida, columna in (("media", "media de importe"), ("mediana", "mediana de importe")):
        informe, avisos, total = calcular_informe(tabla, ("grupo",), medida, "importe")
        assert informe.filas[0][columna] == total
        assert total is not None and total > 0
        assert avisos == ()


def test_informe_total_que_no_cabe_queda_vacio_con_aviso():
    tabla = _tabla_informe(
        [
            {"grupo": "a", "importe": 1e308, "base": 1e-308},
            {"grupo": "b", "importe": 1, "base": 1},
        ],
        con_base=True,
    )
    _informe, avisos, total = calcular_informe(tabla, ("grupo",), "porcentaje", "importe", "base")
    assert total is None
    assert any("total general" in aviso for aviso in avisos), avisos


def test_informe_sumar_grupo_desbordado_total_no_es_parcial():
    tabla = _tabla_informe(
        [
            {"grupo": "a", "importe": 1.5e308},
            {"grupo": "a", "importe": 1.5e308},
            {"grupo": "b", "importe": 5},
        ]
    )
    informe, avisos, total = calcular_informe(tabla, ("grupo",), "sumar", "importe")
    filas = {fila["grupo"]: fila["total de importe"] for fila in informe.filas}
    assert filas["a"] is None
    assert total is None
    assert any("total" in aviso for aviso in avisos), avisos


def test_version_01124():
    assert __version__ == "0.11.104"
