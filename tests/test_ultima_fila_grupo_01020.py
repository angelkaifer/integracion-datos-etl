"""Quedarse con la última fila de cada grupo (0.10.20).

Hueco abierto de la tabla de cierre: último registro por grupo.
Empates conservados por defecto, nunca elegidos en silencio.
"""

import pytest

from etlmaster.nodos import accion_por_id, catalogo_menu, ejecutar_accion
from fabricas import hacer_tabla


def _pedidos():
    return hacer_tabla(
        [("cliente", "texto"), ("fecha", "fecha"), ("importe", "numero")],
        [
            {"cliente": "Ana", "fecha": "2026-01-10", "importe": 10},
            {"cliente": "Luis", "fecha": "2026-02-01", "importe": 20},
            {"cliente": "Ana", "fecha": "2026-03-05", "importe": 30},
            {"cliente": "Ana", "fecha": "2026-02-15", "importe": 25},
            {"cliente": "Luis", "fecha": "2026-01-20", "importe": 15},
        ],
    )


def test_ultima_por_grupo_exacta_y_descartadas():
    resultado = ejecutar_accion(
        "ultima_fila_grupo",
        {"columnas_grupo": ["cliente"], "columna_orden": "fecha"},
        [_pedidos()],
    )
    filas = resultado.tabla.filas
    # Orden de llegada de las que se quedan: Luis (fila 2) y Ana (fila 3).
    assert [(f["cliente"], f["fecha"], f["importe"]) for f in filas] == [
        ("Luis", "2026-02-01", 20),
        ("Ana", "2026-03-05", 30),
    ]
    assert resultado.descartadas == 3
    assert not resultado.filas_error
    assert "última fila de cada grupo" in resultado.avisos[0]
    assert "2 filas en 2 grupos" in resultado.avisos[0]
    assert "3 descartadas" in resultado.avisos[0]


def test_primera_por_numero_y_sin_grupo():
    tabla = hacer_tabla(
        [("version", "entero"), ("dato", "texto")],
        [
            {"version": 3, "dato": "c"},
            {"version": 1, "dato": "a"},
            {"version": 2, "dato": "b"},
        ],
    )
    primera = ejecutar_accion(
        "ultima_fila_grupo",
        {"columna_orden": "version", "modo": "primera"},
        [tabla],
    )
    assert [f["dato"] for f in primera.tabla.filas] == ["a"]
    assert primera.descartadas == 2
    assert "1 fila en 1 grupo" in primera.avisos[0]

    ultima = ejecutar_accion(
        "ultima_fila_grupo",
        {"columna_orden": "version"},
        [tabla],
    )
    assert [f["dato"] for f in ultima.tabla.filas] == ["c"]


def test_empate_se_conserva_y_se_avisa():
    tabla = hacer_tabla(
        [("cliente", "texto"), ("fecha", "fecha"), ("importe", "numero")],
        [
            {"cliente": "Ana", "fecha": "2026-03-05", "importe": 30},
            {"cliente": "Ana", "fecha": "2026-03-05", "importe": 40},
            {"cliente": "Ana", "fecha": "2026-01-10", "importe": 10},
            {"cliente": "Luis", "fecha": "2026-02-01", "importe": 20},
        ],
    )
    resultado = ejecutar_accion(
        "ultima_fila_grupo",
        {"columnas_grupo": ["cliente"], "columna_orden": "fecha"},
        [tabla],
    )
    # Las dos de Ana empatan: se quedan las dos, nada elige en silencio.
    assert [f["importe"] for f in resultado.tabla.filas] == [30, 40, 20]
    assert resultado.descartadas == 1
    assert any("Empate en 1 grupo" in aviso for aviso in resultado.avisos)
    assert any("se han conservado todas" in aviso for aviso in resultado.avisos)


