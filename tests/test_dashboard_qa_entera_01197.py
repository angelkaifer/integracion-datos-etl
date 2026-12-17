"""QA entera F2 0.11.96: regresiones corregidas en 0.11.97.

Excepciones de Angel que no se reabren aquí: guía C flotante sin
«Saltar», desplegables opacos y estado sin R ya verificado en el
grupo 6. Parcial no es corregido: estos tests no cierran la QA.
"""

from copy import deepcopy
from pathlib import Path
import time

import pytest

from etlmaster.aplicacion import Servicio
from etlmaster.dashboard_arranque import (
    calcular_pieza_arranque,
    componer_arranque,
    filtros_para_pieza,
    perfilar_salida,
)
from etlmaster.dashboard_paneles import validar_definicion
from etlmaster.persistencia import crear_repositorio

RAIZ = Path(__file__).resolve().parents[1]
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(encoding="utf-8")
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")


def _salida_qa():
    filas = []
    for i in range(120):
        filas.append(
            {
                "fecha": f"2025-{i % 12 + 1:02d}-15",
                "canal": "Online" if i % 2 else "Tienda",
                "provincia": ["Sevilla", "Cádiz", "Huelva", "Málaga"][i % 4],
                "importe": 100 + (i % 17),
                "pagado": i % 3 != 0,
                "id_pedido": i + 1,
                "notas": "única" if i == 0 else None,
                "descuento_roto": 10 if i % 5 == 0 else None,
            }
        )
    filas[4]["importe"] = -999
    return {
        "id": "s1",
        "nombre": "Ventas QA",
        "columnas": [
            {"nombre": "fecha", "tipo": "fecha"},
            {"nombre": "canal", "tipo": "texto"},
            {"nombre": "provincia", "tipo": "texto"},
            {"nombre": "importe", "tipo": "numero"},
            {"nombre": "pagado", "tipo": "si_no"},
            {"nombre": "id_pedido", "tipo": "entero"},
            {"nombre": "notas", "tipo": "texto"},
            {"nombre": "descuento_roto", "tipo": "numero"},
        ],
        "filas": filas,
        "num_filas": len(filas),
        "completo": True,
        "estado_datos": {
            "codigo": "actual",
            "etiqueta": "Al día",
            "ejecutado_en": "2026-12-16T10:00:00+00:00",
        },
    }


def _pieza(arranque, rol):
    return next(
        pieza
        for pieza in arranque["definicion"]["piezas"]
        if pieza["opciones"]["arranque"]["rol"] == rol
    )


def _texto_datos(datos):
    return " ".join(
        str(datos.get(clave) or "")
        for clave in ("resumen", "mensaje", "detalle")
    ) + " " + " ".join(datos.get("avisos") or [])


def test_objetivo_compara_indicador_y_alcance_se_declara():
    salida = _salida_qa()
    arranque = componer_arranque(salida)
    indicador = _pieza(arranque, "indicador_medida")
    datos = calcular_pieza_arranque(
        indicador,
        salida,
        arranque["perfil"],
        "ultimo",
        comparacion={"modo": "objetivo", "objetivo": 1000},
    )
    assert datos["comparacion"]["valor_anterior"] == 1000
    assert "objetivo 1.000" in datos["comparacion"]["etiqueta"]
    # La comparación ya no desaparece si el resumen avisa de un extremo.
    assert "/extremo|imposible/.test(datos.resumen)" not in JS
    assert "Solo «" in JS and "compara el indicador principal" in JS
    assert "el resto sigue frente " in JS
    assert "Sin indicador de medida principal" in JS


