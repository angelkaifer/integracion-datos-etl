"""Cobro agrupado/parcial con reparto (0.10.3): hueco de Javier.

Un cobro que pagaba 2 facturas no se emparejaba y el cobro parcial no
tenía estado propio. Con «reparto» el importe se asigna entre filas,
con estado en llano, asignado y pendiente al céntimo.
"""

from etlmaster.nodos import accion_por_id, ejecutar_accion
from fabricas import hacer_tabla

BASE = {
    "conciliar": True,
    "reparto": True,
    "columna_importe_principal": "total",
    "columna_importe_secundaria": "importe",
    "columna_fecha_principal": "fecha",
    "columna_fecha_secundaria": "fecha",
    "signo_importes": "segun_valor",
    "columna_signo_principal": "tipo",
    "valor_signo_cambiado": "emitida",
    "etiqueta_principal": "facturas",
    "etiqueta_secundaria": "banco",
    "etiqueta_ambas": "conciliada",
}
COLUMNAS_F = [
    ("numero", "texto"),
    ("tipo", "texto"),
    ("fecha", "fecha"),
    ("total", "numero"),
]
COLUMNAS_B = [("concepto", "texto"), ("fecha", "fecha"), ("importe", "numero")]


def _javier():
    facturas = hacer_tabla(
        COLUMNAS_F,
        [
            {"numero": "F1", "tipo": "emitida", "fecha": "2026-01-05", "total": "500.00"},
            {"numero": "F2", "tipo": "emitida", "fecha": "2026-01-06", "total": "120.00"},
            {"numero": "F3", "tipo": "emitida", "fecha": "2026-01-07", "total": "300.00"},
            {"numero": "P1", "tipo": "recibida", "fecha": "2026-01-08", "total": "80.00"},
        ],
    )
    banco = hacer_tabla(
        COLUMNAS_B,
        [
            {"concepto": "cobro agrupado", "fecha": "2026-01-20", "importe": "620.00"},
            {"concepto": "cobro parcial", "fecha": "2026-01-21", "importe": "200.00"},
            {"concepto": "pago proveedor", "fecha": "2026-01-22", "importe": "-80.00"},
        ],
    )
    return facturas, banco


def test_javier_agrupado_paga_dos_facturas_y_parcial_con_estado():
    facturas, banco = _javier()
    resultado = ejecutar_accion("unir_tablas", {**BASE, "tolerancia_dias": 31}, [facturas, banco])
    por_numero: dict[str, list[dict]] = {}
    for fila in resultado.tabla.filas:
        if fila["numero"]:
            por_numero.setdefault(fila["numero"], []).append(fila)
    # El cobro de 620 paga F1 y F2 del todo, y lo dice en cada fila.
    assert [f["concepto"] for f in por_numero["F1"]] == ["cobro agrupado"]
    assert por_numero["F1"][0]["importe asignado"] == 500.0
    assert por_numero["F1"][0]["estado del cobro"].startswith("pagada del todo")
    assert "se reparte entre 2 facturas" in por_numero["F1"][0]["estado del cobro"]
    assert por_numero["F2"][0]["importe asignado"] == 120.0
    # El parcial deja F3 pagada en parte con lo que falta.
    assert por_numero["F3"][0]["estado del cobro"] == "pagada en parte: faltan 100,00"
    assert por_numero["F3"][0]["importe asignado"] == 200.0
    assert por_numero["F3"][0]["importe pendiente"] == 100.0
    # La recibida cuadra exacta con el pago negativo (signo según valor).
    assert por_numero["P1"][0]["estado del cobro"] == "pagada del todo"
    # La suma asignada es el menor de los totales: 620 + 200 + 80.
    assert sum(f["importe asignado"] for f in resultado.tabla.filas) == 900.0
    assert "asignados 900,00" in resultado.avisos[0]
    assert "1 cobros repartidos" in resultado.avisos[0]


def test_sobrante_sin_asignar_y_factura_sin_pagar():
    facturas = hacer_tabla(
        COLUMNAS_F,
        [{"numero": "F1", "tipo": "emitida", "fecha": "2026-01-05", "total": "500.00"}],
    )
    banco = hacer_tabla(
        COLUMNAS_B,
        [{"concepto": "cobro de más", "fecha": "2026-01-06", "importe": "650.00"}],
    )
    resultado = ejecutar_accion("unir_tablas", {**BASE, "tolerancia_dias": 31}, [facturas, banco])
    sobrante = [f for f in resultado.tabla.filas if f["está en"] == "banco"]
    assert len(sobrante) == 1
    assert sobrante[0]["estado del cobro"] == "sobran 150,00 sin asignar"
    assert sobrante[0]["importe pendiente"] == 150.0
    assert "sobran 150,00 sin asignar" in resultado.avisos[0]


