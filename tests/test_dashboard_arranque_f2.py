"""F2 Dashboard: arranque dinámico, mapa visual y regresión F1 punto 9.

Perfilado de columnas de las salidas finales, armazón siempre
presente con cifras reales y procedencia, propuestas aceptables /
quitables / cambiables, primera visita guiada sobre la pantalla ya
compuesta, estado vacío que enseña sin fingir, y los tres pendientes
del punto 9 de F1 (duplicar/borrar compacta, pestañas a 1366×768,
mensaje heredado).
"""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from etlmaster import __version__
from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.dashboard_arranque import (
    calcular_pieza_arranque,
    componer_arranque,
    perfilar_salida,
)
from etlmaster.dashboard_paneles import (
    compactar_definicion,
    definicion_para_otro_proyecto,
    duplicar_pieza,
    validar_definicion,
)
from etlmaster.persistencia import crear_repositorio

RAIZ = Path(__file__).resolve().parents[1]
INTERFAZ = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
DASHBOARD_JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(encoding="utf-8")


@pytest.fixture()
def servicio(tmp_path):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/f2.db")
    yield Servicio(repo)
    repo.cerrar()


def _salida_ventas():
    filas = []
    datos = [
        (1, "Online", "Sevilla", 100, True),
        (1, "Tienda", "Cádiz", 50, True),
        (2, "Online", "Sevilla", 200, False),
        (2, "Online", "Huelva", 80, True),
        (3, "Tienda", "Sevilla", 300, True),
        (3, "Online", "Cádiz", 20, False),
    ]
    for indice, (mes, canal, provincia, importe, pagado) in enumerate(datos, 1):
        filas.append(
            {
                "fecha": f"2026-{mes:02d}-15",
                "canal": canal,
                "provincia": provincia,
                "importe": importe,
                "pagado": pagado,
                "id_pedido": indice,
                "nota": f"observación libre número {indice} con texto largo",
            }
        )
    return {
        "id": "s1",
        "nombre": "Ventas limpias",
        "columnas": [
            {"nombre": "fecha", "tipo": "fecha"},
            {"nombre": "canal", "tipo": "texto"},
            {"nombre": "provincia", "tipo": "texto"},
            {"nombre": "importe", "tipo": "numero"},
            {"nombre": "pagado", "tipo": "si_no"},
            {"nombre": "id_pedido", "tipo": "entero"},
            {"nombre": "nota", "tipo": "texto"},
        ],
        "filas": filas,
        "num_filas": 6,
        "completo": True,
        "estado_datos": {
            "codigo": "actual",
            "etiqueta": "Al día",
            "ejecutado_en": "2026-12-16T10:00:00+00:00",
        },
    }


def test_version_01155():
    assert __version__ == "0.11.114"
    assert 'version = "0.11.114"' in (RAIZ / "pyproject.toml").read_text(encoding="utf-8")


def test_perfilado_roles_cardinalidad_y_elecciones():
    perfil = perfilar_salida(_salida_ventas())
    roles = {c["nombre"]: c["rol"] for c in perfil["columnas"]}
    assert roles == {
        "fecha": "temporal",
        "canal": "categorica",
        "provincia": "geografica",
        "importe": "numerica",
        "pagado": "booleana",
        "id_pedido": "identificador",
        "nota": "texto",
    }
    cardinalidades = {c["nombre"]: c["cardinalidad"] for c in perfil["columnas"]}
    assert cardinalidades["canal"] == 2
    assert cardinalidades["provincia"] == 3
    assert perfil["medida_principal"] == "importe"
    assert perfil["dimension_explica"] in ("provincia", "canal")
    assert perfil["temporal"] == "fecha"
    assert perfil["rango_tiempo"]["desde"].startswith("2026-01-15")
    assert perfil["rango_tiempo"]["hasta"].startswith("2026-03-15")
    assert perfil["volumen"] == "pocas"
    assert all(c["sana"] for c in perfil["columnas"])


def test_perfilado_salud_minima_no_propone_sobre_rota():
    salida = _salida_ventas()
    for fila in salida["filas"]:
        fila["importe"] = None
    salida["filas"][0]["importe"] = 10
    perfil = perfilar_salida(salida)
    importe = next(c for c in perfil["columnas"] if c["nombre"] == "importe")
    assert importe["sana"] is False
    assert perfil["medida_principal"] is None


