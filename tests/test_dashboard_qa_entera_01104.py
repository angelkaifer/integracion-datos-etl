"""Re-QA entera F2 0.11.103: defectos D1-D12 corregidos en 0.11.104.

Geo no se duplica, guía sin recorte ni tapar la alerta, puntos
porcentuales como pp, procedencia y detalle siguen «otra
categoría», extremo sigue el filtro, calor dice su cruce,
constante sin hueco, ampliada sin solape, pieza añadida visible,
canales sin datos declarados, banda R única y edición legible.
Decisiones de Angel intactas: guía C opaca sin «Saltar»,
desplegables opacos, memoria anunciada y objetivos ≥24 px.
Parcial no es corregido: el cierre lo decide la re-QA ciega.
"""

from pathlib import Path

from etlmaster.dashboard_arranque import (
    _avisos_salud,
    calcular_pieza_arranque,
    componer_arranque,
    perfilar_salida,
)
from etlmaster.dashboard_contrato import producir_indicador

RAIZ = Path(__file__).resolve().parents[1]
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(encoding="utf-8")
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")


def _salida(columnas, filas, **extra):
    salida = {
        "id": 1,
        "nombre": "Resultado",
        "columnas": [{"nombre": n, "tipo": t} for n, t in columnas],
        "filas": filas,
        "num_filas": len(filas),
        "completo": True,
    }
    salida.update(extra)
    return salida


def _ventas():
    # Último periodo: 22 filas, Producto 01 en 2 (180 y -999),
    # resto 20 filas que suman 3.713; total 2.894 como en QA.
    filas = []
    for mes in range(1, 13):
        filas += [
            {"fecha": f"2025-{mes:02d}-15", "producto": "Producto 02",
             "canal": "Web", "importe": 100, "pagado": "si"}
        ] * 20
    filas += [
        {"fecha": "2026-01-15", "producto": "Producto 02",
         "canal": "Web", "importe": 100, "pagado": "si"}
    ] * 20
    filas.append({"fecha": "2026-02-01", "producto": "Producto 01",
                  "canal": "Tienda", "importe": 180, "pagado": "no"})
    filas.append({"fecha": "2026-02-02", "producto": "Producto 01",
                  "canal": "Web", "importe": -999, "pagado": "no"})
    # Resto: 20 filas; 19 de 186 = 3.534 y una de 179 = 3.713.
    for i in range(19):
        filas.append({"fecha": "2026-02-10", "producto": f"Producto {i + 2:02d}",
                      "canal": "Web", "importe": 186,
                      "pagado": "si" if i < 16 else "no"})
    filas.append({"fecha": "2026-02-11", "producto": "Producto 21",
                  "canal": "Web", "importe": 179, "pagado": "si"})
    return _salida(
        [("fecha", "fecha"), ("producto", "texto"), ("canal", "texto"),
         ("importe", "numero"), ("pagado", "texto")], filas)


def test_d4_geo_no_se_duplica_en_propuestas():
    # Geo QA: provincia ya es el mapa del panel; municipio no
    # propone otro «Mapa por comunidades».
    provincias = ["Valencia", "Madrid", "Sevilla", "A Coruña"]
    municipios = ["Torrent", "Madrid", "Sevilla", "A Coruña"]
    filas = [
        {"fecha": f"2026-{(i % 6) + 1:02d}-15",
         "municipio": municipios[i % 4],
         "provincia": provincias[i % 4], "activo": "si",
         "importe": 40 + i}
        for i in range(120)
    ]
    salida = _salida(
        [("fecha", "fecha"), ("municipio", "texto"),
         ("provincia", "texto"), ("activo", "texto"),
         ("importe", "numero")], filas)
    arranque = componer_arranque(salida)
    piezas = arranque["definicion"]["piezas"]
    assert any(
        p["opciones"]["arranque"].get("rol") == "geo" for p in piezas)
    titulos = [p["titulo"] for p in arranque["propuestas"]]
    assert not any("Mapa por comunidades" in t for t in titulos)
    # El calor que cruza sí sigue: cruza, no duplica.
    assert any("cruzan" in t for t in titulos)
    # Guarda también en JS para arranques guardados.
    assert "geoYaEnPanel" in JS


