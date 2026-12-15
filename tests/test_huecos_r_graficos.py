"""Huecos R, gráficos: tarta/rosquilla, pirámide, área, embudo,
cascada, mapa de calor, horizontales, apiladas/agrupadas y violín.

Cada tipo calcula en vivo sin R, con su tabla exacta detrás y las
cuentas reconciliadas (entraron = usadas + ausentes). Los valores
esperados están calculados a mano en cada test.
"""

import pytest

from etlmaster.banco import (
    TIPOS_GRAFICO,
    TIPOS_GRAFICO_INVESTIGACION,
    ErrorPiezaBanco,
    buscar_piezas_banco,
    codigo_r_generado,
    configuracion_faltante,
    ejecutar_pieza,
)
from etlmaster.dominio import CableBanco, PiezaBanco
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


def _grafico(tipo: str, tabla: Tabla, **extra) -> dict:
    parametros = {"tipo_grafico": tipo, "columna_x": "cat", "columna_y": "valor"}
    parametros.update(extra)
    pieza = PiezaBanco("g", "p", "grafico", "Gráfico", parametros)
    return ejecutar_pieza(pieza, _entrada(tabla))


TABLA_CAT = Tabla(
    (Columna("cat", "texto"), Columna("valor", "numero")),
    [
        {"cat": "A", "valor": 30},
        {"cat": "B", "valor": 10},
        {"cat": "A", "valor": 10},
        {"cat": "", "valor": 5},
        {"cat": "C", "valor": None},
    ],
)


def test_tarta_porcentajes_y_angulos_a_mano():
    # A suma 30+10=40, B 10; total 50 -> 80 %/20 %, 288°/72°.
    resultado = _grafico("tarta", TABLA_CAT)
    filas = resultado["tabla"]["filas"]
    assert filas[0] == {
        "cat": "A",
        "valor": 40,
        "porcentaje": 80,
        "ángulo (grados)": 288,
    }
    assert filas[1]["porcentaje"] == 20
    assert filas[1]["ángulo (grados)"] == 72
    assert sum(f["porcentaje"] for f in filas) == 100
    grafico = resultado["grafico"]
    assert grafico["tipo"] == "tarta"
    assert grafico["total"] == 50
    assert grafico["puntos"][0]["etiqueta"] == "A · 80 %"
    assert grafico["puntos"][1]["angulo_hasta"] == 360
    # Cuentas: 5 entran, 3 usadas, 2 ausentes (una sin categoría y
    # una sin valor), declaradas en el aviso.
    assert resultado["filas_entrada"] == 5
    assert resultado["filas_usadas"] == 3
    assert resultado["ausentes"] == 2
    assert any("quedan fuera por valor vacío" in a for a in resultado["avisos"])


def test_rosquilla_y_otras_bajo_porcentaje():
    tabla = Tabla(
        (Columna("cat", "texto"), Columna("valor", "numero")),
        [
            {"cat": "A", "valor": 90},
            {"cat": "B", "valor": 6},
            {"cat": "C", "valor": 4},
        ],
    )
    # Corte 5 %: C (4 %) se junta en «Otras»; B (6 %) se queda.
    resultado = _grafico("rosquilla", tabla, umbral_otras_pct="5")
    filas = resultado["tabla"]["filas"]
    assert [f["cat"] for f in filas] == ["A", "B", "Otras"]
    assert filas[2]["valor"] == 4
    assert filas[2]["porcentaje"] == 4
    assert resultado["grafico"]["hueco_central"] == 0.55
    assert any("«Otras» junta 1 categoría" in a for a in resultado["avisos"])


