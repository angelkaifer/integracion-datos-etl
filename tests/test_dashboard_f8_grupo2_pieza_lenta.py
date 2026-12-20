"""F8 Grupo 2: pieza lenta en su hueco (matriz 16 puntos).

Visual A de Angel + D3: esqueleto con la forma de la pieza y texto
llano con las filas verdaderas solo en primera pintura y si la
espera pasa de 400 ms; en recálculo se conserva la cifra anterior
marcada «Actualizando…» y el resto del panel ya está listo; sin
porcentaje inventado (B solo medido, exportación); cancelar solo
donde aborta de verdad; tiempo límite con salida a los 30 s sin
abortar en silencio. Incluye el cuello de fondo /proteccion medido
en G1: el asistente espera al panel pintado y el servidor lee la
muestra de candidatas como muestra, sin cargar 100.000 filas.
Sin tocar Programar y sin declarar límites (G3).
"""
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from etlmaster import __version__
from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.persistencia import crear_repositorio
from f8_siembra_medicion import definicion_todo, sembrar_proyecto

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(
    encoding="utf-8")
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(
    encoding="utf-8")
APLICACION = (RAIZ / "src/etlmaster/aplicacion.py").read_text(
    encoding="utf-8")


@pytest.fixture()
def entorno(tmp_path):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/f8g2.db")
    servicio = Servicio(repo, retencion_cargas=0,
                        datos_dir=tmp_path / "datos")
    pid = sembrar_proyecto(servicio, 1_000)
    panel = servicio.crear_panel_arranque(pid)
    yield servicio, pid, panel
    servicio.detener_programador()
    repo.cerrar()


def test_p1_p2_esqueleto_forma_y_filas_verdaderas(entorno):
    servicio, pid, panel = entorno
    esqueleto = servicio.esqueleto_dashboard(pid)
    assert esqueleto["salidas"] == [
        {"nombre": "resultado", "num_filas": 1_000}]
    piezas = esqueleto["paneles"][0]["piezas"]
    guardadas = panel["definicion"]["piezas"]
    assert [p["id"] for p in piezas] == [p["id"] for p in guardadas]
    # Forma por tipo y hueco guardado, sin ninguna cifra calculada.
    assert {p["tipo"] for p in piezas} >= {
        "indicador", "grafico", "tabla"}
    for pieza in piezas:
        assert set(pieza) == {"id", "titulo", "tipo", "subtipo",
                              "rol", "posicion"}
    assert "5500" not in json.dumps(esqueleto)
    # En pantalla: forma por tipo y texto llano con N verdadero.
    assert "formaEsqueletoHtml" in JS
    assert "Calculando con " in JS
    assert "toLocaleString(\"es-ES\")" in JS
    # Primera pintura honesta: el resto del panel aún no está listo.
    assert "puedes seguir usando el resto de la aplicación" in JS


def test_p3_umbral_antiparpadeo_400ms():
    assert "}, 400);" in HTML
    assert "/dashboard/esqueleto" in HTML
    # Si llega antes, el temporizador muere sin pintar esqueleto.
    assert "clearTimeout(temporizadorEsqueleto)" in HTML


def test_p4_p5_resto_vivo_y_recalculo_conserva_cifra(entorno):
    servicio, pid, panel = entorno
    # Recálculo: cifra anterior marcada, no esqueleto vacío.
    assert 'marca.textContent = "Actualizando…"' in JS
    assert "El resto del panel ya está listo" in JS
    assert 'tarjeta.setAttribute("aria-busy", "true")' in JS
    # El esqueleto nunca pisa cifras verdaderas ya pintadas.
    assert 'zona.querySelector("[data-pieza]")' in JS
    # Y el recálculo sigue dando la cuenta a mano tras la espera.
    respuesta = servicio.recalcular_interaccion_dashboard(
        pid, definicion_todo(panel), ["arranque-medida"])
    pieza = next(p for p in respuesta["piezas"]
                 if p["id"] == "arranque-medida")
    assert pieza["datos"]["valor"] == 5_500


def test_p6_p14_llegada_sin_salto_ni_cifra_de_otro_proyecto():
    # Secuencia de carga: respuesta vieja nunca pinta (F2-1) y el
    # esqueleto lleva la misma vigencia.
    assert "secuencia === secuenciaCargaDashboard" in HTML
    assert "proyectoId === estado.proyectoId" in HTML
    # Hueco reservado con la geometría guardada.
    assert "grid-column:" in JS and "grid-row:" in JS
    assert ".esqueleto-rejilla" in HTML


def test_p7_p8_cancelar_solo_real_y_sin_porcentaje_inventado():
    # Exportación conserva su cancelación real (AbortController).
    assert "AbortController" in JS
    # En cálculo de pieza no hay barra ni porcentaje estimado.
    bloque = JS.split("F8 G2 · Pieza lenta")[1].split(
        "Entrada: pintar")[0]
    sin_alturas = "\n".join(
        linea for linea in bloque.splitlines()
        if "height:" not in linea and "'%\"" not in linea)
    assert "%" not in sin_alturas
    assert "cancelar" not in bloque.lower() or \
        "no hay" in bloque or "sin botón de cancelar" in JS


