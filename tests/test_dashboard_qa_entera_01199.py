"""Re-QA entera F2 0.11.98: 9 parciales + 2 observados en 0.11.99.

Parcial no es corregido: estos tests fijan la corrección de
Desarrollo; el cierre lo decide la QA ciega entera. La evidencia
visual (1366×768 con R listo, el caso QA) va en capturas.
"""

from pathlib import Path

from etlmaster.aplicacion import _miles
from etlmaster.dashboard_arranque import (
    componer_arranque,
    perfilar_salida,
    refrescar_filtro_periodo,
)
from etlmaster.dashboard_paneles import validar_definicion

RAIZ = Path(__file__).resolve().parents[1]
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(encoding="utf-8")
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")


def _salida(filas_extra=0):
    filas = [
        {
            "fecha": f"2026-{i % 12 + 1:02d}-15",
            "categoria": "Hogar" if i % 2 else "Ocio",
            "importe": 100 + i,
        }
        for i in range(60 + filas_extra)
    ]
    return {
        "id": "s1",
        "nombre": "Ventas QA",
        "columnas": [
            {"nombre": "fecha", "tipo": "fecha"},
            {"nombre": "categoria", "tipo": "texto"},
            {"nombre": "importe", "tipo": "numero"},
        ],
        "filas": filas,
        "num_filas": len(filas),
        "completo": True,
        "estado_datos": {"codigo": "actual", "etiqueta": "Al día"},
    }


def test_extra_compacto_siempre_que_la_celda_no_es_completa():
    # Causa raíz QA: celda 57 (1366×768 sin banda R) no era
    # compacta y el contenido no compacto se cortaba.
    assert "function celdaEsCompacta(celda)" in JS
    assert "return celda < techoCeldaLienzo() || celda <= 56;" in JS
    assert "celda <= 56" not in JS.replace(
        "return celda < techoCeldaLienzo() || celda <= 56;", "")
    # Reserva de pie y top absoluto (salir de edición desplazado).
    assert "const RESERVA_PIE_LIENZO = 20;" in JS
    assert JS.count("window.scrollY") >= 2
    # Aviso «Panel largo» recalculado tras asentar el layout.
    assert "requestAnimationFrame(() => declararUnaPantalla(zona));" in JS


def test_f2_13_desglose_mas_de_6_en_dos_columnas_siempre():
    capa = HTML.split("Re-QA entera F2 0.11.99")[1]
    assert ".dashboard-lienzo .desglose-lista.dos-columnas{" in capa
    assert "grid-template-columns:1fr 1fr" in capa


def test_f2_22_leyenda_y_botones_pequenos_minimo_24px():
    capa = HTML.split("Re-QA entera F2 0.11.99")[1]
    for selector in (
        ".dashboard-lienzo.compacto .desglose-fila",
        ".dashboard-lienzo.compacto .anillo-fila",
        ".dashboard-lienzo.compacto .mapa-fila .boton",
        ".dashboard-lienzo.compacto .mapa-migas .boton",
        ".dashboard-lienzo.compacto .boton-cifras-exactas",
    ):
        assert selector in capa, selector
    assert "min-height:24px" in capa


def test_f2_21_ayuda_dashboard_visible_y_con_su_tema():
    # ⓘ visible en la barra del Dashboard, tema Dashboard; el
    # título oculto ya no lleva un botón invisible enfocable.
    assert 'class="ayuda-info ayuda-dashboard"' in HTML
    assert 'data-ayuda-titulo="Dashboard"' in HTML
    titulo = HTML.split("<h1>Tu panel de resultados</h1>")[1].split("</div>")[0]
    assert "ayuda-info" not in titulo
    # La ayuda de Proyectos sigue en Proyectos.
    assert 'data-ayuda-titulo="Calidad de datos del proyecto"' in HTML


def test_t4_persistencia_reanunciada_al_volver_y_autosave_dicho():
    assert "function alEntrarDashboard()" in JS
    assert "PD.avisoFiltrosVisto = null;" in JS
    assert "PanelDashboard.alEntrarDashboard();" in HTML
    assert "De la vez anterior (guardado automático): " in JS
    assert "Guardado automático de filtros · " in JS
    # Periodo «todo» cambiado y buscador del detalle se anuncian.
    assert "datos.seleccion_inicial" in JS
    assert "buscador del detalle «" in JS
    # Quitar filtros limpia buscador/orden y sus totales.
    assert "estadoDetalle.totalesBusqueda = undefined;" in JS


def test_t4_seleccion_inicial_en_contrato_y_arranque():
    arranque = componer_arranque(_salida())
    filtro = next(
        f for f in arranque["definicion"]["filtros"]
        if f["datos"]["tipo_filtro"] == "periodo"
    )
    assert filtro["datos"]["seleccion_inicial"] == "ultimo"
    # La definición con la clave valida contra el contrato cerrado.
    validar_definicion(arranque["definicion"])
    # Pocas nace en «Todo» y esa es su selección inicial.
    salida_pocas = _salida()
    salida_pocas["filas"] = salida_pocas["filas"][:5]
    salida_pocas["num_filas"] = 5
    arranque_pocas = componer_arranque(salida_pocas)
    filtro_pocas = next(
        f for f in arranque_pocas["definicion"]["filtros"]
        if f["datos"]["tipo_filtro"] == "periodo"
    )
    assert filtro_pocas["datos"]["seleccion"] == "todo"
    assert filtro_pocas["datos"]["seleccion_inicial"] == "todo"
    validar_definicion(arranque_pocas["definicion"])


def test_t4_panel_viejo_sin_seleccion_inicial_se_reconstruye():
    salida = _salida()
    salida["filas"] = salida["filas"][:5]
    salida["num_filas"] = 5
    perfil = perfilar_salida(salida)
    filtro = {
        "id": "arranque-periodo",
        "datos": {
            "tipo_filtro": "periodo",
            "seleccion": "todo",
            "opciones": [],
            "avisos": [],
        },
    }
    refrescar_filtro_periodo(filtro, perfil)
    assert filtro["datos"]["seleccion_inicial"] == "todo"


def test_observado_separador_de_miles_en_proyectos():
    assert _miles(100000) == "100.000"
    assert _miles(242) == "242"
    # plural() de la interfaz agrupa igual que el Dashboard.
    assert 'Number(n).toLocaleString("es-ES")' in HTML
    aplicacion = (RAIZ / "src/etlmaster/aplicacion.py").read_text(
        encoding="utf-8")
    assert "_miles(total_filas_fuentes)" in aplicacion
    assert "_miles(filas_salida)" in aplicacion


def test_observado_esc_cierra_el_catalogo():
    escape = JS.split('if (evento.key === "Escape") {')[1].split(
        "const procedencia")[0]
    assert "#dialogo-catalogo-dashboard[open]" in escape
    assert "dialogoAbierto.close();" in escape
    assert "evento.preventDefault();" in escape
