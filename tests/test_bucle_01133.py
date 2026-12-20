"""Bucle 0.11.35: formatos, banco y servidor sin pérdidas mudas."""

import io
import re
import shutil
import sqlite3
import zipfile
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from etlmaster import __version__
from etlmaster.api import _ip_cliente, crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.banco import (
    CableBanco,
    ErrorPiezaBanco,
    PiezaBanco,
    codigo_r_generado,
    ejecutar_pieza,
)
from etlmaster.banco_fase2 import codigo_r_fase2, ejecutar_fase2
from etlmaster.formatos import (
    escribir_avro,
    escribir_csv,
    escribir_ods,
    escribir_tsv,
    leer_archivo_con_avisos,
)
from etlmaster.persistencia import crear_repositorio
from etlmaster.programacion import Horario, proxima_ejecucion, zona_sistema
from etlmaster.r_externo import MotorRscript, validar_codigo_r_editado
from etlmaster.servidor import ErrorServidor, GestorServidor
from etlmaster.tipos import Columna, Tabla


def test_version():
    assert __version__ == "0.11.122"


def _tabla(columnas, filas):
    return Tabla(tuple(Columna(n, t) for n, t in columnas), filas)


def _entrada(columnas, filas):
    return [
        {
            "cable": CableBanco(id="c", proyecto_id="p", origen_id="o", destino_id="g"),
            "origen_id": "o",
            "resultado": {
                "tabla": {
                    "columnas": [{"nombre": n, "tipo": t} for n, t in columnas],
                    "filas": filas,
                }
            },
        }
    ]


def _pieza(tipo, parametros):
    return PiezaBanco(id="g", proyecto_id="p", tipo=tipo, nombre=tipo, parametros=parametros)


def _ejecutar(tipo, parametros, columnas, filas, contexto=None):
    """Resultado de la pieza, también el parcial que viaja en el error."""
    try:
        return ejecutar_pieza(_pieza(tipo, parametros), _entrada(columnas, filas), contexto)
    except ErrorPiezaBanco as fallo:
        assert fallo.datos, str(fallo)
        return fallo.datos


# -- Formatos ---------------------------------------------------------------


@pytest.mark.parametrize("codigo", ["USD", "CHF", "JPY", "SEK"])
def test_xlsx_moneda_codigo_sin_comillas_no_es_fecha(codigo):
    from openpyxl import Workbook

    libro = Workbook()
    hoja = libro.active
    hoja.append(["importe"])
    hoja.append([1234.5])
    hoja["A2"].number_format = f"#,##0.00 {codigo}"
    destino = io.BytesIO()
    libro.save(destino)
    _columnas, filas, avisos = leer_archivo_con_avisos("x.xlsx", destino.getvalue())
    assert filas == [{"importe": f"1.234,50 {codigo}"}], filas
    assert any(f"moneda ({codigo})" in aviso for aviso in avisos), avisos


def _xlsx_rehecho(transforma):
    from openpyxl import Workbook

    libro = Workbook()
    hoja = libro.active
    hoja.append(["a", "b"])
    hoja.append([1, 2])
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


def test_xlsx_filas_finales_solo_en_dimension_avisan():
    datos = _xlsx_rehecho(
        lambda x: re.sub(rb'<dimension ref="[^"]*"\s*/>', b'<dimension ref="A1:B5"/>', x)
    )
    _columnas, filas, avisos = leer_archivo_con_avisos("x.xlsx", datos)
    assert filas == [{"a": 1, "b": 2}]
    assert any("últimas 3 filas" in aviso and "vacías" in aviso for aviso in avisos), avisos


def test_xlsx_filas_finales_sin_celdas_avisan():
    datos = _xlsx_rehecho(
        lambda x: x.replace(b"</sheetData>", b'<row r="3"/><row r="4"/><row r="5"/></sheetData>')
    )
    _columnas, filas, avisos = leer_archivo_con_avisos("x.xlsx", datos)
    assert filas == [{"a": 1, "b": 2}]
    assert any("últimas 3 filas" in aviso and "vacías" in aviso for aviso in avisos), avisos


