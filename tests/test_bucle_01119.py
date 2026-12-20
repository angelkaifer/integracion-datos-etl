"""0.11.26: CSV ANSI de Windows, .xls con duración/porcentaje/hora/
fusionadas, XML genérico que perdía texto, duración en salidas de
texto, NaN en SQLite, entero grande en ODS/XLSX, número español en el
código R del banco, copia/restaurar/borrar la misma cuenta a la vez,
coordenadas NaN/inf y sinónimos del catálogo."""

import math
import shutil
import struct
import subprocess
import threading

import pytest

from etlmaster import __version__
from etlmaster.banco import codigo_r_generado
from etlmaster.banco_fase2 import codigo_r_fase2, ejecutar_fase2
from etlmaster.catalogo_fase2 import buscar_catalogo
from etlmaster.dominio import Nodo, PiezaBanco
from etlmaster.formatos import (
    escribir_csv,
    escribir_html,
    escribir_ods,
    escribir_sqlite,
    escribir_tsv,
    escribir_xlsx,
    escribir_xml,
    leer_archivo_con_avisos,
)
from etlmaster.servidor import ErrorServidor, GestorServidor
from etlmaster.tipos import Columna, Tabla, detectar_tipos
from etlmaster.validaciones import validar_decimal


def _tabla(columnas, filas):
    return Tabla([Columna(nombre, tipo) for nombre, tipo in columnas], filas)


def test_version():
    assert __version__ == "0.11.122"


# -- 1. CSV ANSI (cp1252) de Excel en español ---------------------------------


def test_csv_ansi_se_lee_con_aviso_y_binario_se_rechaza():
    datos = "cliente;importe\nLucía;1.234,56 €\nJosé Ñúñez;10 €\n".encode("cp1252")
    columnas, filas, avisos = leer_archivo_con_avisos("ventas.csv", datos)
    assert columnas == ["cliente", "importe"]
    assert filas[0] == {"cliente": "Lucía", "importe": "1.234,56 €"}
    assert filas[1]["cliente"] == "José Ñúñez"
    assert any("ANSI" in aviso for aviso in avisos)
    # Un binario renombrado no cuela como cp1252.
    with pytest.raises(ValueError, match="UTF-8"):
        leer_archivo_con_avisos("ventas.csv", b"a;b\n\x001;2\n")
    # JSON sigue exigiendo UTF-8, como manda su formato.
    with pytest.raises(ValueError, match="no es un JSON válido"):
        leer_archivo_con_avisos("x.json", '[{"nombre": "Lucía"}]'.encode("cp1252"))


def test_html_y_ancho_fijo_ansi():
    html = "<table><tr><th>ciudad</th></tr><tr><td>Cádiz</td></tr></table>".encode("cp1252")
    _c, filas, avisos = leer_archivo_con_avisos("x.html", html)
    assert filas == [{"ciudad": "Cádiz"}]
    assert any("ANSI" in aviso for aviso in avisos)
    datos = "Lucía 001\nJosé  002\n".encode("cp1252")
    _c, filas, avisos = leer_archivo_con_avisos(
        "x.dat",
        datos,
        {
            "columnas_ancho_fijo": [
                {"nombre": "nombre", "desde": 1, "hasta": 6},
                {"nombre": "codigo", "desde": 7, "hasta": 9},
            ]
        },
    )
    assert filas[0]["nombre"].strip() == "Lucía"
    assert any("ANSI" in aviso for aviso in avisos)


# -- 2. Excel antiguo (.xls): duración, porcentaje, hora, fusionadas ----------


