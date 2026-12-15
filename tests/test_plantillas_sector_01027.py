"""Plantillas opción C (0.10.27): asistente por tipo de negocio.

Decisión de Angel: Proyectos con tres tarjetas (crear, ejemplo/importar
y «Empieza con una plantilla» con botón Seleccionar) y ventana flotante
«¿Qué quieres resolver?». Catálogo como datos extensible: 8 plantillas
de sector priorizadas más las 3 genéricas de preparación. Al elegir:
flujo montado, huecos sin datos, salida e informe preparados.
"""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.persistencia import crear_repositorio
from etlmaster.plantillas import catalogo_plantillas

SECTOR = [
    "conciliar-banco-facturas",
    "resumen-trimestral-autonomo",
    "ventas-stock-tienda",
    "pedidos-tienda-online",
    "informe-mensual-agencia",
    "food-cost-restaurante",
    "control-economico-obra",
    "cobros-impagos",
]

DATOS = {
    "conciliar-banco-facturas": {
        "facturas.csv": (
            b"numero,cliente,tipo,fecha,total\n"
            b"F1,Ana,emitida,2026-01-05,500\n"
            b"P1,Proveedor,recibida,2026-01-06,80\n"
        ),
        "extracto-banco.csv": (
            b"fecha,concepto,importe\n2026-01-07,cobro F1,500\n2026-01-08,pago P1,-80\n"
        ),
    },
    "resumen-trimestral-autonomo": {
        "facturas.csv": (
            b"numero,tipo,fecha,base,iva,total\n"
            b"F1,emitida,2026-01-10,100,21,121\n"
            b"F2,emitida,2026-02-10,200,42,242\n"
            b"P1,recibida,2026-01-12,50,10.5,60.5\n"
        )
    },
    "ventas-stock-tienda": {
        "ventas.csv": b"producto,unidades,importe\nPan,10,15\nLeche,4,6\nPan,2,3\n",
        "inventario.csv": (b"producto,stock,stock_minimo,precio\nPan,3,5,1.5\nLeche,20,5,1.5\n"),
    },
    "pedidos-tienda-online": {
        "pedidos.csv": (
            b"id_pedido,fecha,canal,cliente,importe,estado\n"
            b"1,2026-01-03,web,Ana,50,enviado\n"
            b"2,2026-01-20,web,Luis,70,enviado\n"
            b"3,2026-02-02,tienda,Ana,30,entregado\n"
        )
    },
    "informe-mensual-agencia": {
        "campanas.csv": (
            b"cliente,mes,canal,inversion,conversiones,ingresos\n"
            b"Ana,2026-01,web,100,10,300\n"
            b"Ana,2026-01,redes,50,5,100\n"
        )
    },
    "food-cost-restaurante": {
        "ventas-platos.csv": b"plato,unidades,precio\nTortilla,10,12\nEnsalada,5,9\n",
        "costes-platos.csv": b"plato,coste_unitario\nTortilla,3\nEnsalada,2\n",
    },
    "control-economico-obra": {
        "partidas-obra.csv": (
            b"capitulo,partida,presupuesto,certificado\n"
            b"Cimentacion,Zapatas,1000,1000\n"
            b"Estructura,Pilares,2000,500\n"
            b"Estructura,Vigas,1000,500\n"
        )
    },
    "cobros-impagos": {
        "cuotas.csv": (
            b"cliente,concepto,cuota,vencimiento,estado\n"
            b"Ana,Enero,50,2020-01-10,pendiente\n"
            b"Luis,Enero,50,2020-01-10,pagada\n"
            b"Marta,Febrero,60,2999-02-10,pendiente\n"
        )
    },
}

FILAS_SALIDA = {
    "conciliar-banco-facturas": 2,
    "resumen-trimestral-autonomo": 2,
    "ventas-stock-tienda": 2,
    "pedidos-tienda-online": 2,
    "informe-mensual-agencia": 2,
    "food-cost-restaurante": 2,
    "control-economico-obra": 2,
    "cobros-impagos": 2,
}


