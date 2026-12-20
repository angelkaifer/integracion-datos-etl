"""Corrección 5 F8 G3 tras re-QA ciega 0.11.209 (17/1/0).

P.9: el panel de 60 piezas sobre 100.000 filas quedaba en
esqueleto al abrirlo desde su pestaña: el armazón sin cifras
marca calculando las piezas de TODOS los paneles y solo se
pedían las del activo al abrir; al cambiar de panel nadie pedía
las del nuevo (sin petición, sin aviso de 30 s, sin cifra) y el
esqueleto decía «El resto del panel ya está listo» siendo falso.
Ahora todo panel pintado calculando pide sus cifras con guardia
por panel, el umbral D3 corre al cambiar de panel y el texto
solo promete el resto listo cuando es verdad.
"""
import threading
import time
import uuid
from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path

import pytest

from etlmaster import __version__
from etlmaster.aplicacion import Servicio
from etlmaster.persistencia import crear_repositorio
from f8_siembra_medicion import definicion_todo, sembrar_proyecto

RAIZ = Path(__file__).resolve().parents[1]
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(
    encoding="utf-8")
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(
    encoding="utf-8")


@pytest.fixture(scope="module")
def entorno(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("f8g3c5")
    repo = crear_repositorio(f"sqlite:///{tmp}/f8g3c5.db")
    servicio = Servicio(repo, retencion_cargas=0,
                        datos_dir=tmp / "datos")
    pid = sembrar_proyecto(servicio, 100_000)
    panel = servicio.crear_panel_arranque(pid)
    definicion = definicion_todo(panel)
    indicadores = [p for p in definicion["piezas"] if p["id"] in (
        "arranque-medida", "arranque-registros",
        "arranque-distintos")]
    piezas60 = deepcopy(definicion["piezas"])
    copia = 0
    while len(piezas60) < 60:
        pieza = deepcopy(indicadores[copia % len(indicadores)])
        pieza["id"] = f"{pieza['id']}-copia-{copia}"
        piezas60.append(pieza)
        copia += 1
    definicion60 = deepcopy(definicion)
    definicion60["piezas"] = piezas60
    ahora = datetime.now(UTC)
    repo.guardar_panel_dashboard({
        "id": uuid.uuid4().hex, "proyecto_id": pid,
        "nombre": "Panel 60 piezas", "definicion": definicion60,
        "orden": 2, "creado_en": ahora, "actualizado_en": ahora})
    servicio.detener_programador()
    repo.cerrar()
    yield tmp, pid, definicion60


def test_p9_panel_calculando_pide_sus_cifras_al_pintarse():
    # pintarTodo dispara la carga de cualquier panel calculando
    # (pestaña, componer, plantilla), no solo el activo al abrir.
    pintar_todo = JS.split("function pintarTodo()")[1].split(
        "async function accionPanel")[0]
    assert "pieza.datos && pieza.datos.calculando" in pintar_todo
    assert "cargarPiezasCalculando();" in pintar_todo
    # Guardia por panel: repintados y cargarInformes no duplican
    # la carga ni se superan la secuencia entre sí.
    cargar = JS.split("function cargarPiezasCalculando()")[1].split(
        "function hayPiezasCalculando")[0]
    assert "PD.cargaPiezasEnCurso" in cargar
    assert "enCurso.panelId === PD.panel.id" in cargar
    assert "return enCurso.promesa;" in cargar
    # Umbral anti-parpadeo D3 también al cambiar de pestaña.
    pestanas = JS.split("function pintarPestanas()")[1].split(
        "function entrarEdicion")[0]
    assert "iniciarUmbralEsqueleto();" in pestanas
    assert pestanas.index("iniciarUmbralEsqueleto();") < \
        pestanas.index("pintarTodo();", pestanas.index(
            "iniciarUmbralEsqueleto();"))
    # Panel grande en tandas de 10 (primera cifra dentro de D1);
    # 12 o menos, una petición por pieza como en G2 p.13.
    recalcular = JS.split("async function recalcularAfectadas")[1] \
        .split("function avisoEnHuecoPieza")[0]
    assert "if (unicas.length > 12)" in recalcular
    assert "unicas.slice(i, i + 10)" in recalcular
    assert "afectadas: tanda" in recalcular
    assert "avisoEsperaPieza(id, eraCalculando.get(id)" in recalcular
    # Abrir un panel aborta la carga superada del anterior; el
    # reintento de una pieza no aborta a las demás.
    assert "opciones.abortarAnterior" in recalcular
    assert "PD.controlRecalculo.abort();" in recalcular
    assert "{ abortarAnterior: true }" in JS


def test_p9_texto_esqueleto_verdadero():
    # «El resto ya está listo» solo si ninguna otra pieza sigue
    # calculando o actualizando; si quedan, se dice lo que pasa.
    resto = JS.split("function textoRestoPanel(exceptoId)")[1].split(
        "function formaEsqueletoHtml")[0]
    assert "otra.datos && otra.datos.calculando" in resto
    assert "PD.actualizando.has(otra.id)" in resto
    assert "Cada pieza aparecerá en su hueco en cuanto esté " \
        "calculada." in resto
    assert "El resto del panel ya está listo." in resto
    # Ningún sitio lo promete sin mirar el resto.
    assert '" El resto del panel ya está listo.</p></div>"' not in JS
    assert '" El resto del panel ya está listo."' not in JS
    assert "textoRestoPanel(pieza.id)" in JS
    assert "textoRestoPanel(id)" in JS
    assert "textoRestoPanel(null)" in JS


def test_p9_panel_60_en_frio_dentro_de_d1(entorno):
    tmp, pid, definicion60 = entorno
    # Frío real: servicio nuevo sobre la base sembrada, sin caché
    # de filas/perfil ni de piezas de la siembra.
    repo = crear_repositorio(f"sqlite:///{tmp}/f8g3c5.db")
    servicio = Servicio(repo, retencion_cargas=0,
                        datos_dir=tmp / "datos")
    try:
        inicio = time.perf_counter()
        armazon = servicio.dashboard(pid, sin_cifras=True)
        panel60 = next(p for p in armazon["paneles"]
                       if p["nombre"] == "Panel 60 piezas")
        piezas = panel60["definicion"]["piezas"]
        assert len(piezas) == 60
        assert all(p["datos"].get("calculando") for p in piezas
                   if (p.get("opciones") or {}).get(
                       "arranque", {}).get("rol"))
        # Como el navegador: una petición por pieza, en paralelo.
        fin = {}

        def pedir(pieza_id):
            respuesta = servicio.recalcular_interaccion_dashboard(
                pid, deepcopy(definicion60), [pieza_id])
            fin[pieza_id] = (time.perf_counter() - inicio,
                             respuesta["piezas"][0]["datos"])

        hilos = [threading.Thread(target=pedir, args=(p["id"],))
                 for p in piezas]
        for hilo in hilos:
            hilo.start()
        for hilo in hilos:
            hilo.join()
        primera = min(t for t, _datos in fin.values())
        completo = max(t for t, _datos in fin.values())
        # Presupuestos D1 medidos en frío, sin calentar caché.
        assert primera <= 3.0, f"primera cifra {primera:.2f} s"
        assert completo <= 10.0, f"panel completo {completo:.2f} s"
        valores = [datos.get("valor") for _t, datos in fin.values()]
        assert valores.count(550_000) == 19
        assert valores.count(100_000) == 19
        assert valores.count(1_000) == 18
    finally:
        servicio.detener_programador()
        repo.cerrar()


def test_p9_pieza_identica_se_calcula_una_vez_entre_tandas(entorno):
    import etlmaster.aplicacion as aplicacion
    tmp, pid, definicion60 = entorno
    repo = crear_repositorio(f"sqlite:///{tmp}/f8g3c5.db")
    servicio = Servicio(repo, retencion_cargas=0,
                        datos_dir=tmp / "datos")
    llamadas = []
    original = aplicacion.calcular_pieza_arranque

    def contar(pieza, *args, **kwargs):
        llamadas.append(pieza["id"])
        return original(pieza, *args, **kwargs)

    aplicacion.calcular_pieza_arranque = contar
    try:
        ids = [p["id"] for p in definicion60["piezas"]]
        tandas = [ids[i:i + 10] for i in range(0, 60, 10)]
        hilos = [threading.Thread(
            target=servicio.recalcular_interaccion_dashboard,
            args=(pid, deepcopy(definicion60), tanda))
            for tanda in tandas]
        for hilo in hilos:
            hilo.start()
        for hilo in hilos:
            hilo.join()
        # 7 piezas distintas en el panel: cada una se calcula una
        # sola vez aunque la pidan seis tandas a la vez.
        assert len(llamadas) == 7, llamadas
    finally:
        aplicacion.calcular_pieza_arranque = original
        servicio.detener_programador()
        repo.cerrar()


def test_version_correccion5():
    assert __version__ == "0.11.210"
    assert "dashboard.js?v=0.11.210" in HTML
