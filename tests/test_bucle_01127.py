"""0.11.27: controles, enlace/comentario/moneda, SQLite, SSRF, copia y barras."""

import io
import socket
import sqlite3
import zipfile
from pathlib import Path

import pytest

from etlmaster import __version__
from etlmaster.dominio import Columna, Tabla
from etlmaster.formatos import (
    escribir_avro,
    escribir_csv,
    escribir_html,
    escribir_json,
    escribir_ods,
    escribir_pdf,
    escribir_sqlite,
    escribir_xlsx,
    escribir_xml,
    leer_archivo_con_avisos,
)
from etlmaster.tipos import interpretar_numero

RAIZ = Path(__file__).resolve().parents[1]


def test_version():
    assert __version__ == "0.11.119"


@pytest.mark.parametrize("escritor", [escribir_xml, escribir_ods, escribir_xlsx, escribir_html])
@pytest.mark.parametrize("control", ["\x00", "\x07", "\x0b", "\x1b", "\ufffe", "\ud800"])
def test_salida_control_no_se_pierde_en_silencio(escritor, control):
    tabla = Tabla((Columna("a", "texto"),), [{"a": f"x{control}y"}])
    with pytest.raises(ValueError, match="carácter de control|caracteres de control"):
        escritor(tabla)


def test_salida_control_json_preserva_y_csv_neutraliza_formula_tras_control():
    tabla = Tabla((Columna("a", "texto"),), [{"a": "x\x00y"}, {"a": "\x01=HYPERLINK(1)"}])
    assert b"\\u0000" in escribir_json(tabla)
    # 0.11.35: CSV rechaza controles al escribir en vez de soltarlos.
    with pytest.raises(ValueError, match="carácter de control"):
        escribir_csv(tabla)


def test_salida_sqlite_columna_nul_y_avro_surrogado_en_llano():
    with pytest.raises(ValueError, match="carácter de control"):
        escribir_sqlite(Tabla((Columna("a\x00b", "texto"),), [{"a\x00b": "x"}]))
    with pytest.raises(ValueError, match="carácter de control"):
        escribir_avro(Tabla((Columna("a", "texto"),), [{"a": "x\ud800y"}]))
    with pytest.raises(ValueError, match="carácter de control"):
        escribir_pdf(Tabla((Columna("a", "texto"),), [{"a": "x\x07y"}]))


def _xlsx_enlace_comentario_moneda() -> bytes:
    from openpyxl import Workbook
    from openpyxl.comments import Comment

    libro = Workbook()
    hoja = libro.active
    hoja.append(["web", "importe", "nota"])
    hoja.append(["Ver factura", 1234.56, "hola"])
    hoja.append([None, 20, None])
    hoja["A2"].hyperlink = "https://ejemplo.es/factura/1"
    hoja["A3"].hyperlink = "https://ejemplo.es/vacia"
    hoja["B2"].number_format = "#,##0.00 €"
    hoja["B3"].number_format = '"$"#,##0.00'
    hoja["C2"].comment = Comment("Revisar IVA", "Ana")
    bufer = io.BytesIO()
    libro.save(bufer)
    return bufer.getvalue()


def test_llegada_xlsx_enlace_comentario_moneda():
    columnas, filas, avisos = leer_archivo_con_avisos("x.xlsx", _xlsx_enlace_comentario_moneda())
    assert columnas == ["web", "importe", "nota"]
    assert filas[0]["web"] == "Ver factura (https://ejemplo.es/factura/1)"
    assert filas[1]["web"] == "https://ejemplo.es/vacia"
    assert filas[0]["importe"] == "1.234,56 €"
    assert filas[1]["importe"] == "20,00 $"
    assert "Revisar IVA" in filas[0]["nota"] and "Ana" in filas[0]["nota"]
    texto = " ".join(avisos)
    assert "enlace" in texto and "comentario" in texto and "moneda" in texto