def test_grupo_no_cruza_clientes_al_repartir():
    columnas_f = [("cliente", "texto")] + COLUMNAS_F
    columnas_b = [("cliente", "texto")] + COLUMNAS_B
    facturas = hacer_tabla(
        columnas_f,
        [
            {
                "cliente": "Ana",
                "numero": "A1",
                "tipo": "emitida",
                "fecha": "2026-01-05",
                "total": "500.00",
            },
            {
                "cliente": "Luis",
                "numero": "L1",
                "tipo": "emitida",
                "fecha": "2026-01-05",
                "total": "500.00",
            },
        ],
    )
    banco = hacer_tabla(
        columnas_b,
        [{"cliente": "Ana", "concepto": "cobro Ana", "fecha": "2026-01-06", "importe": "700.00"}],
    )
    resultado = ejecutar_accion(
        "unir_tablas",
        {
            **BASE,
            "tolerancia_dias": 31,
            "columna_grupo_principal": "cliente",
            "columna_grupo_secundaria": "cliente",
        },
        [facturas, banco],
    )
    estados = {f["numero"]: f["estado del cobro"] for f in resultado.tabla.filas if f["numero"]}
    assert estados == {"A1": "pagada del todo", "L1": "sin pagar"}
    assert "ningún importe se ha cruzado entre grupos" in resultado.avisos[0]


def test_sin_reparto_uno_a_uno_intacto():
    facturas, banco = _javier()
    parametros = {**BASE, "tolerancia_dias": 31}
    del parametros["reparto"]
    resultado = ejecutar_accion("unir_tablas", parametros, [facturas, banco])
    assert "estado del cobro" not in resultado.tabla.nombres()
    estados = [f["está en"] for f in resultado.tabla.filas]
    # Solo la recibida cuadra exacta; el agrupado no se empareja solo.
    assert estados.count("conciliada") == 1
    assert "no se empareja solo" in resultado.avisos[0]


def test_reparto_exacto_al_centimo_y_tolerancia():
    facturas = hacer_tabla(
        COLUMNAS_F,
        [
            {"numero": "F1", "tipo": "emitida", "fecha": "2026-01-05", "total": "33.33"},
            {"numero": "F2", "tipo": "emitida", "fecha": "2026-01-06", "total": "33.33"},
            {"numero": "F3", "tipo": "emitida", "fecha": "2026-01-07", "total": "33.34"},
        ],
    )
    banco = hacer_tabla(
        COLUMNAS_B,
        [{"concepto": "cobro", "fecha": "2026-01-08", "importe": "100.00"}],
    )
    resultado = ejecutar_accion("unir_tablas", {**BASE, "tolerancia_dias": 31}, [facturas, banco])
    assert sum(f["importe asignado"] for f in resultado.tabla.filas) == 100.0
    assert all(
        f["estado del cobro"].startswith("pagada del todo")
        for f in resultado.tabla.filas
        if f["numero"]
    )


def test_ambiguedad_se_dice_en_el_aviso():
    facturas = hacer_tabla(
        COLUMNAS_F,
        [{"numero": "F1", "tipo": "emitida", "fecha": "2026-01-05", "total": "500.00"}],
    )
    banco = hacer_tabla(
        COLUMNAS_B,
        [
            {"concepto": "cobro A", "fecha": "2026-01-06", "importe": "300.00"},
            {"concepto": "cobro B", "fecha": "2026-01-06", "importe": "300.00"},
        ],
    )
    resultado = ejecutar_accion("unir_tablas", {**BASE, "tolerancia_dias": 31}, [facturas, banco])
    assert "varias formas de repartir" in resultado.avisos[0]


def test_catalogo_ofrece_reparto_apagado_por_defecto():
    parametros = {p["clave"]: p for p in accion_por_id("unir_tablas")["parametros"]}
    reparto = parametros["reparto"]
    assert reparto["por_defecto"] is False
    assert "puede pagar varias facturas" in reparto["etiqueta"]
    assert "620,00" in reparto["ayuda"]
