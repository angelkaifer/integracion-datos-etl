"""Corrección 2 Grupo 1 F3 tras re-QA acotada 0.11.113 (0.11.114).

Alcance 14 = 11 cumple + 3 parcial (7, 8, 15). Punto 8 entero,
píldora del 15 recolocada y, tras la decisión visual de Angel,
opción C para el 7 y el resto del 15: comparar en ventana
flotante con resumen veraz en la barra. Desarrollo no declara
0/0/0.
"""

from pathlib import Path

from etlmaster import __version__

RAIZ = Path(__file__).resolve().parents[1]
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(
    encoding="utf-8")
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")


def test_p8_tab_desde_desde_no_aplica_intermedio_ni_pierde_foco():
    bloque = JS.split("const guardarRango")[1].split(
        'barra.querySelectorAll("[data-filtro-rango-desde]')[0]
    # Al diferir dentro del grupo se marca el change esperado del
    # campo que se deja, por filtro y campo.
    assert "PD.rangoCambioConsumir = { id: idFiltro, campo: origen" in bloque
    # El change marcado se consume sin aplicar; el del otro campo
    # o posterior sí aplica el gesto entero.
    cambio = JS.split('entrada.addEventListener("change"')[1].split(
        'entrada.addEventListener("focusout"')[0]
    assert "PD.rangoCambioConsumir" in cambio
    assert "consumir.campo ===" in cambio
    assert "Date.now() - consumir.cuando < 1000" in cambio
    # Tab sigue calculando destino y difiriendo al otro campo.
    assert "destinoMismoGrupo" in bloque


def test_p8_sin_filtrar_enter_espacio_raton_una_vez():
    limpiar = JS.split('barra.querySelectorAll("[data-filtro-limpiar]")')[1]
    # Mismo enlace que quitar chip/Entendido/Aplicar, no solo click.
    assert "enlazarActivacion(boton" in limpiar[:400]
    assert 'boton.addEventListener("click"' not in limpiar[:400]
    # Tras limpiar, el foco va al «desde» del grupo, nunca a BODY.
    assert "desde.focus" in limpiar[:1600]


def test_p15_pildora_se_recoloca_al_repintar_y_busca_sitio_libre():
    # Al repintar la barra (chip puesto) la píldora minimizada se
    # recoloca; antes quedaba sobre «Aplicar» ya movido.
    pintar = JS.split("function pintarFiltros()")[1].split(
        "function declararUnaPantalla")[0]
    assert "if (PD.guiaMinimizada)" in pintar
    assert "posicionarGuia(null)" in pintar
    guia = JS.split("function posicionarGuia")[1].split(
        "if (PD.guiaMinimizada)")[1].split(
        "zona.classList.remove")[0]
    # Puntúa también inputs, etiquetas y chip, no solo botones.
    # Desde 0.11.118 puntúa todos los controles visibles y los
    # avisos flotantes enteros (corrección 4, parcial 15).
    assert '"button, select, input, a[href], label, .chip-cruce"' in guia
    assert "solapeAvisosP" in guia
    # Rejilla fina entre filas y el solape manda sobre la cercanía.
    assert "y <= topContexto; y += 4" in guia
    assert "(solape + solapeAvisos) * 1000" in guia
    assert "#dashboard-guardado" in guia
    # Esencia intacta: flotante opaca adaptativa, sin «Saltar».
    assert "guia-minimizada" in HTML
    assert "data-guia-saltar" not in JS


def test_p7_p15_opcion_c_comparar_en_ventana_flotante():
    # Botón-resumen veraz en la barra y detalle en ventana opaca.
    assert "data-comparar-resumen" in JS
    assert 'aria-haspopup="dialog"' in JS
    assert "Comparar: objetivo " in JS
    assert "Comparar: frente a " in JS
    assert "Comparar: periodo anterior" in JS
    assert 'class="comparar-ventana" role="dialog"' in JS
    assert "data-comparar-cancelar" in JS
    # Nota de comparación entera dentro de la ventana.
    ventana = JS.split("comparar-ventana", 1)[1].split("return html")[0]
    assert "comparar-ayuda" in ventana
    assert "data-comparar-aplicar" in ventana
    # Foco dentro al abrir, atrapado con Tab, Escape/Cancelar/clic
    # fuera cierran sin aplicar y devuelven el foco al resumen.
    assert "PD.compararAbierta = true" in JS
    assert "Foco atrapado en la ventana" in JS
    assert "cerrarVentanaComparar" in JS
    assert 'evento.target.closest(".comparar-dashboard")' in JS
    # Ventana opaca sobre las piezas, bajo la guía (90).
    capa = HTML.split("0.11.114")[1]
    assert ".comparar-ventana{position:absolute" in capa
    assert "z-index:89" in capa
    assert "background:var(--superficie);backdrop-filter:none" in capa


def test_version_01114():
    assert __version__ == "0.11.118"
    assert 'version = "0.11.118"' in (
        RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.118" in HTML
