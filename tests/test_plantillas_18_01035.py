"""Plantillas para los 18 tipos de negocio simulados (0.10.35).

El catálogo como datos pasa de 11 a 20: las 9 nuevas cubren analista
de macroempresa, distribuidora, inmobiliaria, fábrica, correduría,
energía, cooperativa, municipal y RRHH. Cada plantilla de sector
declara su entorno simulado; entre todas cubren los 18. Al elegir:
flujo montado, huecos sin datos, guía de tres pasos e informe, y al
soltar archivos de ejemplo la salida cuadra con cifras a mano.
"""

import csv
import io
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.persistencia import crear_repositorio
from etlmaster.plantillas import catalogo_plantillas

ENTORNOS_18 = {
    "autonomo",
    "gestoria",
    "analista",
    "tienda",
    "ecommerce",
    "restaurante",
    "distribuidora",
    "inmobiliaria",
    "clinica",
    "academia",
    "fabrica",
    "constructora",
    "agencia",
    "correduria",
    "energia",
    "cooperativa",
    "municipal",
    "rrhh",
    "transporte",
    "alojamiento",
    "servicios-tecnicos",
    "fincas",
}

NUEVAS = [
    "consolidar-sedes-analista",
    "descuadres-almacen-distribuidora",
    "leads-portales-inmobiliaria",
    "produccion-calidad-fabrica",
    "renovaciones-correduria",
    "consumo-energia",
    "entregas-cooperativa",
    "ejecucion-presupuestaria-municipal",
    "horas-rrhh",
]

DATOS = {
    "consolidar-sedes-analista": {
        "pedidos-sedes.csv": (
            b"sede,fecha,importe\nNorte,2026-01-05,100\nNorte,2026-01-20,50\nSur,2026-01-07,200\n"
        )
    },
    "descuadres-almacen-distribuidora": {
        "stock-programa.csv": b"referencia,stock_sistema\nA1,10\nB2,5\n",
        "recuento.csv": b"referencia,stock_contado\nA1,10\nB2,3\n",
    },
    "leads-portales-inmobiliaria": {
        "leads.csv": (
            b"portal,cliente,correo,fecha\n"
            b"Idealista,Ana,ana@ejemplo.es,2026-01-03\n"
            b"Fotocasa,Ana,ana@ejemplo.es,2026-01-04\n"
            b"Web,Luis,luis@ejemplo.es,2026-01-02\n"
        )
    },
    "produccion-calidad-fabrica": {
        "partes-turno.csv": (
            b"orden,turno,piezas_buenas,piezas_malas\n"
            b"OF1,manana,90,10\nOF1,tarde,80,20\nOF2,manana,50,0\n"
        )
    },
    "renovaciones-correduria": {
        "polizas.csv": (
            b"cliente,ramo,prima,vencimiento,estado\n"
            b"Ana,hogar,200,2020-01-10,vigente\n"
            b"Luis,auto,300,2020-01-10,anulada\n"
            b"Marta,vida,150,2999-02-10,vigente\n"
        )
    },
    "consumo-energia": {
        "curva-consumo.csv": (
            b"suministro,fecha,kwh\n"
            b"CUPS1,2026-01-01,10.5\nCUPS1,2026-01-02,9.5\nCUPS2,2026-01-01,20\n"
        )
    },
    "entregas-cooperativa": {
        "entregas.csv": (
            b"socio,parcela,kilos,importe\nAna,P1,100,50\nAna,P1,100,60\nLuis,P2,200,80\n"
        )
    },
    "ejecucion-presupuestaria-municipal": {
        "ejecucion.csv": (
            b"capitulo,partida,credito,obligaciones\n"
            b"1,Personal,1000,800\n1,Seguridad,500,500\n2,Obras,2000,500\n"
        )
    },
    "horas-rrhh": {
        "fichajes.csv": (
            b"empleado,centro,fecha,horas\n"
            b"E1,Norte,2026-01-05,8\nE1,Norte,2026-01-06,7.5\nE2,Sur,2026-01-05,8\n"
        )
    },
}

