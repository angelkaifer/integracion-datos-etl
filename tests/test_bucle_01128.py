"""0.11.28: dimensión XLSX, moneda, rowspan, duplicados, cuentas y catálogo."""

import io
import re
import struct
import zipfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from etlmaster import __version__
from etlmaster.api import crear_app
from etlmaster.dominio import Columna, Tabla
from etlmaster.formatos import leer_archivo_con_avisos
from etlmaster.nodos import ejecutar_accion
from etlmaster.servidor import ErrorServidor, GestorServidor

RAIZ = Path(__file__).resolve().parents[1]
INTERFAZ = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")


def test_version():
    assert __version__ == "0.11.122"


# -- XLSX: la dimensión declarada no manda sobre las celdas reales ----------


def _xlsx_con_dimension(dimension: str) -> bytes:
    from openpyxl import Workbook

    libro = Workbook()
    hoja = libro.active
    hoja.append(["ciudad", "importe"])
    hoja.append(["Sevilla", 10])
    hoja.append(["Cádiz", 20])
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
                datos = re.sub(
                    rb'<dimension ref="[^"]*"\s*/>',
                    f'<dimension ref="{dimension}"/>'.encode(),
                    datos,
                )
            zout.writestr(nombre, datos)
    return salida.getvalue()


@pytest.mark.parametrize("dimension", ["A1:A1", "A1:XFD1048576", "B2:C3"])
def test_xlsx_dimension_mentirosa_no_recorta_ni_rechaza(dimension):
    columnas, filas, _avisos = leer_archivo_con_avisos("x.xlsx", _xlsx_con_dimension(dimension))
    assert columnas == ["ciudad", "importe"]
    assert filas == [
        {"ciudad": "Sevilla", "importe": 10},
        {"ciudad": "Cádiz", "importe": 20},
    ]


# -- Moneda: # decimales, secciones, ODS con 3 decimales y XLS --------------


def _xlsx_monedas() -> bytes:
    from openpyxl import Workbook

    libro = Workbook()
    hoja = libro.active
    hoja.append(["a", "b", "c", "d", "e"])
    hoja.append([1.2, 1.234, -1.234, 5, 0])
    formatos = [
        "#,##0.## €",
        "#,##0.0# €",
        "#,##0.00 €;[Red]-#,##0.000 $",
        "#,##0.00_);(#,##0.00 €)",
        "#,##0.00 €;-#,##0.00 €;0.00 €",
    ]
    for columna, formato in enumerate(formatos, start=1):
        hoja.cell(row=2, column=columna).number_format = formato
    bufer = io.BytesIO()
    libro.save(bufer)
    return bufer.getvalue()


def test_moneda_formato_almohadilla_y_secciones():
    _columnas, filas, avisos = leer_archivo_con_avisos("x.xlsx", _xlsx_monedas())
    assert filas[0] == {
        "a": "1,2 €",
        "b": "1,234 €",
        "c": "-1,234 $",
        "d": "5,00 €",
        "e": "0,00 €",
    }
    assert any("monedas distintas" in aviso for aviso in avisos)


def _ods_celdas(celdas_datos: str) -> bytes:
    contenido = f"""<?xml version="1.0"?>
<office:document-content xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0"
 xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0"
 xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0">
<office:body><office:spreadsheet><table:table table:name="Datos">
<table:table-row>
<table:table-cell office:value-type="string"><text:p>importe</text:p></table:table-cell>
<table:table-cell office:value-type="string"><text:p>nota</text:p></table:table-cell>
</table:table-row>
<table:table-row>{celdas_datos}</table:table-row>
</table:table></office:spreadsheet></office:body></office:document-content>"""
    bufer = io.BytesIO()
    with zipfile.ZipFile(bufer, "w") as paquete:
        paquete.writestr("mimetype", "application/vnd.oasis.opendocument.spreadsheet")
        paquete.writestr("content.xml", contenido)
    return bufer.getvalue()


def test_ods_moneda_tres_decimales_no_redondea():
    datos = _ods_celdas(
        '<table:table-cell office:value-type="currency" office:currency="EUR" '
        'office:value="1.234"><text:p>1,234 €</text:p></table:table-cell>'
        '<table:table-cell office:value-type="string"><text:p>x</text:p></table:table-cell>'
    )
    _columnas, filas, _avisos = leer_archivo_con_avisos("x.ods", datos)
    assert filas[0]["importe"] == "1,234 €"


