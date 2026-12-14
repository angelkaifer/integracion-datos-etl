"""Nocturna ciclo 3: corrección de un cierre en el histórico (0.10.78).

Simulación anual de fábrica, constructora, agencia, correduría y
energía: una certificación corregida, una factura refacturada o una
prima regularizada guardan otra foto con la misma fecha del cierre.
El histórico las enseñaba como un mes más y la diferencia se leía
como evolución mensual. Ahora se marcan como corrección de ese cierre.
"""

from pathlib import Path

import pytest

from etlmaster.aplicacion import Servicio
from etlmaster.persistencia import crear_repositorio

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")


@pytest.fixture()
def servicio(tmp_path):
    """Servicio real con SQLite temporal."""
    return Servicio(crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db"))


def test_segunda_foto_misma_fecha_es_correccion(servicio):
    """Enero, enero corregido y febrero: solo el segundo se marca."""
    proyecto = servicio.crear_proyecto("Certificaciones", "")
    fuente = servicio.subir_fuente(
        proyecto["id"], "cert.csv", b"capitulo,importe\nestructura,1000\n"
    )
    flujo = servicio.obtener_flujo(proyecto["id"])
    nodos = flujo["nodos"] + [
        {
            "id": "salida1",
            "tipo": "salida",
            "accion": None,
            "fuente_id": None,
            "nombre": "Certificado",
            "parametros": {},
            "x": 500,
            "y": 40,
            "padre_id": None,
        }
    ]
    conexiones = [
        {
            "id": "c1",
            "origen_id": flujo["nodos"][0]["id"],
            "destino_id": "salida1",
            "salida": "correcta",
            "puerto": 0,
        }
    ]
    servicio.guardar_flujo(proyecto["id"], nodos, conexiones)
    salida_id = servicio.listar_salidas(proyecto["id"])[0]["id"]

    servicio.ejecutar_transformacion(proyecto["id"])
    servicio.guardar_foto_salida(proyecto["id"], salida_id, "Cierre enero", "2026-01-31")
    servicio.recargar_fuente(
        proyecto["id"], fuente["id"], "cert.csv", b"capitulo,importe\nestructura,1150\n"
    )
    servicio.ejecutar_transformacion(proyecto["id"])
    servicio.guardar_foto_salida(
        proyecto["id"], salida_id, "Cierre enero corregido", "2026-01-31"
    )
    servicio.recargar_fuente(
        proyecto["id"], fuente["id"], "cert.csv", b"capitulo,importe\nestructura,1300\n"
    )
    servicio.ejecutar_transformacion(proyecto["id"])
    servicio.guardar_foto_salida(proyecto["id"], salida_id, "Cierre febrero", "2026-02-28")

    historico = servicio.listar_salidas(proyecto["id"])[0]["historico_fotos"]
    assert [f["nombre"] for f in historico] == [
        "Cierre enero",
        "Cierre enero corregido",
        "Cierre febrero",
    ]
    assert [f["misma_fecha_que_anterior"] for f in historico] == [False, True, False]
    # La comparación sigue cuadrando: +150 de corrección, +150 de febrero.
    assert [f["totales"][0]["diferencia"] for f in historico] == [None, 150, 150]


def test_interfaz_explica_la_correccion():
    """Salida dice que es corrección del cierre, no un mes más."""
    assert "misma_fecha_que_anterior" in HTML
    assert "corrección de ese " in HTML
    assert "no un mes más" in HTML


def test_version_01076():
    """Versión de la entrega en paquete, módulo y README."""
    assert 'version = "0.10.78"' in (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert '__version__ = "0.10.78"' in (RAIZ / "src/etlmaster/__init__.py").read_text(
        encoding="utf-8"
    )
    assert "## Estado (0.10.78)" in (RAIZ / "README.md").read_text(encoding="utf-8")
