"""Grupo 6 F2: accesibilidad y verificación, G6A (0.11.96).

F2-22 canvas con rol/etiqueta/resumen y cifras exactas, títulos
H1-H2-H3 sin saltos, foco visible grueso; T7 estado sin R en
entorno separado simulando la detección por PATH/env sin
desinstalar nada; observados desde/hasta con medida y
concordancia semana/mes/año. La QA ciega la hace otro; aquí
solo dirigidos.
"""

from pathlib import Path

import pytest

from etlmaster import __version__
from etlmaster.dashboard_arranque import _aviso_periodo_parcial, componer_arranque
from etlmaster.r_externo import ENLACE_OFICIAL_R, MotorRscript

RAIZ = Path(__file__).resolve().parent.parent
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(encoding="utf-8")
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")


def test_version_grupo6():
    assert __version__ == "0.11.118"


@pytest.mark.parametrize(
    ("granularidad", "hasta", "esperado", "fin"),
    [
        # Miércoles 16/12/2026: la semana termina el domingo 20.
        ("semana", "2026-12-16", "la semana termina el 20/12/2026", "semana del 14/12"),
        ("mes", "2026-12-16", "el mes termina el 31/12/2026", "dic 2026"),
        ("ano", "2026-06-15", "el año termina el 31/12/2026", "2026"),
    ],
)
def test_periodo_incompleto_concordancia_semana_mes_ano(
    granularidad, hasta, esperado, fin
):
    perfil = {
        "rango_tiempo": {
            "desde": "2025-01-01",
            "hasta": hasta,
            "granularidad_comparacion": granularidad,
        }
    }
    aviso = _aviso_periodo_parcial(perfil, "ultimo")
    assert aviso is not None
    assert esperado in aviso
    assert fin in aviso
    assert "el semana" not in aviso
    assert "la mes" not in aviso
    assert "la año" not in aviso


def test_sin_r_por_path_y_datos_dir_vacios(tmp_path, monkeypatch):
    """T7 sin desinstalar: PATH sin Rscript + datos_dir vacío.

    La detección real no encuentra candidato y el estado dice en
    llano que el dashboard funciona sin R, con enlace oficial y
    «Comprobar R» (la tarjeta de Ajustes pinta este estado).
    """
    vacio = tmp_path / "sin-r-en-path"
    vacio.mkdir()
    monkeypatch.setenv("PATH", str(vacio))
    motor = MotorRscript(datos_dir=tmp_path / "datos", contenedor=False)
    assert motor.candidatos_rscript() == []
    estado = motor.estado()
    assert estado["disponible"] is False
    assert estado["estado"] == "no_encontrado"
    assert estado["arreglo"] == "descargar_r"
    assert estado["enlace_oficial"] == ENLACE_OFICIAL_R
    assert "dashboard funciona perfecto sin R" in estado["mensaje"]
    assert "Comprobar R" in estado["mensaje"]
    assert estado["instalacion_automatica"] is False


def test_sin_r_ruta_configurada_mala_no_tapa_con_otro(tmp_path, monkeypatch):
    """ETLMASTER_RSCRIPT mal puesto: se dice, no se busca otro R."""
    monkeypatch.setenv("PATH", str(tmp_path))
    motor = MotorRscript(
        rscript_path=str(tmp_path / "no-existe" / "Rscript"),
        datos_dir=tmp_path / "datos",
        contenedor=False,
    )
    assert motor.candidatos_rscript() == []
    estado = motor.estado()
    assert estado["disponible"] is False
    assert "ETLMASTER_RSCRIPT" in estado["mensaje"]
    assert "dashboard funciona perfecto sin R" in estado["mensaje"]


