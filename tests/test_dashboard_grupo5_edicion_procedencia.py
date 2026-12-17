"""Grupo 5 F2: edición y procedencia, inspector G5A (0.11.93).

F2-11 blanco/borrar, F2-20 «De dónde sale», T2 Modificar completo
(medida/agregación/formato/comparación/título auto-manual) y T5
pantalla completa. La QA ciega la hace otro; aquí solo dirigidos.
"""

from pathlib import Path

import pytest

from etlmaster import __version__
from etlmaster.dashboard_arranque import (
    calcular_pieza_arranque,
    detalle_registros,
    perfilar_salida,
    titulo_automatico_pieza,
)
from etlmaster.dashboard_geo import emparejar_geo
from etlmaster.dashboard_paneles import validar_definicion

RAIZ = Path(__file__).resolve().parent.parent


def salida_ventas():
    filas = [
        {
            "fecha": f"2025-{i % 12 + 1:02d}-01",
            "importe": 100 + i,
            "provincia": ["Sevilla", "Madrid"][i % 2],
            "unidades": i % 5 + 1,
            "pct_descuento": 10,
        }
        for i in range(48)
    ]
    return {
        "id": "s1",
        "nombre": "Ventas",
        "columnas": [
            {"nombre": n, "tipo": t}
            for n, t in [
                ("fecha", "fecha"), ("importe", "numero"),
                ("provincia", "texto"), ("unidades", "entero"),
                ("pct_descuento", "porcentaje"),
            ]
        ],
        "filas": filas,
        "num_filas": len(filas),
        "completo": True,
        "estado_datos": {"codigo": "actual", "etiqueta": "al día"},
    }


def pieza(rol, tipo="indicador", **receta):
    return {
        "id": "p1", "tipo": tipo, "titulo": "Título viejo",
        "posicion": {"x": 0, "y": 0, "ancho": 4, "alto": 2},
        "opciones": {"arranque": {"rol": rol, "salida_id": "s1", **receta}},
    }


def test_version_grupo5():
    assert __version__ == "0.11.121"


@pytest.mark.parametrize(
    ("agregacion", "esperado", "titulo"),
    [
        ("suma", 5928.0, "¿Cuánto importe en total?"),
        ("media", 123.5, "¿Media de importe?"),
        ("conteo", 48.0, "¿Cuántas filas con importe?"),
        ("maximo", 147.0, "¿Mayor importe?"),
        ("minimo", 100.0, "¿Menor importe?"),
    ],
)
def test_t2_agregaciones_indicador_y_titulo_automatico(agregacion, esperado, titulo):
    salida = salida_ventas()
    perfil = perfilar_salida(salida)
    datos = calcular_pieza_arranque(
        pieza("indicador_medida", medida="importe", agregacion=agregacion),
        salida, perfil, "todo")
    assert datos["valor"] == esperado
    assert datos["extras"]["titulo_automatico"] == titulo
    assert datos["extras"]["titulo_visible"] == titulo


def test_t2_formato_y_comparacion_objetivo_ninguna_periodo():
    salida = salida_ventas()
    perfil = perfilar_salida(salida)
    datos = calcular_pieza_arranque(
        pieza("indicador_medida", medida="importe", formato="moneda",
              comparacion={"modo": "objetivo", "objetivo": 1000}),
        salida, perfil, "todo")
    assert datos["valor_formateado"].endswith("€")
    assert "objetivo" in datos["comparacion"]["etiqueta"]
    assert datos["comparacion"]["valor_anterior"] == 1000

    datos = calcular_pieza_arranque(
        pieza("indicador_medida", medida="importe", formato="numero",
              comparacion={"modo": "ninguna"}),
        salida, perfil, "todo",
        comparacion={"modo": "objetivo", "objetivo": 5})
    assert not datos["valor_formateado"].endswith("€")
    assert datos["comparacion"]["valor_anterior"] is None
    assert "sin comparación" in datos["comparacion"]["etiqueta"]

    # Formato porcentaje sobre una suma de dinero mentiría: cae al
    # de la columna y la procedencia declara el usado.
    datos = calcular_pieza_arranque(
        pieza("indicador_medida", medida="importe", formato="porcentaje"),
        salida, perfil, "todo")
    assert datos["formato"] != "porcentaje"


def test_t2_nota_o_porcentaje_nunca_se_suma():
    salida = salida_ventas()
    perfil = perfilar_salida(salida)
    datos = calcular_pieza_arranque(
        pieza("indicador_medida", medida="pct_descuento", agregacion="suma"),
        salida, perfil, "todo")
    assert datos["valor"] == 10.0
    assert datos["formato"] == "porcentaje"
    assert "no se suma" in datos["extras"]["procedencia"]


def test_t2_titulo_manual_se_respeta_y_automatico_se_actualiza():
    salida = salida_ventas()
    perfil = perfilar_salida(salida)
    manual = pieza("indicador_medida", medida="unidades",
                   agregacion="media", titulo_manual=True)
    datos = calcular_pieza_arranque(manual, salida, perfil, "todo")
    assert "titulo_visible" not in datos["extras"]
    assert titulo_automatico_pieza(manual, perfil) == "¿Media de unidades?"
    auto = pieza("indicador_medida", medida="unidades", agregacion="media")
    datos = calcular_pieza_arranque(auto, salida, perfil, "todo")
    assert datos["extras"]["titulo_visible"] == "¿Media de unidades?"