def test_armazon_completo_cifras_reales_y_procedencia():
    salida = _salida_ventas()
    arranque = componer_arranque(salida)
    assert arranque["hay_datos"] is True
    definicion = validar_definicion(arranque["definicion"])
    ids = [p["id"] for p in definicion["piezas"]]
    # Armazón: indicadores, tendencia, desglose, detalle y alertas.
    for esperado in (
        "arranque-medida",
        "arranque-registros",
        "arranque-tendencia",
        "arranque-desglose",
        "arranque-detalle",
        "arranque-alertas",
    ):
        assert esperado in ids
    # Una pantalla: 10 filas que el lienzo compacta para caber a
    # 1366×768 (gráficos y detalle alto 4, QA última vuelta D1).
    assert max(p["posicion"]["y"] + p["posicion"]["alto"] for p in definicion["piezas"]) <= 10
    # Filtro de tiempo con comparación y afectadas declaradas.
    filtro = definicion["filtros"][0]
    assert filtro["datos"]["tipo_filtro"] == "periodo"
    assert filtro["datos"]["afectadas"]
    # La cifra guardada no existe: solo la receta.
    assert all(p["datos"] == {} for p in definicion["piezas"])
    # Cifras reales del último periodo (marzo: 300+20) vs febrero (280).
    pieza = next(p for p in definicion["piezas"] if p["id"] == "arranque-medida")
    datos = calcular_pieza_arranque(pieza, salida, arranque["perfil"], "ultimo")
    assert datos["valor"] == 320
    assert datos["comparacion"]["valor_anterior"] == 280
    assert datos["comparacion"]["variacion_absoluta"] == 40
    # Procedencia a un clic en cada pieza y en el contexto.
    assert all(p["opciones"]["procedencia"] for p in definicion["piezas"])
    assert "Ventas limpias" in arranque["contexto"]["procedencia"]
    # % pagado del último periodo: 1 de 2 = 50 %, ámbar coherente
    # con su semáforo (QA última vuelta F2-18), no verde.
    assert arranque["contexto"]["alerta"]["nivel"] == "ambar"
    assert "pagado" in arranque["contexto"]["alerta"]["mensaje"]
    # Propuestas según los datos sin duplicar: provincia ya es el
    # desglose, así que no se propone otra vez como mapa (F2-9);
    # canal es la segunda dimensión.
    claves = [p["clave"] for p in arranque["propuestas"]]
    assert "segunda-canal" in claves
    assert "geo-provincia" not in claves
    assert not any(clave.startswith("cambiar-desglose") for clave in claves)


def test_sin_temporal_desglose_sustituye_tendencia():
    salida = {
        "id": "s2",
        "nombre": "Stock",
        "columnas": [
            {"nombre": "almacen", "tipo": "texto"},
            {"nombre": "unidades", "tipo": "entero"},
        ],
        "filas": [
            {"almacen": "Norte", "unidades": 10},
            {"almacen": "Sur", "unidades": 4},
            {"almacen": "Norte", "unidades": 6},
        ],
        "num_filas": 3,
        "completo": True,
        "estado_datos": {"codigo": "actual", "etiqueta": "Al día", "ejecutado_en": None},
    }
    arranque = componer_arranque(salida)
    ids = [p["id"] for p in arranque["definicion"]["piezas"]]
    assert "arranque-tendencia" not in ids
    assert "arranque-desglose" in ids
    # F3: sin temporal no hay filtro de periodo; categoría/rango sí.
    assert all(f["datos"]["tipo_filtro"] != "periodo"
               for f in arranque["definicion"]["filtros"])
    # Sin periodo anterior no se inventa: anterior null y la
    # etiqueta de la comparación declara por qué.
    pieza = next(p for p in arranque["definicion"]["piezas"] if p["id"] == "arranque-medida")
    datos = calcular_pieza_arranque(pieza, salida, arranque["perfil"], None)
    assert datos["valor"] == 20
    assert datos["comparacion"]["valor_anterior"] is None
    assert datos["comparacion"]["variacion_absoluta"] is None
    assert "sin columna temporal" in datos["comparacion"]["etiqueta"]


