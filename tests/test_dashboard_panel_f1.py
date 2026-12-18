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


def test_version_01148():
    assert __version__ == "0.11.122"
    assert 'version = "0.11.122"' in (RAIZ / "pyproject.toml").read_text(encoding="utf-8")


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
    assert "calidad_proyecto" not in dashboard
    elementos = servicio.calidad_proyecto_dashboard(proyecto)["calidad_proyecto"]["elementos"]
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
    assert {a["nombre"] for a in manifiesto["activos"]} == {
        "echarts", "gridstack", "dejavu-atlas-png"}
    for activo in manifiesto["activos"]:
        ruta = RAIZ / "src/etlmaster/activos" / activo["archivo"]
        assert hashlib.sha256(ruta.read_bytes()).hexdigest() == activo["sha256"]
        assert activo["version"] in {"5.6.0", "12.3.3", "2.37"}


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
        "Guardar y salir",
        "data-duplicar-pieza",
        "data-bloquear",
        "requestFullscreen",
        '"e"',
        "ctrlKey",
    ):
        assert texto in DASHBOARD_JS, texto


def test_carrera_autosave_sonda_js():
    """Hueco QA punto 8: cambiar de panel/proyecto en el debounce y
    renombrar durante un guardado en curso no pierde ni desvía el cambio.
    Ejecuta el segmento real de guardado con red/temporizadores controlados."""
    import shutil
    import subprocess

    node = shutil.which("node")
    if not node:
        pytest.skip("sin node para la sonda JS")
    resultado = subprocess.run(
        [node, str(RAIZ / "tests/sonda_carrera_autosave.mjs")],
        capture_output=True, text=True, timeout=60,
    )
    assert "SONDA OK" in resultado.stdout, resultado.stdout + resultado.stderr
    assert resultado.returncode == 0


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
    assert "dashboard-barra-edicion" in html  # barra de edición (0.11.59)
    assert "font-size:calc(1rem * var(--zoom-panel))" in html
    assert "#0f2233" not in html.split("Dashboard F1")[1].split("</style>")[0]
    tablero = cliente.get(f"/api/proyectos/{proyecto}/dashboard").json()
    assert "elementos" not in tablero and "cierre" not in tablero


# --- Regresiones por defecto de la QA ciega F1 (D1-D15), una por
# defecto para que cada cierre tenga su propia evidencia ejecutada.


def _definicion(piezas=None, filtros=None, **extra):
    return {
        "version": 1,
        "modo_vista": "panel",
        "zoom": 1,
        "piezas": piezas or [],
        "filtros": filtros or [],
        **extra,
    }


def _pieza(id_pieza="a", tipo="texto", datos=None, x=0, **extra):
    return {
        "id": id_pieza,
        "tipo": tipo,
        "titulo": f"Pieza {id_pieza}",
        "posicion": {"x": x, "y": 0, "ancho": 4, "alto": 3},
        "datos": datos if datos is not None else {"texto": "contenido"},
        "opciones": {},
        **extra,
    }


def test_d1_lectura_sin_controles_de_composicion():
    # En lectura no hay controles de composición: la barra de
    # edición (Nombre, Vista, Zoom, Añadir, Guardar) nace oculta y
    # solo aparece al editar (0.11.59, testeo 0.11.56 punto 3).
    # Deshacer vive visible en la barra, deshabilitado sin sesión.
    for fragmento in (
        'class="dashboard-barra-edicion" id="dashboard-barra-edicion" hidden',
        'id="dashboard-nombre-panel"',
        'id="dashboard-modo"',
        'id="dashboard-zoom"',
        'id="dashboard-anadir"',
        'id="dashboard-guardar-salir"',
        'id="dashboard-deshacer" disabled',
        'class="boton secundario solo-edicion-dashboard" hidden data-accion-panel="nuevo"',
    ):
        assert fragmento in INTERFAZ, fragmento
    assert 'querySelectorAll(".solo-edicion-dashboard")' in DASHBOARD_JS
    assert 'barra.hidden = !PD.editando' in DASHBOARD_JS


