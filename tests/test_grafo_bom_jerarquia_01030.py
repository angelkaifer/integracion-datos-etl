"""Grafo/BOM/jerarquía, opción B (0.10.30): tres pasos, un motor.

«Coste de una receta o producto», «Qué necesito fabricar o comprar»
y «Organigrama y categorías» sobre el motor común de
``jerarquias.py``: rombo contado por uso, ciclos con el camino en
llano, huérfanos marcados, cantidades y unidades validadas, precio
comprado frente a calculado sin doble conteo, merma declarada y
neto contra almacén en cada nivel. Trazabilidad de lote fuera: solo
con demanda real. Cifras exactas de la propuesta G2.
"""

import pytest

from etlmaster.nodos import accion_por_id, catalogo_menu, ejecutar_accion
from fabricas import hacer_tabla

PARAMS_REL = {
    "columna_padre": "padre",
    "columna_hijo": "hijo",
    "columna_cantidad": "cantidad",
    "columna_unidad": "unidad",
    "columna_articulo_secundaria": "articulo",
    "columna_unidad_secundaria": "unidad",
}


def _receta():
    relaciones = hacer_tabla(
        [
            ("padre", "texto"),
            ("hijo", "texto"),
            ("cantidad", "numero"),
            ("unidad", "texto"),
        ],
        [
            {"padre": "Plato de pasta", "hijo": "Pasta seca", "cantidad": 0.12, "unidad": "kg"},
            {"padre": "Plato de pasta", "hijo": "Salsa de tomate", "cantidad": 0.20, "unidad": "l"},
            {"padre": "Plato de pasta", "hijo": "Queso rallado", "cantidad": 0.04, "unidad": "kg"},
            {"padre": "Salsa de tomate", "hijo": "Tomate", "cantidad": 0.90, "unidad": "kg"},
            {"padre": "Salsa de tomate", "hijo": "Aceite", "cantidad": 0.08, "unidad": "l"},
            {"padre": "Salsa de tomate", "hijo": "Cebolla", "cantidad": 0.25, "unidad": "kg"},
        ],
    )
    articulos = hacer_tabla(
        [("articulo", "texto"), ("precio", "numero"), ("unidad", "texto")],
        [
            {"articulo": "Pasta seca", "precio": 3, "unidad": "kg"},
            {"articulo": "Salsa de tomate", "precio": None, "unidad": "l"},
            {"articulo": "Queso rallado", "precio": 18, "unidad": "kg"},
            {"articulo": "Tomate", "precio": 3, "unidad": "kg"},
            {"articulo": "Aceite", "precio": 9, "unidad": "l"},
            {"articulo": "Cebolla", "precio": 2, "unidad": "kg"},
        ],
    )
    return relaciones, articulos


def test_escandallo_exacto_de_la_propuesta():
    relaciones, articulos = _receta()
    resultado = ejecutar_accion(
        "coste_receta_producto",
        {**PARAMS_REL, "columna_precio_secundaria": "precio", "alcance": "todos"},
        [relaciones, articulos],
    )
    por_producto = {f["producto"]: f for f in resultado.tabla.filas}
    # Salsa: 0,90×3 + 0,08×9 + 0,25×2 = 3,92 €/l.
    assert por_producto["Salsa de tomate"]["coste total"] == 3.92
    # Plato: 0,12×3 + 0,20×3,92 + 0,04×18 = 1,864 exacto (1,86 €).
    plato = por_producto["Plato de pasta"]
    assert plato["coste total"] == 1.864
    assert plato["coste de ingredientes"] == 1.08
    assert plato["coste de semielaborados"] == 0.784
    assert plato["nº de ingredientes"] == 5
    assert plato["estado del coste"] == "completo"
    # Food cost con PVP 14: 1,864/14 = 13,3 %.
    assert round(plato["coste total"] / 14 * 100, 1) == 13.3
    assert resultado.filas_error == ()


