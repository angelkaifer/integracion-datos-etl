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
    # Letra base 1rem = 16 px a escala 1, ajustable con A−/A+ (0.10.47).
    assert "font-size:1rem" in html
    assert 'id="boton-letra-mas"' in html


def test_lienzo_navegable_por_teclado(cliente):
    """Nodos enfocables sin interactivos anidados y teclas del lienzo."""
    html = cliente.get("/").text
    assert 'setAttribute("role", "group")' in html
    assert 'setAttribute("tabindex", "0")' in html
    assert 'setAttribute("role", "button")' not in html
    for tecla in ("ArrowRight", "ArrowDown", "Delete", "Backspace", "ContextMenu", "Escape"):
        assert tecla in html
    assert "conexionTeclado" in html
    assert "min-height:44px" in html  # objetivos de al menos 44 px (0.10.44)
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


def test_sistema_visual_b_y_tema_elegible(cliente):
    """Tokens B, Inter local y tema claro/oscuro/automático sin CDN."""
    html = cliente.get("/").text
    # Mesa de trabajo clara: fondo cálido, lienzo claro con puntos de 28 px
    # y azul noche solo en franja de pestañas y títulos.
    assert "--fondo:#f7f5f0" in html
    assert "--lienzo:#fdfcf9" in html
    assert "--punto-lienzo:#e3ded2" in html
    assert "background-size:28px 28px" in html
    assert "--consola:#0f2233" in html
    assert "--titulo:#0f2233" in html
    # Familias con fondo suave y texto corregido un paso más oscuro.
    for token in (
        "--familia-limpieza:#155e75",
        "--familia-limpieza-fondo:#e0f2f7",
        "--familia-uniones:#6d28d9",
        "--familia-uniones-fondo:#ede9fe",
        "--familia-operaciones:#9a3412",
        "--familia-operaciones-fondo:#ffedd5",
    ):
        assert token in html
    # Densidad cómoda y radios B.
    assert "min-height:44px" in html  # botón principal
    assert "height:40px" in html  # filas de tabla
    assert "--radio:16px" in html
    assert "--radio-control:10px" in html
    # Inter servida por la propia aplicación; nada de CDN.
    assert 'font-family:"Inter"' in html
    assert "/activos/inter-variable.woff2" in html
    assert "fonts.googleapis" not in html
    fuente = cliente.get("/activos/inter-variable.woff2")
    assert fuente.status_code == 200
    assert fuente.headers["content-type"].startswith("font/woff2")
    assert 30_000 < len(fuente.content) < 60_000
    # Tema: claro por defecto, interruptor visible y automático como opción.
    # 0.10.50: densidad cómoda por defecto junto al tema.
    assert '<html lang="es" data-tema="claro" data-densidad="comoda">' in html
    assert 'id="selector-tema"' in html
    # 0.10.65: cuatro opciones; automático por horas e igual que el
    # sistema (el antiguo automático) son opciones distintas.
    for opcion in ('value="claro"', 'value="oscuro"', 'value="automatico"',
                   'value="sistema"'):
        assert opcion in html
    assert ':root[data-tema="oscuro"]' in html
    assert ':root[data-tema="automatico"]' in html
    assert ':root[data-tema="sistema"]' in html
    assert "--fondo:#171a1f" in html  # oscuro B
    assert "--lienzo:#1d2127" in html
    assert "--boton-fondo:#22d3ee" in html  # botón oscuro invertido
    assert 'id="aviso-tema"' in html  # aviso puente si el equipo va en oscuro
    # La ayuda de cabecera vive en el ⓘ, sin párrafos permanentes.
    assert "data-ayuda-texto" in html
    assert "Trae tus datos tal cual vienen" in html
    assert "Los pasos están arriba: busca por lo que quieres hacer" in html
