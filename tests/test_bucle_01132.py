"""Bucle 0.11.32: formatos, banco, Trabajo y servidor sin pérdidas mudas."""

import io
import shutil
import sqlite3
import zipfile
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from etlmaster import __version__
from etlmaster.api import _host_y_puerto, _ip_cliente, crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.banco import CableBanco, PiezaBanco, codigo_r_generado, ejecutar_pieza
from etlmaster.banco_fase2 import codigo_r_fase2, ejecutar_fase2, entrada_fase2
from etlmaster.formatos import (
    escribir_ods,
    escribir_sqlite,
    escribir_xlsx,
    leer_archivo_con_avisos,
)
from etlmaster.informes import calcular_informe
from etlmaster.nodos import ejecutar_accion
from etlmaster.persistencia import crear_repositorio
from etlmaster.programacion import zona_sistema
from etlmaster.r_externo import MotorRscript, validar_codigo_r_editado
from etlmaster.servidor import ErrorServidor, GestorServidor
from etlmaster.tipos import Columna, Tabla


def test_version():
    assert __version__ == "0.11.122"


def _tabla(columnas, filas):
    return Tabla(tuple(Columna(n, t) for n, t in columnas), filas)


def _entrada(columnas, filas):
    return {
        "cable": CableBanco(id="c", proyecto_id="p", origen_id="o", destino_id="g"),
        "origen_id": "o",
        "resultado": {
            "tabla": {
                "columnas": [{"nombre": n, "tipo": t} for n, t in columnas],
                "filas": filas,
            }
        },
    }


def _pieza(tipo, parametros):
    return PiezaBanco(id="g", proyecto_id="p", tipo=tipo, nombre=tipo, parametros=parametros)


# -- Formatos ---------------------------------------------------------------


def test_sqlite_salida_columnas_a_y_a_rechazo_llano():
    tabla = _tabla([("A", "texto"), ("a", "texto")], [{"A": "1", "a": "2"}])
    with pytest.raises(ValueError, match="«A».*«a»|«a».*«A»") as fallo:
        escribir_sqlite(tabla)
    assert not isinstance(fallo.value, sqlite3.Error)
    assert "SQLite" in str(fallo.value)


def test_xlsx_filas_vacias_finales_aviso_solo_cabecera():
    tabla = _tabla(
        [("id", "entero"), ("nombre", "texto")],
        [{"id": "", "nombre": ""}],
    )
    _columnas, filas, avisos = leer_archivo_con_avisos("x.xlsx", escribir_xlsx(tabla))
    assert filas == []
    assert any("vacía" in aviso for aviso in avisos), avisos


def test_xlsx_ocultas_aviso_cuentas():
    from openpyxl import Workbook

    libro = Workbook()
    hoja = libro.active
    hoja.append(["a", "b"])
    hoja.append([1, 2])
    hoja.append([3, 4])
    hoja.row_dimensions[2].hidden = True
    hoja.column_dimensions["B"].hidden = True
    destino = io.BytesIO()
    libro.save(destino)
    _columnas, filas, avisos = leer_archivo_con_avisos("x.xlsx", destino.getvalue())
    assert len(filas) == 2  # llegan igual, pero avisadas
    texto = " ".join(avisos)
    assert "oculta" in texto and "1 fila" in texto and "1 columna" in texto, avisos


