"""«Modificar valor» (fase 2): operar con celdas elegidas por clave.

Parámetros exactos: ``columna_clave``, ``operandos`` (lista de
``{"valor_clave", "columna"}``, dos o más, en orden), ``operacion``,
``separador`` (solo unir), ``destino``
(``{"valor_clave", "columna"}`` o solo ``{"valor_clave"}``) y
``columna_destino`` (columna nueva opcional). En el formulario
genérico ``operandos`` y ``destino`` van como texto JSON con el mismo
contenido; la interfaz específica los enviará estructurados.

La garantía central es atómica y por clave estable, nunca por número
de fila: clave ausente o duplicada, tipos incompatibles, división
entre cero, destino duplicado o circular dan un error en llano y no
cambian ni una celda; el mes siguiente, con las filas reordenadas,
los mismos parámetros encuentran las mismas filas.
"""

import copy
import json

import pytest

from etlmaster.nodos import accion_por_id, catalogo_menu, ejecutar_accion
from fabricas import hacer_tabla


def _tabla():
    return hacer_tabla(
        [("codigo", "texto"), ("nombre", "texto"), ("importe", "numero")],
        [
            {"codigo": "A-123", "nombre": "Tornillo", "importe": "80,00"},
            {"codigo": "B-200", "nombre": "Tuerca", "importe": "100,00"},
            {"codigo": "TOTAL", "nombre": "Total", "importe": None},
        ],
    )


def _params(**cambios):
    base = {
        "columna_clave": "codigo",
        "operandos": [
            {"valor_clave": "A-123", "columna": "importe"},
            {"valor_clave": "B-200", "columna": "importe"},
        ],
        "operacion": "sumar",
        "destino": {"valor_clave": "TOTAL", "columna": "importe"},
    }
    return {**copy.deepcopy(base), **cambios}


def _sin_cambiar(tabla, parametros, patron):
    """Ejecuta esperando el error llano atómico y la tabla intacta."""
    antes = tabla.filas
    with pytest.raises(ValueError, match=patron) as error:
        ejecutar_accion("modificar_valor", parametros, [tabla])
    assert "No se ha cambiado nada" in str(error.value)
    assert tabla.filas == antes
    return str(error.value)


def test_sumar_a_celda_destino_por_clave_y_aviso_reconciliado():
    tabla = _tabla()
    r = ejecutar_accion("modificar_valor", _params(), [tabla])
    assert [f["importe"] for f in r.tabla.filas] == ["80,00", "100,00", 180]
    assert r.filas_error == ()
    assert r.descartadas == 0
    aviso = r.avisos[0]
    assert "«A-123»·«importe» = 80 + «B-200»·«importe» = 100" in aviso
    assert "→ 180 en «TOTAL»·«importe»" in aviso
    assert "Entraron 3 filas y salen 3 (3 en la salida correcta y 0 en la de error)" in aviso
    assert "se ha cambiado 1 celda" in aviso
    # La tabla de entrada no se toca: el cambio vive en el resultado.
    assert tabla.filas[2]["importe"] is None


@pytest.mark.parametrize(
    ("operacion", "operandos", "esperado", "tipo"),
    [
        ("restar", ["B-200", "A-123"], 20, "numero"),
        ("multiplicar", ["A-123", "B-200"], 8000, "numero"),
        ("dividir", ["B-200", "A-123"], 1.25, "numero"),
        ("media", ["A-123", "B-200"], 90, "numero"),
        ("minimo", ["A-123", "B-200"], 80, "numero"),
        ("maximo", ["A-123", "B-200"], 100, "numero"),
        ("porcentaje_cambio", ["A-123", "B-200"], 25, "porcentaje"),
    ],
)
def test_operaciones_numericas_a_columna_nueva_en_todas_las_filas(
    operacion, operandos, esperado, tipo
):
    r = ejecutar_accion(
        "modificar_valor",
        _params(
            operacion=operacion,
            operandos=[{"valor_clave": clave, "columna": "importe"} for clave in operandos],
            destino=None,
            columna_destino="resultado",
        ),
        [_tabla()],
    )
    assert [f["resultado"] for f in r.tabla.filas] == [esperado] * 3
    assert r.tabla.columnas[-1].nombre == "resultado"
    assert r.tabla.columnas[-1].tipo == tipo
    assert "columna nueva «resultado» en las 3 filas" in r.avisos[0]
    assert "ninguna celda existente ha cambiado" in r.avisos[0]


