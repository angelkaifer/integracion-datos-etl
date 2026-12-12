"""Repartir un total (0.10.13): prorrateo exacto al céntimo.

Hueco de la segunda ronda: prorrateo/reparto proporcional. Mayor
resto determinista: las partes suman siempre el total.
"""

from decimal import Decimal

import pytest

from etlmaster.nodos import accion_por_id, catalogo_menu, ejecutar_accion
from fabricas import hacer_tabla


def _suma(filas, columna="parte del total"):
    return sum(Decimal(str(fila[columna])) for fila in filas)


def test_cien_entre_tres_pesos_iguales():
    tabla = hacer_tabla(
        [("centro", "texto"), ("metros", "numero")],
        [
            {"centro": "A", "metros": 1},
            {"centro": "B", "metros": 1},
            {"centro": "C", "metros": 1},
        ],
    )
    resultado = ejecutar_accion(
        "repartir_total",
        {"columna_peso": "metros", "origen_total": "fijo", "total_fijo": "100"},
        [tabla],
    )
    filas = resultado.tabla.filas
    assert [f["parte del total"] for f in filas] == [33.34, 33.33, 33.33]
    assert _suma(filas) == Decimal("100.00")
    assert [f["parte del total (%)"] for f in filas] == [33.3333] * 3
    assert "ajuste de un céntimo" in filas[0]["cómo se ha repartido"]
    assert "ajuste" not in filas[1]["cómo se ha repartido"]
    assert "las partes suman exactamente el total" in resultado.avisos[0]
    assert not resultado.filas_error


def test_proporcional_y_mayor_resto_con_empate():
    tabla = hacer_tabla(
        [("linea", "texto"), ("importe", "numero")],
        [
            {"linea": "L1", "importe": 2},
            {"linea": "L2", "importe": 3},
            {"linea": "L3", "importe": 5},
        ],
    )
    resultado = ejecutar_accion(
        "repartir_total",
        {"columna_peso": "importe", "total_fijo": "1.000,00"},
        [tabla],
    )
    assert [f["parte del total"] for f in resultado.tabla.filas] == [200, 300, 500]
    assert _suma(resultado.tabla.filas) == Decimal("1000")

    # Empate de resto (0,5 céntimos cada una): el céntimo va a la de
    # mayor peso, no a la primera.
    empate = hacer_tabla(
        [("linea", "texto"), ("importe", "numero")],
        [{"linea": "L1", "importe": 1}, {"linea": "L2", "importe": 3}],
    )
    resultado = ejecutar_accion(
        "repartir_total", {"columna_peso": "importe", "total_fijo": "0,02"}, [empate]
    )
    assert [f["parte del total"] for f in resultado.tabla.filas] == [0, 0.02]
    assert _suma(resultado.tabla.filas) == Decimal("0.02")


def test_por_grupo_con_total_en_columna():
    tabla = hacer_tabla(
        [("centro", "texto"), ("metros", "numero"), ("coste_centro", "numero")],
        [
            {"centro": "A", "metros": 1, "coste_centro": 300},
            {"centro": "A", "metros": 2, "coste_centro": 300},
            {"centro": "B", "metros": 1, "coste_centro": 50},
            {"centro": "B", "metros": 1, "coste_centro": 50},
        ],
    )
    resultado = ejecutar_accion(
        "repartir_total",
        {
            "columnas_grupo": ["centro"],
            "columna_peso": "metros",
            "origen_total": "columna",
            "columna_total": "coste_centro",
            "nombre_parte": "coste repartido",
        },
        [tabla],
    )
    filas = resultado.tabla.filas
    assert [f["coste repartido"] for f in filas] == [100, 200, 25, 25]
    assert _suma(filas[:2], "coste repartido") == Decimal("300")
    assert _suma(filas[2:], "coste repartido") == Decimal("50")
    assert "Reparto por grupo: 2 grupos" in resultado.avisos[0]
    assert not resultado.filas_error


