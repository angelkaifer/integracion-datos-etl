"""Huecos R, piezas nuevas: «Palabras más repetidas» y «Curva ROC
y AUC» híbrida (curva/AUC/tabla sin R, intervalo DeLong en espera).

AUC esperado calculado a mano: positivos 0,9/0,8/0,4 contra
negativos 0,7/0,3/0,1 ganan 3+3+2 = 8 de 9 parejas: AUC = 8/9.
"""

import pytest

from etlmaster.banco import (
    CATALOGO_PIEZAS,
    ErrorPiezaBanco,
    aptitud_dashboard,
    buscar_piezas_banco,
    codigo_r_generado,
    configuracion_faltante,
    ejecutar_pieza,
    es_codigo_tocado,
    es_vivo,
    pieza_catalogo,
)
from etlmaster.dominio import CableBanco, PiezaBanco
from etlmaster.r_externo import validar_codigo_r_editado
from etlmaster.tipos import Columna, Tabla


def _entrada(tabla: Tabla) -> list[dict]:
    return [
        {
            "cable": CableBanco("k", "p", "e", "x"),
            "origen_id": "e",
            "resultado": {
                "tabla": {
                    "columnas": [{"nombre": c.nombre, "tipo": c.tipo} for c in tabla.columnas],
                    "filas": tabla.filas,
                }
            },
        }
    ]


TABLA_TEXTO = Tabla(
    (Columna("respuesta", "texto"),),
    [
        {"respuesta": "El servicio es muy bueno, muy bueno"},
        {"respuesta": "Servicio lento y trato bueno"},
        {"respuesta": ""},
        {"respuesta": "Árbol árbol ARBOL y año ano"},
    ],
)


def _palabras(tabla: Tabla = TABLA_TEXTO, **extra) -> dict:
    parametros = {"columna_texto": "respuesta"}
    parametros.update(extra)
    pieza = PiezaBanco("p1", "p", "palabras_repetidas", "Palabras", parametros)
    return ejecutar_pieza(pieza, _entrada(tabla))


def test_palabras_conteo_a_mano():
    # Vacías fuera (el, es, muy, y): bueno 3, servicio 2, árbol 3,
    # lento 1, trato 1, año 1, ano 1 -> 12 contadas, 7 distintas.
    resultado = _palabras()
    filas = {f["palabra"]: f for f in resultado["tabla"]["filas"]}
    assert filas["bueno"]["veces"] == 3
    assert filas["bueno"]["en cuántas respuestas"] == 2
    assert filas["servicio"]["veces"] == 2
    assert filas["servicio"]["en cuántas respuestas"] == 2
    # Sin acentos ni mayúsculas cuentan juntas; la ñ no se funde.
    assert filas["árbol"]["veces"] == 3
    assert filas["año"]["veces"] == 1
    assert filas["ano"]["veces"] == 1
    assert resultado["cifra"]["palabras_contadas"] == 12
    assert resultado["cifra"]["palabras_distintas"] == 7
    assert resultado["filas_usadas"] == 3
    assert resultado["ausentes"] == 1
    assert any("No lematiza" in s for s in resultado["supuestos"])
    assert any("negaciones" in s for s in resultado["supuestos"])


def test_palabras_sin_quitar_vacias_top_y_minimo():
    resultado = _palabras(quitar_vacias="no", top_n="2")
    assert len(resultado["tabla"]["filas"]) == 2
    assert resultado["cifra"]["palabras_vacias_quitadas"] == 0
    assert any("No se quitan palabras vacías" in s for s in resultado["supuestos"])

    corto = _palabras(minimo_letras="6")
    palabras = {f["palabra"] for f in corto["tabla"]["filas"]}
    assert palabras == {"servicio"}  # el resto, por debajo de 6 letras
    assert corto["cifra"]["palabras_cortas_quitadas"] > 0


def test_palabras_vacias_visibles_y_editables():
    entrada = pieza_catalogo("palabras_repetidas")
    campo = next(c for c in entrada["campos"] if c["clave"] == "palabras_vacias")
    assert "de" in campo["defecto"] and "que" in campo["defecto"]
    # Lista propia: «bueno» pasa a ser vacía y desaparece del conteo.
    resultado = _palabras(palabras_vacias="bueno, el, es, muy, y")
    assert "bueno" not in {f["palabra"] for f in resultado["tabla"]["filas"]}


def test_palabras_errores_en_llano():
    vacia = Tabla((Columna("respuesta", "texto"),), [{"respuesta": ""}])
    with pytest.raises(ErrorPiezaBanco, match="está vacía en todas las filas"):
        _palabras(vacia)
    solo_vacias = Tabla((Columna("respuesta", "texto"),), [{"respuesta": "de la que"}])
    with pytest.raises(ErrorPiezaBanco, match="ninguna palabra que contar"):
        _palabras(solo_vacias)


TABLA_ROC = Tabla(
    (Columna("realidad", "texto"), Columna("puntuacion", "numero")),
    [
        {"realidad": "sí", "puntuacion": 0.9},
        {"realidad": "sí", "puntuacion": 0.8},
        {"realidad": "sí", "puntuacion": 0.4},
        {"realidad": "no", "puntuacion": 0.7},
        {"realidad": "no", "puntuacion": 0.3},
        {"realidad": "no", "puntuacion": 0.1},
        {"realidad": "", "puntuacion": 0.5},
    ],
)