def test_ods_ocultas_aviso_cuentas():
    contenido = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        "<office:document-content"
        ' xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0"'
        ' xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0"'
        ' xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0"'
        ' office:version="1.2"><office:body><office:spreadsheet>'
        '<table:table table:name="Datos">'
        '<table:table-column/><table:table-column table:visibility="collapse"/>'
        "<table:table-row>"
        '<table:table-cell office:value-type="string"><text:p>a</text:p></table:table-cell>'
        '<table:table-cell office:value-type="string"><text:p>b</text:p></table:table-cell>'
        "</table:table-row>"
        '<table:table-row table:visibility="collapse">'
        '<table:table-cell office:value-type="float" office:value="1"><text:p>1</text:p>'
        "</table:table-cell>"
        '<table:table-cell office:value-type="float" office:value="2"><text:p>2</text:p>'
        "</table:table-cell></table:table-row>"
        "</table:table></office:spreadsheet></office:body></office:document-content>"
    )
    destino = io.BytesIO()
    with zipfile.ZipFile(destino, "w") as paquete:
        paquete.writestr(
            zipfile.ZipInfo("mimetype"),
            "application/vnd.oasis.opendocument.spreadsheet",
            compress_type=zipfile.ZIP_STORED,
        )
        paquete.writestr("content.xml", contenido)
        paquete.writestr(
            "META-INF/manifest.xml",
            '<?xml version="1.0"?><manifest:manifest'
            ' xmlns:manifest="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0">'
            '<manifest:file-entry manifest:full-path="/"'
            ' manifest:media-type="application/vnd.oasis.opendocument.spreadsheet"/>'
            "</manifest:manifest>",
        )
    _columnas, filas, avisos = leer_archivo_con_avisos("x.ods", destino.getvalue())
    assert len(filas) == 1
    texto = " ".join(avisos)
    assert "oculta" in texto and "1 fila" in texto and "1 columna" in texto, avisos


def test_html_ocultas_aviso_cuentas():
    datos = (
        b"<table><tr><th>a</th><th>b</th></tr>"
        b"<tr hidden><td>1</td><td>2</td></tr>"
        b'<tr><td style="display:none">3</td><td>4</td></tr></table>'
    )
    _columnas, filas, avisos = leer_archivo_con_avisos("x.html", datos)
    assert len(filas) == 2
    texto = " ".join(avisos)
    assert "oculta" in texto and "1 fila" in texto and "1 celda" in texto, avisos


def test_xlsx_ods_tipado_espanol_celdas_operables():
    from openpyxl import load_workbook

    tabla = _tabla(
        [
            ("fecha", "fecha"),
            ("hora", "hora"),
            ("importe", "numero"),
            ("pct", "porcentaje"),
            ("dur", "duracion"),
            ("texto", "texto"),
        ],
        [
            {
                "fecha": "05/02/2026",
                "hora": "7:30",
                "importe": "1.234,56",
                "pct": "28,5 %",
                "dur": "7:30",
                "texto": "1.234,56",
            }
        ],
    )
    hoja = load_workbook(io.BytesIO(escribir_xlsx(tabla))).active
    valores = [celda.value for celda in hoja[2]]
    assert str(valores[0])[:10] == "2026-02-05"
    assert str(valores[1])[:5] == "07:30"
    assert valores[2] == pytest.approx(1234.56)
    assert valores[3] == pytest.approx(0.285)
    assert str(valores[4]).startswith("7:30")  # duración operable, no texto
    assert valores[5] == "1.234,56"  # texto sigue texto fiel
    with zipfile.ZipFile(io.BytesIO(escribir_ods(tabla))) as paquete:
        xml = paquete.read("content.xml").decode("utf-8")
    assert 'office:date-value="2026-02-05"' in xml
    assert 'office:time-value="PT7H30M00S"' in xml
    assert 'office:value="1234.56"' in xml
    assert 'office:value-type="percentage" office:value="0.285"' in xml


def test_xml_un_registro_atributos_columnas():
    columnas, filas, _avisos = leer_archivo_con_avisos(
        "x.xml", b'<datos><fila id="1" nombre="Ana"/></datos>'
    )
    assert columnas == ["id", "nombre"]
    assert filas == [{"id": "1", "nombre": "Ana"}]
    columnas, filas, _avisos = leer_archivo_con_avisos(
        "x.xml", b'<datos version="2"><fila id="1"><nombre>Ana</nombre></fila></datos>'
    )
    assert filas[0]["nombre"] == "Ana" and filas[0]["id"] == "1"
    assert filas[0]["datos@version"] == "2"
    assert "fila" not in columnas