def test_sin_datos_ensena_primer_paso_sin_fingir():
    arranque = componer_arranque(
        {
            "id": "s3",
            "nombre": "Vacía",
            "columnas": [],
            "filas": [],
            "num_filas": 0,
            "completo": False,
            "estado_datos": {
                "codigo": "sin_ejecutar",
                "etiqueta": "Sin ejecutar",
                "ejecutado_en": None,
            },
        }
    )
    assert arranque["hay_datos"] is False
    assert arranque["definicion"] is None
    assert "Ejecutar transformación" in arranque["motivo"]


def test_muestra_no_presenta_agregados_como_total():
    salida = _salida_ventas()
    salida["completo"] = False
    salida["num_filas"] = 100000
    arranque = componer_arranque(salida)
    ids = [p["id"] for p in arranque["definicion"]["piezas"]]
    assert "arranque-medida" not in ids
    pieza = next(p for p in arranque["definicion"]["piezas"] if p["id"] == "arranque-registros")
    datos = calcular_pieza_arranque(pieza, salida, arranque["perfil"], None)
    assert datos["valor"] == 100000


def _proyecto_con_salida(servicio, csv: bytes, nombre="Ventas"):
    proyecto = servicio.crear_proyecto(nombre)
    servicio.subir_fuente(proyecto["id"], "datos.csv", csv)
    flujo = servicio.obtener_flujo(proyecto["id"])
    fuente = next(n for n in flujo["nodos"] if n["tipo"] == "fuente")
    nodos = list(flujo["nodos"]) + [
        {
            "id": "salida-1",
            "tipo": "salida",
            "accion": None,
            "fuente_id": None,
            "nombre": "resultado",
            "parametros": {},
            "x": 600,
            "y": 40,
        }
    ]
    servicio.guardar_flujo(
        proyecto["id"],
        nodos,
        [
            {
                "id": "c-1",
                "origen_id": fuente["id"],
                "destino_id": "salida-1",
                "salida": "correcta",
                "puerto": 0,
            }
        ],
    )
    servicio.ejecutar_transformacion(proyecto["id"])
    return proyecto["id"]


CSV_VENTAS = (
    b"fecha,canal,importe\n"
    b"2026-01-15,Online,100\n2026-01-20,Tienda,50\n"
    b"2026-02-15,Online,200\n2026-02-20,Tienda,80\n"
    b"2026-03-15,Online,300\n2026-03-20,Tienda,20\n"
)


def test_dashboard_nace_compuesto_y_recalcula(servicio):
    proyecto = _proyecto_con_salida(servicio, CSV_VENTAS)
    dashboard = servicio.dashboard(proyecto)
    assert dashboard["arranque"]["hay_datos"] is True
    panel = dashboard["paneles"][0]
    assert panel["guardado"] is False
    piezas = {p["id"]: p for p in panel["definicion"]["piezas"]}
    # Pocas filas (6): nace en «Todo» con la tabla completa
    # (grupo 2, F2-17); el total es 750, no el último mes (320).
    assert piezas["arranque-medida"]["datos"]["valor"] == 750
    assert panel["definicion"]["arranque"]["primera_visita_hecha"] is False
    # Guardar no persiste la cifra: solo la receta.
    guardado = servicio.crear_panel_dashboard(
        proyecto, nombre="Mi resumen", definicion=panel["definicion"]
    )
    crudo = servicio.listar_paneles_dashboard(proyecto)[0]
    assert all(p["datos"] == {} for p in crudo["definicion"]["piezas"])
    # Al cargar se recalcula desde la salida.
    otra = servicio.dashboard(proyecto)
    piezas2 = {p["id"]: p for p in otra["paneles"][0]["definicion"]["piezas"]}
    assert piezas2["arranque-medida"]["datos"]["valor"] == 750
    assert guardado["nombre"] == "Mi resumen"


