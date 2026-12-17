"""Corrección 2 Grupo 2 F3 tras la re-QA acotada de 0.11.120.

Re-QA: 13 = 10 cumple + 3 parcial (1, 7, 12) + 0 defecto. Solo
Grupo 2, pieza más chica a más grande. Desarrollo no declara
0/0/0: cierre solo con re-QA acotada a 1, 7, 12 + vecinos y QA
entera del grupo 15/15 en 0/0/0.
"""

from pathlib import Path

from etlmaster import __version__
from etlmaster.dashboard_arranque import filtros_para_pieza

RAIZ = Path(__file__).resolve().parents[1]
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(
    encoding="utf-8")
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")


def test_p12_banner_sin_texto_tecnico_crudo():
    # «Failed to fetch» no llega al banner: sin respuesta del
    # servidor se dice en llano; solo se enseña el detalle llano
    # que manda el servidor (con estadoHttp).
    bloque = JS.split("async function recalcularAfectadas")[1].split(
        "function aplicarInteraccion")[0]
    assert "error.estadoHttp" in bloque
    assert "la aplicación no ha respondido" in bloque
    assert '"No se ha podido recalcular: " + error.message' not in bloque
    assert "Failed to fetch" not in bloque.replace(
        "«Failed to fetch» no le dice nada", "")


def test_p1_cambio_de_cruce_recalcula_la_pieza_pulsada():
    # Al cambiar de cruce desde otra pieza, la pulsada nueva se
    # recalcula (traía cifras del cruce anterior); sin cruce
    # previo o dentro de la misma pieza no se recalcula.
    bloque = JS.split("function ponerCruce")[1].split(
        "async function bajarAlDetalle")[0]
    assert "const cambioDeCruce = !quitar && actual && actual.pieza_id &&" in bloque
    assert "actual.pieza_id !== piezaId" in bloque
    assert "quitar || cambioDeCruce ||" in bloque
    assert "? afectadasArranque(null) : afectadasArranque(piezaId)" in bloque


def test_p1_servidor_no_aplica_el_propio_cruce_a_la_pulsada():
    # La pieza recalculada al cambiar enseña su reparto completo:
    # el servidor excluye el cruce cuyo origen es ella misma y
    # aplica el de otra pieza (simétrico barra/anillo).
    barras = {"id": "barras-zona",
              "opciones": {"arranque": {"rol": "desglose",
                                         "columna": "zona"}}}
    anillo = {"id": "anillo-canal",
              "opciones": {"arranque": {"rol": "desglose",
                                         "columna": "canal"}}}
    cruce_zona = {"filtros_extra": [{
        "columna": "zona", "valores": ["Zona-1"], "origen": "cruce",
        "pieza_origen": "barras-zona"}]}
    assert filtros_para_pieza(cruce_zona, barras) == []
    assert filtros_para_pieza(cruce_zona, anillo) == \
        cruce_zona["filtros_extra"]
    cruce_canal = {"filtros_extra": [{
        "columna": "canal", "valores": ["Online"], "origen": "cruce",
        "pieza_origen": "anillo-canal"}]}
    assert filtros_para_pieza(cruce_canal, anillo) == []
    assert filtros_para_pieza(cruce_canal, barras) == \
        cruce_canal["filtros_extra"]


def test_p7_filas_barras_top10_sin_desborde_horizontal():
    # La fila encoge en su celda y «Filas» no tapa etiquetas:
    # columnas minmax(0,1fr), fila sin width:100% dentro del
    # flex y lista sin scroll horizontal interno.
    assert ".fila-con-filas{min-width:0}" in HTML
    assert ".fila-con-filas>.desglose-fila,.fila-con-filas>.anillo-fila," in HTML
    assert "width:auto;min-width:0}" in HTML
    assert ".dashboard-lienzo .desglose-lista{overflow-x:hidden}" in HTML
    assert "grid-template-columns:repeat(3,minmax(0,1fr))}" in HTML
    assert "grid-template-columns:minmax(0,44%) minmax(0,1fr) auto}" in HTML


def test_version_01121():
    assert __version__ == "0.11.121"
    assert 'version = "0.11.121"' in (
        RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.121" in HTML