def test_html_aviso_filas_y_concordancia_pie():
    datos = (
        b"<table><tr><th>a</th></tr><tr><td>1</td></tr>"
        b"<tfoot><tr><td>total</td></tr></tfoot></table>"
        b"<table><tr><th>b</th></tr></table>"
    )
    _columnas, _filas, avisos = leer_archivo_con_avisos("x.html", datos)
    texto = " ".join(avisos)
    assert "(1 fila de datos)" in texto, avisos
    assert "1 fila de pie" in texto and "no se ha cargado" in texto, avisos


def test_jsonl_blancos_aviso():
    _columnas, filas, avisos = leer_archivo_con_avisos("x.jsonl", b'{"a": 1}\n\n{"a": 2}\n\n')
    assert len(filas) == 2
    assert any("2 líneas en blanco" in aviso for aviso in avisos), avisos


def test_sqlite_vistas_concordancia(tmp_path):
    ruta = tmp_path / "x.db"
    with sqlite3.connect(ruta) as conexion:
        conexion.execute("CREATE TABLE datos (a INTEGER)")
        conexion.execute("INSERT INTO datos VALUES (1)")
        conexion.execute("CREATE VIEW vista AS SELECT a FROM datos")
    _columnas, _filas, avisos = leer_archivo_con_avisos("x.db", ruta.read_bytes())
    assert any("1 vista que no se ha cargado" in aviso for aviso in avisos), avisos


def test_xlsx_extras_moneda_concordancia():
    from openpyxl import Workbook

    libro = Workbook()
    hoja = libro.active
    hoja.append(["importe"])
    hoja.append([10])
    hoja["A2"].number_format = '#,##0.00 "€"'
    destino = io.BytesIO()
    libro.save(destino)
    _columnas, _filas, avisos = leer_archivo_con_avisos("x.xlsx", destino.getvalue())
    assert any("1 importe con moneda" in aviso and "ha llegado" in aviso for aviso in avisos), (
        avisos
    )


# -- Banco ------------------------------------------------------------------


def test_arima_columna_tiempo_fecha_espanola():
    codigo = codigo_r_fase2(
        "arima",
        {"columna_valor": "v", "columna_tiempo": "cuando"},
    )
    assert "%d/%m/%Y %H:%M" in codigo
    tabla = _tabla(
        [("cuando", "fecha_hora"), ("v", "numero")],
        [{"cuando": f"{dia:02d}/02/2026 09:30", "v": dia} for dia in range(1, 13)],
    )
    salida = ejecutar_fase2(
        tabla, "arima", {"columna_valor": "v", "columna_tiempo": "cuando"}, None
    )
    assert salida["estado"] == "espera_r"
    assert not any("no se leen como fecha" in aviso for aviso in salida["avisos"])


@pytest.mark.skipif(shutil.which("Rscript") is None, reason="sin R en este equipo")
@pytest.mark.parametrize(
    ("tipo", "columnas", "filas", "parametros"),
    [
        (
            "binomial",
            [("r", "texto")],
            [{"r": "sí"}] * 10,
            {"columna": "r", "valor_exito": "sí", "proporcion_esperada": 0.5},
        ),
        (
            "poisson",
            [("y", "entero"), ("x", "numero")],
            [{"y": 3, "x": i} for i in range(10)],
            {"columna_respuesta": "y", "columnas_predictoras": ["x"]},
        ),
        (
            "meta_analisis",
            [("e", "numero"), ("se", "numero")],
            [{"e": 0.5, "se": 0.1}] * 5,
            {"columna_efecto": "e", "columna_error_estandar": "se"},
        ),
        (
            "mcnemar",
            [("a", "texto"), ("d", "texto")],
            [{"a": "sí", "d": "sí"}] * 10,
            {"columna_antes": "a", "columna_despues": "d", "valor_exito": "sí"},
        ),
        (
            "ab",
            [("g", "texto"), ("r", "texto")],
            [{"g": "A", "r": "sí"}] * 5 + [{"g": "B", "r": "sí"}] * 5,
            {"columna_grupo": "g", "columna_resultado": "r", "valor_exito": "sí"},
        ),
        (
            "pareadas",
            [("a", "numero"), ("d", "numero")],
            [{"a": 1, "d": 3}] * 10,
            {"columna_antes": "a", "columna_despues": "d"},
        ),
    ],
)
def test_fase2_constantes_validas_con_r(tipo, columnas, filas, parametros):
    salida = ejecutar_fase2(_tabla(columnas, filas), tipo, parametros, MotorRscript())
    assert salida["estado"] == "al_dia", salida
    assert salida["cifra"]


