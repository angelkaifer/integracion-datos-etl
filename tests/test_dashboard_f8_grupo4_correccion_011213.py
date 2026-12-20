"""Corrección 1 F8 Grupo 4 tras QA ciega 0.11.212
(8 cumple / 11 parcial / 1 defecto; NVDA/Windows aparte).

Fija las correcciones de código de los parciales 1,2,3,5,6,
9,10,11,13,14,19 y el defecto 20 sin romper los 8 cumple.
El recorrido en app real va en el informe de corrección y la
re-QA ciega entera posterior es separada (sin declarar 0/0/0).
"""
from pathlib import Path

from etlmaster import __version__
from etlmaster.dashboard_exportacion_html import _conclusion_grafico

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(
    encoding="utf-8")

PIEZA = {"titulo": "Importe por provincia", "cifra": {"moneda": "EUR"}}


def test_version_011213():
    assert __version__ == "0.11.263"
    assert "dashboard.js?v=0.11.263" in HTML


def test_resumen_empates_completos():
    datos = {"tipo_grafico": "barras", "puntos": [
        {"x": "Málaga", "y": 1500}, {"x": "Granada", "y": 1500},
        {"x": "Sevilla", "y": 1250}, {"x": "Córdoba", "y": 1250}]}
    texto = _conclusion_grafico(PIEZA, datos)
    assert "Málaga y Granada empatan como mayor (1.500 € cada una)" in texto
    assert "Sevilla y Córdoba empatan como menor (1.250 € cada una)" in texto
    # Espejo en el lienzo.
    assert "empatan como " in JS and "Todas empatan: " in JS


def test_resumen_dispersion_en_llano():
    datos = {"tipo_grafico": "dispersion", "columna_x": "coste",
             "columna_y": "importe",
             "puntos": [{"x": i / 10, "y": i} for i in range(1, 41)]}
    texto = _conclusion_grafico(PIEZA, datos)
    assert texto.startswith("40 puntos, uno por fila: coste entre")
    assert "tiende a ser mayor" in texto
    assert "categorías" not in texto
    assert ", uno por fila" in JS and "relación clara" in JS


def test_resumen_linea_y_anillo_con_empates():
    datos = {"tipo_grafico": "linea", "puntos": [
        {"x": "ene", "y": 503}, {"x": "mar", "y": 520},
        {"x": "abr", "y": 520}, {"x": "dic", "y": 345}]}
    assert "máximo 520 € en mar y abr" in _conclusion_grafico(PIEZA, datos)
    datos = {"tipo_grafico": "anillo", "puntos": [
        {"x": "A", "y": 10}, {"x": "B", "y": 10}, {"x": "C", "y": 5}]}
    assert "A y B empatan en cabeza" in _conclusion_grafico(PIEZA, datos)


def test_enter_activa_botones_igual_que_espacio():
    assert 'evento.key !== "Enter"' in HTML
    assert 'activo.tagName !== "BUTTON"' in HTML
    assert "activo.click()" in HTML
    # Respeta a quien ya maneja Enter (cruces/categorías).
    assert "evento.defaultPrevented" in HTML


def test_nombres_con_contexto():
    assert 'aria-label="Modificar «' in JS
    assert 'aria-label="Duplicar «' in JS
    assert 'aria-label="Quitar «' in JS
    assert "Añadir la propuesta «" in JS
    assert "Quitar la propuesta «" in JS
    assert "en «\" + escapar(piezaFilas.titulo)" in JS
    assert "nombreFiltro" in JS  # dos «Periodo» se distinguen
    assert "ordenable.titulo" in JS  # Ordenar por… en «pieza»
    # Calor no anuncia 0 € falso: la cifra es extras.valor.
    assert 'datos.tipo_grafico === "mapa_calor"' in JS
    assert "punto.extras && punto.extras.valor" in JS
    # Proyectos: ejemplos con su camino.
    assert "Partir con un ejemplo: Limpiar el Excel" in HTML
    assert "Partir con un ejemplo: Juntar dos archivos" in HTML
    assert "Partir con un ejemplo: Un gráfico" in HTML


def test_proyectos_h1_antes_que_h2():
    assert 'seccion.appendChild(calidad)' in HTML


def test_foco_flotantes_y_dialogos():
    assert "atraparTabEn" in JS
    assert "PD.menuAbiertoId" in JS and "tabularSinSaltoEn(menu, evento)" in JS
    assert 'dialogo-exportar-panel").addEventListener("keydown"' in JS
    # Exportar nace en el formato elegido, visible.
    assert 'input[name="exportar-formato"]:checked' in JS
    # Tras crear aviso F6 el foco no queda en BODY.
    assert "dialogoAviso.open" in JS
    # Título con foco programático visible y Salir fijo.
    assert '[tabindex="-1"]:focus{outline:3px' in HTML
    assert ".boton-salir-completa{\n  position:fixed" in HTML


def test_error_rango_y_anuncios_sin_goteo():
    # «abc» se ve al pasar al otro campo y el foco va al error.
    assert "mensajeErrorRango" in JS
    assert 'tabindex="-1" id="' in JS
    assert 'enfocarVisible(cajaError)' in JS
    # Una sola región para el error y para «De la vez anterior».
    assert "anunciar(completo)" not in JS
    assert 'aviso-filtros-persistidos" role="status"' not in JS
    # Estados visuales sin región viva: sin goteo Guardando/Guardado.
    assert 'id="dashboard-guardado" role="status"' not in HTML
    assert 'id="dashboard-estado-sesion" role="status"' not in HTML
    assert 'id="exportar-estado" role="status"' not in HTML
    # Recálculo anuncia el resultado, no el «Actualizando…».
    assert 'anunciar("Actualizando "' not in JS


def test_reflujo_objetivos_y_pieza_estrecha():
    assert "container-type:inline-size" in HTML
    assert "@container (max-width:320px)" in HTML
    assert "min-width:24px;min-height:24px" in HTML
    assert "#etapa-informes .barra-dashboard .boton," in HTML
    # Migas del mapa en flujo, no sobre el aviso de fuente tarde.
    assert ".dashboard-lienzo.compacto .mapa-migas{\n  position:static" in HTML
    # 320 px: etapas envuelven sin scroll horizontal encubierto y
    # los avisos inferiores van en flujo, sin tapar contenido.
    assert "body:has(#etapa-informes.visible) nav.etapas{" in HTML
    assert "#mensaje-informes.exito,#mensaje-informes.fallo," in HTML


def test_declaracion_accesibilidad_en_el_producto():
    assert 'id="declaracion-accesibilidad"' in HTML
    assert "Declaración de accesibilidad (alcance y huecos)" in HTML
    assert "Proyectos → Dashboard" in HTML
    assert "HTML congelado" in HTML
    assert "NVDA en Windows" in HTML
    assert "no se da por escuchado" in HTML
    assert "fuera del alcance" in HTML
    # Enlazada desde el Dashboard.
    assert 'id="dashboard-accesibilidad"' in HTML
    assert "abrirDeclaracionAccesibilidad" in JS