def test_d2_copia_a_otro_proyecto_sin_cifras_propias():
    definicion = validar_definicion(
        _definicion(
            piezas=[
                _pieza("cifra", "indicador", {"valor": 987654}),
                _pieza("nota", "texto", {"texto": "SECRETO-ORIGEN"}, x=4),
                _pieza("serie", "grafico", {"puntos": [987654]}, x=8),
            ]
        )
    )
    copia = definicion_para_otro_proyecto(definicion)
    assert "987654" not in str(copia)
    assert "SECRETO-ORIGEN" not in str(copia)
    assert all(pieza["tipo"] == "texto" for pieza in copia["piezas"])


def test_d3_bloqueada_no_se_mueve_en_servidor():
    from etlmaster.dashboard_paneles import resolver_solapes

    piezas = [
        {**_pieza("fija"), "bloqueada": True},
        {**_pieza("libre"), "bloqueada": False},
    ]
    resueltas = {pieza["id"]: pieza for pieza in resolver_solapes(piezas)}
    assert resueltas["fija"]["posicion"]["y"] == 0
    assert resueltas["libre"]["posicion"]["y"] >= 3


def test_d4_duplicar_id_de_80_caracteres_no_colisiona():
    larga = validar_definicion(_definicion(piezas=[_pieza("a" * 80)]))
    duplicada = duplicar_pieza(larga, "a" * 80)
    assert len(duplicada["piezas"]) == 2
    assert len({pieza["id"] for pieza in duplicada["piezas"]}) == 2


def test_d5_ids_de_filtro_duplicados_o_de_pieza_rechazados():
    filtro = {
        "id": "f",
        "titulo": "F",
        "posicion": {"x": 0, "y": 0, "ancho": 4, "alto": 2},
        "datos": {"opciones": ["a"], "seleccion": None},
    }
    with pytest.raises(ValueError, match="identificador"):
        validar_definicion(_definicion(filtros=[filtro, {**filtro, "titulo": "G"}]))
    with pytest.raises(ValueError, match="identificador"):
        validar_definicion(_definicion(piezas=[_pieza("f")], filtros=[filtro]))


def test_d6_pieza_de_resultado_sin_datos_propios_ni_filtro_enlazado():
    with pytest.raises(ValueError, match="no guarda datos propios"):
        validar_definicion(
            _definicion(
                piezas=[
                    _pieza(
                        "r",
                        "tabla",
                        {"blob": "x" * 100000},
                        informe_id="abc123",
                    )
                ]
            )
        )
    with pytest.raises(ValueError, match="Un filtro no puede enlazar"):
        validar_definicion(
            _definicion(
                filtros=[
                    {
                        "id": "f",
                        "titulo": "F",
                        "informe_id": "abc123",
                        "posicion": {"x": 0, "y": 0, "ancho": 4, "alto": 2},
                        "datos": {"opciones": "no-lista", "seleccion": None},
                    }
                ]
            )
        )


def test_d7_version_bool_o_decimal_rechazada():
    for version in (True, 1.0, "1"):
        with pytest.raises(ValueError, match="versión"):
            validar_definicion(_definicion(version=version))


def test_d8_copiar_al_mismo_proyecto_rechazado(servicio):
    cliente = TestClient(crear_app(servicio))
    proyecto = _proyecto(servicio)
    panel = cliente.post(
        f"/api/proyectos/{proyecto}/dashboard/paneles",
        json={"nombre": "P", "plantilla": "resumen"},
    ).json()
    respuesta = cliente.post(
        f"/api/proyectos/{proyecto}/dashboard/paneles/{panel['id']}/copiar",
        json={"proyecto_destino_id": proyecto},
    )
    assert respuesta.status_code == 400
    assert "copiar al mismo" in respuesta.text


def test_d9_zoom_escala_texto_y_alto_de_celda():
    # El CSS usa --zoom-panel para el tamaño de letra del lienzo y el
    # JS lo fija desde la definición guardada (50-150 %).
    assert "font-size:calc(1rem * var(--zoom-panel))" in INTERFAZ
    assert 'setProperty("--zoom-panel"' in DASHBOARD_JS
    for zoom in (0.5, 1.5):
        assert validar_definicion(_definicion(zoom=zoom))["zoom"] == zoom


