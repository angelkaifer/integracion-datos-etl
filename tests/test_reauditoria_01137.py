"""Reauditoría puntos 2-5 del testeo: criterio veraz y plantillas."""

import csv
import io
from pathlib import Path

import pytest

from etlmaster.aplicacion import Servicio
from etlmaster.persistencia import crear_repositorio
from etlmaster.plantillas import plantilla_por_id

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")


@pytest.fixture()
def servicio(tmp_path):
    return Servicio(crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db"))


def _ejecutar(servicio, plantilla_id, variante, datos):
    proyecto = servicio.crear_proyecto_desde_plantilla(plantilla_id, variante)
    detalle = servicio.detalle_proyecto(proyecto["id"])
    for fuente in detalle["fuentes"]:
        servicio.recargar_fuente(
            proyecto["id"], fuente["id"], fuente["nombre"], datos[fuente["nombre"]]
        )
    servicio.ejecutar_transformacion(proyecto["id"])
    salida = servicio.listar_salidas(proyecto["id"])[0]
    contenido, _, _ = servicio.descargar_salida(proyecto["id"], salida["id"], "csv")
    filas = list(csv.DictReader(io.StringIO(contenido.decode("utf-8-sig")), delimiter=";"))
    return proyecto["id"], filas


def test_calidad_duracion_positivo_ejecuta():
    from etlmaster.nodos import ejecutar_accion
    from fabricas import hacer_tabla

    tabla = hacer_tabla(
        [("entidad", "texto"), ("tiempo", "duracion")],
        [
            {"entidad": "Ana", "tiempo": "7:30"},
            {"entidad": "Luis", "tiempo": "0:00"},
        ],
    )
    resultado = ejecutar_accion(
        "comprobar_calidad",
        {
            "reglas_calidad": [{"columna": "tiempo", "regla": "positivo"}],
            "modo": "error",
        },
        [tabla],
    )
    assert [f["entidad"] for f in resultado.tabla.filas] == ["Ana"]
    assert len(resultado.filas_error) == 1


def test_criterio_calidad_no_inventa_formato_ni_control():
    criterio = HTML.split("function criterioCalidadTexto", 1)[1].split(
        "function filaCalidadHtml", 1
    )[0]
    assert "solo que no esté vacía" in criterio
    assert "DOCUMENTOS_CON_CONTROL" in criterio
    assert "sin dígito ni letra de control" in criterio
    assert "ya no llega" in criterio
    assert "no vale para columnas" in criterio
    # Repinta al escribir, no solo al salir del campo.
    entrada = HTML.split('$("nodo-parametros").addEventListener("input"', 1)[1].split(
        '$("nodo-parametros").addEventListener("change"', 1
    )[0]
    assert "actualizarCamposCalidad" in entrada


def test_criterio_banco_todas_piezas_y_codigo_tocado():
    criterio = HTML.split("const CRITERIO_PIEZA_BANCO", 1)[1].split(
        "function actualizarCriterioPiezaBanco", 1
    )[0]
    for tipo in ("filtrar", "elegir_tabla", "texto_huecos", "mi_codigo_r"):
        assert tipo in criterio, tipo
    assert "codigo_tocado" in criterio
    assert "código editado manda" in criterio
    assert "grupo_a" in criterio and "grupo_b" in criterio
    assert "minimo" in criterio and "maximo" in criterio


def test_partir_unir_no_une_el_importe(servicio):
    plantilla = plantilla_por_id("gen-partir-unir-texto")
    columnas = [c[0] for c in plantilla["fuentes"][0]["columnas"]]
    assert "ciudad" in columnas
    datos = {
        "principal.csv": "entidad;ciudad;importe\nAna García;Sevilla;100\n".encode()
    }
    _, filas = _ejecutar(servicio, "gen-partir-unir-texto", "unir-columnas", datos)
    assert filas[0]["entidad_completa"] == "Ana García Sevilla"
    _, filas = _ejecutar(servicio, "gen-partir-unir-texto", "partir-columna", datos)
    assert (filas[0]["nombre"], filas[0]["apellidos"]) == ("Ana", "García")


def test_grafico_variante_texto_sin_pieza_grafico(servicio):
    datos = {"datos.csv": b"grupo;importe\nTienda;100\nOnline;50\nTienda;25\n"}
    proyecto_id, filas = _ejecutar(
        servicio, "gen-hacer-grafico", "informe-en-texto", datos
    )
    assert filas[0]["importe_total"] == "125"
    tipos = {p["tipo"] for p in servicio.obtener_banco(proyecto_id)["piezas"]}
    assert "grafico" not in tipos
    informe = servicio.dashboard(proyecto_id)["informes"][0]
    assert informe["medida"] == "sumar"
    assert informe["campo_medida"] == "importe_total"


def test_limpiar_y_grafico_para_quien_concreto():
    for plantilla_id in ("gen-limpiar-excel", "gen-hacer-grafico"):
        para_quien = plantilla_por_id(plantilla_id)["para_quien"]
        assert "problema concreto" not in para_quien
        assert len(para_quien) > 30


def test_limpiar_repetido_que_difiere_en_otra_columna_se_queda(servicio):
    datos = {
        "excel-sucio.csv": (
            "entidad;fecha;importe;concepto\n"
            "Ana García;2026-01-05;100;enero\n"
            "Ana García;2026-01-05;100;febrero\n"
            "Ana García;2026-01-05;100;enero\n"
        ).encode()
    }
    _, filas = _ejecutar(
        servicio, "gen-limpiar-excel", "repetidos-e-imposibles", datos
    )
    assert [f["concepto"] for f in filas] == ["enero", "febrero"]


def test_version_01137():
    assert 'version = "0.11.40"' in (RAIZ / "pyproject.toml").read_text(encoding="utf-8")


def test_limpiar_fecha_imposible_apartada_y_formato_unificado(servicio):
    datos = {
        "excel-sucio.csv": (
            b"entidad;fecha;importe\n"
            b"Ana;05/01/2026;10\nLuis;32/13/2026;20\nMarta;;30\n"
        )
    }
    _, filas = _ejecutar(servicio, "gen-limpiar-excel", "repetidos-e-imposibles", datos)
    assert [(f["entidad"], f["fecha"]) for f in filas] == [("Ana", "2026-01-05")]


def test_grafico_orden_informe_filas_y_grupo_sucio(servicio):
    datos = {
        "datos.csv": (
            b"grupo;importe\nTienda;100\nOnline;50\n Tienda ;25\nOnline;\n;999\n"
        )
    }
    proyecto_id, filas = _ejecutar(
        servicio, "gen-hacer-grafico", "informe-con-grafico", datos
    )
    assert [(f["grupo"], f["importe_total"], f["filas"]) for f in filas] == [
        ("Tienda", "125", "2"),
        ("Online", "50", "2"),
    ]
    informe = servicio.dashboard(proyecto_id)["informes"][0]
    assert informe["resumen_texto"].index("Tienda") < informe["resumen_texto"].index("Online")


def test_partir_espacios_sucios(servicio):
    datos = {
        "principal.csv": "entidad;ciudad;importe\n Ana  García ; Sevilla ;100\n".encode()
    }
    _, filas = _ejecutar(servicio, "gen-partir-unir-texto", "partir-columna", datos)
    assert filas[0]["nombre"] == "Ana"
    assert filas[0]["apellidos"].strip() == "García"


def test_r_firmante_duplicado_o_distinto_bloquea():
    from etlmaster.r_externo import MotorRscript as MotorR

    for sujeto in (
        "CN=Martyn Plummer, O=Otra Empresa",
        "CN=Martyn Plummer, CN=Otra Persona",
        "CN=, O=Martyn Plummer",
    ):
        ok, _ = MotorR._decision_firma("Valid", sujeto, True)
        assert not ok, sujeto
    ok, _ = MotorR._decision_firma(
        "Valid", "CN=Martyn Plummer, O=Martyn Plummer", True
    )
    assert ok


def test_limpiar_buscable_por_xlsx(servicio):
    from etlmaster.catalogo_fase2 import buscar_catalogo

    ids = [p["plantilla_id"] for p in buscar_catalogo("xlsx")]
    assert "gen-limpiar-excel" in ids