def test_tres_valores_en_orden_y_columna_nueva_solo_en_fila_destino():
    tabla = hacer_tabla(
        [("codigo", "texto"), ("unidades", "entero")],
        [
            {"codigo": "A", "unidades": "10"},
            {"codigo": "B", "unidades": "3"},
            {"codigo": "C", "unidades": "2"},
            {"codigo": "TOTAL", "unidades": None},
        ],
    )
    r = ejecutar_accion(
        "modificar_valor",
        {
            "columna_clave": "codigo",
            "operandos": [
                {"valor_clave": "A", "columna": "unidades"},
                {"valor_clave": "B", "columna": "unidades"},
                {"valor_clave": "C", "columna": "unidades"},
            ],
            "operacion": "restar",
            "destino": {"valor_clave": "TOTAL"},
            "columna_destino": "quedan",
        },
        [tabla],
    )
    # Restar va en orden: 10 − 3 − 2 = 5, solo en la fila destino.
    assert [f["quedan"] for f in r.tabla.filas] == [None, None, None, 5]
    assert r.tabla.columnas[-1].tipo == "entero"
    assert "columna nueva «quedan» de la fila «TOTAL», vacía en las demás 3 filas" in r.avisos[0]


def test_mes_siguiente_filas_reordenadas_mismos_parametros():
    # El mes siguiente llegan en otro orden y con otros importes: la
    # clave estable encuentra las mismas filas, no las posiciones.
    mes_siguiente = hacer_tabla(
        [("codigo", "texto"), ("nombre", "texto"), ("importe", "numero")],
        [
            {"codigo": "TOTAL", "nombre": "Total", "importe": None},
            {"codigo": "B-200", "nombre": "Tuerca", "importe": "7,50"},
            {"codigo": "A-123", "nombre": "Tornillo", "importe": "2,50"},
        ],
    )
    r = ejecutar_accion("modificar_valor", _params(), [mes_siguiente])
    assert [f["importe"] for f in r.tabla.filas] == [10, "7,50", "2,50"]


def test_operandos_y_destino_como_texto_json_del_formulario_generico():
    parametros = _params()
    parametros["operandos"] = json.dumps(parametros["operandos"])
    parametros["destino"] = json.dumps(parametros["destino"])
    r = ejecutar_accion("modificar_valor", parametros, [_tabla()])
    assert r.tabla.filas[2]["importe"] == 180
    _sin_cambiar(_tabla(), _params(operandos="esto no es json"), "no se entiende como texto JSON")


def test_fechas_dias_entre_y_sumar_dias():
    tabla = hacer_tabla(
        [
            ("codigo", "texto"),
            ("fecha", "fecha"),
            ("dias", "entero"),
            ("resultado", "entero"),
            ("vencimiento", "fecha"),
        ],
        [
            {
                "codigo": "INICIO",
                "fecha": "2026-02-05",
                "dias": None,
                "resultado": None,
                "vencimiento": None,
            },
            {
                "codigo": "FIN",
                "fecha": "2026-03-07",
                "dias": None,
                "resultado": None,
                "vencimiento": None,
            },
            {
                "codigo": "PLAZO",
                "fecha": None,
                "dias": "30",
                "resultado": None,
                "vencimiento": None,
            },
        ],
    )
    base = {"columna_clave": "codigo"}
    r = ejecutar_accion(
        "modificar_valor",
        {
            **base,
            "operandos": [
                {"valor_clave": "INICIO", "columna": "fecha"},
                {"valor_clave": "FIN", "columna": "fecha"},
            ],
            "operacion": "dias_entre",
            "destino": {"valor_clave": "FIN", "columna": "resultado"},
        },
        [tabla],
    )
    assert r.tabla.filas[1]["resultado"] == 30
    assert "días entre dos fechas" in r.avisos[0]
    # Al revés, el signo dice la dirección: segunda menos primera.
    r = ejecutar_accion(
        "modificar_valor",
        {
            **base,
            "operandos": [
                {"valor_clave": "FIN", "columna": "fecha"},
                {"valor_clave": "INICIO", "columna": "fecha"},
            ],
            "operacion": "dias_entre",
            "destino": {"valor_clave": "FIN", "columna": "resultado"},
        },
        [tabla],
    )
    assert r.tabla.filas[1]["resultado"] == -30
    # Sumar días: primero la fecha, segundo el número de días.
    r = ejecutar_accion(
        "modificar_valor",
        {
            **base,
            "operandos": [
                {"valor_clave": "INICIO", "columna": "fecha"},
                {"valor_clave": "PLAZO", "columna": "dias"},
            ],
            "operacion": "sumar_dias",
            "destino": {"valor_clave": "INICIO", "columna": "vencimiento"},
        },
        [tabla],
    )
    assert r.tabla.filas[0]["vencimiento"] == "2026-03-07"


