"""Re-QA entera F2 0.11.102: defectos D1-D10 corregidos en 0.11.103.

«Mayor» no suma, borrar/editar no cuelga con confirm nativo,
anuncios veraces con concordancia, conteos del resumen,
procedencia con las filas de la cifra, icono de pantalla completa
que sale, guía que no tapa la destacada ni recorta títulos, banda
sin R en una pantalla con enlace del sistema y sin duplicado,
cortes en oscuro/detalle y perfil que no declara sanas columnas
con descartes. Decisiones de Angel intactas: guía C opaca sin
«Saltar», desplegables opacos, memoria de filtros anunciada y
objetivos ≥24 px. Parcial no es corregido: estos tests fijan la
corrección de Desarrollo; el cierre lo decide la re-QA ciega.
"""

from pathlib import Path

from etlmaster.dashboard_arranque import (
    _avisos_salud,
    calcular_pieza_arranque,
    componer_arranque,
    perfilar_salida,
)
from etlmaster.r_externo import enlace_oficial_r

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


def test_d1_mayor_no_es_la_suma():
    # Constante QA: 40 filas de 100; suma 4.000, mayor 100.
    filas = [
        {"fecha": f"2026-{(i % 12) + 1:02d}-15", "categoria": "A",
         "importe": 100}
        for i in range(40)
    ]
    salida = _salida(
        [("fecha", "fecha"), ("categoria", "texto"),
         ("importe", "numero")], filas)
    arranque = componer_arranque(salida)
    propuesta = next(
        p for p in arranque["propuestas"] if "Mayor" in p["titulo"])
    assert propuesta["pieza"]["opciones"]["arranque"]["agregacion"] == "maximo"
    perfil = perfilar_salida(salida)
    datos = calcular_pieza_arranque(
        propuesta["pieza"], salida, perfil, "todo")
    assert datos["valor"] == 100
    assert datos["valor_formateado"] != "4.000 €"


def test_d2_sin_confirm_nativo_en_dashboard():
    # El confirm nativo bloqueaba el renderer (cuelgue >20 s).
    assert "confirm(" not in JS.replace("confirmarDashboard", "").replace(
        "confirmarSalirSinGuardar", "").replace("sin confirm() nativo", "")
    assert "function confirmarDashboard" in JS
    assert 'id="dialogo-confirmar-dashboard"' in HTML
    assert "async function borrarTodoPanel" in JS
    assert 'confirmarDashboard("Borrar todo"' in JS


def test_d3_anuncio_sin_comparacion_y_concordancia():
    assert "Sin comparación: miras todo el periodo" in JS
    assert '" pieza recalculada"' in JS
    assert '"1 piezas recalculadas"' not in JS
    assert "no se recorta porque su cifra" in JS


def test_d4_conteos_resumen_categorias_y_una_comunidad():
    # Las sin datos cuentan en el total; una sola no es mayor y menor.
    assert "todasCategorias" in JS
    # Corrección 5 F8 G4 p.6: el nivel se compone (comunidad/
    # provincia/municipio), ya no es «comunidad» fijo.
    assert 'singular: "comunidad"' in JS
    assert 'singular: "municipio"' in JS
    assert "la única categoría con datos" in JS
    assert "sin datos)." in JS


def test_d5_procedencia_dice_filas_de_la_cifra():
    # 14 meses, último periodo 22 filas de 282 como en QA.
    filas = []
    for mes in range(1, 13):
        filas += [{"fecha": f"2025-{mes:02d}-15", "categoria": "A",
                   "importe": 10}] * 20
    filas += [{"fecha": "2026-01-15", "categoria": "A", "importe": 10}] * 20
    filas += [{"fecha": "2026-02-15", "categoria": "A", "importe": 10}] * 22
    salida = _salida(
        [("fecha", "fecha"), ("categoria", "texto"),
         ("importe", "numero")], filas)
    assert len(filas) == 282
    arranque = componer_arranque(salida)
    perfil = perfilar_salida(salida)
    pieza = next(
        p for p in arranque["definicion"]["piezas"]
        if p["id"] == "arranque-medida")
    datos = calcular_pieza_arranque(pieza, salida, perfil, "ultimo")
    procedencia = datos["extras"]["procedencia"]
    assert "La cifra sale de 22 filas de las 282 de la salida" in procedencia


