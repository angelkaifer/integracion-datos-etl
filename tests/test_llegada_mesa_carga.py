"""Pruebas de la mesa de carga de Llegada (propuesta A, 0.8.9).

Solo cambia la cara de la pestaña 2: zona de arrastrar y soltar con
botón «Seleccionar archivo», otras fuentes en lista compacta con
chevron dentro de la tarjeta y fuentes cargadas con distintivo de
avisos y menú ⋯. La llegada en bruto y los contratos no cambian.
"""

import pytest
from fastapi.testclient import TestClient

from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.persistencia import crear_repositorio

VENTAS_MALAS = (
    b"cliente,importe,fecha\n"
    b"Lucia,100,12/12/2026\n"
    b"Marcos,NO ES NUMERO,12/12/2026\n"
    b"Ana,50,31/02/2026\n"
)


@pytest.fixture()
def cliente(tmp_path):
    """Cliente HTTP con SQLite temporal.

    Args:
        tmp_path: carpeta temporal de pytest.

    Returns:
        TestClient de la aplicación.
    """
    servicio = Servicio(crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db"))
    return TestClient(crear_app(servicio))


@pytest.fixture()
def html(cliente):
    """Interfaz servida en la raíz.

    Args:
        cliente: cliente HTTP de la prueba.

    Returns:
        HTML completo de la aplicación.
    """
    respuesta = cliente.get("/")
    assert respuesta.status_code == 200
    return respuesta.text


def test_mesa_de_carga_protagonista(html):
    """Zona de arrastre con botón moderno, tarjetas y frase en bruto."""
    assert 'class="zona-carga"' in html
    assert "Arrastra tu archivo aquí" in html
    assert "Suelta el archivo para cargarlo" in html
    assert 'id="boton-seleccionar-archivo"' in html
    assert "Seleccionar archivo" in html
    # Variante A (0.9.2): seis tarjetas con icono, nombre amable y
    # extensión subordinada; nada de «Excel .xlsx» en la misma línea.
    assert html.count('class="tarjeta-formato"') == 6
    for nombre in ("Excel", "CSV", "JSON", "LibreOffice", "Texto", "XML"):
        assert f'class="nombre-formato">{nombre}</span>' in html
    assert "Excel .xlsx" not in html
    # 0.10.46: resto de formatos como chips con ⓘ, sin párrafo permanente.
    assert "También admitimos" not in html
    assert 'class="chip-ayuda-formato"' in html
    assert "Parquet, Feather y ORC (extra opcional)" in html
    assert "Se carga tal cual viene, con" in html
    assert "Aquí no se limpia nada" in html
    # El selector nativo queda oculto tras el botón, no a la vista.
    assert 'id="archivo-subida" class="input-oculto"' in html
    assert "Choose File" not in html
    assert "Subir archivo" not in html


def test_soltar_y_seleccionar_mismo_camino(html):
    """Drop y selección comparten función y endpoint; fuera no se abre."""
    assert "async function subirArchivo(archivo)" in html
    assert "subirArchivo(evento.target.files[0])" in html
    assert "subirArchivo(archivos[0])" in html
    assert "enviarArchivoConEleccion(" in html
    assert '"/fuentes",' in html
    assert 'document.addEventListener("dragover"' in html
    assert 'document.addEventListener("drop"' in html
    assert "Suelta un archivo cada vez" in html


def test_estado_de_carga_y_error_en_llano(html):
    """Nombre, tamaño y progreso al cargar; error legible si no vale."""
    assert 'id="estado-carga"' in html
    assert 'role="progressbar"' in html
    assert "cargando…" in html
    assert "function tamanoLegible(bytes)" in html
    assert "Ese archivo no se puede cargar: su formato no está entre los " in html
    assert "Prueba con otro archivo; no se ha cargado nada." in html


def test_otras_formas_con_chevron_dentro(html):
    """BD, API, URL y Sheets a la derecha, sin triángulo desbordado."""
    assert "Otras fuentes" in html
    assert "list-style-position" not in html
    assert "summary::-webkit-details-marker{display:none}" in html
    assert html.count('class="chevron-fuente"') == 4
    assert html.count('class="icono-fuente"') >= 4
    for titulo in ("Base de datos", "API web", "Dirección web de un archivo", "Google Sheets"):
        assert f"<h3>{titulo}</h3>" in html
    # Los formularios actuales siguen completos y con sus ids.
    for id_formulario in (
        "formulario-base-datos",
        "formulario-api",
        "formulario-url",
        "formulario-sheets",
    ):
        assert f'id="{id_formulario}"' in html


def test_fuentes_cargadas_con_menu_y_distintivo(html):
    """Fila de fuente con avisos, Ver datos y menú ⋯ por teclado."""
    assert "Ya cargados" in html
    assert 'class="distintivo avisos"' in html
    assert 'data-menu-fuente="' in html
    assert 'aria-haspopup="menu"' in html
    assert "Acciones de la fuente " in html
    assert "Historial de cargas" in html
    assert "Volver a cargar" in html
    assert 'aria-label="Volver a cargar la fuente' in html
    assert "Eliminar fuente" in html
    assert "filas cargadas tal cual" in html
    # Menú navegable: flechas, Escape con retorno de foco y cierre fuera.
    assert "function conectarMenusFuente(zona)" in html
    assert 'evento.key === "ArrowDown"' in html
    assert 'evento.key === "Escape"' in html
    # El aviso en bruto conserva su texto y sus acciones de corrección.
    assert "no encajan" in html
    assert "se corrige en el lienzo" in html
    assert "Quitar las filas con errores" in html
    assert "data-corregir-fuente" in html


def test_responsive_sin_desborde(html):
    """En ventana estrecha la lista pasa debajo de la zona de carga."""
    assert ".mesa-llegada{display:grid" in html
    assert "@media (max-width:900px)" in html
    assert ".mesa-llegada{grid-template-columns:minmax(0,1fr)}" in html


def test_llegada_en_bruto_intacta(cliente):
    """Subir por el endpoint de siempre: todo llega, detección avisa."""
    proyecto = cliente.post("/api/proyectos", json={"nombre": "Mesa"}).json()
    respuesta = cliente.post(
        f"/api/proyectos/{proyecto['id']}/fuentes",
        files={"archivo": ("ventas.csv", VENTAS_MALAS, "text/csv")},
    )
    assert respuesta.status_code == 201, respuesta.text
    fuente = respuesta.json()
    assert fuente["num_filas"] == 3
    assert fuente["aviso"]["total"] == 2
    detalle = cliente.get(f"/api/proyectos/{proyecto['id']}").json()
    assert detalle["fuentes"][0]["num_filas"] == 3
    assert detalle["fuentes"][0]["aviso"]["total"] == 2
