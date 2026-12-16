"""F1 Dashboard «Panel guiado»: paneles, modos, calidad en Proyectos."""

import hashlib
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from etlmaster import __version__
from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.dashboard_paneles import (
    PLANTILLAS_PANEL,
    definicion_desde_plantilla,
    definicion_para_otro_proyecto,
    definicion_por_defecto,
    duplicar_pieza,
    validar_definicion,
)
from etlmaster.persistencia import crear_repositorio

RAIZ = Path(__file__).resolve().parents[1]
INTERFAZ = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
DASHBOARD_JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(encoding="utf-8")


@pytest.fixture()
def servicio(tmp_path):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/f1.db")
    return Servicio(repo)


def _proyecto(servicio, nombre="Tienda"):
    return servicio.crear_proyecto(nombre)["id"]


def test_version_01147():
    assert __version__ == "0.11.47"
    assert 'version = "0.11.47"' in (RAIZ / "pyproject.toml").read_text(encoding="utf-8")


def test_plantillas_validas_sin_avisos():
    assert set(PLANTILLAS_PANEL) == {"resumen", "historia", "mando", "en_blanco"}
    for clave in PLANTILLAS_PANEL:
        definicion = definicion_desde_plantilla(clave)
        for pieza in definicion["piezas"]:
            assert not pieza["datos"].get("aviso"), (clave, pieza)


def test_validar_rechaza_y_resuelve_solapes():
    with pytest.raises(ValueError, match="modo de vista"):
        validar_definicion({"modo_vista": "inventado"})
    with pytest.raises(ValueError, match="zoom"):
        validar_definicion({"zoom": 2})
    definicion = validar_definicion(
        {
            "piezas": [
                {
                    "id": "a",
                    "tipo": "texto",
                    "titulo": "A",
                    "posicion": {"x": 0, "y": 0, "ancho": 12, "alto": 2},
                    "datos": {"texto": "uno"},
                },
                {
                    "id": "b",
                    "tipo": "texto",
                    "titulo": "B",
                    "posicion": {"x": 0, "y": 0, "ancho": 12, "alto": 2},
                    "datos": {"texto": "dos"},
                },
            ]
        }
    )
    posiciones = {p["id"]: p["posicion"] for p in definicion["piezas"]}
    assert posiciones["b"]["y"] >= posiciones["a"]["y"] + posiciones["a"]["alto"]


def test_por_defecto_densidad_baja():
    definicion = definicion_por_defecto(
        [{"id": "i1", "nombre": "Ventas"}, {"id": "i2", "nombre": "Pedidos"}]
    )
    assert definicion["piezas"][0]["posicion"]["ancho"] == 12
    assert definicion["piezas"][1]["posicion"]["ancho"] == 6
    assert definicion["piezas"][0]["informe_id"] == "i1"


def test_duplicar_y_copiar_sin_cifras_ajenas():
    definicion = definicion_por_defecto([{"id": "i1", "nombre": "Ventas"}])
    duplicada = duplicar_pieza(definicion, "informe-i1")
    assert len(duplicada["piezas"]) == 2
    assert duplicada["piezas"][1]["titulo"].endswith("(copia)")
    copia = definicion_para_otro_proyecto(definicion)
    assert copia["piezas"][0]["informe_id"] is None
    assert copia["piezas"][0]["tipo"] == "texto"
    assert "otro proyecto" in copia["piezas"][0]["datos"]["texto"]


def test_crud_paneles_versiones_y_copia(servicio):
    proyecto = _proyecto(servicio)
    otro = _proyecto(servicio, "Almacén")
    panel = servicio.crear_panel_dashboard(proyecto, plantilla="resumen")
    assert panel["guardado"] is True
    with pytest.raises(ValueError, match="único panel"):
        servicio.borrar_panel_dashboard(proyecto, panel["id"])
    definicion = panel["definicion"]
    definicion["modo_vista"] = "historia"
    guardado = servicio.guardar_panel_dashboard(
        proyecto, panel["id"], nombre="Mi panel", definicion=definicion
    )
    assert guardado["nombre"] == "Mi panel"
    versiones = servicio.versiones_panel_dashboard(proyecto, panel["id"])
    assert len(versiones) == 1
    restaurado = servicio.restaurar_version_panel_dashboard(
        proyecto, panel["id"], versiones[0]["id"]
    )
    assert restaurado["definicion"]["modo_vista"] == "panel"
    copia = servicio.copiar_panel_a_proyecto(proyecto, panel["id"], otro)
    assert copia["proyecto_id"] == otro
    duplicado = servicio.duplicar_panel_dashboard(proyecto, panel["id"])
    assert duplicado["nombre"].endswith("(copia)")
    servicio.borrar_panel_dashboard(proyecto, duplicado["id"])
    assert len(servicio.listar_paneles_dashboard(proyecto)) == 1