def test_tarta_negativos_y_suma_cero_error_en_llano():
    negativa = Tabla(
        (Columna("cat", "texto"), Columna("valor", "numero")),
        [{"cat": "A", "valor": 10}, {"cat": "B", "valor": -3}],
    )
    with pytest.raises(ErrorPiezaBanco, match="no admite valores negativos"):
        _grafico("tarta", negativa)
    cero = Tabla(
        (Columna("cat", "texto"), Columna("valor", "numero")),
        [{"cat": "A", "valor": 0}, {"cat": "B", "valor": 0}],
    )
    with pytest.raises(ErrorPiezaBanco, match="suma cero"):
        _grafico("rosquilla", cero)


def test_tarta_muchas_porciones_avisa_barras():
    tabla = Tabla(
        (Columna("cat", "texto"), Columna("valor", "numero")),
        [{"cat": f"C{i}", "valor": 10} for i in range(10)],
    )
    resultado = _grafico("tarta", tabla)
    assert any("se leen mal" in a and "barras" in a for a in resultado["avisos"])


TABLA_PIRAMIDE = Tabla(
    (
        Columna("tramo", "texto"),
        Columna("sexo", "texto"),
        Columna("personas", "numero"),
    ),
    [
        {"tramo": "0-17", "sexo": "Hombres", "personas": 10},
        {"tramo": "0-17", "sexo": "Mujeres", "personas": 12},
        {"tramo": "18-64", "sexo": "Hombres", "personas": 20},
        {"tramo": "18-64", "sexo": "Mujeres", "personas": 18},
        {"tramo": "65+", "sexo": "Hombres", "personas": 5},
        # Falta 65+ Mujeres: sale a cero declarado, no inventado.
    ],
)


def test_piramide_a_mano():
    pieza = PiezaBanco(
        "g",
        "p",
        "grafico",
        "Pirámide",
        {
            "tipo_grafico": "piramide",
            "columna_x": "tramo",
            "columna_y": "personas",
            "columna_grupo": "sexo",
        },
    )
    resultado = ejecutar_pieza(pieza, _entrada(TABLA_PIRAMIDE))
    grafico = resultado["grafico"]
    assert grafico["grupos"] == ["Hombres", "Mujeres"]
    assert grafico["tramos"] == ["0-17", "18-64", "65+"]
    # Primer grupo a la izquierda: y negativo solo para dibujar.
    assert grafico["puntos"][0] == {
        "x": "0-17",
        "y": -10,
        "grupo": "Hombres",
        "valor": 10,
        "porcentaje": pytest.approx(100 * 10 / 65),
    }
    assert grafico["puntos"][1]["y"] == 12
    filas = resultado["tabla"]["filas"]
    assert len(filas) == 6  # 3 tramos x 2 grupos, con el cero
    assert filas[-1]["personas"] == 0
    assert sum(f["personas"] for f in filas) == 65
    assert any("salen a cero" in a for a in resultado["avisos"])


def test_piramide_porcentaje_y_tres_grupos_error():
    pieza = PiezaBanco(
        "g",
        "p",
        "grafico",
        "Pirámide",
        {
            "tipo_grafico": "piramide",
            "columna_x": "tramo",
            "columna_y": "personas",
            "columna_grupo": "sexo",
            "piramide_en": "porcentaje",
        },
    )
    resultado = ejecutar_pieza(pieza, _entrada(TABLA_PIRAMIDE))
    assert resultado["grafico"]["en"] == "porcentaje"
    assert resultado["grafico"]["puntos"][0]["y"] == pytest.approx(-100 * 10 / 65)

    tres = Tabla(
        TABLA_PIRAMIDE.columnas,
        list(TABLA_PIRAMIDE.filas) + [{"tramo": "0-17", "sexo": "Otro", "personas": 1}],
    )
    with pytest.raises(ErrorPiezaBanco, match="exactamente dos grupos"):
        ejecutar_pieza(pieza, _entrada(tres))


TABLA_PASOS = Tabla(
    (Columna("cat", "texto"), Columna("valor", "numero")),
    [
        {"cat": "Visitas", "valor": 100},
        {"cat": "Registro", "valor": 60},
        {"cat": "Compra", "valor": 30},
    ],
)


