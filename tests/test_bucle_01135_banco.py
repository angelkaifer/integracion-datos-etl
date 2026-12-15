"""Bucle 0.11.35 (banco): ARIMA fecha sin hora, filas vacías en R,
agrupar sin grupo fantasma, sí/no fase 2 y comparar grupos pequeño
o constante, todo con R real cuando está."""

import inspect
import shutil

import pytest

from etlmaster import r_externo
from etlmaster.banco import (
    CableBanco,
    ErrorPiezaBanco,
    PiezaBanco,
    codigo_r_generado,
    ejecutar_pieza,
)
from etlmaster.banco_fase2 import ejecutar_fase2
from etlmaster.r_externo import MotorRscript
from etlmaster.tipos import Columna, Tabla

sin_r = pytest.mark.skipif(shutil.which("Rscript") is None, reason="sin R en este equipo")


def _tabla(columnas, filas):
    return Tabla(tuple(Columna(n, t) for n, t in columnas), filas)


def _pieza(tipo, parametros):
    return PiezaBanco(id="g", proyecto_id="p", tipo=tipo, nombre=tipo, parametros=parametros)


def _entrada(columnas, filas):
    return [
        {
            "cable": CableBanco(id="c", proyecto_id="p", origen_id="o", destino_id="g"),
            "origen_id": "o",
            "resultado": {
                "tabla": {
                    "columnas": [{"nombre": n, "tipo": t} for n, t in columnas],
                    "filas": filas,
                }
            },
        }
    ]


# -- ARIMA: fecha sin hora con R real ---------------------------------------


@sin_r
@pytest.mark.parametrize(
    "fechas",
    [
        [f"2026-01-{dia:02d}" for dia in range(1, 13)],
        [f"{dia:02d}/01/2026" for dia in range(1, 13)],
        [f"2026-1-{dia}" for dia in range(1, 13)],
        [f"{dia}/1/2026" for dia in range(1, 13)],
    ],
)
def test_arima_fecha_sin_hora_r_real(fechas):
    # as.POSIXct(tryFormats=...) explotaba con fecha sin hora: la pieza
    # debe calcular y ordenar por la fecha real, no por el orden de filas.
    ordenadas = [{"cuando": fecha, "v": 10 + i} for i, fecha in enumerate(fechas)]
    columnas = [("cuando", "fecha"), ("v", "numero")]
    parametros = {"columna_valor": "v", "columna_tiempo": "cuando"}
    en_orden = ejecutar_fase2(
        _tabla(columnas, ordenadas), "arima", parametros, motor_r=MotorRscript()
    )
    al_reves = ejecutar_fase2(
        _tabla(columnas, list(reversed(ordenadas))), "arima", parametros, motor_r=MotorRscript()
    )
    assert en_orden["estado"] == "al_dia"
    assert en_orden["cifra"]["filas_usadas"] == 12
    assert al_reves["cifra"]["prevision_1"] == pytest.approx(en_orden["cifra"]["prevision_1"])
    assert al_reves["cifra"]["aicc"] == pytest.approx(en_orden["cifra"]["aicc"])


@sin_r
def test_arima_fecha_con_hora_sigue_ordenando_por_momento():
    filas = [{"cuando": f"{dia:02d}/01/2026 09:30", "v": 10 + dia} for dia in range(12, 0, -1)]
    resultado = ejecutar_fase2(
        _tabla([("cuando", "fecha_hora"), ("v", "numero")], filas),
        "arima",
        {"columna_valor": "v", "columna_tiempo": "cuando"},
        motor_r=MotorRscript(),
    )
    assert resultado["estado"] == "al_dia"
    assert resultado["cifra"]["filas_usadas"] == 12


# -- Motor R: filas vacías de una sola columna ------------------------------


def test_motor_r_lee_con_blank_lines_skip_false():
    fuente = inspect.getsource(r_externo)
    lecturas = fuente.count("read.csv(entrada")
    assert lecturas >= 7
    assert fuente.count("blank.lines.skip = FALSE)") == lecturas


@sin_r
def test_motor_r_filas_vacias_una_columna_no_se_saltan():
    tabla = _tabla(
        [("x", "texto")],
        [{"x": "a"}, {"x": ""}, {"x": None}, {"x": "b"}, {"x": ""}],
    )
    salida = MotorRscript().ejecutar_codigo_banco(
        tabla,
        "resultado <- data.frame(n = nrow(datos), vacias = sum(is.na(datos$x)))",
        1,
    )
    assert salida["tabla"]["filas"] == [{"n": 5, "vacias": 3}]


