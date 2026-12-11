"""Pruebas de accesibilidad, teclado y textos de error en lenguaje llano."""

import pytest
from fastapi.testclient import TestClient

from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.persistencia import crear_repositorio
from etlmaster.tipos import convertir, nombre_visible_tipo


@pytest.fixture()
def cliente(tmp_path):
    """Cliente HTTP con servicio real y base SQLite temporal.

    Args:
        tmp_path: carpeta temporal de pytest.

    Returns:
        TestClient listo para llamar a la API.
    """
    repo = crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db")
    return TestClient(crear_app(Servicio(repo)), raise_server_exceptions=False)


def test_interfaz_accesible_y_modo_oscuro(cliente):
    """La página trae salto al contenido, foco visible y modo oscuro."""
    html = cliente.get("/").text
    assert 'lang="es"' in html
    assert 'class="saltar" href="#contenido"' in html
    assert '<main id="contenido" tabindex="-1">' in html
    assert 'aria-live="polite"' in html
    assert "@media (prefers-color-scheme:dark)" in html
    assert 'content="light dark"' in html
    assert ":focus-visible" in html
    assert "prefers-reduced-motion" in html
    assert "aria-current" in html
    # Botón principal con contraste AA: blanco sobre #0e7490 (5,36:1),
    # no sobre el cian de marca #0891b2 (3,68:1).
    assert "--boton-fondo:#0e7490" in html
    assert "font-size:16px" in html


def test_lienzo_navegable_por_teclado(cliente):
    """Nodos enfocables sin interactivos anidados y teclas del lienzo."""
    html = cliente.get("/").text
    assert 'setAttribute("role", "group")' in html
    assert 'setAttribute("tabindex", "0")' in html
    assert 'setAttribute("role", "button")' not in html
    for tecla in ("ArrowRight", "ArrowDown", "Delete", "Backspace", "ContextMenu", "Escape"):
        assert tecla in html
    assert "conexionTeclado" in html
    assert "min-height:24px" in html  # objetivo mínimo WCAG 2.2 (2.5.8)
    assert 'id="lienzo-vacio"' in html  # estado vacío con siguiente paso


def test_nombres_visibles_de_tipo():
    """Los tipos se enseñan en lenguaje llano, no con su identificador."""
    assert nombre_visible_tipo("fecha_hora") == "fecha y hora"
    assert nombre_visible_tipo("si_no") == "sí o no"
    assert nombre_visible_tipo("entero") == "número sin decimales"
    assert nombre_visible_tipo("email") == "correo"
    assert nombre_visible_tipo("url") == "dirección web"


def test_motivos_con_formato_esperado():
    """Un valor que no encaja dice qué se esperaba, con ejemplo."""
    with pytest.raises(ValueError, match="05/02/2026"):
        convertir("32/13/2026", "fecha")
    with pytest.raises(ValueError, match="ana@ejemplo.es"):
        convertir("juan@email", "email")
    with pytest.raises(ValueError, match="45,99"):
        convertir("NO ES NUMERO", "numero")


def test_error_de_forma_en_lenguaje_llano(cliente):
    """Un cuerpo incompleto no enseña códigos ni nombres internos."""
    respuesta = cliente.post("/api/proyectos", json={})
    assert respuesta.status_code == 422
    detalle = respuesta.json()["detail"]
    assert "nombre" in detalle
    assert "body" not in detalle and "422" not in detalle


def test_no_existe_dice_que_hacer(cliente):
    """Lo que ya no está se explica con el siguiente paso."""
    respuesta = cliente.get("/api/proyectos/no-esta/flujo")
    assert respuesta.status_code in (400, 404)
    detalle = respuesta.json()["detail"]
    assert "no existe" in detalle.lower() or "ya no está" in detalle


def test_duplicado_dice_que_hacer_y_que_no_se_subio_nada(cliente):
    """Subir dos veces el mismo archivo: motivo y qué hacer."""
    proyecto = cliente.post("/api/proyectos", json={"nombre": "Cierre"}).json()
    contenido = b"nombre,importe\nAna,10\n"
    primera = cliente.post(
        f"/api/proyectos/{proyecto['id']}/fuentes",
        files={"archivo": ("clientes.csv", contenido, "text/csv")},
    )
    assert primera.status_code == 201
    segunda = cliente.post(
        f"/api/proyectos/{proyecto['id']}/fuentes",
        files={"archivo": ("clientes.csv", contenido, "text/csv")},
    )
    assert segunda.status_code == 400
    detalle = segunda.json()["detail"]
    assert "Ya hay una fuente con ese nombre" in detalle
    assert "No se ha subido nada" in detalle