def test_d1_guia_sin_recorte_ni_tapar_alerta():
    guia = JS.split("function posicionarGuia")[1].split(
        "function pintarGuia")[0]
    assert 'rol === "alertas"' in guia
    assert "return 12" in guia  # alerta pesa casi como destacada (D7 0.11.105)
    assert "solape(x, y, rect) * 50" in guia
    assert "data-guia-saltar" not in JS
    # Flecha solo en lados con posición: no nace sobre el texto.
    assert ".dashboard-guia::before{display:none}" in HTML
    assert '.dashboard-guia[data-lado="debajo"]::before' in HTML


def test_d2_puntos_porcentuales_no_porcentaje():
    pieza = producir_indicador(
        "pagado", "¿% pagado?", 81.8, formato="porcentaje",
        decimales=1, valor_anterior=80.0,
        etiqueta_comparacion="frente al anterior")
    comp = pieza["datos"]["comparacion"]
    assert comp["variacion_formateada"] == "+1,8 pp"
    assert abs(comp["variacion_porcentual"] - 2.25) < 1e-9
    # Otra categoría QA: 85,0 frente a 50,0 = +35,0 pp (70,0 %).
    otra = producir_indicador(
        "pagado2", "¿% pagado?", 85.0, formato="porcentaje",
        decimales=1, valor_anterior=50.0,
        etiqueta_comparacion="frente a Producto 01")
    assert otra["datos"]["comparacion"]["variacion_formateada"] == "+35,0 pp"
    assert otra["datos"]["comparacion"]["variacion_porcentual"] == 70.0
    assert "formatearVariacion" in JS and '" pp"' in JS


def test_d3_procedencia_y_detalle_otra_categoria():
    salida = _ventas()
    arranque = componer_arranque(salida)
    perfil = perfilar_salida(salida)
    piezas = {p["id"]: p for p in arranque["definicion"]["piezas"]}
    comparacion = {"modo": "categoria", "columna": "producto",
                   "valor": "Producto 01"}
    datos = calcular_pieza_arranque(
        piezas["arranque-medida"], salida, perfil, "ultimo",
        comparacion=comparacion)
    assert datos["valor"] == 3713
    procedencia = datos["extras"]["procedencia"]
    assert "La cifra sale de 20 filas" in procedencia
    assert "resto de producto (todo lo que no es Producto 01)" in procedencia
    detalle = calcular_pieza_arranque(
        piezas["arranque-detalle"], salida, perfil, "ultimo",
        comparacion=comparacion)
    assert detalle["extras"]["totales_filtrado"]["filas"] == 20
    assert detalle["extras"]["totales_filtrado"]["sumas"]["importe"] == 3713
    assert "resto de producto" in detalle["resumen"]
    assert all(f["producto"] != "Producto 01" for f in detalle["filas"])
    # Al aplicar en el lienzo se recalculan todas las piezas de
    # arranque, no solo indicadores: si no, el detalle visible
    # seguía en 22 filas/2.894 € hasta recargar (app real).
    assert "const afectadas = piezas()" in JS
    assert "afectadas.length ? afectadas : indicadores" in JS


def test_d9_extremo_sigue_el_filtro():
    salida = _ventas()
    perfil = perfilar_salida(salida)
    con_extremo = _avisos_salud(salida, perfil, "ultimo", None)
    texto = " ".join(m + d for _n, m, d in con_extremo)
    assert "extremo" in texto and "−999" in texto
    # Rango desde 200: el extremo queda fuera y la alerta ya no
    # afirma que entra en las cifras.
    sin_extremo = _avisos_salud(
        salida, perfil, "todo",
        [{"columna": "importe", "desde": 200, "hasta": None}])
    texto_sin = " ".join(m + d for _n, m, d in sin_extremo)
    assert "extremo" not in texto_sin
    assert "valor negativo" not in texto_sin


def test_d5_calor_dice_su_cruce_no_cuando():
    assert "Mapa de calor: cuándo pasa" not in HTML
    assert "Mapa de calor: cómo cruzan dos categorías" in HTML


