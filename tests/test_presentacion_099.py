"""Presentación (0.9.9): hueco de los entornos de simulación.

Tres cosas vistas en los entornos: las tarjetas por defecto del
dashboard salían antes que el informe útil del usuario, artefactos
float (89719.660000000000406) en las descargas CSV y negativos con
apóstrofo. Las columnas técnicas signo/importe_contable ya las quitó
la 0.9.7; aquí se verifica que no vuelven y que una columna del
usuario con ese nombre no se borra.
"""

import json
from pathlib import Path

from etlmaster.formatos import (
    escribir_csv,
    escribir_html,
    escribir_json,
    escribir_jsonl,
    escribir_pdf,
    escribir_tsv,
    escribir_xml,
    escribir_yaml,
)
from etlmaster.nodos import ejecutar_accion
from fabricas import hacer_tabla

ARTEFACTO = 89719.660000000000406


def _tabla_artefacto():
    return hacer_tabla(
        [("concepto", "texto"), ("importe", "numero"), ("nota", "texto")],
        [
            {"concepto": "ventas", "importe": ARTEFACTO, "nota": "-123,45"},
            {"concepto": "devolución", "importe": -123.45, "nota": "=HYPERLINK(1)"},
            {"concepto": "formula", "importe": 10.5, "nota": "-2+3"},
        ],
    )


def test_csv_sin_artefacto_ni_apostrofo_en_negativos():
    texto = escribir_csv(_tabla_artefacto()).decode("utf-8-sig")
    assert "89719,66" in texto
    assert "000000000406" not in texto
    assert ";-123,45;" in texto
    assert "'-123" not in texto
    # La protección anti-fórmula sigue para texto ejecutable.
    assert "'=HYPERLINK(1)" in texto
    assert "'-2+3" in texto


def test_tsv_xml_html_sin_artefacto_ni_apostrofo():
    for datos in (
        escribir_tsv(_tabla_artefacto()),
        escribir_xml(_tabla_artefacto()),
        escribir_html(_tabla_artefacto()),
    ):
        texto = datos.decode("utf-8")
        assert "89719.66" in texto
        assert "000000000406" not in texto
        assert "'-123" not in texto


def test_json_jsonl_yaml_sin_artefacto():
    datos = json.loads(escribir_json(_tabla_artefacto()))
    assert datos[0]["importe"] == 89719.66
    assert datos[1]["importe"] == -123.45
    linea = json.loads(escribir_jsonl(_tabla_artefacto()).splitlines()[0])
    assert linea["importe"] == 89719.66
    assert b"000000000406" not in escribir_yaml(_tabla_artefacto())


def test_pdf_sin_artefacto():
    pdf = escribir_pdf(_tabla_artefacto(), titulo="Ventas")
    assert b"89.719,66" in pdf
    assert b"000000000406" not in pdf


def test_artefacto_guardado_como_texto_en_columna_numero():
    tabla = hacer_tabla([("importe", "numero")], [{"importe": "89719.660000000000406"}])
    texto = escribir_csv(tabla).decode("utf-8-sig")
    assert "89719,66" in texto
    assert "000000000406" not in texto


def test_sumar_no_deja_artefacto_en_el_resultado():
    """El cálculo mismo ya no guarda la cola binaria (agrupar/sumar)."""
    tabla = hacer_tabla(
        [("canal", "texto"), ("importe", "numero")],
        [{"canal": "tienda", "importe": v} for v in (0.1, 0.2, 89719.36)],
    )
    resultado = ejecutar_accion(
        "agrupar_resumir",
        {
            "agrupar": ["canal"],
            "medidas": [{"campo": "importe", "medida": "sumar", "nombre": "total"}],
        },
        [tabla],
    )
    valor = resultado.tabla.filas[0]["total"]
    assert valor == 89719.66


def test_columna_del_usuario_signo_no_se_borra():
    tabla = hacer_tabla(
        [("signo", "texto"), ("importe_contable", "numero")],
        [{"signo": "+", "importe_contable": 5.0}],
    )
    texto = escribir_csv(tabla).decode("utf-8-sig")
    assert "signo;importe_contable" in texto


def test_resumen_general_antes_que_tus_informes_y_cierre():
    # Orden pedido por Angel (0.10.54, punto 14), al contrario que
    # el orden original de esta entrega.
    html = (Path(__file__).parent.parent / "src" / "etlmaster" / "interfaz.html").read_text(
        encoding="utf-8"
    )
    # F1: el resumen general y el cierre viven en Proyectos como
    # dashboard de calidad de datos; el Dashboard es el lienzo.
    assert html.index('id="elementos-dashboard"') < html.index('id="etapa-llegada"')
    assert html.index('id="cierre-informes"') < html.index('id="etapa-llegada"')
    seccion = html.split('id="etapa-informes"', 1)[1]
    assert 'id="dashboard-lienzo"' in seccion
