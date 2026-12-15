"""Presentación del producto lista para publicar (sin publicar).

README profesional con qué resuelve, para quién (por tipo de usuario,
sin nombres propios), flujo 1-6 y capturas reales; una guía por sector y
presentación visual autocontenida en docs/. Por orden de
Angel (2026-12-14), ni el README ni la presentación de docs/ llevan
por el momento las secciones «Cómo probarlo» ni «Límites honestos».
"""

from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
README = (RAIZ / "README.md").read_text(encoding="utf-8")


def test_readme_presenta_el_producto():
    """Qué resuelve, para quién y flujo 1-6."""
    for texto in (
        "## Qué resuelve",
        "## Para quién",
        "## El flujo, en 6 etapas",
        "1. **Proyectos.**",
        "6. **Programar.**",
        "Deja el cierre hecho sin acordarte de él",
        "64 plantillas en «Todos»",
        "304 tareas de sector",
        "sin que tus datos salgan de tu equipo",
    ):
        assert texto in README, texto


def test_readme_sin_secciones_retiradas_ni_nombres():
    """Sin «Cómo probarlo»/«Límites honestos» ni nombres propios.

    Orden de Angel (2026-12-14): esas dos secciones salen del README
    y de la presentación por el momento y «Para quién» va por tipo de
    usuario, solo profesión y sin nombres.
    """
    assert "## Cómo probarlo" not in README
    assert "## Límites honestos" not in README
    assert "## Estado" not in README
    for nombre in ("Carmen", "Javier", "Sofía"):
        assert nombre not in README, nombre
    assert "tu sector" not in README.lower()
    presentacion = (RAIZ / "docs/presentacion.html").read_text(encoding="utf-8")
    assert "Cómo probarlo" not in presentacion
    assert "Límites honestos" not in presentacion


def test_readme_capturas_reales_existen():
    """Cada captura enlazada en el README existe en el repo."""
    import re

    capturas = re.findall(r"\]\((docs/capturas/[^)]+)\)", README)
    assert len(capturas) >= 4
    for captura in capturas:
        assert (RAIZ / captura).is_file(), captura


def test_guias_y_presentacion_en_docs():
    """21 guías por sector, 43 generales y 64 plantillas, sin nombres; presentación."""
    guias = sorted(p.name for p in (RAIZ / "docs/guias").glob("guia-*.md"))
    guias_sector = [g for g in guias if not g.startswith("guia-general-")]
    assert len(guias_sector) == 21, guias_sector
    assert len(guias) == 64, guias
    indice = (RAIZ / "docs/guias/README.md").read_text(encoding="utf-8")
    for guia in guias_sector:
        assert f"]({guia})" in indice, guia
        texto = (RAIZ / "docs/guias" / guia).read_text(encoding="utf-8")
        for apartado in (
            "## Para quién",
            "## Qué archivos sueles traer",
            "## Encuentra la plantilla con tus palabras",
            "## Paso a paso",
            "## Ejemplo guiado ficticio",
            "## El informe que obtienes",
            "## Problemas que resuelve",
            "## La próxima vez",
        ):
            assert apartado in texto, (guia, apartado)
        problemas = texto.split("## Problemas que resuelve", 1)[1].split("## La próxima vez", 1)[0]
        import re

        numerados = re.findall(r"^\d+\. \*\*", problemas, flags=re.M)
        assert len(numerados) >= 10, (guia, len(numerados))
    presentacion = (RAIZ / "docs/presentacion.html").read_text(encoding="utf-8")
    for nombre in ("Carmen", "Javier", "Sofía"):
        assert nombre not in presentacion, nombre
        assert nombre not in indice, nombre
    assert "ETLMaster" in presentacion
    assert presentacion.count("data:image/png;base64,") >= 6