def test_ods_lista_en_celda_llega_entera():
    datos = _ods_celdas(
        '<table:table-cell office:value-type="float" office:value="1">'
        "<text:p>1</text:p></table:table-cell>"
        '<table:table-cell office:value-type="string"><text:list>'
        "<text:list-item><text:p>primero</text:p></text:list-item>"
        "<text:list-item><text:p>segundo</text:p><text:list>"
        "<text:list-item><text:p>anidado</text:p></text:list-item>"
        "</text:list></text:list-item></text:list></table:table-cell>"
    )
    _columnas, filas, _avisos = leer_archivo_con_avisos("x.ods", datos)
    assert filas[0]["nota"] == "primero\nsegundo\nanidado"


def _xls_moneda() -> bytes:
    """BIFF8 mínimo: una columna con formato moneda personalizado."""

    def registro(tipo, datos=b""):
        return struct.pack("<HH", tipo, len(datos)) + datos

    def bof(tipo):
        return registro(0x0809, struct.pack("<HHHHII", 0x0600, tipo, 0x0DBB, 0x07CC, 0x41, 6))

    cadenas = ["importe"]
    sst = struct.pack("<II", 1, 1) + struct.pack("<HB", len(cadenas[0]), 1)
    sst += cadenas[0].encode("utf-16-le")
    formato = "#,##0.00 €"

    def xf(clave):
        return registro(0x00E0, struct.pack("<HHHBBBBIIH", 0, clave, 0, 0, 0, 0, 0, 0, 0, 0))

    globales = bof(0x0005) + registro(0x0042, struct.pack("<H", 1200))
    globales += registro(
        0x041E, struct.pack("<HHB", 164, len(formato), 1) + formato.encode("utf-16-le")
    )
    globales += xf(0) + xf(164)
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
    hoja += registro(0x0200, struct.pack("<IIHHH", 0, 2, 0, 1, 0))
    hoja += registro(0x00FD, struct.pack("<HHHI", 0, 0, 0, 0))
    hoja += registro(0x0203, struct.pack("<HHHd", 1, 0, 1, 1234.56))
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


def test_xls_moneda_llega_escrita_y_avisada():
    _columnas, filas, avisos = leer_archivo_con_avisos("x.xls", _xls_moneda())
    assert filas == [{"importe": "1.234,56 €"}]
    assert any("moneda" in aviso for aviso in avisos)


# -- HTML rowspan=0, ZIP duplicados, BC3 repetidos, JSON precisión ----------


def test_html_rowspan_cero_hasta_el_fin_de_su_grupo():
    html = b"""<table><thead><tr><th>ciudad</th><th>venta</th></tr></thead>
<tbody><tr><td rowspan="0">Sevilla</td><td>10</td></tr>
<tr><td>20</td></tr></tbody>
<tbody><tr><td>Cadiz</td><td>30</td></tr></tbody></table>"""
    _columnas, filas, avisos = leer_archivo_con_avisos("x.html", html)
    assert filas == [
        {"ciudad": "Sevilla", "venta": "10"},
        {"ciudad": "Sevilla", "venta": "20"},
        {"ciudad": "Cadiz", "venta": "30"},
    ]
    assert any("abarcan" in aviso for aviso in avisos)


def test_zip_duplicados_rechazo_llano_no_eleccion_indistinguible():
    bufer = io.BytesIO()
    with zipfile.ZipFile(bufer, "w") as paquete:
        paquete.writestr("datos.csv", "a\n1\n")
        paquete.writestr("datos.csv", "a\n2\n")
    with pytest.raises(ValueError, match="repetido"):
        leer_archivo_con_avisos("x.zip", bufer.getvalue())
    with pytest.raises(ValueError, match="repetido"):
        leer_archivo_con_avisos("x.zip", bufer.getvalue(), {"archivo_zip": "datos.csv"})


