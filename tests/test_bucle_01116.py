"""0.11.16: filtrar/ordenar por instante con zona, hora con fracción,
calcular fechas sin salirse del calendario, unir columnas en llano,
redondeo comercial y aviso de parte vacía reconciliado."""

import pytest

from etlmaster import __version__
from etlmaster.nodos import ejecutar_accion
from etlmaster.tipos import Columna, Tabla, convertir


def _tabla(columnas, filas):
    return Tabla([Columna(nombre, tipo) for nombre, tipo in columnas], filas)


MOMENTOS = _tabla(
    [("cuando", "fecha_hora"), ("id", "entero")],
    [
        {"cuando": "2026-01-01T10:00:00+02:00", "id": 1},  # 08:00Z
        {"cuando": "2026-01-01T09:00:00Z", "id": 2},
    ],
)


def test_version():
    assert __version__ == "0.11.115"


def test_ordenar_fecha_hora_por_instante_no_por_hora_escrita():
    resultado = ejecutar_accion("ordenar", {"columna": "cuando"}, [MOMENTOS])
    assert [fila["id"] for fila in resultado.tabla.filas] == [1, 2]


def test_filtrar_fecha_hora_por_instante():
    menor = ejecutar_accion(
        "filtrar",
        {"columna": "cuando", "operador": "menor", "valor": "2026-01-01T09:00:00Z"},
        [MOMENTOS],
    )
    assert [fila["id"] for fila in menor.tabla.filas] == [1]
    igual = ejecutar_accion(
        "filtrar",
        {"columna": "cuando", "operador": "igual", "valor": "2026-01-01T08:00:00Z"},
        [MOMENTOS],
    )
    assert [fila["id"] for fila in igual.tabla.filas] == [1]


def test_hora_con_fraccion_no_se_pierde():
    assert convertir("09:30:00.5", "hora") == "09:30:00.500000"
    tabla = _tabla(
        [("h", "hora")],
        [{"h": "09:31"}, {"h": "09:30:00.5"}, {"h": "09:30:01"}],
    )
    ordenada = ejecutar_accion("ordenar", {"columna": "h"}, [tabla])
    assert [fila["h"] for fila in ordenada.tabla.filas] == [
        "09:30:00.5",
        "09:30:01",
        "09:31",
    ]
    filtrada = ejecutar_accion(
        "filtrar", {"columna": "h", "operador": "mayor", "valor": "09:30:00"}, [tabla]
    )
    assert len(filtrada.tabla.filas) == 3


@pytest.mark.parametrize(
    "fecha,operacion,cantidad",
    [
        ("9999-12-31", "sumar_dias", 1),
        ("0001-01-01", "restar_dias", 1),
        ("2026-01-01", "sumar_dias", 10**12),
    ],
)
def test_calcular_fechas_fuera_del_calendario_va_a_error_en_llano(fecha, operacion, cantidad):
    tabla = _tabla([("f", "fecha")], [{"f": fecha}])
    resultado = ejecutar_accion(
        "calcular_fechas",
        {"columna": "f", "operacion": operacion, "cantidad": cantidad},
        [tabla],
    )
    assert resultado.tabla.filas == ()
    assert len(resultado.filas_error) == 1
    assert "se sale del calendario" in resultado.filas_error[0].motivo


def test_calcular_fechas_normal_sigue_igual():
    tabla = _tabla([("f", "fecha")], [{"f": "2026-01-31"}])
    resultado = ejecutar_accion(
        "calcular_fechas",
        {"columna": "f", "operacion": "sumar_dias", "cantidad": 1},
        [tabla],
    )
    assert resultado.tabla.filas[0]["f más 1 días"] == "2026-02-01"


def test_unir_columnas_en_llano():
    tabla = _tabla(
        [("nombre", "texto"), ("activo", "si_no"), ("importe", "numero"), ("jornada", "duracion")],
        [{"nombre": "Ana", "activo": True, "importe": 45.0, "jornada": 450}],
    )
    resultado = ejecutar_accion(
        "unir_columnas",
        {
            "columnas": ["nombre", "activo", "importe", "jornada"],
            "separador": " - ",
            "nueva_columna": "resumen",
        },
        [tabla],
    )
    assert resultado.tabla.filas[0]["resumen"] == "Ana - sí - 45 - 7:30"


def test_redondear_comercial_la_mitad_sube():
    tabla = _tabla(
        [("x", "numero")],
        [{"x": 2.675}, {"x": 1.005}, {"x": 2.5}, {"x": -2.5}, {"x": 25.418}],
    )
    dos = ejecutar_accion("redondear", {"columna": "x", "decimales": 2}, [tabla])
    assert [fila["x"] for fila in dos.tabla.filas] == [2.68, 1.01, 2.5, -2.5, 25.42]
    cero = ejecutar_accion("redondear", {"columna": "x", "decimales": 0}, [tabla])
    assert [fila["x"] for fila in cero.tabla.filas] == [3, 1, 3, -3, 25]


def test_redondear_numero_enorme_no_revienta():
    tabla = _tabla([("x", "numero")], [{"x": 1e308}, {"x": 10**40}])
    resultado = ejecutar_accion("redondear", {"columna": "x", "decimales": 2}, [tabla])
    assert len(resultado.tabla.filas) == 2
    assert not resultado.filas_error


def test_parte_texto_vacia_se_cuenta_en_el_aviso():
    tabla = _tabla([("t", "texto")], [{"t": "-abc"}, {"t": "abc-"}, {"t": "sin"}])
    resultado = ejecutar_accion(
        "parte_texto", {"columna": "t", "modo": "antes_de", "separador": "-"}, [tabla]
    )
    vacias = [fila for fila in resultado.tabla.filas if fila["parte de t"] is None]
    assert len(vacias) == 2
    texto_avisos = " ".join(resultado.avisos)
    assert "En 1 fila no aparece el separador" in texto_avisos
    assert "En 1 fila la parte pedida está vacía" in texto_avisos