def test_embudo_conversion_a_mano():
    resultado = _grafico("embudo", TABLA_PASOS)
    filas = resultado["tabla"]["filas"]
    assert [f["porcentaje del primer paso"] for f in filas] == [100, 60, 30]
    assert filas[0]["conversión desde el paso anterior (%)"] is None
    assert filas[1]["conversión desde el paso anterior (%)"] == 60
    assert filas[2]["conversión desde el paso anterior (%)"] == 50


def test_embudo_negativo_error_y_crecimiento_avisa():
    negativa = Tabla(
        TABLA_PASOS.columnas,
        [{"cat": "A", "valor": 10}, {"cat": "B", "valor": -1}],
    )
    with pytest.raises(ErrorPiezaBanco, match="embudo no admite"):
        _grafico("embudo", negativa)
    crece = Tabla(
        TABLA_PASOS.columnas,
        [{"cat": "A", "valor": 10}, {"cat": "B", "valor": 20}],
    )
    resultado = _grafico("embudo", crece)
    assert any("algún paso tiene más" in a for a in resultado["avisos"])


def test_cascada_acumulado_a_mano():
    tabla = Tabla(
        TABLA_PASOS.columnas,
        [
            {"cat": "Inicio", "valor": 100},
            {"cat": "Gastos", "valor": -30},
            {"cat": "Ventas", "valor": 20},
        ],
    )
    resultado = _grafico("cascada", tabla)
    filas = resultado["tabla"]["filas"]
    assert [(f["desde"], f["acumulado"]) for f in filas] == [
        (0, 100),
        (100, 70),
        (70, 90),
    ]
    assert resultado["grafico"]["puntos"][1]["desde"] == 100
    assert resultado["grafico"]["puntos"][1]["hasta"] == 70


def test_area_y_horizontales_orden_de_llegada():
    area = _grafico("area", TABLA_PASOS)
    assert area["grafico"]["relleno"] is True
    assert [p["x"] for p in area["grafico"]["puntos"]] == [
        "Visitas",
        "Registro",
        "Compra",
    ]
    horizontales = _grafico("barras_horizontales", TABLA_PASOS)
    assert horizontales["grafico"]["orientacion"] == "horizontal"
    assert horizontales["tabla"]["filas"][0] == {"cat": "Visitas", "valor": 100}


TABLA_CRUCE = Tabla(
    (
        Columna("cat", "texto"),
        Columna("grupo", "texto"),
        Columna("valor", "numero"),
    ),
    [
        {"cat": "Enero", "grupo": "Tienda", "valor": 10},
        {"cat": "Enero", "grupo": "Online", "valor": 5},
        {"cat": "Febrero", "grupo": "Tienda", "valor": 20},
        # Falta Febrero x Online.
    ],
)


def _cruce(tipo: str) -> dict:
    pieza = PiezaBanco(
        "g",
        "p",
        "grafico",
        "Cruce",
        {
            "tipo_grafico": tipo,
            "columna_x": "cat",
            "columna_y": "valor",
            "columna_grupo": "grupo",
        },
    )
    return ejecutar_pieza(pieza, _entrada(TABLA_CRUCE))


def test_apiladas_total_categoria_y_agrupadas_series():
    apiladas = _cruce("barras_apiladas")
    assert apiladas["grafico"]["series"] == ["Tienda", "Online"]
    filas = apiladas["tabla"]["filas"]
    assert filas[0]["total de la categoría"] == 15
    assert filas[-1]["valor"] == 0  # Febrero x Online, cero declarado
    assert sum(p["y"] for p in apiladas["grafico"]["puntos"]) == 35

    agrupadas = _cruce("barras_agrupadas")
    assert agrupadas["grafico"]["categorias"] == ["Enero", "Febrero"]
    assert {p["serie"] for p in agrupadas["grafico"]["puntos"]} == {
        "Tienda",
        "Online",
    }


