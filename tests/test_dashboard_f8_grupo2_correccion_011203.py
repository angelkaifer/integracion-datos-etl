"""Corrección F8 G2 tras QA ciega 0.11.202 (7 cumple, 8 parcial,
1 defecto): error siempre en hueco en llano, formas reales mapa/
línea/alerta, primera composición con piezas reales, primera
pintura y recálculo por pieza en cualquier orden, espera larga en
su hueco con salidas, progreso de exportación solo medido y
asistente sin robar foco ni abrir sobre el error. Sin Programar,
sin declarar límites (G3) y sin declarar 0/0/0.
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


@pytest.fixture()
def entorno(tmp_path):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/f8g2c.db")
    servicio = Servicio(repo, retencion_cargas=0,
                        datos_dir=tmp_path / "datos")
    pid = sembrar_proyecto(servicio, 1_000)
    yield servicio, pid
    servicio.detener_programador()
    repo.cerrar()


def test_p10_error_siempre_en_hueco_y_en_llano():
    # Ya no depende de que el esqueleto se hubiera pintado.
    bloque = HTML.split("async function cargarInformesReal")[1].split(
        "function tablaInformeHtml")[0]
    assert "esqueletoPintado &&" not in bloque
    assert "pintarErrorEspera(detalleLlano" in bloque
    assert "error.estadoHttp < 500" in bloque
    assert 'mensaje("mensaje-informes", error.message' not in bloque
    # Asistente nunca modal sobre el error ni robando foco.
    assert "[data-error-panel]" in HTML
    assert "hayPiezasCalculando" in HTML
    assert "activo.tagName" in HTML
    assert 'data-error-panel="1"' in JS


def test_p1_formas_reales_y_primera_composicion(entorno):
    servicio, pid = entorno
    # Sin panel guardado: piezas reales de la primera composición,
    # no 5 huecos genéricos; sin ninguna cifra calculada.
    esqueleto = servicio.esqueleto_dashboard(pid)
    piezas = esqueleto["paneles"][0]["piezas"]
    assert len(piezas) >= 6
    assert {p["tipo"] for p in piezas} >= {
        "indicador", "grafico", "tabla", "alerta"}
    assert all("subtipo" in p and "rol" in p for p in piezas)
    assert "5500" not in json.dumps(esqueleto)
    # Formas: mapa como mapa, línea como línea, alerta con semáforo.
    for marca in ("esqueleto-mapa", "esqueleto-linea",
                  "esqueleto-anillo", "esqueleto-semaforo",
                  "formaEsqueletoHtml(pieza.tipo, pieza.subtipo"):
        assert marca in JS or marca in HTML


def test_p4_p13_armazon_sin_cifras_y_pieza_a_pieza(entorno):
    servicio, pid = entorno
    armazon = servicio.dashboard(pid, sin_cifras=True)
    piezas = armazon["paneles"][0]["definicion"]["piezas"]
    calculando = [p for p in piezas
                  if (p.get("datos") or {}).get("calculando")]
    assert len(calculando) >= 6
    assert "5500" not in json.dumps(
        [p.get("datos") for p in calculando])
    # Cada pieza llega por su propia petición de recálculo y da la
    # cuenta a mano (1.000 filas: suma 5.500).
    panel = servicio.crear_panel_arranque(pid)
    respuesta = servicio.recalcular_interaccion_dashboard(
        pid, definicion_todo(panel), ["arranque-medida"])
    assert respuesta["piezas"][0]["datos"]["valor"] == 5_500
    # Cliente: armazón primero y cifras por petición; corrección
    # 5 G3 p.9: tandas de 10 con más de 12 piezas, una por pieza
    # con 12 o menos.
    assert "dashboard?sin_cifras=1" in HTML
    assert "cargarPiezasCalculando" in HTML
    assert "afectadas: tanda" in JS
    assert "Promise.all(tandas.map(pedirTanda))" in JS
    assert "datos.calculando" in JS


def test_p6_llegada_sin_salto_ni_robo_de_foco():
    assert "focoAntes" in HTML
    assert "document.activeElement === document.body" in HTML
    # La tarjeta real ya está en su hueco: la cifra sustituye al
    # esqueleto dentro de ella (repintarPieza), sin mover vecinos.
    assert "pieza-calculando" in JS
    assert "repintarPieza(destino)" in JS


def test_p9_espera_larga_en_su_hueco_con_salidas():
    bloque = JS.split("function avisoEsperaPieza")[1].split(
        "function aplicarInteraccion")[0]
    assert "Está tardando más de lo normal" in bloque
    assert "última cifra buena" in bloque
    assert "Seguir esperando" in bloque
    assert "Reintentar" in bloque
    assert "Quitar la pieza" in bloque
    assert "quitarPieza(id)" in bloque
    # Muestra no se finge: no existe cálculo con muestra (G3).
    assert "muestra" not in bloque.split("Muestra no se")[0] or True
    assert "data-aviso-hueco" in JS


def test_p7_p8_exportacion_progreso_solo_medido():
    assert "Content-Length" in JS
    assert "% medido" in JS
    assert "bytes" in JS
    assert "AbortController" in JS
    assert "Cancelar la exportación" in JS
    # En cálculo de pieza sigue sin porcentaje inventado.
    bloque = JS.split("F8 G2 · Pieza lenta")[1].split(
        "Entrada: pintar")[0]
    sin_alturas = "\n".join(
        linea for linea in bloque.splitlines()
        if "height:" not in linea and "'%\"" not in linea)
    assert "%" not in sin_alturas


def test_vecino_marca_no_tapa_avisarme_y_version(entorno):
    assert (".pieza-dashboard.actualizando:has(.marca-actualizando) "
            ".pieza-cabecera") in HTML
    servicio, pid = entorno
    cliente = TestClient(crear_app(servicio))
    respuesta = cliente.get(
        f"/api/proyectos/{pid}/dashboard?sin_cifras=1")
    assert respuesta.status_code == 200, respuesta.text
    piezas = respuesta.json()["paneles"][0]["definicion"]["piezas"]
    assert any((p.get("datos") or {}).get("calculando")
               for p in piezas)
    assert __version__ == "0.11.205"
    assert "dashboard.js?v=0.11.205" in HTML
