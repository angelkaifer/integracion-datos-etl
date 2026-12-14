"""Segunda capa de plantillas secundarias por problema (18).

Cada plantilla secundaria resuelve un problema listado en las guías de
sector: flujo con huecos sin datos, informe preparado, encontrable con
las palabras del problema y cuadre a mano con datos de ejemplo.
"""

import csv
import io
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.persistencia import crear_repositorio
from etlmaster.plantillas import buscar_plantillas, catalogo_plantillas

# plantilla -> (palabras del problema, datos por fuente, filas, columna, total)
CASOS = {
    "sec-duplicados-calidad": (
        "cuotas duplicadas filas vacias sin importe",
        {"principal.csv": b"entidad,fecha,importe\nA,2026-01-01,50\n"
         b"A,2026-01-01,50\nB,2026-01-02,\nC,2026-01-03,20\n"},
        2, "importe", Decimal("70"),
    ),
    "sec-variantes-limpieza": (
        "mismo canal escrito de varias formas mayusculas espacios",
        {"principal.csv": b"entidad,estado,importe\n web ,pagada,10\n"
         b"WEB,PAGADA,20\ntelefono,pendiente,5\n"},
        3, "importe", Decimal("35"),
    ),
    "sec-texto-a-numeros": (
        "importe como texto coma decimal simbolo euro no suma",
        {"principal.csv": "entidad,importe\nA,\"1.234,56 €\"\nB,\"80,00\"\n".encode()},
        2, "importe", Decimal("1314.56"),
    ),
    "sec-sin-pareja": (
        "filas sin pareja no esta en la otra lista huerfanos",
        {"principal.csv": b"entidad,importe\nA,10\nB,20\nC,30\n",
         "lista-maestra.csv": b"entidad,importe\nA,10\nB,20\n"},
        1, "importe", Decimal("30"),
    ),
    "sec-agrupar-total": (
        "total por cliente cuanto debe cada uno deuda total",
        {"principal.csv": b"entidad,importe\nA,10\nA,15\nB,40\n"},
        2, "importe_total", Decimal("65"),
    ),
    "sec-arqueo-parcial": (
        "pago parcial paga una parte resto pendiente arqueo",
        {"principal.csv": b"entidad,esperado,cobrado\nA,100,60\nB,50,50\n"},
        2, "cobrado", Decimal("110"),
    ),
    "sec-vencimientos-proximos": (
        "vencimientos proximos vence esta semana caducan lotes",
        {"principal.csv": b"entidad,importe,vencimiento\nA,10,2020-01-01\n"
         b"B,20,2099-01-01\n"},
        2, "importe", Decimal("30"),
    ),
    "sec-excepciones-reglas": (
        "excepciones supera presupuesto cancelados devueltos stock negativo",
        {"principal.csv": b"entidad,estado,importe\nA,pagada,10\n"
         b"B,pendiente,30\nC,pendiente,20\n"},
        2, "importe", Decimal("50"),
    ),
    "sec-apilar-archivos": (
        "apilar archivos cada plataforma archivo distinto juntar exportaciones",
        {"origen-a.csv": b"entidad,fecha,importe\nA,2026-01-01,10\n"
         b"B,2026-01-02,20\n",
         "origen-b.csv": b"entidad,fecha,importe\nC,2026-01-01,30\n"},
        3, "importe", Decimal("60"),
    ),
    "sec-mes-nuevo-repetir": (
        "mes nuevo repetir archivo nuevo cada mes rehacer resumen",
        {"principal.csv": b"entidad,fecha,importe\nA,2026-02-01,10\n"
         b"A,2026-02-01,10\nA,2026-02-02,15\n"},
        1, "importe_total", Decimal("25"),
    ),
    "sec-serie-temporal": (
        "evolucion mes a mes comparar mes anterior historico meses",
        {"principal.csv": b"entidad,fecha,importe\nA,2026-01-05,10\n"
         b"A,2026-01-20,5\nA,2026-02-03,30\n"},
        2, "importe_total", Decimal("45"),
    ),
    "sec-repetir-por-grupo": (
        "separado por sede lista por comunidad cada responsable lo suyo",
        {"principal.csv": b"grupo,entidad,importe\nNorte,A,10\n"
         b"Norte,A,5\nSur,B,40\n"},
        2, "importe_total", Decimal("55"),
    ),
    "sec-informe-direccion": (
        "informe para direccion ensenar a mi socio resumen para ensenar",
        {"principal.csv": b"entidad,importe\nA,10\nA,15\nB,40\n"},
        2, "importe_total", Decimal("65"),
    ),
    "sec-ratio-rendimiento": (
        "ratio rendimiento coste por unidad por superficie",
        {"principal.csv": b"entidad,importe,base\nA,100,10\nB,90,30\n"},
        2, "ratio", Decimal("13"),
    ),
    "sec-reponer-fabricar": (
        "reponer stock bajo minimo lista reposicion cuanto pedir",
        {"principal.csv": b"entidad,stock,stock_minimo\nA,2,10\nB,20,10\n"},
        1, "cantidad_a_reponer", Decimal("8"),
    ),
    "sec-prorrateo-reparto": (
        "prorrateo repartir gasto reparto proporcional entre socios",
        {"principal.csv": b"entidad,peso\nA,1\nB,2\nC,2\n"},
        3, "parte del total", Decimal("1000"),
    ),
    "sec-solapes": (
        "solapes fechas se pisan polizas solapadas doble reserva",
        {"principal.csv": b"entidad,inicio,fin\nA,2026-01-01,2026-01-10\n"
         b"A,2026-01-05,2026-01-15\nA,2026-02-01,2026-02-05\n"},
        3, "nº de solapes", Decimal("2"),
    ),
    "sec-relacionar-externa": (
        "relacionar externa consumo clima serie externa fecha",
        {"principal.csv": b"fecha,importe\n2026-01-01,10\n2026-01-02,20\n",
         "serie-externa.csv": b"fecha,valor_externo\n2026-01-01,5\n"
         b"2026-01-02,7\n"},
        2, "valor_externo", Decimal("12"),
    ),
}