def test_t2_graficos_agregan_como_manda_la_receta():
    salida = salida_ventas()
    perfil = perfilar_salida(salida)
    desglose = calcular_pieza_arranque(
        pieza("desglose", "grafico", medida="importe",
              columna="provincia", agregacion="media"),
        salida, perfil, "todo")
    valores = {p["x"]: p["y"] for p in desglose["puntos"]}
    assert valores == {"Madrid": 124.0, "Sevilla": 123.0}
    assert desglose["columna_y"] == "Media de importe"

    tendencia = calcular_pieza_arranque(
        pieza("tendencia", "grafico", medida="importe", agregacion="maximo"),
        salida, perfil, "todo")
    assert tendencia["puntos"][0]["y"] == 136.0
    # Cambiar la agregación no devuelve la tendencia cacheada anterior.
    tendencia_suma = calcular_pieza_arranque(
        pieza("tendencia", "grafico", medida="importe", agregacion="suma"),
        salida, perfil, "todo")
    assert tendencia_suma["puntos"][0]["y"] != tendencia["puntos"][0]["y"]


def test_f2_20_procedencia_regenerada_con_receta_y_filtros():
    salida = salida_ventas()
    perfil = perfilar_salida(salida)
    datos = calcular_pieza_arranque(
        pieza("desglose", "grafico", medida="unidades",
              columna="provincia", agregacion="conteo", formato="numero"),
        salida, perfil, "todo",
        filtros_extra=[{"columna": "provincia", "valores": ["Sevilla"]}])
    procedencia = datos["extras"]["procedencia"]
    assert "conteo de filas con valor de «unidades»" in procedencia
    assert "agrupada por «provincia»" in procedencia
    assert "provincia = Sevilla" in procedencia
    assert "Ventas" in procedencia


def test_detalle_detras_de_la_cifra_usa_la_receta():
    salida = salida_ventas()
    perfil = perfilar_salida(salida)
    detalle = detalle_registros(
        pieza("indicador_medida", medida="importe", agregacion="media",
              formato="moneda"),
        salida, perfil, "todo")
    assert detalle["agregacion"] == "media"
    assert detalle["valor_medida"] == 123.5
    assert detalle["formato"] == "moneda"


def test_geo_por_niveles_agrega_como_la_receta():
    geo = emparejar_geo(
        "provincia",
        [("Sevilla", 10.0, 2), ("Cádiz", 40.0, 1), ("Madrid", 20.0, 1)],
        "media")
    assert geo["agregacion"] == "media"
    territorios = {t["nombre"]: t for t in geo["territorios"]}
    assert territorios["Sevilla"]["cuantos"] == 2
    geo_max = emparejar_geo(
        "provincia", [("Sevilla", 10.0, 2), ("Sevilla", 30.0, 1)], "maximo")
    assert geo_max["territorios"][0]["valor"] == 30.0


def definicion_con_receta(receta):
    return {
        "version": 1, "modo_vista": "panel",
        "piezas": [{
            "id": "p1", "tipo": "indicador", "titulo": "Total",
            "posicion": {"x": 0, "y": 0, "ancho": 4, "alto": 2},
            "opciones": {"arranque": receta},
        }],
    }


def test_receta_grupo5_se_guarda_y_la_rota_se_rechaza():
    receta = {
        "rol": "indicador_medida", "salida_id": "s1", "medida": "importe",
        "agregacion": "media", "formato": "moneda",
        "comparacion": {"modo": "objetivo", "objetivo": 100},
        "titulo_manual": True,
    }
    guardada = validar_definicion(definicion_con_receta(receta))
    assert guardada["piezas"][0]["opciones"]["arranque"] == {
        **receta, "comparacion": {"modo": "objetivo", "objetivo": 100.0}}
    # En blanco: definición vacía válida, sin heredar nada.
    blanco = validar_definicion(
        {"version": 1, "modo_vista": "panel", "piezas": [], "filtros": []})
    assert blanco["piezas"] == [] and "arranque" not in blanco
    for rota in (
        {**receta, "agregacion": "mediana"},
        {**receta, "formato": "fecha"},
        {**receta, "comparacion": {"modo": "objetivo"}},
        {**receta, "comparacion": {"modo": "ayer"}},
        {**receta, "titulo_manual": "sí"},
        {**receta, "inventado": 1},
    ):
        with pytest.raises(ValueError):
            validar_definicion(definicion_con_receta(rota))


def test_ui_g5a_inspector_procedencia_blanco_borrar():
    html = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
    js = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(encoding="utf-8")
    # Inspector flotante opaco adaptativo, coherente con C.
    assert 'id="dialogo-modificar-pieza" class="inspector-flotante"' in html
    assert "#dialogo-modificar-pieza.inspector-flotante{position:fixed" in html
    assert "background:var(--superficie)" in html
    for texto in ("Aplicar a la pieza", "Guardar panel", "Deshacer sesión",
                  "Panel en blanco", "Borrar todo…",
                  "Nuevo panel en blanco",
                  "Borrar todo y empezar en blanco"):
        assert texto in html
    for campo in ("modificar-medida", "modificar-agregacion",
                  "modificar-formato", "modificar-comparacion",
                  "modificar-objetivo", "modificar-titulo-automatico",
                  "modificar-pieza-procedencia"):
        assert campo in js or campo in html
    # Procedencia: botón (Enter/Espacio) + flotante, no details en tarjeta.
    assert "data-procedencia" in js
    assert "abrirProcedencia" in js and "cerrarProcedencia" in js
    assert '<details class="procedencia">' not in js
    # Sin autosave en edición y blanco/borrar en sesión.
    assert "crearPanelEnBlanco" in js and "borrarTodoPanel" in js
    assert "delete def.arranque" in js
    # T5: foco de vuelta al salir de pantalla completa.
    assert "tarjetaPantallaCompleta" in js
    assert "fullscreenchange" in js