def test_xlsx_dimension_enorme_avisa_sin_cargar_ni_rechazar():
    datos = _xlsx_rehecho(
        lambda x: re.sub(rb'<dimension ref="[^"]*"\s*/>', b'<dimension ref="A1:XFD1048576"/>', x)
    )
    _columnas, filas, avisos = leer_archivo_con_avisos("x.xlsx", datos)
    assert filas == [{"a": 1, "b": 2}]
    assert any("1.048.576" in aviso for aviso in avisos), avisos


@pytest.mark.parametrize("tipo", ["numero", "porcentaje", "duracion"])
@pytest.mark.parametrize("escritor", [escribir_avro, escribir_ods])
def test_avro_ods_entero_mayor_2_53_rechazo_llano(tipo, escritor):
    tabla = _tabla([("v", tipo)], [{"v": 2**53 + 1}])
    with pytest.raises(ValueError, match="demasiado grande|15 dígitos") as fallo:
        escritor(tabla)
    assert "CSV" in str(fallo.value)


@pytest.mark.parametrize("escritor", [escribir_avro, escribir_ods])
def test_avro_ods_entero_grande_en_entero_sigue_cabiendo(escritor):
    tabla = _tabla([("v", "entero")], [{"v": 2**53 + 1}])
    assert escritor(tabla)


def test_bc3_half_up_y_fantasmas_y_medicion_sin_casa_avisan():
    bc3 = (
        b"~V|empresa|FIEBDC-3/2020|\n"
        b"~C|OBRA##||Obra|0|\n"
        b"~C|CAP#||Cap|0|\n"
        b"~C|P1|ud|Partida|2.345|\n"
        b"~D|CAP#|P1\\1\\1\\FANTASMA\\1\\2|\n"
        b"~D|PADRE_FANTASMA|P1\\1\\1|\n"
        b"~M|CAP#\\P1||10|\n"
        b"~M|OTRO\\P1||99|\n"
        b"~M|SIN_CASA||7|\n"
        b"~T|TEXTO_FANTASMA|Descripcion huerfana|\n"
    )
    _columnas, filas, avisos = leer_archivo_con_avisos("x.bc3", bc3)
    partida = next(f for f in filas if f["codigo"] == "P1" and f["codigo_padre"] == "CAP#")
    assert partida["importe"] == "2.35"  # HALF_UP, no HALF_EVEN (2.34)
    texto = " ".join(avisos)
    assert "FANTASMA" in texto and "PADRE_FANTASMA" in texto, avisos
    assert "TEXTO_FANTASMA" in texto, avisos
    assert "medicion" in texto.lower() and "2" in texto, avisos


def test_sqlite_inf_llega_texto_y_avisado(tmp_path):
    ruta = tmp_path / "x.db"
    with sqlite3.connect(ruta) as conexion:
        conexion.execute("CREATE TABLE d (v REAL)")
        conexion.execute("INSERT INTO d VALUES (9e999), (-9e999), (1.5)")
    _columnas, filas, avisos = leer_archivo_con_avisos("x.db", ruta.read_bytes())
    assert filas == [{"v": "inf"}, {"v": "-inf"}, {"v": 1.5}]
    assert any("2 valores" in aviso and "infinito" in aviso for aviso in avisos), avisos


@pytest.mark.parametrize("escritor", [escribir_csv, escribir_tsv])
@pytest.mark.parametrize("control", ["\x00", "\x01", "\x0b", "\x7f"])
def test_csv_tsv_controles_rechazo_al_escribir(escritor, control):
    tabla = _tabla([("v", "texto")], [{"v": f"a{control}b"}])
    with pytest.raises(ValueError, match="carácter de control"):
        escritor(tabla)


@pytest.mark.parametrize("escritor", [escribir_csv, escribir_tsv])
def test_csv_tsv_tab_y_salto_siguen_valiendo(escritor):
    tabla = _tabla([("v", "texto")], [{"v": "a\tb\nc"}])
    assert b"a\tb" in escritor(tabla)