def test_sumar_dias_conserva_la_hora_en_fecha_hora():
    tabla = hacer_tabla(
        [("codigo", "texto"), ("momento", "fecha_hora"), ("dias", "numero")],
        [
            {"codigo": "A", "momento": "2026-02-05T09:30:00", "dias": None},
            {"codigo": "B", "momento": None, "dias": "2"},
            {"codigo": "C", "momento": None, "dias": None},
        ],
    )
    r = ejecutar_accion(
        "modificar_valor",
        {
            "columna_clave": "codigo",
            "operandos": [
                {"valor_clave": "A", "columna": "momento"},
                {"valor_clave": "B", "columna": "dias"},
            ],
            "operacion": "sumar_dias",
            "destino": {"valor_clave": "C", "columna": "momento"},
        },
        [tabla],
    )
    assert r.tabla.filas[2]["momento"] == "2026-02-07T09:30:00"


def test_texto_unir_con_separador_y_sin_separador():
    r = ejecutar_accion(
        "modificar_valor",
        _params(
            operacion="unir",
            separador=" + ",
            operandos=[
                {"valor_clave": "A-123", "columna": "nombre"},
                {"valor_clave": "B-200", "columna": "nombre"},
            ],
            destino={"valor_clave": "TOTAL", "columna": "nombre"},
        ),
        [_tabla()],
    )
    assert r.tabla.filas[2]["nombre"] == "Tornillo + Tuerca"
    assert "«A-123»·«nombre» = Tornillo" in r.avisos[0]
    r = ejecutar_accion(
        "modificar_valor",
        _params(
            operacion="unir",
            separador="",
            operandos=[
                {"valor_clave": "A-123", "columna": "codigo"},
                {"valor_clave": "B-200", "columna": "nombre"},
            ],
            destino=None,
            columna_destino="etiqueta",
        ),
        [_tabla()],
    )
    assert r.tabla.filas[0]["etiqueta"] == "A-123Tuerca"
    assert r.tabla.columnas[-1].tipo == "texto"


@pytest.mark.parametrize(("operacion", "esperado"), [("y", False), ("o", True)])
def test_booleanos_y_o(operacion, esperado):
    tabla = hacer_tabla(
        [("codigo", "texto"), ("activo", "si_no")],
        [
            {"codigo": "A", "activo": "sí"},
            {"codigo": "B", "activo": "no"},
            {"codigo": "C", "activo": None},
        ],
    )
    r = ejecutar_accion(
        "modificar_valor",
        {
            "columna_clave": "codigo",
            "operandos": [
                {"valor_clave": "A", "columna": "activo"},
                {"valor_clave": "B", "columna": "activo"},
            ],
            "operacion": operacion,
            "destino": {"valor_clave": "C", "columna": "activo"},
        },
        [tabla],
    )
    assert r.tabla.filas[2]["activo"] is esperado
    assert "«A»·«activo» = sí" in r.avisos[0]