def test_mapa_calor_intensidad_y_celda_vacia_no_cero():
    resultado = _cruce("mapa_calor")
    grafico = resultado["grafico"]
    assert grafico["minimo"] == 5
    assert grafico["maximo"] == 20
    celdas = {(c["x"], c["y"]): c for c in grafico["celdas"]}
    assert celdas[("Enero", "Online")]["intensidad"] == 0
    assert celdas[("Febrero", "Tienda")]["intensidad"] == 1
    assert ("Febrero", "Online") not in celdas
    fila_vacia = resultado["tabla"]["filas"][-1]
    assert fila_vacia["valor"] is None
    assert any("salen vacías" in a for a in resultado["avisos"])


def test_tipo_desconocido_no_se_dibuja_como_dispersion():
    pieza = PiezaBanco(
        "g",
        "p",
        "grafico",
        "Raro",
        {"tipo_grafico": "sankey", "columna_x": "cat", "columna_y": "valor"},
    )
    cables = [CableBanco("k", "p", "e", "g")]
    assert "Elige el tipo de gráfico" in (configuracion_faltante(pieza, cables) or "")
    with pytest.raises(ErrorPiezaBanco, match="no existe"):
        ejecutar_pieza(pieza, _entrada(TABLA_PASOS))


def test_configuracion_pide_grupo_en_tipos_con_grupo():
    pieza = PiezaBanco(
        "g",
        "p",
        "grafico",
        "Pirámide",
        {"tipo_grafico": "piramide", "columna_x": "cat", "columna_y": "valor"},
    )
    cables = [CableBanco("k", "p", "e", "g")]
    assert "columna que separa los grupos" in (configuracion_faltante(pieza, cables) or "")


TABLA_VIOLIN = Tabla(
    (Columna("grupo", "texto"), Columna("valor", "numero")),
    [{"grupo": "A", "valor": v} for v in range(1, 10)]
    + [{"grupo": "B", "valor": 5}, {"grupo": "B", "valor": 5}]
    + [{"grupo": "A", "valor": None}],
)


def _violin(**extra) -> dict:
    parametros = {
        "tipo_investigacion": "violin",
        "columna_grupo": "grupo",
        "columna_y": "valor",
    }
    parametros.update(extra)
    pieza = PiezaBanco("g", "p", "grafico_investigacion", "Violín", parametros)
    return ejecutar_pieza(pieza, _entrada(TABLA_VIOLIN))


def test_violin_cuartiles_a_mano_y_grupo_constante_sin_inventar():
    # A = 1..9: cuartil 1 = 3, mediana = 5, cuartil 3 = 7 (tipo 7).
    resultado = _violin()
    filas = {f["grupo"]: f for f in resultado["tabla"]["filas"]}
    assert filas["A"]["cuartil 1"] == 3
    assert filas["A"]["mediana"] == 5
    assert filas["A"]["cuartil 3"] == 7
    assert filas["A"]["filas usadas"] == 9
    assert filas["A"]["ausentes"] == 1
    violines = resultado["grafico"]["violines"]
    assert [v["grupo"] for v in violines] == ["A"]  # B constante: sin violín
    assert len(violines[0]["curva"]) == 64
    assert max(p["semiancho"] for p in violines[0]["curva"]) == pytest.approx(1)
    assert resultado["grafico"]["puntos"] == [{"x": "A", "y": 5}]
    assert any("sin violín inventado" in a for a in resultado["avisos"])
    assert any("solo tiene 9 filas" in a for a in resultado["avisos"])
    assert resultado["filas_usadas"] == 11
    assert resultado["ausentes"] == 1


