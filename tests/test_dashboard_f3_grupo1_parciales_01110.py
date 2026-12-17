"""Parciales QA ciega F3 grupo 1 sobre 0.11.109 (0.11.110).

Cuatro parciales medidos en app real: Enter sobre la × del chip
no lo quitaba; el anuncio geo decía «Solo provincia = Sevilla»
al filtrar por Andalucía (el primer valor original, no lo
pulsado); tras «Filtrar» el foco caía a BODY; y el mensaje de
error de recálculo empujaba el lienzo 57 px. Desarrollo no
declara 0/0/0: eso es la re-QA del grupo.
"""

from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(
    encoding="utf-8")
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")


def test_enter_y_espacio_quitan_el_chip_sin_duplicar():
    bloque = JS.split('barra.querySelector("[data-quitar-cruce]")')[1]
    bloque = bloque.split("const modoComparar")[0]
    # Acción única para ratón y teclado; el clic sintético de
    # teclado (detail 0) no la repite.
    assert "const quitarCruceAccion = () => {" in bloque
    assert "enlazarActivacion(quitarCruce, quitarCruceAccion)" in bloque
    ayuda = JS.split("function enlazarActivacion")[1].split(
        "function nombreLegible")[0]
    assert 'evento.key === "Enter" || evento.key === " "' in ayuda
    assert "activadoPorTeclado" in ayuda


def test_anuncio_geo_dice_lo_pulsado_no_el_primer_valor():
    bloque = JS.split("function ponerCruce")[1].split(
        "async function bajarAlDetalle")[0]
    # Andalucía (etiqueta), nunca Sevilla (valoresOriginales[0]).
    assert '(etiqueta || valor)' in bloque
    assert '"Solo " + columna + " = " + valor' not in bloque
    assert "const promesa = aplicarInteraccion" in bloque


def test_foco_filtrar_geo_y_cruce_no_cae_a_body():
    for selector in ("[data-geo-filtrar]", "[data-cruce-valor]"):
        bloque = JS.split(
            'zona.querySelectorAll("' + selector + '")')[1][:2600]
        assert "boton.focus({ preventScroll: true });" in bloque
        assert "document.activeElement !== document.body" in bloque
        assert "equivalente.focus({ preventScroll: true })" in bloque
        # Enter/Espacio de verdad también en estos botones.
        assert "enlazarActivacion(boton," in bloque


def test_error_no_desplaza_el_lienzo():
    bloque = HTML.split("El mensaje del dashboard flota")[1][:600]
    assert "#mensaje-informes.fallo" in bloque
    assert "position:fixed" in bloque
    assert "bottom:1rem" in bloque
    # En impresión sigue sin salir (regla anterior intacta).
    assert "#etapa-informes .mensaje" in HTML


def test_version_01110():
    assert 'version = "0.11.120"' in (
        RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert '__version__ = "0.11.120"' in (
        RAIZ / "src/etlmaster/__init__.py").read_text(encoding="utf-8")
