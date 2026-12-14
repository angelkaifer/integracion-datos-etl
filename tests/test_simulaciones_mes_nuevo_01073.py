"""Simulaciones: excepciones del mes nuevo e histórico (0.10.79).

Al repetir el flujo el mes siguiente con archivo nuevo, las
excepciones se ven y se tratan sin romper lo guardado: columnas
nuevas/ausentes, valores nuevos y valores que no encajan, con la
carga anterior conservada. Y el crecimiento histórico: foto
congelada por mes, comparación contra meses anteriores sin perderlos
y cuentas reconciliadas en Salida.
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


def _proyecto_ventas(servicio):
    proyecto = servicio.crear_proyecto("Ventas mensuales", "")
    fuente = servicio.subir_fuente(
        proyecto["id"],
        "ventas.csv",
        b"sede,canal,importe\nNorte,web,100\nSur,web,200\nNorte,telefono,50\n",
    )
    return proyecto["id"], fuente["id"]


def test_mes_nuevo_excepciones_visibles_y_tratables(servicio):
    """Columna nueva, ausente, valor nuevo y valor que no encaja."""
    proyecto_id, fuente_id = _proyecto_ventas(servicio)
    # Febrero: entra «descuento», se va «canal», aparece la sede
    # «Este» y un importe que no encaja («mucho» en columna numérica
    # ya no: la detección lo haría texto; se usa fecha mala en su
    # columna para el aviso de tipo).
    detalle = servicio.recargar_fuente(
        proyecto_id,
        fuente_id,
        "ventas.csv",
        b"sede,importe,descuento,fecha\n"
        b"Norte,120,5,2026-02-03\nEste,80,0,2026-02-04\n"
        b"Sur,210,10,ayer\n",
    )
    excepciones = detalle["excepciones_mes_nuevo"]
    assert excepciones["columnas_nuevas"] == ["descuento", "fecha"]
    assert excepciones["columnas_ausentes"] == ["canal"]
    assert excepciones["valores_nuevos"] == [{"columna": "sede", "valores": ["Este"], "total": 1}]
    assert excepciones["filas_antes"] == 3
    assert excepciones["filas_ahora"] == 3
    assert excepciones["valores_no_encajan"] >= 1
    texto = " ".join(excepciones["que_hacer"])
    assert "no rompen lo guardado" in texto
    assert "meses anteriores no se toca" in texto
    assert "Buscar y reemplazar" in texto
    assert "Deshacer u Omitir" in texto and "no queda rastro" in texto
    # Lo guardado no se rompe: historial con las dos cargas y la
    # anterior intacta (3 filas, con su canal).
    assert len(detalle["cargas"]) == 2
    panel = servicio.filas_fuente(proyecto_id, fuente_id)
    assert panel["total_general"] == 3


def test_mes_sin_excepciones_no_avisa(servicio):
    """Mismo esquema y mismos valores: sin bloque de excepciones."""
    proyecto_id, fuente_id = _proyecto_ventas(servicio)
    detalle = servicio.recargar_fuente(
        proyecto_id,
        fuente_id,
        "ventas.csv",
        b"sede,canal,importe\nNorte,web,110\nSur,telefono,190\n",
    )
    assert "excepciones_mes_nuevo" not in detalle


def test_recarga_conserva_hueco_de_plantilla(servicio):
    """Recargar no borra el detalle de la fuente (hueco de plantilla)."""
    creada = servicio.crear_proyecto_desde_plantilla("coste-rutas-transporte")
    detalle = servicio.detalle_proyecto(creada["id"])
    fuente = detalle["fuentes"][0]
    recargada = servicio.recargar_fuente(
        creada["id"],
        fuente["id"],
        fuente["nombre"],
        b"matricula,conductor,fecha,kilometros,litros,importe\n1234ABC,Ana,2026-01-05,200,60,90\n",
    )
    assert recargada["detalle"]["plantilla"] == "coste-rutas-transporte"
    assert "Suelta aquí" in recargada["detalle"]["hueco"]


def _flujo_a_salida(servicio, proyecto_id):
    flujo = servicio.obtener_flujo(proyecto_id)
    fuente_nodo = flujo["nodos"][0]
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
            "origen_id": fuente_nodo["id"],
            "destino_id": "salida1",
            "salida": "correcta",
            "puerto": 0,
        }
    ]
    servicio.guardar_flujo(proyecto_id, nodos, conexiones)
    return servicio.listar_salidas(proyecto_id)[0]["id"]


def test_historico_foto_por_mes_sin_perder_anteriores(servicio):
    """Tres cierres: cada foto se compara con la anterior y cuadra."""
    proyecto_id, fuente_id = _proyecto_ventas(servicio)
    salida_id = _flujo_a_salida(servicio, proyecto_id)

    servicio.ejecutar_transformacion(proyecto_id)
    servicio.guardar_foto_salida(proyecto_id, salida_id, "Cierre enero", "2026-01-31")

    servicio.recargar_fuente(
        proyecto_id,
        fuente_id,
        "ventas.csv",
        b"sede,canal,importe\nNorte,web,120\nSur,web,210\nEste,web,80\nNorte,web,60\n",
    )
    servicio.ejecutar_transformacion(proyecto_id)
    servicio.guardar_foto_salida(proyecto_id, salida_id, "Cierre febrero", "2026-02-28")

    servicio.recargar_fuente(
        proyecto_id,
        fuente_id,
        "ventas.csv",
        b"sede,canal,importe\nNorte,web,130\nSur,web,220\n",
    )
    servicio.ejecutar_transformacion(proyecto_id)
    servicio.guardar_foto_salida(proyecto_id, salida_id, "Cierre marzo", "2026-03-31")

    salida = servicio.listar_salidas(proyecto_id)[0]
    historico = salida["historico_fotos"]
    assert [f["nombre"] for f in historico] == [
        "Cierre enero",
        "Cierre febrero",
        "Cierre marzo",
    ]
    assert [f["fecha"] for f in historico] == ["2026-01-31", "2026-02-28", "2026-03-31"]
    assert [f["filas"] for f in historico] == [3, 4, 2]
    assert [f["diferencia_filas"] for f in historico] == [None, 1, -2]
    totales = {f["nombre"]: f["totales"][0] for f in historico}
    assert totales["Cierre enero"]["total"] == 350
    assert totales["Cierre enero"]["diferencia"] is None
    assert totales["Cierre febrero"]["total"] == 470
    assert totales["Cierre febrero"]["diferencia"] == 120
    assert totales["Cierre marzo"]["total"] == 350
    assert totales["Cierre marzo"]["diferencia"] == -120


def test_interfaz_excepciones_e_historico():
    """Recarga enseña excepciones; Salida, el histórico mes a mes."""
    assert "excepciones_mes_nuevo" in HTML
    assert "excepciones.resumen" in HTML
    assert "Histórico mes a mes" in HTML
    assert "historico_fotos" in HTML
    assert "sin perder los " in HTML


def test_version_01073():
    """Versión de la entrega en paquete, módulo y README."""
    assert 'version = "0.10.79"' in (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert '__version__ = "0.10.79"' in (RAIZ / "src/etlmaster/__init__.py").read_text(
        encoding="utf-8"
    )
    assert "## Estado (0.10.79)" in (RAIZ / "README.md").read_text(encoding="utf-8")