def test_dashboard_trae_paneles_y_calidad(servicio):
    proyecto = _proyecto(servicio)
    dashboard = servicio.dashboard(proyecto)
    assert dashboard["paneles"][0]["guardado"] is False
    assert dashboard["paneles"][0]["nombre"] == "Resumen"
    assert {p["clave"] for p in dashboard["plantillas_panel"]} == set(PLANTILLAS_PANEL)
    elementos = dashboard["calidad_proyecto"]["elementos"]
    assert [e["id"] for e in elementos] == [
        "filas_salidas",
        "fuentes",
        "salidas",
        "avisos",
        "actividad",
    ]


def test_api_paneles_y_activos_vendor(servicio):
    proyecto = _proyecto(servicio)
    cliente = TestClient(crear_app(servicio))
    respuesta = cliente.post(
        f"/api/proyectos/{proyecto}/dashboard/paneles", json={"plantilla": "mando"}
    )
    assert respuesta.status_code == 201, respuesta.text
    panel = respuesta.json()
    assert panel["definicion"]["modo_vista"] == "mando"
    respuesta = cliente.put(
        f"/api/proyectos/{proyecto}/dashboard/paneles/{panel['id']}",
        json={"definicion": {**panel["definicion"], "zoom": 1.25}},
    )
    assert respuesta.status_code == 200, respuesta.text
    assert respuesta.json()["definicion"]["zoom"] == 1.25
    for activo in ("echarts.min.js", "gridstack-all.js", "gridstack.min.css", "dashboard.js"):
        respuesta = cliente.get(f"/activos/{activo}")
        assert respuesta.status_code == 200, activo
        assert len(respuesta.content) > 1000
    assert cliente.get("/activos/no-existe.js").status_code == 404


def test_manifiesto_vendor_huellas():
    manifiesto = json.loads(
        (RAIZ / "src/etlmaster/activos/MANIFIESTO-VENDOR.json").read_text(encoding="utf-8")
    )
    assert {a["nombre"] for a in manifiesto["activos"]} == {"echarts", "gridstack"}
    for activo in manifiesto["activos"]:
        ruta = RAIZ / "src/etlmaster/activos" / activo["archivo"]
        assert hashlib.sha256(ruta.read_bytes()).hexdigest() == activo["sha256"]
        assert activo["version"] in {"5.6.0", "12.3.3"}


def test_interfaz_panel_guiado_y_calidad_en_proyectos():
    assert 'data-etapa="informes">5 · Dashboard</button>' in INTERFAZ
    assert "Informes de datos" not in INTERFAZ
    for texto in (
        "Editar panel",
        "Añadir una pieza",
        "Dashboard de calidad de datos del proyecto activo",
        "Historial de versiones",
        "Copiar a ese proyecto",
        'id="dashboard-lienzo"',
        'id="dashboard-filtros"',
        "/activos/echarts.min.js",
        "/activos/gridstack-all.js",
        "/activos/dashboard.js",
        "/activos/gridstack.min.css",
    ):
        assert texto in INTERFAZ, texto
    # Las propiedades viven en Proyectos, antes de la etapa Llegada.
    assert INTERFAZ.index('id="calidad-proyecto-activo"') < INTERFAZ.index('id="etapa-llegada"')
    assert INTERFAZ.index('id="elementos-dashboard"') < INTERFAZ.index('id="etapa-llegada"')
    assert "cdn" not in INTERFAZ.lower().split("dashboard f1")[1].split("</section>")[0]


def test_dashboard_js_modos_y_atajos():
    for texto in (
        "GridStack.init",
        "echarts.init",
        "historia",
        "mando",
        "taller",
        "Guardado automático",
        "data-duplicar-pieza",
        "data-bloquear",
        "requestFullscreen",
        '"e"',
        "ctrlKey",
    ):
        assert texto in DASHBOARD_JS, texto


