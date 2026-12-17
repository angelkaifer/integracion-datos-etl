"""Grupo 1 F2: guardado/estado (F2-1 y T4 de QA 0.11.67)."""
from pathlib import Path
import pytest
from etlmaster.aplicacion import Servicio
from etlmaster.persistencia import crear_repositorio
RAIZ=Path(__file__).resolve().parents[1]
JS=(RAIZ/"src/etlmaster/activos/dashboard.js").read_text(encoding="utf-8")
HTML=(RAIZ/"src/etlmaster/interfaz.html").read_text(encoding="utf-8")

def test_cambio_proyecto_limpia_y_descarta_respuesta_vieja():
    assert "limpiarParaProyecto" in JS and "PD.detalleEstado.clear()" in JS
    assert "PanelDashboard.limpiarParaProyecto(id)" in HTML
    assert "secuenciaCargaDashboard" in HTML
    assert "proyectoId !== estado.proyectoId" in HTML
    assert 'if (!PD.panel) { zona.innerHTML = ""; return; }' in JS

def test_propuestas_entran_en_sesion_sin_autoguardar():
    aceptar=JS.split("async function aceptarPropuesta")[1].split("function quitarPropuesta")[0]
    assert "entrarEdicion()" in aceptar
    assert "asegurarPanelGuardado" not in aceptar
    assert "Cambios sin guardar en esta sesión" in aceptar
    quitar=JS.split("function quitarPropuesta")[1].split("function pasosGuia")[0]
    # DT3′ re-QA 0.11.104: quitar fuera de edición ya no abre
    # sesión ni deja cambios sin guardar; solo guarda la elección.
    assert "entrarEdicion" not in quitar
    assert 'programarGuardado("Quitar propuesta del arranque")' in quitar
    assert "Cada guardado automático" not in JS
    assert "Cada guardado automático" not in HTML

@pytest.fixture()
def servicio(tmp_path):
    return Servicio(crear_repositorio(f"sqlite:///{tmp_path}/g1.db"))

def test_historial_no_duplica_versiones_identicas(servicio):
    proyecto=servicio.crear_proyecto("Tienda")["id"]
    panel=servicio.crear_panel_dashboard(proyecto, plantilla="resumen")
    d1=panel["definicion"]; d1["modo_vista"]="historia"
    servicio.guardar_panel_dashboard(proyecto,panel["id"],definicion=d1,motivo="Uno")
    # Guardar otra vez lo mismo no crea versión; y si la última
    # archivada ya es la composición anterior, no se duplica.
    servicio.guardar_panel_dashboard(proyecto,panel["id"],definicion=d1,motivo="Repetido")
    versiones=servicio.versiones_panel_dashboard(proyecto,panel["id"])
    assert [v["motivo"] for v in versiones]==["Uno"]