@pytest.fixture()
def servicio(tmp_path):
    """Servicio real con SQLite temporal."""
    return Servicio(crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db"))


@pytest.fixture()
def cliente(servicio):
    """Cliente HTTP sobre el servicio de la prueba."""
    return TestClient(crear_app(servicio))


@pytest.mark.parametrize("plantilla_id", list(CASOS))
def test_secundaria_descubrimiento_flujo_y_cuadre(
    cliente, servicio, plantilla_id
):
    """Se encuentra con sus palabras, monta huecos y cuadra a mano."""
    palabras, datos, filas, columna, total = CASOS[plantilla_id]
    assert buscar_plantillas(palabras)[0]["plantilla"]["id"] == plantilla_id

    creada = cliente.post(
        "/api/proyectos/desde-plantilla", json={"plantilla_id": plantilla_id}
    )
    assert creada.status_code == 201, creada.text
    resumen = creada.json()
    assert resumen["ultima_ejecucion"] is None
    detalle = servicio.detalle_proyecto(resumen["id"])
    for fuente in detalle["fuentes"]:
        assert fuente["num_filas"] == 0
        assert fuente["cargas"] == []
    assert len(servicio.dashboard(resumen["id"])["informes"]) == 1

    for fuente in detalle["fuentes"]:
        servicio.recargar_fuente(
            resumen["id"], fuente["id"], fuente["nombre"], datos[fuente["nombre"]]
        )
    servicio.ejecutar_transformacion(resumen["id"])
    salida = servicio.listar_salidas(resumen["id"])[0]
    assert salida["num_filas"] == filas
    contenido, _, _ = servicio.descargar_salida(resumen["id"], salida["id"], "csv")
    registros = list(
        csv.DictReader(io.StringIO(contenido.decode("utf-8-sig")), delimiter=";")
    )
    assert len(registros) == filas
    suma = sum(Decimal(r[columna].replace(",", ".")) for r in registros)
    assert suma == total


def test_secundarias_sin_datos_precargados():
    """Ninguna secundaria trae filas: solo huecos e informe preparado."""
    secundarias = [p for p in catalogo_plantillas() if p["id"].startswith("sec-")]
    assert secundarias
    for plantilla in secundarias:
        assert "filas" not in plantilla
        assert plantilla["informe"]
        assert plantilla["ejemplo_guiado"]["entrada"]
        for fuente in plantilla["fuentes"]:
            assert "Aún sin cargar" in fuente["hueco"]
