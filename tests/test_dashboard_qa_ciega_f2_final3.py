"""Regresión re-QA ciega final3 F2 + testeo sobre 0.11.61.

30 puntos = 21 cumple + 9 parcial + 0 no. Parciales 6, 7, 8, 15,
18, Extra, T3, T5 y T6: tendencia con etiqueta del último punto,
desglose con cubo «sin valor» cuya suma cuadra con el indicador,
detalle con visibles reales medidos, top 10 que pinta en Todo,
sin truncados/solapes en selector/modal/tabla completa, botones
de edición de 44 px, redimensionar marca sin guardar y modales
que no se apilan.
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


def _ventas_con_huecos():
    # Ciudad con huecos: sin cubo, el desglose sumaba 8.990 frente
    # al indicador 9.580 (590 ocultos) en la siembra de la QA.
    filas = []
    ciudades = ["Sevilla", "Córdoba", "Cádiz", "Huelva"]
    for i in range(56):
        filas.append(
            {
                "fecha": f"2026-11-{1 + i % 28:02d}",
                "ciudad": ciudades[i % 4],
                "importe": 160,
            }
        )
    for importe in (200, 190, 110, 90):  # sin ciudad: 590
        filas.append({"fecha": "2026-12-01", "ciudad": None, "importe": importe})
    return _salida([("fecha", "fecha"), ("ciudad", "texto"), ("importe", "entero")], filas)


def test_version_01162():
    assert __version__ == "0.11.112"
    assert 'version = "0.11.112"' in (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.112" in INTERFAZ


def test_p7_desglose_cubo_sin_valor_suma_cuadra():
    salida = _ventas_con_huecos()
    arranque = componer_arranque(salida)
    desglose = next(p for p in arranque["definicion"]["piezas"] if p["id"] == "arranque-desglose")
    datos = calcular_pieza_arranque(desglose, salida, arranque["perfil"], "todo")
    puntos = {p["x"]: p["y"] for p in datos["puntos"]}
    assert puntos["sin ciudad"] == 590
    total = sum(f["importe"] for f in salida["filas"])
    assert sum(puntos.values()) == total
    assert datos["extras"]["sin_valor"] == {
        "etiqueta": "sin ciudad",
        "filas": 4,
        "valor": 590.0,
    }
    assert "Incluye «sin ciudad»: 590." in datos["resumen"]
    # Ciudad geográfica: mapa en barras ordenadas, no anillo
    # (QA 0.11.66, F2-11); el total cuadra igual.
    assert datos["tipo_grafico"] == "mapa"
    assert len(datos["puntos"]) == 5


def test_p7_top10_con_sin_valor_tambien_cuadra():
    filas = [{"categoria": f"Cat{i + 1:02d}", "importe": 300 - 10 * i} for i in range(25)] + [
        {"categoria": "", "importe": 500},
        {"categoria": None, "importe": 400},
    ]
    salida = _salida([("categoria", "texto"), ("importe", "entero")], filas)
    arranque = componer_arranque(salida)
    pieza = {
        "id": "top",
        "titulo": "Top 10",
        "tipo": "grafico",
        "posicion": {"x": 0, "y": 0, "ancho": 6, "alto": 3},
        "opciones": {
            "arranque": {
                "rol": "segunda_dimension",
                "salida_id": "s1",
                "medida": "importe",
                "columna": "categoria",
            }
        },
    }
    datos = calcular_pieza_arranque(pieza, salida, arranque["perfil"], None)
    assert sum(p["y"] for p in datos["puntos"]) == sum(f["importe"] for f in filas)
    assert datos["extras"]["sin_valor"]["valor"] == 900


def test_p6_tendencia_etiqueta_ultimo_punto():
    assert "indicesTendencia" in DASHBOARD_JS
    assert "Math.round(i * (categorias.length - 1) / (cuantas - 1))" in DASHBOARD_JS
    assert "(indice) => indicesTendencia.has(indice)" in DASHBOARD_JS


def test_p15_top10_pinta_en_todo_horizontal():
    assert "const esHorizontal" in DASHBOARD_JS
    assert "categorias.length >= 7 || etiquetaMasLarga > 24" in DASHBOARD_JS
    # Final4 D2: horizontal siempre, sin puerta de alto.
    assert "altoGrafico >= 130" not in DASHBOARD_JS
    assert "xAxis: esHorizontal ? ejeValor : ejeCategoria" in DASHBOARD_JS
    assert "yAxis: esHorizontal ? ejeCategoria : ejeValor" in DASHBOARD_JS
    assert 'position: esHorizontal ? "right" : "top"' in DASHBOARD_JS
    assert "inverse: esHorizontal" in DASHBOARD_JS


def test_p8_detalle_visibles_reales_medidos():
    # Total de lo filtrado entero, no de lo que cabe en pantalla
    # (QA 0.11.66, F2-6): productor y buscador sobre coincidencias.
    assert "function ajustarTotalesVisibles()" in DASHBOARD_JS
    assert "totales_filtrado" in DASHBOARD_JS
    assert "filasCoincidentes" in DASHBOARD_JS
    assert "coincidencias: totalCoincidencias" in DASHBOARD_JS


def test_p18_t3_sin_truncar_selector_modal_tabla():
    assert "#selector-proyecto{width:auto;max-width:min(360px,45vw);" in INTERFAZ
    assert "field-sizing:content" in INTERFAZ
    assert "selector.title = selector.selectedOptions[0]" in INTERFAZ
    assert "#modificar-pieza-campos label{display:flex;flex-direction:column;" in INTERFAZ
    assert "#modificar-pieza-campos input,#modificar-pieza-campos select," in INTERFAZ
    # Título de pieza en edición con sitio y título completo.
    assert "flex:1 1 190px;min-width:min(190px,100%);min-height:44px" in INTERFAZ
    assert "'\" title=\"' + escapar(pieza.titulo) +" in DASHBOARD_JS


def test_extra_botones_edicion_44_tambien_compacta():
    assert (
        ".dashboard-lienzo.editando .pieza-barra-edicion .boton{\n"
        "  min-height:44px;height:44px;" in INTERFAZ
    )
    assert (
        ".dashboard-lienzo.compacto.editando .pieza-barra-edicion .boton{\n"
        "  min-height:44px;height:44px}" in INTERFAZ
    )
    assert "PD.editando ? 2 : 1" in DASHBOARD_JS


def test_t5_redimensionar_marca_sin_guardar_y_modales_no_apilan():
    assert "const sincronizarPosiciones = (nodos, finGesto) => {" in DASHBOARD_JS
    assert 'elemento.getAttribute("gs-w")' in DASHBOARD_JS
    assert 'PD.rejilla.on("resizestop dragstop",' in DASHBOARD_JS
    assert "PD.sucioSesion = true;" in DASHBOARD_JS
    assert "function abrirDialogoDashboard(dialogo) {" in DASHBOARD_JS
    # Solo el ayudante llama a showModal: ningún modal se apila.
    # D2 re-QA 0.11.102: confirmarDashboard abre su propio modal opaco
    assert DASHBOARD_JS.count("dialogo.showModal()") == 2
    # Grupo 5: el inspector Modificar es flotante no modal (show),
    # quedan 4 aperturas modales por el ayudante.
    assert DASHBOARD_JS.count("abrirDialogoDashboard(dialogo);") == 5  # + salir sin guardar (0.11.98)


def test_t6_pantalla_completa_tabla_sin_solape():
    assert ".pieza-dashboard:fullscreen .pieza-detalle .tabla-envoltura," in INTERFAZ
    assert "position:static;width:auto;max-height:none;box-shadow:none;" in INTERFAZ
    assert ".pieza-dashboard:fullscreen .tabla-envoltura th," in INTERFAZ
    assert "white-space:nowrap;overflow-wrap:normal}" in INTERFAZ
    assert "width:min(920px,94vw)" in INTERFAZ
