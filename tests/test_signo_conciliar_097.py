"""Signo en conciliar (0.9.7): hueco del entorno Javier autónomo.

Javier mezclaba facturas emitidas y recibidas con el total siempre
positivo contra un banco con cobros positivos y pagos negativos:
preparar el signo costaba 3 nodos (condición + tipo + calculadora) y
dejaba columnas técnicas ``signo``/``importe_contable`` en la salida.
Ahora el propio nodo dice cómo vienen los importes.
"""

import pytest

from etlmaster.nodos import accion_por_id, ejecutar_accion
from fabricas import hacer_tabla

BASE = {
    "conciliar": True,
    "columna_importe_principal": "total",
    "columna_importe_secundaria": "importe",
    "etiqueta_principal": "facturas",
    "etiqueta_secundaria": "banco",
    "etiqueta_ambas": "conciliada",
}


def _facturas_banco():
    facturas = hacer_tabla(
        [("numero", "texto"), ("tipo", "texto"), ("total", "numero")],
        [
            {"numero": "2026-001", "tipo": "emitida", "total": "500.00"},
            {"numero": "2026-002", "tipo": "emitida", "total": "120.00"},
            {"numero": "P-1", "tipo": "recibida", "total": "300.00"},
            {"numero": "P-2", "tipo": "recibida", "total": "80.00"},
        ],
    )
    banco = hacer_tabla(
        [("concepto", "texto"), ("importe", "numero")],
        [
            {"concepto": "cobro 500", "importe": "500.00"},
            {"concepto": "cobro 120", "importe": "120.00"},
            {"concepto": "pago 300", "importe": "-300.00"},
            {"concepto": "comisión", "importe": "-3.50"},
        ],
    )
    return facturas, banco


def test_javier_segun_valor_emitida_sin_columnas_tecnicas():
    facturas, banco = _facturas_banco()
    resultado = ejecutar_accion(
        "unir_tablas",
        {
            **BASE,
            "signo_importes": "segun_valor",
            "columna_signo_principal": "tipo",
            "valor_signo_cambiado": "emitida",
        },
        [facturas, banco],
    )
    estados = {f["numero"]: f["está en"] for f in resultado.tabla.filas if f["numero"]}
    assert estados == {
        "2026-001": "conciliada",
        "2026-002": "conciliada",
        "P-1": "conciliada",
        "P-2": "facturas",
    }
    assert "signo" not in resultado.tabla.nombres()
    assert "importe_contable" not in resultado.tabla.nombres()
    assert "«emitida» con el signo cambiado" in resultado.avisos[0]


def test_sin_opcion_defecto_contrario_como_antes_y_sugiere():
    """Defecto contrario: solo cuadra la recibida; el aviso sugiere."""
    facturas, banco = _facturas_banco()
    resultado = ejecutar_accion("unir_tablas", BASE, [facturas, banco])
    estados = [f["está en"] for f in resultado.tabla.filas]
    assert estados.count("conciliada") == 1
    assert "Parece que los importes vienen con el mismo signo" in resultado.avisos[0]


def test_mismo_signo_factura_positiva_banco_positivo():
    facturas = hacer_tabla(
        [("numero", "texto"), ("total", "numero")],
        [{"numero": "F1", "total": "500.00"}, {"numero": "F2", "total": "120.00"}],
    )
    banco = hacer_tabla(
        [("concepto", "texto"), ("importe", "numero")],
        [
            {"concepto": "cobro", "importe": "500.00"},
            {"concepto": "cobro 2", "importe": "120.00"},
        ],
    )
    con_opcion = ejecutar_accion(
        "unir_tablas", {**BASE, "signo_importes": "mismo"}, [facturas, banco]
    )
    assert [f["está en"] for f in con_opcion.tabla.filas] == ["conciliada"] * 2
    assert "mismo signo" in con_opcion.avisos[0]
    # Con el defecto (contrario) esas mismas filas no cuadran.
    sin_opcion = ejecutar_accion("unir_tablas", BASE, [facturas, banco])
    assert "conciliada" not in [f["está en"] for f in sin_opcion.tabla.filas]