def test_coste_rombo_merma_propio_y_unidades():
    # A lleva B y C; B y C llevan D: D se cuenta por los dos caminos.
    relaciones = hacer_tabla(
        [
            ("padre", "texto"),
            ("hijo", "texto"),
            ("cantidad", "numero"),
            ("unidad", "texto"),
            ("merma", "numero"),
        ],
        [
            {"padre": "A", "hijo": "B", "cantidad": 1, "unidad": "ud", "merma": 0},
            {"padre": "A", "hijo": "C", "cantidad": 1, "unidad": "ud", "merma": 0},
            # 500 g con 20 % de merma: hay que tener 625 g = 0,625 kg.
            {"padre": "B", "hijo": "D", "cantidad": 500, "unidad": "g", "merma": 20},
            {"padre": "C", "hijo": "D", "cantidad": 1, "unidad": "kg", "merma": 0},
        ],
    )
    articulos = hacer_tabla(
        [
            ("articulo", "texto"),
            ("precio", "numero"),
            ("unidad", "texto"),
            ("propio", "numero"),
        ],
        [
            {"articulo": "A", "precio": None, "unidad": "ud", "propio": 2},
            {"articulo": "B", "precio": None, "unidad": "ud", "propio": 0},
            {"articulo": "C", "precio": None, "unidad": "ud", "propio": 0},
            {"articulo": "D", "precio": 10, "unidad": "kg", "propio": 0},
        ],
    )
    resultado = ejecutar_accion(
        "coste_receta_producto",
        {
            **PARAMS_REL,
            "columna_merma": "merma",
            "columna_precio_secundaria": "precio",
            "columna_coste_propio_secundaria": "propio",
        },
        [relaciones, articulos],
    )
    fila = resultado.tabla.filas[0]
    # B: 0,625×10 = 6,25; C: 1×10 = 10; A: 6,25 + 10 + 2 propio.
    assert fila["producto"] == "A"
    assert fila["coste total"] == 18.25
    assert fila["coste propio"] == 2
    assert fila["nº de ingredientes"] == 1


def test_precio_frente_a_receta_sin_doble_conteo_y_parcial():
    relaciones, articulos = _receta()
    filas = [dict(f) for f in articulos.filas]
    filas[1]["precio"] = 5  # la salsa también se puede comprar a 5 €/l
    filas[5]["precio"] = None  # la cebolla se queda sin precio
    articulos = hacer_tabla(
        [("articulo", "texto"), ("precio", "numero"), ("unidad", "texto")], filas
    )
    base = {**PARAMS_REL, "columna_precio_secundaria": "precio"}
    calculado = ejecutar_accion(
        "coste_receta_producto", {**base, "que_manda": "calculado"}, [relaciones, articulos]
    )
    plato = calculado.tabla.filas[0]
    # Manda la receta: salsa parcial sin cebolla = 2,70 + 0,72 = 3,42.
    assert plato["coste total"] == 0.36 + 0.2 * 3.42 + 0.72
    assert plato["estado del coste"] == "parcial"
    assert plato["ingredientes sin precio"] == "Cebolla"
    assert any("Manda la receta" in aviso for aviso in calculado.avisos)
    comprado = ejecutar_accion(
        "coste_receta_producto", {**base, "que_manda": "comprado"}, [relaciones, articulos]
    )
    plato = comprado.tabla.filas[0]
    # Manda el precio: 0,36 + 0,20×5 + 0,72 = 2,08, sin sumar la receta.
    assert plato["coste total"] == 2.08
    assert plato["estado del coste"] == "completo"
    assert any("Manda el precio de compra" in aviso for aviso in comprado.avisos)


def test_ciclo_huerfano_y_cantidad_invalida_a_error():
    relaciones = hacer_tabla(
        [("padre", "texto"), ("hijo", "texto"), ("cantidad", "numero"), ("unidad", "texto")],
        [
            {"padre": "Salsa", "hijo": "Base", "cantidad": 1, "unidad": "l"},
            {"padre": "Base", "hijo": "Salsa", "cantidad": 1, "unidad": "l"},
            {"padre": "Plato", "hijo": "Salsa", "cantidad": 1, "unidad": "l"},
            {"padre": "Ensalada", "hijo": "Lechuga", "cantidad": 0.1, "unidad": "kg"},
            {"padre": "Ensalada", "hijo": "Aceite", "cantidad": 0, "unidad": "l"},
            {"padre": "Ensalada", "hijo": "Vinagre", "cantidad": -1, "unidad": "l"},
        ],
    )
    articulos = hacer_tabla(
        [("articulo", "texto"), ("precio", "numero"), ("unidad", "texto")],
        [{"articulo": "Lechuga", "precio": 2, "unidad": "kg"}],
    )
    resultado = ejecutar_accion(
        "coste_receta_producto",
        {**PARAMS_REL, "columna_precio_secundaria": "precio"},
        [relaciones, articulos],
    )
    por_producto = {f["producto"]: f for f in resultado.tabla.filas}
    assert por_producto["Plato"]["coste total"] is None
    assert por_producto["Plato"]["estado del coste"] == "ciclo en la receta"
    assert "Salsa › Base › Salsa" in por_producto["Plato"]["qué falta"]
    # La ensalada se calcula con lo válido: 0,1 × 2 = 0,20.
    assert por_producto["Ensalada"]["coste total"] == 0.2
    motivos = " ".join(error.motivo for error in resultado.filas_error)
    assert "se contiene a sí mismo: Salsa › Base › Salsa" in motivos
    assert motivos.count("mayor que cero") == 2


