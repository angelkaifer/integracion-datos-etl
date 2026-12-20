"""Corrección F8 G3 tras QA ciega 0.11.205 (8/8/2).

Defectos 6 (muestra falsa en exportación y sesgada) y 7 (1.000.001
sin salidas previas, servidor caído) y parciales 1/3/4/5/11/14/17/18
de la matriz G3. Siembra real 200.001 por el camino de la app.
"""
import sqlite3
from copy import deepcopy
from pathlib import Path

import pytest

from etlmaster import __version__
from etlmaster.aplicacion import Servicio
from etlmaster.dashboard_exportacion_datos import (
    lineas_declaracion_datos,
)
from etlmaster.dashboard_limites import (
    FILAS_SEGUIR_SEGURO,
    aplicar_salida_limite,
    declaracion_limites,
    indices_muestra_repartida,
    modo_efectivo_limite,
)
from etlmaster.persistencia import crear_repositorio
from f8_siembra_medicion import definicion_todo, sembrar_proyecto

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(
    encoding="utf-8")


@pytest.fixture(scope="module")
def entorno(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("f8g3c")
    repo = crear_repositorio(f"sqlite:///{tmp}/f8g3c.db")
    servicio = Servicio(repo, retencion_cargas=0, datos_dir=tmp / "datos")
    pid = sembrar_proyecto(servicio, 200_001)
    panel = servicio.crear_panel_arranque(pid)
    yield servicio, pid, panel, tmp
    servicio.detener_programador()
    repo.cerrar()


def _definicion(panel, modo=None):
    definicion = definicion_todo(panel)
    if modo:
        definicion.setdefault("arranque", {})["interaccion"] = {
            "salida_limite": modo}
    return definicion


def _recalcular(servicio, pid, panel, modo, pieza="arranque-medida"):
    respuesta = servicio.recalcular_interaccion_dashboard(
        pid, _definicion(panel, modo), [pieza])
    datos = next(p for p in respuesta["piezas"]
                 if p["id"] == pieza)["datos"]
    return respuesta, datos


def test_p3_sin_eleccion_muestra_guardada_no_total(entorno):
    servicio, pid, panel, _tmp = entorno
    respuesta, datos = _recalcular(servicio, pid, panel, None)
    # Ni total exacto 1.100.001 ni muestra sesgada de 1.000 €.
    assert 4_000 < datos["valor"] < 7_000
    assert respuesta["limite"]["salida_efectiva"] == "muestra"
    assert "muestra guardada declarada de 1.000" in \
        respuesta["limite"]["aviso"]
    assert datos["comparacion"] in (None, {}) or not (
        datos["comparacion"] or {}).get("anterior")


def test_p6_muestra_no_sesgada_e_indicador_cuenta_muestra(entorno):
    indices = indices_muestra_repartida(200_001, 1_000)
    assert len({i % 10 for i in indices}) == 10
    assert len({i % 4 for i in indices}) == 4
    assert len({i % 1000 for i in indices}) > 500
    servicio, pid, panel, _tmp = entorno
    piezas = [p["id"] for p in panel["definicion"]["piezas"]]
    registros = next((i for i in piezas if "registros" in i), None)
    if registros:
        _r, datos = _recalcular(
            servicio, pid, panel, "muestra", registros)
        assert datos["valor"] == 1_000


def test_p5_agregar_conserva_y_declara_distintos(entorno):
    servicio, pid, panel, _tmp = entorno
    _r, datos = _recalcular(servicio, pid, panel, "agregar")
    assert datos["valor"] == 1_100_001
    declaracion = datos["extras"]["limite"]["declaracion"]
    assert "valores distintos cuentan" in declaracion
    assert "mismo periodo anterior, ya agregado" in declaracion
    detalle = servicio.detalle_interaccion_dashboard(
        pid, _definicion(panel, "agregar"), "arranque-medida")
    assert detalle["filas"]
    assert all(f.get("cliente") is None for f in detalle["filas"])


def test_p7_seguir_seguro_exacto_y_no_seguro_no_calcula(entorno):
    servicio, pid, panel, _tmp = entorno
    _r, datos = _recalcular(servicio, pid, panel, "seguir")
    assert datos["valor"] == 1_100_001
    assert FILAS_SEGUIR_SEGURO == 500_000
    assert modo_efectivo_limite(1_000_001, "seguir") == "muestra"
    # Salida > tope ya cargada como muestra: seguir cae a muestra.
    salida = {"filas": [{"importe": 1}] * 1_000,
              "num_filas": 1_000_001, "completo": False,
              "_muestra_cargada": True, "columnas": []}
    recortada, declaracion, aviso = aplicar_salida_limite(
        salida, {"columnas": []}, "seguir")
    assert len(recortada["filas"]) == 1_000
    assert "no es el total" in declaracion
    assert "Seguir con todas no es seguro" in aviso
    # Agregar en flujo sobre 1M sin cargarlas: total a mano.
    perfil = {"temporal": "fecha", "columnas": [
        {"nombre": "fecha", "rol": "temporal"},
        {"nombre": "provincia", "rol": "categorica"},
        {"nombre": "importe", "rol": "numerica",
         "agregacion": "suma"}]}
    flujo = ({"fecha": "2025-01-15", "provincia": "Sevilla",
              "importe": i % 10 + 1} for i in range(1_000_001))
    agregada, _d, _a = aplicar_salida_limite(
        salida, perfil, "agregar", filas_iter=flujo)
    assert sum(f["importe"] for f in agregada["filas"]) == 5_500_001


def test_p4_esqueleto_trae_limite_antes_del_calculo(entorno):
    servicio, pid, _panel, _tmp = entorno
    esqueleto = servicio.esqueleto_dashboard(pid)
    assert esqueleto["limites"]["filas_prometidas"] == 200_000
    assert esqueleto["limites"]["filas_seguir_seguro"] == 500_000
    assert max(s["num_filas"] for s in esqueleto["salidas"]) == 200_001
    assert "estado.esqueletoLimite" in JS
    assert "pintarLimitePanel();" in JS.split(
        "function pintarEsqueleto")[1].split(
        "function marcarEsperaLarga")[0]


def test_p6_p14_exportacion_muestra_cifra_verdadera(entorno):
    servicio, pid, panel, _tmp = entorno
    foto = servicio.componer_foto_exportacion(
        pid, panel["id"], definicion=_definicion(panel, "muestra"),
        confirmar_datos_viejos=True)
    detalle = foto["detalle"]
    assert detalle["filas_guardadas"] == 1_000
    assert detalle["total_salida"] == 200_001
    assert "muestra de 1.000 filas de 200.001 filas reales" in \
        detalle["declaracion"]
    assert "200.001 filas de 200.001" not in detalle["declaracion"]
    lineas = "\n".join(lineas_declaracion_datos(foto, "Panel", detalle))
    assert "muestra de 1.000 filas de 200.001 filas reales" in lineas
    assert "sobre la muestra filtrada guardada" in lineas
    assert "sobre todas las filas filtradas del recorte" not in lineas


def test_p11_historico_caducado_dice_porque(entorno):
    servicio, pid, panel, tmp = entorno
    foto = servicio.guardar_foto_panel(pid, panel["id"])
    assert foto["procedencia"]["limites"]["filas_prometidas"] == 200_000
    conexion = sqlite3.connect(tmp / "f8g3c.db")
    conexion.execute(
        "UPDATE dashboard_fotos_panel SET tomada_en = "
        "'2025-01-01T00:00:00+00:00' WHERE id = ?", (foto["id"],))
    conexion.commit()
    conexion.close()
    # Comparar contra la caducada: porqué, no 404 genérico.
    with pytest.raises(ValueError) as error:
        servicio.comparar_foto_panel(pid, panel["id"], foto["id"])
    assert "13 meses" in str(error.value)
    assert "ya no está" in str(error.value)
    # Y tras retirarla, listar/comparar siguen diciendo el porqué.
    with pytest.raises(ValueError) as error2:
        servicio.comparar_foto_panel(pid, panel["id"], foto["id"])
    assert "retención" in str(error2.value)


def test_p1_p17_p18_casa_enlaces_lenguaje_y_programar():
    casa = HTML.split('id="que-promete-etlmaster"')[1].split(
        'id="atajos-teclado"')[0]
    for porque in ("porque es lo medido", "porque más ya no se lee",
                   "porque más ya no se encuentra",
                   "porque un año y un mes", "se tapan unos a otros",
                   "500.000", "programación automática completa",
                   "segundo plano en marcha"):
        assert porque in casa
    # Enlazada sin banda, en histórico y en exportación.
    assert "data-que-promete-contexto" in JS
    assert JS.count("data-que-promete") >= 3
    assert "Qué promete ETLMaster" in JS.split(
        "function historicoFotosHtml")[1].split(
        "function comparacionFotoHtml")[0]
    # Lenguaje de negocio: ni KB/bytes en histórico ni armazón.
    historico = JS.split("function historicoFotosHtml")[1].split(
        "function comparacionFotoHtml")[0]
    assert "tamanoFotoLlano" not in historico
    assert "armazón compuesto" not in (
        RAIZ / "src/etlmaster/dashboard_arranque.py").read_text(
            encoding="utf-8")
    texto = declaracion_limites()["texto"]
    assert "bytes" not in texto and "KB" not in texto
    assert "programación automática completa" in texto


def test_visual_boton_seleccionado_es_el_elegido():
    banda = JS.split("function pintarLimitePanel")[1].split(
        "function pintarContexto")[0]
    assert 'const clase = (nombre) => efectivo === nombre' in banda
    assert "no seguro con" in banda
    assert "Deshacer la elección" in banda


def test_version():
    assert __version__ == "0.11.263"
    assert 'version = "0.11.263"' in (
        RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "0.11.256" in HTML
