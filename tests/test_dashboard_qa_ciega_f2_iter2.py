"""Regresión QA ciega F2 iter2 (D1-D9) sobre 0.11.55.

Comparación nunca contra la muestra, periodo sin valores honesto,
perfilado que no suma id/año/porcentaje, propuesta aplicada que
desaparece, visual 1366×768 sin recortes, temporal rota declarada,
varias salidas elegibles, tendencia que declara su rango y
rendimiento con 20.000 filas.
"""

import time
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
from etlmaster.persistencia import crear_repositorio

RAIZ = Path(__file__).resolve().parents[1]
INTERFAZ = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
DASHBOARD_JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(encoding="utf-8")


def _salida(columnas, filas, **extra):
    salida = {
        "id": "s1",
        "nombre": "Ventas finales",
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


def test_version_01156():
    assert __version__ == "0.11.117"
    assert 'version = "0.11.117"' in (RAIZ / "pyproject.toml").read_text(encoding="utf-8")


def test_d1_comparacion_nunca_contra_la_muestra():
    filas = [{"fecha": f"2026-0{1 + i // 15}-{(i % 27) + 1:02d}", "importe": 10} for i in range(30)]
    salida = _salida(
        [("fecha", "fecha"), ("importe", "numero")],
        filas,
        num_filas=5000,
        completo=False,
    )
    arranque = componer_arranque(salida)
    datos = calcular_pieza_arranque(
        _pieza(arranque, "arranque-registros"), salida, arranque["perfil"], "ultimo"
    )
    assert datos["valor"] == 5000
    # Ni +4.975 ni +19.900 %: sin comparación contra la muestra.
    assert datos["comparacion"]["valor_anterior"] is None
    assert datos["comparacion"]["variacion_absoluta"] is None
    assert "muestra" in datos["comparacion"]["etiqueta"]


def test_d2_ultimo_periodo_sin_valores_es_sin_datos_no_cero():
    filas = []
    for mes, importe in ((1, 100), (2, None)):
        for i in range(5):
            filas.append(
                {
                    "fecha": f"2026-{mes:02d}-{i + 1:02d}",
                    "zona": "Norte" if i % 2 else "Sur",
                    "importe": importe,
                }
            )
    salida = _salida([("fecha", "fecha"), ("zona", "texto"), ("importe", "numero")], filas)
    arranque = componer_arranque(salida)
    indicador = calcular_pieza_arranque(
        _pieza(arranque, "arranque-medida"), salida, arranque["perfil"], "ultimo"
    )
    assert indicador["valor"] is None
    assert indicador["valor_formateado"] == "Sin datos"
    assert indicador["comparacion"]["variacion_porcentual"] is None
    desglose = calcular_pieza_arranque(
        _pieza(arranque, "arranque-desglose"), salida, arranque["perfil"], "ultimo"
    )
    assert desglose["puntos"] and all(p["y"] is None for p in desglose["puntos"])
    assert "no son ceros" in desglose["resumen"]
    tendencia = calcular_pieza_arranque(
        _pieza(arranque, "arranque-tendencia"), salida, arranque["perfil"], "ultimo"
    )
    assert sum(p["y"] or 0 for p in tendencia["puntos"]) == 500
    assert tendencia["puntos"][-1]["y"] is None
    alertas = calcular_pieza_arranque(
        _pieza(arranque, "arranque-alertas"), salida, arranque["perfil"], "ultimo"
    )
    # importe sí alimenta la pantalla: la alerta no dice lo contrario.
    assert "No se propone ninguna pieza sobre ella" not in alertas["detalle"]
    assert "sin datos" in alertas["detalle"]


def test_d3_id_ano_y_porcentaje_no_son_medida():
    # cliente_id repetido: identificador, se cuenta distinto.
    filas = [{"cliente_id": 1 + i % 5, "canal": "Web" if i % 2 else "Tienda"} for i in range(30)]
    salida = _salida([("cliente_id", "entero"), ("canal", "texto")], filas)
    arranque = componer_arranque(salida)
    assert arranque["perfil"]["medida_principal"] is None
    roles = {c["nombre"]: c["rol"] for c in arranque["perfil"]["columnas"]}
    assert roles["cliente_id"] == "identificador"
    titulos = [p["titulo"] for p in arranque["definicion"]["piezas"]]
    assert not any("Total de cliente_id" in t or "Media de cliente_id" in t for t in titulos)
    distintos = calcular_pieza_arranque(
        _pieza(arranque, "arranque-distintos"), salida, arranque["perfil"], None
    )
    assert distintos["valor"] == 5
    # Solo año: dimensión, nunca «Total» 60.750.
    filas = [{"ano": 2024 + i % 3, "canal": "Web" if i % 2 else "Tienda"} for i in range(30)]
    salida = _salida([("ano", "entero"), ("canal", "texto")], filas)
    arranque = componer_arranque(salida)
    assert arranque["perfil"]["medida_principal"] is None
    assert not any("Total de ano" in p["titulo"] for p in arranque["definicion"]["piezas"])
    # Solo porcentaje: media 10 %, nunca total 100 %.
    filas = [{"descuento": 10, "canal": "Web" if i % 2 else "Tienda"} for i in range(10)]
    salida = _salida([("descuento", "porcentaje"), ("canal", "texto")], filas)
    arranque = componer_arranque(salida)
    assert arranque["perfil"]["medida_principal"] is None
    media = calcular_pieza_arranque(
        _pieza(arranque, "arranque-medida"), salida, arranque["perfil"], None
    )
    assert media["valor"] == 10
    # Inventario: nada de dispersión «stock frente a cliente_id».
    filas = [
        {
            "almacen": "Norte" if i % 2 else "Sur",
            "articulo": f"Art {i % 30:02d}",
            "stock": i,
            "cliente_id": 1 + i % 5,
        }
        for i in range(60)
    ]
    salida = _salida(
        [
            ("almacen", "texto"),
            ("articulo", "texto"),
            ("stock", "entero"),
            ("cliente_id", "entero"),
        ],
        filas,
    )
    arranque = componer_arranque(salida)
    assert arranque["perfil"]["medida_principal"] == "stock"
    assert not any("cliente_id" in p["titulo"] for p in arranque["propuestas"])


def test_d4_propuesta_aplicada_desaparece():
    # La visible se filtra por rol+columna ya en la pieza destino.
    assert "actual.rol === receta.rol && actual.columna === columna" in DASHBOARD_JS
    assert "Ya aplicada (D4)" in DASHBOARD_JS


def test_d5_visual_1366_sin_recortes():
    for texto in (
        "body:has(#etapa-informes.visible) .barra{padding-top:.3rem",
        ".pestana-panel{text-align:left;justify-content:flex-start;max-width:260px}",
        "#menu-dashboard-calcular{min-width:min(92vw,500px)",
        ".propuesta-arranque{flex-direction:row",
        ".dashboard-contexto #dashboard-contexto-texto>span{overflow:visible",
    ):
        assert texto in INTERFAZ, texto
    # Etiquetas de filtro cortas: caben en el desplegable.
    filas = [{"fecha": f"2026-{mes:02d}-15", "importe": 10} for mes in (1, 2, 3) for _ in range(3)]
    arranque = componer_arranque(_salida([("fecha", "fecha"), ("importe", "numero")], filas))
    etiquetas = [o["etiqueta"] for o in arranque["definicion"]["filtros"][0]["datos"]["opciones"]]
    assert etiquetas[:2] == ["Último (frente al anterior)", "Todo (sin comparación)"]
    # Contexto con fechas cortas, sin truncar.
    assert "15/01/2026 a 15/03/2026" in arranque["contexto"]["periodo"]


def test_d6_temporal_rota_declarada_no_inexistente():
    filas = [
        {
            "fecha": f"2026-01-{i + 1:02d}" if i < 8 else None,
            "canal": "Web" if i % 2 else "Tienda",
            "importe": 10,
        }
        for i in range(20)
    ]
    salida = _salida([("fecha", "fecha"), ("canal", "texto"), ("importe", "numero")], filas)
    arranque = componer_arranque(salida)
    perfil = arranque["perfil"]
    assert perfil["temporal"] is None
    assert perfil["temporal_rota"] == {
        "nombre": "fecha",
        "pct_vacios": 60.0,
        "imposibles": 0,
    }
    # F3: sin temporal no hay filtro de periodo; categoría/rango sí.
    assert all(f["datos"]["tipo_filtro"] != "periodo"
               for f in arranque["definicion"]["filtros"])
    assert "columna temporal «fecha» rota (60 % vacía)" in arranque["contexto"]["periodo"]
    assert "sin columna temporal" not in arranque["contexto"]["periodo"]
    indicador = calcular_pieza_arranque(
        _pieza(arranque, "arranque-medida"), salida, perfil, "ultimo"
    )
    assert "rota" in indicador["comparacion"]["etiqueta"]
    # La guía también la nombra rota, no inexistente.
    assert "perfil.temporal_rota" in DASHBOARD_JS
    assert "está rota" in DASHBOARD_JS


@pytest.fixture()
def servicio(tmp_path):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/f2iter2.db")
    yield Servicio(repo)
    repo.cerrar()


def _proyecto_tres_salidas(servicio):
    proyecto = servicio.crear_proyecto("Tres salidas")
    servicio.subir_fuente(
        proyecto["id"],
        "datos.csv",
        b"fecha,canal,importe\n2026-01-15,Online,100\n2026-02-15,Online,200\n"
        b"2026-03-15,Tienda,300\n",
    )
    flujo = servicio.obtener_flujo(proyecto["id"])
    fuente = next(n for n in flujo["nodos"] if n["tipo"] == "fuente")
    nodos = list(flujo["nodos"])
    conexiones = []
    for indice, nombre in enumerate(("Ventas finales", "Copia ventas", "Otra salida"), 1):
        nodos.append(
            {
                "id": f"salida-{indice}",
                "tipo": "salida",
                "accion": None,
                "fuente_id": None,
                "nombre": nombre,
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
    return proyecto["id"]


def test_d7_varias_salidas_se_mencionan_y_se_eligen(servicio):
    proyecto = _proyecto_tres_salidas(servicio)
    dashboard = servicio.dashboard(proyecto)
    salidas = dashboard["arranque"]["salidas"]
    assert [s["nombre"] for s in salidas] == [
        "Ventas finales",
        "Copia ventas",
        "Otra salida",
    ]
    assert [s["principal"] for s in salidas] == [True, False, False]
    assert all(s["con_filas"] for s in salidas)
    # Elegir la tercera compone desde ella, también por API.
    cliente = TestClient(crear_app(servicio))
    respuesta = cliente.post(
        f"/api/proyectos/{proyecto}/dashboard/arranque",
        json={"salida_id": salidas[2]["id"]},
    )
    assert respuesta.status_code == 201, respuesta.text
    assert respuesta.json()["nombre"] == "Resumen de Otra salida"
    # La pantalla menciona las demás y ofrece componer desde cada una.
    assert "salidas más" in DASHBOARD_JS
    assert "data-componer-salida" in DASHBOARD_JS
    assert "Tus salidas finales" in DASHBOARD_JS


def test_d8_tendencia_declara_que_ignora_el_filtro():
    filas = []
    for mes, base in ((1, 10), (2, 20), (3, 30)):
        for i in range(25):
            filas.append({"fecha": f"2026-{mes:02d}-{(i % 27) + 1:02d}", "importe": base + i})
    salida = _salida([("fecha", "fecha"), ("importe", "numero")], filas)
    arranque = componer_arranque(salida)
    tendencia = calcular_pieza_arranque(
        _pieza(arranque, "arranque-tendencia"), salida, arranque["perfil"], "2026-01"
    )
    assert "Todo el rango" in tendencia["resumen"]
    assert "no recorta la tendencia" in tendencia["resumen"]
    # Y la nota se pinta en la pieza, no queda en los datos.
    assert "datos.resumen" in DASHBOARD_JS


def test_d9_20000_filas_camino_completo_con_margen():
    provincias = ["Sevilla"] * 15 + ["Cádiz"] * 5 + ["Málaga"] * 3 + ["Granada"] * 2
    canales = ["Tienda", "Web", "Teléfono"]
    filas = [
        {
            "fecha": f"2026-{1 + (i % 12):02d}-{(i % 27) + 1:02d}",
            "provincia": provincias[i % 25],
            "canal": canales[i % 3],
            "producto": f"Producto {i % 25:02d}",
            "importe": i % 97,
            "unidades": i % 4,
            "pagado": i % 5 != 0,
            "pedido_id": f"PED-{i}",
        }
        for i in range(20000)
    ]
    salida = _salida(
        [
            ("fecha", "fecha"),
            ("provincia", "texto"),
            ("canal", "texto"),
            ("producto", "texto"),
            ("importe", "numero"),
            ("unidades", "entero"),
            ("pagado", "si_no"),
            ("pedido_id", "texto"),
        ],
        filas,
    )
    inicio = time.perf_counter()
    arranque = componer_arranque(salida)
    for propuesta in arranque["propuestas"]:
        calcular_pieza_arranque(propuesta["pieza"], salida, arranque["perfil"], "ultimo")
    perfil2 = perfilar_salida(salida)
    for pieza in arranque["definicion"]["piezas"]:
        calcular_pieza_arranque(pieza, salida, perfil2, "ultimo")
    segundos = time.perf_counter() - inicio
    # Antes 8,52 s sin BD ni red; la promesa es <10 s en pantalla.
    assert segundos < 4, f"camino completo 20k: {segundos:.2f} s"
