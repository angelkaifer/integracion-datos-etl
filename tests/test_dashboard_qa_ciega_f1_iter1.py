"""Regresión QA ciega F1 Dashboard, iteración 1 (defectos D1-D9).

D1/D2 se prueban ejecutando el segmento real de guardado de
dashboard.js (sonda_carrera_autosave.mjs, casos D1 y D2); D4/D5/D6
contra el servicio y la API reales; D3/D7/D8/D9 y los parciales
visuales contra el JS/CSS servidos, con captura de la app real en la
evidencia de cierre.
"""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.dashboard_paneles import (
    definicion_para_otro_proyecto,
    definicion_por_defecto,
    validar_definicion,
)
from etlmaster.persistencia import crear_repositorio

RAIZ = Path(__file__).resolve().parents[1]
INTERFAZ = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
DASHBOARD_JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(encoding="utf-8")


@pytest.fixture()
def servicio(tmp_path):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/qa-f1.db")
    return Servicio(repo)


def _pieza(id_pieza, titulo="Pieza", x=0, y=0, bloqueada=False, tipo="texto", datos=None):
    return {
        "id": id_pieza,
        "tipo": tipo,
        "titulo": titulo,
        "posicion": {"x": x, "y": y, "ancho": 6, "alto": 2},
        "bloqueada": bloqueada,
        "datos": datos if datos is not None else {"texto": "hola"},
    }


def test_d4_copiar_otro_proyecto_sin_titulos_ni_filtros_con_datos(servicio):
    definicion = validar_definicion(
        {
            "piezas": [
                _pieza(
                    "a",
                    titulo="Ventas 999.999 € de Cliente Secreto SA",
                    tipo="indicador",
                    datos={"valor": 999999, "valor_anterior": 1},
                )
            ],
            "filtros": [
                {
                    "id": "f1",
                    "tipo": "filtro",
                    "titulo": "Cliente Secreto SA",
                    "posicion": {"x": 0, "y": 0, "ancho": 3, "alto": 2},
                    "datos": {
                        "tipo_filtro": "categoria",
                        "opciones": [
                            {"valor": "Cliente Secreto SA", "etiqueta": "Cliente Secreto SA"}
                        ],
                        "seleccion": ["Cliente Secreto SA"],
                    },
                }
            ],
        }
    )
    copia = definicion_para_otro_proyecto(definicion)
    texto = json.dumps(copia, ensure_ascii=False)
    assert "999" not in texto
    assert "Secreto" not in texto
    assert copia["piezas"][0]["titulo"] == "Cifra importante 1"
    filtro = copia["filtros"][0]
    assert filtro["tipo"] == "filtro"
    assert filtro["datos"]["seleccion"] is None
    assert filtro["datos"]["opciones"] == [
        {"valor": "sin-opciones", "etiqueta": "Sin opciones todavía"}
    ]
    # Y el nombre del panel tampoco viaja.
    origen = servicio.crear_proyecto("Origen")["id"]
    destino = servicio.crear_proyecto("Destino")["id"]
    panel = servicio.crear_panel_dashboard(origen, nombre="Ventas 999.999 €", definicion=definicion)
    copiado = servicio.copiar_panel_a_proyecto(origen, panel["id"], destino)
    assert copiado["nombre"] == "Panel copiado"
    assert "999" not in json.dumps(copiado, ensure_ascii=False)


def test_d5_servidor_no_mueve_bloqueadas(servicio):
    # Dos bloqueadas solapadas: error llano, no mover una en silencio.
    with pytest.raises(ValueError, match="bloqueada"):
        validar_definicion({"piezas": [_pieza("a", bloqueada=True), _pieza("b", bloqueada=True)]})
    # La libre sobre la bloqueada se aparta; la bloqueada queda.
    definicion = validar_definicion({"piezas": [_pieza("a", bloqueada=True), _pieza("b")]})
    posiciones = {p["id"]: p["posicion"] for p in definicion["piezas"]}
    assert posiciones["a"]["y"] == 0
    assert posiciones["b"]["y"] >= 2
    # Un guardado que desplaza la bloqueada se rechaza.
    proyecto = servicio.crear_proyecto("Tienda")["id"]
    panel = servicio.crear_panel_dashboard(proyecto, definicion=definicion)
    movida = json.loads(json.dumps(panel["definicion"]))
    for pieza in movida["piezas"]:
        if pieza["id"] == "a":
            pieza["posicion"] = {"x": 6, "y": 10, "ancho": 6, "alto": 2}
    with pytest.raises(ValueError, match="bloqueada"):
        servicio.guardar_panel_dashboard(proyecto, panel["id"], definicion=movida)
    # Desbloquear y mover en el mismo guardado sí vale.
    for pieza in movida["piezas"]:
        if pieza["id"] == "a":
            pieza["bloqueada"] = False
    guardado = servicio.guardar_panel_dashboard(proyecto, panel["id"], definicion=movida)
    pieza_a = next(p for p in guardado["definicion"]["piezas"] if p["id"] == "a")
    assert pieza_a["posicion"]["y"] == 10


