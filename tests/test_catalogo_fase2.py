"""Catálogo fase 2: datos puros, búsqueda, paquetes R y cuarentena."""

import pytest

from etlmaster.catalogo_fase2 import (
    MAPA_SECTORIAL_BASE,
    MAPA_SECUNDARIAS_GENERAL_BASE,
    PAQUETES_R_CERRADO,
    PLANTILLAS_GENERALES,
    PREGUNTAS_GUIADAS,
    PROBLEMAS_FASE2,
    buscar_catalogo,
    estado_cuarentena,
    filtros_catalogo,
    huella_codigo,
    metadatos_plantilla,
    plan_medicion_sesion_r,
)

GEN_NUEVAS = [
    "gen-juntar-dos-archivos",
    "gen-traer-datos-otra-lista",
    "gen-buscar-parecidos",
    "gen-volcar-otra-tabla",
    "gen-combinaciones-esperadas",
    "gen-valor-vigente-fecha",
    "gen-calendario",
    "gen-rellenar-huecos",
    "gen-filtrar-filas",
    "gen-comparar-dos-archivos",
    "gen-acumulado-media-movil",
    "gen-ultima-fila-grupo",
    "gen-ranking-n-primeros",
    "gen-columna-calculada",
    "gen-consumo-entre-lecturas",
    "gen-girar-tabla",
    "gen-partir-unir-texto",
    "gen-calcular-fechas",
    "gen-descriptivos-frecuencias",
    "gen-estadistica-comparada",
]


def test_conteos_y_derivacion_54():
    assert len(PLANTILLAS_GENERALES) == 38
    assert len(PREGUNTAS_GUIADAS) == 50
    assert len(PROBLEMAS_FASE2) == 54
    operaciones = [p for p in PROBLEMAS_FASE2 if p["origen"] == "inventario_operaciones"]
    analisis = [p for p in PROBLEMAS_FASE2 if p["origen"] != "inventario_operaciones"]
    assert len(operaciones) == 38
    assert len(analisis) == 16
    # Las 29 preguntas de análisis no nombradas por una base, agrupadas en 16.
    preguntas_agrupadas = [n for p in analisis for n in p["pregunta_ids"]]
    assert len(preguntas_agrupadas) == 29
    assert len(set(preguntas_agrupadas)) == 29
    for problema in PROBLEMAS_FASE2:
        assert problema["id"] and problema["nombre"] and problema["familia"]
        assert problema["plantilla_base_id"] or problema["pregunta_id"]
        assert problema["estado"]


def test_bases_gen_nuevas_y_sec_conservan_id_en_general():
    ids = [p["id"] for p in PLANTILLAS_GENERALES]
    assert [i for i in ids if i.startswith("gen-")] == GEN_NUEVAS
    sec = [p for p in PLANTILLAS_GENERALES if p["id"].startswith("sec-")]
    assert len(sec) == 18
    assert all(p["sector"] == "General" for p in PLANTILLAS_GENERALES)
    assert all(p["estado"] == "plantilla_existente_pasa_a_general" for p in sec)


def test_cada_base_variantes_visibles_una_preseleccionada():
    for plantilla in PLANTILLAS_GENERALES:
        assert plantilla["descripcion"] and plantilla["necesitas"] and plantilla["obtienes"]
        assert plantilla["palabras"]
        assert plantilla["selector_variantes"] == "visible"
        variantes = plantilla["variantes"]
        assert 2 <= len(variantes) <= 4
        assert sum(1 for v in variantes if v["preseleccionada"]) == 1
        for variante in variantes:
            assert variante["id"] and variante["nombre"] and variante["explicacion"]
            assert variante["palabras"]


