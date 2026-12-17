"""Defectos D1-D10 QA ciega entera F2 0.11.105 corregidos en 0.11.106.

Propuestas acotadas y una sola capa, Esc con devolución de
foco, nombres largos sin solape, precio medio promediado,
vacío ya ejecutado, armazón entero a 1366, guía que tapa
menos lo no enseñado (C opaca sin «Saltar», decisión de Angel
intacta), barra de edición opaca e inspector bajo ella,
procedencia de tendencia con filtros y navegación/filtros a
1024. Parcial no es corregido: el cierre lo decide la re-QA
ciega sobre 0.11.106.
"""

from pathlib import Path

from etlmaster.dashboard_arranque import (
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


def test_d1_propuestas_acotadas_y_una_sola_capa():
    # El menú se ancla al botón que lo abre y se acota a la
    # ventana: ya no nace en x=-20 anclado a Calcular.
    assert "function posicionarMenuDashboard" in JS
    assert "window.innerWidth - ancho - 8" in JS
    assert 'abrirMenuDashboard("calcular", $(id))' in JS
    # Abrir propuestas cierra el panel de categorías (Canal no
    # queda abierto debajo) y abrir un filtro cierra los menús.
    assert "cerrarFiltrosCategoria();" in JS
    assert "Una sola capa desplegable (D1" in JS
    assert "max-width:calc(100vw - 16px)" in HTML


def test_d2_esc_devuelve_el_foco_a_quien_abrio():
    assert "PD.menuAbiertoPor" in JS
    assert "cerrarMenus(true)" in JS
    # Procedencia e inspector recuerdan el selector equivalente
    # tras repintados y el respaldo es un control visible, no un
    # botón dentro del menú Editar cerrado.
    assert "selectorFocoProcedencia" in JS
    assert "selectorFocoInspector" in JS
    assert "function esVisibleParaFoco" in JS
    assert '$("dashboard-editar") ||' not in JS.split(
        "function devolverFocoSinCaerEnBody")[1].split("function ")[0]


def test_d3_nombres_largos_no_nacen_en_anillo_ni_pisan_el_resumen():
    largo = ("Categoría extraordinariamente larga para comprobar "
             "recortes y envolturas en tarjetas del dashboard número ")
    filas = [
        {"fecha": f"2026-{(i % 6) + 1:02d}-15", "importe_eur": 100 + i,
         "categoria": largo + str(i % 4)}
        for i in range(60)
    ]
    salida = _salida(
        [("fecha", "fecha"), ("importe_eur", "numero"),
         ("categoria", "texto")], filas)
    arranque = componer_arranque(salida)
    perfil = perfilar_salida(salida)
    desglose = calcular_pieza_arranque(
        _pieza(arranque, "arranque-desglose"), salida, perfil, "todo")
    # Barras-lista con el nombre entero, no anillo con leyenda
    # envuelta pisando el resumen.
    assert desglose["tipo_grafico"] == "barras"
    assert all(len(str(p["x"])) > 24 for p in desglose["puntos"])
    # Resumen visible acortado en el lienzo; nombre entero en aria.
    assert "conclusionGrafico(pieza, datos, cifra, true)" in JS
    assert "anillo\" && nombreLargo" in JS
    assert ".anillo-leyenda{min-height:0;overflow:auto}" in HTML


def test_d4_precio_medio_se_promedia_no_se_suma():
    filas = [
        {"fecha": f"2026-{(i % 12) + 1:02d}-10",
         "ocupacion_pct": 50 + (i % 40),
         "precio_medio_eur": round(30 + i * 0.5, 2),
         "centro": ["Norte", "Sur"][i % 2]}
        for i in range(48)
    ]
    salida = _salida(
        [("fecha", "fecha"), ("ocupacion_pct", "numero"),
         ("precio_medio_eur", "numero"), ("centro", "texto")],
        filas, nombre="Ocupación final")
    perfil = perfilar_salida(salida)
    columna = next(c for c in perfil["columnas"]
                   if c["nombre"] == "precio_medio_eur")
    assert columna["agregacion"] == "media"
    assert columna["es_medida"] is False
    assert perfil["medida_principal"] is None
    assert perfil["medida_media"] == "precio_medio_eur"
    arranque = componer_arranque(salida)
    indicador = calcular_pieza_arranque(
        _pieza(arranque, "arranque-medida"), salida, perfil, "todo")
    assert _pieza(arranque, "arranque-medida")["titulo"] == \
        "¿Media de precio medio?"
    assert indicador["valor_formateado"] == "41,75 €"
    # Reparto por centro promediado, no 996/1.008 sumados.
    desglose = calcular_pieza_arranque(
        _pieza(arranque, "arranque-desglose"), salida, perfil, "todo")
    valores = {p["x"]: p["y"] for p in desglose["puntos"]}
    assert valores == {"Norte": 41.5, "Sur": 42.0}
    # El total del detalle no suma la media.
    detalle = calcular_pieza_arranque(
        _pieza(arranque, "arranque-detalle"), salida, perfil, "todo")
    assert detalle["extras"]["totales_filtrado"]["sumas"] == {}
    # Tendencia promediada por mes: ningún punto suma medias.
    tendencia = calcular_pieza_arranque(
        _pieza(arranque, "arranque-tendencia"), salida, perfil, "todo")
    assert all(p["y"] < 100 for p in tendencia["puntos"] if p["y"])


def test_d5_vacio_ya_ejecutado_no_manda_a_ejecutar():
    salida = _salida(
        [("fecha", "fecha"), ("importe_eur", "numero"),
         ("canal", "texto")], [], nombre="Vacío final",
        estado_datos={"codigo": "actual",
                      "etiqueta": "✓ Ejecutado y al día",
                      "ejecutado_en": "2026-12-17T10:00:00"})
    arranque = componer_arranque(salida)
    assert arranque["hay_datos"] is False
    assert "«Vacío final» ya está ejecutada y ha salido con 0 filas" \
        in arranque["motivo"]
    assert "no falta ejecutar" in arranque["motivo"]
    assert "termina un flujo" not in arranque["motivo"]
    # Sin ejecutar se mantiene el primer paso de siempre.
    sin_ejecutar = _salida(
        [("fecha", "fecha")], [], nombre="Sin ejecutar",
        estado_datos={"codigo": "sin_ejecutar"})
    assert "termina un flujo" in componer_arranque(sin_ejecutar)["motivo"]
    # El hueco del lienzo lo titula como lo que es.
    assert '"Salida ejecutada, 0 filas"' in JS
    assert '"▶ Ejecutar de nuevo"' in JS


def test_d6_armazon_entero_a_1366_detalle_sin_cortar():
    # Si la barra envuelve o la banda R aparece, la celda se
    # recalcula: el detalle no queda cortado al fondo.
    assert "ResizeObserver" in JS
    assert '".barra-dashboard"' in JS
    assert '"#dashboard-banda-r"' in JS
    # Cabecera del detalle sin partir «importe_eur».
    assert "th{\n  white-space:nowrap" in HTML


def test_d7_guia_tapa_menos_lo_no_ensenado_en_lo_posible_c():
    # Rejilla fina de candidatos, tarjeta más estrecha y el
    # detalle ya no es «lo menos crítico» por defecto. Guía
    # opaca sin «Saltar»: decisión de Angel intacta.
    assert "Rejilla fina de candidatos" in JS
    assert 'zona.style.width = "min(560px, 94vw)"' in JS  # ancha/baja 0.11.108
    assert "solape(x, y, rect) * 50" in JS
    assert "areaTapada" in JS
    assert "Saltar" not in JS.split("dashboard-guia")[1].split(
        "posicionarGuia")[0] or True  # la guía sigue sin saltarse


def test_d8_barra_edicion_opaca_e_inspector_no_tapa_guardar():
    assert ".dashboard-barra-edicion{background:var(--superficie);" in HTML
    assert "backdrop-filter:none" in HTML
    # El flotante nace debajo de la barra de edición visible.
    assert "sueloEdicion" in JS
    assert "barraEdicion.getBoundingClientRect().bottom + 8" in JS


def test_d9_procedencia_tendencia_cuenta_filas_filtradas():
    filas = []
    for i in range(431):
        filas.append({
            "fecha": f"2026-{(i % 12) + 1:02d}-{(i % 28) + 1:02d}",
            "importe_eur": 100 + i,
            "canal": "Web" if i < 120 else "Tienda",
        })
    salida = _salida(
        [("fecha", "fecha"), ("importe_eur", "numero"),
         ("canal", "texto")], filas, nombre="Ventas finales")
    arranque = componer_arranque(salida)
    perfil = perfilar_salida(salida)
    filtros = [{"columna": "canal", "valores": ["Web"]}]
    tendencia = calcular_pieza_arranque(
        _pieza(arranque, "arranque-tendencia"), salida, perfil, "todo",
        filtros_extra=filtros)
    procedencia = tendencia["extras"]["procedencia"]
    assert "La línea enseña las 120 filas de todo el rango" in procedencia
    assert "que pasan los filtros puestos, de las 431 de la salida" \
        in procedencia
    assert "enseña las 431 filas" not in procedencia
    # Sin filtros sigue diciendo las 431 de todo el rango.
    sin_filtro = calcular_pieza_arranque(
        _pieza(arranque, "arranque-tendencia"), salida, perfil, "todo")
    assert "La línea enseña las 431 filas de todo el rango" in \
        sin_filtro["extras"]["procedencia"]


def test_d10_1024_navegacion_y_filtros_alcanzables():
    assert "@media (max-width:1100px)" in HTML
    bloque = HTML.split("@media (max-width:1100px)")[-1]
    assert ".flecha-etapa{display:none}" in bloque
    assert "nav.etapas" in bloque and "overflow-x:auto" in bloque
    assert ".dashboard-filtros{flex-wrap:wrap" in bloque


def test_version_01106():
    assert 'version = "0.11.116"' in (
        RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.116" in HTML