def test_p9_p10_tiempo_limite_con_salida_y_error_en_hueco():
    assert "ESPERA_LARGA_MS = 30000" in JS
    assert "Está tardando más de lo normal" in JS
    assert "Seguir esperando" in JS
    assert "Reintentar" in JS
    assert "no se ha perdido nada" in JS
    assert "No se ha podido cargar el panel" in JS
    assert "marcarEsperaLarga" in HTML
    assert "pintarErrorEspera" in HTML
    # Recálculo lento: aviso en su hueco conservando la cifra.
    # Corrección 5 G3: temporizador por pieza dentro de su tanda.
    assert "temporizadores" in JS
    assert "avisoEsperaPieza" in JS


def test_p11_p12_lector_una_vez_y_movimiento_reducido():
    assert 'aria-busy="true"' in JS
    assert 'role="status"' in JS
    assert "anunciar(texto)" in JS
    # Movimiento reducido global apaga la animación del esqueleto;
    # la forma y el texto siguen diciendo que trabaja.
    assert "@media (prefers-reduced-motion:reduce)" in HTML
    assert "animation:none!important" in HTML
    assert "esqueleto-pulso" in HTML


def test_p13_varias_lentas_cada_una_en_su_hueco(entorno):
    servicio, pid, _panel = entorno
    piezas = servicio.esqueleto_dashboard(pid)["paneles"][0]["piezas"]
    assert len(piezas) >= 3
    huecos = {(p["posicion"]["x"], p["posicion"]["y"])
              for p in piezas}
    assert len(huecos) == len(piezas)


def test_p15_p16_texto_exacto_y_sin_regresion(entorno):
    # Texto exacto que se enseña a Angel en captura temprana.
    assert "Calculando con " in JS
    assert " filas…" in JS
    assert "Está tardando más de lo normal" in JS
    servicio, pid, _panel = entorno
    dashboard = servicio.dashboard(pid)
    piezas = dashboard["paneles"][0]["definicion"]["piezas"]
    medida = next(p for p in piezas if p["id"] == "arranque-medida")
    assert medida["datos"]["valor"] is not None


def test_cuello_proteccion_muestra_acotada_y_tras_el_panel(entorno):
    servicio, pid, _panel = entorno
    # Servidor: muestra leída como muestra, sin cargar todo.
    assert "filas_de_resultado_pagina" in APLICACION
    assert "filas_de_carga_pagina" in APLICACION
    bloque = APLICACION.split(
        "def _candidatas_personales_proyecto")[1].split(
        "def estado_proteccion_proyecto")[0]
    assert "_salidas_finales_para_arranque" not in bloque
    assert "filas_de_carga(ultima.id)" not in bloque
    # Cliente: el asistente espera a la carga del dashboard.
    assert "promesaCargaDashboard" in HTML
    assert "await promesaCargaDashboard" in HTML
    # El estado sigue siendo el real y sin valores.
    estado = servicio.estado_proteccion_proyecto(pid)
    assert estado["proyecto_id"] == pid
    assert "600000001" not in json.dumps(estado)


def test_candidata_por_forma_sigue_detectandose(tmp_path):
    # La muestra acotada no pierde la candidata de F7 G6 (P5):
    # contacto_principal con teléfonos se sigue proponiendo.
    repo = crear_repositorio(f"sqlite:///{tmp_path}/cand.db")
    servicio = Servicio(repo, retencion_cargas=0,
                        datos_dir=tmp_path / "datos")
    try:
        pid = servicio.crear_proyecto("Candidatas")["id"]
        csv = ("fecha,contacto_principal,importe\n"
               "2026-01-05,600000001,100\n"
               "2026-01-12,600000002,200\n").encode()
        servicio.subir_fuente(pid, "ventas.csv", csv)
        flujo = servicio.obtener_flujo(pid)
        fuente = next(n for n in flujo["nodos"]
                      if n["tipo"] == "fuente")
        salida = f"salida-{pid[:8]}"
        servicio.guardar_flujo(pid, list(flujo["nodos"]) + [{
            "id": salida, "tipo": "salida", "accion": None,
            "fuente_id": None, "nombre": "resultado",
            "parametros": {}, "x": 600, "y": 40}], [{
            "id": f"c-{pid[:8]}", "origen_id": fuente["id"],
            "destino_id": salida, "salida": "correcta",
            "puerto": 0}])
        servicio.ejecutar_transformacion(pid)
        estado = servicio.estado_proteccion_proyecto(pid)
        columnas = {c["columna"]: c
                    for c in estado["personales"]["columnas"]}
        assert "contacto_principal" in columnas
        assert "600000001" not in json.dumps(estado)
    finally:
        servicio.detener_programador()
        repo.cerrar()


def test_api_esqueleto_y_version(entorno):
    servicio, pid, _panel = entorno
    cliente = TestClient(crear_app(servicio))
    respuesta = cliente.get(
        f"/api/proyectos/{pid}/dashboard/esqueleto")
    assert respuesta.status_code == 200, respuesta.text
    datos = respuesta.json()
    assert datos["salidas"][0]["num_filas"] == 1_000
    assert datos["paneles"][0]["piezas"]
    assert cliente.get(
        "/api/proyectos/no-existe/dashboard/esqueleto"
    ).status_code in (400, 404)
    assert __version__ == "0.11.205"
    assert "dashboard.js?v=0.11.205" in HTML