def test_crear_panel_arranque_api_y_sin_datos(servicio):
    proyecto = _proyecto_con_salida(servicio, CSV_VENTAS)
    cliente = TestClient(crear_app(servicio))
    respuesta = cliente.post(f"/api/proyectos/{proyecto}/dashboard/arranque")
    assert respuesta.status_code == 201, respuesta.text
    assert respuesta.json()["definicion"]["arranque"]["salida_id"]
    vacio = servicio.crear_proyecto("Vacío")["id"]
    dashboard = servicio.dashboard(vacio)
    assert dashboard["arranque"]["hay_datos"] is False
    assert dashboard["paneles"][0]["definicion"]["piezas"] == []
    respuesta = cliente.post(f"/api/proyectos/{vacio}/dashboard/arranque")
    assert respuesta.status_code == 400
    assert "Ejecutar" in respuesta.text


def test_copiar_a_otro_proyecto_sin_arranque_ni_cifras():
    arranque = componer_arranque(_salida_ventas())
    definicion = validar_definicion(arranque["definicion"])
    copia = definicion_para_otro_proyecto(definicion)
    assert "arranque" not in copia
    assert "Ventas limpias" not in str(copia)
    assert all(p["opciones"] == {} for p in copia["piezas"])


# --- Regresión F1 punto 9 ---------------------------------------------


def test_punto9_d1_duplicar_no_empuja_y_borrar_compacta():
    definicion = validar_definicion(
        {
            "piezas": [
                {
                    "id": "a",
                    "tipo": "texto",
                    "titulo": "A",
                    "posicion": {"x": 0, "y": 0, "ancho": 6, "alto": 2},
                    "datos": {"texto": "uno"},
                },
                {
                    "id": "b",
                    "tipo": "texto",
                    "titulo": "B",
                    "posicion": {"x": 0, "y": 2, "ancho": 6, "alto": 2},
                    "datos": {"texto": "dos"},
                },
            ]
        }
    )
    duplicada = duplicar_pieza(definicion, "a")
    posiciones = {p["id"]: p["posicion"] for p in duplicada["piezas"]}
    # Ni a ni b se han movido: la copia busca hueco libre.
    assert posiciones["a"]["y"] == 0
    assert posiciones["b"]["y"] == 2
    # Al borrar la de arriba, lo de abajo sube y cierra el hueco.
    sin_a = {**duplicada, "piezas": [p for p in duplicada["piezas"] if p["id"] != "a"]}
    compactada = compactar_definicion(sin_a)
    assert all(p["posicion"]["y"] == 0 for p in compactada["piezas"])
    assert "compactarTrasBorrar" in DASHBOARD_JS


def test_punto9_d2_pestanas_y_plantillas_caben_1366():
    # Pestañas en una fila con desplazamiento propio, sin empujar el
    # mapa; plantillas en dos columnas compactas.
    assert "#dashboard-paneles{display:flex" in INTERFAZ
    assert "overflow-x:auto" in INTERFAZ.split("#dashboard-paneles{")[1][:200]
    assert "grid-template-columns:1fr 1fr;gap:.5rem" in INTERFAZ


def test_punto9_d3_mensaje_no_se_hereda():
    assert "limpiarMensajeHeredado" in DASHBOARD_JS
    # Se limpia al cambiar de pestaña y al cambiar de proyecto.
    assert DASHBOARD_JS.count("limpiarMensajeHeredado()") >= 3


def test_visual_mapa_menus_flotantes_y_guia():
    for texto in (
        "Editar ▾",
        "Calcular ▾",
        "Traer ▾",
        "Componer desde mis salidas",
        "Repetir la visita guiada",
        "Borrar todo y empezar en blanco",
        'id="dashboard-contexto"',
        'id="dashboard-guia"',
        'id="dashboard-propuestas"',
    ):
        assert texto in INTERFAZ, texto
    assert "desplegable-flotante" in INTERFAZ
    assert ".desplegable-flotante{background:var(--superficie);backdrop-filter:none" in INTERFAZ
    for texto in (
        "pintarContexto",
        "pintarPropuestas",
        "aceptarPropuesta",
        "quitarPropuesta",
        "quizaPrimeraVisita",
        "data-guia-siguiente",
        "De dónde sale",
    ):
        assert texto in DASHBOARD_JS, texto