def test_bc3_repetidos_acumulan_y_avisan():
    bc3 = (
        "~V|X|FIEBDC-3/2024|Programa|\n"
        "~C|CAP#||Capítulo|0||0|\n"
        "~C|P1|ud|Partida uno|10||0|\n"
        "~C|P2|ud|Partida dos|20||0|\n"
        "~C|P1|ud|Partida uno|99||0|\n"
        "~T|P1|Primera descripción|\n"
        "~T|P1|Segunda descripción|\n"
        "~D|CAP#|P1\\1\\2\\|\n"
        "~D|CAP#|P2\\1\\3\\|\n"
        "~M|CAP#\\P1|1|2|\n"
        "~M|CAP#\\P1|1|7|\n"
    ).encode()
    _columnas, filas, avisos = leer_archivo_con_avisos("x.bc3", bc3)
    partidas = {f["codigo"]: f for f in filas if f["codigo"] in ("P1", "P2")}
    assert set(partidas) == {"P1", "P2"}  # el segundo ~D no pisa el primero
    assert partidas["P1"]["cantidad"] == "2"
    assert partidas["P2"]["cantidad"] == "3"
    texto = " ".join(avisos)
    assert "repetid" in texto and "P1" in texto


@pytest.mark.parametrize("nombre", ["x.json", "x.jsonl"])
def test_json_precision_llega_como_texto_avisado(nombre):
    if nombre.endswith("jsonl"):
        datos = b'{"a": 1.123456789012345678, "b": 0.1}\n'
    else:
        datos = b'[{"a": 1.123456789012345678, "b": 0.1, "c": {"x": 9007199254740993.0}}]'
    _columnas, filas, avisos = leer_archivo_con_avisos(nombre, datos)
    assert filas[0]["a"] == "1.123456789012345678"
    assert filas[0]["b"] == 0.1
    if "c" in filas[0]:
        assert "9007199254740993.0" in filas[0]["c"]
    assert any("precisión" in aviso for aviso in avisos)


# -- Calidad, comparar grupos, agrupar porcentaje, diamante ------------------



def test_calidad_marcar_cuentas_cuadran_con_la_salida():
    tabla = Tabla(
        (Columna("a", "numero"), Columna("b", "numero")),
        [{"a": -1, "b": 1}, {"a": 2, "b": 2}, {"a": -3, "b": 3}, {"a": 4, "b": 4}],
    )
    resultado = ejecutar_accion(
        "comprobar_calidad",
        {"modo": "marcar", "reglas_calidad": [{"columna": "a", "regla": "positivo"}]},
        [tabla],
    )
    assert len(resultado.tabla.filas) == 4
    assert "2 con problemas de 4" in resultado.avisos[0]


def test_calidad_tipo_correcto_ya_no_es_regla_de_calidad():
    """El tipo se comprueba en «Comprobar datos», no en calidad."""
    import pytest

    tabla = Tabla((Columna("fecha", "fecha"),), [{"fecha": "2026-12-31"}])
    with pytest.raises(ValueError, match="Comprobar datos"):
        ejecutar_accion(
            "comprobar_calidad",
            {"modo": "marcar",
             "reglas_calidad": [{"columna": "fecha", "regla": "tipo_correcto"}]},
            [tabla],
        )

def _entrada_banco(filas):
    from etlmaster.banco import CableBanco

    return {
        "cable": CableBanco(id="c", proyecto_id="p", origen_id="o", destino_id="g"),
        "origen_id": "o",
        "resultado": {
            "tabla": {
                "columnas": [
                    {"nombre": "grupo", "tipo": "texto"},
                    {"nombre": "valor", "tipo": "numero"},
                ],
                "filas": filas,
            }
        },
    }


def test_comparar_grupos_usadas_solo_los_elegidos():
    from etlmaster.banco import ErrorPiezaBanco, PiezaBanco, ejecutar_pieza

    filas = (
        [{"grupo": "A", "valor": v} for v in (1, 2, 3)]
        + [{"grupo": "B", "valor": v} for v in (4, 5)]
        + [{"grupo": "C", "valor": v} for v in (100, 200, 300, 400)]
        + [{"grupo": "A", "valor": None}, {"grupo": None, "valor": 9}]
    )
    pieza = PiezaBanco(
        id="g",
        proyecto_id="p",
        tipo="comparar_grupos",
        nombre="Comparar",
        parametros={
            "columna_grupo": "grupo",
            "columna_valor": "valor",
            "grupo_a": "A",
            "grupo_b": "B",
        },
    )
    with pytest.raises(ErrorPiezaBanco) as fallo:
        ejecutar_pieza(pieza, [_entrada_banco(filas)])
    datos = fallo.value.datos
    assert datos["filas_usadas"] == 5
    # Cuentas reconciliadas (S2): entran 11 = usadas 5 + ausentes 6
    # (2 vacíos + 4 de otros grupos no elegidos, desglosados abajo).
    assert datos["filas_entrada"] == 11
    assert datos["ausentes"] == 6
    assert datos["filas_entrada"] == datos["filas_usadas"] + datos["ausentes"]
    supuestos = " ".join(datos["supuestos"])
    assert "usadas en la comparación: 5" in supuestos
    assert "otros grupos" in supuestos and "4" in supuestos


