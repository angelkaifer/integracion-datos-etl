"""Regresión QA ciega F1 Dashboard, iteración 4 (defectos D1-D3).

D1 (plantillas en una pantalla también a 1366×768) y D2 (aviso de
panel largo heredado al panel en blanco) se comprueban contra el
JS/CSS servidos, con la sonda UI de la app real en la evidencia de
cierre (evidencia-cierre-iter4/cierre-*): docH=768 en Resumen,
Historia y Mando, sin scroll interno en las piezas. D3 (porcentaje
con separador de miles y repintado tras normalizar el servidor)
también contra la validación real.
"""

from pathlib import Path

from etlmaster.dashboard_paneles import definicion_desde_plantilla, validar_definicion

RAIZ = Path(__file__).resolve().parents[1]
DASHBOARD_JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(encoding="utf-8")
INTERFAZ = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")


def test_d1_plantillas_compactas_para_una_pantalla():
    # Celda compacta en lectura (52 panel / 42 mando): Resumen son
    # 7 filas e Historia capítulos de una línea; a 64/48 no cabían
    # a 1366×768 (docH 928/1026/892 en la QA).
    assert 'modo === "mando" ? 42 : 52' in DASHBOARD_JS
    # Cabeceras de la etapa compactas y capítulo título+intro en
    # una línea, sin esconder cifra, comparación ni alerta.
    assert "main:has(#etapa-informes.visible)" in INTERFAZ
    assert ".capitulo-historia{display:flex" in INTERFAZ
    assert ".dashboard-lienzo.modo-mando .pieza-alerta p{display:inline" in INTERFAZ
    # Las plantillas siguen trayendo lo que promete su descripción.
    for clave in ("resumen", "historia", "mando"):
        piezas = definicion_desde_plantilla(clave)["piezas"]
        assert piezas
        assert all(not p["datos"].get("aviso") for p in piezas)


def test_d2_aviso_panel_largo_no_se_hereda():
    # El lienzo en blanco también declara una pantalla (oculta el
    # aviso heredado) y la medición descuenta la fila del propio
    # aviso, que empuja el lienzo y se autoalimentaba.
    blanco = DASHBOARD_JS.split("Panel en blanco", 1)[1].split("return;", 1)[0]
    assert "declararUnaPantalla(zona)" in blanco
    assert "altoAviso" in DASHBOARD_JS


def test_d3_porcentaje_con_separador_de_miles():
    definicion = {
        "piezas": [
            {
                "id": "ind",
                "tipo": "indicador",
                "titulo": "Ventas",
                "posicion": {"x": 0, "y": 0, "ancho": 4, "alto": 2},
                "datos": {
                    "valor": 1234.5,
                    "valor_anterior": 1000,
                    "formato": "porcentaje",
                    "moneda": None,
                },
            }
        ]
    }
    pieza = validar_definicion(definicion)["piezas"][0]
    assert pieza["datos"]["valor_formateado"] == "1.234,5 %"
    # El formateado local dice lo mismo que el servidor (en es-ES el
    # agrupado por defecto omite el separador en 4 dígitos) y al
    # adoptar la normalización se repinta el lienzo.
    assert 'useGrouping: "always"' in DASHBOARD_JS
    assert "if (normalizadoDifiere) pintarLienzo();" in DASHBOARD_JS
