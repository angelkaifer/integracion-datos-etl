"""Unión por rangos/condiciones (0.10.0): hueco del entorno inmobiliaria.

El cruce cartera↔demanda (precio ≤ presupuesto, zona igual,
habitaciones ≥ pedidas) no se podía elaborar porque «Unir dos tablas»
solo igualaba claves. Ahora cada condición lleva su operador en
palabras y deben cumplirse todas.
"""

import pytest

from etlmaster.nodos import accion_por_id, ejecutar_accion
from fabricas import hacer_tabla

CONDICIONES = [
    {"principal": "zona", "operador": "igual", "secundaria": "zona"},
    {"principal": "precio", "operador": "menor_igual", "secundaria": "presupuesto_max"},
    {
        "principal": "habitaciones",
        "operador": "mayor_igual",
        "secundaria": "habitaciones_min",
    },
]


def _cartera_demanda():
    cartera = hacer_tabla(
        [
            ("inmueble", "texto"),
            ("zona", "texto"),
            ("precio", "numero"),
            ("habitaciones", "entero"),
        ],
        [
            {"inmueble": "A", "zona": "norte", "precio": "180000", "habitaciones": "3"},
            {"inmueble": "B", "zona": "norte", "precio": "250000", "habitaciones": "4"},
            {"inmueble": "C", "zona": "sur", "precio": "150000", "habitaciones": "2"},
            {"inmueble": "D", "zona": "norte", "precio": "200000", "habitaciones": "3"},
            {"inmueble": "E", "zona": None, "precio": "100000", "habitaciones": "5"},
        ],
    )
    demanda = hacer_tabla(
        [
            ("correo", "texto"),
            ("zona", "texto"),
            ("presupuesto_max", "numero"),
            ("habitaciones_min", "entero"),
        ],
        [
            {
                "correo": "ana@ejemplo.es",
                "zona": "norte",
                "presupuesto_max": "200000",
                "habitaciones_min": "3",
            },
            {
                "correo": "luis@ejemplo.es",
                "zona": "sur",
                "presupuesto_max": "200000",
                "habitaciones_min": "3",
            },
            {
                "correo": "eva@ejemplo.es",
                "zona": None,
                "presupuesto_max": "900000",
                "habitaciones_min": "1",
            },
        ],
    )
    return cartera, demanda


def test_inmobiliaria_cartera_demanda_exacta_con_bordes():
    """Precio igual al presupuesto y habitaciones iguales sí emparejan."""
    cartera, demanda = _cartera_demanda()
    resultado = ejecutar_accion(
        "unir_tablas",
        {"claves": CONDICIONES, "modo": "solo_coinciden"},
        [cartera, demanda],
    )
    parejas = [(f["inmueble"], f["correo"]) for f in resultado.tabla.filas]
    assert parejas == [("A", "ana@ejemplo.es"), ("D", "ana@ejemplo.es")]
    # La zona unida por igualdad no se duplica; el presupuesto sí se trae.
    assert resultado.tabla.nombres().count("zona") == 1
    assert "presupuesto_max" in resultado.tabla.nombres()
    assert resultado.avisos[0].startswith("Columnas: ")
    assert "se guardó antes de poder elegir columnas" in resultado.avisos[0]
    assert resultado.avisos[1] == (
        "2 parejas cumplen las condiciones; 3 filas de la principal y "
        "2 filas de la otra tabla quedan sin pareja."
    )


def test_sin_operador_es_igualdad_como_antes():
    cartera, demanda = _cartera_demanda()
    resultado = ejecutar_accion(
        "unir_tablas",
        {
            "claves": [{"principal": "zona", "secundaria": "zona"}],
            "modo": "solo_coinciden",
        },
        [cartera, demanda],
    )
    assert [f["inmueble"] for f in resultado.tabla.filas] == ["A", "B", "C", "D"]


def test_conservar_todas_principal_y_ambas_con_rangos():
    cartera, demanda = _cartera_demanda()
    todas = ejecutar_accion(
        "unir_tablas",
        {"claves": CONDICIONES, "modo": "conservar_todas_principal"},
        [cartera, demanda],
    )
    assert [f["inmueble"] for f in todas.tabla.filas] == ["A", "B", "C", "D", "E"]
    assert todas.tabla.filas[1]["correo"] is None
    ambas = ejecutar_accion(
        "unir_tablas",
        {"claves": CONDICIONES, "modo": "conservar_todas_ambas"},
        [cartera, demanda],
    )
    correos_sueltos = [f["correo"] for f in ambas.tabla.filas if not f["inmueble"]]
    assert correos_sueltos == ["luis@ejemplo.es", "eva@ejemplo.es"]


def test_fechas_menor_y_distinto_y_contiene():
    principal = hacer_tabla(
        [("id", "texto"), ("fecha", "fecha"), ("descripcion", "texto")],
        [
            {"id": "1", "fecha": "2026-01-05", "descripcion": "Piso con terraza"},
            {"id": "2", "fecha": "2026-02-05", "descripcion": "Casa sin terraza"},
            {"id": "3", "fecha": None, "descripcion": "Local"},
        ],
    )
    secundaria = hacer_tabla(
        [("limite", "fecha"), ("palabra", "texto"), ("codigo", "texto")],
        [{"limite": "2026-01-31", "palabra": "TERRAZA", "codigo": "1"}],
    )
    resultado = ejecutar_accion(
        "unir_tablas",
        {
            "claves": [
                {"principal": "fecha", "operador": "menor", "secundaria": "limite"},
                {
                    "principal": "descripcion",
                    "operador": "contiene",
                    "secundaria": "palabra",
                },
                {"principal": "id", "operador": "distinto", "secundaria": "codigo"},
            ],
            "modo": "solo_coinciden",
        },
        [principal, secundaria],
    )
    # La 1 contiene «terraza» y es anterior, pero su id es igual al código.
    assert resultado.tabla.filas == ()
    sin_distinto = ejecutar_accion(
        "unir_tablas",
        {
            "claves": [
                {"principal": "fecha", "operador": "menor_igual", "secundaria": "limite"},
                {
                    "principal": "descripcion",
                    "operador": "contiene",
                    "secundaria": "palabra",
                },
            ],
            "modo": "solo_coinciden",
        },
        [principal, secundaria],
    )
    assert [f["id"] for f in sin_distinto.tabla.filas] == ["1"]


