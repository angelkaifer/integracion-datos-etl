"""Pantalla 2 · Llegada, Mesa de carga (0.10.46).

«Suelta tus archivos tal cual», formatos con nombre amable y ⓘ por
formato, «Ya cargados» con estado en llano reconciliado con el aviso
real, otras fuentes con permiso explícito antes de cualquier envío
fuera, progreso con datos reales y errores junto al campo. La
llegada en bruto no cambia.
"""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.persistencia import crear_repositorio

RAIZ = Path(__file__).resolve().parent.parent

VENTAS = b"cliente,importe\nLucia,100\nMarcos,NO ES NUMERO\nAna,50\n"
LIMPIO = b"cliente,importe\nLucia,100\nAna,50\n"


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


def test_cabecera_mesa_de_carga(html):
    """Pastilla, titular de la propuesta y original intacto en llano."""
    assert "2 · Llegada de datos — Mesa de carga" in html
    assert "<h1>Suelta tus archivos tal cual</h1>" in html
    assert "El original no se toca" in html
    assert "te avisamos en llano y lo corriges en Trabajo" in html
    # Arrastrar protagonista + botón como alternativa de teclado.
    assert "Arrastra tu archivo aquí" in html
    assert 'id="boton-seleccionar-archivo"' in html
    assert "Seleccionar archivo" in html


def test_formatos_nombre_amable_con_ayuda_por_formato(html):
    """ⓘ por formato bajo demanda y sin párrafos permanentes."""
    for nombre in ("Excel", "CSV", "JSON", "LibreOffice", "Texto", "XML"):
        assert f'aria-label="Ayuda: formato {nombre}"' in html
    for nombre in (
        "YAML",
        "HTML con tablas",
        "Comprimidos",
        "Avro",
        "BC3",
        "EIAC",
        "SEPA",
        "SQLite",
        "Ancho fijo",
        "Parquet · Feather · ORC",
    ):
        assert f'aria-label="Ayuda: formato {nombre}"' in html
    # El resto real ya no es un párrafo permanente.
    assert "También admitimos" not in html
    assert 'class="formatos-resto"' in html
    assert "min-height:44px" in html.split(".chip-ayuda-formato{")[1][:200]


def test_ya_cargados_estado_en_llano_y_original_intacto(html):
    """Estado con palabras y símbolo, solo el aviso real."""
    assert "<h2" in html and ">Ya cargados</h2>" in html
    assert "El original queda intacto" in html
    assert "✓ Sin avisos" in html
    assert "valores no encajan" in html
    assert "míralos en Trabajo" in html
    assert "Todavía sin archivo" in html
    # No se inventa un aviso de importes vacíos que la app no detecta.
    assert "importes vacíos" not in html
    assert "Historial de cargas" in html


def test_progreso_con_datos_reales_sin_redireccion(html):
    """«Te falta 1 archivo: X» o todo cargado, con botón opcional."""
    assert 'id="progreso-llegada"' in html
    assert "Te falta 1 archivo: " in html
    assert "Te faltan " in html
    assert "✓ Todo cargado" in html
    assert "Ir a 3 · Trabajo" in html
    # Nunca «listo para ejecutar»: eso depende del lienzo.
    assert "Listo para ejecutar" not in html
    # Al cargar, aviso con filas reales y botón opcional, sin moverse.
    assert "Archivo cargado tal cual: " in html
    assert "Te quedas en" not in html  # aviso retirado en 0.10.59


def test_otras_fuentes_permiso_explicito_y_bd_honestas(html):
    """Permiso antes de salir fuera y 7/10 BD sin afirmar el resto."""
    assert "Otras fuentes" in html
    assert "solo salen datos de este" in html
    assert "pediremos permiso antes de cualquier envío fuera" in html
    assert "function pedirPermisoSalida(clave, destino, mensajeId)" in html
    assert "Sin permiso no se ha enviado nada" in html
    # Cada salida fuera pasa por el permiso: BD servidor, API, URL,
    # Sheets (conectar y pestañas).
    for clave in ('"bd"', '"api"', '"url"', '"sheets"', '"sheets-conectar"'):
        assert f"pedirPermisoSalida({clave}" in html
    assert "Probadas contra servidor real (7 de 10)" in html
    assert "IBM Db2, Microsoft Access y SAP ASE están" in html
    assert "aún sin probar contra servidor real" in html
    assert "Access\n            solo funciona en Windows" in html or (
        "solo funciona en Windows" in html
    )


def test_errores_junto_al_campo_en_llano(html):
    """Mensaje con qué hacer, campo marcado y foco; nunca solo color."""
    assert "function errorEnCampo(mensajeId, campoId, texto)" in html
    assert 'campo.setAttribute("aria-invalid", "true")' in html
    for campo in (
        "bd-tipo",
        "bd-archivo",
        "bd-servidor",
        "bd-puerto",
        "api-direccion",
        "url-direccion",
        "sheets-direccion",
    ):
        assert f"errorEnCampo(" in html and f'"{campo}"' in html


def test_sin_cargar_y_aviso_real_en_detalle(cliente):
    """El detalle expone huecos y el aviso reconcilia con las filas."""
    proyecto = cliente.post("/api/proyectos", json={"nombre": "Mesa"}).json()
    subida = cliente.post(
        f"/api/proyectos/{proyecto['id']}/fuentes",
        files={"archivo": ("ventas.csv", VENTAS, "text/csv")},
    )
    assert subida.status_code == 201, subida.text
    fuente = subida.json()
    # Llegada en bruto: las 3 filas entran tal cual, 1 valor no encaja.
    assert fuente["num_filas"] == 3
    assert fuente["aviso"]["total"] == 1
    assert fuente["sin_cargar"] is False
    limpio = cliente.post(
        f"/api/proyectos/{proyecto['id']}/fuentes",
        files={"archivo": ("limpio.csv", LIMPIO, "text/csv")},
    ).json()
    assert limpio["aviso"]["total"] == 0
    detalle = cliente.get(f"/api/proyectos/{proyecto['id']}").json()
    por_nombre = {f["nombre"].removesuffix(".csv"): f for f in detalle["fuentes"]}
    assert por_nombre["ventas"]["sin_cargar"] is False
    assert por_nombre["ventas"]["num_filas"] == 3
    assert por_nombre["limpio"]["aviso"]["total"] == 0


def test_version_01046():
    """Versión en pyproject, paquete, CHANGELOG y README."""
    assert 'version = "0.11.109"' in (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert '__version__ = "0.11.109"' in (RAIZ / "src" / "etlmaster" / "__init__.py").read_text(
        encoding="utf-8"
    )
    assert "## [0.10.48]" in (RAIZ / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "## Estado" not in (RAIZ / "README.md").read_text(encoding="utf-8")
