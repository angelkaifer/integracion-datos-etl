"""Parciales QA ciega grupo 6 sobre 0.11.95 (-> 0.11.96).

Focos: rango desde→hasta con clic/Tab y foco en BODY,
CanvasGradient al recalcular en edición, banda falta R en
cabecera/dashboard y pieza en espera alcanzable desde el
catálogo, «Media de latitud» como tercer indicador y escala
del mapa de calor tapando etiquetas. Esc en headless y equipo
limpio sin R quedan como huecos declarados, no verificados.
"""

from datetime import date, timedelta
from pathlib import Path

from etlmaster import __version__
from etlmaster.dashboard_arranque import componer_arranque
from etlmaster.dashboard_paneles import validar_definicion

RAIZ = Path(__file__).resolve().parent.parent
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(encoding="utf-8")
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")


def test_version_parciales_grupo6_01196():
    assert __version__ == "0.11.114"
    assert "dashboard.js?v=0.11.114" in HTML


def _salida_geo():
    filas = []
    inicio = date(2025, 1, 6)
    for i in range(306):
        filas.append({
            "fecha": (inicio + timedelta(weeks=i % 102)).isoformat(),
            "canal": ["tienda", "web", "telefono"][i % 3],
            "cliente": ["Ana", "Luis", "Marta", "Pablo"][i % 4],
            "importe": 50 + (i % 7) * 10,
            "unidades": 1 + i % 5,
            "latitud": 36.7 + (i % 10) * 0.31,
            "longitud": -6.3 + (i % 12) * 0.47,
        })
    return {
        "id": "s1", "nombre": "Ventas geo",
        "columnas": [{"nombre": n, "tipo": t} for n, t in [
            ("fecha", "fecha"), ("canal", "texto"),
            ("cliente", "texto"), ("importe", "numero"),
            ("unidades", "entero"), ("latitud", "numero"),
            ("longitud", "numero")]],
        "filas": filas, "num_filas": len(filas), "completo": True,
        "estado_datos": {"codigo": "actual", "etiqueta": "al día"},
    }


def test_no_media_de_latitud_tercer_indicador():
    arranque = componer_arranque(_salida_geo())
    titulos = [p["titulo"] for p in arranque["definicion"]["piezas"]]
    assert "Media de latitud" not in titulos
    assert "Media de longitud" not in titulos
    # El tercer indicador vuelve a la medida que manda.
    assert titulos[2] == "¿Media de importe?"
    propuestas = [p["titulo"] for p in arranque["propuestas"]]
    assert not any("latitud" in t or "longitud" in t
                   for t in propuestas if t.startswith("Media"))


def test_rango_destino_clic_y_tab_no_cae_en_body():
    # El destino se recuerda en pointerdown (antes del change
    # que repinta) y guardarRango enfoca su equivalente, también
    # con error; Tab calcula el destino antes de guardar.
    assert "rangoDestinoFoco" in JS
    assert 'barra.addEventListener("pointerdown"' in JS
    assert "function enfocarDestinoRango" not in JS  # es const local
    assert "const enfocarDestinoRango" in JS
    assert "enfocarDestinoRango(destinoFoco)" in JS
    # 0.11.113: guardarRango lleva origen y si enfocar origen.
    assert "guardarRango(id, selectorDestinoBarra(destino || entrada)," in JS
    assert "Date.now() - destino.cuando < 1000" in JS


def test_calor_visualmap_tramo_real_y_escala_sin_tapar():
    # Sin celdas o todas iguales: nunca min=max/Infinity
    # (CanvasGradient «undefined» en edición, QA 0.11.95).
    assert "max: maxCalor > minCalor ? maxCalor : minCalor + 1" in JS
    assert "const minCalor = valoresCalor.length" in JS
    # Sitio reservado para etiquetas + escala Menos/Más.
    assert "grid: { top: 8, bottom: 72" in JS
    assert 'text: ["Más", "Menos"]' in JS
    # Un gráfico que no pinta no tumba el recálculo entero.
    assert "Este gráfico no se ha podido pintar" in JS


def test_banda_falta_r_en_dashboard_y_cabecera():
    assert 'id="dashboard-banda-r"' in HTML
    assert "function pintarBandaR" in JS
    assert "En espera: falta R." in JS
    # Banda compacta en una fila (0.11.98): enlace oficial + Comprobar R
    # sin la ayuda larga de accionesRHtml, que empujaba el lienzo.
    cuerpo = JS.split("function pintarBandaR")[1][:2400]  # D8: enlace del servidor
    assert "Descargar R desde CRAN (oficial)" in cuerpo
    assert "data-comprobar-r" in cuerpo
    assert "pintarBandaR();" in JS
    assert "PanelDashboard.pintarBandaR" in HTML
    # La cabecera no dice «Sin avisos» a secas si falta R.
    assert '"⚠ Falta R"' in HTML


def test_pieza_espera_r_alcanzable_desde_catalogo_y_guardable():
    assert 'data-anadir-propia="espera_r"' in HTML
    assert "Pieza en espera de R: contraste estadístico" in HTML
    assert "espera_r: { tipo: \"texto\"" in JS
    assert 'motivo: "espera_r", nivel: "ambar"' in JS
    # La pieza que añade el catálogo se guarda de verdad.
    pieza = {
        "id": "espera-r-1", "tipo": "texto",
        "titulo": "Contraste estadístico (en espera de R)",
        "posicion": {"x": 0, "y": 8, "ancho": 6, "alto": 3},
        "bloqueada": False, "informe_id": None,
        "datos": {"avisos": [], "supuestos": [], "resumen": None,
                  "cuentas": None, "cifra": None,
                  "texto": "En espera: falta R. El contraste "
                           "estadístico se construye en el banco "
                           "de «4 · Salida e informes» y se envía "
                           "a este panel; sin R esta pieza espera "
                           "en ámbar, sin cifra inventada. El resto "
                           "del panel funciona perfecto sin R.",
                  "aviso": True, "motivo": "espera_r",
                  "nivel": "ambar"},
        "opciones": {},
    }
    definicion = validar_definicion({"piezas": [pieza]})
    datos = definicion["piezas"][0]["datos"]
    assert datos["aviso"] is True and datos["motivo"] == "espera_r"
