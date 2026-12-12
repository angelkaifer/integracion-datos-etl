"""Valor vigente en la fecha (0.10.11): join as-of en llano.

Hueco de la segunda ronda: traer el precio que valía el día de cada
pedido, aunque cambiara a mitad de mes. Sin valor vigente queda vacío
con aviso; dos valores a la vez es conflicto y no se elige ninguno.
"""

import pytest

from etlmaster.nodos import accion_por_id, catalogo_menu, ejecutar_accion
from fabricas import hacer_tabla

PARAMETROS = {
    "claves_principal": ["producto"],
    "fecha_principal": "fecha",
    "claves_secundaria": ["producto"],
    "vigencia_desde_secundaria": "desde",
    "columnas_a_traer": ["precio"],
}


def _pedidos():
    return hacer_tabla(
        [("pedido", "texto"), ("producto", "texto"), ("fecha", "fecha")],
        [
            {"pedido": "P0", "producto": "A", "fecha": "2025-12-31"},
            {"pedido": "P1", "producto": "A", "fecha": "2026-01-10"},
            {"pedido": "P2", "producto": "A", "fecha": "2026-01-15"},
            {"pedido": "P3", "producto": "A", "fecha": "2026-01-20"},
            {"pedido": "P4", "producto": "B", "fecha": "2026-01-20"},
        ],
    )


def _precios():
    return hacer_tabla(
        [("producto", "texto"), ("precio", "numero"), ("desde", "fecha")],
        [
            {"producto": "A", "precio": "10", "desde": "2026-01-01"},
            {"producto": "A", "precio": "12", "desde": "2026-01-15"},
            {"producto": "B", "precio": "5", "desde": "2026-01-01"},
        ],
    )


def test_precio_cambia_a_mitad_de_mes_exacto():
    resultado = ejecutar_accion("valor_vigente_fecha", PARAMETROS, [_pedidos(), _precios()])
    filas = {f["pedido"]: f for f in resultado.tabla.filas}
    # Antes del primer precio: vacío y estado en llano, sin inventar.
    assert filas["P0"]["precio"] is None
    assert filas["P0"]["estado vigencia"] == "sin valor vigente en esa fecha"
    assert filas["P1"]["precio"] == "10"
    assert filas["P1"]["valor vigente desde"] == "2026-01-01"
    # El día del cambio ya vale el precio nuevo.
    assert filas["P2"]["precio"] == "12"
    assert filas["P3"]["precio"] == "12"
    assert filas["P3"]["valor vigente desde"] == "2026-01-15"
    assert filas["P4"]["precio"] == "5"
    assert all(filas[p]["estado vigencia"] == "vigente" for p in ("P1", "P2", "P3", "P4"))
    assert "4 de 5 filas con el valor que valía en su fecha" in resultado.avisos[0]
    assert any("1 sin valor vigente" in aviso for aviso in resultado.avisos)
    assert not resultado.filas_error


def test_intervalo_del_historico_y_hueco_de_baja():
    # La salida de «Histórico de cambios» encaja tal cual: válido
    # desde/hasta, con hueco de baja en febrero para C1.
    fotos = hacer_tabla(
        [("cliente", "texto"), ("tarifa", "numero"), ("foto", "fecha")],
        [
            {"cliente": "C1", "tarifa": "10", "foto": "2026-01-01"},
            {"cliente": "C2", "tarifa": "20", "foto": "2026-01-01"},
            {"cliente": "C2", "tarifa": "20", "foto": "2026-02-01"},
            {"cliente": "C1", "tarifa": "12", "foto": "2026-03-01"},
            {"cliente": "C2", "tarifa": "20", "foto": "2026-03-01"},
        ],
    )
    historico = ejecutar_accion(
        "historico_cambios",
        {
            "columnas_clave": ["cliente"],
            "columnas_vigilar": ["tarifa"],
            "columna_fecha": "foto",
            "si_desaparece": "cerrar",
        },
        [fotos],
    ).tabla
    hechos = hacer_tabla(
        [("cliente", "texto"), ("fecha", "fecha")],
        [
            {"cliente": "C1", "fecha": "2026-01-15"},
            {"cliente": "C1", "fecha": "2026-02-15"},
            {"cliente": "C1", "fecha": "2026-03-15"},
        ],
    )
    parametros = {
        "claves_principal": ["cliente"],
        "fecha_principal": "fecha",
        "claves_secundaria": ["cliente"],
        "vigencia_desde_secundaria": "válido desde",
        "vigencia_hasta_secundaria": "válido hasta",
        "columnas_a_traer": ["tarifa"],
    }
    resultado = ejecutar_accion("valor_vigente_fecha", parametros, [hechos, historico])
    assert [f["tarifa"] for f in resultado.tabla.filas] == ["10", None, "12"]
    assert resultado.tabla.filas[1]["estado vigencia"] == "sin valor vigente en esa fecha"


