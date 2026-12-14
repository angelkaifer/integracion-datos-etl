"""Convertir unidades (0.10.22).

Hueco de la tabla de cierre: unidades mezcladas entre proveedores.
Masa, volumen, longitud, superficie, energía y tiempo dentro de la
misma familia, unidad fija o por fila, y factor propio declarado
para lo que no está en la lista. Nunca se adivina una unidad.
"""

import pytest

from etlmaster.nodos import accion_por_id, catalogo_menu, ejecutar_accion
from fabricas import hacer_tabla


def _pesos():
    return hacer_tabla(
        [("producto", "texto"), ("peso", "numero"), ("unidad", "texto")],
        [
            {"producto": "harina", "peso": 1500, "unidad": "g"},
            {"producto": "azúcar", "peso": 2, "unidad": "Kilos"},
            {"producto": "sal", "peso": 0.5, "unidad": "toneladas"},
            {"producto": "levadura", "peso": 250, "unidad": "gramos"},
        ],
    )


def test_unidad_por_fila_todo_a_kilos_exacto():
    resultado = ejecutar_accion(
        "convertir_unidades",
        {
            "columna": "peso",
            "modo_origen": "columna",
            "columna_unidad": "unidad",
            "unidad_destino": "kg",
        },
        [_pesos()],
    )
    filas = resultado.tabla.filas
    assert [f["peso (kg)"] for f in filas] == [1.5, 2, 500, 0.25]
    # La original se conserva por defecto.
    assert [f["peso"] for f in filas] == [1500, 2, 0.5, 250]
    assert not resultado.filas_error
    assert "Convertidas 4 de 4 filas" in resultado.avisos[0]


def test_unidad_fija_familias_exactas():
    casos = [
        # (cantidad, origen, destino, esperado)
        (2500, "ml", "l", 2.5),
        (3, "m3", "l", 3000),
        (1500, "m", "km", 1.5),
        (2, "ha", "m2", 20000),
        (1500000, "wh", "mwh", 1.5),
        (90, "min", "h", 1.5),
        (2, "semana", "dia", 14),
        (0.25, "t", "kg", 250),
    ]
    for cantidad, origen, destino, esperado in casos:
        tabla = hacer_tabla([("cantidad", "numero")], [{"cantidad": cantidad}])
        resultado = ejecutar_accion(
            "convertir_unidades",
            {"columna": "cantidad", "unidad_origen": origen, "unidad_destino": destino},
            [tabla],
        )
        (fila,) = resultado.tabla.filas
        (nombre,) = [n for n in fila if n != "cantidad"]
        assert fila[nombre] == esperado, (origen, destino)


def test_factor_propio_cajas_a_unidades():
    tabla = hacer_tabla(
        [("producto", "texto"), ("cajas", "entero")],
        [{"producto": "huevos", "cajas": 3}, {"producto": "leche", "cajas": 5}],
    )
    resultado = ejecutar_accion(
        "convertir_unidades",
        {
            "columna": "cajas",
            "unidad_origen": "propia",
            "unidad_destino": "propia",
            "factor_propio": 12,
            "nombre_unidad_propia": "unidades",
        },
        [tabla],
    )
    assert [f["cajas (unidades)"] for f in resultado.tabla.filas] == [36, 60]
    assert "multiplicando por tu factor 12" in resultado.avisos[0]


def test_factor_propio_sin_factor_o_negativo_error_llano():
    tabla = hacer_tabla([("cajas", "entero")], [{"cajas": 3}])
    for factor in (0, -12):
        with pytest.raises(ValueError, match="factor"):
            ejecutar_accion(
                "convertir_unidades",
                {
                    "columna": "cajas",
                    "unidad_origen": "propia",
                    "unidad_destino": "propia",
                    "factor_propio": factor,
                },
                [tabla],
            )


def test_entre_familias_fija_error_llano():
    tabla = hacer_tabla([("cantidad", "numero")], [{"cantidad": 3}])
    with pytest.raises(ValueError, match="familias distintas"):
        ejecutar_accion(
            "convertir_unidades",
            {"columna": "cantidad", "unidad_origen": "kg", "unidad_destino": "l"},
            [tabla],
        )


def test_unidad_desconocida_otra_familia_y_vacia_a_error_con_motivo():
    tabla = hacer_tabla(
        [("peso", "numero"), ("unidad", "texto")],
        [
            {"peso": 1000, "unidad": "g"},
            {"peso": 3, "unidad": "cajas"},
            {"peso": 2, "unidad": "litros"},
            {"peso": 1, "unidad": ""},
            {"peso": None, "unidad": "kg"},
        ],
    )
    resultado = ejecutar_accion(
        "convertir_unidades",
        {
            "columna": "peso",
            "modo_origen": "columna",
            "columna_unidad": "unidad",
            "unidad_destino": "kg",
        },
        [tabla],
    )
    assert [f["peso (kg)"] for f in resultado.tabla.filas] == [1]
    assert len(resultado.filas_error) == 4
    motivos = " ".join(e.motivo for e in resultado.filas_error)
    assert "«cajas»" in motivos and "no es una unidad conocida" in motivos
    assert "es de volumen" in motivos
    assert "está vacío" in motivos
    assert "4 filas en la salida de error" in resultado.avisos[-1]


def test_sin_conservar_original_desaparece():
    resultado = ejecutar_accion(
        "convertir_unidades",
        {
            "columna": "peso",
            "modo_origen": "columna",
            "columna_unidad": "unidad",
            "unidad_destino": "kg",
            "conservar_original": False,
        },
        [_pesos()],
    )
    assert "peso" not in resultado.tabla.nombres()
    assert "peso (kg)" in resultado.tabla.nombres()
    assert "no se conserva" in resultado.avisos[0]


def test_catalogo_menu_y_buscador():
    accion = accion_por_id("convertir_unidades")
    assert accion["nombre"] == "Convertir unidades"
    assert accion["grupo"] == "Operaciones"
    menu = catalogo_menu()
    assert sum(len(g["acciones"]) for g in menu) == 58
    operaciones = next(g for g in menu if g["grupo"] == "Operaciones")
    assert len(operaciones["acciones"]) == 34
