"""F8 Grupo 3: límites honestos declarados con salida (matriz 18).

D2 declarar lo medido (200.000 prometidas; una fila por encima,
sin elección manda la muestra guardada declarada, matriz p.3;
seguir solo hasta el tope seguro), D4 tres salidas
con agregar antes de pintar recomendada, D5 casa en Ayuda enlazada
desde el aviso, y la salida «muestra» en el aviso de 30 s de G2
p.9. Sin tocar Programar y sin declarar 0/0/0.
"""
from copy import deepcopy
from pathlib import Path

import pytest

from etlmaster import __version__
from etlmaster.aplicacion import Servicio
from etlmaster.dashboard_limites import (
    FILAS_MUESTRA_PANEL,
    FILAS_PROMETIDAS,
    aplicar_salida_limite,
    declaracion_limites,
    supera_limite_filas,
    texto_aviso_limite,
)
from etlmaster.dashboard_paneles import validar_definicion
from etlmaster.persistencia import crear_repositorio
from f8_siembra_medicion import definicion_todo, sembrar_proyecto

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(
    encoding="utf-8")
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(
    encoding="utf-8")


@pytest.fixture()
def entorno(tmp_path):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/f8g3.db")
    servicio = Servicio(repo, retencion_cargas=0,
                        datos_dir=tmp_path / "datos")
    pid = sembrar_proyecto(servicio, 10_000)
    panel = servicio.crear_panel_arranque(pid)
    yield servicio, pid, panel
    servicio.detener_programador()
    repo.cerrar()


def _definicion(panel, modo=None):
    definicion = definicion_todo(panel)
    if modo:
        definicion.setdefault("arranque", {})["interaccion"] = {
            "salida_limite": modo,
            # Dentro del límite la muestra es la de espera G2
            # (corrección 4 p.15: la de la banda caduca dentro).
            **({"salida_limite_origen": "espera"}
               if modo == "muestra" else {})}
    return definicion


def _pieza(respuesta, pieza_id="arranque-medida"):
    return next(p for p in respuesta["piezas"]
                if p["id"] == pieza_id)


def test_p1_casa_limites_en_ayuda_enlazada():
    casa = HTML.split('id="que-promete-etlmaster"')[1].split(
        'id="atajos-teclado"')[0]
    for texto in ("Qué promete ETLMaster", "200.000 filas",
                  "100.000 filas", "60 piezas", "20 paneles",
                  "13 meses", "1.000 puntos", "1 persona",
                  "Lo que no se promete",
                  "programación automática completa"):
        assert texto in casa
    # Enlazada desde el aviso en contexto del Dashboard.
    assert "data-que-promete" in JS
    assert "abrirQuePromete" in JS
    assert 'id="dashboard-limite"' in HTML


def test_p2_p3_p4_borde_exacto_y_aviso_con_cifra_real():
    assert FILAS_PROMETIDAS == 200_000
    assert supera_limite_filas(200_000) is False
    assert supera_limite_filas(200_001) is True
    assert supera_limite_filas(1_000_000) is True
    aviso = texto_aviso_limite(200_001)
    assert "200.001 filas, por encima de las 200.000 probadas" in aviso
    # Matriz p.3: sin elección, muestra guardada declarada.
    assert "muestra guardada declarada de 1.000" in aviso
    assert "ninguna cifra de la muestra es el total" in aviso
    assert "agregar antes de pintar (recomendada" in aviso
    assert "seguir con todas las filas asumiendo la espera" in aviso
    aviso_1m = texto_aviso_limite(1_000_001, "seguir")
    assert "1.000.001 filas" in aviso_1m
    assert "Seguir con todas no es seguro" in aviso_1m
    assert "500.000" in aviso_1m