def test_violin_ancho_proporcional_n():
    tabla = Tabla(
        (Columna("grupo", "texto"), Columna("valor", "numero")),
        [{"grupo": "A", "valor": v} for v in range(1, 21)]
        + [{"grupo": "B", "valor": v} for v in range(1, 11)],
    )
    parametros = {
        "tipo_investigacion": "violin",
        "columna_grupo": "grupo",
        "columna_y": "valor",
        "ancho_violin": "proporcional_n",
    }
    pieza = PiezaBanco("g", "p", "grafico_investigacion", "Violín", parametros)
    resultado = ejecutar_pieza(pieza, _entrada(tabla))
    violines = {v["grupo"]: v for v in resultado["grafico"]["violines"]}
    tope_a = max(p["semiancho"] for p in violines["A"]["curva"])
    tope_b = max(p["semiancho"] for p in violines["B"]["curva"])
    assert tope_a == pytest.approx(1)
    assert tope_b == pytest.approx(0.5)  # 10 filas frente a 20


def test_codigo_r_graficos_nuevos_r_base():
    esperado = {
        "tarta": "pie(porciones",
        "rosquilla": "pie(porciones",
        "piramide": "rect(-izquierda",
        "area": "polygon(c(seq_along(valor)",
        "embudo": "porcentaje <- 100 * valor / valor[1]",
        "cascada": "acumulado <- cumsum(valor)",
        "mapa_calor": "image(x = seq_along(categorias)",
        "barras_horizontales": "horiz = TRUE",
        "barras_apiladas": "beside = FALSE",
        "barras_agrupadas": "beside = TRUE",
    }
    for tipo, trozo in esperado.items():
        parametros = {
            "tipo_grafico": tipo,
            "columna_x": "cat",
            "columna_y": "valor",
            "columna_grupo": "grupo",
        }
        pieza = PiezaBanco("g", "p", "grafico", "Gráfico", parametros)
        codigo = codigo_r_generado(pieza)
        assert trozo in codigo, tipo
        assert "library(" not in codigo, tipo
    pieza = PiezaBanco(
        "g",
        "p",
        "grafico_investigacion",
        "Violín",
        {
            "tipo_investigacion": "violin",
            "columna_grupo": "grupo",
            "columna_y": "valor",
        },
    )
    codigo = codigo_r_generado(pieza)
    assert "density(valores, n = 64)" in codigo
    assert "polygon(c(i - semiancho" in codigo
    assert "library(" not in codigo


def test_tipos_en_catalogo_y_buscador_palabra_completa():
    assert set(TIPOS_GRAFICO) >= {
        "tarta",
        "rosquilla",
        "piramide",
        "area",
        "embudo",
        "cascada",
        "mapa_calor",
        "barras_horizontales",
        "barras_apiladas",
        "barras_agrupadas",
    }
    assert "violin" in TIPOS_GRAFICO_INVESTIGACION
    for consulta in ("tarta", "rosquilla", "piramide", "embudo", "cascada"):
        assert [p["id"] for p in buscar_piezas_banco(consulta)] == ["grafico"]
    assert [p["id"] for p in buscar_piezas_banco("violín")] == ["grafico_investigacion"]
    assert [p["id"] for p in buscar_piezas_banco("mapa de calor")] == ["grafico"]
    # Palabra completa: «area» no casa con «pareadas».
    assert "variante_pareadas" not in [p["id"] for p in buscar_piezas_banco("area")]


def test_interfaz_graficos_nuevos_sin_cortes():
    """Capturas de la app real: leyenda, eje del violín y ROC.

    La leyenda de apiladas cortaba la última serie, el eje Y del
    violín salía recortado por la izquierda, «umbral» se pisaba con
    el AUC y la tabla exacta enseñaba 15.9090909091 con punto.
    """
    from pathlib import Path

    html = (
        Path(__file__).resolve().parents[1] / "src/etlmaster/interfaz.html"
    ).read_text(encoding="utf-8")
    assert "Math.min(series.length, 3) * 138 + 46" in html
    assert 'const margen = tipo === "violin" ? 56 : 34;' in html
    assert "yu < techo + 26 ? yu + 20 : yu - 8" in html
    assert 'valor.toLocaleString("es-ES", { maximumFractionDigits: 4 })' in html
