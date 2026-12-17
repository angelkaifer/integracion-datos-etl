"""Bucle 0.11.35: código R por tipo canónico, columnas vacías y servidor."""

import io
import re
import shutil
import subprocess
import zipfile

import pytest

from etlmaster import __version__
from etlmaster.banco import PiezaBanco, codigo_r_generado, es_codigo_tocado
from etlmaster.formatos import escribir_ods, leer_archivo_con_avisos
from etlmaster.r_externo import validar_codigo_r_editado
from etlmaster.tipos import Columna, Tabla


def test_version():
    assert __version__ == "0.11.104"


def _pieza(tipo, parametros):
    return PiezaBanco(id="g", proyecto_id="p", tipo=tipo, nombre=tipo, parametros=parametros)


def _corre_r(tmp_path, datos_r, codigo, salida="print(resultado)"):
    ruta = tmp_path / "guion.R"
    ruta.write_text(
        "pdf(NULL)\n" + datos_r + "\n" + codigo + "\n" + salida + "\n", encoding="utf-8"
    )
    proceso = subprocess.run(["Rscript", str(ruta)], capture_output=True, text=True, timeout=120)
    assert proceso.returncode == 0, proceso.stdout + proceso.stderr
    return proceso.stdout


sin_r = pytest.mark.skipif(shutil.which("Rscript") is None, reason="sin R en este equipo")

# -- Código R generado: grupos por tipo canónico -----------------------------


@sin_r
@pytest.mark.parametrize(
    ("tipo_grupo", "valores", "grupo_a", "grupo_b"),
    [
        (
            "fecha",
            ["05/02/2026", "2026-02-05", "5/2/2026", "06/02/2026", "2026-02-06", "6/2/2026"],
            "2026-02-05",
            "06/02/2026",
        ),
        ("numero", ["1", "1.0", "01", "2", "02", "2.0"], "1.0", "02"),
    ],
)
def test_r_comparar_grupos_canonicos(tmp_path, tipo_grupo, valores, grupo_a, grupo_b):
    datos = (
        "datos <- data.frame(g=c("
        + ",".join(f'"{v}"' for v in valores)
        + "), v=c(10,20,30,40,50,60), stringsAsFactors=FALSE)"
    )
    codigo = codigo_r_generado(
        _pieza(
            "comparar_grupos",
            {"columna_grupo": "g", "columna_valor": "v", "grupo_a": grupo_a, "grupo_b": grupo_b},
        ),
        tipos={"g": tipo_grupo, "v": "numero"},
    )
    salida = _corre_r(
        tmp_path,
        datos,
        codigo,
        'cat("FILAS", resultado$tabla$filas, "DIF", resultado$cifra[["diferencia"]], "\\n")',
    )
    assert "FILAS 3 3 DIF 30" in salida, salida


@sin_r
def test_r_comparar_texto_no_funde_codigos(tmp_path):
    # En texto «001» y «1» son códigos distintos: el R generado con el
    # tipo conocido no los funde, como la pieza.
    datos = (
        'datos <- data.frame(g=c("001","001","001","1","1","1"), '
        "v=c(10,20,30,40,50,60), stringsAsFactors=FALSE)"
    )
    codigo = codigo_r_generado(
        _pieza(
            "comparar_grupos",
            {"columna_grupo": "g", "columna_valor": "v", "grupo_a": "001", "grupo_b": "1"},
        ),
        tipos={"g": "texto", "v": "numero"},
    )
    salida = _corre_r(tmp_path, datos, codigo, 'cat("FILAS", resultado$tabla$filas, "\\n")')
    assert "FILAS 3 3" in salida, salida


@sin_r
def test_r_comparar_auto_sin_tipo_conocido(tmp_path):
    # Sin tipos (código pedido sin tabla conectada) la forma fecha se
    # reconoce y se funde; los códigos «001»/«1» no se funden.
    datos = (
        'datos <- data.frame(g=c("05/02/2026","2026-02-05","5/2/2026",'
        '"06/02/2026","2026-02-06","6/2/2026"), v=c(10,20,30,40,50,60), '
        "stringsAsFactors=FALSE)"
    )
    codigo = codigo_r_generado(
        _pieza(
            "comparar_grupos",
            {
                "columna_grupo": "g",
                "columna_valor": "v",
                "grupo_a": "05/02/2026",
                "grupo_b": "06/02/2026",
            },
        )
    )
    salida = _corre_r(tmp_path, datos, codigo, 'cat("FILAS", resultado$tabla$filas, "\\n")')
    assert "FILAS 3 3" in salida, salida
    datos = (
        'datos <- data.frame(g=c("001","001","001","1","1","1"), '
        "v=c(10,20,30,40,50,60), stringsAsFactors=FALSE)"
    )
    codigo = codigo_r_generado(
        _pieza(
            "comparar_grupos",
            {"columna_grupo": "g", "columna_valor": "v", "grupo_a": "001", "grupo_b": "1"},
        )
    )
    salida = _corre_r(tmp_path, datos, codigo, 'cat("FILAS", resultado$tabla$filas, "\\n")')
    assert "FILAS 3 3" in salida, salida


