"""Fase 2 del banco: catálogo declarativo, código R y ejecución.

Motor falso: ningún test necesita R instalado. Lo que se comprueba es
el contrato (30 cubiertas de 33, 3 comodines, cuentas reconciliadas,
espera sin R, tanda 3 no disponible hasta fijar el paquete CRAN) y
que cada código generado lleva su llamada esperada.
"""

import pytest

from etlmaster.banco import CATALOGO_PIEZAS
from etlmaster.banco_fase2 import (
    CATALOGO_PIEZAS_FASE2,
    COMODINES_FASE2,
    VARIANTES_FASE2,
    codigo_r_fase2,
    ejecutar_fase2,
    entrada_fase2,
)
from etlmaster.tipos import Columna, Tabla

TODAS = CATALOGO_PIEZAS_FASE2 + VARIANTES_FASE2 + COMODINES_FASE2


def tabla_grupos():
    return Tabla(
        [Columna("valor", "numero"), Columna("grupo", "texto")],
        [
            {"valor": 10, "grupo": "A"},
            {"valor": 12, "grupo": "A"},
            {"valor": 20, "grupo": "B"},
            {"valor": 22, "grupo": "B"},
            {"valor": None, "grupo": "B"},
            {"valor": 30, "grupo": "C"},
        ],
    )


class MotorFalso:
    def __init__(self, salida=None, error=None):
        self.salida = salida or {
            "tabla": {
                "columnas": [{"nombre": "par", "tipo": "texto"}],
                "filas": [{"par": "B-A"}],
            },
            "cifra": {"p_valor": 0.04},
        }
        self.error = error
        self.llamadas = []

    def ejecutar_codigo_banco(self, tabla, codigo, semilla):
        self.llamadas.append((tabla, codigo, semilla))
        if self.error:
            raise self.error
        return self.salida


# -- Catálogo: cuentas y compatibilidad con el banco -----------------------


def test_cuentas_30_de_33():
    assert len(CATALOGO_PIEZAS_FASE2) == 12
    assert len(VARIANTES_FASE2) == 18
    assert len(COMODINES_FASE2) == 3
    cubiertas = CATALOGO_PIEZAS_FASE2 + VARIANTES_FASE2
    assert len(cubiertas) == 30
    assert len(TODAS) == 33
    assert [e["id"] for e in CATALOGO_PIEZAS_FASE2] == [
        "mixtos",
        "mediacion",
        "clustering",
        "arbol_decision",
        "pca",
        "mide_bien",
        "supervivencia",
        "control_proceso",
        "benford",
        "muestra_auditoria",
        "meta_analisis",
        "red_relaciones",
    ]
    assert [e["id"] for e in VARIANTES_FASE2] == [
        f"variante_{hueco}"
        for hueco in (
            "anova",
            "pareadas",
            "una_muestra",
            "tost",
            "ancova",
            "manova",
            "logistica",
            "poisson",
            "moderacion",
            "random_forest",
            "icc",
            "bland_altman",
            "binomial",
            "ab",
            "mcnemar",
            "intervalo_proporcion",
            "arima",
            "potencia",
        )
    ]
    assert [e["id"] for e in COMODINES_FASE2] == [
        "comodin_factorial",
        "comodin_bayes",
        "comodin_mapa",
    ]


def test_tandas_20_6_4_y_3_comodines():
    cubiertas = CATALOGO_PIEZAS_FASE2 + VARIANTES_FASE2
    assert sum(1 for e in cubiertas if e["tanda"] == 1) == 20
    assert sum(1 for e in cubiertas if e["tanda"] == 2) == 6
    assert sum(1 for e in cubiertas if e["tanda"] == 3) == 4
    assert all(e["tanda"] is None for e in COMODINES_FASE2)
    # Tandas 1 y 2 no descargan paquetes: R base o recomendados.
    for entrada in cubiertas:
        if entrada["tanda"] in (1, 2):
            assert entrada["origen_paquete"] in ("base", "recomendado")
            assert entrada["estado_cobertura"] == "cubierta"
        else:
            assert entrada["origen_paquete"] == "cran_cerrado"
            assert entrada["estado_cobertura"] == "no_disponible_hasta_fijar"
            # Sin huellas inventadas.
            assert entrada["version_paquete"] is None
            assert entrada["sha256_paquete"] is None


