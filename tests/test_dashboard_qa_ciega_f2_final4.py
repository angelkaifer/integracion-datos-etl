"""Regresión re-QA ciega final4 F2 + testeo sobre 0.11.62.

30 puntos = 14 cumple + 16 parcial + 0 no; defectos D1-D9 (D8
móvil fuera de la canónica, ignorado): detalle legible con
buscador coherente, etiquetas enteras en anillo/top10, top10 con
sin-valor que nombra 10 o se titula veraz y categorías largas con
desglose/propuesta, tendencia con hueco nulo avisado sin puente,
objetivos >=44, deshacer que revierte el resize, alerta coherente
con el sin-valor y guía resaltada, gráficos con alto útil.
"""

from pathlib import Path

from etlmaster import __version__
from etlmaster.dashboard_arranque import calcular_pieza_arranque, componer_arranque

RAIZ = Path(__file__).resolve().parents[1]
INTERFAZ = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
DASHBOARD_JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(encoding="utf-8")


def _salida(columnas, filas, nombre="Ventas QA"):
    return {
        "id": "s1",
        "nombre": nombre,
        "columnas": [{"nombre": n, "tipo": t} for n, t in columnas],
        "filas": filas,
        "num_filas": len(filas),
        "completo": True,
        "estado_datos": {
            "codigo": "actual",
            "etiqueta": "Ejecutado y al día",
            "ejecutado_en": "2026-12-16T12:00:00+00:00",
        },
    }


def _pieza(rol, columna=None):
    receta = {"rol": rol, "salida_id": "s1", "medida": "importe"}
    if columna:
        receta["columna"] = columna
    return {
        "id": "p1",
        "titulo": "Pieza",
        "tipo": "grafico",
        "posicion": {"x": 0, "y": 0, "ancho": 8, "alto": 4},
        "opciones": {"arranque": receta},
    }


