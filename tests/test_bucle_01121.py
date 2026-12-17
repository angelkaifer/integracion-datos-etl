"""0.11.26: parámetros de plantilla, BC3, XLSX, duplicados y servidor."""

import io
import re
import zipfile

from fastapi.testclient import TestClient
from openpyxl import Workbook

from etlmaster import __version__
from etlmaster.api import _hosts_permitidos, _tope_subida_mb, crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.formatos import leer_archivo_con_avisos
from etlmaster.nodos import ejecutar_accion
from etlmaster.persistencia import crear_repositorio
from etlmaster.plantillas import plantilla_por_id
from etlmaster.tipos import Columna, Tabla


def test_version() -> None:
    assert __version__ == "0.11.116"


def test_plantillas_parametros_que_el_nodo_lee() -> None:
    conciliar = plantilla_por_id("conciliar-banco-facturas")
    assert conciliar is not None
    params = [p["parametros"] for p in conciliar["pasos"]]
    assert any(p.get("reparto") is True for p in params)
    for pid in ("sec-agrupar-total", "sec-excepciones-reglas", "sec-ratio-rendimiento"):
        plantilla = plantilla_por_id(pid)
        assert plantilla is not None
        ordenes = [p["parametros"] for p in plantilla["pasos"] if p["accion"] == "ordenar"]
        assert ordenes and all(o.get("direccion") == "descendente" for o in ordenes)


def test_food_cost_ingreso_real_no_precio_medio() -> None:
    plantilla = plantilla_por_id("food-cost-restaurante")
    assert plantilla is not None
    medidas = next(
        p["parametros"]["medidas"] for p in plantilla["pasos"] if p["accion"] == "agrupar_resumir"
    )
    assert any(m["campo"] == "ingreso_linea" and m["medida"] == "sumar" for m in medidas)


def test_bc3_factor_cero_e_invalido() -> None:
    bc3 = (
        b"~C|CAP#||Cap|0|\n~C|P1|ud|Partida|10|\n~C|P2|ud|Otra|20|\n~D|CAP#|P1\\0\\5\\P2\\abc\\2|\n"
    )
    _c, filas, avisos = leer_archivo_con_avisos("a.bc3", bc3)
    por_codigo = {f["codigo"]: f for f in filas}
    assert por_codigo["P1"]["cantidad"] == "0"
    assert por_codigo["P1"]["importe"] == "0.00"
    assert por_codigo["P2"]["cantidad"] == ""
    assert any("factor" in a.lower() for a in avisos)


def test_xlsx_namespace_prefijo_y_literal_porcentaje() -> None:
    libro = Workbook()
    hoja = libro.active
    hoja.append(["ciudad", "venta", "pct"])
    hoja.append(["Sevilla", 10, 5])
    hoja.append([None, 20, 0.285])
    hoja.merge_cells("A2:A3")
    hoja["B4"] = "=SUM(B2:B3)"
    hoja["C2"].number_format = '0"%"'
    hoja["C3"].number_format = "0.0%"
    destino = io.BytesIO()
    libro.save(destino)
    datos = destino.getvalue()
    with zipfile.ZipFile(io.BytesIO(datos)) as zin:
        nombres = zin.namelist()
        hoja_xml = next(n for n in nombres if n.startswith("xl/worksheets/sheet"))
        contenido = {n: zin.read(n) for n in nombres}
    xml = contenido[hoja_xml].decode()
    xml = xml.replace(
        ' xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"',
        ' xmlns:x="http://schemas.openxmlformats.org/spreadsheetml/2006/main"',
    )
    xml = re.sub(r"<(/?)([A-Za-z][\w.-]*)", r"<\1x:\2", xml)
    contenido[hoja_xml] = xml.encode()
    salida = io.BytesIO()
    with zipfile.ZipFile(salida, "w") as zout:
        for nombre, valor in contenido.items():
            zout.writestr(nombre, valor)
    _c, filas, avisos = leer_archivo_con_avisos("a.xlsx", salida.getvalue())
    assert filas[1]["ciudad"] == "Sevilla"
    assert filas[0]["pct"] == 5
    assert filas[1]["pct"] == "28,5 %"
    assert any("fórmula" in a for a in avisos)


def test_quitar_duplicados_clave_canonica() -> None:
    tabla = Tabla(
        columnas=[Columna("correo", "email"), Columna("importe", "numero")],
        filas=[
            {"correo": "x@e.com", "importe": "1"},
            {"correo": "X@e.com", "importe": 1.0},
            {"correo": "y@e.com", "importe": "01"},
        ],
    )
    resultado = ejecutar_accion("quitar_duplicados", {}, [tabla])
    assert len(resultado.tabla.filas) == 2


def test_config_env_hosts_y_tope(monkeypatch, tmp_path) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".env").write_text(
        "ETLMASTER_HOSTS_PERMITIDOS=datos.example.com\nETLMASTER_MAX_SUBIDA_MB=1\n"
    )
    monkeypatch.delenv("ETLMASTER_HOSTS_PERMITIDOS", raising=False)
    monkeypatch.delenv("ETLMASTER_MAX_SUBIDA_MB", raising=False)
    assert "datos.example.com" in _hosts_permitidos()
    assert _tope_subida_mb() == 1


def test_cuerpo_chunked_con_tope(tmp_path) -> None:
    repo = crear_repositorio(f"sqlite:///{tmp_path / 'a.db'}")
    cliente = TestClient(crear_app(Servicio(repo)), raise_server_exceptions=False)

    def trozos():
        yield b'{"x":"' + b"a" * (17 * 1024 * 1024) + b'"}'

    respuesta = cliente.post(
        "/api/proyectos", content=trozos(), headers={"content-type": "application/json"}
    )
    assert respuesta.status_code == 413