def test_codigo_r_generado_descriptivos_editable():
    pieza = _pieza("descriptivos", {"columna_valor": "v", "columna_grupo": "g"})
    validar_codigo_r_editado(codigo_r_generado(pieza))  # no levanta


def test_codigo_r_editado_fase2_paquetes_permitidos():
    entrada = entrada_fase2("supervivencia")
    parametros = {
        "columna_tiempo": "t",
        "columna_evento": "e",
        "valor_evento": "sí",
        "codigo_r_editado": "resultado <- list(tabla = data.frame(x = 1), cifra = c(x = 1))",
    }
    pieza = _pieza(entrada["id"], parametros)
    vistos = {}

    class MotorFalso:
        def ejecutar_codigo_banco(self, tabla, codigo, semilla):
            raise AssertionError("sin paquetes permitidos")

        def ejecutar_codigo_generado_banco(self, tabla, codigo, semilla, paquetes):
            vistos["paquetes"] = paquetes
            return {"tabla": {"columnas": [], "filas": []}, "cifra": {"x": 1}}

    salida = ejecutar_pieza(
        pieza,
        [_entrada([("t", "numero"), ("e", "texto")], [{"t": 1, "e": "sí"}])],
        {"motor_r": MotorFalso()},
    )
    assert salida["codigo_tocado"] is True
    assert "survival" in vistos["paquetes"]


def test_orden_grupos_por_tipo_duracion():
    filas = [{"dur": d, "v": 1} for d in ("10:00", "7:30", "9:15")]
    informe, _avisos, _total = calcular_informe(
        _tabla([("dur", "duracion"), ("v", "numero")], filas), ("dur",), "contar", None
    )
    assert [f["dur"] for f in informe.filas] == ["7:30", "9:15", "10:00"]
    entrada = _entrada([("dur", "duracion"), ("v", "numero")], filas)
    salida = ejecutar_pieza(
        _pieza("descriptivos", {"columna_valor": "v", "columna_grupo": "dur"}), [entrada]
    )
    assert [f["grupo"] for f in salida["tabla"]["filas"]] == ["7:30", "9:15", "10:00"]
    salida = ejecutar_pieza(_pieza("frecuencias", {"columna": "dur"}), [entrada])
    assert [f["dur"] for f in salida["tabla"]["filas"]] == ["7:30", "9:15", "10:00"]
    ordenada = ejecutar_accion(
        "ordenar",
        {"columna": "dur"},
        [_tabla([("dur", "duracion")], [{"dur": f["dur"]} for f in filas])],
    )
    assert [f["dur"] for f in ordenada.tabla.filas] == ["7:30", "9:15", "10:00"]
    agrupada = ejecutar_accion(
        "agrupar_resumir",
        {"agrupar": ["dur"], "medidas": [{"medida": "contar"}]},
        [_tabla([("dur", "duracion"), ("v", "numero")], filas)],
    )
    assert [f["dur"] for f in agrupada.tabla.filas] == ["7:30", "9:15", "10:00"]


def test_historico_clave_canonica():
    tabla = _tabla(
        [("id", "numero"), ("fecha", "fecha"), ("pct", "porcentaje")],
        [
            {"id": 1, "fecha": "2026-01-01", "pct": "28,5 %"},
            {"id": "1.0", "fecha": "2026-02-01", "pct": 28.5},
            {"id": "01", "fecha": "2026-03-01", "pct": "30 %"},
        ],
    )
    resultado = ejecutar_accion(
        "historico_cambios",
        {"columnas_clave": ["id"], "columna_fecha": "fecha", "columnas_vigilar": ["pct"]},
        [tabla],
    )
    assert len(resultado.tabla.filas) == 2  # una clave, un cambio real


