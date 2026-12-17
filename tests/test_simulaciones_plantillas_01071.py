"""Simulaciones de utilidad real: plantillas que se encuentran (0.10.71).

De 24 perfiles simulados, 9 no encontraron plantilla con sus palabras:
distribuidora, constructora, energía, municipal y RRHH ya tenían
plantilla cercana (faltaban sus palabras); transporte, alojamiento,
servicios técnicos y administración de fincas no tenían. Ahora el
buscador «¿Qué quieres resolver?» las pone primeras con las palabras
de cada perfil, cada una lleva tarea en llano y ejemplo guiado
ficticio (sin datos del usuario, sin crear nada), y las 4 nuevas
montan flujo con huecos sin datos y cuadran a mano al soltar datos.
"""

import csv
import io
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.persistencia import crear_repositorio
from etlmaster.plantillas import buscar_plantillas, catalogo_plantillas, plantilla_por_id

RAIZ = Path(__file__).resolve().parents[1]

# Perfil -> (palabras que usaría, plantilla que debe salir primera)
PERFILES = {
    "distribuidora": (
        "reparto albaranes cajas rutas clientes",
        "descuadres-almacen-distribuidora",
    ),
    "constructora": (
        "certificaciones mediciones subcontratas obra",
        "control-economico-obra",
    ),
    "energía": ("factura luz placas solares autoconsumo", "consumo-energia"),
    "municipal": (
        "ayuntamiento intervencion gasto publico capitulos",
        "ejecucion-presupuestaria-municipal",
    ),
    "rrhh": ("nominas vacaciones bajas turnos empleados", "horas-rrhh"),
    "transporte": ("camiones conductores kilometros gasoil rutas", "coste-rutas-transporte"),
    "alojamiento": (
        "hotel reservas huespedes habitaciones ocupacion",
        "ocupacion-alojamiento",
    ),
    "servicios técnicos": (
        "avisos reparaciones tecnicos ordenes trabajo averias",
        "avisos-servicios-tecnicos",
    ),
    "administración de fincas": (
        "comunidad vecinos cuotas derramas propietarios morosos",
        "cuotas-comunidades-fincas",
    ),
}

NUEVAS = [
    "coste-rutas-transporte",
    "ocupacion-alojamiento",
    "avisos-servicios-tecnicos",
    "cuotas-comunidades-fincas",
]

DATOS = {
    "coste-rutas-transporte": {
        "viajes.csv": (
            b"matricula,conductor,fecha,kilometros,litros,importe\n"
            b"1234ABC,Ana,2026-01-05,200,60,90\n"
            b"1234ABC,Ana,2026-01-06,100,30,45\n"
            b"9999XYZ,Luis,2026-01-05,50,20,40\n"
        )
    },
    "ocupacion-alojamiento": {
        "reservas.csv": (
            b"habitacion,fecha_entrada,noches,importe,canal\n"
            b"101,2026-01-03,3,240,web\n"
            b"102,2026-01-10,2,160,web\n"
            b"201,2026-01-05,1,50,telefono\n"
        )
    },
    "avisos-servicios-tecnicos": {
        "avisos.csv": (
            b"tecnico,cliente,fecha,estado,horas,importe\n"
            b"Ana,Bar Sol,2026-01-05,hecho,2,120\n"
            b"Ana,Hotel Mar,2026-01-06,hecho,1,60\n"
            b"Ana,Bar Sol,2026-01-07,pendiente,0,0\n"
            b"Luis,Tienda Paz,2026-01-05,pendiente,0,0\n"
        )
    },
    "cuotas-comunidades-fincas": {
        "recibos-comunidades.csv": (
            b"comunidad,propietario,concepto,cuota,vencimiento,estado\n"
            b"Portal A,1A,cuota,50,2026-01-01,pendiente\n"
            b"Portal A,2B,cuota,50,2026-01-01,pendiente\n"
            b"Portal A,3C,cuota,50,2026-01-01,pagada\n"
            b"Portal B,1A,derrama,200,2026-01-01,pendiente\n"
        )
    },
}

# (filas de salida, columna a sumar, total exacto a mano)
CUADRE = {
    "coste-rutas-transporte": (2, "kilometros_total", Decimal("350")),
    "ocupacion-alojamiento": (2, "importe_total", Decimal("450")),
    "avisos-servicios-tecnicos": (3, "importe_total", Decimal("180")),
    "cuotas-comunidades-fincas": (2, "importe_pendiente", Decimal("300")),
}