def _pieza_roc(**extra) -> PiezaBanco:
    parametros = {
        "columna_realidad": "realidad",
        "valor_si": "sí",
        "columna_puntuacion": "puntuacion",
    }
    parametros.update(extra)
    return PiezaBanco("r1", "p", "curva_roc", "ROC", parametros)


class MotorSinR:
    def ejecutar_codigo_banco(self, tabla, codigo, semilla):
        validar_codigo_r_editado(codigo)
        raise ValueError("R no encontrado en este equipo.")


class MotorConIC:
    def __init__(self):
        self.codigo = None

    def ejecutar_codigo_banco(self, tabla, codigo, semilla):
        validar_codigo_r_editado(codigo)
        self.codigo = codigo
        return {
            "tabla": {"columnas": [], "filas": []},
            "cifra": {"auc": 8 / 9, "ic_min": 0.55, "ic_max": 0.99},
        }


def test_roc_auc_a_mano_y_espera_sin_r():
    with pytest.raises(ErrorPiezaBanco) as error:
        ejecutar_pieza(_pieza_roc(), _entrada(TABLA_ROC), {"motor_r": MotorSinR()})
    parcial = error.value.datos
    assert parcial["espera_r"] is True
    assert parcial["sin_contraste_r"] is True
    assert parcial["cifra"]["auc"] == pytest.approx(8 / 9)
    assert "ic_min" not in parcial["cifra"]  # sin R no se inventa
    assert parcial["grafico"]["tipo"] == "curva_roc"
    assert parcial["grafico"]["puntos"][0] == {"x": 0, "y": 0}
    assert parcial["grafico"]["puntos"][-1]["x"] == 1
    assert parcial["grafico"]["puntos"][-1]["y"] == 1
    assert parcial["filas_usadas"] == 6
    assert parcial["ausentes"] == 1
    # En espera, enviable al dashboard sin intervalo, marcado.
    aptitud = aptitud_dashboard(_pieza_roc(), "error", parcial)
    assert aptitud["apto"] is True
    assert aptitud["sin_contraste_r"] is True


def test_roc_tabla_umbrales_y_youden_a_mano():
    with pytest.raises(ErrorPiezaBanco) as error:
        ejecutar_pieza(_pieza_roc(), _entrada(TABLA_ROC), {})
    parcial = error.value.datos
    filas = {f["umbral"]: f for f in parcial["tabla"]["filas"]}
    # Umbral 0,8: VP 2, FP 0, VN 3, FN 1.
    assert filas[0.8]["verdaderos positivos"] == 2
    assert filas[0.8]["falsos positivos"] == 0
    assert filas[0.8]["sensibilidad"] == pytest.approx(2 / 3)
    assert filas[0.8]["especificidad"] == 1
    assert filas[0.8]["valor predictivo positivo"] == 1
    assert filas[0.8]["valor predictivo negativo"] == pytest.approx(3 / 4)
    # Youden máximo: 2/3+1-1 = 2/3 en 0,8 (en 0,4: 1+2/3-1 = 2/3,
    # empate que se rompe por mayor especificidad).
    assert parcial["cifra"]["umbral"] == 0.8
    assert parcial["cifra"]["indice_youden"] == pytest.approx(2 / 3)
    assert any("sugerencia de Youden" in s for s in parcial["supuestos"])


def test_roc_umbral_manual_direccion_invertida_y_optimismo():
    with pytest.raises(ErrorPiezaBanco) as error:
        ejecutar_pieza(_pieza_roc(umbral="0,4", mismos_datos="si"), _entrada(TABLA_ROC), {})
    parcial = error.value.datos
    assert parcial["cifra"]["sensibilidad"] == 1
    assert parcial["cifra"]["especificidad"] == pytest.approx(2 / 3)
    assert any("optimista" in a for a in parcial["avisos"])

    invertida = Tabla(
        TABLA_ROC.columnas,
        [
            {**fila, "puntuacion": -fila["puntuacion"]} if fila["puntuacion"] is not None else fila
            for fila in TABLA_ROC.filas
        ],
    )
    with pytest.raises(ErrorPiezaBanco) as error2:
        ejecutar_pieza(_pieza_roc(direccion="menor_es_si"), _entrada(invertida), {})
    assert error2.value.datos["cifra"]["auc"] == pytest.approx(8 / 9)
    assert error2.value.datos["cifra"]["umbral"] == pytest.approx(-0.8)


def test_roc_con_r_intervalo_delong():
    motor = MotorConIC()
    resultado = ejecutar_pieza(_pieza_roc(), _entrada(TABLA_ROC), {"motor_r": motor})
    assert resultado["cifra"]["ic_min"] == 0.55
    assert resultado["cifra"]["ic_max"] == 0.99
    assert resultado["sin_contraste_r"] is False
    assert any("DeLong" in s for s in resultado["supuestos"])
    # El código que se ejecuta es el generado visible, R base.
    assert "outer(positivos, negativos" in motor.codigo
    assert "library(" not in motor.codigo


