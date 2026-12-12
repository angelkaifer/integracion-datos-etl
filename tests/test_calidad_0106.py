"""Reglas de calidad con motivo (0.10.6): hueco de la segunda ronda.

Varias reglas a la vez (obligatorio, rango, lista, patrón y formatos
con control real), filas buenas que siguen y filas que incumplen a la
salida de error con el motivo de cada regla, o marcadas con él.
"""

import pytest

from etlmaster.nodos import accion_por_id, catalogo_menu, ejecutar_accion
from fabricas import hacer_tabla


def _clientes():
    return hacer_tabla(
        [
            ("nombre", "texto"),
            ("nif", "texto"),
            ("importe", "numero"),
            ("estado", "texto"),
            ("codigo", "texto"),
        ],
        [
            {
                "nombre": "Ana",
                "nif": "12345678Z",
                "importe": "500",
                "estado": "pagada",
                "codigo": "A-001",
            },
            {
                "nombre": "Bruno",
                "nif": "12345678A",
                "importe": "20000",
                "estado": "rara",
                "codigo": "001",
            },
            {
                "nombre": None,
                "nif": None,
                "importe": "-5",
                "estado": "pendiente",
                "codigo": "B-002",
            },
            {
                "nombre": "Carmen",
                "nif": None,
                "importe": "10",
                "estado": "pendiente",
                "codigo": "C-003",
            },
        ],
    )


REGLAS = [
    {"columna": "nombre", "regla": "obligatorio"},
    {"columna": "nif", "regla": "nif"},
    {"columna": "importe", "regla": "rango", "valor": "0", "valor2": "10000"},
    {"columna": "estado", "regla": "lista", "valor": "pendiente; pagada"},
    {"columna": "codigo", "regla": "patron", "valor": r"[A-Z]-\d{3}"},
]


def test_varias_reglas_motivo_por_fila_y_resumen():
    resultado = ejecutar_accion(
        "comprobar_calidad", {"reglas_calidad": REGLAS, "modo": "error"}, [_clientes()]
    )
    # Ana cumple todo; Carmen no trae NIF y el vacío no incumple el
    # formato (solo la regla de obligatorio lo juzga, y no la hay).
    assert [f["nombre"] for f in resultado.tabla.filas] == ["Ana", "Carmen"]
    assert len(resultado.filas_error) == 2
    bruno, sin_nombre = resultado.filas_error
    assert bruno.columnas_malas == ("nif", "importe", "estado", "codigo")
    assert "no es un NIF válido" in bruno.motivo
    assert "como máximo 10000" in bruno.motivo
    assert "debe ser uno de estos valores" in bruno.motivo
    assert "no cumple el patrón" in bruno.motivo
    assert sin_nombre.columnas_malas == ("nombre", "importe")
    assert "está vacía y es obligatoria" in sin_nombre.motivo
    assert "como mínimo 0" in sin_nombre.motivo
    assert resultado.avisos[0] == "Calidad: 2 filas buenas y 2 con problemas de 4."
    assert "«nif» un NIF válido: 1" in resultado.avisos[1]
    assert "«nombre» obligatoria: 1" in resultado.avisos[1]


def test_modo_marcar_no_aparta_y_motivo_en_columna():
    resultado = ejecutar_accion(
        "comprobar_calidad", {"reglas_calidad": REGLAS, "modo": "marcar"}, [_clientes()]
    )
    assert len(resultado.tabla.filas) == 4
    assert resultado.filas_error == ()
    motivos = [f["motivo de calidad"] for f in resultado.tabla.filas]
    assert motivos[0] is None
    assert "no es un NIF válido" in motivos[1]
    assert motivos[3] is None


@pytest.mark.parametrize(
    ("regla", "bueno", "malo"),
    [
        ("nif", "12345678Z", "12345678A"),
        ("nie", "X1234567L", "X1234567A"),
        ("cif", "B12345674", "B12345670"),
        ("iban", "ES91 2100 0418 4502 0005 1332", "ES91 2100 0418 4502 0005 1333"),
        ("correo", "ana@ejemplo.es", "juan@email"),
        ("telefono", "+34 612 345 678", "512 345 678"),
        ("telefono", "+44 20 7946 0958", "+44 123"),
        ("codigo_postal", "41110", "99999"),
    ],
)
def test_formatos_con_control_real(regla, bueno, malo):
    tabla = hacer_tabla([("dato", "texto")], [{"dato": bueno}, {"dato": malo}, {"dato": None}])
    resultado = ejecutar_accion(
        "comprobar_calidad",
        {"reglas_calidad": [{"columna": "dato", "regla": regla}]},
        [tabla],
    )
    # El bueno y el vacío siguen; el malo va a error con su motivo.
    assert [f["dato"] for f in resultado.tabla.filas] == [bueno, None]
    assert len(resultado.filas_error) == 1
    assert resultado.filas_error[0].fila["dato"] == malo
    assert "no es" in resultado.filas_error[0].motivo


def test_rango_de_fechas_y_valor_que_no_encaja():
    tabla = hacer_tabla(
        [("fecha", "fecha"), ("importe", "numero")],
        [
            {"fecha": "2026-06-15", "importe": "10"},
            {"fecha": "2025-12-31", "importe": "NO ES NUMERO"},
        ],
    )
    resultado = ejecutar_accion(
        "comprobar_calidad",
        {
            "reglas_calidad": [
                {
                    "columna": "fecha",
                    "regla": "rango",
                    "valor": "2026-01-01",
                    "valor2": "2026-12-31",
                },
                {"columna": "importe", "regla": "rango", "valor": "0"},
            ]
        },
        [tabla],
    )
    assert len(resultado.tabla.filas) == 1
    assert len(resultado.filas_error) == 1
    motivo = resultado.filas_error[0].motivo
    assert "como mínimo 2026-01-01" in motivo
    assert "no puede estar en el rango" in motivo


def test_motivo_propio_y_errores_de_configuracion_en_llano():
    tabla = _clientes()
    resultado = ejecutar_accion(
        "comprobar_calidad",
        {
            "reglas_calidad": [
                {
                    "columna": "nif",
                    "regla": "obligatorio",
                    "motivo": "Sin NIF no se factura",
                }
            ]
        },
        [tabla],
    )
    assert any("Sin NIF no se factura" in e.motivo for e in resultado.filas_error)
    with pytest.raises(ValueError, match="al menos una regla"):
        ejecutar_accion("comprobar_calidad", {"reglas_calidad": []}, [tabla])
    with pytest.raises(ValueError, match="el mínimo es mayor que el máximo"):
        ejecutar_accion(
            "comprobar_calidad",
            {
                "reglas_calidad": [
                    {"columna": "importe", "regla": "rango", "valor": "10", "valor2": "1"}
                ]
            },
            [tabla],
        )
    with pytest.raises(ValueError, match="no se entiende"):
        ejecutar_accion(
            "comprobar_calidad",
            {"reglas_calidad": [{"columna": "codigo", "regla": "patron", "valor": "["}]},
            [tabla],
        )
    with pytest.raises(ValueError, match="valores permitidos"):
        ejecutar_accion(
            "comprobar_calidad",
            {"reglas_calidad": [{"columna": "estado", "regla": "lista", "valor": ""}]},
            [tabla],
        )


def test_catalogo_descubrible():
    limpiar = next(g for g in catalogo_menu() if g["grupo"] == "Limpiar")
    assert "Comprobar calidad" in [a["nombre"] for a in limpiar["acciones"]]
    accion = accion_por_id("comprobar_calidad")
    assert "reglas de calidad" in accion["sinonimos"]
    assert accion["num_entradas"] == 1