def _bom():
    relaciones = hacer_tabla(
        [("padre", "texto"), ("hijo", "texto"), ("cantidad", "numero"), ("unidad", "texto")],
        [
            {"padre": "Bicicleta", "hijo": "Rueda", "cantidad": 2, "unidad": "ud"},
            {"padre": "Bicicleta", "hijo": "Cuadro", "cantidad": 1, "unidad": "ud"},
            {"padre": "Bicicleta", "hijo": "Cadena", "cantidad": 1, "unidad": "ud"},
            {"padre": "Rueda", "hijo": "Llanta", "cantidad": 1, "unidad": "ud"},
            {"padre": "Rueda", "hijo": "Radio", "cantidad": 36, "unidad": "ud"},
            {"padre": "Rueda", "hijo": "Neumático", "cantidad": 1, "unidad": "ud"},
        ],
    )
    articulos = hacer_tabla(
        [
            ("articulo", "texto"),
            ("almacen", "numero"),
            ("precio", "numero"),
            ("unidad", "texto"),
        ],
        [
            {"articulo": "Bicicleta", "almacen": 0, "precio": None, "unidad": "ud"},
            {"articulo": "Rueda", "almacen": 0, "precio": None, "unidad": "ud"},
            {"articulo": "Llanta", "almacen": 70, "precio": 12, "unidad": "ud"},
            {"articulo": "Radio", "almacen": 4000, "precio": 0.10, "unidad": "ud"},
            {"articulo": "Neumático", "almacen": 100, "precio": 9, "unidad": "ud"},
            {"articulo": "Cuadro", "almacen": 12, "precio": 85, "unidad": "ud"},
            {"articulo": "Cadena", "almacen": 60, "precio": 14, "unidad": "ud"},
        ],
    )
    return relaciones, articulos


PARAMS_BOM = {
    **PARAMS_REL,
    "producto": "Bicicleta",
    "cantidad_pedida": 50,
    "columna_almacen_secundaria": "almacen",
    "columna_precio_secundaria": "precio",
}


def test_explosion_exacta_de_la_propuesta():
    relaciones, articulos = _bom()
    resultado = ejecutar_accion("necesidades_fabricar_comprar", PARAMS_BOM, [relaciones, articulos])
    por_pieza = {f["pieza"]: f for f in resultado.tabla.filas}
    assert set(por_pieza) == {"Llanta", "Radio", "Neumático", "Cuadro", "Cadena"}
    assert (por_pieza["Llanta"]["necesidad bruta"], por_pieza["Llanta"]["a comprar"]) == (100, 30)
    assert (por_pieza["Radio"]["necesidad bruta"], por_pieza["Radio"]["a comprar"]) == (3600, 0)
    assert (por_pieza["Neumático"]["necesidad bruta"], por_pieza["Neumático"]["a comprar"]) == (
        100,
        0,
    )
    assert (por_pieza["Cuadro"]["necesidad bruta"], por_pieza["Cuadro"]["a comprar"]) == (50, 38)
    assert (por_pieza["Cadena"]["necesidad bruta"], por_pieza["Cadena"]["a comprar"]) == (50, 0)
    assert por_pieza["Llanta"]["viene de"] == "Rueda"
    assert por_pieza["Radio"]["estado"] == "cubierto por almacén"
    # Lo que falta: 30×12 + 38×85 = 360 + 3.230 = 3.590.
    assert sum(f["coste de lo que falta"] for f in resultado.tabla.filas) == 3590
    assert any("no planificación" in aviso for aviso in resultado.avisos)