def test_d6_constante_sin_mitad_vacia():
    filas = [
        {"fecha": f"2026-01-{i + 1:02d}", "importe": 100,
         "canal": "Único", "vacio": None}
        for i in range(27)
    ] + [
        {"fecha": f"2026-02-{i + 1:02d}", "importe": 100,
         "canal": "Único", "vacio": None}
        for i in range(13)
    ]
    salida = _salida(
        [("fecha", "fecha"), ("importe", "numero"),
         ("canal", "texto"), ("vacio", "texto")], filas)
    arranque = componer_arranque(salida)
    piezas = arranque["definicion"]["piezas"]
    desglose = next(
        p for p in piezas if p["id"] == "arranque-desglose")
    assert desglose["opciones"]["arranque"]["columna"] == "canal"
    # Tendencia y desglose cubren la fila entera: sin hueco.
    tendencia = next(
        p for p in piezas if p["id"] == "arranque-tendencia")
    assert tendencia["posicion"]["ancho"] + desglose["posicion"]["ancho"] == 12
    perfil = perfilar_salida(salida)
    datos = calcular_pieza_arranque(desglose, salida, perfil, "todo")
    assert "Solo hay un valor de canal" in datos["resumen"]


def test_d7_ampliada_sin_solape():
    assert (
        ".pieza-dashboard.vista-ampliada .pieza-indicador "
        "[data-detalle-cifra]" in HTML)
    assert "float:none!important" in HTML


def test_d8_pieza_anadida_se_muestra():
    assert "function mostrarPiezaNueva" in JS
    assert "mostrarPiezaNueva(pieza.id)" in JS
    assert "te llevo a ella" in JS
    assert 'scrollIntoView({ block: "center"' in JS


def test_d10_canales_sin_datos_declarados():
    # 100k en miniatura: último periodo solo App/Web; Tienda y
    # Teléfono existen en la salida y se declaran sin datos.
    filas = []
    for mes in range(1, 13):
        for canal in ("App", "Web", "Tienda", "Teléfono"):
            filas += [
                {"fecha": f"2025-{mes:02d}-15", "canal": canal,
                 "importe": 100}
            ] * 10
    for canal in ("App", "Web"):
        filas += [
            {"fecha": "2026-02-15", "canal": canal, "importe": 100}
        ] * 10
    salida = _salida(
        [("fecha", "fecha"), ("canal", "texto"),
         ("importe", "numero")], filas)
    arranque = componer_arranque(salida)
    perfil = perfilar_salida(salida)
    desglose = next(
        p for p in arranque["definicion"]["piezas"]
        if p["opciones"]["arranque"].get("columna") == "canal")
    datos = calcular_pieza_arranque(desglose, salida, perfil, "ultimo")
    assert datos["extras"]["categorias_sin_datos"] == ["Teléfono", "Tienda"]
    assert "sin datos con el filtro puesto" in datos["resumen"]
    assert "sin datos con el filtro puesto" in datos["extras"]["resumen_corto"]
    # El reparto presente sigue cuadrando: 10+10 filas de 100.
    assert sum(p["y"] for p in datos["puntos"]) == 2000


def test_d12_banner_r_unico_en_dashboard():
    assert 'estado.etapa !== "informes"' in HTML
    assert ".dashboard-banda-r{padding:.28rem .6rem" in HTML
    assert ".dashboard-banda-r .boton{min-height:28px" in HTML


def test_d11_edicion_titulo_y_rombo():
    assert 'title="\' + escapar(pieza.titulo)' in JS
    assert ".dashboard-lienzo.editando .pieza-barra-edicion input{" in HTML
    # D21′ re-QA 0.11.104: fila entera, en tarjetas anchas el
    # título ya no comparte fila con los botones ni se trunca.
    assert "order:-1;flex:1 1 100%" in HTML
    assert ".dashboard-lienzo.editando .indicador-nota{padding-right:1.6rem}" in HTML


def test_version_01104():
    assert 'version = "0.11.106"' in (RAIZ / "pyproject.toml").read_text(
        encoding="utf-8")
    assert '__version__ = "0.11.106"' in (
        RAIZ / "src/etlmaster/__init__.py").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.106" in HTML