def test_agrupar_porcentaje_pares_y_cuentas_coherentes():
    tabla = Tabla(
        (Columna("g", "texto"), Columna("coste", "numero"), Columna("ventas", "numero")),
        [
            {"g": "A", "coste": 50, "ventas": None},
            {"g": "A", "coste": None, "ventas": 100},
            {"g": "B", "coste": None, "ventas": 100},
            {"g": "C", "coste": 10, "ventas": 0},
            {"g": "D", "coste": 25, "ventas": 50},
        ],
    )
    resultado = ejecutar_accion(
        "agrupar_resumir",
        {
            "agrupar": ["g"],
            "medidas": [{"campo": "coste", "medida": "porcentaje", "campo_base": "ventas"}],
        },
        [tabla],
    )
    valores = {f["g"]: f["coste como % de ventas"] for f in resultado.tabla.filas}
    assert valores == {"A": None, "B": None, "C": None, "D": 50}
    texto = " ".join(resultado.avisos)
    assert "ninguna fila completa" in texto or "filas completas" in texto
    assert "«coste» no tiene valores" in texto
    assert "suma cero" in texto

    total = ejecutar_accion(
        "agrupar_resumir",
        {"agrupar": ["g"], "medidas": [{"campo": "coste", "medida": "porcentaje_total"}]},
        [tabla],
    )
    texto_total = " ".join(total.avisos)
    assert "«coste» no tiene valores" in texto_total
    assert "suma cero" not in texto_total


def test_diamante_errores_previos_no_se_duplican():
    from etlmaster.flujo import ejecutar_flujo
    from fabricas import conexion, nodo_accion, nodo_fuente

    tabla = Tabla(
        (Columna("id", "entero"), Columna("importe", "numero")),
        [{"id": 1, "importe": 10}, {"id": 2, "importe": "malo"}],
    )
    nodos = [
        nodo_fuente("n-fuente", "fuente-1", "datos.csv"),
        nodo_accion("n-b", "ordenar", {"columna": "id"}),
        nodo_accion("n-c", "ordenar", {"columna": "id"}),
        nodo_accion(
            "n-unir",
            "unir_tablas",
            {"clave_principal": "id", "clave_secundaria": "id", "modo": "izquierda"},
        ),
    ]
    conexiones = [
        conexion("c1", "n-fuente", "n-b"),
        conexion("c2", "n-fuente", "n-c"),
        conexion("c3", "n-b", "n-unir", puerto=0),
        conexion("c4", "n-c", "n-unir", puerto=1),
    ]
    resultados = ejecutar_flujo(nodos, conexiones, {"fuente-1": tabla})
    assert resultados["n-b"].errores_previos == 1
    assert resultados["n-c"].errores_previos == 1
    assert resultados["n-unir"].errores_previos == 1


# -- Servidor: admin, content-type, cuota, copia recreada --------------------


@pytest.fixture()
def gestor(tmp_path):
    g = GestorServidor(tmp_path / "servidor", iniciar_programadores=False,
                       registro_abierto=True)  # apertura expresa
    yield g
    for cuenta in g.todas_las_cuentas():
        g._descartar_servicio(cuenta.id)


def test_admin_desactiva_en_curso_409_tambien_en_accion_combinada(gestor):
    admin, _ = gestor.registrar("admin@empresa.es", "frase larga segura", "1.1.1.1")
    cuenta, _ = gestor.registrar("ana@empresa.es", "frase larga segura", "1.1.1.2")
    servicio = gestor.servicio_de(cuenta)
    servicio._ejecuciones_en_curso["p"] = {}
    with pytest.raises(ErrorServidor) as fallo:
        gestor.accion_admin(admin, cuenta.correo, activa=False)
    assert fallo.value.codigo == 409
    assert gestor.cuenta_por_correo(cuenta.correo).activa