def test_explosion_neto_en_cada_nivel_y_coste_acumulado():
    relaciones, articulos = _bom()
    filas = [dict(f) for f in articulos.filas]
    filas[1]["almacen"] = 40  # ya hay 40 ruedas hechas
    articulos = hacer_tabla(
        [
            ("articulo", "texto"),
            ("almacen", "numero"),
            ("precio", "numero"),
            ("unidad", "texto"),
        ],
        filas,
    )
    resultado = ejecutar_accion(
        "necesidades_fabricar_comprar",
        {**PARAMS_BOM, "alcance": "todo"},
        [relaciones, articulos],
    )
    por_pieza = {f["pieza"]: f for f in resultado.tabla.filas}
    # 100 ruedas brutas, 40 en almacén: se fabrican 60 y sus piezas
    # solo se piden por 60: llantas 60 (a comprar 0 con 70 en stock).
    assert por_pieza["Rueda"]["a fabricar o comprar"] == 60
    assert por_pieza["Llanta"]["necesidad bruta"] == 60
    assert por_pieza["Llanta"]["a fabricar o comprar"] == 0
    assert por_pieza["Radio"]["necesidad bruta"] == 2160
    # Coste acumulado de la propuesta: rueda 24,60; bicicleta 148,20.
    coste = ejecutar_accion(
        "coste_receta_producto",
        {**PARAMS_REL, "columna_precio_secundaria": "precio", "alcance": "todos"},
        [relaciones, articulos],
    )
    por_producto = {f["producto"]: f for f in coste.tabla.filas}
    assert por_producto["Rueda"]["coste total"] == 24.6
    assert por_producto["Bicicleta"]["coste total"] == 148.2


def test_explosion_ciclo_y_producto_desconocido():
    relaciones = hacer_tabla(
        [("padre", "texto"), ("hijo", "texto"), ("cantidad", "numero"), ("unidad", "texto")],
        [
            {"padre": "A", "hijo": "B", "cantidad": 1, "unidad": "ud"},
            {"padre": "B", "hijo": "A", "cantidad": 1, "unidad": "ud"},
        ],
    )
    articulos = hacer_tabla(
        [("articulo", "texto"), ("almacen", "numero"), ("unidad", "texto")],
        [{"articulo": "A", "almacen": 0, "unidad": "ud"}],
    )
    resultado = ejecutar_accion(
        "necesidades_fabricar_comprar",
        {
            **PARAMS_REL,
            "producto": "A",
            "cantidad_pedida": 10,
            "columna_almacen_secundaria": "almacen",
        },
        [relaciones, articulos],
    )
    assert resultado.tabla.filas == ()
    assert any("A › B › A" in error.motivo for error in resultado.filas_error)
    assert any("No se ha explotado" in aviso for aviso in resultado.avisos)
    with pytest.raises(ValueError, match="no está ni en la tabla"):
        ejecutar_accion(
            "necesidades_fabricar_comprar",
            {**PARAMS_BOM, "producto": "Triciclo"},
            _bom(),
        )


def _organigrama():
    return hacer_tabla(
        [("persona", "texto"), ("jefe", "texto"), ("coste", "numero")],
        [
            {"persona": "Dirección", "jefe": None, "coste": 6000},
            {"persona": "Ventas", "jefe": "Dirección", "coste": 4500},
            {"persona": "Comercial 1", "jefe": "Ventas", "coste": 2800},
            {"persona": "Comercial 2", "jefe": "Ventas", "coste": 2600},
        ],
    )


PARAMS_ORG = {
    "columna_nombre": "persona",
    "columna_padre": "jefe",
    "columna_valor": "coste",
}


def test_organigrama_exacto_de_la_propuesta():
    resultado = ejecutar_accion("organigrama_categorias", PARAMS_ORG, [_organigrama()])
    por_persona = {f["persona"]: f for f in resultado.tabla.filas}
    ventas = por_persona["Ventas"]
    # Equipo de Ventas: 4.500 + 2.800 + 2.600 = 9.900 €/mes.
    assert ventas["suma del equipo (con la persona)"] == 9900
    assert ventas["dependen directamente"] == 2
    assert ventas["dependen en total"] == 2
    direccion = por_persona["Dirección"]
    assert direccion["dependen en total"] == 3
    assert direccion["suma del equipo (con la persona)"] == 15900
    comercial = por_persona["Comercial 1"]
    assert comercial["nivel"] == 3
    assert comercial["ruta"] == "Dirección › Ventas › Comercial 1"
    sin_propio = ejecutar_accion(
        "organigrama_categorias",
        {**PARAMS_ORG, "suma_incluye_propio": "no"},
        [_organigrama()],
    )
    por_persona = {f["persona"]: f for f in sin_propio.tabla.filas}
    assert por_persona["Ventas"]["suma de lo que cuelga"] == 5400