@pytest.fixture()
def servicio(tmp_path):
    """Servicio real con SQLite temporal."""
    return Servicio(crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db"))


@pytest.fixture()
def cliente(servicio):
    """Cliente HTTP sobre el servicio de la prueba."""
    return TestClient(crear_app(servicio))


@pytest.mark.parametrize("perfil", list(PERFILES))
def test_buscador_encuentra_los_9_perfiles_con_sus_palabras(perfil):
    """Con las palabras del perfil, su plantilla sale la primera."""
    palabras, esperada = PERFILES[perfil]
    resultados = buscar_plantillas(palabras)
    assert resultados[0]["plantilla"]["id"] == esperada
    assert resultados[0]["puntos"] > resultados[1]["puntos"]


def test_catalogo_24_con_tarea_y_ejemplo_en_los_9(cliente):
    """368 plantillas; los 9 perfiles llevan tarea en llano y ejemplo."""
    plantillas = cliente.get("/api/plantillas").json()
    assert len(plantillas) == 368
    assert sum(p["tipo_catalogo"] != "sector_contextualizada" for p in plantillas) == 64
    por_id = {p["id"]: p for p in plantillas}
    for _, plantilla_id in PERFILES.values():
        plantilla = por_id[plantilla_id]
        assert plantilla["tarea_llano"]
        ejemplo = plantilla["ejemplo_guiado"]
        assert ejemplo["entrada"] and ejemplo["salida"]
        assert "fictici" in ejemplo["entrada"].lower()
    # El ejemplo es solo texto de tarjeta: el catálogo no trae filas.
    for plantilla in catalogo_plantillas():
        assert "filas" not in plantilla
        for fuente in plantilla["fuentes"]:
            assert "Aún sin cargar" in fuente["hueco"]


@pytest.mark.parametrize("plantilla_id", NUEVAS)
def test_plantilla_nueva_flujo_huecos_y_cuadre(cliente, servicio, plantilla_id):
    """Flujo montado, guía de 3 pasos, cero datos y cuadre a mano."""
    creada = cliente.post("/api/proyectos/desde-plantilla", json={"plantilla_id": plantilla_id})
    assert creada.status_code == 201, creada.text
    resumen = creada.json()
    assert resumen["ultima_ejecucion"] is None
    assert len(resumen["guia_plantilla"]) == 3
    detalle = servicio.detalle_proyecto(resumen["id"])
    for fuente in detalle["fuentes"]:
        assert fuente["num_filas"] == 0
        assert fuente["cargas"] == []
    assert len(servicio.dashboard(resumen["id"])["informes"]) == 1

    for fuente in detalle["fuentes"]:
        servicio.recargar_fuente(
            resumen["id"], fuente["id"], fuente["nombre"], DATOS[plantilla_id][fuente["nombre"]]
        )
    servicio.ejecutar_transformacion(resumen["id"])
    salida = servicio.listar_salidas(resumen["id"])[0]
    filas, columna, total = CUADRE[plantilla_id]
    assert salida["num_filas"] == filas
    contenido, _, _ = servicio.descargar_salida(resumen["id"], salida["id"], "csv")
    registros = list(csv.DictReader(io.StringIO(contenido.decode("utf-8-sig")), delimiter=";"))
    assert len(registros) == filas
    suma = sum(Decimal(r[columna].replace(",", ".")) for r in registros)
    assert suma == total


def test_interfaz_ejemplo_guiado_sin_redireccion():
    """Tarjeta con tarea y ejemplo desplegable; nada se crea solo."""
    html = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
    assert "Partir desde una plantilla" in html
    # Catálogo cuadrado 0.11.7: categorías izquierda, tarjetas derecha,
    # detalle en el botón de información; nada se crea solo.
    assert 'class="catalogo-cuadrado"' in html
    assert "data-plantilla-info" in html
    assert "plantilla.tarea_llano" in html


def test_version_01071():
    """Versión de la entrega en paquete, módulo y README."""
    assert 'version = "0.11.110"' in (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert '__version__ = "0.11.110"' in (RAIZ / "src/etlmaster/__init__.py").read_text(
        encoding="utf-8"
    )
    assert "## Estado" not in (RAIZ / "README.md").read_text(encoding="utf-8")
    assert plantilla_por_id("coste-rutas-transporte") is not None
