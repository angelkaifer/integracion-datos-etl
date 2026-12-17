"""Regresión re-QA ciega F2 iter3 (D1-D8) sobre 0.11.56.

Contexto y guía siguen a la salida del panel y la guía no reaparece;
periodo caducado declarado sin duplicar «Sin filtrar»; texto de 30
valores con top 10 y «otros», no identificador; Deshacer visible en
lectura; visual 1366×768 sin solapes ni recortes y 9 piezas que
caben compactando; frases veraces con su plural; salida mínima con
propuesta útil.
"""

from pathlib import Path

import pytest

from etlmaster import __version__
from etlmaster.aplicacion import Servicio
from etlmaster.dashboard_arranque import calcular_pieza_arranque, componer_arranque
from etlmaster.persistencia import crear_repositorio

RAIZ = Path(__file__).resolve().parents[1]
INTERFAZ = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
DASHBOARD_JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(encoding="utf-8")


def _salida(columnas, filas, nombre="Ventas", **extra):
    salida = {
        "id": "s1",
        "nombre": nombre,
        "columnas": [{"nombre": n, "tipo": t} for n, t in columnas],
        "filas": filas,
        "num_filas": len(filas),
        "completo": True,
        "estado_datos": {
            "codigo": "actual",
            "etiqueta": "Ejecutado y al día",
            "ejecutado_en": "2026-12-16T08:00:00",
        },
    }
    salida.update(extra)
    return salida


def _pieza(arranque, id_):
    return next(p for p in arranque["definicion"]["piezas"] if p["id"] == id_)


def test_version_01157():
    assert __version__ == "0.11.113"
    assert 'version = "0.11.113"' in (RAIZ / "pyproject.toml").read_text(encoding="utf-8")


@pytest.fixture()
def servicio(tmp_path):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/f2iter3.db")
    yield Servicio(repo)
    repo.cerrar()


def test_d1_contexto_guia_y_propuestas_siguen_al_panel(servicio):
    proyecto = servicio.crear_proyecto("Dos salidas")
    servicio.subir_fuente(
        proyecto["id"],
        "ventas.csv",
        b"fecha,importe,canal\n2026-01-05,400,web\n2026-02-05,800,tienda\n"
        b"2026-03-05,1000,tienda\n",
    )
    servicio.subir_fuente(
        proyecto["id"], "clientes.csv", "nombre,ciudad\nAna,Sevilla\nLuis,Cádiz\n".encode()
    )
    flujo = servicio.obtener_flujo(proyecto["id"])
    fuentes = [n for n in flujo["nodos"] if n["tipo"] == "fuente"]
    nodos = list(flujo["nodos"])
    conexiones = []
    for indice, fuente in enumerate(fuentes, 1):
        nodos.append(
            {
                "id": f"salida-{indice}",
                "tipo": "salida",
                "accion": None,
                "fuente_id": None,
                "nombre": f"Salida {indice}",
                "parametros": {},
                "x": 600,
                "y": 40 * indice,
            }
        )
        conexiones.append(
            {
                "id": f"c-{indice}",
                "origen_id": fuente["id"],
                "destino_id": f"salida-{indice}",
                "salida": "correcta",
                "puerto": 0,
            }
        )
    servicio.guardar_flujo(proyecto["id"], nodos, conexiones)
    servicio.ejecutar_transformacion(proyecto["id"])
    arranque = servicio.dashboard(proyecto["id"])["arranque"]
    por_salida = arranque["por_salida"]
    assert len(por_salida) == 2
    nombres = {datos["contexto"]["que_se_mira"] for datos in por_salida.values()}
    assert nombres == {"ventas", "clientes"}
    clientes = next(d for d in por_salida.values() if d["contexto"]["que_se_mira"] == "clientes")
    # El perfil que alimenta la guía de ese panel es el de clientes:
    # sin temporal y sin medida, no el de ventas.
    assert clientes["perfil"]["temporal"] is None
    assert clientes["perfil"]["medida_principal"] is None
    assert "sin columna temporal" in clientes["contexto"]["periodo"]
    # Y el lienzo elige el arranque de la salida del panel, oculta
    # la guía al volver a un panel que ya la hizo y no enseña
    # contexto de otra salida tras borrarlo todo.
    for texto in (
        "arranque.por_salida[salidaId]",
        "function salidaDelPanel()",
        "PD.guiaPara === claveGuia()",
        "zona.hidden = true",
        "hay_datos: false, contexto: null",
    ):
        assert texto in DASHBOARD_JS, texto