def test_extremo_acotado_al_subconjunto_y_a_la_pieza():
    salida = _salida_qa()
    arranque = componer_arranque(salida)
    perfil = arranque["perfil"]
    medida = _pieza(arranque, "indicador_medida")
    proporcion = _pieza(arranque, "indicador_booleana")
    tendencia = _pieza(arranque, "tendencia")
    desglose = _pieza(arranque, "desglose")

    assert "−999" in _texto_datos(
        calcular_pieza_arranque(medida, salida, perfil, "todo")
    )
    assert "−999" not in _texto_datos(
        calcular_pieza_arranque(medida, salida, perfil, "ultimo")
    )
    assert "−999" not in _texto_datos(
        calcular_pieza_arranque(proporcion, salida, perfil, "todo")
    )
    assert "−999" in _texto_datos(
        calcular_pieza_arranque(tendencia, salida, perfil, "ultimo")
    )
    assert "−999" not in _texto_datos(
        calcular_pieza_arranque(
            tendencia,
            salida,
            perfil,
            "todo",
            filtros_extra=[{"columna": "importe", "desde": 0, "hasta": None}],
        )
    )
    assert "−999" not in _texto_datos(
        calcular_pieza_arranque(desglose, salida, perfil, "ultimo")
    )


def test_desglose_mismo_subconjunto_categoria_y_rango_cuadra():
    salida = _salida_qa()
    arranque = componer_arranque(salida)
    perfil = arranque["perfil"]
    medida = _pieza(arranque, "indicador_medida")
    desglose = _pieza(arranque, "desglose")
    filtros = [
        {"columna": "canal", "valores": ["Online"], "origen": "categoria"},
        {"columna": "importe", "desde": 105, "hasta": None, "origen": "rango"},
    ]
    total = calcular_pieza_arranque(
        medida, salida, perfil, "todo", filtros_extra=filtros
    )
    reparto = calcular_pieza_arranque(
        desglose, salida, perfil, "todo", filtros_extra=filtros
    )
    assert sum(punto["y"] for punto in reparto["puntos"]) == total["valor"]

    interaccion = {"filtros_extra": filtros}
    assert filtros_para_pieza(interaccion, desglose) == filtros
    for filtro in arranque["definicion"]["filtros"]:
        assert desglose["id"] in filtro["datos"]["afectadas"]
        assert _pieza(arranque, "tendencia")["id"] in filtro["datos"]["afectadas"]


def test_notas_casi_vacias_son_texto_y_rota_no_sana():
    perfil = perfilar_salida(_salida_qa())
    columnas = {columna["nombre"]: columna for columna in perfil["columnas"]}
    assert columnas["notas"]["rol"] == "texto"
    assert columnas["descuento_roto"]["sana"] is False
    # Modificar solo ofrece sanas; la actual rota se marca, no se
    # ofrecen otras rotas como elegibles.
    assert "((c.utilizable ?? c.sana) || c.nombre === medidaActualPrevia)" in JS
    assert "((c.utilizable ?? c.sana) || c.nombre === receta.columna" in JS
    assert '" (rota: "' in JS


def test_procedencia_estado_vigente_y_rango_sin_none():
    salida = _salida_qa()
    arranque = componer_arranque(salida)
    medida = _pieza(arranque, "indicador_medida")
    todo = calcular_pieza_arranque(
        medida, salida, arranque["perfil"], "todo"
    )["extras"]["procedencia"]
    ultimo = calcular_pieza_arranque(
        medida, salida, arranque["perfil"], "ultimo"
    )["extras"]["procedencia"]
    assert "Filtro de periodo: todo el periodo." in todo
    assert "Filtro de periodo puesto: último periodo." in ultimo
    assert "puesto: ultimo" not in ultimo

    casos = [
        ({"desde": 150, "hasta": None}, "importe desde 150."),
        ({"desde": None, "hasta": 200}, "importe hasta 200."),
        ({"desde": 150, "hasta": 200}, "importe entre 150 y 200."),
    ]
    for rango, esperado in casos:
        procedencia = calcular_pieza_arranque(
            medida,
            salida,
            arranque["perfil"],
            "todo",
            filtros_extra=[{"columna": "importe", **rango}],
        )["extras"]["procedencia"]
        assert esperado in procedencia
        assert "None" not in procedencia