def test_mapas_sectoriales_y_secundarias_general():
    assert len(MAPA_SECTORIAL_BASE) == 21
    assert len(MAPA_SECUNDARIAS_GENERAL_BASE) == 23  # 18 sec + 5 General con nombre propio
    bases = {p["id"]: p for p in PLANTILLAS_GENERALES}
    for mapa in list(MAPA_SECTORIAL_BASE.values()) + list(MAPA_SECUNDARIAS_GENERAL_BASE.values()):
        base = bases[mapa["base_id"]]
        assert mapa["variante_preseleccionada"] in {v["id"] for v in base["variantes"]}
    assert MAPA_SECTORIAL_BASE["conciliar-banco-facturas"]["base_id"] == ("gen-juntar-dos-archivos")
    assert MAPA_SECUNDARIAS_GENERAL_BASE["sec-sin-pareja"]["base_id"] == "sec-sin-pareja"
    assert MAPA_SECUNDARIAS_GENERAL_BASE["preparar-facturas-vencidas"]["base_id"] == (
        "sec-vencimientos-proximos"
    )


def test_preguntas_50_familia_evidencia_estado_destino():
    assert [p["numero"] for p in PREGUNTAS_GUIADAS] == list(range(1, 51))
    for pregunta in PREGUNTAS_GUIADAS:
        assert pregunta["familia"] and pregunta["pregunta"] and pregunta["evidencia"]
        assert pregunta["estado"] in {"pieza", "variante", "comodin", "plantilla"}
        assert pregunta["destino_tipo"] in {"pieza", "variante", "plantilla", "comodin"}
        assert pregunta["estado_hoy"]
    comodines = [p["numero"] for p in PREGUNTAS_GUIADAS if p["estado"] == "comodin"]
    assert comodines == [39, 43]  # Bayes y mapa; factorial va en la nota de la 23
    assert "comodín" in PREGUNTAS_GUIADAS[22]["nota"]


def test_filtros_general_segunda():
    filtros = filtros_catalogo(
        ["General", "Problemas frecuentes", "Comercio", "Seguros", "Comercio"]
    )
    assert filtros == ["Todos", "General", "Comercio", "Seguros"]
    assert filtros[1] == "General"


def test_buscar_sin_pareja_abre_juntar_con_variante():
    resultados = buscar_catalogo("sin pareja")
    primero = resultados[0]
    assert primero["plantilla_id"] == "gen-juntar-dos-archivos"
    assert primero["base_id"] == "gen-juntar-dos-archivos"
    assert primero["variante_id"] == "lo-que-no-tiene-pareja"
    assert "Lo que no tiene pareja" in primero["motivo"]
    assert primero["puntos"] > 0


def test_buscar_todo_lo_del_primer_archivo():
    resultados = buscar_catalogo("Todo lo del primer archivo")
    assert resultados[0]["plantilla_id"] == "gen-juntar-dos-archivos"
    assert resultados[0]["variante_id"] == "todo-primer-archivo"
    assert resultados[0]["variante_nombre"] == "Todo lo del primer archivo"


def test_columnas_aparte_no_es_variante():
    meta = metadatos_plantilla("gen-juntar-dos-archivos")
    assert "elegir-columnas-finales" not in {v["id"] for v in meta["variantes"]}
    assert meta["ajustes"][0]["id"] == "elegir-columnas-finales"
    assert meta["ajustes"][0]["en_selector_variantes"] is False
    resultados = buscar_catalogo("elegir columnas finales")
    juntar = next(r for r in resultados if r["plantilla_id"] == "gen-juntar-dos-archivos")
    assert juntar["ajuste_id"] == "elegir-columnas-finales"
    assert juntar["variante_id"] == "solo-coincidencias"  # la variante no cambia
    assert "ajuste aparte" in juntar["motivo"]