def test_empate_por_llegada_solo_si_se_elige():
    tabla = hacer_tabla(
        [("cliente", "texto"), ("fecha", "fecha"), ("importe", "numero")],
        [
            {"cliente": "Ana", "fecha": "2026-03-05", "importe": 30},
            {"cliente": "Ana", "fecha": "2026-03-05", "importe": 40},
        ],
    )
    primera = ejecutar_accion(
        "ultima_fila_grupo",
        {
            "columnas_grupo": ["cliente"],
            "columna_orden": "fecha",
            "empates": "primera_llegada",
        },
        [tabla],
    )
    assert [f["importe"] for f in primera.tabla.filas] == [30]
    assert primera.descartadas == 1
    assert any("se ha quedado la primera que llegó" in a for a in primera.avisos)

    ultima = ejecutar_accion(
        "ultima_fila_grupo",
        {
            "columnas_grupo": ["cliente"],
            "columna_orden": "fecha",
            "empates": "ultima_llegada",
        },
        [tabla],
    )
    assert [f["importe"] for f in ultima.tabla.filas] == [40]
    assert any("se ha quedado la última que llegó" in a for a in ultima.avisos)


def test_grupo_compuesto_y_orden_numero_decimal():
    tabla = hacer_tabla(
        [
            ("centro", "texto"),
            ("producto", "texto"),
            ("precio", "numero"),
            ("stock", "entero"),
        ],
        [
            {"centro": "Norte", "producto": "A", "precio": 9.5, "stock": 1},
            {"centro": "Norte", "producto": "A", "precio": 10.25, "stock": 2},
            {"centro": "Sur", "producto": "A", "precio": 9.5, "stock": 3},
            {"centro": "Norte", "producto": "B", "precio": 1, "stock": 4},
        ],
    )
    resultado = ejecutar_accion(
        "ultima_fila_grupo",
        {"columnas_grupo": ["centro", "producto"], "columna_orden": "precio"},
        [tabla],
    )
    assert [f["stock"] for f in resultado.tabla.filas] == [2, 3, 4]
    assert resultado.descartadas == 1


def test_errores_con_motivo_no_compiten():
    tabla = hacer_tabla(
        [("cliente", "texto"), ("fecha", "fecha"), ("importe", "numero")],
        [
            {"cliente": "Ana", "fecha": "2026-01-10", "importe": 10},
            {"cliente": "", "fecha": "2026-12-31", "importe": 99},
            {"cliente": "Ana", "fecha": None, "importe": 98},
            {"cliente": "Ana", "fecha": "31/02/2026", "importe": 97},
        ],
    )
    resultado = ejecutar_accion(
        "ultima_fila_grupo",
        {"columnas_grupo": ["cliente"], "columna_orden": "fecha"},
        [tabla],
    )
    assert [f["importe"] for f in resultado.tabla.filas] == [10]
    assert resultado.descartadas == 0
    assert len(resultado.filas_error) == 3
    motivos = " ".join(error.motivo for error in resultado.filas_error)
    assert "El grupo está vacío" in motivos
    assert "está vacío" in motivos
    assert "no es un valor válido" in motivos
    assert any("no han competido" in aviso for aviso in resultado.avisos)


def test_errores_de_parametros_en_llano():
    tabla = _pedidos()
    with pytest.raises(ValueError, match="Elige qué fila se queda"):
        ejecutar_accion(
            "ultima_fila_grupo",
            {"columnas_grupo": ["cliente"], "columna_orden": "fecha", "modo": "media"},
            [tabla],
        )
    with pytest.raises(ValueError, match="Elige qué hacer si varias filas empatan"):
        ejecutar_accion(
            "ultima_fila_grupo",
            {
                "columnas_grupo": ["cliente"],
                "columna_orden": "fecha",
                "empates": "la_que_sea",
            },
            [tabla],
        )
    with pytest.raises(ValueError, match="no puede ser a la vez grupo y orden"):
        ejecutar_accion(
            "ultima_fila_grupo",
            {"columnas_grupo": ["fecha"], "columna_orden": "fecha"},
            [tabla],
        )


def test_catalogo_descubrible_en_el_menu():
    operaciones = next(g for g in catalogo_menu() if g["grupo"] == "Operaciones")
    nombres = [a["nombre"] for a in operaciones["acciones"]]
    assert "Quedarse con la última fila de cada grupo" in nombres
    accion = accion_por_id("ultima_fila_grupo")
    assert accion["num_entradas"] == 1
    assert accion["subgrupo"] == "Resumir"
    assert "nunca se elige una en silencio" in accion["descripcion"]
    assert "ultimo registro" in accion["sinonimos"]
    assert "una fila por grupo" in accion["sinonimos"]
