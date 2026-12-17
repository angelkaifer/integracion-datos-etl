"""F3 Dashboard: interacción (Bloque 5 de la definición canónica).

Filtrar recalcula solo las afectadas marcadas, pulsar una barra
filtra el resto, bajar al detalle cuadra con la cifra, comparar
periodo/objetivo/otra categoría en un gesto, componer sigue vivo y
modificar desde el productor (diferido de F1) existe.
"""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from tests.test_dashboard_arranque_f2 import _salida_ventas

from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.dashboard_arranque import (
    calcular_pieza_arranque,
    componer_arranque,
    detalle_registros,
    filtros_para_pieza,
    interaccion_de_definicion,
)
from etlmaster.dashboard_paneles import validar_definicion
from etlmaster.persistencia import crear_repositorio

RAIZ = Path(__file__).resolve().parents[1]
DASHBOARD_JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(
    encoding="utf-8"
)
INTERFAZ = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")


@pytest.fixture()
def servicio(tmp_path):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/f3.db")
    yield Servicio(repo)
    repo.cerrar()


def _definicion():
    salida = _salida_ventas()
    arranque = componer_arranque(salida)
    return salida, arranque, validar_definicion(arranque["definicion"])


def _indicador(definicion):
    return next(
        p for p in definicion["piezas"]
        if p["opciones"]["arranque"]["rol"] == "indicador_medida"
    )


def test_armazon_trae_filtros_categoria_y_rango_con_afectadas():
    _salida, _arranque, definicion = _definicion()
    tipos = {f["datos"]["tipo_filtro"]: f for f in definicion["filtros"]}
    assert set(tipos) == {"periodo", "categoria", "rango"}
    # QA entera F2 0.11.96: el desglose mira el mismo subconjunto
    # que el total; excluirlo descuadraba las cifras.
    desglose = next(
        p for p in definicion["piezas"]
        if p["opciones"]["arranque"]["rol"] in ("desglose", "geo")
    )
    assert desglose["id"] in tipos["categoria"]["datos"]["afectadas"]
    assert _indicador(definicion)["id"] in tipos["categoria"]["datos"]["afectadas"]
    assert tipos["rango"]["datos"]["limites"]["minimo"] < (
        tipos["rango"]["datos"]["limites"]["maximo"]
    )


def test_filtro_categoria_y_rango_recalculan_y_cuadran_con_detalle():
    salida, arranque, definicion = _definicion()
    perfil = arranque["perfil"]
    indicador = _indicador(definicion)
    total = calcular_pieza_arranque(indicador, salida, perfil, "todo")
    online = calcular_pieza_arranque(
        indicador, salida, perfil, "todo",
        filtros_extra=[{"columna": "canal", "valores": ["Online"]}],
    )
    assert total["valor"] == 750
    assert online["valor"] == 400
    detalle = detalle_registros(
        indicador, salida, perfil, "todo",
        filtros_extra=[{"columna": "canal", "valores": ["Online"]}],
    )
    assert detalle["total_filas"] == 4
    assert detalle["suma_medida"] == online["valor"]
    rango = calcular_pieza_arranque(
        indicador, salida, perfil, "todo",
        filtros_extra=[{"columna": "importe", "desde": 100, "hasta": 1000}],
    )
    assert rango["valor"] == 600


def test_pulsar_barra_filtra_el_resto_no_la_pulsada():
    _salida, _arranque, definicion = _definicion()
    definicion["arranque"]["interaccion"] = {
        "cruce": {"columna": "canal", "valor": "Tienda",
                  "pieza_id": "arranque-tendencia"}
    }
    definicion = validar_definicion(definicion)
    interaccion = interaccion_de_definicion(definicion)
    tendencia = next(p for p in definicion["piezas"]
                     if p["id"] == "arranque-tendencia")
    assert filtros_para_pieza(interaccion, tendencia) == []
    assert filtros_para_pieza(interaccion, _indicador(definicion))


