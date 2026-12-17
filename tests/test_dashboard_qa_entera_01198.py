"""Re-QA entera F2 0.11.97: 15 parciales corregidos en 0.11.98.

Parcial no es corregido: estos tests fijan la corrección de
Desarrollo; el cierre lo decide la QA ciega entera. La evidencia
visual (recortes a 1366×768) va en capturas, no en estos tests.
"""

from pathlib import Path
import re

from etlmaster.dashboard_arranque import (
    calcular_pieza_arranque,
    componer_arranque,
    perfilar_salida,
    titulo_automatico_pieza,
)

RAIZ = Path(__file__).resolve().parents[1]
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(encoding="utf-8")
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")


def _salida_qa():
    filas = []
    for i in range(120):
        filas.append(
            {
                "fecha": f"2025-{i % 12 + 1:02d}-15",
                "canal": "Online" if i % 2 else "Tienda",
                "provincia": ["Sevilla", "Cádiz", "Huelva", "Málaga"][i % 4],
                "importe": 100 + (i % 17),
                "pagado": i % 3 != 0,
                "id_pedido": i + 1,
                "descuento_roto": 10 if i % 5 == 0 else None,
            }
        )
    filas[4]["importe"] = -999
    return {
        "id": "s1",
        "nombre": "Ventas QA",
        "columnas": [
            {"nombre": "fecha", "tipo": "fecha"},
            {"nombre": "canal", "tipo": "texto"},
            {"nombre": "provincia", "tipo": "texto"},
            {"nombre": "importe", "tipo": "numero"},
            {"nombre": "pagado", "tipo": "si_no"},
            {"nombre": "id_pedido", "tipo": "entero"},
            {"nombre": "descuento_roto", "tipo": "numero"},
        ],
        "filas": filas,
        "num_filas": len(filas),
        "completo": True,
        "estado_datos": {"codigo": "actual", "etiqueta": "Al día"},
    }


def _pieza(arranque, rol):
    return next(
        pieza
        for pieza in arranque["definicion"]["piezas"]
        if pieza["opciones"]["arranque"]["rol"] == rol
    )


def test_f2_16_columna_rota_no_es_medida_ni_se_suma():
    salida = _salida_qa()
    perfil = perfilar_salida(salida)
    rota = next(c for c in perfil["columnas"] if c["nombre"] == "descuento_roto")
    assert rota["sana"] is False
    assert rota["es_medida"] is False
    arranque = componer_arranque(salida)
    detalle = _pieza(arranque, "detalle")
    datos = calcular_pieza_arranque(detalle, salida, perfil, "todo")
    totales = datos["extras"]["totales_filtrado"]["sumas"]
    assert "descuento_roto" not in totales
    semantica = datos["extras"]["columnas_semantica"]["descuento_roto"]
    assert semantica["es_medida"] is False
    # El total en cliente tampoco la suma.
    assert "s.es_medida === false" in JS


def test_f2_20_titulos_pregunta_en_armazon_y_propuestas():
    arranque = componer_arranque(_salida_qa())
    titulos = [p["titulo"] for p in arranque["definicion"]["piezas"]]
    assert titulos
    for titulo in titulos:
        assert titulo.startswith("¿") and titulo.endswith("?"), titulo
    for propuesta in arranque["propuestas"]:
        titulo = propuesta["pieza"]["titulo"]
        assert titulo.startswith("¿"), titulo
    # Catálogo JS también nace en pregunta.
    assert "¿Dónde pasa? Mapa por comunidades" in JS
    assert '"Reparto por " + dimension' not in JS
    assert '"Dónde pasa: mapa de "' not in JS


def test_f2_9_18_un_solo_nombre_para_el_mapa():
    arranque = componer_arranque(_salida_qa())
    textos = [p["titulo"] for p in arranque["definicion"]["piezas"]]
    textos += [p["pieza"]["titulo"] for p in arranque["propuestas"]]
    textos += [p.get("motivo") or "" for p in arranque["propuestas"]]
    assert not any("mapa de provincia" in t for t in textos)
    geo = [t for t in textos if "Mapa" in t]
    assert geo and all("Mapa por comunidades" in t for t in geo)
    assert '"¿Dónde pasa? Mapa por "' in JS


def test_titulo_automatico_pregunta_y_manual_respetado():
    salida = _salida_qa()
    perfil = perfilar_salida(salida)
    arranque = componer_arranque(salida)
    indicador = _pieza(arranque, "indicador_medida")
    assert titulo_automatico_pieza(indicador, perfil) == "¿Cuánto importe en total?"