def test_content_type_duplicadas_se_rechazan(tmp_path):
    from etlmaster.aplicacion import Servicio
    from etlmaster.persistencia import crear_repositorio

    servicio = Servicio(crear_repositorio(f"sqlite:///{tmp_path}/x.db"))
    cliente = TestClient(crear_app(servicio), raise_server_exceptions=False)
    respuesta = cliente.post(
        "/api/proyectos",
        content=b'{"nombre": "P", "nombre": "Q"}',
        headers=[
            ("content-type", "text/plain"),
            ("content-type", "application/json"),
        ],
    )
    assert respuesta.status_code == 400, respuesta.text
    assert "Content-Type" in respuesta.text
    assert servicio.listar_proyectos() == []


def _cliente_con_cuota(gestor):
    cliente = TestClient(crear_app(servidor=gestor), raise_server_exceptions=False)
    registro = cliente.post(
        "/api/cuenta/registro",
        json={"correo": "ana@empresa.es", "contrasena": "frase larga segura"},
    )
    csrf = registro.json()["csrf"]
    cuenta = gestor.cuenta_por_correo("ana@empresa.es")
    gestor.fijar_cuota_admin(cuenta, cuenta.correo, 2)
    proyecto = cliente.post(
        "/api/proyectos", headers={"x-csrf-token": csrf}, json={"nombre": "P"}
    ).json()
    return cliente, csrf, cuenta, proyecto


def _csv_ancho() -> bytes:
    # El archivo cabe en la cuota previa, pero lo guardado (cada fila
    # como lista JSON con su carga) pesa más del doble: solo la
    # comprobación posterior puede cazarlo.
    cabecera = ",".join(f"c{indice}" for indice in range(30)) + "\n"
    fila = ",".join(["1"] * 30) + "\n"
    return (cabecera + fila * 20_000).encode()


def test_cuota_subida_comprueba_despues_y_deshace(gestor):
    cliente, csrf, cuenta, proyecto = _cliente_con_cuota(gestor)
    contenido = _csv_ancho()
    respuesta = cliente.post(
        f"/api/proyectos/{proyecto['id']}/fuentes",
        headers={"x-csrf-token": csrf},
        files={"archivo": ("datos.csv", contenido, "text/csv")},
    )
    assert respuesta.status_code == 413, respuesta.text
    detalle = cliente.get(f"/api/proyectos/{proyecto['id']}").json()
    assert detalle["fuentes"] == []
    assert not gestor.cuota_superada(cuenta)


def test_cuota_recarga_comprueba_despues_y_conserva_lo_anterior(gestor):
    cliente, csrf, cuenta, proyecto = _cliente_con_cuota(gestor)
    subida = cliente.post(
        f"/api/proyectos/{proyecto['id']}/fuentes",
        headers={"x-csrf-token": csrf},
        files={"archivo": ("datos.csv", b"a\n1\n", "text/csv")},
    )
    assert subida.status_code == 201, subida.text
    fuente_id = subida.json()["id"]
    respuesta = cliente.post(
        f"/api/proyectos/{proyecto['id']}/fuentes/{fuente_id}/recargar",
        headers={"x-csrf-token": csrf},
        files={"archivo": ("datos.csv", _csv_ancho(), "text/csv")},
    )
    assert respuesta.status_code == 413, respuesta.text
    detalle = cliente.get(f"/api/proyectos/{proyecto['id']}").json()
    assert len(detalle["fuentes"]) == 1
    assert detalle["fuentes"][0]["num_filas"] == 1
    assert not gestor.cuota_superada(cuenta)


def test_copia_cuenta_recreada_mismo_correo_se_restaura(gestor):
    admin, _ = gestor.registrar("admin@empresa.es", "frase larga segura", "1.1.1.1")
    cuenta, _ = gestor.registrar("ana@empresa.es", "frase larga segura", "1.1.1.2")
    gestor.servicio_de(cuenta).crear_proyecto("De Ana")
    copia = gestor.copia_cuenta(cuenta)
    gestor.borrar_cuenta_admin(admin, cuenta.correo)
    recreada, _ = gestor.registrar("ana@empresa.es", "otra frase larga", "1.1.1.3")
    assert recreada.id != cuenta.id
    resultado = gestor.restaurar_cuenta(recreada, copia, max_bytes=10_000_000)
    assert resultado["restaurada"] and resultado["proyectos"] == 1


