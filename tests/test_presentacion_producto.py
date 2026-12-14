"""Presentación del producto lista para publicar (sin publicar).

README profesional con qué resuelve, para quién, flujo 1-6, capturas
reales y límites honestos; guías por tipo de usuario y presentación
visual autocontenida en docs/.
"""

from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
README = (RAIZ / "README.md").read_text(encoding="utf-8")


def test_readme_presenta_el_producto():
    """Qué resuelve, para quién, flujo 1-6 e instalación."""
    for texto in (
        "## Qué resuelve",
        "## Para quién",
        "## El flujo, en 6 etapas",
        "1. **Proyectos.**",
        "6. **Programar.**",
        "## Cómo probarlo",
        "24 plantillas",
        "sin que tus datos salgan de tu equipo",
    ):
        assert texto in README, texto


def test_readme_limites_honestos():
    """BD 7/10 y R/Windows pendientes, declarados sin maquillar."""
    assert "7 de 10 probadas contra servidor real" in README
    assert "pendiente de probar" in README
    assert "Sin R" in README


def test_readme_capturas_reales_existen():
    """Cada captura enlazada en el README existe en el repo."""
    import re

    capturas = re.findall(r"\]\((docs/capturas/[^)]+)\)", README)
    assert len(capturas) >= 4
    for captura in capturas:
        assert (RAIZ / captura).is_file(), captura


def test_guias_y_presentacion_en_docs():
    """Guías de Carmen, Javier, Sofía y sectores; presentación HTML."""
    guias = sorted(p.name for p in (RAIZ / "docs/guias").glob("*.md"))
    assert guias == [
        "guia-carmen-administrativa-contable.md",
        "guia-javier-autonomo.md",
        "guia-sectores-plantillas-nuevas.md",
        "guia-sofia-analista-macroempresa.md",
    ]
    presentacion = (RAIZ / "docs/presentacion.html").read_text(encoding="utf-8")
    assert "ETLMaster" in presentacion
    assert presentacion.count("data:image/png;base64,") >= 6
    assert "7 de 10" in presentacion
