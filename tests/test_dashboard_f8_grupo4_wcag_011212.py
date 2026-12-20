"""F8 Grupo 4: WCAG 2.2 AA recorrida (matriz 20, decisión D6).

Alcance: Dashboard completo + camino de entrada
Proyectos→Dashboard + HTML congelado. NVDA en Windows no se
ejerce en esta VM: queda como destino pendiente declarado, no
fingido. Estas pruebas fijan las correcciones de código; el
recorrido en app real y las capturas van en el informe G4 y la
QA ciega posterior es separada (sin declarar 0/0/0).
"""
from copy import deepcopy
from pathlib import Path

import pytest

from etlmaster import __version__
from etlmaster.aplicacion import Servicio
from etlmaster.dashboard_exportacion_html import (
    _conclusion_grafico,
    escribir_html_panel,
)
from etlmaster.persistencia import crear_repositorio

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(
    encoding="utf-8")

CSV = (
    b"fecha,provincia,importe\n"
    b"2025-01-05,Sevilla,10\n"
    b"2025-02-05,Sevilla,20\n"
    b"2025-03-05,Malaga,5\n"
)


@pytest.fixture()
def servicio(tmp_path):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/f8g4.db")
    yield Servicio(repo, retencion_cargas=0)
    repo.cerrar()


def _proyecto(servicio):
    pid = servicio.crear_proyecto("Ventas")["id"]
    servicio.subir_fuente(pid, "ventas.csv", CSV)
    flujo = servicio.obtener_flujo(pid)
    fuente = next(n for n in flujo["nodos"] if n["tipo"] == "fuente")
    salida = f"salida-{pid[:8]}"
    servicio.guardar_flujo(
        pid,
        list(flujo["nodos"]) + [{
            "id": salida, "tipo": "salida", "accion": None,
            "fuente_id": None, "nombre": "resultado",
            "parametros": {}, "x": 600, "y": 40}],
        [{"id": f"c-{pid[:8]}", "origen_id": fuente["id"],
          "destino_id": salida, "salida": "correcta", "puerto": 0}])
    servicio.ejecutar_transformacion(pid)
    return pid


def test_version_011212():
    assert __version__ == "0.11.263"
    assert "dashboard.js?v=0.11.263" in HTML


def test_exportar_panel_virtual_sin_persistir(servicio):
    """Vecino QA G3: «Resumen» sin guardar exporta desde la
    definición viva, sin crear el panel en silencio."""
    pid = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    antes = len(servicio.repo.listar_paneles_dashboard(pid))
    foto = servicio.componer_foto_exportacion(
        pid, "por-defecto", definicion=deepcopy(panel["definicion"]))
    assert foto["panel"]["nombre"] == "Resumen"
    assert foto["piezas"]
    assert len(servicio.repo.listar_paneles_dashboard(pid)) == antes


def test_exportar_panel_inexistente_sigue_rechazando(servicio):
    pid = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    with pytest.raises(ValueError, match="no existe"):
        servicio.componer_foto_exportacion(
            pid, "no-existe", definicion=deepcopy(panel["definicion"]))
    # Sin definición viva el virtual tampoco se inventa.
    with pytest.raises(ValueError, match="no existe"):
        servicio.componer_foto_exportacion(pid, "por-defecto")


def test_conclusion_grafico_linea_y_categorias():
    pieza = {"titulo": "Importe por mes", "cifra": {"moneda": "EUR"}}
    datos = {"tipo_grafico": "linea", "puntos": [
        {"x": "ene 2025", "y": 503}, {"x": "mar 2025", "y": 520},
        {"x": "dic 2025", "y": 345}]}
    texto = _conclusion_grafico(pieza, datos)
    assert texto.startswith("Baja de 503")
    assert "máximo 520" in texto and "mínimo 345" in texto
    datos = {"tipo_grafico": "barras", "puntos": [
        {"x": "Sevilla", "y": 30}, {"x": "Málaga", "y": 5}]}
    texto = _conclusion_grafico(pieza, datos)
    assert "Sevilla mayor" in texto and "Málaga menor" in texto


def test_html_congelado_h2_conclusion_y_alt():
    foto = {
        "proyecto": {"nombre": "Ventas"},
        "panel": {"nombre": "Resumen"},
        "exportada_en": "2026-12-19T10:00:00+01:00",
        "piezas": [{
            "id": "p1", "titulo": "Importe por mes",
            "tipo": "grafico", "posicion": {"ancho": 6},
            "cifra": {"moneda": "EUR"},
            "datos": {"tipo_grafico": "linea", "puntos": [
                {"x": "ene 2025", "y": 503},
                {"x": "dic 2025", "y": 345}],
                "tabla_exacta": {"columnas": [
                    {"nombre": "Mes"}, {"nombre": "Importe"}],
                    "filas": [["ene 2025", 503], ["dic 2025", 345]]}},
        }],
    }
    doc = escribir_html_panel(foto, "Resumen").decode("utf-8")
    assert "<h2>Importe por mes</h2>" in doc
    assert "<h3>Importe por mes</h3>" not in doc
    assert "Baja de 503" in doc
    assert 'lang="es"' in doc and "<canvas" not in doc


def test_nombres_regiones_y_objetivos_en_interfaz():
    # Regiones con nombre y main nombrado (p.5).
    assert 'aria-label="Contenido principal"' in HTML
    assert 'aria-label="Cabecera del panel' in HTML
    assert 'aria-label="Filtros del panel"' in HTML
    # Abrir proyecto dice qué proyecto (p.6/19).
    assert 'aria-label="Abrir proyecto ' in HTML
    # Objetivos: casillas/radios 24 px, guía 44 px (p.10).
    assert "width:24px;height:24px" in HTML.replace(" ", "")
    assert ".dashboard-guia .fila-botones .boton{min-height:44px}" \
        in HTML
    # Reflujo G4 (p.9).
    assert "@media (max-width:760px)" in HTML
    assert ".dashboard-contexto .chip-alerta{white-space:normal" \
        in HTML


def test_nombres_y_foco_en_dashboard_js():
    # Nombre visible contenido y pieza distinguida (2.5.3, p.6).
    assert 'aria-label="Ver filas detrás de «' in JS
    assert "Propuestas según tus datos (" in JS
    assert "Avisarme cuando… en «" in JS
    # Tabla exacta con caption (p.7).
    assert "Cifras exactas de «" in JS
    # Escape de menús antes que la guía y cierre al tabular fuera.
    assert "cerrarMenus" in JS and "focusin" in JS
    # Exportar: guarda de proyecto en carga y foco al error.
    assert "aún se está cargando" in JS
    assert 'id="exportar-error" role="alert" tabindex="-1"' in HTML
    # Entrar a editar no deja el foco en la guía minimizada.
    assert 'activo.closest(".dashboard-guia")' in JS
