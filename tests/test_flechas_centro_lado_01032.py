"""Flechas del lienzo ancladas al centro de un lado (0.10.32).

Corrección de Angel: las conexiones acababan en posiciones raras
porque siempre salían del centro inferior y llegaban al centro
superior en línea recta, cruzando las tarjetas cuando el destino
estaba a un lado o encima; además se medían antes de rellenar el
estado del nodo, con una altura vieja. Ahora el eje se elige por la
dirección dominante, la curva sale y entra perpendicular por el
centro del lado y la punta termina exactamente en ese centro.
"""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

HTML = (Path(__file__).resolve().parent.parent / "src" / "etlmaster" / "interfaz.html").read_text(
    encoding="utf-8"
)


def _geometrias(casos: list[tuple[dict, dict]]) -> list[dict]:
    """Ejecuta en Node las funciones puras de geometría de la interfaz."""
    node = shutil.which("node")
    if node is None:
        pytest.skip("sin Node para ejecutar la geometría de la interfaz")
    inicio = HTML.index("const NORMAL_LADO")
    fin = HTML.index("function pintarConexiones()", inicio)
    script = (
        HTML[inicio:fin]
        + "\nconst casos = "
        + json.dumps(casos)
        + ";\nconsole.log(JSON.stringify(casos.map(([a, b]) => geometriaConexion(a, b))));\n"
    )
    resultado = subprocess.run(
        [node, "-e", script], capture_output=True, text=True, timeout=30, check=False
    )
    assert resultado.returncode == 0, resultado.stderr
    return json.loads(resultado.stdout)


def _rect(x, y, ancho=192, alto=122):
    return {"x": x, "y": y, "ancho": ancho, "alto": alto}


def _numeros(trazo: str) -> list[float]:
    return [float(n) for n in re.findall(r"-?\d+(?:\.\d+)?", trazo)]


def test_cuatro_direcciones_salen_y_llegan_al_centro_del_lado():
    origen = _rect(400, 400)
    casos = [
        (origen, _rect(800, 400)),  # destino a la derecha
        (origen, _rect(0, 400)),  # destino a la izquierda
        (origen, _rect(400, 800)),  # destino debajo
        (origen, _rect(400, 0)),  # destino encima
    ]
    geometrias = _geometrias(casos)
    esperado = [
        ("derecha", "izquierda", (592, 461), (800, 461)),
        ("izquierda", "derecha", (400, 461), (192, 461)),
        ("abajo", "arriba", (496, 522), (496, 800)),
        ("arriba", "abajo", (496, 400), (496, 122)),
    ]
    for geometria, (lado_origen, lado_destino, desde, hasta) in zip(
        geometrias, esperado, strict=True
    ):
        assert geometria["ladoOrigen"] == lado_origen
        assert geometria["ladoDestino"] == lado_destino
        assert (geometria["desde"]["x"], geometria["desde"]["y"]) == desde
        assert (geometria["hasta"]["x"], geometria["hasta"]["y"]) == hasta
        # La curva empieza y termina en esos centros, y la punta también.
        numeros = _numeros(geometria["d"])
        assert numeros[:2] == list(desde)
        assert numeros[-2:] == list(hasta)
        assert geometria["punta"].split(" ")[0] == f"{hasta[0]},{hasta[1]}"


def test_diagonal_manda_la_direccion_dominante_y_empate_vertical():
    origen = _rect(0, 0)
    geometrias = _geometrias(
        [
            (origen, _rect(700, 260)),  # domina horizontal
            (origen, _rect(260, 700)),  # domina vertical
            (origen, _rect(500, 500)),  # empate: flujo arriba -> abajo
            (origen, _rect(-700, -260)),  # diagonal hacia arriba a la izquierda
        ]
    )
    assert [(g["ladoOrigen"], g["ladoDestino"]) for g in geometrias] == [
        ("derecha", "izquierda"),
        ("abajo", "arriba"),
        ("abajo", "arriba"),
        ("izquierda", "derecha"),
    ]