def test_version_01163():
    assert __version__ == "0.11.64"
    assert 'version = "0.11.64"' in (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.64" in INTERFAZ


def test_d3_top10_con_sin_valor_nombra_diez():
    filas = [{"producto": f"Prod{i:02d}", "importe": 300 - 10 * i} for i in range(25)]
    filas += [{"producto": None, "importe": 999}, {"producto": "", "importe": 1}]
    salida = _salida([("producto", "texto"), ("importe", "entero")], filas)
    arranque = componer_arranque(salida)
    datos = calcular_pieza_arranque(
        _pieza("desglose", "producto"), salida, arranque["perfil"], None
    )
    nombres = [p["x"] for p in datos["puntos"]]
    nombrados = [n for n in nombres if n not in ("sin producto", "Otros")]
    assert len(nombrados) == 10
    assert "sin producto" in nombres and "Otros" in nombres
    assert sum(p["y"] for p in datos["puntos"]) == sum(f["importe"] for f in filas)
    assert datos["extras"]["titulo_visible"] == "Top 10 de producto, «sin producto» y otros"
    assert datos["extras"]["nombrados"] == 10


def test_d3_top10_periodo_corto_titulo_veraz():
    # 25 productos en total, solo 5 en el último periodo: no «Top 10».
    filas = [
        {"fecha": f"2026-01-{1 + i:02d}", "producto": f"Prod{i:02d}", "importe": 10}
        for i in range(25)
    ] + [{"fecha": "2026-06-15", "producto": f"Prod{i:02d}", "importe": 20} for i in range(5)]
    salida = _salida([("fecha", "fecha"), ("producto", "texto"), ("importe", "entero")], filas)
    arranque = componer_arranque(salida)
    datos = calcular_pieza_arranque(
        _pieza("desglose", "producto"), salida, arranque["perfil"], "ultimo"
    )
    assert len(datos["puntos"]) == 5
    assert datos["extras"]["titulo_visible"] == ("Los 5 valores de producto en este periodo")
    assert "Top 10" not in datos["resumen"]
    assert "en este periodo, 5 con nombre" in datos["resumen"]


def test_d3_categorias_largas_desglose_y_propuesta():
    filas = [
        {
            "producto": f"Producto número {j:02d} con un nombre deliberadamente "
            "larguísimo para truncar",
            "importe": (26 - j) * 10,
            "fecha": f"2026-{1 + j % 6:02d}-10",
        }
        for j in range(25)
        for _ in range(3)
    ]
    salida = _salida([("producto", "texto"), ("importe", "entero"), ("fecha", "fecha")], filas)
    arranque = componer_arranque(salida)
    perfil = {c["nombre"]: c for c in arranque["perfil"]["columnas"]}
    assert perfil["producto"]["rol"] == "categorica"
    titulos = [p["titulo"] for p in arranque["propuestas"]] + [
        p["titulo"] for p in arranque["definicion"]["piezas"]
    ]
    assert any("producto" in t for t in titulos)
    propuesta = next((p for p in arranque["propuestas"] if "producto" in p["titulo"]), None)
    if propuesta is not None:
        assert propuesta["pieza"]["posicion"]["ancho"] == 8
        assert propuesta["pieza"]["posicion"]["alto"] == 4


def test_d4_tendencia_mes_hueco_nulo_y_aviso():
    # Rango de 18 meses: granularidad mensual, ene-2026 sin filas
    # entre dic-2025 y feb-2026 (siembra H de la QA).
    filas = [
        {"fecha": f"{2025 + m // 12}-{1 + m % 12:02d}-15", "importe": 100 + m}
        for m in range(18)
        if m != 12
    ]
    salida = _salida([("fecha", "fecha"), ("importe", "entero")], filas)
    arranque = componer_arranque(salida)
    datos = calcular_pieza_arranque(_pieza("tendencia"), salida, arranque["perfil"], "todo")
    puntos = [(p["x"], p["y"]) for p in datos["puntos"]]
    assert ("ene 2026", None) in puntos
    assert puntos.index(("dic 2025", 111.0)) < puntos.index(("ene 2026", None))
    assert puntos.index(("ene 2026", None)) < puntos.index(("feb 2026", 113.0))
    assert "Sin filas o sin valores en ene 2026" in datos["resumen"]
    assert "no cero ni puente" in datos["resumen"]
    assert datos["extras"]["huecos"] == ["ene 2026"]
    # El lienzo no puentea el nulo y nombra el hueco en la pieza.
    assert "connectNulls: false" in DASHBOARD_JS
    assert "Sin filas o sin valores en" in DASHBOARD_JS


def test_d7_alerta_coherente_con_sin_valor():
    filas = []
    for i in range(60):
        filas.append(
            {
                "fecha": "2026-06-15",
                "categoria": None if i % 4 == 0 else "Hogar",
                "importe": 10,
            }
        )
    salida = _salida([("fecha", "fecha"), ("categoria", "texto"), ("importe", "entero")], filas)
    arranque = componer_arranque(salida)
    alerta = next(p for p in arranque["definicion"]["piezas"] if p["id"] == "arranque-alertas")
    datos = calcular_pieza_arranque(alerta, salida, arranque["perfil"], "todo")
    assert "«sin categoria»" in datos["detalle"]
    assert "suman solo las filas con valor" not in datos["detalle"]
    assert "para que el total cuadre" in datos["detalle"]


def test_d1_d9_detalle_legible_y_alto_util():
    # Celda de lectura que usa el alto disponible (no tope 52).
    assert "Math.round(76 * (definicion().zoom || 1))" in DASHBOARD_JS
    # Buscador: «se enseñan» cuenta visibles reales medidas.
    assert '", se enseñan " + visibles' in DASHBOARD_JS
    assert "coincidencias: coincidencias.length" in DASHBOARD_JS
    # Filas con aire y letra legible, cabecera sin aplastar.
    assert "line-height:1.35;padding:.38rem .55rem" in INTERFAZ
    assert "font-size:.92em" in INTERFAZ


def test_d2_etiquetas_enteras_anillo_y_top10():
    # Anillo: leyenda con nombre entero, cifra y %, sin truncar.
    assert 'overflow: "break"' in DASHBOARD_JS
    assert "label: { show: false }" in DASHBOARD_JS
    # Barras 7+/largas: horizontal siempre, etiqueta completa.
    assert "categorias.length >= 7 || etiquetaMasLarga > 24" in DASHBOARD_JS
    assert "recortar(" not in DASHBOARD_JS
    assert ": (valor) => String(valor)" in DASHBOARD_JS
    assert 'overflow: esLinea ? undefined : "break"' in DASHBOARD_JS


def test_d5_objetivos_44_buscar_saltar_descargar_r():
    assert ".saltar{min-height:44px" in INTERFAZ
    assert ".aviso-r-cabecera a,.aviso-r-cabecera button{min-height:44px" in INTERFAZ
    assert (
        ".dashboard-lienzo .buscador-detalle input,\n"
        ".dashboard-lienzo.compacto .buscador-detalle input{\n"
        "  min-height:44px;height:44px" in INTERFAZ
    )


def test_d6_deshacer_revierte_resize_un_gesto_una_foto():
    assert 'PD.rejilla.on("dragstart resizestart"' in DASHBOARD_JS
    assert "fotoAntesGesto = JSON.stringify(definicion())" in DASHBOARD_JS
    assert "sincronizarPosiciones(null, true)" in DASHBOARD_JS
    assert "PD.historial.push(fotoAntesGesto ||" in DASHBOARD_JS


def test_d7_guia_resaltado_visible_por_dentro():
    assert "outline-offset:-5px" in INTERFAZ
    assert ".guia-destacada{outline:5px solid var(--flujo)!important;" in INTERFAZ