@sin_r
@pytest.mark.parametrize(
    ("tipo_valor", "valores"),
    [
        ("porcentaje", ["10 %", "20 %", "30 %", "40 %", "50 %", "60 %"]),
        ("duracion", ["7:00", "7:30", "8:00", "8:30", "9:00", "9:30"]),
    ],
)
def test_r_comparar_valor_porcentaje_duracion(tmp_path, tipo_valor, valores):
    datos = (
        'datos <- data.frame(g=c("a","a","a","b","b","b"), v=c('
        + ",".join(f'"{v}"' for v in valores)
        + "), stringsAsFactors=FALSE)"
    )
    codigo = codigo_r_generado(
        _pieza(
            "comparar_grupos",
            {"columna_grupo": "g", "columna_valor": "v", "grupo_a": "a", "grupo_b": "b"},
        ),
        tipos={"g": "texto", "v": tipo_valor},
    )
    salida = _corre_r(
        tmp_path,
        datos,
        codigo,
        'cat("FILAS", resultado$tabla$filas, "MEDIAS", resultado$tabla$media, "\\n")',
    )
    esperado = (
        "FILAS 3 3 MEDIAS 20 50" if tipo_valor == "porcentaje" else "FILAS 3 3 MEDIAS 450 540"
    )
    assert esperado in salida, salida


@sin_r
def test_r_contingencia_grupos_canonicos(tmp_path):
    datos = (
        'datos <- data.frame(f=c("05/02/2026","2026-02-05","06/02/2026","2026-02-06",'
        '"05/02/2026","2026-02-06"), c=c("1","1.0","2","02","2","1"), '
        "stringsAsFactors=FALSE)"
    )
    codigo = codigo_r_generado(
        _pieza("contingencia", {"columna_filas": "f", "columna_columnas": "c"}),
        tipos={"f": "fecha", "c": "numero"},
    )
    salida = _corre_r(
        tmp_path,
        datos,
        codigo,
        'cat("DIM", nrow(resultado$tabla), ncol(resultado$tabla), "\\n"); print(resultado$tabla)',
    )
    assert "DIM 2 3" in salida, salida


@sin_r
def test_r_caja_grupos_canonicos_y_duracion(tmp_path):
    datos = (
        'datos <- data.frame(g=c("05/02/2026","2026-02-05","06/02/2026","2026-02-06"), '
        'v=c("7:30","8:00","8:30","9:00"), stringsAsFactors=FALSE)'
    )
    codigo = codigo_r_generado(
        _pieza(
            "grafico_investigacion",
            {"tipo_investigacion": "caja_grupo", "columna_grupo": "g", "columna_y": "v"},
        ),
        tipos={"g": "fecha", "v": "duracion"},
    )
    salida = _corre_r(
        tmp_path,
        datos,
        codigo,
        'cat("CAJAS", length(cajas$n), cajas$n, cajas$stats[3, ], "\\n")',
    )
    assert "CAJAS 2 2 2 465 525" in salida, salida


@sin_r
def test_r_agrupar_descriptivos_frecuencias_canonicos(tmp_path):
    datos = (
        'datos <- data.frame(g=c("05/02/2026","2026-02-05","06/02/2026","2026-02-06"), '
        "v=c(10,20,30,50), stringsAsFactors=FALSE)"
    )
    codigo = codigo_r_generado(
        _pieza("agrupar_resumir", {"agrupar_campos": ["g"], "medida": "contar"}),
        tipos={"g": "fecha", "v": "numero"},
    )
    salida = _corre_r(
        tmp_path, datos, codigo, 'cat("GRUPOS", nrow(resultado), resultado$Freq, "\\n")'
    )
    assert "GRUPOS 2 2 2" in salida, salida
    codigo = codigo_r_generado(
        _pieza("descriptivos", {"columna_valor": "v", "columna_grupo": "g"}),
        tipos={"g": "fecha", "v": "numero"},
    )
    salida = _corre_r(
        tmp_path, datos, codigo, 'cat("GRUPOS", nrow(resultado), resultado$media, "\\n")'
    )
    assert "GRUPOS 2 15 40" in salida, salida
    codigo = codigo_r_generado(_pieza("frecuencias", {"columna": "g"}), tipos={"g": "fecha"})
    salida = _corre_r(
        tmp_path, datos, codigo, 'cat("GRUPOS", nrow(resultado), resultado$filas, "\\n")'
    )
    assert "GRUPOS 2 2 2" in salida, salida


