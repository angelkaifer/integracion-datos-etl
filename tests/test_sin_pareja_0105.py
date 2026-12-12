"""Anti-join descubrible (0.10.5): hueco de la segunda ronda.

«Lo esperado que falta» solo se podía montar con Buscar + Filtrar
vacío y no se descubría en el menú; tampoco había generación de
filas esperadas (cliente × mes). Ahora «Filas sin pareja en la otra
tabla» y «Generar combinaciones esperadas» salen en «Unir tablas».
"""

import pytest

from etlmaster.nodos import accion_por_id, catalogo_menu, ejecutar_accion
from fabricas import hacer_tabla

CLAVES_CLIENTE_MES = [
    {"principal": "cliente", "operador": "igual", "secundaria": "cliente"},
    {"principal": "mes", "operador": "igual", "secundaria": "mes"},
]


def _clientes():
    return hacer_tabla(
        [("cliente", "texto"), ("nombre", "texto")],
        [
            {"cliente": "C1", "nombre": "Ana"},
            {"cliente": "C2", "nombre": "Bruno"},
            {"cliente": "C2", "nombre": "Bruno repetido"},
            {"cliente": "C3", "nombre": "Carmen"},
            {"cliente": None, "nombre": "Sin código"},
        ],
    )


def _meses():
    return hacer_tabla(
        [("mes", "texto")],
        [{"mes": "2026-01"}, {"mes": "2026-02"}, {"mes": "2026-02"}, {"mes": None}],
    )


def _pagos():
    return hacer_tabla(
        [("cliente", "texto"), ("mes", "texto"), ("importe", "numero")],
        [
            {"cliente": "C1", "mes": "2026-01", "importe": "50"},
            {"cliente": "C1", "mes": "2026-02", "importe": "50"},
            {"cliente": " C2 ", "mes": "2026-01", "importe": "50"},
            {"cliente": "c3", "mes": "2026-01", "importe": "50"},
            {"cliente": "C9", "mes": "2026-01", "importe": "50"},
        ],
    )


def test_esperado_que_falta_exacto_cliente_por_mes():
    """Generar esperadas + sin pareja: salen solo los pagos que faltan."""
    esperadas = ejecutar_accion(
        "generar_esperadas",
        {"columnas_principal": ["cliente"], "columnas_secundaria": ["mes"]},
        [_clientes(), _meses()],
    )
    # 3 clientes distintos × 2 meses distintos; repetidos una vez.
    assert len(esperadas.tabla.filas) == 6
    assert esperadas.avisos[0].startswith("Se han generado 6 combinaciones esperadas (3 × 2)")
    faltan = ejecutar_accion(
        "filas_sin_pareja",
        {"claves": CLAVES_CLIENTE_MES, "lado": "principal"},
        [esperadas.tabla, _pagos()],
    )
    # C2 pagó enero (con espacios: no cuentan); c3 en minúsculas no
    # empareja con C3: las mayúsculas sí cuentan, como dice la ayuda.
    assert [(f["cliente"], f["mes"]) for f in faltan.tabla.filas] == [
        ("C2", "2026-02"),
        ("C3", "2026-01"),
        ("C3", "2026-02"),
    ]
    assert faltan.tabla.nombres() == ["cliente", "mes"]
    assert faltan.avisos == (
        "3 de 6 filas de la principal no tienen pareja en la otra tabla; 3 sí tienen.",
    )


def test_lado_inverso_pagos_sin_esperado():
    """La opción inversa: pagos que no corresponden a ningún cliente."""
    esperadas = ejecutar_accion(
        "generar_esperadas",
        {"columnas_principal": ["cliente"], "columnas_secundaria": ["mes"]},
        [_clientes(), _meses()],
    )
    sobran = ejecutar_accion(
        "filas_sin_pareja",
        {"claves": CLAVES_CLIENTE_MES, "lado": "secundaria"},
        [esperadas.tabla, _pagos()],
    )
    assert [(f["cliente"], f["mes"]) for f in sobran.tabla.filas] == [
        ("c3", "2026-01"),
        ("C9", "2026-01"),
    ]
    assert sobran.tabla.nombres() == ["cliente", "mes", "importe"]
    assert "2 de 5 filas de la otra tabla no tienen pareja" in sobran.avisos[0]