def test_d10_mando_con_tema_de_la_app():
    seccion = INTERFAZ.split("Dashboard F1")[1].split("</style>")[0]
    assert "#0f2233" not in seccion
    assert ".dashboard-lienzo.modo-mando{background:var(--superficie" in seccion


def test_d11_barra_de_filtros_oculta_sin_filtros():
    # Sin filtros la barra se oculta entera, también editando: nada
    # de barra vacía solo con «Filtros».
    assert "barra.hidden = !filtros.length" in DASHBOARD_JS
    assert "[hidden]{display:none!important}" in INTERFAZ


def test_d13_informe_con_id_de_caracteres_raros_no_rompe():
    definicion = definicion_por_defecto(
        [
            {"id": "a/b c.ñ@x", "nombre": "Raro"},
            {"id": "a b/c.ñ@x", "nombre": "Casi igual"},
        ]
    )
    piezas = definicion["piezas"]
    # La referencia se conserva tal cual; el id de pieza va saneado
    # y sin colisión entre ids que solo difieren en caracteres raros.
    assert [pieza["informe_id"] for pieza in piezas] == ["a/b c.ñ@x", "a b/c.ñ@x"]
    assert len({pieza["id"] for pieza in piezas}) == 2
    assert "idPiezaInforme" in DASHBOARD_JS


def test_d14_atajo_e_no_dispara_con_modificadores_ni_dialogo():
    assert 'document.querySelector("dialog[open]")' in DASHBOARD_JS
    assert 'evento.key.toLowerCase() === "e" && !evento.ctrlKey &&' in DASHBOARD_JS
    assert "!evento.altKey && !evento.metaKey" in DASHBOARD_JS


def test_d15_payload_dashboard_sin_propiedades_duplicadas(servicio):
    cliente = TestClient(crear_app(servicio))
    proyecto = _proyecto(servicio)
    tablero = cliente.get(f"/api/proyectos/{proyecto}/dashboard").json()
    assert "elementos" not in tablero
    assert "cierre" not in tablero
    assert "calidad_proyecto" not in tablero
    calidad = cliente.get(f"/api/proyectos/{proyecto}/dashboard/calidad").json()
    assert "elementos" in calidad["calidad_proyecto"]
    assert "paneles" not in calidad and "informes" not in calidad


def _base_con_panel(tmp_path):
    """Base migrada con un proyecto y un panel, lista para romper."""
    from sqlalchemy import create_engine

    ruta = tmp_path / "d12.db"
    repo = crear_repositorio(f"sqlite:///{ruta}")
    servicio = Servicio(repo)
    proyecto = servicio.crear_proyecto("Tienda")["id"]
    panel = servicio.crear_panel_dashboard(proyecto, plantilla="resumen")
    repo.cerrar()
    return create_engine(f"sqlite:///{ruta}"), proyecto, panel["id"]


def _volver_a_0014(motor):
    from sqlalchemy import text

    with motor.begin() as conexion:
        conexion.execute(text("UPDATE alembic_version SET version_num='0014'"))


def test_d12_migracion_anade_columnas_que_faltan(tmp_path):
    from sqlalchemy import inspect, text

    from etlmaster.persistencia import aplicar_migraciones

    motor, _proyecto_id, panel_id = _base_con_panel(tmp_path)
    with motor.begin() as conexion:
        conexion.execute(text("DROP TABLE dashboard_versiones"))
        conexion.execute(
            text(
                "CREATE TABLE dashboard_versiones ("
                "id VARCHAR PRIMARY KEY, "
                "panel_id VARCHAR NOT NULL REFERENCES dashboard_paneles(id) "
                "ON DELETE CASCADE, definicion_json TEXT NOT NULL)"
            )
        )
        conexion.execute(
            text("INSERT INTO dashboard_versiones VALUES ('v1', :panel, '{}')"),
            {"panel": panel_id},
        )
    _volver_a_0014(motor)
    aplicar_migraciones(motor)
    columnas = {c["name"] for c in inspect(motor).get_columns("dashboard_versiones")}
    assert columnas == {
        "id",
        "panel_id",
        "definicion_json",
        "motivo",
        "creada_en",
        "orden",
    }
    with motor.connect() as conexion:
        fila = conexion.execute(
            text("SELECT id, panel_id, motivo, orden FROM dashboard_versiones")
        ).one()
    assert fila == ("v1", panel_id, "", 0)