@sin_r
@pytest.mark.parametrize(
    ("tipo", "valores", "operador", "valor", "quedan"),
    [
        (
            "fecha_hora",
            ["2026-02-05T10:00:00+01:00", "2026-02-05T11:00:00+01:00"],
            "mayor",
            "2026-02-05T09:30:00Z",
            ["2026-02-05T11:00:00+01:00"],
        ),
        (
            "fecha_hora",
            ["2026-02-05T10:00:00+01:00", "2026-02-05T09:00:00Z", "2026-02-05T10:00:00Z"],
            "igual",
            "2026-02-05T09:00:00Z",
            ["2026-02-05T10:00:00+01:00", "2026-02-05T09:00:00Z"],
        ),
        (
            "fecha",
            ["05/02/2026", "2026-02-05", "06/02/2026"],
            "igual",
            "2026-02-05",
            ["05/02/2026", "2026-02-05"],
        ),
        (
            "fecha",
            ["05/02/2026", "2026-02-06", "04/02/2026"],
            "mayor",
            "05/02/2026",
            ["2026-02-06"],
        ),
        ("hora", ["9:30", "10:00", "09:45"], "mayor", "09:45", ["10:00"]),
        ("porcentaje", ["10 %", "30 %", "9 %"], "mayor", "20 %", ["30 %"]),
        ("duracion", ["7:30", "9:00", "8:00"], "mayor", "8:00", ["9:00"]),
        ("si_no", ["sí", "no", "SI", "true"], "igual", "sí", ["sí", "SI", "true"]),
        ("numero", ["1", "1.0", "01", "2"], "igual", "1.0", ["1", "1.0", "01"]),
        ("texto", ["001", "1", "01"], "igual", "1", ["1"]),
        (
            "email",
            ["Ana@Ejemplo.es", "luis@ejemplo.es"],
            "igual",
            "ana@ejemplo.es",
            ["Ana@Ejemplo.es"],
        ),
    ],
)
def test_r_filtrar_por_tipo(tmp_path, tipo, valores, operador, valor, quedan):
    datos = (
        "datos <- data.frame(v=c("
        + ",".join(f'"{v}"' for v in valores)
        + "), stringsAsFactors=FALSE)"
    )
    codigo = codigo_r_generado(
        _pieza("filtrar", {"columna": "v", "operador": operador, "valor": valor}),
        tipos={"v": tipo},
    )
    salida = _corre_r(
        tmp_path, datos, codigo, 'cat("QUEDAN", paste(resultado$v, collapse="|"), "\\n")'
    )
    assert f"QUEDAN {'|'.join(quedan)}" in salida, salida


@sin_r
def test_r_filtrar_fecha_hora_auto_sin_tipo(tmp_path):
    datos = (
        'datos <- data.frame(v=c("2026-02-05T10:00:00+01:00",'
        '"2026-02-05T11:00:00+01:00"), stringsAsFactors=FALSE)'
    )
    codigo = codigo_r_generado(
        _pieza(
            "filtrar",
            {"columna": "v", "operador": "mayor", "valor": "2026-02-05T09:30:00Z"},
        )
    )
    salida = _corre_r(
        tmp_path, datos, codigo, 'cat("QUEDAN", paste(resultado$v, collapse="|"), "\\n")'
    )
    assert "QUEDAN 2026-02-05T11:00:00+01:00" in salida, salida


def test_codigo_generado_con_tipos_no_es_tocado():
    pieza = _pieza(
        "comparar_grupos",
        {"columna_grupo": "g", "columna_valor": "v", "grupo_a": "a", "grupo_b": "b"},
    )
    con_tipos = codigo_r_generado(pieza, tipos={"g": "fecha", "v": "numero"})
    assert '"fecha"' in con_tipos
    guardada = _pieza(
        "comparar_grupos",
        {**pieza.parametros, "codigo_r_editado": con_tipos},
    )
    assert not es_codigo_tocado(guardada, tipos={"g": "fecha", "v": "numero"})
    # Y el generado sin tipos también se reconoce como no tocado.
    guardada_auto = _pieza(
        "comparar_grupos",
        {**pieza.parametros, "codigo_r_editado": codigo_r_generado(pieza)},
    )
    assert not es_codigo_tocado(guardada_auto, tipos={"g": "fecha", "v": "numero"})