def test_d2_periodo_caducado_declarado_sin_duplicar():
    filas = [
        {"fecha": "2026-01-05", "importe": 400},
        {"fecha": "2026-02-05", "importe": 800},
        {"fecha": "2026-03-05", "importe": 1000},
    ]
    salida = _salida([("fecha", "fecha"), ("importe", "numero")], filas)
    arranque = componer_arranque(salida)
    datos = calcular_pieza_arranque(
        _pieza(arranque, "arranque-medida"), salida, arranque["perfil"], "1999-01"
    )
    # Se enseña todo (2.200), pero declarado, no en silencio.
    assert datos["valor"] == 2200
    assert "ya no existe" in datos["comparacion"]["etiqueta"]
    assert datos["avisos"] and "1999-01" in datos["avisos"][0]
    detalle = calcular_pieza_arranque(
        _pieza(arranque, "arranque-detalle"), salida, arranque["perfil"], "1999-01"
    )
    assert "ya no existe" in detalle["resumen"]
    # «Sin filtrar» no duplica a «Todo» y el caducado se declara en
    # el propio filtro.
    assert 'hayTodo ? "" : \'<option value="">Sin filtrar</option>\'' in DASHBOARD_JS
    assert "ya no existe: se enseña todo" in DASHBOARD_JS


def test_d3_texto_30_valores_top10_otros_no_identificador():
    filas = [
        {
            "fecha": f"2026-0{1 + i % 3}-05",
            "importe": 10 + i,
            "provincia": ["Sevilla", "Cádiz", "Huelva"][i % 3],
            "categoria": f"cat{i % 30}",
        }
        for i in range(60)
    ]
    salida = _salida(
        [
            ("fecha", "fecha"),
            ("importe", "numero"),
            ("provincia", "texto"),
            ("categoria", "texto"),
        ],
        filas,
    )
    arranque = componer_arranque(salida)
    roles = {c["nombre"]: c["rol"] for c in arranque["perfil"]["columnas"]}
    assert roles["categoria"] == "categorica"
    top = next(p for p in arranque["propuestas"] if "Top 10 de categoría" in p["titulo"])
    datos = calcular_pieza_arranque(top["pieza"], salida, arranque["perfil"], "todo")
    assert len(datos["puntos"]) == 11
    # «Otros» al final aunque mande (QA 0.11.66, F2-5).
    assert datos["puntos"][-1]["x"] == "Otros"
    assert [p["y"] for p in datos["puntos"][:-1]] == sorted(
        (p["y"] for p in datos["puntos"][:-1]), reverse=True)
    assert sum(p["y"] for p in datos["puntos"]) == sum(f["importe"] for f in filas)
    assert "Top 10 de categoría" in datos["resumen"]


def test_d4_deshacer_visible_en_lectura():
    # En la barra, fuera del menú de edición y sin la clase que lo
    # ocultaba fuera del modo edición.
    barra = INTERFAZ.split('id="dashboard-deshacer"')[0].rsplit("<button", 1)[1]
    assert "solo-edicion-dashboard" not in barra
    assert 'title="Deshacer el último cambio de esta sesión de edición (Ctrl+Z)"' in INTERFAZ


