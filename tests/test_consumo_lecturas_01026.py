"""Consumo entre lecturas (0.10.26): contador energía exacto."""

import pytest

from etlmaster.nodos import accion_por_id, catalogo_menu, ejecutar_accion
from fabricas import hacer_tabla


def _lecturas():
    return hacer_tabla(
        [("contador", "texto"), ("fecha", "texto"), ("kwh", "numero")],
        [
            {"contador": "luz", "fecha": "2026-01-31", "kwh": 1310},
            {"contador": "luz", "fecha": "2026-01-01", "kwh": 1000},
            {"contador": "luz", "fecha": "2026-03-02", "kwh": 1550},
            {"contador": "agua", "fecha": "2026-01-01", "kwh": 50},
            {"contador": "agua", "fecha": "2026-01-11", "kwh": 65},
        ],
    )


def test_consumo_dias_y_por_dia_exactos():
    r = ejecutar_accion(
        "consumo_entre_lecturas",
        {"columnas_grupo": ["contador"], "columna_fecha": "fecha", "columna_lectura": "kwh"},
        [_lecturas()],
    )
    luz = [f for f in r.tabla.filas if f["contador"] == "luz"]
    assert [
        (
            f["consumo del periodo"],
            f["días del periodo"],
            f["consumo por día"],
            f["estado de la lectura"],
        )
        for f in luz
    ] == [
        (None, None, None, "primera lectura"),
        (310, 30, 10.3333, "normal"),
        (240, 30, 8, "normal"),
    ]
    agua = [f for f in r.tabla.filas if f["contador"] == "agua"]
    assert agua[1]["consumo del periodo"] == 15
    assert agua[1]["consumo por día"] == 1.5
    assert "consumo total 565" in r.avisos[0]


def test_lectura_que_baja_a_error_y_siguiente_resta_de_la_buena():
    tabla = hacer_tabla(
        [("fecha", "fecha"), ("kwh", "entero")],
        [
            {"fecha": "2026-01-01", "kwh": 1000},
            {"fecha": "2026-02-01", "kwh": 900},
            {"fecha": "2026-03-01", "kwh": 1200},
        ],
    )
    r = ejecutar_accion(
        "consumo_entre_lecturas", {"columna_fecha": "fecha", "columna_lectura": "kwh"}, [tabla]
    )
    assert [f["consumo del periodo"] for f in r.tabla.filas] == [None, 200]
    assert len(r.filas_error) == 1
    assert "un contador no baja solo" in r.filas_error[0].motivo


def test_reinicio_y_vuelta_declarados():
    tabla = hacer_tabla(
        [("fecha", "fecha"), ("kwh", "entero")],
        [{"fecha": "2026-01-01", "kwh": 99990}, {"fecha": "2026-02-01", "kwh": 10}],
    )
    base = {"columna_fecha": "fecha", "columna_lectura": "kwh"}
    r = ejecutar_accion(
        "consumo_entre_lecturas", {**base, "si_baja": "vuelta", "tope_contador": 99999}, [tabla]
    )
    assert r.tabla.filas[1]["consumo del periodo"] == 20
    assert r.tabla.filas[1]["estado de la lectura"] == "vuelta de contador"
    r = ejecutar_accion("consumo_entre_lecturas", {**base, "si_baja": "reinicio"}, [tabla])
    assert r.tabla.filas[1]["consumo del periodo"] == 10
    assert r.tabla.filas[1]["estado de la lectura"] == "reinicio de contador"


def test_hueco_mismo_dia_y_errores():
    tabla = hacer_tabla(
        [("contador", "texto"), ("fecha", "texto"), ("kwh", "texto")],
        [
            {"contador": "luz", "fecha": "2026-01-01", "kwh": "100"},
            {"contador": "luz", "fecha": "2026-01-01", "kwh": "110"},
            {"contador": "luz", "fecha": "2026-04-01", "kwh": "400"},
            {"contador": "", "fecha": "2026-01-01", "kwh": "5"},
            {"contador": "luz", "fecha": "31/02/2026", "kwh": "5"},
            {"contador": "luz", "fecha": "2026-05-01", "kwh": ""},
            {"contador": "luz", "fecha": "2026-05-01", "kwh": "-3"},
        ],
    )
    r = ejecutar_accion(
        "consumo_entre_lecturas",
        {"columnas_grupo": ["contador"], "columna_fecha": "fecha", "columna_lectura": "kwh"},
        [tabla],
    )
    assert r.tabla.filas[1]["días del periodo"] == 0
    assert r.tabla.filas[1]["consumo por día"] is None
    assert r.tabla.filas[2]["días del periodo"] == 90
    assert len(r.filas_error) == 4
    assert any("más de 45 días" in a for a in r.avisos)


def test_parametros_malos_en_llano():
    tabla = _lecturas()
    with pytest.raises(ValueError, match="distintas"):
        ejecutar_accion(
            "consumo_entre_lecturas",
            {"columna_fecha": "fecha", "columna_lectura": "fecha"},
            [tabla],
        )
    with pytest.raises(ValueError, match="tope"):
        ejecutar_accion(
            "consumo_entre_lecturas",
            {
                "columna_fecha": "fecha",
                "columna_lectura": "kwh",
                "si_baja": "vuelta",
                "tope_contador": 0,
            },
            [tabla],
        )


def test_catalogo_menu_y_buscador():
    accion = accion_por_id("consumo_entre_lecturas")
    assert accion["nombre"] == "Consumo entre lecturas"
    assert "contador" in accion["sinonimos"]
    menu = catalogo_menu()
    assert sum(len(g["acciones"]) for g in menu) == 48
    operaciones = next(g for g in menu if g["grupo"] == "Operaciones")
    assert len(operaciones["acciones"]) == 27