def test_comparar_objetivo_y_otra_categoria():
    salida, arranque, definicion = _definicion()
    perfil = arranque["perfil"]
    indicador = _indicador(definicion)
    objetivo = calcular_pieza_arranque(
        indicador, salida, perfil, "todo",
        comparacion={"modo": "objetivo", "objetivo": 500},
    )
    assert objetivo["comparacion"]["valor_anterior"] == 500
    assert "objetivo" in objetivo["comparacion"]["etiqueta"]
    tienda = calcular_pieza_arranque(
        indicador, salida, perfil, "todo",
        filtros_extra=[{"columna": "canal", "valores": ["Online"]}],
        comparacion={"modo": "categoria", "columna": "canal",
                     "valor": "Tienda"},
    )
    assert tienda["valor"] == 400
    assert tienda["comparacion"]["valor_anterior"] == 350


def test_interaccion_se_guarda_en_la_definicion_sin_cifras():
    _salida, _arranque, definicion = _definicion()
    definicion["arranque"]["interaccion"] = {
        "cruce": {"columna": "canal", "valor": "Tienda", "pieza_id": "x"},
        "comparacion": {"modo": "objetivo", "objetivo": 10},
    }
    guardada = validar_definicion(definicion)
    assert guardada["arranque"]["interaccion"]["cruce"]["valor"] == "Tienda"
    with pytest.raises(ValueError):
        mala = dict(definicion)
        mala["arranque"] = {"interaccion": {"comparacion": {"modo": "magia"}}}
        validar_definicion(mala)


def test_lienzo_marca_actualizando_y_no_repinta_todo():
    # Solo afectadas marcadas, resto sin parpadeo, responde o dice
    # que está trabajando (Bloque 5).
    assert "Actualizando…" in DASHBOARD_JS
    assert 'setAttribute("aria-busy", "true")' in DASHBOARD_JS
    assert "function repintarPieza" in DASHBOARD_JS
    assert "pintarGraficos([pieza.id])" in DASHBOARD_JS
    assert "/dashboard/recalcular" in DASHBOARD_JS
    assert "/dashboard/detalle" in DASHBOARD_JS
    assert "llega en la fase de interacción" not in DASHBOARD_JS
    # Pulsar barra/tramo/punto y bajar al detalle.
    assert 'grafico.on("click"' in DASHBOARD_JS
    assert "ponerCruce" in DASHBOARD_JS
    assert "Ver filas detrás" in DASHBOARD_JS
    assert 'id="dialogo-detalle-cifra"' in INTERFAZ
    # Comparar en un gesto y componer (arrastrar/redimensionar/deshacer).
    assert "data-comparar-aplicar" in DASHBOARD_JS
    assert "un objetivo" in DASHBOARD_JS
    assert "otra categoría" in DASHBOARD_JS
    assert "GridStack" in DASHBOARD_JS
    assert "function deshacer" in DASHBOARD_JS
    # Modificar desde el productor (diferido F1).
    assert "data-productor-banco" in DASHBOARD_JS
    assert "data-productor-actualizar" in DASHBOARD_JS
    assert "enviar-dashboard" in DASHBOARD_JS


def test_api_recalcular_solo_afectadas_y_detalle(servicio):
    cliente = TestClient(crear_app(servicio))
    proyecto = cliente.post(
        "/api/proyectos", json={"nombre": "F3"}
    ).json()
    # Sin salidas con filas, recalcular una pieza manual se declara
    # no recalculable en vez de fingir; afectada desconocida, error.
    definicion = {
        "version": 1, "modo_vista": "panel", "zoom": 1.0, "filtros": [],
        "piezas": [{
            "id": "manual", "tipo": "texto", "titulo": "Nota",
            "posicion": {"x": 0, "y": 0, "ancho": 4, "alto": 2},
            "bloqueada": False, "informe_id": None,
            "datos": {"texto": "hola"}, "opciones": {},
        }],
    }
    respuesta = cliente.post(
        f"/api/proyectos/{proyecto['id']}/dashboard/recalcular",
        json={"definicion": definicion, "afectadas": ["manual"]},
    )
    assert respuesta.status_code == 200, respuesta.text
    cuerpo = respuesta.json()
    assert cuerpo["piezas"] == []
    assert cuerpo["no_recalculables"][0]["id"] == "manual"
    error = cliente.post(
        f"/api/proyectos/{proyecto['id']}/dashboard/recalcular",
        json={"definicion": definicion, "afectadas": ["no-esta"]},
    )
    assert error.status_code >= 400