def test_clave_ausente_o_duplicada_es_atomico():
    mensaje = _sin_cambiar(
        _tabla(),
        _params(
            operandos=[
                {"valor_clave": "A-123", "columna": "importe"},
                {"valor_clave": "Z-999", "columna": "importe"},
            ]
        ),
        "ha encontrado 0 filas",
    )
    assert "«codigo» es «Z-999»" in mensaje
    duplicada = hacer_tabla(
        [("codigo", "texto"), ("importe", "numero")],
        [
            {"codigo": "A-123", "importe": "80"},
            {"codigo": "A-123", "importe": "81"},
            {"codigo": "B-200", "importe": "100"},
            {"codigo": "TOTAL", "importe": None},
        ],
    )
    _sin_cambiar(duplicada, _params(), "ha encontrado 2 filas")


def test_destino_ausente_duplicado_o_ambiguo_es_atomico():
    _sin_cambiar(
        _tabla(),
        _params(destino={"valor_clave": "NO-ESTA", "columna": "importe"}),
        "la celda destino ha encontrado 0 filas",
    )
    duplicada = hacer_tabla(
        [("codigo", "texto"), ("importe", "numero")],
        [
            {"codigo": "A-123", "importe": "80"},
            {"codigo": "B-200", "importe": "100"},
            {"codigo": "TOTAL", "importe": None},
            {"codigo": "TOTAL", "importe": None},
        ],
    )
    _sin_cambiar(duplicada, _params(), "la celda destino ha encontrado 2 filas")
    # Columna nueva con un nombre que ya existe: destino duplicado.
    _sin_cambiar(
        _tabla(),
        _params(destino=None, columna_destino="importe"),
        "Ya hay una columna llamada «importe»",
    )
    # Dos destinos a la vez, o ninguno: se dice y no se toca nada.
    _sin_cambiar(_tabla(), _params(columna_destino="resultado"), "dos destinos a la vez")
    _sin_cambiar(_tabla(), _params(destino=None), "elige dónde va el resultado")
    _sin_cambiar(
        _tabla(),
        _params(destino={"valor_clave": "TOTAL"}),
        "pero no qué columna",
    )


def test_destino_circular_o_columna_clave_es_atomico():
    _sin_cambiar(
        _tabla(),
        _params(destino={"valor_clave": "A-123", "columna": "importe"}),
        "es la misma celda que el valor elegido 1",
    )
    _sin_cambiar(
        _tabla(),
        _params(
            operacion="unir",
            operandos=[
                {"valor_clave": "A-123", "columna": "nombre"},
                {"valor_clave": "B-200", "columna": "nombre"},
            ],
            destino={"valor_clave": "TOTAL", "columna": "codigo"},
        ),
        "no puede ser la propia columna clave",
    )


def test_tipos_incompatibles_con_la_operacion_es_atomico():
    # Sumar textos: el tipo conectado manda, aunque parezcan números.
    _sin_cambiar(
        _tabla(),
        _params(
            operandos=[
                {"valor_clave": "A-123", "columna": "nombre"},
                {"valor_clave": "B-200", "columna": "importe"},
            ]
        ),
        "es para números",
    )
    _sin_cambiar(_tabla(), _params(operacion="unir"), "es para textos")
    _sin_cambiar(_tabla(), _params(operacion="y"), "es para valores de sí o no")
    _sin_cambiar(_tabla(), _params(operacion="dias_entre"), "es para fechas")
    # Sumar días al revés (número primero, fecha después) tampoco vale.
    tabla = hacer_tabla(
        [("codigo", "texto"), ("fecha", "fecha"), ("dias", "entero")],
        [
            {"codigo": "A", "fecha": "2026-02-05", "dias": None},
            {"codigo": "B", "fecha": None, "dias": "30"},
            {"codigo": "C", "fecha": None, "dias": None},
        ],
    )
    _sin_cambiar(
        tabla,
        {
            "columna_clave": "codigo",
            "operandos": [
                {"valor_clave": "B", "columna": "dias"},
                {"valor_clave": "A", "columna": "fecha"},
            ],
            "operacion": "sumar_dias",
            "destino": {"valor_clave": "C", "columna": "fecha"},
        },
        "el primer valor sea una fecha",
    )
    # Días con decimales no se redondean en silencio.
    tabla_dias = hacer_tabla(
        [("codigo", "texto"), ("fecha", "fecha"), ("dias", "numero")],
        [
            {"codigo": "A", "fecha": "2026-02-05", "dias": None},
            {"codigo": "B", "fecha": None, "dias": "1,5"},
            {"codigo": "C", "fecha": None, "dias": None},
        ],
    )
    _sin_cambiar(
        tabla_dias,
        {
            "columna_clave": "codigo",
            "operandos": [
                {"valor_clave": "A", "columna": "fecha"},
                {"valor_clave": "B", "columna": "dias"},
            ],
            "operacion": "sumar_dias",
            "destino": {"valor_clave": "C", "columna": "fecha"},
        },
        "deben ser un número entero",
    )
    # Porcentaje de cambio y días entre necesitan exactamente dos.
    _sin_cambiar(
        _tabla(),
        _params(
            operacion="porcentaje_cambio",
            operandos=[
                {"valor_clave": "A-123", "columna": "importe"},
                {"valor_clave": "B-200", "columna": "importe"},
                {"valor_clave": "B-200", "columna": "importe"},
            ],
        ),
        "necesita exactamente dos valores y has elegido 3",
    )