def test_qa_ciega_defectos_corregidos(servicio):
    cliente = TestClient(crear_app(servicio))
    proyecto = _proyecto(servicio)
    """D1-D15: lectura sin composición, copia sin cifras, bloqueada fija."""
    from etlmaster.dashboard_paneles import (
        definicion_para_otro_proyecto,
        duplicar_pieza,
        resolver_solapes,
        validar_definicion,
    )

    # D3: la bloqueada no se mueve; la libre se aparta.
    piezas = [
        {
            "id": "fija",
            "tipo": "texto",
            "titulo": "Fija",
            "bloqueada": True,
            "posicion": {"x": 0, "y": 0, "ancho": 6, "alto": 3},
            "datos": {"texto": "x"},
            "opciones": {},
        },
        {
            "id": "libre",
            "tipo": "texto",
            "titulo": "Libre",
            "bloqueada": False,
            "posicion": {"x": 0, "y": 0, "ancho": 6, "alto": 3},
            "datos": {"texto": "y"},
            "opciones": {},
        },
    ]
    resueltas = {p["id"]: p for p in resolver_solapes(piezas)}
    assert resueltas["fija"]["posicion"]["y"] == 0
    assert resueltas["libre"]["posicion"]["y"] >= 3
    # D2: ninguna cifra propia viaja al otro proyecto.
    definicion = validar_definicion(
        {
            "version": 1,
            "modo_vista": "panel",
            "zoom": 1,
            "piezas": [
                {
                    "id": "cifra",
                    "tipo": "indicador",
                    "titulo": "Cifra",
                    "posicion": {"x": 0, "y": 0, "ancho": 4, "alto": 3},
                    "datos": {"valor": 987654},
                    "opciones": {},
                },
                {
                    "id": "nota",
                    "tipo": "texto",
                    "titulo": "Nota",
                    "posicion": {"x": 4, "y": 0, "ancho": 4, "alto": 3},
                    "datos": {"texto": "SECRETO-ORIGEN"},
                    "opciones": {},
                },
            ],
            "filtros": [],
        }
    )
    copia = definicion_para_otro_proyecto(definicion)
    assert "987654" not in str(copia) and "SECRETO-ORIGEN" not in str(copia)
    # D4: duplicar id largo no colisiona.
    larga = validar_definicion(
        {
            "version": 1,
            "modo_vista": "panel",
            "zoom": 1,
            "piezas": [
                {
                    "id": "a" * 80,
                    "tipo": "texto",
                    "titulo": "Larga",
                    "posicion": {"x": 0, "y": 0, "ancho": 4, "alto": 3},
                    "datos": {"texto": "x"},
                    "opciones": {},
                }
            ],
            "filtros": [],
        }
    )
    assert len(duplicar_pieza(larga, "a" * 80)["piezas"]) == 2
    # D5/D6/D7: filtros duplicados, datos en pieza de resultado, versión bool.
    for mala in (
        {"version": True, "modo_vista": "panel", "zoom": 1, "piezas": [], "filtros": []},
        {
            "version": 1,
            "modo_vista": "panel",
            "zoom": 1,
            "piezas": [],
            "filtros": [
                {
                    "id": "f",
                    "titulo": "F",
                    "posicion": {"x": 0, "y": 0, "ancho": 4, "alto": 2},
                    "datos": {"opciones": ["a"], "seleccion": None},
                },
                {
                    "id": "f",
                    "titulo": "G",
                    "posicion": {"x": 4, "y": 0, "ancho": 4, "alto": 2},
                    "datos": {"opciones": ["b"], "seleccion": None},
                },
            ],
        },
        {
            "version": 1,
            "modo_vista": "panel",
            "zoom": 1,
            "piezas": [
                {
                    "id": "r",
                    "tipo": "tabla",
                    "titulo": "R",
                    "informe_id": "abc123",
                    "posicion": {"x": 0, "y": 0, "ancho": 4, "alto": 3},
                    "datos": {"blob": "x" * 1000},
                    "opciones": {},
                }
            ],
            "filtros": [],
        },
    ):
        with pytest.raises(ValueError):
            validar_definicion(mala)
    # D8: copiar al mismo proyecto se rechaza en llano.
    panel = cliente.post(
        f"/api/proyectos/{proyecto}/dashboard/paneles",
        json={"nombre": "P", "plantilla": "resumen"},
    ).json()
    respuesta = cliente.post(
        f"/api/proyectos/{proyecto}/dashboard/paneles/{panel['id']}/copiar",
        json={"proyecto_destino_id": proyecto},
    )
    assert respuesta.status_code == 400
    # D1/D9/D10/D15: lectura sin composición, zoom CSS, mando con tema app.
    html = cliente.get("/").text
    assert html.count("solo-edicion-dashboard") >= 7
    assert "font-size:calc(1rem * var(--zoom-panel))" in html
    assert "#0f2233" not in html.split("Dashboard F1")[1].split("</style>")[0]
    tablero = cliente.get(f"/api/proyectos/{proyecto}/dashboard").json()
    assert "elementos" not in tablero and "cierre" not in tablero