def test_contrario_explicito_factura_positiva_banco_negativo():
    facturas = hacer_tabla(
        [("numero", "texto"), ("total", "numero")], [{"numero": "F1", "total": "500.00"}]
    )
    banco = hacer_tabla(
        [("concepto", "texto"), ("importe", "numero")],
        [{"concepto": "pago", "importe": "-500.00"}],
    )
    resultado = ejecutar_accion(
        "unir_tablas", {**BASE, "signo_importes": "contrario"}, [facturas, banco]
    )
    assert resultado.tabla.filas[0]["está en"] == "conciliada"


def test_grupo_y_signo_juntos_no_cruzan_clientes():
    facturas, banco = [], []
    for cliente in ("Ana", "Luis"):
        facturas.append({"cliente": cliente, "tipo": "emitida", "total": "500.00"})
        banco.append({"cliente": cliente, "concepto": f"cobro {cliente}", "importe": "500.00"})
    resultado = ejecutar_accion(
        "unir_tablas",
        {
            **BASE,
            "signo_importes": "segun_valor",
            "columna_signo_principal": "tipo",
            "valor_signo_cambiado": "Emitida",  # sin importar mayúsculas
            "columna_grupo_principal": "cliente",
            "columna_grupo_secundaria": "cliente",
        },
        [
            hacer_tabla([("cliente", "texto"), ("tipo", "texto"), ("total", "numero")], facturas),
            hacer_tabla(
                [("cliente", "texto"), ("concepto", "texto"), ("importe", "numero")],
                banco,
            ),
        ],
    )
    for fila in resultado.tabla.filas:
        assert fila["está en"] == "conciliada"
        assert fila["concepto"] == f"cobro {fila['cliente']}"


def test_cero_y_tolerancia_con_signo():
    facturas = hacer_tabla(
        [("numero", "texto"), ("total", "numero")],
        [{"numero": "F0", "total": "0.00"}, {"numero": "F1", "total": "500.00"}],
    )
    banco = hacer_tabla(
        [("concepto", "texto"), ("importe", "numero")],
        [
            {"concepto": "cero", "importe": "0.00"},
            {"concepto": "cobro casi", "importe": "500.03"},
        ],
    )
    resultado = ejecutar_accion(
        "unir_tablas",
        {**BASE, "signo_importes": "mismo", "tolerancia_centimos": 5},
        [facturas, banco],
    )
    assert [f["está en"] for f in resultado.tabla.filas] == ["conciliada"] * 2
    sin_tolerancia = ejecutar_accion(
        "unir_tablas", {**BASE, "signo_importes": "mismo"}, [facturas, banco]
    )
    assert [f["está en"] for f in sin_tolerancia.tabla.filas].count("conciliada") == 1


def test_segun_valor_sin_columna_o_valor_es_error_llano():
    facturas, banco = _facturas_banco()
    with pytest.raises(ValueError, match="columna que dice el tipo"):
        ejecutar_accion("unir_tablas", {**BASE, "signo_importes": "segun_valor"}, [facturas, banco])
    with pytest.raises(ValueError, match="qué valor va con el signo cambiado"):
        ejecutar_accion(
            "unir_tablas",
            {
                **BASE,
                "signo_importes": "segun_valor",
                "columna_signo_principal": "tipo",
            },
            [facturas, banco],
        )
    with pytest.raises(ValueError, match="cómo vienen los importes"):
        ejecutar_accion("unir_tablas", {**BASE, "signo_importes": "al_reves"}, [facturas, banco])


def test_catalogo_ofrece_signo_con_defecto_contrario():
    parametros = {p["clave"]: p for p in accion_por_id("unir_tablas")["parametros"]}
    signo = parametros["signo_importes"]
    assert signo["por_defecto"] == "contrario"
    valores = [opcion["valor"] for opcion in signo["opciones"]]
    assert valores == ["contrario", "mismo", "segun_valor"]
    assert "500,00" in signo["opciones"][0]["etiqueta"]
    assert parametros["columna_signo_principal"]["opcional"] is True
