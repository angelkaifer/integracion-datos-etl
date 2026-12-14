from pathlib import Path
RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")

def test_tarjeta_compacta_sin_churro():
    assert "Te la recomendamos porque" not in HTML
    assert "Ver detalle: qué no hace" not in HTML
    assert "es de tu tipo de negocio" not in HTML
    assert "grid-template-columns:repeat(auto-fill,minmax(min(320px,100%),1fr))" in HTML
    assert 'class="dato-plantilla"' in HTML

def test_selector_variantes_y_detalle_unico():
    assert "data-variante-selector" in HTML
    assert "data-variante-explicacion" in HTML
    assert "plantilla-info" in HTML
    assert "Encaja con tu búsqueda" in HTML

def test_filtro_todos_general_segunda():
    assert "'<option value=\"\">Todos</option>'" in HTML
    assert "'<option value=\"General\">General</option>'" in HTML
    assert HTML.index('value="">Todos') < HTML.index('value="General">General')

def test_version():
    assert 'version = "0.11.1"' in (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
