"""Acumulado y media móvil (0.10.15): ventana móvil y acumulado.

Hueco de la segunda ronda: ventana móvil/acumulado. Serie por grupo
ordenada por fecha, huecos declarados y nunca inventados a cero.
"""

import pytest

from etlmaster.nodos import accion_por_id, catalogo_menu, ejecutar_accion
from fabricas import hacer_tabla


def _ventas_meses():
    return hacer_tabla(
        [("mes", "fecha"), ("ventas", "numero")],
        [
            {"mes": "2026-03-01", "ventas": 90},
            {"mes": "2026-01-01", "ventas": 100},
            {"mes": "2026-04-01", "ventas": 150},
            {"mes": "2026-02-01", "ventas": 120},
        ],
    )


def test_serie_meses_exacta_ventana_tres_meses():
    resultado = ejecutar_accion(
        "acumulado_media_movil",
        {
            "columna_fecha": "mes",
            "columna_valor": "ventas",
            "ventana_tipo": "meses",
            "ventana_n": 3,
        },
        [_ventas_meses()],
    )
    filas = resultado.tabla.filas
    # Sale ordenada por fecha aunque llegó desordenada.
    assert [f["mes"] for f in filas] == [
        "2026-01-01",
        "2026-02-01",
        "2026-03-01",
        "2026-04-01",
    ]
    assert [f["acumulado de ventas"] for f in filas] == [100, 220, 310, 460]
    assert [f["suma últimos 3 meses"] for f in filas] == [100, 220, 310, 360]
    assert [f["media últimos 3 meses"] for f in filas] == [100, 110, 103.3333, 120]
    assert [f["filas en la ventana"] for f in filas] == [1, 2, 3, 3]
    assert [f["variación desde la fila anterior"] for f in filas] == [None, 20, -30, 60]
    assert [f["variación desde la fila anterior (%)"] for f in filas] == [
        None,
        20,
        -25,
        66.6667,
    ]
    assert not resultado.filas_error
    assert "media de últimos 3 meses" in resultado.avisos[0]


def test_hueco_de_mes_declarado_y_no_inventado():
    tabla = hacer_tabla(
        [("mes", "fecha"), ("ventas", "numero")],
        [
            {"mes": "2026-01-01", "ventas": 100},
            {"mes": "2026-02-01", "ventas": 120},
            # Marzo falta: no debe aparecer a cero.
            {"mes": "2026-04-01", "ventas": 150},
        ],
    )
    resultado = ejecutar_accion(
        "acumulado_media_movil",
        {
            "columna_fecha": "mes",
            "columna_valor": "ventas",
            "ventana_tipo": "meses",
            "ventana_n": 3,
        },
        [tabla],
    )
    filas = resultado.tabla.filas
    assert [f["mes"] for f in filas] == ["2026-01-01", "2026-02-01", "2026-04-01"]
    # Abril: ventana feb-abr con solo feb y abr presentes.
    assert filas[2]["suma últimos 3 meses"] == 270
    assert filas[2]["media últimos 3 meses"] == 135
    assert filas[2]["filas en la ventana"] == 2
    assert filas[2]["acumulado de ventas"] == 370
    assert any("falta 1 mes" in aviso for aviso in resultado.avisos)
    assert any("No se han inventado filas a cero" in aviso for aviso in resultado.avisos)


def test_por_grupo_y_ventana_de_filas():
    tabla = hacer_tabla(
        [("tienda", "texto"), ("dia", "fecha"), ("visitas", "entero")],
        [
            {"tienda": "A", "dia": "2026-01-02", "visitas": 20},
            {"tienda": "B", "dia": "2026-01-01", "visitas": 5},
            {"tienda": "A", "dia": "2026-01-01", "visitas": 10},
            {"tienda": "A", "dia": "2026-01-03", "visitas": 30},
            {"tienda": "B", "dia": "2026-01-02", "visitas": 7},
        ],
    )
    resultado = ejecutar_accion(
        "acumulado_media_movil",
        {
            "columnas_grupo": ["tienda"],
            "columna_fecha": "dia",
            "columna_valor": "visitas",
            "ventana_tipo": "filas",
            "ventana_n": 2,
        },
        [tabla],
    )
    filas = resultado.tabla.filas
    assert [(f["tienda"], f["dia"]) for f in filas] == [
        ("A", "2026-01-01"),
        ("A", "2026-01-02"),
        ("A", "2026-01-03"),
        ("B", "2026-01-01"),
        ("B", "2026-01-02"),
    ]
    assert [f["acumulado de visitas"] for f in filas] == [10, 30, 60, 5, 12]
    assert [f["suma últimas 2 filas"] for f in filas] == [10, 30, 50, 5, 12]
    assert [f["media últimas 2 filas"] for f in filas] == [10, 15, 25, 5, 6]
    # La primera de cada grupo no tiene variación: no hereda la de A.
    assert filas[3]["variación desde la fila anterior"] is None
    tipos = {c.nombre: c.tipo for c in resultado.tabla.columnas}
    assert tipos["acumulado de visitas"] == "entero"
    assert tipos["media últimas 2 filas"] == "numero"


