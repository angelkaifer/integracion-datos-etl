"""Calidad: reglas por tipo y resultado real (nodos separados desde 0.11.42)."""

from pathlib import Path

from etlmaster.nodos import catalogo_menu, ejecutar_accion
from etlmaster.tipos import Columna, Tabla

HTML = (Path(__file__).parents[1] / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")


def _tabla(tipo, valores, nombre="col"):
    return Tabla((Columna(nombre, tipo),), [{nombre: v} for v in valores])


def _calidad(tabla, regla):
    return ejecutar_accion(
        "comprobar_calidad", {"reglas_calidad": [regla], "modo": "marcar"}, [tabla]
    )


def test_dos_nodos_en_catalogo():
    acciones = [a for g in catalogo_menu() for a in g["acciones"]]
    assert "comprobar_datos" in [a["id"] for a in acciones]
    calidad = next(a for a in acciones if a["id"] == "comprobar_calidad")
    assert calidad["nombre"] == "Comprobar calidad"


def test_proyecto_antiguo_comprobar_datos_sigue_ejecutando():
    tabla = _tabla("texto", ["12345678Z", "12345678A"], "nif")
    r = ejecutar_accion(
        "comprobar_datos",
        {"columna": "nif", "comprobacion": "nif", "modo": "marcar"},
        [tabla],
    )
    assert [f["nif es válido"] for f in r.tabla.filas] == [True, False]



def test_formato_hora():
    """El formato de hora se elige en «Comprobar datos»."""
    import pytest

    with pytest.raises(ValueError, match="Comprobar datos"):
        _calidad(
            _tabla("hora", ["09:30"]),
            {"columna": "col", "regla": "formato_hora", "valor": "hh:mm"},
        )

def test_rango_duracion_y_lista_fecha_y_unico_si_no():
    r = _calidad(
        _tabla("duracion", ["7:30", "12:00"]),
        {"columna": "col", "regla": "rango", "valor": "1:00", "valor2": "8:00"},
    )
    assert [bool(f["motivo de calidad"]) for f in r.tabla.filas] == [False, True]
    r = _calidad(
        _tabla("fecha", ["2026-01-05", "2026-02-01"]),
        {"columna": "col", "regla": "lista", "valor": "2026-01-05"},
    )
    assert [bool(f["motivo de calidad"]) for f in r.tabla.filas] == [False, True]
    r = _calidad(
        _tabla("si_no", ["sí", "si", "no"]),
        {"columna": "col", "regla": "unico"},
    )
    assert [bool(f["motivo de calidad"]) for f in r.tabla.filas] == [True, True, False]


def test_editor_todos_los_tipos_y_resultado_real():
    for tipo in (
        "texto",
        "entero",
        "numero",
        "porcentaje",
        "fecha",
        "fecha_hora",
        "hora",
        "duracion",
        "si_no",
        "email",
        "url",
    ):
        assert f"  {tipo}: [" in HTML
    assert "\"formato_hora\"" not in HTML
    assert "resultadoRealCalidad" in HTML
    assert "En la muestra que llega" in HTML
    assert "comprobar_datos: {" in HTML
