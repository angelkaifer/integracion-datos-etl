"""Simulaciones: descubrimiento de R y de repetir por sede/grupo (0.10.72).

En Salida, el banco y qué piezas ejecutan R se descubren sin buscarlo,
en llano y sin abrumar, diciendo qué sigue funcionando sin R. En
Trabajo, si una fuente trae columna sede/grupo/centro, el lienzo
propone «Repetir pasos por cada…» sin crear nada hasta pulsar; la
salida juntada lleva la procedencia por grupo y cuentas reconciliadas.
"""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.dominio import Conexion, Nodo
from etlmaster.flujo import ejecutar_flujo
from etlmaster.persistencia import crear_repositorio
from fabricas import hacer_tabla

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")

PIEZAS_R = [
    "Comparar grupos",
    "Tabla de contingencia",
    "Correlación",
    "Regresión lineal",
    "Serie temporal",
    "Mi código R",
]


@pytest.fixture()
def servicio(tmp_path):
    """Servicio real con SQLite temporal."""
    return Servicio(crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db"))


def _proyecto_con_sede(servicio):
    proyecto = servicio.crear_proyecto("Ventas por sede", "")
    servicio.subir_fuente(
        proyecto["id"],
        "ventas.csv",
        b"sede,fecha,importe\nNorte,2026-01-05,100\nNorte,2026-01-06,50\n"
        b"Sur,2026-01-05,200\nEste,2026-01-07,25\n",
    )
    return proyecto["id"]


def test_salida_descubre_banco_y_piezas_r_sin_abrumar():
    """Bloque breve en Salida: piezas R y qué sigue sin R."""
    inicio = HTML.index('id="descubrimiento-r"')
    bloque = HTML[inicio : HTML.index("</div>", inicio)]
    for pieza in PIEZAS_R:
        assert pieza in bloque
    assert "ejecutan" in bloque and "R" in bloque
    assert "Sin R sigue funcionando todo lo demás" in bloque
    assert "descriptivos, frecuencias, gráficos" in bloque
    assert "En espera: falta R" in bloque
    assert "sin inventar ningún resultado" in bloque
    # Está en Salida, justo sobre el banco, no escondido en ayuda.
    assert HTML.index('id="etapa-salida"') < inicio < HTML.index('id="banco-zona"')


def test_lienzo_propone_repetir_por_sede_con_valores_reales(servicio):
    """Con columna sede y 3 valores, la propuesta sale en el flujo."""
    proyecto_id = _proyecto_con_sede(servicio)
    sugerencia = servicio.obtener_flujo(proyecto_id)["sugerencia_repetir"]
    assert sugerencia["columna"] == "sede"
    assert sugerencia["fuente"] == "ventas.csv"
    assert sugerencia["valores"] == 3
    assert sugerencia["ejemplos"] == ["Norte", "Sur", "Este"]
    # Y llega por la API, que es lo que lee el lienzo.
    cliente = TestClient(crear_app(servicio))
    flujo_api = cliente.get(f"/api/proyectos/{proyecto_id}/flujo").json()
    assert flujo_api["sugerencia_repetir"]["columna"] == "sede"


def test_sin_columna_de_grupo_no_se_propone_nada(servicio):
    """Sin sede/grupo/centro no hay aviso: nada de ruido."""
    proyecto = servicio.crear_proyecto("Clientes", "")
    servicio.subir_fuente(proyecto["id"], "clientes.csv", b"nombre,correo\nAna,a@x.es\n")
    assert servicio.obtener_flujo(proyecto["id"])["sugerencia_repetir"] is None


def test_con_caja_ya_creada_no_se_repite_la_propuesta(servicio):
    """Si ya repites por sede, el aviso desaparece."""
    proyecto_id = _proyecto_con_sede(servicio)
    flujo = servicio.obtener_flujo(proyecto_id)
    nodos = flujo["nodos"] + [
        {
            "id": "caja1",
            "tipo": "repetir",
            "accion": "repetir_por_cada",
            "fuente_id": None,
            "nombre": "Repetir por cada sede",
            "parametros": {"columna": "sede", "entradas": [{"modo": "repartida"}]},
            "x": 400,
            "y": 40,
            "padre_id": None,
        }
    ]
    guardado = servicio.guardar_flujo(proyecto_id, nodos, flujo["conexiones"])
    assert guardado["sugerencia_repetir"] is None


def test_repetir_por_sede_junta_con_procedencia_y_cuentas():
    """Salida juntada: sede en cada fila y cuentas que cuadran."""
    ventas = hacer_tabla(
        [("sede", "texto"), ("importe", "numero")],
        [
            {"sede": "Norte", "importe": "100"},
            {"sede": "Norte", "importe": "50"},
            {"sede": "Sur", "importe": "200"},
            {"sede": "Este", "importe": "25"},
        ],
    )
    nodos = [
        Nodo("f", "p", "fuente", None, "ventas", "Ventas", {}, 0, 0),
        Nodo(
            "caja",
            "p",
            "repetir",
            "repetir_por_cada",
            None,
            "Repetir por cada sede",
            {"columna": "sede", "entradas": [{"modo": "repartida"}], "recogida": False},
            300,
            40,
        ),
        Nodo(
            "resumen",
            "p",
            "accion",
            "agrupar_resumir",
            None,
            "Total de la sede",
            {
                "agrupar": [],
                "medidas": [{"campo": "importe", "medida": "sumar", "nombre": "total"}],
            },
            340,
            120,
            padre_id="caja",
        ),
        Nodo("salida", "p", "salida", None, None, "Por sede", {}, 900, 40),
    ]
    conexiones = [
        Conexion("c1", "p", "f", "caja", "correcta", 0),
        Conexion("c2", "p", "caja", "resumen", "entrada_0", 0),
        Conexion("c3", "p", "resumen", "caja", "salida_caja", 0),
        Conexion("c4", "p", "caja", "salida", "correcta", 0),
    ]
    resultados = ejecutar_flujo(nodos, conexiones, {"ventas": ventas})
    caja = resultados["caja"]
    assert caja.estado == "completado"
    # Procedencia: cada fila juntada dice su sede, en orden estable.
    assert [(f["sede"], str(f["total"])) for f in caja.tabla.filas] == [
        ("Norte", "150"),
        ("Sur", "200"),
        ("Este", "25"),
    ]
    # Cuentas reconciliadas: entraron 4, salieron 3 (una por sede),
    # sin apartadas; el total juntado es el de la entrada (375).
    assert caja.filas_entrada == 4
    assert len(caja.tabla.filas) == 3
    assert caja.filas_error == ()
    assert sum(float(f["total"]) for f in caja.tabla.filas) == 375
    assert any("3 valores, 3 filas juntadas" in aviso for aviso in caja.avisos)


def test_interfaz_aviso_repetir_sin_crear_nada_solo():
    """El aviso propone y crea solo al pulsar; se puede descartar."""
    assert 'id="aviso-repetir-sede"' in HTML
    assert "¿Lo mismo por cada " in HTML
    assert "Crear la caja «Repetir por cada " in HTML
    assert "Ahora no" in HTML
    assert "su procedencia" in HTML
    assert "cuentas reconciliadas" in HTML


def test_version_01072():
    """Versión de la entrega en paquete, módulo y README."""
    assert 'version = "0.10.75"' in (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert '__version__ = "0.10.75"' in (RAIZ / "src/etlmaster/__init__.py").read_text(
        encoding="utf-8"
    )
    assert "## Estado (0.10.75)" in (RAIZ / "README.md").read_text(encoding="utf-8")