def test_entradas_compatibles_con_catalogo_piezas():
    claves_banco = set(CATALOGO_PIEZAS[0])
    for entrada in TODAS:
        assert claves_banco <= set(entrada)
        assert {"campos", "paquete", "estado_cobertura", "tanda", "avisos_interpretacion"} <= set(
            entrada
        )
        assert entrada["entradas"] == [{"puerto": "tabla", "tipo": "tabla", "multiple": False}]
        assert entrada["vivo"] is False
        assert entrada["codigo_r_editable"] is True
        assert entrada["avisos_interpretacion"]
    ids_banco = {pieza["id"] for pieza in CATALOGO_PIEZAS}
    for variante in VARIANTES_FASE2:
        assert variante["forma"] == "variante"
        # variante_de nombra la pieza base (del banco o fase 2).
        assert variante["variante_de"] in ids_banco | {e["id"] for e in CATALOGO_PIEZAS_FASE2}
    assert all(e["variante_de"] == "mi_codigo_r" for e in COMODINES_FASE2)
    assert all(e["estado_cobertura"] == "comodin_declarado" for e in COMODINES_FASE2)


def test_campos_genericos_bien_formados():
    for entrada in TODAS:
        claves = [campo["clave"] for campo in entrada["campos"]]
        assert len(claves) == len(set(claves)), entrada["id"]
        for campo in entrada["campos"]:
            assert {"clave", "etiqueta", "tipo", "opciones", "defecto", "ayuda"} <= set(campo)
            assert campo["tipo"] in ("columna", "columnas", "numero", "texto", "seleccion")
            assert campo["etiqueta"] and campo["ayuda"]
            if campo["tipo"] == "seleccion":
                assert campo["opciones"]
                assert campo["defecto"] in campo["opciones"]


# -- Código R generado ------------------------------------------------------


@pytest.mark.parametrize("entrada", TODAS, ids=lambda e: e["id"])
def test_cada_codigo_contiene_su_llamada(entrada):
    codigo = codigo_r_fase2(entrada["id"], {}, semilla=123)
    assert entrada["llamada_r"] in codigo
    assert "set.seed(123)" in codigo
    assert "resultado <- list(" in codigo
    assert "tabla = " in codigo and "cifra = c(" in codigo


def test_alias_sin_prefijo_y_semilla():
    assert entrada_fase2("anova")["id"] == "variante_anova"
    assert entrada_fase2("factorial")["id"] == "comodin_factorial"
    assert codigo_r_fase2("anova", {}, 7) == codigo_r_fase2("variante_anova", {}, 7)
    with pytest.raises(ValueError, match="no es una pieza"):
        codigo_r_fase2("no_existe")
    with pytest.raises(TypeError):
        codigo_r_fase2("anova", {}, semilla="7")


def test_codigo_escapa_literales():
    codigo = codigo_r_fase2(
        "anova",
        {"columna_valor": 'x"; system("id") #', "columna_grupo": "gru\\po\n"},
        1,
    )
    assert '.col_num("x\\"; system(\\"id\\") #")' in codigo
    assert 'system("id")' not in codigo.replace('\\"', "")


def test_codigo_sin_parametros_no_inventa_margen_ni_referencia():
    assert "margen <- NA_real_" in codigo_r_fase2("tost")
    assert "referencia <- NA_real_" in codigo_r_fase2("una_muestra")
    codigo = codigo_r_fase2(
        "tost",
        {"columna_valor": "importe", "columna_grupo": "canal", "margen": 25},
        5,
    )
    assert "margen <- 25.0" in codigo
    assert '.col_num("importe")' in codigo


def test_codigo_tanda3_usa_paquete_con_doble_dos_puntos():
    for tipo, llamada in (
        ("mixtos", "lme4::lmer("),
        ("random_forest", "ranger::ranger("),
        ("meta_analisis", "metafor::rma("),
        ("red_relaciones", "igraph::graph_from_data_frame("),
    ):
        assert llamada in codigo_r_fase2(tipo)