def test_roc_errores_en_llano():
    tres = Tabla(
        TABLA_ROC.columnas,
        list(TABLA_ROC.filas) + [{"realidad": "quizá", "puntuacion": 0.2}],
    )
    with pytest.raises(ErrorPiezaBanco, match="dos valores"):
        ejecutar_pieza(_pieza_roc(), _entrada(tres), {})
    with pytest.raises(ErrorPiezaBanco, match="no sale en"):
        ejecutar_pieza(_pieza_roc(valor_si="vale"), _entrada(TABLA_ROC), {})
    pieza = _pieza_roc(valor_si="")
    cables = [CableBanco("k", "p", "e", "r1")]
    assert "cuenta como «sí»" in (configuracion_faltante(pieza, cables) or "")


def test_codigo_r_piezas_editable_y_valido():
    for pieza in (
        PiezaBanco(
            "p1",
            "p",
            "palabras_repetidas",
            "Palabras",
            {"columna_texto": "respuesta"},
        ),
        _pieza_roc(),
    ):
        codigo = codigo_r_generado(pieza)
        validar_codigo_r_editado(codigo)  # no levanta: frontera estricta
        assert "library(" not in codigo
        assert pieza_catalogo(pieza.tipo)["codigo_r_editable"] is True
    codigo_palabras = codigo_r_generado(
        PiezaBanco(
            "p1",
            "p",
            "palabras_repetidas",
            "Palabras",
            {"columna_texto": "respuesta"},
        )
    )
    assert 'chartr("ÁÉÍÓÚÜÑ"' in codigo_palabras
    assert "strsplit" in codigo_palabras
    # Tocar el código marca la pieza y deja de ser viva (patrón actual).
    tocada = PiezaBanco(
        "p1",
        "p",
        "palabras_repetidas",
        "Palabras",
        {"columna_texto": "respuesta", "codigo_r_editado": "resultado <- datos\n"},
    )
    assert es_codigo_tocado(tocada) is True
    assert es_vivo(tocada) is False
    assert (
        es_vivo(
            PiezaBanco(
                "p1",
                "p",
                "palabras_repetidas",
                "Palabras",
                {"columna_texto": "respuesta"},
            )
        )
        is True
    )


def test_catalogo_49_y_buscador_palabra_completa():
    assert len(CATALOGO_PIEZAS) == 49  # 47 + palabras + ROC
    assert [p["id"] for p in buscar_piezas_banco("roc")] == ["curva_roc"]
    assert [p["id"] for p in buscar_piezas_banco("auc")] == ["curva_roc"]
    assert [p["id"] for p in buscar_piezas_banco("palabras repetidas")] == ["palabras_repetidas"]
    # «roc» no casa dentro de «proceso» ni «area» dentro de «pareadas».
    assert "control_proceso" not in [p["id"] for p in buscar_piezas_banco("roc")]
    assert "variante_pareadas" not in [p["id"] for p in buscar_piezas_banco("area")]
    # Sin consulta, todo el catálogo.
    assert len(buscar_piezas_banco("")) == 49


def test_codigo_r_generado_parsea_en_r_real():
    """El código visible de los tipos nuevos es R válido de verdad.

    Regresión: «stop("... " \\n "...")» no es R (las cadenas no se
    pegan solas) y ROC/tarta/pirámide/embudo fallaban con R real
    aunque el motor de mentira de los tests lo dejaba pasar.
    """
    import shutil
    import subprocess

    from etlmaster.banco import TIPOS_GRAFICO, TIPOS_GRAFICO_INVESTIGACION

    if not shutil.which("Rscript"):
        pytest.skip("sin Rscript en este equipo")
    piezas = [
        PiezaBanco(
            "g",
            "p",
            "grafico",
            "Gráfico",
            {
                "tipo_grafico": tipo,
                "columna_x": "cat",
                "columna_y": "valor",
                "columna_grupo": "grupo",
            },
        )
        for tipo in TIPOS_GRAFICO
    ] + [
        PiezaBanco(
            "g",
            "p",
            "grafico_investigacion",
            "Investigación",
            {
                "tipo_investigacion": tipo,
                "columna_x": "valor",
                "columna_y": "valor",
                "columna_grupo": "grupo",
            },
        )
        for tipo in TIPOS_GRAFICO_INVESTIGACION
    ] + [
        PiezaBanco(
            "p1", "p", "palabras_repetidas", "Palabras", {"columna_texto": "respuesta"}
        ),
        _pieza_roc(),
    ]
    assert len(piezas) == 13 + 7 + 2
    for pieza in piezas:
        proceso = subprocess.run(
            [
                "Rscript",
                "--vanilla",
                "-e",
                'invisible(parse(text = readLines("stdin", warn = FALSE)))',
            ],
            input=codigo_r_generado(pieza).encode("utf-8"),
            capture_output=True,
            timeout=60,
            check=False,
        )
        assert proceso.returncode == 0, (
            pieza.tipo,
            pieza.parametros,
            proceso.stderr.decode("utf-8", "replace"),
        )