def test_codigo_generado_canonico_pasa_validacion():
    for tipo, parametros in [
        (
            "comparar_grupos",
            {"columna_grupo": "g", "columna_valor": "v", "grupo_a": "a", "grupo_b": "b"},
        ),
        ("contingencia", {"columna_filas": "f", "columna_columnas": "c"}),
        ("filtrar", {"columna": "v", "operador": "mayor", "valor": "2026-02-05T09:30:00Z"}),
        ("agrupar_resumir", {"agrupar_campos": ["g"], "medida": "media", "campo_medida": "v"}),
        ("descriptivos", {"columna_valor": "v", "columna_grupo": "g"}),
        ("frecuencias", {"columna": "g"}),
    ]:
        validar_codigo_r_editado(
            codigo_r_generado(
                _pieza(tipo, parametros),
                tipos={"g": "fecha", "v": "duracion", "f": "fecha", "c": "numero"},
            )
        )


# -- Formatos: columnas vacías finales ----------------------------------------


def _xlsx_rehecho(transforma, filas=(("a", "b"), (1, 2))):
    from openpyxl import Workbook

    libro = Workbook()
    hoja = libro.active
    for fila in filas:
        hoja.append(list(fila))
    bufer = io.BytesIO()
    libro.save(bufer)
    salida = io.BytesIO()
    with (
        zipfile.ZipFile(io.BytesIO(bufer.getvalue())) as zin,
        zipfile.ZipFile(salida, "w", zipfile.ZIP_DEFLATED) as zout,
    ):
        for nombre in zin.namelist():
            datos = zin.read(nombre)
            if nombre == "xl/worksheets/sheet1.xml":
                datos = transforma(datos)
            zout.writestr(nombre, datos)
    return salida.getvalue()


def test_xlsx_columnas_vacias_finales_dimension_avisan():
    datos = _xlsx_rehecho(
        lambda x: re.sub(rb'<dimension ref="[^"]*"\s*/>', b'<dimension ref="A1:F2"/>', x)
    )
    columnas, filas, avisos = leer_archivo_con_avisos("x.xlsx", datos)
    assert columnas == ["a", "b"] and filas == [{"a": 1, "b": 2}]
    assert any("últimas 4 columnas" in aviso and "vacías" in aviso for aviso in avisos), avisos


def test_xlsx_dimension_columnas_enorme_avisa_sin_cargar():
    datos = _xlsx_rehecho(
        lambda x: re.sub(rb'<dimension ref="[^"]*"\s*/>', b'<dimension ref="A1:XFD2"/>', x)
    )
    columnas, filas, avisos = leer_archivo_con_avisos("x.xlsx", datos)
    assert columnas == ["a", "b"] and filas == [{"a": 1, "b": 2}]
    assert any("16.384" in aviso or "XFD" in aviso for aviso in avisos), avisos


def test_xlsx_celda_estilo_vacia_final_no_inventa_columnas():
    from openpyxl import Workbook
    from openpyxl.styles import Font

    libro = Workbook()
    hoja = libro.active
    hoja.append(["a", "b"])
    hoja.append([1, 2])
    hoja["E2"].font = Font(bold=True)
    bufer = io.BytesIO()
    libro.save(bufer)
    columnas, filas, avisos = leer_archivo_con_avisos("x.xlsx", bufer.getvalue())
    assert columnas == ["a", "b"] and filas == [{"a": 1, "b": 2}]
    assert any("últimas 3 columnas" in aviso and "vacías" in aviso for aviso in avisos), avisos


def test_xlsx_columna_con_nombre_o_datos_se_conserva():
    # Cabecera con nombre y datos vacíos: columna de verdad, se queda.
    datos = _xlsx_rehecho(lambda x: x, filas=(("a", "b", "c"), (1, 2, None)))
    columnas, _filas, avisos = leer_archivo_con_avisos("x.xlsx", datos)
    assert columnas == ["a", "b", "c"]
    assert not any("columnas" in aviso and "vacías" in aviso for aviso in avisos), avisos
    # Sin cabecera pero con datos: se queda renombrada.
    datos = _xlsx_rehecho(lambda x: x, filas=(("a", "b", None), (1, 2, 3)))
    columnas, filas, _avisos = leer_archivo_con_avisos("x.xlsx", datos)
    assert columnas == ["a", "b", "columna 3"] and filas[0]["columna 3"] == 3


