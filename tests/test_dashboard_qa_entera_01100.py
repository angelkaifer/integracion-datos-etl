"""F2-4/Extra re-QA entera F2 0.11.99: nota del indicador cortada.

Con la banda de persistencia puesta y comparación contra otra
categoría la tarjeta bajaba a 76 px y la tercera línea de la nota
(«Cifra de categoria = Hogar.») se cortaba a mitad (76 < 84).
Parcial no es corregido: estos tests fijan la corrección de
Desarrollo; el cierre lo decide la QA ciega entera. La evidencia
visual (1366×768, banda + otra categoría) va en capturas.
"""

import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(encoding="utf-8")
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")


def _visible(etiqueta: str, neutra: bool = False) -> str:
    """Réplica de la transformación visible en dashboard.js."""
    if neutra:
        texto = etiqueta.replace(
            "frente al periodo anterior", "que el anterior"
        )
        texto = re.sub(r"^.* frente a ", "que ", texto)
        texto = re.sub(r"^que [^=]+ = ", "que ", texto)
        texto = texto.replace("frente al objetivo", "que el objetivo")
        return re.sub(r" \(mismo periodo\)$", "", texto)
    texto = etiqueta.replace(
        "frente al periodo anterior", "frente al anterior"
    )
    texto = re.sub(r"^.* frente a (?:[^=]+ = )?", "frente a ", texto)
    return re.sub(r" \(mismo periodo\)$", "", texto)


def test_f2_4_comparacion_categoria_no_repite_la_elegida():
    # La frase entera sigue en title/procedencia (comp.etiqueta);
    # lo visible dice contra quién, y la nota de quién es la cifra.
    assert (
        _visible(
            "categoria = Hogar frente a categoria = Alimentación "
            "(mismo periodo)"
        )
        == "frente a Alimentación"
    )
    assert (
        _visible(
            "resto de canal (todo lo que no es Online) frente a "
            "canal = Online (mismo periodo)"
        )
        == "frente a Online"
    )
    assert (
        _visible(
            "categoria = Hogar frente a categoria = Alimentación "
            "(mismo periodo)",
            neutra=True,
        )
        == "que Alimentación"
    )
    # Periodo y objetivo no se acortan de más.
    assert _visible("frente al periodo anterior") == "frente al anterior"
    assert _visible("frente al periodo anterior", neutra=True) == (
        "que el anterior"
    )
    assert _visible("frente al objetivo 1.000 €") == (
        "frente al objetivo 1.000 €"
    )
    # Las transformaciones viven en el JS, no solo en este test.
    assert ".replace(/^.* frente a (?:[^=]+ = )?/, \"frente a \")" in JS
    assert ".replace(/^que [^=]+ = /, \"que \")" in JS
    # La nota que dice de quién es la cifra no se elimina.
    arranque = (
        RAIZ / "src/etlmaster/dashboard_arranque.py"
    ).read_text(encoding="utf-8")
    assert 'nota_actual = f"Cifra de {comp_categoria[\'actual\']}."' in arranque


def test_f2_4_comparacion_y_nota_fluyen_como_un_parrafo():
    # Un solo párrafo indicador-nota: la nota ya no es tercera
    # línea cortada cuando la banda baja la celda.
    assert "'<span class=\"indicador-nota\">' + comparacion +" in JS
    capa = HTML.split("F2-4/Extra re-QA entera 0.11.99")[1]
    assert ".dashboard-lienzo.compacto .indicador-nota{display:block;" in capa
    assert ".dashboard-lienzo.compacto .indicador-comparacion," in capa
    assert ".dashboard-lienzo.compacto .indicador-resumen{display:inline;" in capa
    assert "padding-right:0!important" in capa
    # Vista ampliada/fullscreen sigue en bloque y legible.
    assert ".pieza-dashboard:fullscreen .indicador-comparacion," in capa
    assert "font-size:1.05rem" in capa


def test_extra_banda_persistencia_ultima_fila_a_todo_ancho():
    # La banda va tras filtros y comparar, no delante envolviendo
    # a dos filas con sus botones y robando alto al lienzo.
    assert "htmlCruceYComparar(filtros) + avisoPuestosHtml" in JS
    assert '"<strong>Filtros</strong>" + avisoPuestosHtml' not in JS
    # Sigue visible con Quitar/Entendido y anunciada.
    assert "De la vez anterior (guardado automático): " in JS
    assert "data-quitar-filtros>Quitar filtros</button>" in JS
    assert "data-entendido-filtros>Entendido</button>" in JS
    capa = HTML.split("F2-4/Extra re-QA entera 0.11.99")[1]
    assert ".aviso-filtros-persistidos{" in capa
    assert "flex:1 1 100%;min-width:0;font-size:.8rem" in capa
    # Controles de filtro sobre el mínimo de 24 px (F2-22).
    assert ".dashboard-filtros button{min-height:26px}" in capa
    assert ".aviso-filtros-persistidos .boton{flex:0 0 auto;min-height:24px}" in capa


def test_version_0_11_100():
    assert 'version = "0.11.101"' in (
        RAIZ / "pyproject.toml"
    ).read_text(encoding="utf-8")
    assert '__version__ = "0.11.101"' in (
        RAIZ / "src/etlmaster/__init__.py"
    ).read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.101" in HTML