def test_d6_calidad_payload_propio_sin_duplicar(servicio):
    proyecto = servicio.crear_proyecto("Tienda")["id"]
    cliente = TestClient(crear_app(servicio))
    dashboard = cliente.get(f"/api/proyectos/{proyecto}/dashboard").json()
    assert "calidad_proyecto" not in dashboard
    assert "paneles" in dashboard and "informes" in dashboard
    calidad = cliente.get(f"/api/proyectos/{proyecto}/dashboard/calidad").json()
    assert calidad["calidad_proyecto"]["elementos"]
    assert "paneles" not in calidad
    assert "informes" not in calidad
    # El cliente de Proyectos pide el payload de calidad, no el completo.
    assert '"/dashboard/calidad"' in DASHBOARD_JS


def test_d3_atajos_no_se_meten_en_campos():
    assert "isContentEditable" in DASHBOARD_JS
    bloque = DASHBOARD_JS.split('document.addEventListener("keydown"')[1]
    assert bloque.index("if (enCampo) return;") < bloque.index('=== "z"')


def test_d7_mando_sigue_el_tema_de_la_app():
    assert (
        'modo_vista === "mando"'
        not in DASHBOARD_JS.split("pintarGraficos")[1].split("ordenLectura")[0]
    )
    assert 'temaEfectivo === "oscuro"' in DASHBOARD_JS


def test_d8_indicador_catalogo_nace_con_comparacion_visible():
    assert "posicion: huecoLibre(4, 3)" in DASHBOARD_JS


def test_d9_modificar_cifras_desde_edicion():
    # Testeo Angel 0.11.56 punto 3: modificar cifras desde la edición
    # (propias y medida/columna del arranque con recálculo real).
    assert "data-modificar-punto" in DASHBOARD_JS
    assert "data-modificar-celda" in DASHBOARD_JS
    assert "modificar-medida" in DASHBOARD_JS


def test_parcial_resumen_una_pantalla_detalle_plegado():
    assert "Ver el detalle y exportar" in DASHBOARD_JS
    assert '<details class="pieza-detalle">' in DASHBOARD_JS
    definicion = definicion_por_defecto(
        [{"id": "i1", "nombre": "Uno"}, {"id": "i2", "nombre": "Dos"}]
    )
    assert [p["posicion"]["alto"] for p in definicion["piezas"]] == [4, 4]
    assert definicion["piezas"][0]["posicion"]["ancho"] == 12


def test_parcial_historia_capitulos_sobre_piezas_genericas():
    assert "capitulosHistoria" in DASHBOARD_JS
    for capitulo in ("Qué pasó", "Por qué", "Qué mirar", "El detalle"):
        assert capitulo in DASHBOARD_JS
    assert "capitulo-historia" in INTERFAZ


def test_parcial_inspector_taller_completo():
    # Inspector del taller al editar, con título/modificar/duplicar.
    # En lectura no sale: es un control de composición (QA iter2 D6).
    assert 'definicion().modo_vista === "taller" && PD.editando' in DASHBOARD_JS
    assert "data-inspector-titulo" in DASHBOARD_JS
    assert "data-inspector-modificar" in DASHBOARD_JS
    assert "data-inspector-duplicar" in DASHBOARD_JS
    # Posición deshabilitada si bloqueada o en lectura.
    assert "posicionBloqueada" in DASHBOARD_JS


def test_parcial_autosave_por_panel_y_vaciado():
    assert "pendientes: new Map()" in DASHBOARD_JS
    assert "vaciarGuardados" in DASHBOARD_JS
    assert "asegurarPanelGuardado" in DASHBOARD_JS