def test_p5_agregar_antes_de_pintar_conserva_total():
    filas = [{"fecha": "2025-01-15", "provincia": "Sevilla",
              "importe": i % 10 + 1, "cliente": f"C{i % 1000}"}
             for i in range(200_001)]
    salida = {"filas": filas, "num_filas": 200_001,
              "columnas": [{"nombre": n} for n in
                           ("fecha", "provincia", "importe",
                            "cliente")]}
    perfil = {"temporal": "fecha", "columnas": [
        {"nombre": "fecha", "rol": "temporal"},
        {"nombre": "provincia", "rol": "categorica"},
        {"nombre": "importe", "rol": "numerica",
         "agregacion": "suma"},
        {"nombre": "cliente", "rol": "identificador"}]}
    agregada, declaracion, _ = aplicar_salida_limite(
        salida, perfil, "agregar")
    # Cuenta a mano: 200.001 filas ciclo 1-10 suman 1.100.001.
    assert sum(f["importe"] for f in agregada["filas"]) == 1_100_001
    assert "Agregado antes de pintar" in declaracion
    assert "conservan el total exacto" in declaracion
    assert "valores distintos cuentan grupos" in declaracion
    assert all(f["cliente"] is None for f in agregada["filas"])


def test_p6_muestra_declarada_no_es_total(entorno):
    servicio, pid, panel = entorno
    respuesta = servicio.recalcular_interaccion_dashboard(
        pid, _definicion(panel, "muestra"), ["arranque-medida"])
    pieza = _pieza(respuesta)
    # Muestra anti-alias sobre siembra cíclica: ni suma sesgada
    # de 1.000 ni el total 55.000.
    assert 4_000 < pieza["datos"]["valor"] < 7_000
    declaracion = pieza["datos"]["extras"]["limite"]["declaracion"]
    assert "Muestra guardada declarada de 1.000 filas repartidas " \
        "de las 10.000" in declaracion
    assert "no es el total" in declaracion


def test_p7_seguir_y_sin_eleccion_total_exacto(entorno):
    servicio, pid, panel = entorno
    for modo in (None, "seguir"):
        respuesta = servicio.recalcular_interaccion_dashboard(
            pid, _definicion(panel, modo), ["arranque-medida"])
        assert _pieza(respuesta)["datos"]["valor"] == 55_000
        # Dentro del límite no hay aviso que pintar.
        assert respuesta["limite"] is None


def test_p8_p14_misma_cifra_en_casa_aviso_y_archivo(entorno):
    limites = declaracion_limites()
    assert limites["filas_prometidas"] == 200_000
    assert limites["filas_exportables"] == 100_000
    assert limites["piezas_por_panel"] == 60
    assert limites["paneles_por_proyecto"] == 20
    assert limites["historico_meses"] == 13
    assert limites["puntos_muestra_grafico"] == 1_000
    servicio, pid, panel = entorno
    dashboard = servicio.dashboard(pid)
    assert dashboard["arranque"]["limites"] == limites
    foto = servicio.componer_foto_exportacion(
        pid, panel["id"], definicion=_definicion(panel, "muestra"),
        confirmar_datos_viejos=True)
    assert foto["limites"]["filas_prometidas"] == 200_000
    assert "200.000 filas" in foto["limites"]["declaracion"]
    assert foto["limites"]["salida_limite"] == "muestra"


def test_p9_pieza_61_rechazada_con_salida(entorno):
    _servicio, _pid, panel = entorno
    definicion = definicion_todo(panel)
    base = deepcopy(definicion["piezas"][0])
    definicion["piezas"] = [
        {**deepcopy(base), "id": f"pieza-{i}"} for i in range(61)]
    with pytest.raises(ValueError) as error:
        validar_definicion(definicion)
    assert "60 piezas" in str(error.value)
    assert "quita una o parte el panel" in str(error.value)


def test_p10_panel_21_rechazado_tambien_duplicando(tmp_path):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/f8g3p.db")
    servicio = Servicio(repo, retencion_cargas=0,
                        datos_dir=tmp_path / "datos")
    try:
        pid = servicio.crear_proyecto("Límites")["id"]
        primero = servicio.crear_panel_dashboard(pid, nombre="P1")
        for i in range(2, 21):
            servicio.crear_panel_dashboard(pid, nombre=f"P{i}")
        with pytest.raises(ValueError) as error:
            servicio.crear_panel_dashboard(pid, nombre="P21")
        assert "20 paneles" in str(error.value)
        assert "No se ha creado nada" in str(error.value)
        with pytest.raises(ValueError):
            servicio.duplicar_panel_dashboard(pid, primero["id"])
        assert len(repo.listar_paneles_dashboard(pid)) == 20
    finally:
        servicio.detener_programador()
        repo.cerrar()