def _ods_enlace_comentario_moneda() -> bytes:
    contenido = """<?xml version="1.0"?>
<office:document-content xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0"
 xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0"
 xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0"
 xmlns:xlink="http://www.w3.org/1999/xlink"
 xmlns:dc="http://purl.org/dc/elements/1.1/">
<office:body><office:spreadsheet><table:table table:name="Datos">
<table:table-row>
<table:table-cell office:value-type="string"><text:p>web</text:p></table:table-cell>
<table:table-cell office:value-type="string"><text:p>importe</text:p></table:table-cell>
<table:table-cell office:value-type="string"><text:p>nota</text:p></table:table-cell>
</table:table-row>
<table:table-row>
<table:table-cell office:value-type="string"><text:p>
<text:a xlink:href="https://ejemplo.es/f/1">Ver factura</text:a>
</text:p></table:table-cell>
<table:table-cell office:value-type="currency" office:currency="USD"
 office:value="1234.56"><text:p>$1,234.56</text:p></table:table-cell>
<table:table-cell office:value-type="string"><text:p>hola</text:p>
<office:annotation><dc:creator>Ana</dc:creator>
<text:p>Revisar IVA</text:p></office:annotation></table:table-cell>
</table:table-row>
</table:table></office:spreadsheet></office:body></office:document-content>"""
    bufer = io.BytesIO()
    with zipfile.ZipFile(bufer, "w") as paquete:
        paquete.writestr("mimetype", "application/vnd.oasis.opendocument.spreadsheet")
        paquete.writestr("content.xml", contenido)
        paquete.writestr(
            "META-INF/manifest.xml",
            "<manifest:manifest "
            'xmlns:manifest="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0"/>',
        )
    return bufer.getvalue()


def test_llegada_ods_enlace_comentario_moneda():
    _columnas, filas, avisos = leer_archivo_con_avisos("x.ods", _ods_enlace_comentario_moneda())
    assert filas[0]["web"] == "Ver factura (https://ejemplo.es/f/1)"
    assert filas[0]["importe"] == "1.234,56 USD"
    assert "Revisar IVA" in filas[0]["nota"] and "Ana" in filas[0]["nota"]
    texto = " ".join(avisos)
    assert "enlace" in texto and "comentario" in texto and "moneda" in texto


def test_llegada_html_enlace_comentario_moneda():
    html = b"""<table><tr><th>web</th><th>importe</th><th>nota</th></tr>
<tr><td><a href="https://ejemplo.es/f/1">Ver factura</a></td>
<td>$1,234.56</td><td>hola<!-- Revisar IVA --></td></tr>
<tr><td><a href="https://ejemplo.es/vacia"></a></td><td>20,00 EUR</td><td></td></tr>
</table>"""
    _columnas, filas, avisos = leer_archivo_con_avisos("x.html", html)
    assert filas[0]["web"] == "Ver factura (https://ejemplo.es/f/1)"
    assert filas[1]["web"] == "https://ejemplo.es/vacia"
    assert "Revisar IVA" in filas[0]["nota"]
    assert interpretar_numero(filas[0]["importe"]) == 1234.56
    texto = " ".join(avisos)
    assert "enlace" in texto and "comentario" in texto and "moneda" in texto


@pytest.mark.parametrize(
    "texto,esperado",
    [("$1,234.56", 1234.56), ("1.234,56 USD", 1234.56), ("£20.00", 20.0), ("(20,00 GBP)", -20.0)],
)
def test_numero_con_moneda_no_euro(texto, esperado):
    assert interpretar_numero(texto) == esperado


def test_sqlite_aviso_binario_solo_para_blob():
    conexion = sqlite3.connect(":memory:")
    conexion.execute("CREATE TABLE t (a TEXT, b BLOB, c TEXT)")
    conexion.executemany(
        "INSERT INTO t VALUES (?, ?, ?)",
        [("Ana", b"hola", "x"), ("Luis", b"\xff\x00", "y")],
    )
    datos = conexion.serialize()
    conexion.close()
    _columnas, filas, avisos = leer_archivo_con_avisos("x.db", datos)
    assert filas[0] == {"a": "Ana", "b": "hola", "c": "x"}
    texto = " ".join(avisos)
    assert "1 valor binario que era texto" in texto
    assert "5 valores binarios" not in texto