def test_resultado_que_no_cabe_en_el_destino_es_atomico():
    # Un número no se vuelve texto en silencio al rellenar la celda.
    _sin_cambiar(
        _tabla(),
        _params(destino={"valor_clave": "TOTAL", "columna": "nombre"}),
        "no cabe en la columna destino «nombre»",
    )
    # Un resultado con decimales no cabe en una columna sin decimales.
    tabla = hacer_tabla(
        [("codigo", "texto"), ("importe", "numero"), ("unidades", "entero")],
        [
            {"codigo": "A", "importe": "5", "unidades": None},
            {"codigo": "B", "importe": "2", "unidades": None},
            {"codigo": "C", "importe": None, "unidades": None},
        ],
    )
    _sin_cambiar(
        tabla,
        {
            "columna_clave": "codigo",
            "operandos": [
                {"valor_clave": "A", "columna": "importe"},
                {"valor_clave": "B", "columna": "importe"},
            ],
            "operacion": "dividir",
            "destino": {"valor_clave": "C", "columna": "unidades"},
        },
        "no cabe en la columna destino «unidades»",
    )


def test_division_entre_cero_y_porcentaje_desde_cero_es_atomico():
    tabla = hacer_tabla(
        [("codigo", "texto"), ("importe", "numero")],
        [
            {"codigo": "A", "importe": "0"},
            {"codigo": "B", "importe": "100"},
            {"codigo": "TOTAL", "importe": None},
        ],
    )
    base = {
        "columna_clave": "codigo",
        "destino": {"valor_clave": "TOTAL", "columna": "importe"},
    }
    _sin_cambiar(
        tabla,
        {
            **base,
            "operandos": [
                {"valor_clave": "B", "columna": "importe"},
                {"valor_clave": "A", "columna": "importe"},
            ],
            "operacion": "dividir",
        },
        "no se puede dividir entre cero",
    )
    _sin_cambiar(
        tabla,
        {
            **base,
            "operandos": [
                {"valor_clave": "A", "columna": "importe"},
                {"valor_clave": "B", "columna": "importe"},
            ],
            "operacion": "porcentaje_cambio",
        },
        "porcentaje de cambio desde cero",
    )


def test_valor_vacio_que_no_encaja_o_parametros_incompletos_es_atomico():
    _sin_cambiar(
        _tabla(),
        _params(
            operandos=[
                {"valor_clave": "A-123", "columna": "importe"},
                {"valor_clave": "TOTAL", "columna": "importe"},
            ]
        ),
        "está vacío",
    )
    mala = hacer_tabla(
        [("codigo", "texto"), ("importe", "numero")],
        [
            {"codigo": "A-123", "importe": "caro"},
            {"codigo": "B-200", "importe": "100"},
            {"codigo": "TOTAL", "importe": None},
        ],
    )
    _sin_cambiar(mala, _params(), "vale «caro» y no encaja")
    _sin_cambiar(
        _tabla(),
        _params(operandos=[{"valor_clave": "A-123", "columna": "importe"}]),
        "elige al menos dos valores",
    )
    _sin_cambiar(
        _tabla(),
        _params(
            operandos=[
                {"valor_clave": "", "columna": "importe"},
                {"valor_clave": "B-200", "columna": "importe"},
            ]
        ),
        "clave vacía no identifica",
    )
    _sin_cambiar(_tabla(), _params(operacion="raiz_cuadrada"), "elige una operación")
    _sin_cambiar(_tabla(), _params(columna_clave="referencia"), "no existe en la tabla")
    _sin_cambiar(
        _tabla(),
        _params(
            operandos=[
                {"valor_clave": "A-123", "columna": "peso"},
                {"valor_clave": "B-200", "columna": "importe"},
            ]
        ),
        "no existe en la tabla",
    )