def test_conflicto_no_elige_y_duplicada_igual_si():
    precios = hacer_tabla(
        [("producto", "texto"), ("precio", "numero"), ("desde", "fecha")],
        [
            {"producto": "A", "precio": "10", "desde": "2026-01-01"},
            {"producto": "A", "precio": "11", "desde": "2026-01-01"},
            {"producto": "B", "precio": "5", "desde": "2026-01-01"},
            {"producto": "B", "precio": "5", "desde": "2026-01-01"},
        ],
    )
    pedidos = hacer_tabla(
        [("producto", "texto"), ("fecha", "fecha")],
        [
            {"producto": "A", "fecha": "2026-01-10"},
            {"producto": "B", "fecha": "2026-01-10"},
        ],
    )
    resultado = ejecutar_accion("valor_vigente_fecha", PARAMETROS, [pedidos, precios])
    filas = resultado.tabla.filas
    assert filas[0]["precio"] is None
    assert filas[0]["estado vigencia"] == "conflicto: dos valores vigentes a la vez"
    assert filas[1]["precio"] == "5"
    assert any("en conflicto" in aviso for aviso in resultado.avisos)

    # Con intervalos solapados también es conflicto, no el último.
    intervalos = hacer_tabla(
        [
            ("producto", "texto"),
            ("precio", "numero"),
            ("desde", "fecha"),
            ("hasta", "fecha"),
        ],
        [
            {"producto": "A", "precio": "10", "desde": "2026-01-01", "hasta": "2026-01-31"},
            {"producto": "A", "precio": "11", "desde": "2026-01-10", "hasta": None},
        ],
    )
    resultado = ejecutar_accion(
        "valor_vigente_fecha",
        {**PARAMETROS, "vigencia_hasta_secundaria": "hasta"},
        [pedidos, intervalos],
    )
    assert resultado.tabla.filas[0]["precio"] is None
    assert "conflicto" in resultado.tabla.filas[0]["estado vigencia"]


def test_antiguedad_maxima_y_sin_clave_o_fecha():
    pedidos = hacer_tabla(
        [("producto", "texto"), ("fecha", "fecha")],
        [
            {"producto": "A", "fecha": "2026-01-31"},  # 30 días: vale
            {"producto": "A", "fecha": "2026-02-15"},  # 45 días: antiguo
            {"producto": None, "fecha": "2026-01-10"},
            {"producto": "A", "fecha": None},
        ],
    )
    precios = hacer_tabla(
        [("producto", "texto"), ("precio", "numero"), ("desde", "fecha")],
        [
            {"producto": "A", "precio": "10", "desde": "2026-01-01"},
            {"producto": "A", "precio": "99", "desde": None},
            {"producto": None, "precio": "1", "desde": "2026-01-01"},
            {"producto": "A", "precio": "98", "desde": "no es fecha"},
        ],
    )
    resultado = ejecutar_accion(
        "valor_vigente_fecha",
        {**PARAMETROS, "antiguedad_maxima_dias": 30},
        [pedidos, precios],
    )
    filas = resultado.tabla.filas
    assert filas[0]["precio"] == "10"
    assert filas[1]["precio"] is None
    assert filas[1]["estado vigencia"] == "valor demasiado antiguo"
    assert filas[1]["valor vigente desde"] == "2026-01-01"
    assert filas[2]["estado vigencia"].startswith("sin clave o sin fecha")
    assert filas[3]["estado vigencia"].startswith("sin clave o sin fecha")
    avisos = " ".join(resultado.avisos)
    assert "demasiado antiguo" in avisos
    assert "3 vigencias ignoradas" in avisos


def test_errores_de_parametros_en_llano():
    with pytest.raises(ValueError, match="mismo número de columnas clave"):
        ejecutar_accion(
            "valor_vigente_fecha",
            {**PARAMETROS, "claves_principal": ["producto", "pedido"]},
            [_pedidos(), _precios()],
        )
    with pytest.raises(ValueError, match="al menos una columna a traer"):
        ejecutar_accion(
            "valor_vigente_fecha",
            {**PARAMETROS, "columnas_a_traer": []},
            [_pedidos(), _precios()],
        )
    with pytest.raises(ValueError, match="antigüedad máxima"):
        ejecutar_accion(
            "valor_vigente_fecha",
            {**PARAMETROS, "antiguedad_maxima_dias": -5},
            [_pedidos(), _precios()],
        )
    with pytest.raises(ValueError, match="misma columna"):
        ejecutar_accion(
            "valor_vigente_fecha",
            {**PARAMETROS, "vigencia_hasta_secundaria": "desde"},
            [_pedidos(), _precios()],
        )


def test_catalogo_descubrible_en_el_menu():
    unir = next(g for g in catalogo_menu() if g["grupo"] == "Unir tablas")
    nombres = [a["nombre"] for a in unir["acciones"]]
    assert "Valor vigente en la fecha" in nombres
    accion = accion_por_id("valor_vigente_fecha")
    assert accion["num_entradas"] == 2
    assert "precio que tenía un producto el día de cada pedido" in accion["descripcion"]
    assert "as of" in accion["sinonimos"]
    assert accion["subgrupo"] == "Tablas"