@pytest.mark.parametrize(
    "codigo",
    [
        'namespaceImportFrom("stats", "rnorm")\nresultado <- datos',
        'namespaceImport("stats")\nresultado <- datos',
        "list2env(list(x = 1))\nresultado <- datos",
        'a <- r"(x"y)"; system("id")\nresultado <- datos',
        "a <- r'-(x'y)-'; system('id')\nresultado <- datos",
    ],
)
def test_seguridad_r_escapes(codigo):
    with pytest.raises(ValueError):
        validar_codigo_r_editado(codigo)


# -- Servidor ---------------------------------------------------------------


def _gestor(tmp_path, **opciones):
    opciones.setdefault("iniciar_programadores", False)
    opciones.setdefault("registro_abierto", True)  # apertura expresa
    return GestorServidor(tmp_path / "servidor", **opciones)


def test_desactivar_respeta_en_uso_y_copia(tmp_path):
    gestor = _gestor(tmp_path)
    cuenta, _token = gestor.registrar("ana@ejemplo.es", "frase larga segura", "127.0.0.1")
    otra, _token2 = gestor.registrar("luis@ejemplo.es", "frase larga segura", "127.0.0.1")
    with gestor.cuenta_en_uso(otra), pytest.raises(ErrorServidor) as fallo:
        gestor.fijar_cuenta_activa(otra, False)
    assert fallo.value.codigo == 409
    with gestor._cuenta_para_copia(otra), pytest.raises(ErrorServidor) as fallo:
        gestor.fijar_cuenta_activa(otra, False)
    assert fallo.value.codigo == 409
    assert gestor.cuenta_por_correo(otra.correo).activa is True
    assert cuenta.es_admin


def test_copia_no_resucita_programador_de_desactivada(tmp_path):
    gestor = GestorServidor(tmp_path / "servidor", iniciar_programadores=True,
                       registro_abierto=True)
    cuenta, _token = gestor.registrar("ana@ejemplo.es", "frase larga segura", "127.0.0.1")
    otra, _token2 = gestor.registrar("luis@ejemplo.es", "frase larga segura", "127.0.0.1")
    gestor.fijar_cuenta_activa(otra, False)
    gestor.copia_cuenta(otra)
    servicio = gestor._servicios.get(otra.id)
    hilo = getattr(servicio, "_hilo_programador", None) if servicio else None
    assert hilo is None or not hilo.is_alive()
    gestor.fijar_cuenta_activa(otra, True)
    servicio = gestor.servicio_de(otra)
    assert servicio._hilo_programador is not None and servicio._hilo_programador.is_alive()
    gestor._descartar_servicio(cuenta.id)
    gestor._descartar_servicio(otra.id)