def test_html_grupos_y_col_ocultos_aviso_cuentas():
    datos = (
        b"<table><colgroup><col><col hidden span=2></colgroup>"
        b"<thead hidden><tr><th>a</th><th>b</th><th>c</th></tr></thead>"
        b"<tbody hidden><tr><td>1</td><td>2</td><td>3</td></tr>"
        b"<tr><td>4</td><td>5</td><td>6</td></tr></tbody>"
        b"<tfoot hidden><tr><td>t</td><td>t</td><td>t</td></tr></tfoot></table>"
    )
    _columnas, filas, avisos = leer_archivo_con_avisos("x.html", datos)
    assert len(filas) == 2
    texto = " ".join(avisos)
    assert "3 filas ocultas" in texto, avisos
    assert "2 columnas ocultas" in texto, avisos
    assert "1 fila de pie" in texto and "oculta" in texto, avisos


# -- Banco ------------------------------------------------------------------


def test_filtrar_fecha_hora_por_instante():
    columnas = [("cuando", "fecha_hora")]
    filas = [
        {"cuando": "2026-02-05T10:00:00+01:00"},  # 09:00Z
        {"cuando": "2026-02-05T11:00:00+01:00"},  # 10:00Z
    ]
    salida = _ejecutar(
        "filtrar",
        {"columna": "cuando", "operador": "mayor", "valor": "2026-02-05T09:30:00Z"},
        columnas,
        filas,
    )
    assert salida["tabla"]["filas"] == (filas[1],)
    salida = _ejecutar(
        "filtrar",
        {"columna": "cuando", "operador": "menor_igual", "valor": "2026-02-05T09:30:00Z"},
        columnas,
        filas,
    )
    assert salida["tabla"]["filas"] == (filas[0],)


@pytest.mark.parametrize(
    ("tipo_grupo", "valores"),
    [
        ("fecha", ["05/02/2026", "2026-02-05", "06/02/2026", "2026-02-06"]),
        ("numero", ["1", "1.0", "2", "02"]),
    ],
)
def test_comparar_grupos_canonicos(tipo_grupo, valores):
    filas = [
        {"g": valor, "v": numero} for valor, numero in zip(valores, [10, 20, 30, 50], strict=True)
    ]
    salida = _ejecutar(
        "comparar_grupos",
        {"columna_grupo": "g", "columna_valor": "v"},
        [("g", tipo_grupo), ("v", "numero")],
        filas,
    )
    assert [f["filas"] for f in salida["tabla"]["filas"]] == [2, 2]
    assert salida["cifra"]["diferencia"] == 25
    # El grupo elegido con la otra escritura también encuentra su grupo.
    salida = _ejecutar(
        "comparar_grupos",
        {"columna_grupo": "g", "columna_valor": "v", "grupo_a": valores[1], "grupo_b": valores[3]},
        [("g", tipo_grupo), ("v", "numero")],
        filas,
    )
    assert salida["cifra"]["filas_usadas"] == 4


def test_contingencia_grupos_canonicos():
    filas = [
        {"f": "05/02/2026", "c": "1"},
        {"f": "2026-02-05", "c": "1.0"},
        {"f": "06/02/2026", "c": "2"},
        {"f": "2026-02-06", "c": "02"},
    ] * 3
    salida = _ejecutar(
        "contingencia",
        {"columna_filas": "f", "columna_columnas": "c"},
        [("f", "fecha"), ("c", "numero")],
        filas,
    )
    matriz = salida["tabla"]["filas"]
    assert len(matriz) == 3  # dos fechas + total
    assert matriz[0]["total"] == 6 and matriz[1]["total"] == 6
    assert salida["cifra"]["grados_libertad"] == 1


@pytest.mark.parametrize(
    ("tipo_grupo", "valores"),
    [
        ("fecha", ["05/02/2026", "2026-02-05", "06/02/2026", "2026-02-06"]),
        ("numero", ["1", "1.0", "2", "02"]),
    ],
)
def test_caja_grupos_canonicos(tipo_grupo, valores):
    filas = [
        {"g": valor, "v": numero} for valor, numero in zip(valores, [10, 20, 30, 50], strict=True)
    ]
    salida = _ejecutar(
        "grafico_investigacion",
        {"tipo_investigacion": "caja_grupo", "columna_grupo": "g", "columna_y": "v"},
        [("g", tipo_grupo), ("v", "numero")],
        filas,
    )
    assert [f["filas usadas"] for f in salida["tabla"]["filas"]] == [2, 2]
    assert len(salida["grafico"]["cajas"]) == 2