# (filas de salida, columna a sumar, total exacto a mano)
CUADRE = {
    "consolidar-sedes-analista": (2, "importe_total", Decimal("350")),
    "descuadres-almacen-distribuidora": (2, "diferencia", Decimal("-2")),
    "leads-portales-inmobiliaria": (2, None, None),
    "produccion-calidad-fabrica": (2, "buenas", Decimal("220")),
    "renovaciones-correduria": (2, "prima", Decimal("350")),
    "consumo-energia": (2, "kwh_total", Decimal("40")),
    "entregas-cooperativa": (2, "kilos_total", Decimal("400")),
    "ejecucion-presupuestaria-municipal": (2, "credito_total", Decimal("3500")),
    "horas-rrhh": (2, "horas_total", Decimal("23.5")),
}


@pytest.fixture()
def servicio(tmp_path):
    """Servicio real con SQLite temporal."""
    return Servicio(crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db"))


@pytest.fixture()
def cliente(servicio):
    """Cliente HTTP sobre el servicio de la prueba."""
    return TestClient(crear_app(servicio))


def test_catalogo_cubre_los_18_entornos(cliente):
    """368 plantillas (64 base + 304 de sector); entornos cubiertos."""
    respuesta = cliente.get("/api/plantillas")
    assert respuesta.status_code == 200, respuesta.text
    plantillas = respuesta.json()
    assert len(plantillas) == 368
    assert sum(p["tipo_catalogo"] != "sector_contextualizada" for p in plantillas) == 64
    assert sum(p["tipo_catalogo"] == "sector_contextualizada" for p in plantillas) == 304
    cubiertos = {e for p in plantillas for e in p["entornos"]}
    assert cubiertos == ENTORNOS_18
    for plantilla in plantillas:
        if plantilla["entornos"]:
            assert plantilla["tipos_negocio"]
            assert plantilla["sector"] != "General"
    ids = [p["id"] for p in catalogo_plantillas()]
    assert len(ids) == len(set(ids))
    for nueva in NUEVAS:
        assert nueva in ids


@pytest.mark.parametrize("plantilla_id", NUEVAS)
def test_plantilla_nueva_crea_flujo_y_cuadra(cliente, servicio, plantilla_id):
    """Sin datos precargados; al soltar el ejemplo, la salida cuadra."""
    creada = cliente.post("/api/proyectos/desde-plantilla", json={"plantilla_id": plantilla_id})
    assert creada.status_code == 201, creada.text
    resumen = creada.json()
    assert resumen["ultima_ejecucion"] is None
    assert len(resumen["guia_plantilla"]) == 3
    detalle = servicio.detalle_proyecto(resumen["id"])
    for fuente in detalle["fuentes"]:
        assert fuente["num_filas"] == 0
        assert fuente["cargas"] == []
        assert "Suelta aquí" in fuente["detalle"]["hueco"]
    assert len(servicio.dashboard(resumen["id"])["informes"]) == 1

    for fuente in detalle["fuentes"]:
        servicio.recargar_fuente(
            resumen["id"],
            fuente["id"],
            fuente["nombre"],
            DATOS[plantilla_id][fuente["nombre"]],
        )
    servicio.ejecutar_transformacion(resumen["id"])
    salida = servicio.listar_salidas(resumen["id"])[0]
    filas, columna, total = CUADRE[plantilla_id]
    assert salida["num_filas"] == filas
    contenido, _, _ = servicio.descargar_salida(resumen["id"], salida["id"], "csv")
    texto = contenido.decode("utf-8-sig")
    registros = list(csv.DictReader(io.StringIO(texto), delimiter=";"))
    assert len(registros) == filas
    if columna:
        suma = sum(Decimal(r[columna].replace(",", ".")) for r in registros)
        assert suma == total
