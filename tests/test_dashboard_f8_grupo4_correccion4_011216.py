"""Corrección 4 F8 Grupo 4 tras re-QA ciega entera 0.11.215
(14 cumple / 6 parcial / 0 defecto; NVDA/Windows aparte).

Fija las correcciones de los parciales 2, 3, 6, 10, 14 y 20
sin romper los 14 cumple. El recorrido en app real va en el
informe de corrección 4 y la re-QA ciega entera posterior es
separada (sin declarar 0/0/0).
"""
from pathlib import Path

from etlmaster import __version__

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(
    encoding="utf-8")
BLOQUE = HTML.split("corrección 4 F8 Grupo 4", 1)[1]


def test_version_011216():
    assert __version__ == "0.11.263"
    assert "dashboard.js?v=0.11.263" in HTML


def test_foco_tras_cruzar_en_viewport():
    # restaurarFoco trae el foco a la vista (nearest), no lo
    # deja fuera de viewport tras cruzar con Enter.
    restaurar = JS.split("function restaurarFoco", 1)[1] \
        .split("function enlazarActivacion", 1)[0]
    assert "enfocarVisible(destino)" in restaurar
    assert "destino.focus({ preventScroll: true })" not in restaurar
    # Cortado por un lateral también se recentra.
    assert "caja.left < 0 || caja.right > window.innerWidth" in JS


def test_mapa_no_tapa_resumen_ni_trunca_nombre():
    # Envoltura que encoge y tabla que desplaza en su hueco:
    # la fila nunca desborda sobre el resumen en flujo.
    assert "flex:0 0 auto;min-height:0;height:auto" in BLOQUE
    assert ".dashboard-lienzo.compacto .mapa-tabla{" in BLOQUE
    assert "max-height:7rem;overflow:auto" in BLOQUE
    # Nombre entero envolviendo, acciones en su línea.
    assert '"nombre valor valor"' in BLOQUE
    assert '"ver filtrar filas"' in BLOQUE
    assert ".mapa-fila .desglose-nombre{" in BLOQUE
    assert "white-space:normal!important" in BLOQUE
    assert "text-overflow:clip!important" in BLOQUE
    # Roving del mapa intacto: una parada Tab y flechas.
    assert "grupoGeo" in JS
    assert "una parada Tab y flechas para moverte" in JS


def test_buscador_detalle_entero_320():
    # Sin el padding-right heredado que aplastaba la columna y
    # cortaba el buscador por la izquierda («uscar…»).
    assert "@media (max-width:480px)" in BLOQUE
    assert "padding-right:0;width:100%" in BLOQUE
    assert ".buscador-detalle input{" in BLOQUE
    assert "max-width:none;min-width:0" in BLOQUE
    assert "@container (max-width:320px)" in BLOQUE
    # La zona de tabla sigue declarando su desplazamiento.
    assert "solo esta zona se desplaza en horizontal" in JS


def test_aviso_creado_anunciado_una_vez():
    # Un solo canal: región viva #anuncio una vez. Resultado
    # visible y nota en pieza sin role=status, foco visible al
    # botón «Guardar cambios» con el resultado encima.
    assert 'id="aviso-editor-resultado" tabindex="-1"' in HTML
    assert 'id="centro-avisos-resultado" hidden' in HTML
    assert 'nota.setAttribute("role", "status")' not in JS
    assert "avisoGuardado = true" in JS
    assert "anunciar(texto)" in JS
    assert "enfocarVisible(boton)" in JS
    assert "enfocarVisible(resultado)" not in JS


def test_declaracion_verdadera_011216():
    assert "Declaración de la versión 0.11.227" in HTML
    # Lo corregido se declara recorrido al corregir, y la
    # revisión ciega posterior queda como hueco con criterios:
    # no se afirma un recorrido entero que aún no ha ocurrido.
    assert "Revisión independiente posterior" in HTML
    assert "todavía no se ha" in HTML
    # Corrección 5: los criterios del hueco de revisión son
    # los de sus parciales (foco y nivel del mapa/HTML).
    assert "2.4.7 y 2.4.11" in HTML
    assert "1.4.10" in HTML
    # NVDA pendiente, fuente tarde con simulación declarada y
    # resto de la app como hueco; no se firma AA completo.
    assert "NVDA en Windows" in HTML
    assert "4.1.2" in HTML and "4.1.3" in HTML
    assert "paso del tiempo simulado declarado" in HTML
    assert "Resto de la aplicación fuera del alcance" in HTML
    assert "no se firma el AA completo" in HTML