def test_parametros_invalidos():
    with pytest.raises(ValueError, match="no tiene"):
        codigo_r_fase2("anova", {"columna_inventada": "x"})
    with pytest.raises(ValueError, match="opciones"):
        codigo_r_fase2("clustering", {"metodo": "magia"})
    with pytest.raises(ValueError, match="número"):
        codigo_r_fase2("tost", {"margen": "mucho"})
    with pytest.raises(ValueError, match="mayor que 0"):
        codigo_r_fase2("tost", {"margen": 0})


# -- Ejecución: espera, motor, cuentas y validación -------------------------


def test_sin_r_espera_sin_contraste_y_cuentas():
    resultado = ejecutar_fase2(
        tabla_grupos(),
        "anova",
        {"columna_valor": "valor", "columna_grupo": "grupo"},
    )
    assert resultado["tipo"] == "variante_anova"
    assert resultado["estado"] == "espera_r"
    assert resultado["espera_r"] is True
    assert resultado["sin_contraste_r"] is True
    assert resultado["tabla"] is None and resultado["cifra"] is None
    assert resultado["filas_entrada"] == 6
    assert resultado["filas_usadas"] == 5
    assert resultado["ausentes"] == 1
    assert resultado["filas_entrada"] == resultado["filas_usadas"] + resultado["ausentes"]
    assert "aov(" in resultado["codigo_r"]
    assert any("Instalación automática de R" in aviso for aviso in resultado["avisos"])


def test_con_motor_falso_al_dia():
    motor = MotorFalso()
    tabla = tabla_grupos()
    resultado = ejecutar_fase2(
        tabla,
        "variante_anova",
        {"columna_valor": "valor", "columna_grupo": "grupo"},
        motor_r=motor,
        semilla=99,
    )
    assert resultado["estado"] == "al_dia"
    assert resultado["sin_contraste_r"] is False
    assert resultado["cifra"] == {"p_valor": 0.04}
    assert resultado["filas_salida"] == 1
    assert len(motor.llamadas) == 1
    tabla_motor, codigo_motor, semilla_motor = motor.llamadas[0]
    assert tabla_motor is tabla and semilla_motor == 99
    assert codigo_motor == resultado["codigo_r"]


def test_motor_sin_r_vuelve_a_espera():
    motor = MotorFalso(error=ValueError("R no encontrado en este equipo"))
    resultado = ejecutar_fase2(
        tabla_grupos(),
        "anova",
        {"columna_valor": "valor", "columna_grupo": "grupo"},
        motor_r=motor,
    )
    assert resultado["estado"] == "espera_r"
    assert resultado["cifra"] is None


def test_error_del_motor_se_propaga():
    motor = MotorFalso(error=ValueError("Tu código R ha fallado en esta pieza"))
    with pytest.raises(ValueError, match="ha fallado"):
        ejecutar_fase2(
            tabla_grupos(),
            "anova",
            {"columna_valor": "valor", "columna_grupo": "grupo"},
            motor_r=motor,
        )


def test_paquete_no_fijado_no_llama_al_motor():
    motor = MotorFalso()
    tabla = Tabla(
        [Columna("valor", "numero"), Columna("sede", "texto")],
        [
            {"valor": v, "sede": s}
            for v, s in [(1, "A"), (2, "A"), (3, "B"), (4, "B"), (5, "C"), (6, "C")]
        ],
    )
    resultado = ejecutar_fase2(
        tabla,
        "mixtos",
        {"columna_respuesta": "valor", "columna_grupo": "sede"},
        motor_r=motor,
    )
    assert resultado["estado"] == "no_disponible_hasta_fijar"
    assert resultado["estado_cobertura"] == "no_disponible_hasta_fijar"
    assert resultado["tabla"] is None and resultado["cifra"] is None
    assert "lme4::lmer(" in resultado["codigo_r"]
    assert motor.llamadas == []