def test_clave_vacia_sale_y_el_aviso_lo_dice():
    """Sin clave no hay pareja posible: sale, pero avisado aparte."""
    principal = hacer_tabla(
        [("cliente", "texto")],
        [{"cliente": "C1"}, {"cliente": None}, {"cliente": "  "}],
    )
    secundaria = hacer_tabla([("cliente", "texto")], [{"cliente": "C1"}])
    resultado = ejecutar_accion(
        "filas_sin_pareja",
        {"claves": [{"principal": "cliente", "secundaria": "cliente"}]},
        [principal, secundaria],
    )
    assert len(resultado.tabla.filas) == 2
    assert resultado.avisos[0].startswith("2 de 3 filas de la principal")
    assert "2 de las que salen tienen la clave vacía" in resultado.avisos[1]


def test_condiciones_de_rango_tambien_valen():
    """Sin pareja según condiciones, no solo igualdad de claves."""
    cartera = hacer_tabla(
        [("inmueble", "texto"), ("precio", "numero")],
        [{"inmueble": "A", "precio": "180000"}, {"inmueble": "B", "precio": "250000"}],
    )
    demanda = hacer_tabla([("presupuesto", "numero")], [{"presupuesto": "200000"}])
    resultado = ejecutar_accion(
        "filas_sin_pareja",
        {
            "claves": [
                {
                    "principal": "precio",
                    "operador": "menor_igual",
                    "secundaria": "presupuesto",
                }
            ]
        },
        [cartera, demanda],
    )
    assert [f["inmueble"] for f in resultado.tabla.filas] == ["B"]


def test_generar_esperadas_vacios_y_errores_en_llano():
    esperadas = ejecutar_accion(
        "generar_esperadas",
        {"columnas_principal": ["cliente"], "columnas_secundaria": ["mes"]},
        [_clientes(), _meses()],
    )
    # La fila sin código y el mes vacío no generan combinación.
    assert any("primera tabla tiene la columna elegida vacía" in a for a in esperadas.avisos)
    assert any("segunda tabla tiene la columna elegida vacía" in a for a in esperadas.avisos)
    with pytest.raises(ValueError, match="al menos una columna de la primera"):
        ejecutar_accion(
            "generar_esperadas",
            {"columnas_principal": [], "columnas_secundaria": ["mes"]},
            [_clientes(), _meses()],
        )
    with pytest.raises(ValueError, match="Qué filas quieres ver|qué filas quieres ver"):
        ejecutar_accion(
            "filas_sin_pareja",
            {
                "claves": [{"principal": "cliente", "secundaria": "cliente"}],
                "lado": "ambas",
            },
            [_clientes(), _clientes()],
        )


def test_generar_esperadas_explosion_se_para_en_llano():
    muchos = hacer_tabla([("cliente", "texto")], [{"cliente": f"C{i}"} for i in range(2000)])
    meses = hacer_tabla([("mes", "texto")], [{"mes": f"2026-{i:04d}"} for i in range(2000)])
    with pytest.raises(ValueError, match="combinaciones esperadas y es demasiado"):
        ejecutar_accion(
            "generar_esperadas",
            {"columnas_principal": ["cliente"], "columnas_secundaria": ["mes"]},
            [muchos, meses],
        )


def test_catalogo_descubrible_en_el_menu():
    """En «Unir tablas», con nombre en llano y sinónimos de tarea."""
    unir = next(g for g in catalogo_menu() if g["grupo"] == "Unir tablas")
    nombres = [a["nombre"] for a in unir["acciones"]]
    assert "Filas sin pareja en la otra tabla" in nombres
    assert "Generar combinaciones esperadas" in nombres
    accion = accion_por_id("filas_sin_pareja")
    assert "lo esperado que falta" in accion["descripcion"]
    assert "quien no ha pagado" in accion["sinonimos"]
    assert accion["num_entradas"] == 2