def test_caja_grande_y_recogida_usan_el_centro_de_su_lado():
    fuente = _rect(24, 300)
    caja = _rect(430, 110, ancho=620, alto=360)
    salida = _rect(1140, 40, alto=232)
    recogida = _rect(430, 110, ancho=300, alto=96)
    a_caja, de_caja, a_recogida = _geometrias([(fuente, caja), (caja, salida), (fuente, recogida)])
    # Fuente a la izquierda y abajo de la caja: entra por el centro
    # del lado izquierdo de la caja (430, 110 + 360/2), no por arriba.
    assert (a_caja["ladoOrigen"], a_caja["ladoDestino"]) == ("derecha", "izquierda")
    assert (a_caja["desde"]["x"], a_caja["desde"]["y"]) == (216, 361)
    assert (a_caja["hasta"]["x"], a_caja["hasta"]["y"]) == (430, 290)
    # La caja sale por el centro de su lado derecho hacia la salida.
    assert (de_caja["ladoOrigen"], de_caja["ladoDestino"]) == ("derecha", "izquierda")
    assert (de_caja["desde"]["x"], de_caja["desde"]["y"]) == (1050, 290)
    assert (de_caja["hasta"]["x"], de_caja["hasta"]["y"]) == (1140, 156)
    # Recogida, la tarjeta resumen mide 300x96 y se ancla igual.
    assert (a_recogida["hasta"]["x"], a_recogida["hasta"]["y"]) == (430, 158)


def test_solape_y_tarjetas_casi_encima_no_rompen_el_anclaje():
    origen = _rect(400, 400)
    geometrias = _geometrias(
        [
            (origen, _rect(500, 430)),  # solapadas, centro a la derecha
            (origen, _rect(430, 500)),  # solapadas, centro debajo
            (origen, _rect(400, 400)),  # exactamente encima
            (origen, _rect(610, 400)),  # muy cerca, a la derecha
        ]
    )
    assert [(g["ladoOrigen"], g["ladoDestino"]) for g in geometrias] == [
        ("derecha", "izquierda"),
        ("abajo", "arriba"),
        ("abajo", "arriba"),
        ("derecha", "izquierda"),
    ]
    for geometria in geometrias:
        numeros = _numeros(geometria["d"])
        assert numeros[:2] == [geometria["desde"]["x"], geometria["desde"]["y"]]
        assert numeros[-2:] == [geometria["hasta"]["x"], geometria["hasta"]["y"]]
    # Exactamente encima: la curva se aparta hacia un lado en vez de
    # atravesar las tarjetas por su centro.
    controles = _numeros(geometrias[2]["d"])[2:6]
    assert controles[0] > 496 and controles[2] > 496


def test_curva_sale_y_entra_perpendicular_al_lado():
    (geometria,) = _geometrias([(_rect(0, 0), _rect(700, 260))])
    numeros = _numeros(geometria["d"])
    desde, control_origen, control_destino, hasta = (
        numeros[0:2],
        numeros[2:4],
        numeros[4:6],
        numeros[6:8],
    )
    # Sale por la derecha: primer control a la misma altura que el
    # centro del lado; entra por la izquierda: último control igual.
    assert control_origen[1] == desde[1] and control_origen[0] > desde[0]
    assert control_destino[1] == hasta[1] and control_destino[0] < hasta[0]


def test_se_mide_tras_rellenar_el_estado_y_al_redimensionar():
    # Regresión de la altura vieja: pintarEstadosNodos repinta las
    # conexiones después de escribir el estado que cambia la altura.
    estados = HTML[HTML.index("function pintarEstadosNodos()") :]
    estados = estados[: estados.index("function pintarEjecucion()")]
    assert estados.rindex("pintarConexiones();") > estados.index("pie.textContent")
    # Zoom, giro y ventana estrecha vuelven a medir.
    resize = HTML[HTML.index('window.addEventListener("resize"') :]
    assert "pintarConexiones();" in resize[:400]
    assert "document.fonts.ready" in HTML


def test_temporal_usa_la_misma_geometria_y_encaja_en_destino():
    temporal = HTML[HTML.index("function empezarConexion") :]
    temporal = temporal[: temporal.index("function mostrarSelectorSalida")]
    assert "geometriaConexion(rectOrigen, rectanguloNodo(destino))" in temporal
    assert "punta-temporal" in temporal
    assert "centroSalida" not in HTML