def test_bd_servidor_fija_ip_validada_sin_rebinding(tmp_path, monkeypatch):
    from etlmaster import aplicacion
    from etlmaster.aplicacion import Servicio
    from etlmaster.persistencia import crear_repositorio

    resoluciones = iter(
        [
            [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 5432))],
            [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 5432))],
        ]
    )
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: next(resoluciones))
    visto = {}

    def probar_falso(tipo, servidor, puerto, base, usuario, contrasena, **kwargs):
        visto.update(servidor=servidor, kwargs=kwargs)
        return ["clientes"]

    monkeypatch.setattr(aplicacion.bases_datos, "probar_conexion", probar_falso)
    servicio = Servicio(crear_repositorio(f"sqlite:///{tmp_path}/x.db"), modo_servidor=True)
    resultado = servicio.probar_base_datos(
        {"tipo": "postgres", "servidor": "bd.ejemplo.es", "base_datos": "ventas"}
    )
    assert resultado["tablas"] == ["clientes"]
    # La conexión usa la IP pública validada, no vuelve a resolver el nombre.
    assert visto["servidor"] == "bd.ejemplo.es"
    assert visto["kwargs"].get("direccion_fijada") == "93.184.216.34"


def _copia_con_entradas(gestor, cuenta, extras):
    copia = gestor.copia_cuenta(cuenta)
    bufer = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(copia)) as zin, zipfile.ZipFile(bufer, "w") as zout:
        for nombre in zin.namelist():
            zout.writestr(nombre, zin.read(nombre))
        for nombre, contenido in extras:
            zout.writestr(nombre, contenido)
    return bufer.getvalue()


@pytest.mark.parametrize(
    "extras",
    [
        [("datos/CON.txt", "x")],
        [("datos/nombre. ", "x")],
        [("datos/Foo.txt", "x"), ("datos/foo.txt", "y")],
        [("datos/caf\u00e9.txt", "x"), ("datos/cafe\u0301.txt", "y")],
    ],
)
def test_copia_restaurar_rechaza_reservados_y_colisiones(tmp_path, extras):
    from etlmaster.servidor import ErrorServidor, GestorServidor

    gestor = GestorServidor(tmp_path / "servidor", iniciar_programadores=False)
    cuenta, _token = gestor.registrar("ana@empresa.es", "frase larga segura", "1.2.3.4")
    mala = _copia_con_entradas(gestor, cuenta, extras)
    with pytest.raises(ErrorServidor) as excinfo:
        gestor.restaurar_cuenta(cuenta, mala, max_bytes=10_000_000)
    assert excinfo.value.codigo == 422


def test_copia_excluye_reservadas_sin_importar_mayusculas(tmp_path):
    from etlmaster.servidor import GestorServidor

    gestor = GestorServidor(tmp_path / "servidor", iniciar_programadores=False)
    cuenta, _token = gestor.registrar("ana@empresa.es", "frase larga segura", "1.2.3.4")
    datos = gestor.carpeta_cuenta(cuenta.id) / "datos"
    for nombre in ("R", "Parquet", "TMP-R"):
        carpeta = datos / nombre
        carpeta.mkdir(parents=True, exist_ok=True)
        (carpeta / "secreto.txt").write_text("no viaja", encoding="utf-8")
    copia = gestor.copia_cuenta(cuenta)
    with zipfile.ZipFile(io.BytesIO(copia)) as paquete:
        nombres = paquete.namelist()
    assert not any("secreto.txt" in nombre for nombre in nombres)


def test_grafico_barras_muchas_categorias_avisa_y_ui_desplaza():
    from etlmaster.banco import CableBanco, PiezaBanco, ejecutar_pieza

    tabla = Tabla(
        (Columna("categoria", "texto"), Columna("valor", "numero")),
        [{"categoria": f"Categoría {i}", "valor": i + 1} for i in range(80)],
    )
    pieza = PiezaBanco(
        id="g",
        proyecto_id="p",
        tipo="grafico",
        nombre="Gráfico",
        parametros={"tipo_grafico": "barras", "columna_x": "categoria", "columna_y": "valor"},
    )
    entrada = {
        "cable": CableBanco(id="c", proyecto_id="p", origen_id="o", destino_id="g"),
        "origen_id": "o",
        "resultado": {
            "tabla": {
                "columnas": [
                    {"nombre": "categoria", "tipo": "texto"},
                    {"nombre": "valor", "tipo": "numero"},
                ],
                "filas": tabla.filas,
            }
        },
    }
    resultado = ejecutar_pieza(pieza, [entrada])
    assert len(resultado["grafico"]["puntos"]) == 80
    assert any("80 categorías" in aviso for aviso in resultado["avisos"])
    html = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
    assert ".banco-grafico{overflow-x:auto" in html or "overflow-x:auto" in html
    assert "grafico-barras-datos" in html
    assert "categorías" in html