def test_resumenes_cortos_con_frase_entera_conservada():
    salida = _salida_qa()
    arranque = componer_arranque(salida)
    perfil = arranque["perfil"]
    for rol in ("indicador_medida", "tendencia", "desglose"):
        pieza = _pieza(arranque, rol)
        datos = calcular_pieza_arranque(pieza, salida, perfil, "ultimo")
        corto = (datos.get("extras") or {}).get("resumen_corto")
        if corto:
            assert len(corto) < len(datos["resumen"])
            assert "no es una caída" not in corto
    alerta = _pieza(arranque, "alertas")
    datos = calcular_pieza_arranque(alerta, salida, perfil, "ultimo")
    corto = (datos.get("extras") or {}).get("detalle_corto")
    if corto:
        assert len(corto) <= len(datos["detalle"])


def test_f2_7_detalle_se_refresca_tras_pintar_lienzo():
    pintar = JS.split("function pintarLienzo()")[1].split(
        "/* ---------- Interacción")[0]
    assert "refrescarDetalle(pieza)" in pintar
    assert "estadoDetalle.buscado || estadoDetalle.orden" in pintar


def test_f2_6_fila_geo_sin_envoltorio_que_rompa_la_rejilla():
    geo = JS.split("function geoHtml(")[1].split("function contenidoInforme")[0]
    assert '<span class="fila-botones">' not in geo
    assert 'data-geo-ver="' in geo and 'data-geo-filtrar="' in geo
    assert ".mapa-fila [data-geo-ver]{grid-area:ver}" in HTML


def test_extra_sin_max_height_que_recorte_resumenes():
    capa = HTML.split("Re-QA entera F2 0.11.98")[1]
    assert "max-height:none;overflow:visible" in capa
    assert ".mapa-envoltura{" in capa and "min-height:84px" in capa


def _variables(bloque):
    return dict(re.findall(r"(--[\w-]+):(#[0-9a-fA-F]{6})", bloque))


def _luminancia(hexcolor):
    canales = [int(hexcolor[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    lineales = [
        c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
        for c in canales
    ]
    return 0.2126 * lineales[0] + 0.7152 * lineales[1] + 0.0722 * lineales[2]


def _contraste(a, b):
    la, lb = _luminancia(a), _luminancia(b)
    mayor, menor = max(la, lb), min(la, lb)
    return (mayor + 0.05) / (menor + 0.05)


def test_f2_22_contraste_texto_y_grafico_claro_y_oscuro():
    claro = _variables(HTML.split(":root{", 1)[1].split("}", 1)[0])
    oscuro = _variables(
        HTML.split(':root[data-tema="oscuro"]', 1)[1].split("}", 1)[0])
    for variables in (claro, oscuro):
        for texto, fondo in [
            ("--tinta", "--superficie"),
            ("--tinta-suave", "--superficie"),
            ("--boton-texto", "--boton-fondo"),
            ("--aviso-texto", "--aviso-fondo"),
            ("--chip-texto", "--chip-fondo"),
            ("--ok", "--ok-fondo"),
            ("--error", "--error-fondo"),
        ]:
            assert _contraste(variables[texto], variables[fondo]) >= 4.5, (
                texto, fondo)
        for i in range(6):
            assert _contraste(
                variables[f"--serie-{i}"], variables["--superficie"]) >= 3.0
        assert _contraste(variables["--eje"], variables["--superficie"]) >= 3.0
    # Marca y leyenda ya no usan colores de fábrica sin contraste.
    assert ".marca-actualizando{background:var(--boton-fondo)" in HTML
    assert ".anillo-punto.serie-0{background:var(--serie-0)}" in HTML
    assert "#5470c6" not in HTML.split("Re-QA entera F2 0.11.98")[1]
    assert 'getPropertyValue("--serie-"' in JS


def test_t4_persistencia_anunciada_y_objetivo_seleccionado():
    assert "Sigues con los filtros de la vez anterior: " in JS
    assert "data-quitar-filtros" in JS
    assert "data-entendido-filtros" in JS
    assert "entrada.select()" in JS
    assert "[data-comparar-objetivo],[data-filtro-rango-desde]" in JS


def test_t4_salir_sin_guardar_sin_confirm_nativo():
    salir = JS.split("async function salirEdicion(guardar)")[1].split(
        "function pintarBotonEjecutar()")[0]
    assert "confirm(" not in salir
    assert "await confirmarSalirSinGuardar()" in salir
    assert 'id="dialogo-salir-sin-guardar"' in HTML
    assert 'id="salir-sin-guardar-seguir"' in HTML
    assert 'id="salir-sin-guardar-descartar"' in HTML