def test_buscar_todos_general_antes_que_sector_y_filtro_sector():
    todos = buscar_catalogo("")
    # 38 bases generales + 5 heredadas General con nombre propio.
    assert len(todos) == 43 + 21
    tipos = [r["tipo"] for r in todos]
    assert tipos[:43] == ["general"] * 43
    assert tipos[43:] == ["sector"] * 21
    assert len(buscar_catalogo("", sector="General")) == 43
    comercio = buscar_catalogo("", sector="Comercio")
    # Las 2 sectoriales de siempre más las 13 contextualizadas de
    # tienda del registro de tareas (S1).
    ids_comercio = {r["plantilla_id"] for r in comercio}
    assert {"ventas-stock-tienda", "pedidos-tienda-online"} <= ids_comercio
    assert sum(r["tipo"] == "sector_contextualizada" for r in comercio) == 13
    assert len(comercio) == 15
    assert buscar_catalogo("", sector="Problemas frecuentes") == []
    # En Todos, aunque una sectorial puntúe más, General va primero.
    facturas = buscar_catalogo("facturas")
    tipos_facturas = [r["tipo"] for r in facturas]
    assert tipos_facturas == sorted(tipos_facturas, key=lambda t: t != "general")


def test_buscar_sectorial_declara_base_y_variante():
    resultados = buscar_catalogo("conciliar banco con facturas")
    conciliar = next(r for r in resultados if r["plantilla_id"] == "conciliar-banco-facturas")
    assert conciliar["base_id"] == "gen-juntar-dos-archivos"
    assert conciliar["variante_id"] == "solo-coincidencias"
    assert conciliar["motivo"]


def test_metadatos_plantilla_sectorial_y_desconocida():
    meta = metadatos_plantilla("cobros-impagos")
    assert meta["base_id"] == "sec-vencimientos-proximos"
    assert meta["base_nombre"]
    assert meta["variante_preseleccionada"] == "solo-vencidos"
    assert meta["variantes"] and meta["ajustes"] == []
    with pytest.raises(KeyError):
        metadatos_plantilla("no-existe")


def test_paquetes_r_17_cran_sin_version_ni_sha_inventados():
    cran = [p for p in PAQUETES_R_CERRADO if p["origen"] == "cran"]
    recomendados = [p for p in PAQUETES_R_CERRADO if p["origen"] != "cran"]
    assert len(cran) == 17
    assert len(recomendados) == 6
    for paquete in cran:
        assert paquete["version"] is None
        assert paquete["sha256"] is None
        assert paquete["estado"] == "pendiente_fijar_contra_cran"
        assert paquete["licencia_tipica"] and paquete["piezas"]
        assert paquete["dictamen_pendiente"] is True
    gpl = [p for p in cran if "GPL" in p["licencia_tipica"]]
    assert gpl and all("dictamen" in p["riesgo_legal"] for p in gpl)
    assert all(p["version"] is None and p["sha256"] is None for p in recomendados)


def test_cuarentena_huella_cambia_y_no_ejecuta_sin_aprobacion_exacta():
    codigo = "resultado <- datos\n"
    huella = huella_codigo(codigo)
    assert len(huella) == 64
    assert huella_codigo(codigo + " ") != huella  # un espacio ya es otro código
    en_cuarentena = estado_cuarentena(codigo, [])
    assert en_cuarentena["estado"] == "en_cuarentena"
    assert en_cuarentena["puede_ejecutar"] is False
    assert estado_cuarentena(codigo + " ", [huella])["puede_ejecutar"] is False
    aprobado = estado_cuarentena(codigo, [huella])
    assert aprobado["estado"] == "aprobado"
    assert aprobado["puede_ejecutar"] is True
    assert aprobado["huella"] == huella


def test_plan_medicion_sesion_r_sin_afirmar_medicion():
    plan = plan_medicion_sesion_r()
    assert plan["estado"] == "sin_medir"
    assert plan["mediciones_realizadas"] is False
    assert plan["resultados"] is None
    metricas = {m["id"] for m in plan["metricas"]}
    assert {"arranque_frio_ms", "arranque_caliente_ms"} <= metricas
    assert len(plan["umbrales_decision"]) >= 2
    assert all(u["condicion"] and u["decision"] for u in plan["umbrales_decision"])
