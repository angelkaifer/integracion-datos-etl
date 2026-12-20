"""F3 grupo 1: estado de filtros y recálculo de afectadas (0.11.110).

Auditoría en app real sobre 0.11.108 (datos a mano 24 filas,
total 2.250 €): cifras cruzadas, peticiones solo afectadas y
«Actualizando…» cumplían; fallaban la carrera al filtrar dos
veces seguidas (la respuesta lenta pisaba las cifras del filtro
ya puesto), el error de red (filtro puesto y guardado con cifras
viejas), el anuncio de filtro sin datos y el chip E1A elegido
por Angel (ámbar «Filtro activo: … ×», no el teal «Solo …»).
Desarrollo no declara 0/0/0: eso es la QA del grupo.
"""

from pathlib import Path

from tests.test_dashboard_arranque_f2 import _salida_ventas

from etlmaster.dashboard_arranque import (
    calcular_pieza_arranque,
    componer_arranque,
    detalle_registros,
    interaccion_de_definicion,
)
from etlmaster.dashboard_paneles import validar_definicion

RAIZ = Path(__file__).resolve().parents[1]
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(
    encoding="utf-8")
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")


def _definicion():
    salida = _salida_ventas()
    arranque = componer_arranque(salida)
    return salida, arranque, validar_definicion(arranque["definicion"])


def _pieza(definicion, rol):
    return next(p for p in definicion["piezas"]
                if p["opciones"]["arranque"]["rol"] == rol)


def test_estado_unico_periodo_categoria_rango_cruce_sin_cifras():
    _salida, _arranque, definicion = _definicion()
    for filtro in definicion["filtros"]:
        receta = filtro["opciones"]["arranque"]
        if receta["rol"] == "filtro_categoria":
            filtro["datos"]["seleccion"] = ["Online"]
        elif receta["rol"] == "filtro_rango":
            filtro["datos"]["seleccion"] = {"desde": 100, "hasta": None}
        elif receta["rol"] == "filtro_periodo":
            filtro["datos"]["seleccion"] = "todo"
    definicion["arranque"]["interaccion"] = {
        "cruce": {"columna": "provincia", "valor": "Sevilla",
                  "valores": ["Sevilla"], "etiqueta": "Sevilla",
                  "pieza_id": "arranque-desglose"}}
    interaccion = interaccion_de_definicion(validar_definicion(definicion))
    origenes = [f["origen"] for f in interaccion["filtros_extra"]]
    assert origenes == ["categoria", "rango", "cruce"]
    assert interaccion["seleccion_periodo"] == "todo"
    # Solo estado de la persona: ninguna cifra viaja en la interacción.
    assert set(interaccion["filtros_extra"][0]) == {
        "columna", "valores", "origen"}
    assert set(interaccion["cruce"]) <= {
        "columna", "valor", "valores", "etiqueta", "pieza_id"}


def test_cifras_cruzadas_y_filtro_sin_datos():
    salida, arranque, definicion = _definicion()
    perfil = arranque["perfil"]
    indicador = _pieza(definicion, "indicador_medida")
    registros = _pieza(definicion, "indicador_registros")
    # Online (400 €, 4 filas) cuadra con el detalle.
    online = [{"columna": "canal", "valores": ["Online"]}]
    assert calcular_pieza_arranque(
        indicador, salida, perfil, "todo", filtros_extra=online
    )["valor"] == 400
    detalle = detalle_registros(
        indicador, salida, perfil, "todo", filtros_extra=online)
    assert detalle["total_filas"] == 4
    assert detalle["suma_medida"] == 400
    # Sin datos: «Sin datos», nunca un cero inventado; registros 0.
    vacio = [{"columna": "importe", "desde": 1000, "hasta": None}]
    medida = calcular_pieza_arranque(
        indicador, salida, perfil, "todo", filtros_extra=vacio)
    assert medida["valor"] is None
    assert medida["valor_formateado"] == "Sin datos"
    assert calcular_pieza_arranque(
        registros, salida, perfil, "todo", filtros_extra=vacio
    )["valor"] == 0


def test_solo_afectadas_y_marca_actualizando():
    # La petición lleva solo las afectadas de arranque; la pieza
    # manual no entra y su nodo no se repinta (app real).
    assert "function afectadasFiltro" in JS
    # Corrección F8 G2: una petición por afectada, llegada en
    # cualquier orden; el conjunto afectado es el mismo.
    assert "afectadas: [id]" in JS
    assert "unicas.map(pedirPieza)" in JS
    assert "function repintarPieza" in JS
    assert "Actualizando…" in JS
    assert 'setAttribute("aria-busy", "true")' in JS
    assert "if (!recalculada) { desmarcar(id); return; }" in JS
    assert "if (!recalculada) { desmarcar(id); return; }" in JS
    assert "querySelectorAll(\".marca-actualizando\")" in JS
    # El autosave de filtros no repinta el lienzo entero por las
    # cifras recalculadas que trae su respuesta (resto sin parpadeo).
    assert "const sinCifrasArranque" in JS
    assert "sinCifrasArranque(guardado.definicion)" in JS


def test_carrera_filtrar_dos_veces_solo_ultima_respuesta():
    assert "recalculoSeq: 0" in JS
    assert "const secuencia = ++PD.recalculoSeq" in JS
    assert JS.count('if (secuencia !== PD.recalculoSeq) return "superada"') == 2


def test_error_de_recalculo_revierte_el_estado():
    bloque = JS.split("function aplicarInteraccion")[1].split(
        "function ponerCruce")[0]
    assert "const antes = JSON.parse(JSON.stringify({" in bloque
    assert "if (resultado === false)" in bloque
    assert "definicion().filtros = antes.filtros" in bloque
    assert "El filtro no se ha aplicado" in JS


def test_foco_rango_enter_no_cae_a_body():
    # «1000» se repinta «1.000»: casar el foco por valor lo perdía.
    assert 'claves.includes("filtroRangoDesde")' in JS
    assert "if (destino && esRango) capturado.valor = undefined" in JS


def test_anuncio_filtro_sin_datos():
    assert "Sin datos con los filtros puestos: 0 filas." in JS
    assert 'receta.rol === "indicador_registros"' in JS


def test_chip_e1a_ambar_filtro_activo_y_foco_al_quitar():
    # E1A: chip ámbar en barra, texto y × quitable en un gesto.
    assert "Filtro activo: " in JS
    assert 'class="chip-cruce-quitar"' in JS
    assert "Quitar filtro activo: " in JS
    assert ">×</button>" in JS
    bloque = HTML.split("F3 grupo 1 estado filtros")[1]
    assert "background:#fef3c7;color:#92400e" in bloque
    assert "border:2px solid #d97706" in bloque
    assert "min-width:24px;min-height:24px" in bloque
    # Al quitar, el foco va al primer filtro, nunca a BODY.
    quitar = JS.split('barra.querySelector("[data-quitar-cruce]")')[1]
    assert 'barra.querySelector("[data-filtro-panel]")' in quitar[:900]
    assert "destino.focus({ preventScroll: true })" in quitar[:900]
