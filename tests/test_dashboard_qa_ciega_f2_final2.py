"""Regresión re-QA ciega final2 F2 + testeo sobre 0.11.60.

30 puntos = 18 cumple + 12 parcial + 0 no. Parciales 7, 8,
12/T2, 14, 18, 20, Extra, T3, T5, T6 y T7: top 25 único con
desglose top 10, detalle con filas visibles reales y notas
enteras, guía overlay clara sin atenuar, perfilado de categoría
única mayor de 20, visual sin truncar, compactación de la
propuesta aceptada en pantalla, botones parejos de altura,
edición con cifras no tapadas, modal de versiones que se cierra
al salir y aviso de copia no obsoleto, pantalla completa sin
modal encima y R listo breve y coherente.
"""

from pathlib import Path

from etlmaster import __version__
from etlmaster.dashboard_arranque import calcular_pieza_arranque, componer_arranque

RAIZ = Path(__file__).resolve().parents[1]
INTERFAZ = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
DASHBOARD_JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(encoding="utf-8")


def _salida(columnas, filas, nombre="Resultado"):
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
            "ejecutado_en": "2026-12-16T09:30:14+00:00",
        },
    }


def test_version_01162():
    assert __version__ == "0.11.105"
    assert 'version = "0.11.105"' in (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.105" in INTERFAZ


def test_p7_p14_categoria_unica_mas_de_20_desglose_top10():
    # Cat01…Cat25, una fila por categoría: dimensión, no
    # identificador ni texto sin desglose.
    filas = [
        {
            "categoria": f"Cat{i + 1:02d}",
            "importe": 250 - 10 * i,
            "canal": "web" if i % 2 == 0 else "tienda",
        }
        for i in range(25)
    ]
    salida = _salida([("categoria", "texto"), ("importe", "entero"), ("canal", "texto")], filas)
    arranque = componer_arranque(salida)
    roles = {c["nombre"]: c["rol"] for c in arranque["perfil"]["columnas"]}
    assert roles["categoria"] == "categorica"
    assert arranque["perfil"]["segunda_dimension"] == "categoria"
    segunda = next(p for p in arranque["definicion"]["piezas"] if p["id"] == "arranque-segunda")
    # El top 10 nace en ancho legible (8), el anillo corto en 4.
    assert segunda["posicion"]["ancho"] == 8
    datos = calcular_pieza_arranque(segunda, salida, arranque["perfil"], None)
    assert datos["tipo_grafico"] == "barras"
    assert len(datos["puntos"]) == 11
    # «Otros» (1.200) manda pero va al final (QA 0.11.66, F2-5).
    assert datos["puntos"][-1]["x"] == "Otros"
    assert datos["puntos"][-1]["y"] == 1200.0
    assert sum(p["y"] for p in datos["puntos"]) == 3250
    assert "Top 10 de categoria" in datos["resumen"]


def test_p7_producto_unico_y_nota_larga_sigue_texto():
    filas = [
        {
            "producto": f"P{i + 1:02d}",
            "importe": 10 + i,
            "notas": f"nota larga numero {i} con texto libre de verdad",
        }
        for i in range(25)
    ]
    salida = _salida([("producto", "texto"), ("importe", "entero"), ("notas", "texto")], filas)
    arranque = componer_arranque(salida)
    roles = {c["nombre"]: c["rol"] for c in arranque["perfil"]["columnas"]}
    assert roles["producto"] == "categorica"
    assert roles["notas"] == "texto"


def test_p8_detalle_visibles_reales_y_notas_entera():
    # Última vuelta F2: se pintan 8 y se cuentan las visibles reales.
    assert "const FILAS_DETALLE_VISIBLES = 8;" in DASHBOARD_JS
    assert "filas.slice(0, FILAS_DETALLE_VISIBLES)" in DASHBOARD_JS
    assert "totalVisibleDetalle(pieza, pintadas)" in DASHBOARD_JS
    # Buscador: pinta las que caben y declara las coincidencias.
    assert "filasMuestra.slice(0, FILAS_DETALLE_VISIBLES)" in DASHBOARD_JS
    assert "se enseñan " in DASHBOARD_JS
    # «Ver todas» en el flujo, sin tapar notas; notas con sitio.
    assert ".dashboard-lienzo .pieza-dashboard .pieza-detalle{position:static;" in INTERFAZ
    assert "td:last-child{\n  min-width:9rem}" in INTERFAZ
    assert "overflow-wrap:anywhere" in INTERFAZ


def test_p12_t2_guia_overlay_clara_sin_atenuar():
    assert ".dashboard-guia-fondo{display:none!important}" in INTERFAZ
    assert "if (fondo) fondo.hidden = true;" in DASHBOARD_JS
    assert "fondo.hidden = false" not in DASHBOARD_JS
    # Tarjeta en la esquina, translúcida, no centrada tapando abajo.
    assert ".dashboard-guia{left:auto;right:.75rem;bottom:.75rem;transform:none;" in INTERFAZ
    assert "width:min(380px,94vw)" in INTERFAZ


def test_p18_visual_sin_truncar():
    # Etiquetas de barras enteras y anillo legible.
    assert 'overflow: "truncate"' not in DASHBOARD_JS
    # Final4 D2: leyenda entera en vez de etiqueta exterior.
    assert "anillo-leyenda" in DASHBOARD_JS
    # Comparación del indicador en su línea, sin partirse.
    assert ".dashboard-lienzo .indicador-comparacion{display:block;" in INTERFAZ
    assert ".dashboard-lienzo .pieza-dashboard h3{white-space:normal;" in INTERFAZ


def test_p20_compactacion_aceptada_en_pantalla():
    assert "Math.max(38," in DASHBOARD_JS  # QA entera: compacto alcanzable
    # 0.11.99: compacto siempre que la celda no es completa.
    assert 'zona.classList.toggle("compacto", celdaEsCompacta(celda));' in DASHBOARD_JS
    assert ".dashboard-lienzo.compacto .pieza-alerta{" in INTERFAZ
    # Aviso de panel largo en una línea, sin estrechar la barra.
    assert (
        'aviso.textContent = "Panel largo: crece más de una pantalla y se lee bajando.";'
        in DASHBOARD_JS
    )
    assert "#dashboard-una-pantalla{flex:1 1 100%;" in INTERFAZ


def test_extra_botones_parejos_altura():
    assert "#etapa-informes .barra-dashboard .boton{height:44px;min-height:44px;" in INTERFAZ
    assert "white-space:nowrap;display:inline-flex;align-items:center}" in INTERFAZ
    # Icono de pantalla completa también 44, no 30.
    assert "width:44px;height:44px;min-width:44px;min-height:44px;" in INTERFAZ
    assert ".barra-dashboard{flex-wrap:wrap}" in INTERFAZ


def test_t3_edicion_cifras_no_tapadas():
    assert "PD.editando ? 2 : 1" in DASHBOARD_JS
    assert ".dashboard-lienzo.editando .pieza-barra-edicion .boton{\n  min-height:44px;height:44px;" in INTERFAZ
    assert "flex:1 1 190px;min-width:min(190px,100%);min-height:44px" in INTERFAZ


def test_t5_t6_modal_versiones_cierra_y_aviso_copia_no_obsoleto():
    assert "function cerrarDialogosDashboard()" in DASHBOARD_JS
    assert '"#dialogo-historial-panel, #dialogo-catalogo-dashboard, "' in DASHBOARD_JS
    salir = DASHBOARD_JS.split("async function salirEdicion")[1].split(
        "function pintarBotonEjecutar"
    )[0]
    assert "cerrarDialogosDashboard();" in salir
    assert "if (!guardar) limpiarAvisoCopia();" in salir
    deshacer = DASHBOARD_JS.split("function deshacer()")[1].split("function claveGuardado")[0]
    assert "limpiarAvisoCopia();" in deshacer
    completa = DASHBOARD_JS.split("function alternarPantallaCompleta")[1].split(
        "function enlazarPiezas"
    )[0]
    assert "cerrarDialogosDashboard();" in completa
    assert "cerrarMenus();" in completa


def test_t7_r_listo_breve_coherente():
    assert '$("explicacion-r").hidden = rListo;' in DASHBOARD_JS or (
        '$("explicacion-r").hidden = rListo;' in INTERFAZ
    )
    # La explicación de la falta sigue para cuando falta (decisión
    # previa), pero con R listo queda oculta y la frase de Docker
    # ya no está rota.
    assert "En Docker, R debe" in INTERFAZ
    assert "Qué significa este aviso: falta R" in INTERFAZ
    assert '"✓ R listo" + version +' in INTERFAZ
    assert "match(/\\d+\\.\\d+\\.\\d+/)" in INTERFAZ


def test_desglose_caducado_no_se_contradice():
    filas = [
        {
            "fecha": f"2026-11-{30 + i // 7:02d}" if i < 7 else f"2026-12-{i - 6:02d}",
            "importe": 100 if i < 7 else 200,
            "canal": ["web", "tienda", "telefono"][i % 3],
        }
        for i in range(14)
    ]
    salida = _salida([("fecha", "fecha"), ("importe", "entero"), ("canal", "texto")], filas)
    arranque = componer_arranque(salida)
    desglose = next(p for p in arranque["definicion"]["piezas"] if p["id"] == "arranque-desglose")
    datos = calcular_pieza_arranque(desglose, salida, arranque["perfil"], "2099-01-01")
    assert "caducado" in datos["resumen"]
    assert "2099" not in datos["resumen"]
    assert "De todo el periodo." in datos["resumen"]
