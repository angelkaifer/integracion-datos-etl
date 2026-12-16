"""Regresión QA ciega F1 Dashboard, iteración 3 (defectos D1-D7).

D1/D4/D6 se prueban contra la validación y el servicio reales;
D2/D3/D5/D7 contra el JS/CSS servidos, con la sonda UI de la app
real en la evidencia de cierre (evidencia-cierre-iter3/cierre-*).
"""

from pathlib import Path

import pytest

from etlmaster.aplicacion import Servicio
from etlmaster.dashboard_paneles import definicion_desde_plantilla, validar_definicion
from etlmaster.persistencia import crear_repositorio

RAIZ = Path(__file__).resolve().parents[1]
DASHBOARD_JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(encoding="utf-8")
INTERFAZ = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")


def _indicador(formato, moneda="EUR"):
    return {
        "piezas": [
            {
                "id": "ind",
                "tipo": "indicador",
                "titulo": "Ventas",
                "posicion": {"x": 0, "y": 0, "ancho": 4, "alto": 3},
                "datos": {
                    "valor": 42,
                    "valor_anterior": 21,
                    "formato": formato,
                    "moneda": moneda,
                },
            }
        ]
    }


@pytest.mark.parametrize(
    ("formato", "formateado"),
    [("numero", "42,00"), ("porcentaje", "42,0 %"), ("moneda", "42,00 €")],
)
def test_d1_modificar_indicador_no_lo_destruye(formato, formateado):
    pieza = validar_definicion(_indicador(formato))["piezas"][0]
    assert pieza["tipo"] == "indicador"
    assert pieza["datos"]["valor"] == 42
    assert pieza["datos"]["valor_formateado"] == formateado
    assert not pieza["datos"].get("aviso")
    # El diálogo solo manda la moneda con formato moneda.
    assert 'moneda: formato === "moneda" ? "EUR" : null' in DASHBOARD_JS


def test_d4_plantillas_cumplen_su_descripcion():
    resumen = definicion_desde_plantilla("resumen")["piezas"]
    tipos = [p["tipo"] for p in resumen]
    assert tipos.count("indicador") >= 3  # cifras con comparación
    assert "grafico" in tipos  # tendencia
    assert "tabla" in tipos  # detalle
    assert max(p["posicion"]["y"] + p["posicion"]["alto"] for p in resumen) <= 7

    historia = definicion_desde_plantilla("historia")["piezas"]
    titulos = [p["titulo"] for p in historia]
    assert titulos[:4] == ["1 · Qué pasó", "2 · Por qué", "3 · Qué mirar", "4 · El detalle"]
    assert any(p["tipo"] == "tabla" for p in historia)

    mando = definicion_desde_plantilla("mando")["piezas"]
    assert [p["tipo"] for p in mando[:3]] == ["alerta"] * 3
    assert {p["datos"]["nivel"] for p in mando[:3]} == {"verde", "ambar", "rojo"}
    assert any(p["tipo"] == "indicador" for p in mando)
    for piezas in (resumen, historia, mando):
        assert all(not p["datos"].get("aviso") for p in piezas)


def test_d6_bloqueada_no_se_borra_en_servidor(tmp_path):
    servicio = Servicio(crear_repositorio(f"sqlite:///{tmp_path}/iter3.db"))
    proyecto = servicio.crear_proyecto("Tienda")["id"]
    panel = servicio.crear_panel_dashboard(proyecto, plantilla="resumen")
    definicion = panel["definicion"]
    definicion["piezas"][0]["bloqueada"] = True
    servicio.guardar_panel_dashboard(proyecto, panel["id"], definicion=definicion)
    sin_bloqueada = {
        **definicion,
        "piezas": [p for p in definicion["piezas"] if not p["bloqueada"]],
    }
    with pytest.raises(ValueError, match="no la borra"):
        servicio.guardar_panel_dashboard(proyecto, panel["id"], definicion=sin_bloqueada)
    # Desbloquear y borrar en el mismo guardado sí vale.
    desbloqueada = {
        **definicion,
        "piezas": [{**p, "bloqueada": False} for p in definicion["piezas"]],
    }
    servicio.guardar_panel_dashboard(proyecto, panel["id"], definicion=desbloqueada)
    guardado = servicio.guardar_panel_dashboard(proyecto, panel["id"], definicion=sin_bloqueada)
    assert len(guardado["definicion"]["piezas"]) == len(sin_bloqueada["piezas"])
    # La UI desactiva «Quitar» y Supr respeta el bloqueo.
    assert 'disabled title="Bloqueada: desbloquéala primero para quitarla"' in DASHBOARD_JS
    assert "elegida.bloqueada" in DASHBOARD_JS


def test_d2_filtros_segun_tipo_en_la_barra():
    assert 'datos.tipo_filtro === "rango"' in DASHBOARD_JS
    assert "data-filtro-rango-desde" in DASHBOARD_JS
    assert "data-filtro-rango-hasta" in DASHBOARD_JS
    assert 'datos.tipo_filtro === "categoria"' in DASHBOARD_JS
    assert 'type="checkbox" data-filtro-categoria' in DASHBOARD_JS
    # La selección de categoría se guarda como lista o null (todas).
    assert "marcadas.length ? marcadas : null" in DASHBOARD_JS


def test_d7_filtro_roto_ensena_su_aviso_en_la_barra():
    assert 'class="filtro-aviso" role="alert"' in DASHBOARD_JS
    assert "datos.aviso" in DASHBOARD_JS.split("function pintarFiltros")[1]


def test_d3_grafico_sigue_zoom_y_hueco():
    assert ".pieza-grafico{height:260px" not in INTERFAZ
    assert ".pieza-grafico{flex:1" in INTERFAZ
    assert "height:calc(260px * var(--zoom-panel,1))" in INTERFAZ
    assert "fontSize: Math.round(12 * (definicion().zoom || 1))" in DASHBOARD_JS


def test_d5_una_pantalla_declarada_si_el_panel_crece():
    assert 'id="dashboard-una-pantalla"' in INTERFAZ
    assert "declararUnaPantalla(zona)" in DASHBOARD_JS
    assert "Panel largo: crece más de una pantalla" in DASHBOARD_JS
    assert "libertad de composición" in DASHBOARD_JS


def test_d7_aviso_de_filtro_sobrevive_al_reguardado():
    filtro = {
        "id": "fmal",
        "tipo": "filtro",
        "titulo": "Filtro roto",
        "posicion": {"x": 9, "y": 0, "ancho": 3, "alto": 2},
        "datos": {
            "tipo_filtro": "periodo",
            "opciones": [{"valor": "30d", "etiqueta": "Últimos 30 días"}],
            "seleccion": None,
            "afectadas": ["no-esta"],
        },
    }
    indicador = {
        "id": "ind",
        "tipo": "indicador",
        "titulo": "Ventas",
        "posicion": {"x": 0, "y": 0, "ancho": 4, "alto": 3},
        "datos": {"valor": 1, "valor_anterior": 0},
    }
    primera = validar_definicion({"piezas": [indicador], "filtros": [filtro]})
    assert primera["filtros"][0]["datos"]["motivo"] == "afectada_inexistente"
    segunda = validar_definicion(primera)
    assert segunda["filtros"][0]["datos"]["motivo"] == "afectada_inexistente"
    assert "no están en el dashboard" in segunda["filtros"][0]["datos"]["texto"]
