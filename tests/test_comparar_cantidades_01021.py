"""Comparar dos cantidades con tolerancia de redondeo (0.10.21).

Hueco de la tabla de cierre: caja diaria/arqueo de clínica con
tolerancia de redondeo. Conciliar ya tenía tolerancia de céntimos;
faltaba comparar esperado contra real sin esconder la diferencia.
"""

import pytest

from etlmaster.nodos import accion_por_id, catalogo_menu, ejecutar_accion
from fabricas import hacer_tabla


def _caja():
    return hacer_tabla(
        [("dia", "texto"), ("esperada", "numero"), ("contada", "numero")],
        [
            {"dia": "lunes", "esperada": 1250.00, "contada": 1250.00},
            {"dia": "martes", "esperada": 1250.00, "contada": 1249.99},
            {"dia": "miércoles", "esperada": 980.50, "contada": 980.52},
            {"dia": "jueves", "esperada": 1100.00, "contada": 1095.00},
        ],
    )


def test_arqueo_un_centimo_cuadra_y_diferencia_queda_escrita():
    resultado = ejecutar_accion(
        "comparar_cantidades",
        {"columna_esperada": "esperada", "columna_real": "contada"},
        [_caja()],
    )
    filas = resultado.tabla.filas
    assert [f["estado del arqueo"] for f in filas] == [
        "cuadra",
        "cuadra con diferencia de redondeo",
        "no cuadra",
        "no cuadra",
    ]
    # La diferencia nunca se esconde ni se redondea a cero.
    assert [f["diferencia"] for f in filas] == [0, -0.01, 0.02, -5]
    assert filas[1]["diferencia %"] == pytest.approx(-0.0008)
    assert not resultado.filas_error
    assert "1 cuadra exacto" in resultado.avisos[0]
    assert "1 con diferencia de redondeo" in resultado.avisos[0]
    assert "2 no cuadran" in resultado.avisos[0]
    # Suma de diferencias aceptadas, con signo y en valor absoluto.
    assert any("suman -0,01 con signo" in a for a in resultado.avisos)
    assert any("0,01 en valor absoluto" in a for a in resultado.avisos)
    assert any("suman -4,98" in a for a in resultado.avisos)


def test_tolerancia_cero_solo_exactas_y_dos_centimos_acepta():
    cero = ejecutar_accion(
        "comparar_cantidades",
        {
            "columna_esperada": "esperada",
            "columna_real": "contada",
            "tolerancia_centimos": 0,
        },
        [_caja()],
    )
    assert [f["estado del arqueo"] for f in cero.tabla.filas][1] == "no cuadra"

    dos = ejecutar_accion(
        "comparar_cantidades",
        {
            "columna_esperada": "esperada",
            "columna_real": "contada",
            "tolerancia_centimos": 2,
        },
        [_caja()],
    )
    assert [f["estado del arqueo"] for f in dos.tabla.filas] == [
        "cuadra",
        "cuadra con diferencia de redondeo",
        "cuadra con diferencia de redondeo",
        "no cuadra",
    ]
    # -0,01 + 0,02 = 0,01 con signo; 0,03 en valor absoluto.
    assert any("suman 0,01 con signo" in a for a in dos.avisos)
    assert any("0,03 en valor absoluto" in a for a in dos.avisos)


def test_tolerancia_porcentaje_y_esperado_cero_no_perdona():
    tabla = hacer_tabla(
        [("esperada", "numero"), ("contada", "numero")],
        [
            {"esperada": 10000, "contada": 10040},
            {"esperada": 0, "contada": 0.01},
            {"esperada": 0, "contada": 0},
        ],
    )
    resultado = ejecutar_accion(
        "comparar_cantidades",
        {
            "columna_esperada": "esperada",
            "columna_real": "contada",
            "tolerancia_centimos": 0,
            "tolerancia_porcentaje": "0,5",
        },
        [tabla],
    )
    filas = resultado.tabla.filas
    # 40 es el 0,4 % de 10.000: dentro del 0,5 % declarado.
    assert filas[0]["estado del arqueo"] == "cuadra con diferencia de redondeo"
    assert filas[0]["diferencia %"] == pytest.approx(0.4)
    # Con esperado cero el porcentaje no perdona el céntimo.
    assert filas[1]["estado del arqueo"] == "no cuadra"
    assert filas[1]["diferencia %"] is None
    assert filas[2]["estado del arqueo"] == "cuadra"


def test_vacio_y_no_numero_a_error_con_motivo():
    tabla = hacer_tabla(
        [("esperada", "numero"), ("contada", "numero")],
        [
            {"esperada": 100, "contada": None},
            {"esperada": "mucho", "contada": 100},
            {"esperada": 100, "contada": 100},
        ],
    )
    resultado = ejecutar_accion(
        "comparar_cantidades",
        {"columna_esperada": "esperada", "columna_real": "contada"},
        [tabla],
    )
    assert len(resultado.tabla.filas) == 1
    assert len(resultado.filas_error) == 2
    motivos = " ".join(e.motivo for e in resultado.filas_error)
    assert "está vacío" in motivos
    assert "no es un número" in motivos


def test_parametros_malos_en_llano():
    with pytest.raises(ValueError, match="misma columna"):
        ejecutar_accion(
            "comparar_cantidades",
            {"columna_esperada": "esperada", "columna_real": "esperada"},
            [_caja()],
        )
    with pytest.raises(ValueError, match="no puede ser negativa"):
        ejecutar_accion(
            "comparar_cantidades",
            {
                "columna_esperada": "esperada",
                "columna_real": "contada",
                "tolerancia_centimos": -1,
            },
            [_caja()],
        )
    with pytest.raises(ValueError, match="no existe"):
        ejecutar_accion(
            "comparar_cantidades",
            {"columna_esperada": "esperada", "columna_real": "inventada"},
            [_caja()],
        )


def test_catalogo_menu_y_sinonimos():
    accion = accion_por_id("comparar_cantidades")
    assert accion is not None
    assert accion["nombre"] == "Comparar dos cantidades (arqueo)"
    assert accion["grupo"] == "Operaciones"
    assert "arqueo" in accion["sinonimos"]
    assert "tolerancia redondeo" in accion["sinonimos"]
    menu = catalogo_menu()
    assert [len(g["acciones"]) for g in menu] == [14, 9, 32]