@pytest.fixture()
def servicio(tmp_path):
    """Servicio real con SQLite temporal."""
    return Servicio(crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db"))


@pytest.fixture()
def cliente(servicio):
    """Cliente HTTP sobre el servicio de la prueba."""
    return TestClient(crear_app(servicio))


def test_catalogo_como_datos_extensible(cliente):
    """8 de sector primero, metadatos del asistente y huecos declarados."""
    respuesta = cliente.get("/api/plantillas")
    assert respuesta.status_code == 200, respuesta.text
    plantillas = respuesta.json()
    assert plantillas[0]["sector"] == "General"  # General primero en Todos
    assert {p["id"] for p in plantillas} >= set(SECTOR)
    assert len(plantillas) == 368
    assert sum(p["tipo_catalogo"] != "sector_contextualizada" for p in plantillas) == 64
    assert sum(p["tipo_catalogo"] == "sector_contextualizada" for p in plantillas) == 304
    for plantilla in plantillas:
        assert plantilla["sector"]
        assert plantilla["ritmo"]
        assert plantilla["para_quien"]
        assert plantilla["necesitas"]
        assert plantilla["obtienes"]
        assert plantilla["que_no_hace"].startswith("No ")
        assert plantilla["fuentes"]
        assert all("Suelta aquí" in f["hueco"] for f in plantilla["fuentes"])
        assert plantilla["pasos"]
    sectores = {p["sector"] for p in plantillas}
    assert {"Comercio", "Hostelería", "Construcción"} <= sectores
    # Mutar la copia no toca el catálogo: crecer es añadir datos.
    copia = catalogo_plantillas()
    copia[0]["nombre"] = "Cambiado"
    assert catalogo_plantillas()[0]["nombre"] != "Cambiado"


@pytest.mark.parametrize("plantilla_id", SECTOR)
def test_plantilla_sector_crea_flujo_y_ejecuta(cliente, servicio, plantilla_id):
    """Sin datos precargados; al soltar archivos, ejecuta y cuadra."""
    creada = cliente.post("/api/proyectos/desde-plantilla", json={"plantilla_id": plantilla_id})
    assert creada.status_code == 201, creada.text
    resumen = creada.json()
    assert resumen["ultima_ejecucion"] is None
    assert len(resumen["guia_plantilla"]) == 3
    detalle = servicio.detalle_proyecto(resumen["id"])
    assert detalle["fuentes"]
    for fuente in detalle["fuentes"]:
        assert fuente["num_filas"] == 0
        assert fuente["cargas"] == []
        assert "Suelta aquí" in fuente["detalle"]["hueco"]
    salida = servicio.listar_salidas(resumen["id"])[0]
    assert salida["estado_datos"]["codigo"] == "sin_ejecutar"
    informes = servicio.dashboard(resumen["id"])["informes"]
    assert len(informes) == 1

    for fuente in detalle["fuentes"]:
        servicio.recargar_fuente(
            resumen["id"],
            fuente["id"],
            fuente["nombre"],
            DATOS[plantilla_id][fuente["nombre"]],
        )
    servicio.ejecutar_transformacion(resumen["id"])
    salida = servicio.listar_salidas(resumen["id"])[0]
    assert salida["num_filas"] == FILAS_SALIDA[plantilla_id]


def test_interfaz_tres_tarjetas_y_asistente_c():
    """Proyectos: caminos directos + plantillas en ventana flotante C."""
    html = (Path(__file__).resolve().parents[1] / "src" / "etlmaster" / "interfaz.html").read_text(
        encoding="utf-8"
    )
    for texto in (
        "Crear proyecto en blanco",
        "Partir desde una plantilla",
        "Importar un proyecto",
        'id="boton-plantillas">Ver las plantillas</button>',
        "¿Qué quieres resolver?",
        'id="buscar-plantilla"',
        'id="sector-plantilla"',
        'id="ritmo-plantilla"',
        "Con el nombre de tu sector",
        "Encaja con tu búsqueda",
        'id="guia-plantilla"',
    ):
        assert texto in html, texto
    assert 'id="primera-vez"' not in html
    assert 'id="plantillas-puerta"' not in html