def _xls_prueba() -> bytes:
    """BIFF8 mínimo a mano (sin xlwt): fusionada, [h]:mm, % y hora."""

    def registro(tipo, datos=b""):
        return struct.pack("<HH", tipo, len(datos)) + datos

    def bof(tipo):
        return registro(0x0809, struct.pack("<HHHHII", 0x0600, tipo, 0x0DBB, 0x07CC, 0x41, 6))

    cadenas = ["ciudad", "horas", "pct", "hora", "Sevilla"]
    sst = struct.pack("<II", len(cadenas), len(cadenas))
    for cadena in cadenas:
        sst += struct.pack("<HB", len(cadena), 1) + cadena.encode("utf-16-le")

    def xf(formato):
        return registro(0x00E0, struct.pack("<HHHBBBBIIH", 0, formato, 0, 0, 0, 0, 0, 0, 0, 0))

    globales = bof(0x0005)
    globales += registro(0x0042, struct.pack("<H", 1200))  # CODEPAGE
    # FORMAT personalizado 164: [h]:mm; XF 0 general, 1 duración, 2 %, 3 hora.
    globales += registro(
        0x041E, struct.pack("<HHB", 164, len("[h]:mm"), 1) + "[h]:mm".encode("utf-16-le")
    )
    globales += xf(0) + xf(164) + xf(10) + xf(20)
    nombre_hoja = "Datos"

    def boundsheet(desplazamiento):
        return registro(
            0x0085,
            struct.pack("<IBBBB", desplazamiento, 0, 0, len(nombre_hoja), 1)
            + nombre_hoja.encode("utf-16-le"),
        )

    hueco = len(globales)
    globales += boundsheet(0) + registro(0x00FC, sst) + registro(0x000A)
    desplazamiento = len(globales)
    globales = (
        globales[:hueco] + boundsheet(desplazamiento) + globales[hueco + len(boundsheet(0)) :]
    )

    hoja = bof(0x0010)
    hoja += registro(0x0200, struct.pack("<IIHHH", 0, 3, 0, 4, 0))  # DIMENSION

    def labelsst(fila, columna, indice):
        return registro(0x00FD, struct.pack("<HHHI", fila, columna, 0, indice))

    def numero(fila, columna, xf_indice, valor):
        return registro(0x0203, struct.pack("<HHHd", fila, columna, xf_indice, valor))

    for columna in range(4):
        hoja += labelsst(0, columna, columna)
    hoja += labelsst(1, 0, 4)  # Sevilla fusionada sobre las filas 1-2
    hoja += numero(1, 1, 1, 25.5 / 24)
    hoja += numero(1, 2, 2, 0.285)
    hoja += numero(1, 3, 3, 7.5 / 24)
    hoja += numero(2, 1, 1, 7.5 / 24)
    hoja += numero(2, 2, 2, 0.5)
    hoja += numero(2, 3, 3, 23.983333333333334 / 24)
    hoja += registro(0x00E5, struct.pack("<HHHHH", 1, 1, 2, 0, 0))  # MERGEDCELLS
    hoja += registro(0x000A)
    flujo = globales + hoja

    sector = 512
    sectores_flujo = max(9, (len(flujo) + sector - 1) // sector)
    relleno = flujo.ljust(sectores_flujo * sector, b"\x00")
    sector_directorio = sectores_flujo
    sector_fat = sectores_flujo + 1

    def entrada(nombre, tipo, inicio, tamano, hijo=0xFFFFFFFF):
        entrada_dir = bytearray(128)
        nombre_bytes = (nombre + "\x00").encode("utf-16-le")
        entrada_dir[: len(nombre_bytes)] = nombre_bytes
        struct.pack_into("<H", entrada_dir, 64, len(nombre_bytes))
        entrada_dir[66] = tipo
        entrada_dir[67] = 1
        struct.pack_into("<III", entrada_dir, 68, 0xFFFFFFFF, 0xFFFFFFFF, hijo)
        struct.pack_into("<I", entrada_dir, 116, inicio)
        struct.pack_into("<Q", entrada_dir, 120, tamano)
        return bytes(entrada_dir)

    directorio = (
        entrada("Root Entry", 5, 0xFFFFFFFE, 0, hijo=1) + entrada("Workbook", 2, 0, len(relleno))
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


def test_xls_duracion_porcentaje_hora_y_fusionadas():
    columnas, filas, avisos = leer_archivo_con_avisos("ventas.xls", _xls_prueba())
    assert columnas == ["ciudad", "horas", "pct", "hora"]
    assert filas == [
        {"ciudad": "Sevilla", "horas": "25h 30min", "pct": "28,5 %", "hora": "7:30"},
        {"ciudad": "Sevilla", "horas": "7h 30min", "pct": "50 %", "hora": "23:59"},
    ]
    assert any("abarcan" in aviso for aviso in avisos)
    tipos = {columna.nombre: columna.tipo for columna in detectar_tipos(columnas, filas)}
    assert tipos == {"ciudad": "texto", "horas": "duracion", "pct": "porcentaje", "hora": "hora"}


# -- 3. XML genérico ------------------------------------------------------------


def test_xml_tabla_fila_ajeno_no_es_el_formato_propio():
    datos = (
        b"<tabla><fila><ciudad>Sevilla</ciudad><ventas>10</ventas></fila>"
        b"<fila><ciudad>Cadiz</ciudad></fila></tabla>"
    )
    columnas, filas, _avisos = leer_archivo_con_avisos("x.xml", datos)
    assert columnas == ["ciudad", "ventas"]
    assert filas == [
        {"ciudad": "Sevilla", "ventas": "10"},
        {"ciudad": "Cadiz", "ventas": None},
    ]


def test_xml_texto_con_atributos_cola_mixta_y_aviso_sin_duplicar():
    _c, filas, _a = leer_archivo_con_avisos(
        "x.xml", b"<root><item id='1'>Ana</item><item id='2'>Luis</item></root>"
    )
    assert filas == [{"id": "1", "texto": "Ana"}, {"id": "2", "texto": "Luis"}]
    _c, filas, avisos = leer_archivo_con_avisos(
        "x.xml", b"<root><item>texto<a>1</a>cola</item></root>"
    )
    assert filas == [{"item": '{"a": "1", "texto": "texto cola"}'}]
    assert any(aviso.startswith("Hay 1 valor con objetos") for aviso in avisos)


# -- 4. Salidas: duración, NaN, entero grande -----------------------------------


def test_duracion_en_salidas_de_texto_se_redetecta_duracion():
    tabla = _tabla([("horas", "duracion")], [{"horas": 450}, {"horas": -90}, {"horas": 45}])
    for nombre, escribir in [
        ("x.csv", escribir_csv),
        ("x.tsv", escribir_tsv),
        ("x.xml", escribir_xml),
        ("x.html", escribir_html),
    ]:
        columnas, filas, _avisos = leer_archivo_con_avisos(nombre, escribir(tabla))
        assert [fila["horas"] for fila in filas] == ["7h 30min", "-1h 30min", "0h 45min"], nombre
        assert detectar_tipos(columnas, filas)[0].tipo == "duracion", nombre
    # Y un texto que sí parece fórmula sigue neutralizado en CSV.
    tabla_formula = _tabla([("x", "texto")], [{"x": "-2+3"}, {"x": "=HYPERLINK(1)"}])
    _c, filas, _a = leer_archivo_con_avisos("x.csv", escribir_csv(tabla_formula))
    assert filas[0]["x"].startswith("'-")
    assert filas[1]["x"].startswith("'=")


def test_sqlite_nan_e_inf_no_se_funden_con_el_vacio():
    tabla = _tabla(
        [("valor", "numero")],
        [{"valor": float("nan")}, {"valor": float("inf")}, {"valor": None}, {"valor": 1.5}],
    )
    _c, filas, _a = leer_archivo_con_avisos("x.sqlite", escribir_sqlite(tabla))
    assert [fila["valor"] for fila in filas] == ["nan", "inf", None, 1.5]


def test_entero_grande_ods_exacto_y_xlsx_se_rechaza_en_llano():
    grande = 9007199254740993
    tabla = _tabla([("id", "entero")], [{"id": grande}])
    _c, filas, _a = leer_archivo_con_avisos("x.ods", escribir_ods(tabla))
    assert filas == [{"id": grande}]
    with pytest.raises(ValueError, match="15 dígitos"):
        escribir_xlsx(tabla)
    # El límite exacto de Excel sí sale.
    tabla_ok = _tabla([("id", "entero")], [{"id": 2**53 - 1}])
    _c, filas, _a = leer_archivo_con_avisos("x.xlsx", escribir_xlsx(tabla_ok))
    assert filas == [{"id": 2**53 - 1}]


# -- 5. Número español en el código R del banco ---------------------------------


def _ejecutar_r(tmp_path, datos_r, codigo, salida_r):
    rscript = shutil.which("Rscript")
    if rscript is None:
        pytest.skip("sin Rscript en esta máquina")
    guion = tmp_path / "pieza.R"
    guion.write_text(datos_r + "\n" + codigo + "\n" + salida_r + "\n", encoding="utf-8")
    proceso = subprocess.run([rscript, str(guion)], capture_output=True, text=True, timeout=60)
    assert proceso.returncode == 0, proceso.stderr
    return proceso.stdout.strip()


def test_r_fase2_importes_con_euro_y_contable_no_se_tiran(tmp_path):
    tabla = _tabla(
        [("valor", "texto"), ("grupo", "texto")],
        [
            {"valor": v, "grupo": g}
            for v, g in [
                ("10 €", "A"),
                ("12 €", "A"),
                ("20 €", "B"),
                ("22 €", "B"),
                ("(30 €)", "C"),
                ("32 €", "C"),
            ]
        ],
    )
    resultado = ejecutar_fase2(tabla, "anova", {"columna_valor": "valor", "columna_grupo": "grupo"})
    assert resultado["filas_usadas"] == 6 and resultado["ausentes"] == 0
    salida = _ejecutar_r(
        tmp_path,
        'datos <- data.frame(valor = c("10 €", "12 €", "20 €", "22 €", "(30 €)", "32 €"),'
        ' grupo = c("A", "A", "B", "B", "C", "C"), stringsAsFactors = FALSE)',
        codigo_r_fase2("anova", {"columna_valor": "valor", "columna_grupo": "grupo"}),
        'cat(resultado$cifra[["filas_usadas"]], resultado$cifra[["grupos"]])',
    )
    assert salida == "6 3"


def test_r_numero_barrido_igual_que_la_pieza(tmp_path):
    # Media de: 1234.56, 123, 123, 1234.56, -123, 100000, 12, 12.5,
    # 1.234 (un signo = decimal), 1250000, 1234.56 (US), 1500 (1,5e3);
    # «28,5 %» no es un número para la pieza y tampoco para R
    valores = [
        "1.234,56",
        "123 €",
        "€123",
        "1 234,56",
        "(123)",
        "1e5",
        "+12",
        "12,5",
        "1.234",
        "1.250.000",
        "1,234.56",
        "1,5e3",
        "28,5 %",
    ]
    esperado = (
        1234.56 + 123 + 123 + 1234.56 - 123 + 100000 + 12 + 12.5 + 1.234 + 1250000 + 1234.56 + 1500
    ) / (len(valores) - 1)
    datos_r = (
        "datos <- data.frame(valor = c("
        + ", ".join(f'"{v}"' for v in valores)
        + "), stringsAsFactors = FALSE)"
    )
    salida = _ejecutar_r(
        tmp_path,
        datos_r,
        codigo_r_fase2("una_muestra", {"columna_valor": "valor", "referencia": 0}),
        'cat(resultado$cifra[["filas_usadas"]], sprintf("%.10f", resultado$cifra[["media"]]))',
    )
    usadas, media = salida.split()
    assert int(float(usadas)) == len(valores) - 1
    assert math.isclose(float(media), esperado, rel_tol=1e-9)


def test_r_banco_descriptivos_y_agrupar_con_euro(tmp_path):
    pieza = PiezaBanco(
        "d", "p", "descriptivos", "D", {"columna_valor": "importe", "columna_grupo": "grupo"}
    )
    salida = _ejecutar_r(
        tmp_path,
        'datos <- data.frame(grupo = c("a", "a", "b"),'
        ' importe = c("10 €", "20 €", "(30 €)"), stringsAsFactors = FALSE)',
        codigo_r_generado(pieza),
        'cat(paste(resultado$grupo, resultado$media, sep = "=", collapse = ","))',
    )
    assert "a=15" in salida and "b=-30" in salida
    pieza = PiezaBanco(
        "g",
        "p",
        "agrupar_resumir",
        "G",
        {"agrupar_campos": ["grupo"], "medida": "sumar", "campo_medida": "v"},
    )
    salida = _ejecutar_r(
        tmp_path,
        'datos <- data.frame(grupo = c("a", "a", "b"),'
        ' v = c("1.234,56 €", "10 €", "5 €"), stringsAsFactors = FALSE)',
        codigo_r_generado(pieza),
        'cat(paste(resultado$Group.1, resultado$x, sep = "=", collapse = ","))',
    )
    assert "a=1244.56" in salida and "b=5" in salida


# -- 6. Servidor: copia / restaurar / borrar la misma cuenta --------------------


def _gestor_con_dos_cuentas(tmp_path):
    gestor = GestorServidor(tmp_path / "servidor", iniciar_programadores=False,
                       registro_abierto=True)  # apertura expresa
    admin, _ = gestor.registrar("admin@empresa.es", "frase larga segura", "1.1.1.1")
    otra, _ = gestor.registrar("otra@empresa.es", "frase larga segura", "1.1.1.1")
    return gestor, admin, otra


def test_copia_y_borrar_durante_restauracion_se_rechazan(tmp_path, monkeypatch):
    gestor, admin, otra = _gestor_con_dos_cuentas(tmp_path)
    copia = gestor.copia_cuenta(admin)
    copia_otra = gestor.copia_cuenta(otra)
    original = GestorServidor._validar_base_copia
    dentro = threading.Event()
    soltar = threading.Event()
    primera = [True]

    def validar_lento(ruta):
        if primera[0]:
            primera[0] = False
            dentro.set()
            assert soltar.wait(timeout=30)
        return original(ruta)

    monkeypatch.setattr(GestorServidor, "_validar_base_copia", staticmethod(validar_lento))
    resultado: dict = {}

    def restaurar():
        try:
            resultado["ok"] = gestor.restaurar_cuenta(admin, copia, max_bytes=100 * 1024 * 1024)
        except Exception as fallo:
            resultado["error"] = fallo

    hilo = threading.Thread(target=restaurar)
    hilo.start()
    try:
        assert dentro.wait(timeout=30)
        with pytest.raises(ErrorServidor) as fallo:
            gestor.copia_cuenta(admin)
        assert fallo.value.codigo == 409
        # Otra cuenta copia sin esperar.
        assert gestor.copia_cuenta(otra)
    finally:
        soltar.set()
        hilo.join(timeout=30)
    assert "error" not in resultado, resultado.get("error")
    assert resultado["ok"]["restaurada"] is True
    assert copia_otra


def test_restaurar_y_borrar_durante_copia_se_rechazan(tmp_path, monkeypatch):
    gestor, admin, otra = _gestor_con_dos_cuentas(tmp_path)
    copia = gestor.copia_cuenta(otra)
    original = GestorServidor._copia_cuenta_reservada
    dentro = threading.Event()
    soltar = threading.Event()

    def copia_lenta(self, cuenta):
        dentro.set()
        assert soltar.wait(timeout=30)
        return original(self, cuenta)

    monkeypatch.setattr(GestorServidor, "_copia_cuenta_reservada", copia_lenta)
    resultado: dict = {}

    def copiar():
        try:
            resultado["ok"] = gestor.copia_cuenta(otra)
        except Exception as fallo:
            resultado["error"] = fallo

    hilo = threading.Thread(target=copiar)
    hilo.start()
    try:
        assert dentro.wait(timeout=30)
        with pytest.raises(ErrorServidor) as fallo:
            gestor.restaurar_cuenta(otra, copia, max_bytes=100 * 1024 * 1024)
        assert fallo.value.codigo == 409
        assert "copia" in str(fallo.value)
        with pytest.raises(ErrorServidor) as fallo:
            gestor.borrar_cuenta_admin(admin, otra.correo)
        assert fallo.value.codigo == 409
    finally:
        soltar.set()
        hilo.join(timeout=30)
    assert "error" not in resultado, resultado.get("error")
    assert resultado["ok"]


def test_copia_o_restaurar_cuenta_borrada_no_la_resucita(tmp_path):
    gestor, admin, otra = _gestor_con_dos_cuentas(tmp_path)
    copia = gestor.copia_cuenta(otra)
    gestor.borrar_cuenta_admin(admin, otra.correo)
    carpeta = gestor.carpeta_cuenta(otra.id)
    assert not carpeta.exists()
    with pytest.raises(ErrorServidor):
        gestor.copia_cuenta(otra)
    assert not carpeta.exists()
    with pytest.raises(ErrorServidor):
        gestor.restaurar_cuenta(otra, copia, max_bytes=100 * 1024 * 1024)
    assert not carpeta.exists()


# -- 7. Coordenadas y catálogo ----------------------------------------------------


def test_coordenadas_nan_e_inf_se_rechazan_en_llano():
    for valor in (float("nan"), float("inf"), float("-inf")):
        with pytest.raises(ValueError, match="finito"):
            validar_decimal(valor, "x")
        with pytest.raises(ValueError, match="finito"):
            Nodo(
                id="n1",
                proyecto_id="p",
                tipo="accion",
                accion="filtrar",
                fuente_id=None,
                nombre="x",
                parametros={},
                x=valor,
                y=0,
            )
    assert validar_decimal(3, "x") == 3.0


@pytest.mark.parametrize(
    ("busqueda", "esperada"),
    [
        ("caducidades", "Vencimientos por urgencia"),
        ("citas", "Fechas que se pisan"),
        ("garantías", "Avisos y reparaciones por técnico"),
        ("incidencias", "Avisos y reparaciones por técnico"),
        ("descuentos", "Calcular una columna nueva"),
        ("devoluciones", "Ventas y stock de tienda"),
        ("menús", "Food cost de restaurante"),
        ("encuestas", "Cómo es una columna (descriptivos y frecuencias)"),
    ],
)
def test_catalogo_encuentra_tareas_nombradas_como_la_gente(busqueda, esperada):
    resultados = buscar_catalogo(busqueda)
    assert resultados and resultados[0]["nombre"] == esperada