def test_d6_icono_completa_sale_sin_reentrar_en_otra():
    assert "ultimaSalidaCompleta" in JS
    assert "Date.now() - ultimaSalidaCompleta < 700" in JS
    assert "enlazadoCompleta" in JS


def test_d7_guia_no_tapa_destacada_y_titulo_entero():
    guia = JS.split("function posicionarGuia")[1].split(
        "function pintarGuia")[0]
    assert "solape(x, y, rect) * 50" in guia  # D7 0.11.105
    # Sin «Saltar»: decisión de Angel intacta.
    assert "data-guia-saltar" not in JS
    assert "padding-top:.22rem" in HTML
    assert "line-height:1.22" in HTML


def test_d8_enlace_r_segun_sistema_y_sin_duplicado():
    assert enlace_oficial_r("win32").endswith("/bin/windows/base/")
    assert enlace_oficial_r("darwin").endswith("/bin/macosx/")
    assert enlace_oficial_r("linux").endswith("/bin/linux/")
    # La banda usa el enlace del servidor y un solo aviso.
    assert "estadoR.enlace_oficial" in JS
    assert "function enlaceROficial" in HTML
    assert "un solo aviso" in HTML
    assert "Todavía falta R" in HTML  # feedback corto en banda


def test_d9_oscuro_y_detalle_sin_cortes():
    assert "min-width:104px" in HTML  # «Oscuro» entero, no «Oscurc»
    assert "fondoContenido" in JS  # subida mide desborde visible
    assert "title=\"' + escapar(textoCelda)" in JS  # nota completa


def test_d10_perfil_no_declara_sanas_columnas_con_descartes():
    # Rota QA: 54 filas limpias de 80, 26 descartadas por fecha/importe.
    filas = [
        {"fecha": f"2026-{(i % 6) + 1:02d}-15", "categoria": "A",
         "importe": 50 + i}
        for i in range(54)
    ]
    salida = _salida(
        [("fecha", "fecha"), ("categoria", "texto"),
         ("importe", "numero")], filas,
        filas_entrada=80, descartadas=26,
        columnas_con_descartes={"fecha": 13, "importe": 13})
    perfil = perfilar_salida(salida)
    columnas = {c["nombre"]: c for c in perfil["columnas"]}
    assert columnas["fecha"]["sana"] is False
    assert columnas["importe"]["sana"] is False
    assert columnas["fecha"]["descartadas"] == 13
    # Utilizables: las cifras del resto se siguen calculando y la
    # alerta roja las declara, no desaparecen en silencio.
    assert columnas["fecha"]["utilizable"] is True
    assert columnas["importe"]["utilizable"] is True
    assert perfil["temporal"] == "fecha"
    assert perfil["medida_principal"] == "importe"
    avisos = _avisos_salud(salida, perfil, "todo", None)
    texto = " ".join(mensaje + detalle for _n, mensaje, detalle in avisos)
    assert "26 de 80 filas descartadas" in texto
    assert "«fecha» (13)" in texto and "«importe» (13)" in texto


def test_dispersion_sin_fecha_no_dice_todo_el_periodo():
    filas = [{"importe": 10 + i, "unidades": i + 1} for i in range(20)]
    salida = _salida(
        [("importe", "numero"), ("unidades", "numero")], filas)
    perfil = perfilar_salida(salida)
    pieza = {
        "id": "disp", "tipo": "grafico", "titulo": "Dispersión",
        "posicion": {"x": 0, "y": 0, "ancho": 6, "alto": 4},
        "opciones": {"arranque": {
            "rol": "dispersion", "salida_id": 1,
            "medida": "importe", "columna": "unidades"}},
        "datos": {},
    }
    datos = calcular_pieza_arranque(pieza, salida, perfil, "todo")
    assert "sin columna temporal no hay periodo" in datos["resumen"]


def test_version_01103():
    assert 'version = "0.11.122"' in (RAIZ / "pyproject.toml").read_text(
        encoding="utf-8")
    assert '__version__ = "0.11.122"' in (
        RAIZ / "src/etlmaster/__init__.py").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.122" in HTML