def test_peso_cero_negativo_vacio_e_invalido():
    tabla = hacer_tabla(
        [("centro", "texto"), ("metros", "numero")],
        [
            {"centro": "A", "metros": 1},
            {"centro": "B", "metros": 0},
            {"centro": "C", "metros": -2},
            {"centro": "D", "metros": None},
            {"centro": "E", "metros": "muchos"},
            {"centro": "F", "metros": 1},
        ],
    )
    resultado = ejecutar_accion(
        "repartir_total", {"columna_peso": "metros", "total_fijo": 100}, [tabla]
    )
    filas = resultado.tabla.filas
    assert [f["centro"] for f in filas] == ["A", "B", "F"]
    assert [f["parte del total"] for f in filas] == [50, 0, 50]
    assert _suma(filas) == Decimal("100")
    motivos = " ".join(error.motivo for error in resultado.filas_error)
    assert "El peso es negativo" in motivos
    assert "El peso está vacío" in motivos
    assert "no es un peso válido" in motivos
    assert any("con peso cero recibe cero" in aviso for aviso in resultado.avisos)
    assert any("no han entrado en el reparto" in aviso for aviso in resultado.avisos)


def test_total_cero_negativo_y_pesos_que_suman_cero():
    tabla = hacer_tabla(
        [("centro", "texto"), ("metros", "numero")],
        [{"centro": "A", "metros": 1}, {"centro": "B", "metros": 1}],
    )
    cero = ejecutar_accion("repartir_total", {"columna_peso": "metros", "total_fijo": "0"}, [tabla])
    assert [f["parte del total"] for f in cero.tabla.filas] == [0, 0]

    negativo = ejecutar_accion(
        "repartir_total", {"columna_peso": "metros", "total_fijo": "-100"}, [tabla]
    )
    assert [f["parte del total"] for f in negativo.tabla.filas] == [-50, -50]
    assert _suma(negativo.tabla.filas) == Decimal("-100")

    sin_peso = hacer_tabla(
        [("centro", "texto"), ("metros", "numero")],
        [{"centro": "A", "metros": 0}, {"centro": "B", "metros": 0}],
    )
    imposible = ejecutar_accion(
        "repartir_total", {"columna_peso": "metros", "total_fijo": "100"}, [sin_peso]
    )
    assert not imposible.tabla.filas
    assert len(imposible.filas_error) == 2
    assert "suman cero" in imposible.filas_error[0].motivo
    assert "no se ha repartido a partes iguales" in imposible.filas_error[0].motivo

    # Pesos cero con total cero sí cuadra: todo a cero.
    nada = ejecutar_accion(
        "repartir_total", {"columna_peso": "metros", "total_fijo": "0"}, [sin_peso]
    )
    assert [f["parte del total"] for f in nada.tabla.filas] == [0, 0]
    assert not nada.filas_error


def test_conflicto_de_total_en_el_grupo_y_errores_de_parametros():
    tabla = hacer_tabla(
        [("centro", "texto"), ("metros", "numero"), ("coste", "numero")],
        [
            {"centro": "A", "metros": 1, "coste": 300},
            {"centro": "A", "metros": 1, "coste": 301},
            {"centro": "B", "metros": 1, "coste": 50},
        ],
    )
    resultado = ejecutar_accion(
        "repartir_total",
        {
            "columnas_grupo": ["centro"],
            "columna_peso": "metros",
            "origen_total": "columna",
            "columna_total": "coste",
        },
        [tabla],
    )
    assert [f["centro"] for f in resultado.tabla.filas] == ["B"]
    assert resultado.tabla.filas[0]["parte del total"] == 50
    assert len(resultado.filas_error) == 2
    assert "totales distintos" in resultado.filas_error[0].motivo

    with pytest.raises(ValueError, match="no es un importe válido"):
        ejecutar_accion("repartir_total", {"columna_peso": "metros", "total_fijo": "cien"}, [tabla])
    with pytest.raises(ValueError, match="Escribe el importe total"):
        ejecutar_accion("repartir_total", {"columna_peso": "metros"}, [tabla])
    with pytest.raises(ValueError, match="De dónde sale el total|de dónde sale el total"):
        ejecutar_accion(
            "repartir_total",
            {"columna_peso": "metros", "origen_total": "otra_tabla", "total_fijo": 1},
            [tabla],
        )


def test_catalogo_descubrible_en_el_menu():
    operaciones = next(g for g in catalogo_menu() if g["grupo"] == "Operaciones")
    nombres = [a["nombre"] for a in operaciones["acciones"]]
    assert "Repartir un total" in nombres
    accion = accion_por_id("repartir_total")
    assert accion["num_entradas"] == 1
    assert "cuadra al céntimo" in accion["descripcion"]
    assert "prorrateo" in accion["sinonimos"]
