"""Mediana en Agrupar, percentiles y media ponderada (0.10.14).

Valores calculados a mano: de 1 a 10, percentil 25 = 3,25, mediana
5,5, percentil 75 = 7,75 y percentil 90 = 9,1 (interpolación lineal,
como Excel PERCENTILE.INC). Precio 10 con 1 unidad y 20 con 3 da
media ponderada 17,5, no la media simple 15.
"""

import pytest

from etlmaster.informes import calcular_informe, media_ponderada, percentil
from etlmaster.nodos import ejecutar_accion
from etlmaster.tipos import Columna, Tabla


def _tabla() -> Tabla:
    """Dos canales: web con precios 1..10 y tienda con uno solo."""
    columnas = (
        Columna("canal", "texto"),
        Columna("precio", "numero"),
        Columna("unidades", "entero"),
    )
    filas = [{"canal": "web", "precio": precio, "unidades": 1} for precio in range(1, 11)] + [
        {"canal": "tienda", "precio": 100, "unidades": 1}
    ]
    return Tabla(columnas, filas)


def test_percentil_y_ponderada_a_mano():
    """Interpolación lineal y peso: cifras exactas conocidas."""
    assert percentil(list(range(1, 11)), 25) == 3.25
    assert percentil(list(range(1, 11)), 50) == 5.5
    assert percentil(list(range(1, 11)), 75) == 7.75
    assert percentil(list(range(1, 11)), 90) == 9.1
    assert percentil([], 90) is None
    assert percentil([7], 25) == 7
    assert media_ponderada([(10, 1), (20, 3)]) == 17.5
    assert media_ponderada([(10, 0), (20, 0)]) is None
    with pytest.raises(ValueError, match="negativos"):
        media_ponderada([(10, -1)])


@pytest.mark.parametrize(
    ("medida", "web", "total"),
    [
        ("mediana", 5.5, 6),
        ("percentil_25", 3.25, 3.5),
        ("percentil_75", 7.75, 8.5),
        ("percentil_90", 9.1, 10),
    ],
)
def test_informe_percentiles_y_total_recalculado(medida, web, total):
    """El total general sale de las 11 filas, no de promediar grupos.

    Con tienda=100, promediar las medianas de grupo daría 52,75; la
    mediana general de 1..10 y 100 es 6.
    """
    tabla, avisos, total_general = calcular_informe(_tabla(), ("canal",), medida, "precio")
    por_canal = {fila["canal"]: fila for fila in tabla.filas}
    nombre = tabla.columnas[-1].nombre
    assert por_canal["web"][nombre] == web
    assert por_canal["tienda"][nombre] == 100
    assert total_general == total
    assert avisos == ()


def test_informe_media_ponderada_vacios_y_peso_cero():
    """Sin valor o sin peso la fila no entra; peso cero, vacío con aviso."""
    columnas = (
        Columna("canal", "texto"),
        Columna("precio", "numero"),
        Columna("unidades", "entero"),
    )
    filas = [
        {"canal": "web", "precio": 10, "unidades": 1},
        {"canal": "web", "precio": 20, "unidades": 3},
        {"canal": "web", "precio": None, "unidades": 100},
        {"canal": "web", "precio": 999, "unidades": None},
        {"canal": "tienda", "precio": 50, "unidades": 0},
    ]
    tabla, avisos, total = calcular_informe(
        Tabla(columnas, filas), ("canal",), "media_ponderada", "precio", "unidades"
    )
    por_canal = {fila["canal"]: fila for fila in tabla.filas}
    nombre = "media ponderada de precio según unidades"
    assert por_canal["web"][nombre] == 17.5
    assert por_canal["tienda"][nombre] is None
    assert total == 17.5
    assert len(avisos) == 1 and "suma cero" in avisos[0]


def test_informe_ponderada_sin_peso_y_peso_negativo():
    """Sin columna de peso o con peso negativo: error en llano."""
    with pytest.raises(ValueError, match="hace de peso"):
        calcular_informe(_tabla(), ("canal",), "media_ponderada", "precio")
    columnas = (
        Columna("canal", "texto"),
        Columna("precio", "numero"),
        Columna("unidades", "entero"),
    )
    filas = [{"canal": "web", "precio": 10, "unidades": -2}]
    with pytest.raises(ValueError, match="negativos"):
        calcular_informe(
            Tabla(columnas, filas),
            ("canal",),
            "media_ponderada",
            "precio",
            "unidades",
        )


def test_tipos_duracion_y_porcentaje_se_conservan():
    """Percentil de duraciones es duración; ponderada de %, porcentaje."""
    columnas = (
        Columna("canal", "texto"),
        Columna("tiempo", "duracion"),
        Columna("margen", "porcentaje"),
        Columna("unidades", "entero"),
    )
    filas = [
        {"canal": "web", "tiempo": 60, "margen": 10, "unidades": 1},
        {"canal": "web", "tiempo": 120, "margen": 20, "unidades": 3},
    ]
    tabla, _avisos, total = calcular_informe(
        Tabla(columnas, filas), ("canal",), "percentil_75", "tiempo"
    )
    assert tabla.columnas[-1].tipo == "duracion"
    assert tabla.filas[0]["percentil 75 de tiempo"] == 105
    assert total == 105
    tabla, _avisos, _total = calcular_informe(
        Tabla(columnas, filas),
        ("canal",),
        "media_ponderada",
        "margen",
        "unidades",
    )
    assert tabla.columnas[-1].tipo == "porcentaje"
    assert tabla.filas[0]["media ponderada de margen según unidades"] == 17.5


def test_agrupar_mediana_percentiles_y_ponderada():
    """El paso Agrupar/resumir gana las mismas medidas que informes."""
    parametros = {
        "agrupar": ["canal"],
        "medidas": [
            {"campo": "precio", "medida": "mediana", "nombre": "mediana"},
            {"campo": "precio", "medida": "percentil_90", "nombre": "p90"},
            {
                "campo": "precio",
                "medida": "media_ponderada",
                "campo_base": "unidades",
                "nombre": "ponderada",
            },
        ],
    }
    resultado = ejecutar_accion("agrupar_resumir", parametros, [_tabla()])
    por_canal = {fila["canal"]: fila for fila in resultado.tabla.filas}
    assert por_canal["web"]["mediana"] == 5.5
    assert por_canal["web"]["p90"] == 9.1
    assert por_canal["web"]["ponderada"] == 5.5
    assert por_canal["tienda"]["mediana"] == 100
    tipos = {columna.nombre: columna.tipo for columna in resultado.tabla.columnas}
    assert tipos["mediana"] == "numero"


def test_agrupar_ponderada_peso_cero_avisa_y_negativo_bloquea():
    """Peso cero deja vacío con aviso; negativo, error en llano."""
    columnas = (
        Columna("canal", "texto"),
        Columna("precio", "numero"),
        Columna("unidades", "entero"),
    )
    parametros = {
        "agrupar": ["canal"],
        "medidas": [
            {
                "campo": "precio",
                "medida": "media_ponderada",
                "campo_base": "unidades",
                "nombre": "ponderada",
            }
        ],
    }
    tabla = Tabla(columnas, [{"canal": "web", "precio": 10, "unidades": 0}])
    resultado = ejecutar_accion("agrupar_resumir", parametros, [tabla])
    assert resultado.tabla.filas[0]["ponderada"] is None
    assert any("suma cero" in aviso for aviso in resultado.avisos)
    tabla = Tabla(columnas, [{"canal": "web", "precio": 10, "unidades": -1}])
    with pytest.raises(ValueError, match="negativos"):
        ejecutar_accion("agrupar_resumir", parametros, [tabla])
