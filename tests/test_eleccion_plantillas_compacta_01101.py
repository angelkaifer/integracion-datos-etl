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
    # 0.11.7: las variantes viven en la ayuda (detalle), no en la
    # tarjeta: la tarjeta es compacta y el ⓘ abre el detalle.
    assert "variantes-plantilla" in HTML
    assert "data-variante-radio" not in HTML
    assert "plantilla-info" in HTML
    assert "Encaja con tu búsqueda" in HTML

def test_filtro_todos_general_segunda():
    # Todos primero y General segunda en la lista de categorías
    # (General sigue activa al abrir: primera pantalla en llano).
    assert "'<option value=\"\">Todos</option>'" in HTML
    assert "'<option value=\"General\">General</option>'" in HTML
    selector = HTML.split('id="sector-plantilla"')[1].split("</select>")[0]
    assert selector.index('value=""') < selector.index('value="General"')
    menu = HTML.split('id="menu-categorias-plantillas"')[1].split("</nav>")[0]
    assert menu.index("Todos") < menu.index("⭐ General")

def test_version():
    assert 'version = "0.11.107"' in (RAIZ / "pyproject.toml").read_text(encoding="utf-8")


def test_variantes_visibles_sin_desplegable_e_intro_breve():
    tarjeta = HTML.split("function tarjetaPlantilla")[1]
    assert "<select" not in tarjeta.split("function puntuarPlantilla")[0]
    assert 'type="radio"' in HTML and "variante-plantilla" in HTML
    assert "data-variante-radio" not in tarjeta.split("function puntuarPlantilla")[0]
    assert "Empieza por la operación en llano" in HTML
    assert 'placeholder="Ej.: juntar, repetidos"' in HTML
    # 0.11.10: la búsqueda manda en el backend, no en la UI local.
    assert '"/api/plantillas/buscar?texto="' in HTML
    assert "fraseEnTexto(frase, nombreNorm)" in HTML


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


def test_primera_pantalla_sin_buscar_operaciones_llano(tmp_path):
    """Render por defecto: lo primero que se ve, sin escribir nada."""
    from etlmaster.aplicacion import Servicio
    from etlmaster.persistencia import crear_repositorio

    servicio = Servicio(crear_repositorio(f"sqlite:///{tmp_path}/t.db"))
    catalogo = servicio.listar_plantillas()
    primeras = catalogo[:4]
    assert [p["nombre"] for p in primeras] == [
        "Juntar dos archivos por una columna común",
        "Traer datos de otra lista (buscar un valor)",
        "Buscar parecidos cuando el nombre no coincide exacto",
        "Filas que están en uno y no en otro",
    ]
    assert all(p["sector"] == "General" for p in primeras)
    assert not any(p["nombre"].startswith("Preparar ") for p in catalogo[:38])
    # Variantes como opciones visibles con explicación, no desplegable.
    assert all(len(p["variantes"]) >= 2 for p in primeras)
    assert all(v["explicacion"] for p in primeras for v in p["variantes"])
    tarjeta = HTML.split("function tarjetaPlantilla")[1].split(
        "function puntuarPlantilla")[0]
    # 0.11.7: sin desplegable ni radios en la tarjeta; las variantes
    # con explicación viven en la ayuda (detalle).
    assert "<select" not in tarjeta and 'type="radio"' not in tarjeta
    assert "variantes-plantilla" in HTML
    # Intro de una línea y placeholder que cabe entero.
    assert "⭐ General</strong>); si tu negocio tiene nombre" in HTML or "Empieza por la operación en llano" in HTML
    assert 'placeholder="Ej.: juntar, repetidos"' in HTML
