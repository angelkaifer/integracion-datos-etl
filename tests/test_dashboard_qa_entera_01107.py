"""Parciales re-QA entera F2 0.11.106 corregidos en 0.11.107.

Horas con el día completo sin «incompleto», «Otros» del top 10
con barra visible y escala entre nombradas, menú de categoría
proporcionado, sin temporal sin «periodo anterior», guía C que
tapa menos lo no enseñado (sin salida antes de Terminar:
decisión de Angel intacta), edición sin recortes, extremos y
nombres largos legibles, menús anclados a su botón y nombres y
resúmenes en lenguaje de negocio. Parcial no es corregido: el
cierre lo decide la re-QA ciega sobre 0.11.107.
"""

from pathlib import Path

from etlmaster.dashboard_arranque import (
    _nombre_llano,
    calcular_pieza_arranque,
    componer_arranque,
    perfilar_salida,
)

RAIZ = Path(__file__).resolve().parents[1]
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(encoding="utf-8")
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")


def _salida(columnas, filas, **extra):
    salida = {
        "id": 1,
        "nombre": "Salida QA",
        "columnas": [{"nombre": n, "tipo": t} for n, t in columnas],
        "filas": filas,
        "num_filas": len(filas),
        "completo": True,
    }
    salida.update(extra)
    return salida


def _pieza(arranque, pieza_id):
    return next(
        p for p in arranque["definicion"]["piezas"] if p["id"] == pieza_id)


def _textos(arranque, salida, perfil, seleccion="ultimo"):
    textos = []
    for pieza in arranque["definicion"]["piezas"]:
        datos = calcular_pieza_arranque(pieza, salida, perfil, seleccion)
        textos.append(str(datos.get("resumen") or ""))
        textos.append(str((datos.get("extras") or {}).get(
            "resumen_corto") or ""))
        textos.append(str((datos.get("comparacion") or {}).get(
            "etiqueta") or ""))
        textos.append(str(datos.get("mensaje") or ""))
        textos.append(str(datos.get("detalle") or ""))
    return " ".join(textos)


def test_d1_horas_dia_completo_no_es_incompleto():
    # 7 días por horas, 00:15-23:15 cada día: el último día está
    # cubierto entero y no se declara incompleto.
    filas = [
        {"momento": f"2026-06-{dia:02d} {hora:02d}:15",
         "importe_eur": 6 + hora, "turno": "mañana" if hora < 14 else "tarde",
         "pagado": "sí" if hora % 3 else "no"}
        for dia in range(1, 8) for hora in range(24)
    ]
    salida = _salida(
        [("momento", "fecha_hora"), ("importe_eur", "numero"),
         ("turno", "texto"), ("pagado", "texto")],
        filas, nombre="Horas finales")
    arranque = componer_arranque(salida)
    perfil = perfilar_salida(salida)
    junto = _textos(arranque, salida, perfil)
    assert "Incompleto" not in junto
    assert "comparación equivalente" not in junto
    assert "tramo equivalente" not in junto
    # Día a medias de verdad (hasta las 14:15) sigue incompleto.
    filas_medias = [f for f in filas
                    if not (f["momento"].startswith("2026-06-07")
                            and int(f["momento"][11:13]) > 14)]
    salida_media = _salida(
        [("momento", "fecha_hora"), ("importe_eur", "numero"),
         ("turno", "texto"), ("pagado", "texto")],
        filas_medias, nombre="Horas finales")
    junto_media = _textos(
        componer_arranque(salida_media), salida_media,
        perfilar_salida(salida_media))
    assert "Incompleto hasta 07/06/2026" in junto_media


def test_d2_otros_top10_barra_visible_y_escala_nombradas():
    filas = [
        {"producto": f"Producto {i:02d}", "familia": "ABC"[i % 3],
         "importe_eur": 10 + i * 2.5, "activo": "true" if i % 4 else "false"}
        for i in range(30) for _ in range(10)
    ]
    salida = _salida(
        [("producto", "texto"), ("familia", "texto"),
         ("importe_eur", "numero"), ("activo", "texto")],
        filas, nombre="Catálogo final")
    arranque = componer_arranque(salida)
    perfil = perfilar_salida(salida)
    desglose = calcular_pieza_arranque(
        _pieza(arranque, "arranque-desglose"), salida, perfil, "todo")
    puntos = {p["x"]: p["y"] for p in desglose["puntos"]}
    assert puntos["Otros"] == 6750
    assert len(puntos) == 11
    # En pantalla «Otros» va en fila fija visible, fuera de la
    # lista desplazable, y no manda en la escala de las demás.
    assert "desglose-otros" in JS
    assert "Otros (suma de las " in JS
    assert "const nombrados = otrosPunto" in JS
    assert ".desglose-otros{display:grid" in HTML