@pytest.mark.parametrize(
    ("tipo", "valores", "prevision"),
    [
        ("duracion", ["7:30", "8:00", "8:30", "9:00"], 570),
        ("porcentaje", ["10 %", "20 %", "30 %", "40 %"], 50),
    ],
)
def test_serie_prevision_conserva_tipo_duracion_porcentaje(tipo, valores, prevision):
    filas = [{"t": i + 1, "v": valor} for i, valor in enumerate(valores)]
    salida = _ejecutar(
        "serie_temporal",
        {
            "columna_tiempo": "t",
            "columna_valor": "v",
            "periodo_estacional": 0,
            "pasos_prevision": 1,
        },
        [("t", "entero"), ("v", tipo)],
        filas,
    )
    tipos = {c["nombre"]: c["tipo"] for c in salida["tabla"]["columnas"]}
    assert tipos["v"] == tipo and tipos["previsión"] == tipo
    assert salida["tabla"]["filas"][-1]["previsión"] == prevision


def test_grafico_serie_prevision_duracion_porcentaje():
    salida = _ejecutar(
        "grafico_investigacion",
        {
            "tipo_investigacion": "serie_prevision",
            "columna_x": "t",
            "columna_y": "v",
            "columna_prevision": "p",
        },
        [("t", "entero"), ("v", "duracion"), ("p", "porcentaje")],
        [{"t": 1, "v": "7:30", "p": ""}, {"t": 2, "v": "", "p": "28,5 %"}],
    )
    puntos = {(p["serie"], p["y"]) for p in salida["grafico"]["puntos"]}
    assert ("valor", 450) in puntos and ("previsión", 28.5) in puntos


def test_codigo_r_texto_huecos_escapa_porcentaje_y_orden_plantilla():
    codigo = codigo_r_generado(
        _pieza(
            "texto_huecos",
            {
                "plantilla": "{y} % y {x} % otra vez {y}",
                "huecos": [{"nombre": "x"}, {"nombre": "y"}],
            },
        )
    )
    assert 'sprintf("%s %% y %s %% otra vez %s", cifra_y, cifra_x, cifra_y)' in codigo


@pytest.mark.skipif(shutil.which("Rscript") is None, reason="sin R en este equipo")
def test_mcnemar_orientacion_tabla():
    filas = (
        [{"a": "no", "d": "sí"}] * 7
        + [{"a": "sí", "d": "no"}] * 2
        + [{"a": "sí", "d": "sí"}] * 3
        + [{"a": "no", "d": "no"}] * 4
    )
    salida = ejecutar_fase2(
        _tabla([("a", "texto"), ("d", "texto")], filas),
        "mcnemar",
        {"columna_antes": "a", "columna_despues": "d", "valor_exito": "sí"},
        MotorRscript(),
    )
    assert salida["estado"] == "al_dia", salida
    cuentas = {(f["antes"], f["despues"]): f["filas"] for f in salida["tabla"]["filas"]}
    assert cuentas == {("no", "no"): 4, ("no", "sí"): 7, ("sí", "no"): 2, ("sí", "sí"): 3}


@pytest.mark.parametrize(
    ("tipo", "parametros"),
    [
        ("arima", {"columna_valor": "v", "pasos_prevision": 2.5}),
        ("arima", {"columna_valor": "v", "periodo_estacional": 1.5}),
        ("clustering", {"columnas": ["x"], "numero_segmentos": 2.5}),
        ("control_proceso", {"columna_valor": "v", "tamano_subgrupo": 1.5}),
        ("muestra_auditoria", {"poblacion": 100.5}),
        ("muestra_auditoria", {"errores_encontrados": 0.5}),
        (
            "random_forest",
            {"columna_respuesta": "y", "columnas_predictoras": ["x"], "numero_arboles": 10.5},
        ),
        (
            "mediacion",
            {"columna_x": "x", "columna_mediadora": "m", "columna_y": "y", "repeticiones": 100.5},
        ),
    ],
)
def test_fase2_parametros_enteros_rechazan_fraccion(tipo, parametros):
    with pytest.raises(ValueError, match="entero"):
        codigo_r_fase2(tipo, parametros)


