"""Grupo 2 F2: cifras/filtros (F2-3, F2-7 y F2-17 de QA 0.11.67)."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from tests.test_dashboard_arranque_f2 import _salida_ventas

from etlmaster import __version__
from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.dashboard_arranque import (
    calcular_pieza_arranque,
    componer_arranque,
    detalle_registros,
)
from etlmaster.dashboard_paneles import validar_definicion
from etlmaster.persistencia import crear_repositorio

RAIZ = Path(__file__).resolve().parents[1]
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(encoding="utf-8")
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")


def _pieza(arranque, rol):
    return next(
        p for p in arranque["definicion"]["piezas"] if p["opciones"]["arranque"]["rol"] == rol
    )


def _indicadores(arranque, salida, **kwargs):
    return {
        p["opciones"]["arranque"]["rol"]: calcular_pieza_arranque(
            p, salida, arranque["perfil"], "todo", **kwargs
        )
        for p in arranque["definicion"]["piezas"]
        if p["opciones"]["arranque"]["rol"].startswith("indicador")
    }


def test_version_01191():
    assert __version__ == "0.11.107"
    assert 'version = "0.11.107"' in (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.107" in HTML


# --- F2-3: filtros que filtran y comparación coherente ---


def test_f2_3_filas_y_resto_de_indicadores_siguen_el_filtro():
    salida = _salida_ventas()
    arranque = componer_arranque(salida)
    online = _indicadores(
        arranque, salida, filtros_extra=[{"columna": "canal", "valores": ["Online"]}]
    )
    assert online["indicador_medida"]["valor"] == 400
    # Filas era el periodo entero (6) aunque el filtro dejara 4.
    assert online["indicador_registros"]["valor"] == 4
    rango = _indicadores(
        arranque,
        salida,
        filtros_extra=[{"columna": "importe", "desde": 100.5, "hasta": None}],
    )
    assert rango["indicador_medida"]["valor"] == 500
    assert rango["indicador_registros"]["valor"] == 2


def test_f2_3_comparar_otra_categoria_es_resto_frente_a_ella_en_todos():
    salida = _salida_ventas()
    arranque = componer_arranque(salida)
    datos = _indicadores(
        arranque,
        salida,
        comparacion={"modo": "categoria", "columna": "canal", "valor": "Online"},
    )
    # Nunca total (750, incluye Online) frente a Online (400):
    # la cifra es el resto (Tienda, 350) frente a Online.
    assert datos["indicador_medida"]["valor"] == 350
    assert datos["indicador_medida"]["comparacion"]["valor_anterior"] == 400
    # Filas no dice «igual»: resto 2 frente a Online 4.
    assert datos["indicador_registros"]["valor"] == 2
    assert datos["indicador_registros"]["comparacion"]["valor_anterior"] == 4
    # La misma semántica y el mismo texto en todos los indicadores.
    etiquetas = {d["comparacion"]["etiqueta"] for d in datos.values()}
    assert etiquetas == {
        "resto de canal (todo lo que no es Online) frente a canal = Online (mismo periodo)"
    }
    for dato in datos.values():
        assert "Cifra de resto de canal" in (dato.get("resumen") or "")


def test_f2_3_comparar_con_elegida_es_elegida_frente_a_otra():
    salida = _salida_ventas()
    arranque = componer_arranque(salida)
    datos = _indicadores(
        arranque,
        salida,
        filtros_extra=[{"columna": "canal", "valores": ["Online"]}],
        comparacion={"modo": "categoria", "columna": "canal", "valor": "Tienda"},
    )
    assert datos["indicador_medida"]["valor"] == 400
    assert datos["indicador_medida"]["comparacion"]["valor_anterior"] == 350
    assert datos["indicador_registros"]["valor"] == 4
    assert datos["indicador_registros"]["comparacion"]["valor_anterior"] == 2
    assert (
        "canal = Online frente a canal = Tienda"
        in (datos["indicador_medida"]["comparacion"]["etiqueta"])
    )
    # Elegida = la de comparación: se explica, no se compara consigo.
    misma = _indicadores(
        arranque,
        salida,
        filtros_extra=[{"columna": "canal", "valores": ["Online"]}],
        comparacion={"modo": "categoria", "columna": "canal", "valor": "Online"},
    )
    assert misma["indicador_medida"]["valor"] == 400
    assert misma["indicador_medida"]["comparacion"]["valor_anterior"] is None
    assert "ya es «Online»" in misma["indicador_medida"]["comparacion"]["etiqueta"]


def test_f2_3_rango_un_solo_lado_y_fuera_de_limites_se_guarda():
    _salida, arranque = _salida_ventas(), None
    arranque = componer_arranque(_salida)
    definicion = validar_definicion(arranque["definicion"])
    rango = next(f for f in definicion["filtros"] if f["datos"]["tipo_filtro"] == "rango")
    rango["datos"]["seleccion"] = {"desde": 0, "hasta": None}
    guardada = validar_definicion(definicion)
    rango_g = next(f for f in guardada["filtros"] if f["datos"]["tipo_filtro"] == "rango")
    assert rango_g["datos"]["seleccion"] == {"desde": 0, "hasta": None}
    # Desde mayor que hasta nunca se guarda como filtro vivo:
    # entra como aviso en su hueco, declarado en la barra.
    rango["datos"]["seleccion"] = {"desde": 500, "hasta": 100}
    invalida = validar_definicion(definicion)
    rango_i = next(f for f in invalida["filtros"] if f["id"] == rango["id"])
    assert rango_i["datos"].get("aviso")


def test_f2_3_controles_categoria_y_rango_en_el_lienzo():
    # Botón con aria-expanded y Enter/Espacio explícitos, no <details>.
    assert "data-filtro-categoria-boton" in JS
    assert "aria-expanded" in JS
    assert 'evento.key === "Enter" || evento.key === " "' in JS
    assert '<details class="filtro-categoria">' not in JS
    assert "PD.filtrosAbiertos" in JS
    # Rango en texto decimal español, inválido explicado y conservado.
    assert "function parseNumeroEspanol" in JS
    assert 'inputmode="decimal"' in JS
    assert "filtro-rango-error" in JS
    assert "no se ha filtrado" in JS
    assert "PD.rangoSinAplicar" in JS
    # Tab sale del rango sin perder el foco al repintar (F2-3) y
    # Enter conserva selección/cursor del campo.
    assert 'evento.key === "Tab"' in JS
    assert "selectionStart" in JS
    assert "setSelectionRange" in JS
    assert "textoComparacionCategoria" in JS
    assert ".filtro-categoria-boton" in HTML
    assert ".orden-detalle" in HTML


# --- F2-7: buscador y orden del detalle sobre todo lo filtrado ---


def _salida_muchas():
    filas = []
    provincias = ["Sevilla", "Bilbao", "Madrid", "Cádiz"]
    for i in range(1, 241):
        filas.append(
            {
                "fecha": f"2026-{(i % 12) + 1:02d}-{(i % 27) + 1:02d}",
                "provincia": provincias[i % 4],
                "canal": "Online" if i % 2 else "Tienda",
                "importe": float(i),
                "pagado": i % 5 != 0,
            }
        )
    return {
        "id": "s1",
        "nombre": "Ventas",
        "columnas": [
            {"nombre": "fecha", "tipo": "fecha"},
            {"nombre": "provincia", "tipo": "texto"},
            {"nombre": "canal", "tipo": "texto"},
            {"nombre": "importe", "tipo": "numero"},
            {"nombre": "pagado", "tipo": "si_no"},
        ],
        "filas": filas,
        "num_filas": len(filas),
        "completo": True,
        "estado_datos": {"codigo": "actual", "etiqueta": "Al día"},
    }


def test_f2_7_buscador_busca_en_todo_no_en_la_muestra():
    salida = _salida_muchas()
    arranque = componer_arranque(salida)
    detalle = _pieza(arranque, "detalle")
    # La pieza trae muestra de 100; Bilbao tiene 60 filas de 240.
    datos = calcular_pieza_arranque(detalle, salida, arranque["perfil"], "todo")
    assert len(datos["filas"]) == 100
    buscado = detalle_registros(
        detalle, salida, arranque["perfil"], "todo", limite=100, buscar="Bilbao"
    )
    assert buscado["total_filas"] == 60
    assert buscado["total_sin_buscar"] == 240
    assert len(buscado["filas"]) == 60
    assert all(f["provincia"] == "Bilbao" for f in buscado["filas"])
    esperado = sum(f["importe"] for f in salida["filas"] if f["provincia"] == "Bilbao")
    assert buscado["sumas"]["importe"] == esperado
    # Sin acentos también encuentra, y sin coincidencias lo dice con 0.
    assert (
        detalle_registros(detalle, salida, arranque["perfil"], "todo", buscar="cadiz")[
            "total_filas"
        ]
        == 60
    )
    assert (
        detalle_registros(detalle, salida, arranque["perfil"], "todo", buscar="zzz")["total_filas"]
        == 0
    )


def test_f2_7_orden_por_tipo_y_huecos_al_final():
    salida = _salida_ventas()
    salida["filas"][0]["importe"] = None
    arranque = componer_arranque(salida)
    detalle = _pieza(arranque, "detalle")
    desc = detalle_registros(
        detalle,
        salida,
        arranque["perfil"],
        "todo",
        orden_columna="importe",
        orden_direccion="desc",
    )
    assert [f["importe"] for f in desc["filas"]] == [300, 200, 80, 50, 20, None]
    asc = detalle_registros(
        detalle,
        salida,
        arranque["perfil"],
        "todo",
        orden_columna="fecha",
        orden_direccion="asc",
    )
    assert [f["fecha"] for f in asc["filas"]] == sorted(f["fecha"] for f in salida["filas"])
    texto = detalle_registros(
        detalle,
        salida,
        arranque["perfil"],
        "todo",
        orden_columna="provincia",
        orden_direccion="asc",
    )
    assert [f["provincia"] for f in texto["filas"]] == sorted(
        (f["provincia"] for f in salida["filas"]),
        key=lambda v: v.replace("á", "a"),
    )
    with pytest.raises(ValueError):
        detalle_registros(detalle, salida, arranque["perfil"], "todo", orden_columna="no_esta")
    # Cabeceras ordenables con aria-sort en el lienzo; Enter ordena
    # explícito sin duplicar el clic nativo (F2-7).
    assert "data-orden-detalle" in JS
    assert "aria-sort" in JS
    assert "ordenarDesdeBoton" in JS
    assert 'evento.key !== "Enter"' in JS
    assert "refrescarDetalle" in JS


@pytest.fixture()
def servicio(tmp_path):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/g2.db")
    yield Servicio(repo)
    repo.cerrar()


def test_f2_7_api_detalle_buscar_y_ordenar(servicio):
    import uuid

    from etlmaster.dominio import Conexion, Nodo

    cliente = TestClient(crear_app(servicio))
    proyecto = cliente.post("/api/proyectos", json={"nombre": "G2"}).json()
    csv = "fecha;provincia;importe\n" + "\n".join(
        f"2026-01-{(i % 27) + 1:02d};{'Bilbao' if i % 3 else 'Sevilla'};{i}" for i in range(1, 31)
    )
    servicio.subir_fuente(proyecto["id"], "ventas.csv", csv.encode())
    nodos, _ = servicio.repo.cargar_flujo(proyecto["id"])
    fuente = next(n for n in nodos if n.tipo == "fuente")
    salida = Nodo(
        id=uuid.uuid4().hex,
        proyecto_id=proyecto["id"],
        tipo="salida",
        accion=None,
        fuente_id=None,
        nombre="Ventas limpias",
        parametros={},
        x=640.0,
        y=40.0,
    )
    conexion = Conexion(
        id=uuid.uuid4().hex,
        proyecto_id=proyecto["id"],
        origen_id=fuente.id,
        destino_id=salida.id,
        salida="correcta",
        puerto=0,
    )
    servicio.guardar_flujo(
        proyecto["id"],
        [
            {
                "id": n.id,
                "tipo": n.tipo,
                "accion": n.accion,
                "fuente_id": n.fuente_id,
                "nombre": n.nombre,
                "parametros": dict(n.parametros),
                "x": n.x,
                "y": n.y,
            }
            for n in [*nodos, salida]
        ],
        [
            {
                "id": conexion.id,
                "origen_id": conexion.origen_id,
                "destino_id": conexion.destino_id,
                "salida": conexion.salida,
                "puerto": conexion.puerto,
            }
        ],
    )
    servicio.ejecutar_transformacion(proyecto["id"])
    panel = servicio.crear_panel_arranque(proyecto["id"])
    definicion = panel["definicion"]
    # Pocas filas (30): nace en Todo, tabla completa.
    periodo = next(f for f in definicion["filtros"] if f["datos"]["tipo_filtro"] == "periodo")
    assert periodo["datos"]["seleccion"] == "todo"
    respuesta = cliente.post(
        f"/api/proyectos/{proyecto['id']}/dashboard/detalle",
        json={
            "definicion": definicion,
            "pieza_id": "arranque-detalle",
            "buscar": "Bilbao",
            "orden_columna": "importe",
            "orden_direccion": "desc",
        },
    )
    assert respuesta.status_code == 200, respuesta.text
    cuerpo = respuesta.json()
    assert cuerpo["total_filas"] == 20
    assert cuerpo["total_sin_buscar"] == 30
    assert all(f["provincia"] == "Bilbao" for f in cuerpo["filas"])
    importes = [f["importe"] for f in cuerpo["filas"]]
    assert importes == sorted(importes, reverse=True)
    assert cuerpo["sumas"]["importe"] == sum(importes)


# --- F2-17: pocas filas tabla completa; recorte declarado ---


def test_f2_17_pocas_filas_nace_en_todo_y_tabla_completa():
    salida = _salida_ventas()  # 6 filas, 3 meses
    arranque = componer_arranque(salida)
    periodo = next(
        f for f in arranque["definicion"]["filtros"] if f["datos"]["tipo_filtro"] == "periodo"
    )
    assert periodo["datos"]["seleccion"] == "todo"
    detalle = calcular_pieza_arranque(
        _pieza(arranque, "detalle"), salida, arranque["perfil"], "todo"
    )
    assert len(detalle["filas"]) == 6
    assert detalle["extras"]["recorte"]["deja_fuera"] == 0
    assert "todas en la tabla" in detalle["resumen"]


def test_f2_17_recorte_por_ultimo_periodo_declarado_y_quitable():
    salida = _salida_ventas()
    arranque = componer_arranque(salida)
    detalle = calcular_pieza_arranque(
        _pieza(arranque, "detalle"), salida, arranque["perfil"], "ultimo"
    )
    assert len(detalle["filas"]) == 2
    assert detalle["extras"]["recorte"] == {
        "filas_salida": 6,
        "filas_filtradas": 2,
        "deja_fuera": 4,
    }
    assert "2 de 6 filas" in detalle["resumen"]
    assert "dejan fuera 4" in detalle["resumen"]
    assert "«Todo» en Periodo" in detalle["resumen"]
    # Muchas filas sigue agregado/muestra honesta.
    muchas = _salida_muchas()
    arranque_m = componer_arranque(muchas)
    periodo_m = next(
        f for f in arranque_m["definicion"]["filtros"] if f["datos"]["tipo_filtro"] == "periodo"
    )
    assert periodo_m["datos"]["seleccion"] == "ultimo"
    detalle_m = calcular_pieza_arranque(
        _pieza(arranque_m, "detalle"), muchas, arranque_m["perfil"], "todo"
    )
    assert len(detalle_m["filas"]) == 100
    assert "Muestra de 100 de 240" in detalle_m["resumen"]