@pytest.mark.parametrize("accion", ["pausar", "borrar", "editar"])
def test_programacion_cambiada_durante_revision_no_ejecuta(tmp_path, accion):
    servicio = Servicio(crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db"))
    proyecto = servicio.crear_proyecto("Ventas", "")
    creada = servicio.crear_programacion(
        proyecto["id"], {"nombre": "Diaria", "frecuencia": "diaria", "hora": "08:00"}
    )
    guardada = servicio._programacion_o_error(proyecto["id"], creada["id"])
    servicio.repo.guardar_programacion(
        replace(guardada, proxima_en=datetime.now(UTC) - timedelta(seconds=30))
    )
    original = servicio.repo.listar_programaciones_activas

    def listar_y_cambiar():
        foto = original()
        if accion == "pausar":
            servicio.activar_programacion(proyecto["id"], creada["id"], False)
        elif accion == "borrar":
            servicio.borrar_programacion(proyecto["id"], creada["id"])
        else:
            servicio.editar_programacion(
                proyecto["id"],
                creada["id"],
                {"nombre": "Otra", "frecuencia": "diaria", "hora": "23:59"},
            )
        return foto

    servicio.repo.listar_programaciones_activas = listar_y_cambiar
    cerradas = servicio.revisar_programaciones()
    assert cerradas == []
    if accion != "borrar":
        datos = servicio.listar_programaciones(proyecto["id"])
        assert datos["programaciones"][0]["historial"] == []


def test_login_limite_por_ip(tmp_path):
    gestor = _gestor(tmp_path, max_intentos=3)
    gestor.registrar("ana@ejemplo.es", "frase larga segura", "10.0.0.1")
    for numero in range(9):
        with pytest.raises(ErrorServidor) as fallo:
            gestor.iniciar_sesion(f"nadie{numero}@ejemplo.es", "clave mala larga", "10.0.0.9")
        assert fallo.value.codigo == 401
    with pytest.raises(ErrorServidor) as fallo:
        gestor.iniciar_sesion("otro@ejemplo.es", "clave mala larga", "10.0.0.9")
    assert fallo.value.codigo == 429


def test_json_duplicado_bom_y_utf16(tmp_path):
    servicio = Servicio(crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db"))
    cliente = TestClient(crear_app(servicio), raise_server_exceptions=False)
    cuerpo = '{"nombre": "Uno", "nombre": "Dos", "descripcion": ""}'
    for datos in (b"\xef\xbb\xbf" + cuerpo.encode(), cuerpo.encode("utf-16")):
        respuesta = cliente.post(
            "/api/proyectos", content=datos, headers={"content-type": "application/json"}
        )
        assert respuesta.status_code == 422, respuesta.text
        assert "repetida" in respuesta.text


def test_tz_posix(monkeypatch):
    monkeypatch.setenv("TZ", "CET-1CEST,M3.5.0,M10.5.0/3")
    zona = zona_sistema()
    invierno = datetime(2026, 1, 15, 12, tzinfo=zona)
    verano = datetime(2026, 7, 15, 12, tzinfo=zona)
    assert invierno.utcoffset() == timedelta(hours=1)
    assert verano.utcoffset() == timedelta(hours=2)
    monkeypatch.setenv("TZ", "<-03>3")
    assert datetime(2026, 7, 15, 12, tzinfo=zona_sistema()).utcoffset() == timedelta(hours=-3)


def test_host_puerto_basura(tmp_path):
    assert _host_y_puerto("localhost:basura")[1] == -1
    assert _host_y_puerto("localhost:99999")[1] == -1
    assert _host_y_puerto("[::1]:basura")[1] == -1
    assert _host_y_puerto("localhost:8103") == ("localhost", 8103)
    servicio = Servicio(crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db"))
    cliente = TestClient(crear_app(servicio), raise_server_exceptions=False)
    respuesta = cliente.get("/api/salud", headers={"host": "localhost:basura"})
    assert respuesta.status_code == 403


def test_proxy_confianza_configurable(monkeypatch):
    monkeypatch.setenv("ETLMASTER_PROXIES_CONFIABLES", "10.0.0.1, 192.168.0.0/24")
    peticion = SimpleNamespace(
        client=SimpleNamespace(host="10.0.0.1"),
        headers={"x-forwarded-for": "203.0.113.7, 10.0.0.1"},
        url=SimpleNamespace(scheme="http"),
    )
    assert _ip_cliente(peticion) == "203.0.113.7"
    peticion.client.host = "198.51.100.9"
    assert _ip_cliente(peticion) == "198.51.100.9"  # no se cree el XFF de un cliente cualquiera
    peticion.client.host = "192.168.0.55"
    assert _ip_cliente(peticion) == "203.0.113.7"


def test_cache_servicios_con_cota(tmp_path):
    gestor = _gestor(tmp_path, max_servicios_cache=2)
    cuentas = [
        gestor.registrar(f"u{numero}@ejemplo.es", "frase larga segura", "127.0.0.1")[0]
        for numero in range(3)
    ]
    assert len(gestor._servicios) <= 2
    # La desalojada vuelve a crearse al pedirla, sin perder su cuenta.
    gestor.servicio_de(cuentas[0])
    assert len(gestor._servicios) <= 2
