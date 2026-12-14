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
    assert "data-variante-radio" in HTML
    assert "variante-opcion" in HTML
    assert "plantilla-info" in HTML
    assert "Encaja con tu búsqueda" in HTML

def test_filtro_todos_general_segunda():
    assert "'<option value=\"\">Todos</option>'" in HTML
    assert "'<option value=\"General\">General</option>'" in HTML
    assert HTML.index('value="">Todos') < HTML.index('value="General">General')

def test_version():
    assert 'version = "0.11.1"' in (RAIZ / "pyproject.toml").read_text(encoding="utf-8")


def test_variantes_visibles_sin_desplegable_e_intro_breve():
    assert "<select" not in HTML.split("function tarjetaPlantilla")[1].split("function puntuarPlantilla")[0]
    assert 'type="radio"' in HTML and "variante-opcion" in HTML
    assert "General</strong> primero; debajo, tu sector." in HTML
    assert 'placeholder="Ej.: juntar dos archivos, nóminas"' in HTML
    assert "sinAcentos(plantilla.nombre).includes(frase)" in HTML


def test_juntar_dos_archivos_crea_general_no_conciliar(tmp_path):
    from fastapi.testclient import TestClient
    from etlmaster.api import crear_app
    from etlmaster.aplicacion import Servicio
    from etlmaster.persistencia import crear_repositorio
    servicio = Servicio(crear_repositorio(f"sqlite:///{tmp_path}/t.db"))
    with TestClient(crear_app(servicio)) as cliente:
        r = cliente.post("/api/proyectos/desde-plantilla", json={
            "plantilla_id": "gen-juntar-dos-archivos",
            "variante_id": "todo-primer-archivo"})
        assert r.status_code == 201, r.text
        proyecto = r.json()
        assert proyecto["nombre"] == "Juntar dos archivos por una columna común"
        detalle = cliente.get(f"/api/proyectos/{proyecto['id']}/exportar").json()
        texto = str(detalle)
        assert "conservar_todas_principal" in texto
        assert "Conciliar banco" not in texto