def test_d12_migracion_recrea_tabla_sin_clave_preservando_filas(tmp_path):
    from sqlalchemy import inspect, text

    from etlmaster.persistencia import aplicar_migraciones

    motor, proyecto_id, panel_id = _base_con_panel(tmp_path)
    with motor.begin() as conexion:
        conexion.execute(text("DROP TABLE dashboard_versiones"))
        conexion.execute(text("DROP TABLE dashboard_paneles"))
        # Sin clave primaria, sin enlace correcto y sin media esquema.
        conexion.execute(
            text("CREATE TABLE dashboard_paneles (id VARCHAR, proyecto_id VARCHAR, nombre VARCHAR)")
        )
        conexion.execute(
            text("INSERT INTO dashboard_paneles VALUES (:id, :proyecto, 'Mi panel')"),
            {"id": panel_id, "proyecto": proyecto_id},
        )
        conexion.execute(
            text(
                "CREATE TABLE dashboard_versiones "
                "(id VARCHAR, panel_id VARCHAR, definicion_json TEXT)"
            )
        )
        conexion.execute(
            text("INSERT INTO dashboard_versiones VALUES ('v1', :panel, '{}')"),
            {"panel": panel_id},
        )
    _volver_a_0014(motor)
    aplicar_migraciones(motor)
    inspector = inspect(motor)
    assert inspector.get_pk_constraint("dashboard_paneles")["constrained_columns"] == ["id"]
    assert inspector.get_pk_constraint("dashboard_versiones")["constrained_columns"] == ["id"]
    ajenas = inspector.get_foreign_keys("dashboard_versiones")
    assert ajenas[0]["referred_table"] == "dashboard_paneles"
    assert ajenas[0]["options"]["ondelete"] == "CASCADE"
    with motor.connect() as conexion:
        panel = conexion.execute(
            text("SELECT id, proyecto_id, nombre, definicion_json, orden FROM dashboard_paneles")
        ).one()
        version = conexion.execute(
            text("SELECT id, panel_id, motivo, orden FROM dashboard_versiones")
        ).one()
    assert panel == (panel_id, proyecto_id, "Mi panel", "{}", 0)
    assert version == ("v1", panel_id, "", 0)
    # Y la base reparada se puede seguir usando con normalidad.
    repo = crear_repositorio(f"sqlite:///{tmp_path}/d12.db")
    assert Servicio(repo).listar_paneles_dashboard(proyecto_id)[0]["id"] == panel_id
    repo.cerrar()


def test_d12_migracion_falla_en_llano_si_no_puede_preservar(tmp_path):
    from sqlalchemy import text

    from etlmaster.persistencia import aplicar_migraciones

    motor, _proyecto_id, _panel_id = _base_con_panel(tmp_path)
    with motor.begin() as conexion:
        conexion.execute(text("DROP TABLE dashboard_versiones"))
        conexion.execute(text("DROP TABLE dashboard_paneles"))
        # Falta proyecto_id y hay una fila: ese enlace no se inventa.
        conexion.execute(
            text("CREATE TABLE dashboard_paneles (id VARCHAR PRIMARY KEY, nombre VARCHAR NOT NULL)")
        )
        conexion.execute(text("INSERT INTO dashboard_paneles VALUES ('p1', 'X')"))
    _volver_a_0014(motor)
    with pytest.raises(RuntimeError, match="proyecto_id"):
        aplicar_migraciones(motor)
    # Nada tocado: la fila sigue y la versión no ha avanzado.
    with motor.connect() as conexion:
        assert conexion.execute(text("SELECT id, nombre FROM dashboard_paneles")).one() == (
            "p1",
            "X",
        )
        assert conexion.execute(text("SELECT version_num FROM alembic_version")).scalar() == "0014"