def test_organigrama_huerfano_duplicado_y_ciclo():
    tabla = hacer_tabla(
        [("persona", "texto"), ("jefe", "texto"), ("coste", "numero")],
        [
            {"persona": "Ana", "jefe": "Fantasma", "coste": 1000},
            {"persona": "Luis", "jefe": "Ana", "coste": 900},
            {"persona": "Luis", "jefe": "Otra", "coste": 900},
            {"persona": "Eva", "jefe": "Eva", "coste": 800},
            {"persona": "X", "jefe": "Y", "coste": 700},
            {"persona": "Y", "jefe": "X", "coste": 700},
            {"persona": "Z", "jefe": "X", "coste": 600},
        ],
    )
    resultado = ejecutar_accion("organigrama_categorias", PARAMS_ORG, [tabla])
    por_persona = {f["persona"]: f for f in resultado.tabla.filas}
    assert set(por_persona) == {"Ana", "Luis"}
    assert "huérfano" in por_persona["Ana"]["estado en la jerarquía"]
    assert por_persona["Ana"]["suma del equipo (con la persona)"] == 1900
    motivos = " ".join(error.motivo for error in resultado.filas_error)
    assert "no se elige un jefe en silencio" in motivos
    assert "depende de sí mismo" in motivos
    assert "Y › X › Y" in motivos
    assert any("huérfano" in aviso for aviso in resultado.avisos)


def test_categorias_suma_subcategorias():
    tabla = hacer_tabla(
        [("categoria", "texto"), ("madre", "texto"), ("ventas", "numero")],
        [
            {"categoria": "Alimentación", "madre": None, "ventas": 0},
            {"categoria": "Fruta", "madre": "Alimentación", "ventas": 300},
            {"categoria": "Pan", "madre": "Alimentación", "ventas": 200},
            {"categoria": "Bollería", "madre": "Pan", "ventas": 50},
        ],
    )
    resultado = ejecutar_accion(
        "organigrama_categorias",
        {"columna_nombre": "categoria", "columna_padre": "madre", "columna_valor": "ventas"},
        [tabla],
    )
    por_categoria = {f["categoria"]: f for f in resultado.tabla.filas}
    assert por_categoria["Alimentación"]["suma del equipo (con la persona)"] == 550
    assert por_categoria["Pan"]["ruta"] == "Alimentación › Pan"


def test_profundidad_y_cadena_larga_sin_agotar_pila():
    filas = [
        {"persona": f"P{i}", "jefe": f"P{i - 1}" if i else None, "coste": 1} for i in range(3000)
    ]
    tabla = hacer_tabla([("persona", "texto"), ("jefe", "texto"), ("coste", "numero")], filas)
    with pytest.raises(ValueError, match="más de 20 niveles"):
        ejecutar_accion("organigrama_categorias", PARAMS_ORG, [tabla])


def test_menu_54_y_buscables_por_tarea():
    menu = catalogo_menu()
    assert [len(grupo["acciones"]) for grupo in menu] == [14, 9, 32]
    operaciones = {a["id"]: a for a in menu[2]["acciones"]}
    for id_ in (
        "coste_receta_producto",
        "necesidades_fabricar_comprar",
        "organigrama_categorias",
    ):
        assert operaciones[id_]["subgrupo"] == "Recetas y jerarquías"
    assert "escandallo" in operaciones["coste_receta_producto"]["sinonimos"]
    assert "mrp" in operaciones["necesidades_fabricar_comprar"]["sinonimos"]
    assert "organigrama" in operaciones["organigrama_categorias"]["sinonimos"]
    assert accion_por_id("coste_receta_producto")["num_entradas"] == 2
    assert accion_por_id("organigrama_categorias")["num_entradas"] == 1