def test_d3_menu_categoria_proporcionado():
    assert "input[type=checkbox]{\n  width:20px;height:20px" in HTML
    assert ".filtro-categoria-panel label{min-height:36px" in HTML
    assert "max-width:min(340px,calc(100vw - 16px))" in HTML
    # La casilla enorme de 44 ya no manda en este panel.
    bloque = HTML.split("parciales re-QA entera F2 0.11.106")[1]
    assert "width:44px;height:44px;flex:0 0 44px" not in bloque


def test_d4_sin_temporal_sin_periodo_anterior():
    assert "hayTemporalComparar" in JS
    assert "Sin columna temporal no hay periodo anterior que ofrecer" in JS
    assert "modosComparar" in JS
    # Con temporal se sigue ofreciendo.
    assert '["periodo", "periodo anterior"]' in JS


def test_d5_guia_tapa_menos_sin_salida_antes_de_terminar():
    # Desde 0.11.108: ancha y baja sobre el contexto, piezas no
    # enseñadas con peso alto (ver test_dashboard_qa_entera_01108).
    assert 'zona.style.width = "min(560px, 94vw)"' in JS
    assert 'tarjeta.id === "dashboard-contexto"' in JS
    assert ".dashboard-guia{padding:.55rem .7rem" in HTML
    # Decisión de Angel intacta: sin «Saltar», Terminar al final.
    guia = JS.split("function pintarGuia")[1].split("function terminarGuia")[0]
    assert ">Saltar<" not in guia
    assert "data-guia-saltar" not in guia
    assert "data-guia-fin" in guia
    assert "Terminar" in guia


def test_d6_edicion_sin_recorte_ni_rombo_sobre_texto():
    assert ".dashboard-lienzo.editando .indicador-nota{padding-right:2rem" in HTML
    assert "ui-resizable-se{\n  width:18px;height:18px" in HTML
    assert "min-height:36px;height:36px" in HTML.split("parciales re-QA entera F2 0.11.106")[1]


def test_d7_extremos_desglose_y_detalle_legibles():
    assert "-webkit-line-clamp:2" in HTML
    assert ".celda-detalle{display:-webkit-box" in HTML
    assert 'class="celda-detalle"' in JS
    bloque = HTML.split("parciales re-QA entera F2 0.11.106")[1]
    assert "table.datos.detalle-compacta th{\n  white-space:normal" in bloque


def test_d8_menus_reanclados_a_su_boton():
    assert "Reanclaje tras el pintado (D8" in JS
    assert 'window.addEventListener("resize", alDesplazar)' in JS
    assert "posicionarMenuDashboard(menu, boton)" in JS


def test_d9_nombres_y_resumenes_legibles():
    assert _nombre_llano("importe_eur") == "importe"
    assert _nombre_llano("categoria_con_nombre_muy_largo") == \
        "categoría con nombre muy largo"
    assert _nombre_llano("margen_pct") == "margen (%)"
    assert _nombre_llano("cliente_id") == "cliente"
    # Cabecera del detalle en llano; crudo solo en title.
    assert "function nombreLegible" in JS
    assert "nombre_llano" in JS.split("tablaHtmlDetalle")[1][:4000]
    # Anuncio sin «.:» y resumen nunca a ~11 px.
    assert ".replace(/\\.+\\s*$/, \"\")" in JS
    assert ".dashboard-lienzo.compacto .resumen-grafico{font-size:.79em" in HTML
    # Alertas con huecos/extremos nombran en llano, no el crudo.
    filas = [
        {"fecha": f"2026-{(i % 6) + 1:02d}-15",
         "importe_eur": 250000 if i == 0 else (None if i == 1 else 100 + i),
         "categoria_con_nombre_muy_largo": "Categoría larga " + str(i % 2),
         "region": "Andalucía"}
        for i in range(60)
    ]
    salida = _salida(
        [("fecha", "fecha"), ("importe_eur", "numero"),
         ("categoria_con_nombre_muy_largo", "texto"),
         ("region", "texto")],
        filas, nombre="Extremos finales")
    arranque = componer_arranque(salida)
    perfil = perfilar_salida(salida)
    junto = _textos(arranque, salida, perfil)
    assert "importe_eur" not in junto
    assert "categoria_con_nombre_muy_largo" not in junto