# -- Agrupar y resumir: contar con dos campos sin grupo fantasma ------------


@sin_r
def test_r_agrupar_contar_dos_campos_sin_grupo_fantasma():
    columnas = [("a", "texto"), ("b", "texto")]
    filas = [{"a": "x", "b": "1"}, {"a": "x", "b": "1"}, {"a": "y", "b": "2"}]
    codigo = codigo_r_generado(
        _pieza("agrupar_resumir", {"agrupar_campos": ["a", "b"], "medida": "contar"}),
        tipos=dict(columnas),
    )
    salida = MotorRscript().ejecutar_codigo_banco(_tabla(columnas, filas), codigo, 1)
    grupos = salida["tabla"]["filas"]
    # Solo las combinaciones observadas: nada de x/2 ni y/1 con Freq 0.
    assert len(grupos) == 2
    assert sorted(fila["Freq"] for fila in grupos) == [1, 2]
    assert sum(fila["Freq"] for fila in grupos) == len(filas)


@sin_r
def test_r_agrupar_porcentaje_dos_campos_sin_grupo_fantasma():
    columnas = [("a", "texto"), ("b", "texto"), ("v", "numero"), ("base", "numero")]
    filas = [
        {"a": "x", "b": "1", "v": 10, "base": 100},
        {"a": "y", "b": "2", "v": 20, "base": 100},
    ]
    codigo = codigo_r_generado(
        _pieza(
            "agrupar_resumir",
            {
                "agrupar_campos": ["a", "b"],
                "medida": "porcentaje",
                "campo_medida": "v",
                "campo_base": "base",
            },
        ),
        tipos=dict(columnas),
    )
    salida = MotorRscript().ejecutar_codigo_banco(_tabla(columnas, filas), codigo, 1)
    assert sorted(fila["valor"] for fila in salida["tabla"]["filas"]) == [10, 20]


# -- Fase 2: el sí/no canonicaliza sus escrituras ---------------------------


@sin_r
def test_fase2_si_no_escrituras_binomial():
    tabla = _tabla(
        [("r", "si_no")],
        [{"r": valor} for valor in ("Sí", "SI", "si", "true", "No", "NO", "false", "no")],
    )
    resultado = ejecutar_fase2(
        tabla,
        "binomial",
        {"columna": "r", "valor_exito": "SI", "proporcion_esperada": 0.5},
        motor_r=MotorRscript(),
    )
    assert resultado["estado"] == "al_dia"
    assert resultado["cifra"]["proporcion"] == pytest.approx(0.5)
    assert resultado["tabla"]["filas"][0]["exitos"] == 4


@sin_r
def test_fase2_si_no_escrituras_mcnemar_y_ab():
    filas = (
        [{"a": "No", "d": "SÍ"}] * 4
        + [{"a": "si", "d": "NO"}]
        + [{"a": "true", "d": "Sí"}] * 3
        + [{"a": "false", "d": "no"}] * 2
    )
    resultado = ejecutar_fase2(
        _tabla([("a", "si_no"), ("d", "si_no")], filas),
        "mcnemar",
        {"columna_antes": "a", "columna_despues": "d", "valor_exito": "true"},
        motor_r=MotorRscript(),
    )
    cuentas = {
        (fila["antes"], fila["despues"]): fila["filas"] for fila in resultado["tabla"]["filas"]
    }
    assert cuentas == {("no", "no"): 2, ("no", "sí"): 4, ("sí", "no"): 1, ("sí", "sí"): 3}

    filas_ab = [{"g": "A", "r": valor} for valor in ("Sí", "SI", "No", "NO")] + [
        {"g": "B", "r": valor} for valor in ("true", "si", "sí", "false")
    ]
    resultado_ab = ejecutar_fase2(
        _tabla([("g", "texto"), ("r", "si_no")], filas_ab),
        "ab",
        {"columna_grupo": "g", "columna_resultado": "r", "valor_exito": "sí"},
        motor_r=MotorRscript(),
    )
    conversiones = {
        fila["version"]: fila["conversiones"] for fila in resultado_ab["tabla"]["filas"]
    }
    assert conversiones == {"A": 2, "B": 3}


# -- Comparar grupos: pequeño o constante, error llano o resultado ----------


def _codigo_comparar():
    return codigo_r_generado(
        _pieza(
            "comparar_grupos",
            {"columna_grupo": "g", "columna_valor": "v", "grupo_a": "a", "grupo_b": "b"},
        ),
        tipos={"g": "texto", "v": "numero"},
    )


def _tabla_comparar(filas):
    return _tabla([("g", "texto"), ("v", "numero")], filas)