def _ods_rehecho(transforma):
    datos = escribir_ods(
        Tabla((Columna("a", "texto"), Columna("b", "texto")), [{"a": "1", "b": "2"}])
    )
    salida = io.BytesIO()
    with (
        zipfile.ZipFile(io.BytesIO(datos)) as zin,
        zipfile.ZipFile(salida, "w", zipfile.ZIP_DEFLATED) as zout,
    ):
        for nombre in zin.namelist():
            contenido = zin.read(nombre)
            if nombre == "content.xml":
                contenido = transforma(contenido)
            zout.writestr(nombre, contenido)
    return salida.getvalue()


def test_ods_columnas_vacias_finales_avisan():
    datos = _ods_rehecho(
        lambda d: d.replace(
            b"</table:table-row>",
            b'<table:table-cell table:number-columns-repeated="3"/></table:table-row>',
        )
    )
    columnas, filas, avisos = leer_archivo_con_avisos("x.ods", datos)
    assert columnas == ["a", "b"] and filas == [{"a": "1", "b": "2"}]
    assert any("últimas 3 columnas" in aviso and "vacías" in aviso for aviso in avisos), avisos


def test_ods_filas_vacias_repetidas_finales_avisan():
    datos = _ods_rehecho(
        lambda d: d.replace(
            b"</table:table>",
            b'<table:table-row table:number-rows-repeated="5">'
            b'<table:table-cell table:number-columns-repeated="2"/>'
            b"</table:table-row></table:table>",
        )
    )
    _columnas, filas, avisos = leer_archivo_con_avisos("x.ods", datos)
    assert filas == [{"a": "1", "b": "2"}]
    assert any("últimas 5 filas" in aviso and "vacías" in aviso for aviso in avisos), avisos


def test_ods_resto_de_hoja_repetido_no_avisa():
    # LibreOffice repite el resto de la hoja (un millón de filas y miles
    # de columnas vacías): eso es el formato, no un aviso en cada ODS.
    datos = _ods_rehecho(
        lambda d: d.replace(
            b"</table:table-row>",
            b'<table:table-cell table:number-columns-repeated="16382"/></table:table-row>',
        ).replace(
            b"</table:table>",
            b'<table:table-row table:number-rows-repeated="1048574">'
            b'<table:table-cell table:number-columns-repeated="2"/>'
            b"</table:table-row></table:table>",
        )
    )
    columnas, filas, avisos = leer_archivo_con_avisos("x.ods", datos)
    assert columnas == ["a", "b"] and filas == [{"a": "1", "b": "2"}]
    assert not any("vacías" in aviso for aviso in avisos), avisos


def test_bc3_ciclo_descomposicion_avisa():
    bc3 = (
        b"~V|empresa|FIEBDC-3/2020|\n"
        b"~C|A#||A|0|\n"
        b"~C|B#||B|0|\n"
        b"~C|P1|ud|Partida|10|\n"
        b"~D|A#|B#\\1\\1\\P1\\1\\2|\n"
        b"~D|B#|A#\\1\\1|\n"
    )
    _columnas, _filas, avisos = leer_archivo_con_avisos("x.bc3", bc3)
    texto = " ".join(avisos)
    assert "ciclo" in texto.lower() and "A#" in texto and "B#" in texto, avisos
    # Autociclo: un concepto que se contiene a sí mismo.
    bc3 = b"~V|e|FIEBDC-3/2020|\n~C|A#||A|0|\n~D|A#|A#\\1\\1|\n"
    _columnas, _filas, avisos = leer_archivo_con_avisos("x.bc3", bc3)
    assert any("ciclo" in aviso.lower() for aviso in avisos), avisos


# -- Servidor ------------------------------------------------------------------


@pytest.mark.parametrize(
    "funcion",
    [
        "curlGetHeaders",
        "make.socket",
        "close.socket",
        "socketSelect",
        "dir.exists",
        "assignInNamespace",
        "assignInMyNamespace",
        "attachNamespace",
        "reg.finalizer",
        "setHook",
        "addTaskCallback",
        "Rprof",
        "Rprofmem",
        "readClipboard",
        "writeClipboard",
        "winDialog",
        "msgWindow",
        "history",
        "fixInNamespace",
        "debugonce",
        "undebug",
    ],
)
def test_seguridad_r_red_disco_y_namespace(funcion):
    with pytest.raises(ValueError):
        validar_codigo_r_editado(f"{funcion}()\nresultado <- datos")