def test_p11_p12_p13_declarados_en_casa():
    texto = declaracion_limites()["texto"]
    assert "13 meses" in texto
    assert "1.000 puntos" in texto
    assert "1 persona" in texto
    assert "sin medir" in texto


def test_p15_p16_no_rompe_y_salida_deshacible(entorno):
    servicio, pid, panel = entorno
    muestra = servicio.recalcular_interaccion_dashboard(
        pid, _definicion(panel, "muestra"), ["arranque-medida"])
    assert 4_000 < _pieza(muestra)["datos"]["valor"] < 7_000
    # Deshacer (sin elección) restaura la cifra entera; cambiar a
    # agregar conserva el total. Composición y filtros intactos.
    entera = servicio.recalcular_interaccion_dashboard(
        pid, _definicion(panel), ["arranque-medida"])
    assert _pieza(entera)["datos"]["valor"] == 55_000
    # Dentro del límite la cifra entera manda (p.15).
    agregada = servicio.recalcular_interaccion_dashboard(
        pid, _definicion(panel, "agregar"), ["arranque-medida"])
    assert _pieza(agregada)["datos"]["valor"] == 55_000
    # Elección inválida se rechaza en llano, no se ignora.
    mala = _definicion(panel)
    mala.setdefault("arranque", {})["interaccion"] = {
        "salida_limite": "magia"}
    with pytest.raises(ValueError):
        validar_definicion(mala)


def test_p17_lenguaje_de_negocio_sin_tecnica():
    aviso = texto_aviso_limite(1_000_000)
    for prohibida in ("memoria", "hilos", "consultas", "RAM"):
        assert prohibida not in aviso
    assert aviso.startswith("Esta salida tiene 1.000.000 filas")


def test_p18_sin_promesa_de_mas():
    texto = declaracion_limites()["texto"]
    assert "No se promete" in texto
    assert "programación automática completa" in texto


def test_g2_p9_muestra_en_aviso_30s():
    hueco = JS.split("function avisoEsperaPieza")[1].split(
        "function aplicarInteraccion")[0]
    assert "data-aviso-muestra" in hueco
    assert "Trabajar con muestra declarada" in hueco
    assert 'elegirSalidaLimite("muestra", "espera")' in hueco
    for salida in ("Seguir esperando", "Reintentar",
                   "Quitar la pieza"):
        assert salida in hueco


def test_banda_limite_tres_salidas_recomendada():
    banda = JS.split("function pintarLimitePanel")[1].split(
        "function pintarContexto")[0]
    assert "por encima de las" in banda
    assert "Agregar antes de pintar (recomendada)" in banda
    assert "Muestra declarada de" in banda
    assert "Seguir con todas asumiendo la espera" in banda
    assert "Deshacer la elección" in banda
    assert "filas <= prometidas" in banda


def test_aplicar_muestra_borde_200001_sintetico():
    filas = [{"fecha": "2025-01-01", "provincia": "Sevilla",
              "importe": 1, "cliente": "C1"}] * 200_001
    salida = {"id": "s", "nombre": "resultado", "filas": filas,
              "num_filas": 200_001, "completo": True,
              "columnas": []}
    perfil = {"temporal": "fecha", "columnas": [
        {"nombre": "importe", "rol": "numerica",
         "agregacion": "suma"}]}
    recortada, declaracion, aviso = aplicar_salida_limite(
        salida, perfil, "muestra")
    assert len(recortada["filas"]) == FILAS_MUESTRA_PANEL == 1_000
    # El total real sigue declarado: la salida no pasa a tener
    # 1.000 filas por calcular con muestra.
    assert recortada["num_filas"] == 200_001
    assert recortada["completo"] is False
    assert "200.001" in declaracion
    assert "200.001 filas" in aviso
    agregada, declaracion_ag, _ = aplicar_salida_limite(
        salida, perfil, "agregar")
    assert len(agregada["filas"]) == 1
    assert agregada["filas"][0]["importe"] == 200_001
    assert "total exacto" in declaracion_ag


def test_version_y_sin_tocar_programar():
    assert __version__ == "0.11.263"
    assert 'version = "0.11.263"' in (
        RAIZ / "pyproject.toml").read_text(encoding="utf-8")
