"""Parciales QA grupo 5 F2 (0.11.93): D1 blanco local, D2
inspector dentro de pantalla, D3 pantalla completa del indicador
y D4 formato coherente al cambiar la medida."""

from pathlib import Path

from etlmaster import __version__
from etlmaster.dashboard_arranque import calcular_pieza_arranque, perfilar_salida
from tests.test_dashboard_grupo5_edicion_procedencia import pieza, salida_ventas

RAIZ = Path(__file__).resolve().parent.parent
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(encoding="utf-8")
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")


def test_version_parciales_grupo5():
    assert __version__ == "0.11.112"


def test_d1_blanco_solo_local_hasta_guardar():
    crear = JS.split("async function crearPanelEnBlanco()")[1].split(
        "function borrarTodoPanel()")[0]
    # No crea en la API al abrirlo: nace local y sucio de sesión.
    assert "apiJson" not in crear
    assert "blancoSinGuardar = true" in crear
    assert "guardado: false" in crear
    assert "panelAnteriorBlanco" in crear
    # Salir sin guardar lo retira y vuelve al anterior.
    salir = JS.split("async function salirEdicion(guardar)")[1].split(
        "function pintarBotonEjecutar()")[0]
    assert "PD.panel = PD.panelAnteriorBlanco" in salir
    # 0.11.98: el texto vive en el diálogo propio, sin confirm().
    confirmar = JS.split("function confirmarSalirSinGuardar()")[1].split(
        "async function salirEdicion(guardar)")[0]
    assert "nunca" in confirmar and "se creó en el servidor" in confirmar
    assert "confirm(" not in salir
    # Recargar informes no lo pisa en su sesión.
    assert "blancoVivo" in JS


def test_d2_flotante_mide_ancho_real_y_se_acota():
    posicionar = JS.split("function posicionarFlotante(")[1].split(
        "let focoAntesProcedencia")[0]
    assert "getBoundingClientRect().width" in posicionar
    assert "window.innerWidth - ancho - 8" in posicionar
    assert "Math.min(380, window.innerWidth - 16)" not in posicionar


def test_d3_icono_indicador_por_encima_y_teclado():
    # La pieza-indicador (position:relative, después en el DOM)
    # tapaba el icono: z-index lo pone por encima, como procedencia.
    assert ".boton-pieza-completa{position:absolute" in HTML
    assert "z-index:6" in HTML.split(".boton-pieza-completa{")[1].split("}")[0]
    enlace = JS.split('zona.querySelectorAll("[data-completa]")')[1].split(
        'zona.querySelectorAll("[data-salir-completa]")')[0]
    assert 'addEventListener("click", alternar)' in enlace
    assert 'evento.key === "Enter"' in enlace
    assert 'evento.key === " "' in enlace


def test_d4_formato_coherente_con_aviso_al_cambiar_medida():
    assert 'id="modificar-formato-aviso"' in JS
    assert "data-es-dinero" in JS and "ajustarFormato" in JS
    assert "no hereda el formato de" in JS
    # Servidor: unidades en número no llevan €; conteo tampoco.
    salida = salida_ventas()
    perfil = perfilar_salida(salida)
    datos = calcular_pieza_arranque(
        pieza("indicador_medida", medida="unidades", formato="numero"),
        salida, perfil, "todo")
    assert datos["formato"] == "numero"
    assert not datos["valor_formateado"].endswith("€")
    conteo = calcular_pieza_arranque(
        pieza("indicador_medida", medida="importe", agregacion="conteo",
              formato="moneda"),
        salida, perfil, "todo")
    assert conteo["formato"] == "numero"