def test_tipos_incompatibles_error_en_llano():
    cartera, _ = _cartera_demanda()
    demanda = hacer_tabla([("presupuesto", "texto")], [{"presupuesto": "hasta 200 mil"}])
    with pytest.raises(ValueError, match="no se pueden comparar"):
        ejecutar_accion(
            "unir_tablas",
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
    with pytest.raises(ValueError, match="solo compara textos"):
        ejecutar_accion(
            "unir_tablas",
            {
                "claves": [
                    {
                        "principal": "precio",
                        "operador": "contiene",
                        "secundaria": "presupuesto",
                    }
                ]
            },
            [cartera, demanda],
        )
    with pytest.raises(ValueError, match="Elige cómo comparar"):
        ejecutar_accion(
            "unir_tablas",
            {
                "claves": [
                    {"principal": "precio", "operador": "parecido", "secundaria": "presupuesto"}
                ]
            },
            [cartera, demanda],
        )


def test_columna_repetida_en_rango_entre_minimo_y_maximo():
    principal = hacer_tabla(
        [("id", "texto"), ("precio", "numero")],
        [
            {"id": "barato", "precio": "50"},
            {"id": "medio", "precio": "150"},
            {"id": "caro", "precio": "250"},
        ],
    )
    secundaria = hacer_tabla(
        [("minimo", "numero"), ("maximo", "numero")],
        [{"minimo": "100", "maximo": "200"}],
    )
    resultado = ejecutar_accion(
        "unir_tablas",
        {
            "claves": [
                {"principal": "precio", "operador": "mayor_igual", "secundaria": "minimo"},
                {"principal": "precio", "operador": "menor_igual", "secundaria": "maximo"},
            ],
            "modo": "solo_coinciden",
        },
        [principal, secundaria],
    )
    assert [f["id"] for f in resultado.tabla.filas] == ["medio"]


def test_explosion_de_parejas_se_para_en_llano():
    principal = hacer_tabla(
        [("zona", "texto"), ("precio", "numero")],
        [{"zona": "norte", "precio": "1"}] * 1500,
    )
    secundaria = hacer_tabla(
        [("zona", "texto"), ("presupuesto", "numero")],
        [{"zona": "norte", "presupuesto": "2"}] * 1500,
    )
    with pytest.raises(ValueError, match="más de 2.000.000 de filas"):
        ejecutar_accion(
            "unir_tablas",
            {
                "claves": [
                    {"principal": "zona", "operador": "igual", "secundaria": "zona"},
                    {
                        "principal": "precio",
                        "operador": "menor_igual",
                        "secundaria": "presupuesto",
                    },
                ],
                "modo": "solo_coinciden",
            },
            [principal, secundaria],
        )


def test_sin_igualdad_demasiadas_comparaciones_se_para_en_llano():
    principal = hacer_tabla(
        [("precio", "numero"), ("habitaciones", "entero")],
        [{"precio": "1", "habitaciones": "1"}] * 5000,
    )
    secundaria = hacer_tabla(
        [("presupuesto", "numero"), ("minimo", "entero")],
        [{"presupuesto": "2", "minimo": "1"}] * 5000,
    )
    with pytest.raises(ValueError, match="condición de igualdad"):
        ejecutar_accion(
            "unir_tablas",
            {
                "claves": [
                    {
                        "principal": "precio",
                        "operador": "menor_igual",
                        "secundaria": "presupuesto",
                    },
                    {
                        "principal": "habitaciones",
                        "operador": "mayor_igual",
                        "secundaria": "minimo",
                    },
                ],
                "modo": "solo_coinciden",
            },
            [principal, secundaria],
        )


def test_una_sola_condicion_de_rango_grande_no_explota():
    """Una condición de rango se ordena: 50.000 × 50.000 sin colgar."""
    principal = hacer_tabla([("precio", "numero")], [{"precio": str(i)} for i in range(50_000)])
    secundaria = hacer_tabla([("presupuesto", "numero")], [{"presupuesto": "10"}])
    resultado = ejecutar_accion(
        "unir_tablas",
        {
            "claves": [
                {
                    "principal": "precio",
                    "operador": "menor_igual",
                    "secundaria": "presupuesto",
                }
            ],
            "modo": "solo_coinciden",
        },
        [principal, secundaria],
    )
    assert len(resultado.tabla.filas) == 11


def test_catalogo_explica_condiciones_en_llano():
    accion = accion_por_id("unir_tablas")
    assert "menor o igual que el presupuesto" in accion["descripcion"]
    parametro = next(p for p in accion["parametros"] if p["clave"] == "claves")
    assert parametro["etiqueta"] == "Condiciones que deben cumplirse todas"
    assert "habitaciones pedidas" in parametro["ayuda"]
