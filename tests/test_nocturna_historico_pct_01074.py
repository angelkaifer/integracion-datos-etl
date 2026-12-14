"""Nocturna ciclo 1: histórico con % y acumulado (0.10.74).

Simulación anual de autónomo, gestoría, analista, tienda y ecommerce:
la diferencia absoluta no basta para leer el mes (ticket de 80 € frente
a factura de 1.400 €); el histórico enseña también la variación en %
frente al cierre anterior y el acumulado de los cierres guardados.
Sin base honesta (primera foto o anterior a cero) no hay %.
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


def _proyecto_con_salida(servicio, csv_inicial):
    proyecto = servicio.crear_proyecto("Ventas mensuales", "")
    fuente = servicio.subir_fuente(proyecto["id"], "ventas.csv", csv_inicial)
    flujo = servicio.obtener_flujo(proyecto["id"])
    nodos = flujo["nodos"] + [
        {
            "id": "salida1",
            "tipo": "salida",
            "accion": None,
            "fuente_id": None,
            "nombre": "Ventas",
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
    return proyecto["id"], fuente["id"], salida_id


def test_historico_pct_y_acumulado_cuadran(servicio):
    """350 → 470 (+34,29 %) → 350 (−25,53 %); acumulado 350/820/1170."""
    pid, fid, salida_id = _proyecto_con_salida(
        servicio, b"sede,importe\nNorte,100\nSur,250\n"
    )
    servicio.ejecutar_transformacion(pid)
    servicio.guardar_foto_salida(pid, salida_id, "Cierre enero", "2026-01-31")
    servicio.recargar_fuente(pid, fid, "ventas.csv", b"sede,importe\nNorte,470\n")
    servicio.ejecutar_transformacion(pid)
    servicio.guardar_foto_salida(pid, salida_id, "Cierre febrero", "2026-02-28")
    servicio.recargar_fuente(pid, fid, "ventas.csv", b"sede,importe\nNorte,350\n")
    servicio.ejecutar_transformacion(pid)
    servicio.guardar_foto_salida(pid, salida_id, "Cierre marzo", "2026-03-31")

    historico = servicio.listar_salidas(pid)[0]["historico_fotos"]
    totales = [f["totales"][0] for f in historico]
    assert [t["total"] for t in totales] == [350, 470, 350]
    assert [t["diferencia"] for t in totales] == [None, 120, -120]
    assert [t["diferencia_pct"] for t in totales] == [None, 34.29, -25.53]
    assert [t["acumulado"] for t in totales] == [350, 820, 1170]


def test_sin_base_no_hay_pct(servicio):
    """Anterior a cero: diferencia sí, % no (no se inventa)."""
    pid, fid, salida_id = _proyecto_con_salida(
        servicio, b"sede,importe\nNorte,100\nSur,-100\n"
    )
    servicio.ejecutar_transformacion(pid)
    servicio.guardar_foto_salida(pid, salida_id, "Cierre enero", "2026-01-31")
    servicio.recargar_fuente(pid, fid, "ventas.csv", b"sede,importe\nNorte,50\n")
    servicio.ejecutar_transformacion(pid)
    servicio.guardar_foto_salida(pid, salida_id, "Cierre febrero", "2026-02-28")

    totales = [f["totales"][0] for f in servicio.listar_salidas(pid)[0]["historico_fotos"]]
    assert totales[1]["diferencia"] == 50
    assert totales[1]["diferencia_pct"] is None
    assert totales[1]["acumulado"] == 50


def test_interfaz_ensena_pct_y_acumulado():
    """Salida enseña % y acumulado junto a la diferencia."""
    assert "diferencia_pct" in HTML
    assert "acumulado de los cierres guardados" in HTML
    assert "· acumulado " in HTML


def test_version_01074():
    """Versión de la entrega en paquete, módulo y README."""
    assert 'version = "0.10.74"' in (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert '__version__ = "0.10.74"' in (RAIZ / "src/etlmaster/__init__.py").read_text(
        encoding="utf-8"
    )
    assert "## Estado (0.10.74)" in (RAIZ / "README.md").read_text(encoding="utf-8")