@pytest.mark.parametrize("tipo", ["factorial", "bayes", "mapa"])
def test_comodines_no_ejecutan_nada_guiado(tipo):
    motor = MotorFalso()
    resultado = ejecutar_fase2(tabla_grupos(), tipo, {}, motor_r=motor)
    assert resultado["estado"] == "comodin_declarado"
    assert resultado["sin_contraste_r"] is True
    assert resultado["tabla"] is None and resultado["cifra"] is None
    assert motor.llamadas == []
    assert "Mi código R" in resultado["resumen"]


def test_validacion_columna_que_no_esta():
    with pytest.raises(ValueError, match="no está en la tabla"):
        ejecutar_fase2(
            tabla_grupos(),
            "anova",
            {"columna_valor": "importe", "columna_grupo": "grupo"},
        )


def test_validacion_falta_lo_requerido():
    with pytest.raises(ValueError, match="Diferencia que te da igual"):
        ejecutar_fase2(
            tabla_grupos(),
            "tost",
            {"columna_valor": "valor", "columna_grupo": "grupo"},
        )
    with pytest.raises(ValueError, match="Columna de valores"):
        ejecutar_fase2(tabla_grupos(), "anova", {"columna_grupo": "grupo"})


def test_validacion_tipo_y_valores_que_no_encajan():
    tabla = Tabla(
        [Columna("valor", "texto"), Columna("grupo", "texto")],
        [
            {"valor": "mucho", "grupo": "A"},
            {"valor": "poco", "grupo": "B"},
            {"valor": "algo", "grupo": "B"},
        ],
    )
    with pytest.raises(ValueError, match="no son números"):
        ejecutar_fase2(tabla, "anova", {"columna_valor": "valor", "columna_grupo": "grupo"})
    tabla_fecha = Tabla(
        [Columna("valor", "fecha"), Columna("grupo", "texto")],
        [{"valor": "2026-01-01", "grupo": "A"}, {"valor": "2026-01-02", "grupo": "B"}],
    )
    with pytest.raises(ValueError, match="cantidades"):
        ejecutar_fase2(tabla_fecha, "anova", {"columna_valor": "valor", "columna_grupo": "grupo"})


def test_validacion_cuentas_grupos_y_binaria():
    # TOST compara exactamente dos grupos y aquí hay tres.
    with pytest.raises(ValueError, match="exactamente dos grupos"):
        ejecutar_fase2(
            tabla_grupos(),
            "tost",
            {"columna_valor": "valor", "columna_grupo": "grupo", "margen": 5},
        )
    tabla = Tabla(
        [Columna("respuesta", "texto")],
        [{"respuesta": "sí"}, {"respuesta": "no"}, {"respuesta": "quizá"}],
    )
    with pytest.raises(ValueError, match="espera dos"):
        ejecutar_fase2(tabla, "intervalo_proporcion", {"columna": "respuesta"})
    with pytest.raises(ValueError, match="no aparece"):
        ejecutar_fase2(
            Tabla([Columna("respuesta", "texto")], [{"respuesta": "sí"}, {"respuesta": "no"}]),
            "intervalo_proporcion",
            {"columna": "respuesta", "valor_exito": "vale"},
        )


def test_cuentas_benford_solo_positivos():
    tabla = Tabla(
        [Columna("importe", "numero")],
        [{"importe": v} for v in (120, 230, 45, 9, 800, 1500, 0, -30, None)],
    )
    resultado = ejecutar_fase2(tabla, "benford", {"columna_valor": "importe"})
    assert resultado["estado"] == "espera_r"
    assert resultado["filas_entrada"] == 9
    assert resultado["filas_usadas"] == 6
    assert resultado["ausentes"] == 3


def test_potencia_y_muestra_sin_columnas_requeridas():
    tabla = tabla_grupos()
    potencia = ejecutar_fase2(tabla, "potencia", {"efecto": 5, "desviacion": 10})
    assert potencia["estado"] == "espera_r"
    assert potencia["filas_usadas"] == potencia["filas_entrada"]
    assert "power.t.test(" in potencia["codigo_r"]
    muestra = ejecutar_fase2(tabla, "muestra_auditoria", {})
    assert muestra["estado"] == "espera_r"
    assert muestra["parametros"]["error_tolerable"] == 0.05
    with pytest.raises(ValueError, match="no puede ser 0"):
        ejecutar_fase2(tabla, "potencia", {"efecto": 0})
