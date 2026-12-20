"""Corrección Grupo 2 F3 punto 4 tras QA entera 0.11.131.

QA entera: 95 = 94 cumple + 1 parcial (G2.4). El clic de ratón
en el punto importe=100/unidades=10 de la dispersión del
catálogo no cruzaba; el teclado sí filtraba a 200 €/2 filas.
Causa: esa pieza nace rol grafico_manual + subtipo dispersion
y la rama de clic exigía rol dispersion (propuesta de
arranque), así que el clic caía en la rama de columna por
params.name y no hacía nada. Solo G2.4, sin visual nuevo.
Desarrollo no declara 0/0/0.
"""

from pathlib import Path

from etlmaster import __version__

RAIZ = Path(__file__).resolve().parents[1]
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(
    encoding="utf-8")
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(
    encoding="utf-8")


def _manejador_clic():
    return JS.split('grafico.on("click", (params) => {', 1)[1].split(
        "PD.graficos.push(grafico);", 1)[0]


def test_clic_dispersion_manual_cruza_por_tipo_grafico():
    # La rama de dispersión acepta el tipo de gráfico, espejo de
    # tendencia/linea, y sigue exigiendo columna y valor array:
    # mapa_puntos (scatter, otro tipo) no entra.
    clic = _manejador_clic()
    assert '(receta.rol === "dispersion" ||' in clic
    assert 'datos.tipo_grafico === "dispersion") && receta.columna &&' \
        in clic
    assert "Array.isArray(params.value)" in clic
    # Cruza por el valor horizontal del punto y Mayús baja a filas.
    assert "ponerCruce(receta.columna, params.value[0], pieza.id)" \
        in clic
    assert "valores: [params.value[0]]" in clic
    # La rama va antes que la de columna por nombre, que era la
    # que se tragaba el clic sin hacer nada.
    assert clic.index('datos.tipo_grafico === "dispersion"') \
        < clic.index("ponerCruce(receta.columna, params.name, pieza.id)")


def test_catalogo_dispersion_nace_manual_con_columna():
    # La pieza del catálogo que fallaba: rol grafico_manual,
    # subtipo dispersion, columna = segunda cifra (eje horizontal).
    assert 'rol: "grafico_manual", subtipo,' in JS
    assert 'receta.columna = numericasCat[1].nombre;' in JS


def test_vecinos_del_manejador_intactos():
    # Barra/anillo/top-10 por nombre, «Otros» agrupado, tendencia
    # por periodo y sin cruce en edición: sin cambio de rama.
    clic = _manejador_clic()
    assert 'receta.rol === "tendencia" ||' in clic
    assert 'datos.tipo_grafico === "linea"' in clic
    assert 'params.name !== "Otros"' in clic
    assert "cruzarPorOtros(pieza, receta)" in clic
    assert "if (receta.rol && !PD.editando)" in JS


def test_version_01132():
    # Versión vigente tras F4 G1 (0.11.133); el punto G2p4 no cambia.
    assert __version__ == "0.11.263"
    assert "dashboard.js?v=0.11.263" in HTML