def test_calor_sigue_propuesto_con_mapa_y_aceptar_recalcula():
    filas = []
    for i in range(240):
        filas.append(
            {
                "fecha": f"2025-{i % 12 + 1:02d}-15",
                "canal": "Online" if (i // 4) % 2 else "Tienda",
                "provincia": ["Sevilla", "Cádiz", "Huelva", "Málaga"][i % 4],
                "importe": 100 + (i % 4) * 50,
                "pagado": True,
                "id_pedido": i + 1,
            }
        )
    salida = {
        "id": "geo",
        "nombre": "Geo",
        "columnas": [
            {"nombre": "fecha", "tipo": "fecha"},
            {"nombre": "canal", "tipo": "texto"},
            {"nombre": "provincia", "tipo": "texto"},
            {"nombre": "importe", "tipo": "numero"},
            {"nombre": "pagado", "tipo": "si_no"},
            {"nombre": "id_pedido", "tipo": "entero"},
        ],
        "filas": filas,
        "num_filas": len(filas),
        "completo": True,
        "estado_datos": {
            "codigo": "actual",
            "etiqueta": "Al día",
            "ejecutado_en": "2026-12-16T10:00:00+00:00",
        },
    }
    arranque = componer_arranque(salida)
    assert _pieza(arranque, "geo")["opciones"]["arranque"]["columna"] == "provincia"
    assert any(
        propuesta["pieza"]["opciones"]["arranque"]["rol"] == "mapa_calor"
        for propuesta in arranque["propuestas"]
    )
    assert '["mapa_calor", "mapa_puntos", "dispersion",' in JS
    aceptar = JS.split("async function aceptarPropuesta")[1].split(
        "function quitarPropuesta"
    )[0]
    assert "recalcularAfectadas([pieza.id]" in aceptar
    assert "con el filtro puesto" in aceptar


def test_tipo_inventado_aviso_en_hueco_sin_tumbar_panel():
    definicion = validar_definicion(
        {
            "version": 1,
            "modo_vista": "panel",
            "zoom": 1.0,
            "filtros": [],
            "piezas": [
                {
                    "id": "inventada",
                    "tipo": "tarta_3d",
                    "titulo": "Inventada",
                    "posicion": {"x": 0, "y": 0, "ancho": 4, "alto": 2},
                    "bloqueada": False,
                    "informe_id": None,
                    "datos": {},
                    "opciones": {},
                },
                {
                    "id": "nota",
                    "tipo": "texto",
                    "titulo": "Nota",
                    "posicion": {"x": 4, "y": 0, "ancho": 4, "alto": 2},
                    "bloqueada": False,
                    "informe_id": None,
                    "datos": {"texto": "sigue"},
                    "opciones": {},
                },
            ],
        }
    )
    aviso, nota = definicion["piezas"]
    assert aviso["tipo"] == "texto"
    assert aviso["datos"]["motivo"] == "tipo_no_reconocido"
    assert "catálogo" in aviso["datos"]["texto"]
    assert nota["datos"]["texto"] == "sigue"


def test_comparacion_incompleta_no_envenena_guardado():
    definicion = validar_definicion(
        {
            "version": 1,
            "modo_vista": "panel",
            "zoom": 1.0,
            "filtros": [],
            "piezas": [],
            "arranque": {
                "interaccion": {"comparacion": {"modo": "objetivo"}}
            },
        }
    )
    assert "interaccion" not in definicion["arranque"]
    assert "PD.compararModoPendiente = modoComparar.value" in JS


@pytest.fixture()
def servicio(tmp_path):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/qa-entera.db")
    yield Servicio(repo)
    repo.cerrar()


def test_solo_filtros_no_crea_version_historial(servicio):
    proyecto = servicio.crear_proyecto("QA")["id"]
    panel = servicio.crear_panel_dashboard(proyecto, plantilla="resumen")
    definicion = deepcopy(panel["definicion"])
    definicion["filtros"] = [
        {
            "id": "periodo",
            "tipo": "filtro",
            "titulo": "Periodo",
            "posicion": {"x": 0, "y": 0, "ancho": 3, "alto": 2},
            "bloqueada": False,
            "informe_id": None,
            "datos": {
                "tipo_filtro": "periodo",
                "seleccion": "todo",
                "opciones": [
                    {"valor": "ultimo", "etiqueta": "Último"},
                    {"valor": "todo", "etiqueta": "Todo"},
                ],
                "afectadas": [],
            },
            "opciones": {},
        }
    ]
    servicio.guardar_panel_dashboard(
        proyecto, panel["id"], definicion=definicion, motivo="Con filtro"
    )
    assert len(servicio.versiones_panel_dashboard(proyecto, panel["id"])) == 1
    definicion["filtros"][0]["datos"]["seleccion"] = "ultimo"
    definicion.setdefault("arranque", {})["interaccion"] = {
        "comparacion": {"modo": "objetivo", "objetivo": 1000}
    }
    servicio.guardar_panel_dashboard(
        proyecto,
        panel["id"],
        definicion=definicion,
        motivo="Recordar periodo, filtros y objetivo",
    )
    assert len(servicio.versiones_panel_dashboard(proyecto, panel["id"])) == 1

    cambiada = deepcopy(definicion)
    cambiada["modo_vista"] = "historia"
    servicio.guardar_panel_dashboard(
        proyecto, panel["id"], definicion=cambiada, motivo="Vista"
    )
    assert [
        version["motivo"]
        for version in servicio.versiones_panel_dashboard(proyecto, panel["id"])
    ] == ["Vista", "Con filtro"]


def test_100k_formato_miles_y_rendimiento_razonable():
    filas = [
        {
            "fecha": f"2025-{i % 12 + 1:02d}-15",
            "canal": "Online" if i % 2 else "Tienda",
            "provincia": ["Sevilla", "Cádiz", "Huelva", "Málaga"][i % 4],
            "importe": 100 + (i % 17),
            "pagado": i % 3 != 0,
            "id_pedido": i + 1,
        }
        for i in range(100_000)
    ]
    salida = {
        "id": "cienmil",
        "nombre": "Cien mil",
        "columnas": [
            {"nombre": "fecha", "tipo": "fecha"},
            {"nombre": "canal", "tipo": "texto"},
            {"nombre": "provincia", "tipo": "texto"},
            {"nombre": "importe", "tipo": "numero"},
            {"nombre": "pagado", "tipo": "si_no"},
            {"nombre": "id_pedido", "tipo": "entero"},
        ],
        "filas": filas,
        "num_filas": 100_000,
        "completo": True,
        "estado_datos": {
            "codigo": "actual",
            "etiqueta": "Al día",
            "ejecutado_en": "2026-12-16T10:00:00+00:00",
        },
    }
    inicio = time.perf_counter()
    arranque = componer_arranque(salida)
    segundos = time.perf_counter() - inicio
    assert "100.000 filas" in arranque["contexto"]["periodo"]
    assert "100000 filas" not in arranque["contexto"]["periodo"]
    # Holgado a propósito: regresión de orden, no cronómetro frágil.
    assert segundos < 8


def test_cliente_cabecera_aria_orden_fullscreen_guia_y_otros():
    assert 'class="pieza-cabecera"' in JS
    assert ".pieza-cabecera{display:flex" in HTML
    assert ".pieza-cabecera .boton-procedencia" in HTML
    assert "position:static;flex:0 0 auto;min-height:36px" in HTML
    assert "padding-right:.8rem" in HTML
    assert 'aria-label="Comparar contra"' in JS
    assert 'aria-label="Objetivo de comparación"' in JS
    assert 'aria-label="Categoría con la que comparar"' in JS
    assert "'\" aria-label=\"' + escapar(filtro.titulo)" in JS
    assert "evento.__ordenDetalleTratado = true" in JS
    assert 'boton.closest("[data-pieza]")' in JS
    assert 'document.querySelector(".pieza-dashboard.vista-ampliada")' in JS
    assert "const hayPeriodo =" in JS
    assert "de todo el periodo: " in JS
    assert "Sin columna temporal no hay periodo anterior" in JS
    assert "«Otros» " in JS
    assert "«Otros» " in JS
    assert "Math.max(38," in JS
    # 0.11.99: compacto siempre que la celda no es completa.
    assert 'zona.classList.toggle("compacto", celdaEsCompacta(celda))' in JS


def test_cliente_geo_titulo_y_nombres_consistentes():
    assert '"¿Dónde pasa? Mapa por "' in JS
    assert '"provincias"' in JS
    assert '"municipios"' in JS
    assert '"comunidades"' in JS
    assert '"Comunitat Valenciana": "Valencia"' not in JS
    assert "x: nombreCortoGeo(fila.nombre)" in JS
    assert "escapar(nombreCortoGeo(estadoGeo.comunidadNombre))" in JS
