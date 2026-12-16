"""Regresión QA ciega F1 Dashboard, iteración 2 (defectos D1-D6).

D4 y la observación de ids se prueban contra la validación real del
panel; D1/D2/D3/D5/D6 contra el JS servido, con la sonda UI de la app
real en la evidencia de cierre (evidencia-cierre-iter2/cierre-*).
"""

import json
from pathlib import Path

from etlmaster.dashboard_paneles import (
    definicion_desde_plantilla,
    definicion_para_otro_proyecto,
    validar_definicion,
)

RAIZ = Path(__file__).resolve().parents[1]
DASHBOARD_JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(encoding="utf-8")


def _indicador(id_pieza="ind"):
    return {
        "id": id_pieza,
        "tipo": "indicador",
        "titulo": "Ventas",
        "posicion": {"x": 0, "y": 0, "ancho": 4, "alto": 3},
        "datos": {"valor": 10, "valor_anterior": 5},
    }


def _filtro(afectadas, id_filtro="f-cat"):
    return {
        "id": id_filtro,
        "tipo": "filtro",
        "titulo": "Canal",
        "posicion": {"x": 0, "y": 0, "ancho": 3, "alto": 2},
        "datos": {
            "tipo_filtro": "categoria",
            "opciones": [
                {"valor": "tienda", "etiqueta": "Tienda"},
                {"valor": "web", "etiqueta": "Web"},
            ],
            "seleccion": ["web"],
            "afectadas": afectadas,
        },
    }


def test_d4_filtro_con_afectadas_conserva_tipo_opciones_y_seleccion():
    definicion = validar_definicion({"piezas": [_indicador()], "filtros": [_filtro(["ind"])]})
    filtro = definicion["filtros"][0]
    assert filtro["tipo"] == "filtro"
    assert filtro["datos"]["tipo_filtro"] == "categoria"
    assert filtro["datos"]["afectadas"] == ["ind"]
    assert filtro["datos"]["seleccion"] == ["web"]
    assert [o["valor"] for o in filtro["datos"]["opciones"]] == ["tienda", "web"]
    # Y al copiar a otro proyecto nace como categoría, no periodo genérico.
    copia = definicion_para_otro_proyecto(definicion)
    assert copia["filtros"][0]["datos"]["tipo_filtro"] == "categoria"
    assert copia["filtros"][0]["datos"]["seleccion"] is None


def test_d4_filtro_con_afectada_inexistente_sigue_siendo_aviso():
    definicion = validar_definicion({"piezas": [_indicador()], "filtros": [_filtro(["no-esta"])]})
    filtro = definicion["filtros"][0]
    assert filtro["datos"]["aviso"] is True
    assert filtro["datos"]["motivo"] == "afectada_inexistente"


def test_d4_filtro_como_pieza_con_afectadas_tambien():
    definicion = validar_definicion(
        {
            "piezas": [
                _indicador(),
                {**_filtro(["ind"]), "posicion": {"x": 4, "y": 0, "ancho": 3, "alto": 2}},
            ]
        }
    )
    filtro = definicion["piezas"][1]
    assert filtro["tipo"] == "filtro"
    assert filtro["datos"]["afectadas"] == ["ind"]


def test_observacion_copia_a_otro_proyecto_regenera_ids():
    definicion = validar_definicion(
        {
            "piezas": [_indicador("SECRETOID777")],
            "filtros": [_filtro(["SECRETOID777"], id_filtro="SECRETOFILTRO777")],
        }
    )
    copia = definicion_para_otro_proyecto(definicion)
    texto = json.dumps(copia, ensure_ascii=False)
    assert "SECRETO" not in texto
    assert copia["piezas"][0]["id"] == "pieza-1"
    assert copia["filtros"][0]["id"] == "filtro-1"


def test_d3_plantilla_historia_trae_los_cuatro_capitulos():
    definicion = definicion_desde_plantilla("historia")
    titulos = [p["titulo"] for p in definicion["piezas"]]
    assert titulos[:4] == ["1 · Qué pasó", "2 · Por qué", "3 · Qué mirar", "4 · El detalle"]
    # El agrupado en capítulos conserva capítulos sin piezas detrás.
    assert "deCapitulo" in DASHBOARD_JS
    assert "actual.deCapitulo || actual.piezas.length" in DASHBOARD_JS


def test_d6_inspector_solo_al_editar_en_taller():
    assert 'definicion().modo_vista === "taller" && PD.editando' in DASHBOARD_JS


def test_d5_grafico_sigue_el_cambio_de_tema():
    assert "MutationObserver" in DASHBOARD_JS
    assert 'attributeFilter: ["data-tema", "data-tema-efectivo"]' in DASHBOARD_JS
    bloque = DASHBOARD_JS.split("MutationObserver")[1]
    assert "pintarGraficos()" in bloque


def test_d1_panel_activo_ligado_a_su_proyecto():
    assert "proyectoId: null" in DASHBOARD_JS
    assert "const cambioProyecto = PD.proyectoId !== estado.proyectoId;" in DASHBOARD_JS
    assert "PD.proyectoId = estado.proyectoId;" in DASHBOARD_JS


def test_d2_editar_mientras_duplicar_espera_no_se_pierde():
    assert "fusionarEdiciones" in DASHBOARD_JS
    assert "adoptarRespuestaServidor" in DASHBOARD_JS
    # El vaciado repite hasta que no queda nada pendiente ni en cola.
    assert "if (!PD.pendientes.size && PD.colaGuardado === cola) return true;" in DASHBOARD_JS