# -- Programación: un fallo aísla y las omitidas cuentan ---------------------


def test_programacion_fallo_aisla_y_omitidas_cuentan(tmp_path, monkeypatch):
    from etlmaster.aplicacion import Servicio
    from etlmaster.persistencia import crear_repositorio

    ahora = datetime(2026, 12, 13, 10, 0, tzinfo=UTC)
    repo = crear_repositorio(f"sqlite:///{tmp_path}/x.db")
    servicio = Servicio(repo, reloj=lambda: ahora)
    proyecto = servicio.crear_proyecto_ejemplo()
    # G1.1 (D4): la pasada trae las fuentes o no ejecuta; el ejemplo
    # declara su ruta vigilada sobre una copia temporal del CSV.
    ruta_ejemplo = tmp_path / "ventas_sucias.csv"
    ruta_ejemplo.write_bytes(
        (RAIZ / "src/etlmaster/examples/ventas_sucias.csv").read_bytes())
    fuente_ejemplo = servicio.repo.listar_fuentes(proyecto["id"])[0]
    servicio.declarar_ruta_vigilada(proyecto["id"], fuente_ejemplo.id, str(ruta_ejemplo))
    primera = servicio.crear_programacion(
        proyecto["id"], {"nombre": "Primera", "frecuencia": "diaria", "hora": "07:30"}
    )
    segunda = servicio.crear_programacion(
        proyecto["id"], {"nombre": "Segunda", "frecuencia": "diaria", "hora": "07:30"}
    )
    ejecutar_real = servicio._ejecutar_programacion

    def ejecutar_con_fallo(programacion, prevista, origen, **kwargs):
        if programacion.id == primera["id"]:
            raise RuntimeError("fallo inesperado")
        return ejecutar_real(programacion, prevista, origen, **kwargs)

    monkeypatch.setattr(servicio, "_ejecutar_programacion", ejecutar_con_fallo)
    cerradas = servicio.revisar_programaciones(ahora + timedelta(days=1))
    estados = {c["programacion_id"]: c["estado"] for c in cerradas}
    assert estados[primera["id"]] in ("con_error", "omitida")
    assert estados[segunda["id"]] == "terminada"
    # La que falló avanza: no bloquea la siguiente revisión.
    assert servicio.revisar_programaciones(ahora + timedelta(days=1, minutes=1)) == []

    # Al arrancar tras varios días, la omitida dice cuántas veces tocaba.
    tercera = servicio.crear_programacion(
        proyecto["id"], {"nombre": "Tercera", "frecuencia": "diaria", "hora": "07:30"}
    )
    cerradas = servicio.revisar_programaciones(ahora + timedelta(days=4), al_arrancar=True)
    omitida = next(c for c in cerradas if c["programacion_id"] == tercera["id"])
    assert omitida["estado"] == "omitida"
    assert "3 veces" in omitida["error"] or "4 veces" in omitida["error"]
    repo.cerrar()


# -- Catálogo: la relevancia exacta primero ----------------------------------


def test_catalogo_relevancia_exacta_primero():
    from etlmaster.catalogo_fase2 import buscar_catalogo

    banco = buscar_catalogo("banco")
    assert banco[0]["plantilla_id"] == "conciliar-banco-facturas"
    ventas = buscar_catalogo("ventas")
    assert ventas[0]["puntos"] >= ventas[1]["puntos"]
    assert ventas[0]["plantilla_id"] in ("ventas-stock-tienda", "consolidar-sedes-analista")
    # Sin búsqueda, General sigue primero.
    assert buscar_catalogo("")[0]["tipo"] == "general"


def test_catalogo_ui_exacta_primero_en_pasos_banco_y_preguntas():
    assert "nombre === buscado" in INTERFAZ or "nombre == buscado" in INTERFAZ
    assert "tituloExacto" in INTERFAZ or "exactaBanco" in INTERFAZ
    assert "preguntaExacta" in INTERFAZ or "exactaPregunta" in INTERFAZ