@sin_r
@pytest.mark.parametrize(
    "filas",
    [
        # Grupo de 2: Shapiro no puede, pero el contraste sí.
        [{"g": "a", "v": 1}, {"g": "a", "v": 2}, {"g": "b", "v": 3}, {"g": "b", "v": 4}],
        # Un grupo constante y el otro con variación: Welch calcula.
        [{"g": "a", "v": 5}] * 3 + [{"g": "b", "v": v} for v in (7, 8, 9)],
    ],
)
def test_r_comparar_pequeno_o_un_constante_da_resultado(filas):
    salida = MotorRscript().ejecutar_codigo_banco(_tabla_comparar(filas), _codigo_comparar(), 1)
    assert salida["cifra"]["p_valor"] is not None
    assert salida["cifra"]["diferencia"] > 0


@sin_r
@pytest.mark.parametrize(
    ("filas", "mensaje"),
    [
        ([{"g": "a", "v": 5}] * 3 + [{"g": "b", "v": 7}] * 3, "todos los"),
        (
            [{"g": "a", "v": 5}, {"g": "b", "v": 7}, {"g": "b", "v": 8}],
            "menos de 2 filas",
        ),
    ],
)
def test_r_comparar_constante_o_pequeno_error_llano(filas, mensaje):
    with pytest.raises(ValueError, match=mensaje) as fallo:
        MotorRscript().ejecutar_codigo_banco(_tabla_comparar(filas), _codigo_comparar(), 1)
    texto = str(fallo.value)
    assert "essentially constant" not in texto
    assert "sample size" not in texto
    assert "identical" not in texto


@sin_r
def test_motor_comparar_pequeno_constante_llano_o_resultado():
    motor = MotorRscript()
    with pytest.raises(ValueError, match="todos los"):
        motor.comparar_grupos(
            _tabla_comparar([{"g": "a", "v": 5}] * 3 + [{"g": "b", "v": 7}] * 3),
            "g",
            "v",
            "a",
            "b",
        )
    with pytest.raises(ValueError, match="menos de 2 filas"):
        motor.comparar_grupos(
            _tabla_comparar([{"g": "a", "v": 5}, {"g": "b", "v": 7}, {"g": "b", "v": 8}]),
            "g",
            "v",
            "a",
            "b",
        )
    # Un grupo constante o grupos de 2 sí dan contraste.
    contraste = motor.comparar_grupos(
        _tabla_comparar([{"g": "a", "v": 5}] * 3 + [{"g": "b", "v": v} for v in (7, 8, 9)]),
        "g",
        "v",
        "a",
        "b",
    )
    assert contraste["p_valor"] is not None
    contraste = motor.comparar_grupos(
        _tabla_comparar(
            [{"g": "a", "v": 1}, {"g": "a", "v": 2}, {"g": "b", "v": 3}, {"g": "b", "v": 4}]
        ),
        "g",
        "v",
        "a",
        "b",
    )
    assert contraste["p_valor"] is not None


@sin_r
def test_pieza_comparar_pequeno_o_constante():
    columnas = [("g", "texto"), ("v", "numero")]
    parametros = {"columna_grupo": "g", "columna_valor": "v", "grupo_a": "a", "grupo_b": "b"}
    # Grupo de 2 y un grupo constante: resultado con contraste.
    for filas in (
        [{"g": "a", "v": 1}, {"g": "a", "v": 2}, {"g": "b", "v": 3}, {"g": "b", "v": 4}],
        [{"g": "a", "v": 5}] * 3 + [{"g": "b", "v": v} for v in (7, 8, 9)],
    ):
        resultado = ejecutar_pieza(
            _pieza("comparar_grupos", parametros),
            _entrada(columnas, filas),
            {"motor_r": MotorRscript()},
        )
        assert resultado["cifra"]["p_valor"] is not None
    # Los dos constantes o un grupo de 1: error llano con descriptivas.
    for filas, mensaje in (
        ([{"g": "a", "v": 5}] * 3 + [{"g": "b", "v": 7}] * 3, "todos los valores son iguales"),
        ([{"g": "a", "v": 5}, {"g": "b", "v": 7}, {"g": "b", "v": 8}], "menos de 2 filas"),
    ):
        with pytest.raises(ErrorPiezaBanco, match=mensaje) as fallo:
            ejecutar_pieza(
                _pieza("comparar_grupos", parametros),
                _entrada(columnas, filas),
                {"motor_r": MotorRscript()},
            )
        assert fallo.value.datos["tabla"]["filas"]