def test_ventana_dias_y_misma_fecha_orden_estable():
    tabla = hacer_tabla(
        [("dia", "fecha"), ("importe", "numero")],
        [
            {"dia": "2026-01-01", "importe": 10},
            {"dia": "2026-01-08", "importe": 80},
            {"dia": "2026-01-07", "importe": 70},
            {"dia": "2026-01-07", "importe": 7},
        ],
    )
    resultado = ejecutar_accion(
        "acumulado_media_movil",
        {
            "columna_fecha": "dia",
            "columna_valor": "importe",
            "ventana_tipo": "dias",
            "ventana_n": 7,
        },
        [tabla],
    )
    filas = resultado.tabla.filas
    # Misma fecha: orden de llegada (70 antes que 7).
    assert [f["importe"] for f in filas] == [10, 70, 7, 80]
    # Día 7: ventana 1-7 ene incluye el 1; día 8: ventana 2-8, fuera el 1.
    assert [f["suma últimos 7 días"] for f in filas] == [10, 80, 87, 157]
    assert [f["filas en la ventana"] for f in filas] == [1, 2, 3, 3]
    assert any("comparte fecha" in aviso for aviso in resultado.avisos)
    assert any("faltan 5 días" in aviso for aviso in resultado.avisos)


def test_errores_con_motivo_y_variacion_desde_cero():
    tabla = hacer_tabla(
        [("tienda", "texto"), ("mes", "fecha"), ("ventas", "numero")],
        [
            {"tienda": "A", "mes": "2026-01-01", "ventas": 0},
            {"tienda": "A", "mes": "2026-02-01", "ventas": 50},
            {"tienda": "", "mes": "2026-02-01", "ventas": 10},
            {"tienda": "A", "mes": None, "ventas": 10},
            {"tienda": "A", "mes": "31/02/2026", "ventas": 10},
            {"tienda": "A", "mes": "2026-03-01", "ventas": None},
            {"tienda": "A", "mes": "2026-03-01", "ventas": "muchas"},
        ],
    )
    resultado = ejecutar_accion(
        "acumulado_media_movil",
        {"columnas_grupo": ["tienda"], "columna_fecha": "mes", "columna_valor": "ventas"},
        [tabla],
    )
    filas = resultado.tabla.filas
    assert [f["acumulado de ventas"] for f in filas] == [0, 50]
    assert filas[1]["variación desde la fila anterior"] == 50
    assert filas[1]["variación desde la fila anterior (%)"] is None
    assert any("anterior valía cero" in aviso for aviso in resultado.avisos)
    assert len(resultado.filas_error) == 5
    motivos = " ".join(error.motivo for error in resultado.filas_error)
    assert "El grupo está vacío" in motivos
    assert "La fecha está vacía" in motivos
    assert "no es una fecha válida" in motivos
    assert "El valor está vacío" in motivos
    assert "no se inventa un cero" in motivos
    assert "no es un valor válido" in motivos


def test_errores_de_parametros_en_llano():
    tabla = _ventas_meses()
    with pytest.raises(ValueError, match="ventana debe ser un número entero"):
        ejecutar_accion(
            "acumulado_media_movil",
            {"columna_fecha": "mes", "columna_valor": "ventas", "ventana_n": 0},
            [tabla],
        )
    with pytest.raises(ValueError, match="ventana debe ser un número entero"):
        ejecutar_accion(
            "acumulado_media_movil",
            {"columna_fecha": "mes", "columna_valor": "ventas", "ventana_n": 2.5},
            [tabla],
        )
    with pytest.raises(ValueError, match="Elige la ventana reciente"):
        ejecutar_accion(
            "acumulado_media_movil",
            {"columna_fecha": "mes", "columna_valor": "ventas", "ventana_tipo": "semanas"},
            [tabla],
        )
    with pytest.raises(ValueError, match="no puede ser a la vez la fecha y el valor"):
        ejecutar_accion(
            "acumulado_media_movil",
            {"columna_fecha": "mes", "columna_valor": "mes"},
            [tabla],
        )


def test_catalogo_descubrible_en_el_menu():
    operaciones = next(g for g in catalogo_menu() if g["grupo"] == "Operaciones")
    nombres = [a["nombre"] for a in operaciones["acciones"]]
    assert "Acumulado y media móvil" in nombres
    accion = accion_por_id("acumulado_media_movil")
    assert accion["num_entradas"] == 1
    assert accion["subgrupo"] == "Resumir"
    assert "huecos se declaran" in accion["descripcion"]
    assert "media movil" in accion["sinonimos"]
    assert "acumulado" in accion["sinonimos"]