def test_d5_d6_visual_sin_solapes_y_9_piezas_caben():
    for texto in (
        ".dashboard-lienzo .boton-pieza-completa{top:.3rem",
        ".dashboard-lienzo .pieza-alerta{font-size:.9em",
        ".dashboard-lienzo .nota-mapa{overflow-wrap:anywhere;",
        "#dashboard-una-pantalla{white-space:normal",
    ):
        assert texto in INTERFAZ, texto
    # Eje Y según la altura real y celda compacta para 11 filas.
    assert "splitNumber: altoGrafico < 90 ? 1" in DASHBOARD_JS
    # DT7′ re-QA 0.11.104: la celda manda sobre la primera
    # pantalla del armazón, no sobre el total con añadidas.
    assert "Math.floor(disponible / filasPrimera)" in DASHBOARD_JS
    # Cambiar o deshacer repinta contexto/propuestas/guía: el
    # blanco no hereda la cabecera de la salida anterior.
    assert DASHBOARD_JS.count("pintarContexto();\n    pintarPropuestas();") >= 2


def test_d7_frases_veraces_y_plurales():
    filas = [
        {"fecha": "2026-01-05", "importe": 400},
        {"fecha": "2026-03-05", "importe": 1000},
    ]
    salida = _salida([("fecha", "fecha"), ("importe", "numero")], filas)
    arranque = componer_arranque(salida)
    detalle = calcular_pieza_arranque(
        _pieza(arranque, "arranque-detalle"), salida, arranque["perfil"], "ultimo"
    )
    assert detalle["resumen"] == (
        "1 de 2 filas de la salida en la tabla: los filtros puestos "
        "dejan fuera 1. Para verlas todas, elige «Todo» en Periodo "
        "y quita los demás filtros."
    )
    # Sin medida ni temporal: ni «del periodo» ni «la medida».
    clientes = _salida(
        [("nombre", "texto"), ("ciudad", "texto")],
        [{"nombre": "Ana", "ciudad": "Sevilla"}, {"nombre": "Luis", "ciudad": "Cádiz"}],
        nombre="clientes",
    )
    arranque_c = componer_arranque(clientes)
    detalle_c = calcular_pieza_arranque(
        _pieza(arranque_c, "arranque-detalle"), clientes, arranque_c["perfil"], None
    )
    assert detalle_c["resumen"] == "2 filas de la salida, todas en la tabla."
    alerta_c = calcular_pieza_arranque(
        _pieza(arranque_c, "arranque-alertas"), clientes, arranque_c["perfil"], None
    )
    assert alerta_c["nivel"] == "verde"
    assert "medida" not in alerta_c["detalle"]
    # Dimensión propuesta con un cuarto de huecos: ámbar, no verde.
    filas_geo = [
        {"fecha": "2026-01-05", "importe": 10, "provincia": provincia, "canal": "web"}
        for provincia in ("Sevilla", "Cádiz", "Huelva", None)
    ] + [
        {"fecha": "2026-02-05", "importe": 20, "provincia": provincia, "canal": "tienda"}
        for provincia in ("Sevilla", "Cádiz", "Huelva", None)
    ]
    salida_geo = _salida(
        [
            ("fecha", "fecha"),
            ("importe", "numero"),
            ("provincia", "texto"),
            ("canal", "texto"),
        ],
        filas_geo,
    )
    arranque_geo = componer_arranque(salida_geo)
    alerta_geo = calcular_pieza_arranque(
        _pieza(arranque_geo, "arranque-alertas"), salida_geo, arranque_geo["perfil"], "todo"
    )
    assert alerta_geo["nivel"] == "ambar"
    assert "provincia" in alerta_geo["mensaje"]


def test_d8_salida_minima_propuesta_util():
    filas = [
        {"fecha": "2026-01-05", "importe": 400},
        {"fecha": "2026-02-05", "importe": 800},
        {"fecha": "2026-03-05", "importe": 1000},
    ]
    salida = _salida([("fecha", "fecha"), ("importe", "numero")], filas)
    arranque = componer_arranque(salida)
    assert [p["titulo"] for p in arranque["propuestas"]] == ["¿Mayor importe?"]
    datos = calcular_pieza_arranque(
        arranque["propuestas"][0]["pieza"], salida, arranque["perfil"], "ultimo"
    )
    assert datos["valor"] == 1000
    assert datos["comparacion"]["valor_anterior"] == 800
    assert datos["comparacion"]["variacion_porcentual"] == 25.0