# -- Servidor ---------------------------------------------------------------


def test_accion_admin_desactivar_respeta_en_uso_y_copia(tmp_path):
    gestor = GestorServidor(tmp_path / "servidor", iniciar_programadores=False,
                       registro_abierto=True)  # apertura expresa
    admin, _token = gestor.registrar("ana@ejemplo.es", "frase larga segura", "127.0.0.1")
    otra, _token2 = gestor.registrar("luis@ejemplo.es", "frase larga segura", "127.0.0.1")
    with gestor.cuenta_en_uso(otra), pytest.raises(ErrorServidor) as fallo:
        gestor.accion_admin(admin, otra.correo, activa=False, cuota_mb=10)
    assert fallo.value.codigo == 409
    with gestor._cuenta_para_copia(otra), pytest.raises(ErrorServidor) as fallo:
        gestor.accion_admin(admin, otra.correo, activa=False)
    assert fallo.value.codigo == 409
    cuenta = gestor.cuenta_por_correo(otra.correo)
    assert cuenta.activa is True
    assert cuenta.cuota_mb != 10  # nada a medias


def test_x_forwarded_for_ultimo_salto_no_confiable(monkeypatch):
    monkeypatch.setenv("ETLMASTER_PROXIES_CONFIABLES", "10.0.0.1, 192.168.0.0/24")
    peticion = SimpleNamespace(
        client=SimpleNamespace(host="10.0.0.1"),
        headers={"x-forwarded-for": "1.2.3.4, 203.0.113.7"},
        url=SimpleNamespace(scheme="http"),
    )
    # 1.2.3.4 lo pudo inventar 203.0.113.7: manda el último salto que
    # no es proxy de confianza, no el primero de la cadena.
    assert _ip_cliente(peticion) == "203.0.113.7"
    peticion.headers["x-forwarded-for"] = "203.0.113.7, 192.168.0.55, 10.0.0.1"
    assert _ip_cliente(peticion) == "203.0.113.7"
    peticion.headers["x-forwarded-for"] = "basura, 203.0.113.7"
    assert _ip_cliente(peticion) == "203.0.113.7"


def test_json_anidado_recursion_422_llano(tmp_path):
    servicio = Servicio(crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db"))
    cliente = TestClient(crear_app(servicio), raise_server_exceptions=False)
    cuerpo = '{"nombre":' + "[" * 20000 + "]" * 20000 + ',"descripcion":""}'
    respuesta = cliente.post(
        "/api/proyectos", content=cuerpo.encode(), headers={"content-type": "application/json"}
    )
    assert respuesta.status_code == 422, respuesta.text
    assert "anidado" in respuesta.text


@pytest.mark.parametrize(
    "funcion",
    [
        "capture.output",
        "bitmap",
        "cairo_pdf",
        "cairo_ps",
        "tar",
        "untar",
        "zip",
        "unzip",
        "savePlot",
        "dev2bitmap",
        "X11",
        "win.metafile",
        "pictex",
        "setEPS",
    ],
)
def test_seguridad_r_dispositivos_y_archivos(funcion):
    with pytest.raises(ValueError):
        validar_codigo_r_editado(f"{funcion}()\nresultado <- datos")


def test_tz_posix_primavera_0230_cae_0330(monkeypatch):
    monkeypatch.setenv("TZ", "CET-1CEST,M3.5.0,M10.5.0/3")
    zona = zona_sistema()
    instante = proxima_ejecucion(
        Horario("diaria", 2, 30), datetime(2026, 3, 28, 12, tzinfo=UTC), zona
    )
    local = instante.astimezone(zona)
    assert (local.day, local.hour, local.minute) == (29, 3, 30)
    assert local.utcoffset() == timedelta(hours=2)
    # Otoño: la primera de las dos 02:30 (con horario de verano).
    instante = proxima_ejecucion(
        Horario("diaria", 2, 30), datetime(2026, 10, 24, 12, tzinfo=UTC), zona
    )
    local = instante.astimezone(zona)
    assert (local.day, local.hour, local.minute) == (25, 2, 30)
    assert local.utcoffset() == timedelta(hours=2)