def test_dashboard_compone_sin_r():
    """El arranque del dashboard no necesita R para componer."""
    filas = [
        {
            "fecha": f"2026-{i % 6 + 1:02d}-15",
            "importe": 100 + i,
            "canal": ["tienda", "web"][i % 2],
        }
        for i in range(24)
    ]
    salida = {
        "id": "s1",
        "nombre": "Ventas",
        "columnas": [
            {"nombre": n, "tipo": t}
            for n, t in [("fecha", "fecha"), ("importe", "numero"), ("canal", "texto")]
        ],
        "filas": filas,
        "num_filas": len(filas),
        "completo": True,
        "estado_datos": {"codigo": "actual", "etiqueta": "al día"},
    }
    arranque = componer_arranque(salida)
    assert arranque["hay_datos"] is True
    tipos = {pieza["tipo"] for pieza in arranque["definicion"]["piezas"]}
    assert "indicador" in tipos
    assert "grafico" in tipos


def test_g6a_titulos_h1_h2_h3_sin_saltos():
    assert "<h1>Tu panel de resultados</h1>" in HTML
    # H2 panel (solo lector) antes de las piezas H3, en los tres
    # caminos del lienzo: blanco, historia y rejilla.
    assert JS.count("tituloPanelHtml") >= 4
    assert "'<h2 class=\"solo-lector\">Panel «'" in JS
    assert "'<div class=\"pieza-cabecera\"><h3>' + escapar(tituloVisible)" in JS
    assert "<h4>En detalle</h4>" in JS
    # Guía y propuestas nacen antes del lienzo: H2, no H3.
    assert "'<h2 tabindex=\"-1\" data-guia-titulo>'" in JS
    assert '"<h2>Propuestas según tus datos</h2>"' in JS
    assert '"<h3>Propuestas según tus datos</h3>"' not in JS


def test_g6a_foco_visible_grueso_no_tapado():
    assert "#etapa-informes :focus-visible{outline:4px solid var(--aviso)" in HTML
    # --aviso claro es el ámbar oscuro de la maqueta G6A.
    assert "--aviso:#92400e" in HTML
    # Inset en pieza/tabla/lista: overflow:hidden no lo recorta.
    assert "#etapa-informes .pieza-dashboard:focus-visible" in HTML
    assert "outline-offset:-4px" in HTML
    assert "scroll-margin:5rem" in HTML


def test_g6a_canvas_rol_etiqueta_resumen_y_cifras_exactas():
    # Resumen textual visible con conclusión y botón a la tabla.
    assert "Resumen del gráfico:</strong>" in JS
    assert "function conclusionGrafico" in JS
    assert "function resumenGraficoHtml" in JS
    assert "data-cifras-exactas" in JS
    assert "Ver cifras exactas en tabla" in JS
    # El botón abre la procedencia con la tabla exacta (grupo 5).
    assert "abrirProcedencia(boton.dataset.cifrasExactas, boton)" in JS
    # Etiqueta con título + resumen + dónde están las cifras.
    assert "function etiquetaGrafico" in JS
    assert "Las cifras exactas están en la tabla" in JS
    # Rol/etiqueta en el canvas real de ECharts, sin duplicado.
    assert 'lienzo.setAttribute("role", "img")' in JS
    assert 'lienzo.setAttribute("aria-label"' in JS
    assert 'lienzo.setAttribute("aria-describedby", "resumen-grafico-"' in JS
    assert 'nodo.removeAttribute("role")' in JS
    # Resumen sin truncar.
    assert ".dashboard-lienzo .resumen-grafico" in HTML
    assert "white-space:normal" in HTML.split(".dashboard-lienzo .resumen-grafico")[1][:300]


def test_desde_hasta_nombran_la_medida():
    # Etiqueta leída y aria-label con la medida real (título del
    # filtro = medida llana), grupo con nombre y errores iguales.
    assert "' <label><span class=\"solo-lector\">' + escapar(filtro.titulo) +" in JS
    assert "aria-label=\"' + escapar(filtro.titulo) + ' desde\"" in JS
    assert "aria-label=\"' + escapar(filtro.titulo) + ' hasta\"" in JS
    assert 'role="group" aria-label="Filtro por ' in JS
    assert 'titulo + " desde: «"' in JS
    assert 'titulo + " hasta: «"' in JS