def test_fila_ajena_con_error_se_aparta_y_las_cuentas_cuadran():
    tabla = hacer_tabla(
        [("codigo", "texto"), ("importe", "numero")],
        [
            {"codigo": "A-123", "importe": "80"},
            {"codigo": "B-200", "importe": "100"},
            {"codigo": "TOTAL", "importe": None},
            {"codigo": "MAL", "importe": "caro"},
        ],
    )
    r = ejecutar_accion("modificar_valor", _params(), [tabla])
    assert [f["codigo"] for f in r.tabla.filas] == ["A-123", "B-200", "TOTAL"]
    assert r.tabla.filas[2]["importe"] == 180
    assert len(r.filas_error) == 1
    assert r.descartadas == 0
    assert "Entraron 4 filas y salen 4 (3 en la salida correcta y 1 en la de error)" in r.avisos[0]


def test_catalogo_nombre_grupo_parametros_y_sinonimos():
    accion = accion_por_id("modificar_valor")
    assert accion["nombre"] == "Modificar valor"
    assert accion["grupo"] == "Operaciones"
    assert accion["subgrupo"] == "Crear columnas"
    assert accion["num_entradas"] == 1
    assert "modificar valor" in accion["sinonimos"]
    assert "sumar dos celdas" in accion["sinonimos"]
    parametros = {p["clave"]: p for p in accion["parametros"]}
    assert list(parametros) == [
        "columna_clave",
        "operandos",
        "operacion",
        "separador",
        "destino",
        "columna_destino",
    ]
    # Solo tipos de parámetro que el formulario genérico ya sabe
    # pintar; operandos y destino van como texto JSON en ese
    # formulario y estructurados desde la interfaz específica.
    assert {p["tipo"] for p in parametros.values()} <= {"texto", "seleccion", "columna", "columnas"}
    assert parametros["columna_clave"]["tipo"] == "columna"
    assert parametros["operandos"]["tipo"] == "texto"
    assert "JSON" in parametros["operandos"]["ayuda"]
    assert parametros["destino"]["tipo"] == "texto"
    assert "JSON" in parametros["destino"]["ayuda"]
    assert [o["valor"] for o in parametros["operacion"]["opciones"]] == [
        "sumar",
        "restar",
        "multiplicar",
        "dividir",
        "porcentaje_cambio",
        "media",
        "minimo",
        "maximo",
        "dias_entre",
        "sumar_dias",
        "unir",
        "y",
        "o",
    ]
    menu = catalogo_menu()
    assert [len(g["acciones"]) for g in menu] == [15, 9, 34]
    operaciones = [a["id"] for a in menu[2]["acciones"]]
    assert operaciones.index("modificar_valor") == operaciones.index("calcular_fechas") + 1


def test_compatibilidad_con_las_acciones_existentes():
    # «Cambiar valores» sigue siendo la de corregir celdas a mano y
    # ejecuta igual; «Modificar valor» no la sustituye ni la renombra.
    antigua = accion_por_id("modificar_unico_valor")
    assert antigua["nombre"] == "Cambiar valores"
    r = ejecutar_accion(
        "modificar_unico_valor",
        {
            "columna": "importe",
            "columna_referencia": "codigo",
            "valor_referencia": "A-123",
            "valor_nuevo": "45,99",
        },
        [_tabla()],
    )
    assert r.tabla.filas[0]["importe"] == 45.99
