"""Corrección Grupo 2 F3 tras la primera QA de 0.11.119 (0.11.120).

Primera QA: 15 = 11 cumple + 3 parcial (5, 6, 7) + 1 defecto (4).
Solo Grupo 2, pieza más chica a más grande. Desarrollo no declara
0/0/0: cierre solo con re-QA acotada a 4, 5, 6, 7 + vecinos y QA
entera del grupo 15/15 en 0/0/0.
"""

from pathlib import Path

import pytest
from tests.test_dashboard_arranque_f2 import _salida_ventas

from etlmaster import __version__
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


def _indicador(definicion):
    return next(
        p for p in definicion["piezas"]
        if p["opciones"]["arranque"]["rol"] == "indicador_medida"
    )


def test_p4_etiqueta_numerica_no_rechaza_el_cruce():
    # Defecto: clic en dispersión (unidades = 3) mandaba la
    # etiqueta numérica y el servidor respondía 400. El lienzo la
    # manda texto y el servidor declara la numérica guardada.
    assert "etiqueta: String(etiqueta ?? valor)" in JS
    _salida, _arranque, definicion = _definicion()
    definicion["arranque"]["interaccion"] = {
        "cruce": {"columna": "importe", "valor": 100,
                  "valores": [100], "etiqueta": 100,
                  "pieza_id": "x"}
    }
    guardada = validar_definicion(definicion)
    cruce = guardada["arranque"]["interaccion"]["cruce"]
    assert cruce["etiqueta"] == "100"
    assert cruce["valor"] == 100


def test_p6_otros_filtra_excluyendo_las_nombradas():
    # «Otros» filtra el resto agrupado excluyendo las nombradas:
    # lista acotada en la definición, cuentas a mano. Ventas:
    # Online 400 (100+200+80+20), Tienda 350 (50+300), total 750.
    salida, arranque, definicion = _definicion()
    perfil = arranque["perfil"]
    indicador = _indicador(definicion)
    definicion["arranque"]["interaccion"] = {
        "cruce": {"columna": "canal", "valor": "Otros",
                  "valores": ["Online"],
                  "etiqueta": "Otros (suma de las restantes)",
                  "pieza_id": "x", "excluir": True}
    }
    guardada = validar_definicion(definicion)
    cruce = guardada["arranque"]["interaccion"]["cruce"]
    assert cruce["excluir"] is True
    interaccion = interaccion_de_definicion(guardada)
    filtro = next(f for f in interaccion["filtros_extra"]
                  if f["origen"] == "cruce")
    assert filtro["excluir"] is True
    datos = calcular_pieza_arranque(
        indicador, salida, perfil, "todo",
        filtros_extra=interaccion["filtros_extra"])
    assert datos["valor"] == 350
    detalle = detalle_registros(
        indicador, salida, perfil, "todo",
        filtros_extra=[{"columna": "canal", "valores": ["Online"],
                        "excluir": True}])
    assert detalle["total_filas"] == 2
    assert detalle["suma_medida"] == 350
    # Excluir no booleano se rechaza, no se ignora.
    definicion["arranque"]["interaccion"]["cruce"]["excluir"] = "si"
    with pytest.raises(ValueError):
        validar_definicion(definicion)


def test_p6_otros_boton_canvas_teclado_sin_silencio():
    assert 'data-cruce-valor="Otros"' in JS
    assert "cruzarPorOtros" in JS
    assert "esOtrosAgrupado" in JS
    # Ya no se declara imposible filtrar por «Otros».
    assert "no se puede filtrar por ella" not in JS
    assert "no se puede ' +\n            'filtrar por «Otros»" not in JS


def test_p7_otros_entra_en_e1a_atenuada_y_elegida():
    # La fila «Otros» lleva claseCruce como las nombradas y el
    # CSS la atenúa/resalta; con exclusión solo ella es elegida.
    assert 'claseCruce(receta.columna, "Otros", ETIQUETA_OTROS)' in JS
    assert ".desglose-otros.cruce-atenuada{opacity:.45}" in HTML
    assert ".desglose-otros.cruce-elegida{" in HTML
    assert "if (cruce.excluir) {" in JS


def test_p5_primer_clic_mapa_filtra_y_profundiza():
    bloque = JS.split('grafico.on("click", (param) => {')[1].split(
        "pintarMapa(PD.geoJsonCache")[0]
    assert "profundizarGeo(pieza, fila);" in bloque
    assert bloque.count("ponerCruce(receta.columna") == 2
    # Resumen veraz y gestos separados intactos.
    assert "Pulsa un territorio para filtrar y ver dentro" in JS
    assert 'data-geo-ver="' in JS
    assert 'data-geo-filtrar="' in JS


def test_version_01120():
    assert __version__ == "0.11.120"
    assert 'version = "0.11.120"' in (
        RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.120" in HTML
