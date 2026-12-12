"""Vencimientos y caducidades (0.10.23).

Hueco de la tabla de cierre: caducidad documental y alertas.
Estados con umbrales 7/30, referencia fija en los tests, orden por
urgencia, sin fecha marcada e inválida a error con motivo. Lista,
sin enviar alertas externas.
"""

import pytest

from etlmaster.nodos import accion_por_id, catalogo_menu, ejecutar_accion
from fabricas import hacer_tabla

REFERENCIA = "15/01/2026"


def _documentos():
    return hacer_tabla(
        [("documento", "texto"), ("vence", "texto")],
        [
            {"documento": "seguro coche", "vence": "20/01/2026"},
            {"documento": "itv", "vence": "2025-12-31"},
            {"documento": "contrato luz", "vence": "15/01/2026"},
            {"documento": "dominio web", "vence": "10/02/2026"},
            {"documento": "certificado", "vence": "01/01/2027"},
            {"documento": "sin papel", "vence": ""},
            {"documento": "roto", "vence": "31/02/2026"},
        ],
    )


def test_estados_dias_y_orden_urgencia_exactos():
    resultado = ejecutar_accion(
        "vencimientos_caducidades",
        {"columna": "vence", "fecha_referencia": REFERENCIA},
        [_documentos()],
    )
    filas = resultado.tabla.filas
    assert [(f["documento"], f["días restantes"], f["estado del vencimiento"]) for f in filas] == [
        ("itv", -15, "vencido"),
        ("contrato luz", 0, "vence hoy"),
        ("seguro coche", 5, "vence muy pronto"),
        ("dominio web", 26, "próximo"),
        ("certificado", 351, "vigente"),
        ("sin papel", None, "sin fecha"),
    ]
    assert len(resultado.filas_error) == 1
    assert "31/02/2026" in resultado.filas_error[0].motivo
    assert "no es una fecha válida" in resultado.filas_error[0].motivo
    assert "1 vencido, 1 vence hoy, 1 vence muy pronto, 1 próximo" in resultado.avisos[0]
    assert "no se ha enviado ninguna alerta" in resultado.avisos[0]


def test_umbrales_configurables_y_limites():
    tabla = hacer_tabla(
        [("vence", "fecha")],
        [
            {"vence": "2026-01-22"},
            {"vence": "2026-01-23"},
            {"vence": "2026-02-14"},
            {"vence": "2026-02-15"},
        ],
    )
    resultado = ejecutar_accion(
        "vencimientos_caducidades",
        {
            "columna": "vence",
            "fecha_referencia": "2026-01-15",
            "umbral_urgente": 7,
            "umbral_proximo": 30,
            "ordenar_urgencia": False,
        },
        [tabla],
    )
    assert [f["estado del vencimiento"] for f in resultado.tabla.filas] == [
        "vence muy pronto",
        "próximo",
        "próximo",
        "vigente",
    ]
    # Umbrales a medida: con 3 y 10, el de 5 días ya solo es próximo.
    resultado = ejecutar_accion(
        "vencimientos_caducidades",
        {
            "columna": "vence",
            "fecha_referencia": REFERENCIA,
            "umbral_urgente": 3,
            "umbral_proximo": 10,
        },
        [_documentos()],
    )
    estados = {f["documento"]: f["estado del vencimiento"] for f in resultado.tabla.filas}
    assert estados["seguro coche"] == "próximo"
    assert estados["dominio web"] == "vigente"


def test_sin_ordenar_respeta_llegada():
    resultado = ejecutar_accion(
        "vencimientos_caducidades",
        {"columna": "vence", "fecha_referencia": REFERENCIA, "ordenar_urgencia": False},
        [_documentos()],
    )
    assert [f["documento"] for f in resultado.tabla.filas][:3] == [
        "seguro coche",
        "itv",
        "contrato luz",
    ]


def test_referencia_invalida_y_umbrales_malos_error_llano():
    tabla = _documentos()
    with pytest.raises(ValueError, match="fecha de referencia"):
        ejecutar_accion(
            "vencimientos_caducidades",
            {"columna": "vence", "fecha_referencia": "ayer"},
            [tabla],
        )
    with pytest.raises(ValueError, match="no puede llegar más lejos"):
        ejecutar_accion(
            "vencimientos_caducidades",
            {"columna": "vence", "umbral_urgente": 30, "umbral_proximo": 7},
            [tabla],
        )
    with pytest.raises(ValueError, match="negativos"):
        ejecutar_accion(
            "vencimientos_caducidades",
            {"columna": "vence", "umbral_urgente": -1},
            [tabla],
        )


def test_hoy_por_defecto_no_explota_y_marca_sin_fecha():
    tabla = hacer_tabla([("vence", "texto")], [{"vence": None}, {"vence": "2999-01-01"}])
    resultado = ejecutar_accion("vencimientos_caducidades", {"columna": "vence"}, [tabla])
    estados = [f["estado del vencimiento"] for f in resultado.tabla.filas]
    assert estados == ["vigente", "sin fecha"]


def test_catalogo_menu_y_buscador():
    accion = accion_por_id("vencimientos_caducidades")
    assert accion["nombre"] == "Vencimientos y caducidades"
    assert accion["grupo"] == "Operaciones"
    assert "caducidad" in accion["sinonimos"]
    menu = catalogo_menu()
    assert sum(len(g["acciones"]) for g in menu) == 47
    operaciones = next(g for g in menu if g["grupo"] == "Operaciones")
    assert len(operaciones["acciones"]) == 26
