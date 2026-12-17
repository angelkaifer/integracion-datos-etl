"""Pantalla 1 · Proyectos como entrada (0.10.45).

«¿Qué quieres resolver hoy?» con promesa de una frase y confianza
visible, tres caminos por tarea accionables directos (sin clic extra)
que crean el proyecto desde la plantilla más cercana declarada en la
tarjeta, las 24 plantillas por sector detrás con tarjetas escaneables
(problema, Obtienes, Necesitas; detalle desplegable), zona de soltar
archivo que de verdad carga, crear en blanco / ejemplo etiquetado /
importar como puertas claras y «Tu trabajo de este mes» con última
ejecución real, lo que falta para repetir y «Repetir con archivo
nuevo». Arranque vacío, sin redirecciones automáticas y sin promesas
de minutos ni de ahorro.
"""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.persistencia import crear_repositorio

RAIZ = Path(__file__).resolve().parent.parent
INTERFAZ = (RAIZ / "src" / "etlmaster" / "interfaz.html").read_text(encoding="utf-8")


@pytest.fixture()
def cliente(tmp_path):
    """Cliente HTTP con servicio real y base SQLite temporal."""
    repo = crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db")
    return TestClient(crear_app(Servicio(repo)))


def _trozo(inicio: str, fin: str) -> str:
    return INTERFAZ[INTERFAZ.index(inicio) : INTERFAZ.index(fin, INTERFAZ.index(inicio))]


def test_entrada_promesa_confianza_y_subtitulo() -> None:
    seccion = _trozo('id="etapa-proyectos"', 'id="etapa-llegada"')
    for texto in (
        "1 · Proyectos",
        "¿Qué quieres resolver hoy?",
        "Prepara los archivos de cada mes viendo cada paso,",
        "sin programar y sin que tus datos salgan de tu equipo — y el mes que",
        "viene repites sin rehacerlo.",
        "Tus datos no salen de este equipo. Sin cuentas",
        "y sin registro.",
        "Elige por el trabajo que te quita tiempo.",
    ):
        assert texto in seccion, texto
    # Sin promesas de minutos ni de ahorro en la entrada.
    for promesa in ("5 minutos", "en minutos", "ahorra", "ahorro"):
        assert promesa not in seccion, promesa


def test_tres_caminos_directos_sin_clic_extra() -> None:
    seccion = _trozo('id="etapa-proyectos"', 'id="etapa-llegada"')
    for texto in (
        "Limpiar el Excel de cada mes",
        "Limpiar mi archivo",
        'data-camino="gen-limpiar-excel"',
        "Juntar dos archivos",
        "Juntar mis archivos",
        'data-camino="gen-juntar-dos-archivos"',
        "Un gráfico para enseñar",
        "Crear mi gráfico",
        'data-camino="gen-hacer-grafico"',
        # La plantilla general se declara en cada tarjeta.
        "«Limpiar un Excel»",
        "«Hacer un gráfico de tus datos»",
        "Partir desde una plantilla",
    ):
        assert texto in seccion, texto
    # Nada de puerta intermedia «Ver estos 3 caminos».
    assert "Ver estos 3 caminos" not in INTERFAZ
    assert "Ver caminos" not in seccion
    # El clic crea directo reutilizando la creación desde plantilla y
    # la persona se queda en Proyectos con aviso «Ir a…» opcional.
    caminos = _trozo('document.querySelectorAll("[data-camino]")', "/* Soltar un archivo")
    assert "crearProyectoDesdePlantilla(boton.dataset.camino, boton)" in caminos
    crear = _trozo("async function crearProyectoDesdePlantilla", "let plantillasDialogoToken")
    assert "Te quedas en" not in crear  # aviso retirado en 0.10.59
    assert 'mensajeConIrA("mensaje-proyecto"' in crear
    assert "mostrarEtapa" not in crear


def test_caminos_crean_proyecto_con_huecos_sin_datos(cliente) -> None:
    """Cada camino = su plantilla: pasos montados, huecos sin cargar."""
    esperados = {
        "preparar-clientes-sin-repetidos": ["clientes.csv"],
        "conciliar-banco-facturas": ["facturas.csv", "extracto-banco.csv"],
        "pedidos-tienda-online": ["pedidos.csv"],
    }
    for plantilla_id, huecos in esperados.items():
        respuesta = cliente.post(
            "/api/proyectos/desde-plantilla", json={"plantilla_id": plantilla_id}
        )
        assert respuesta.status_code == 201, respuesta.text
        proyecto = respuesta.json()
        assert proyecto["num_pasos"] > 0
        assert sorted(proyecto["archivos_que_faltan"]) == sorted(huecos)
        assert proyecto["ultima_ejecucion"] is None
        assert proyecto["es_ejemplo"] is False
    # El catálogo: 64 base (Todos) + 304 contextualizadas de sector.
    catalogo = cliente.get("/api/plantillas").json()
    assert len(catalogo) == 368
    assert sum(p["tipo_catalogo"] != "sector_contextualizada" for p in catalogo) == 64
    assert sum(p["tipo_catalogo"] == "sector_contextualizada" for p in catalogo) == 304


def test_plantillas_escaneables_y_cierre_como_estaba() -> None:
    tarjeta = _trozo("function tarjetaPlantilla", "function puntuarPlantilla")
    # A la vista: problema (nombre), Obtienes y Necesitas.
    assert "plantilla.nombre" in tarjeta
    assert "<strong>Obtienes:</strong>" in tarjeta
    assert "<strong>Necesitas:</strong>" in tarjeta
    # Detalle único en el botón info; la tarjeta no duplica desplegable.
    assert "<details>" not in tarjeta
    assert "plantilla-info" in tarjeta
    assert "data-variante-radio" not in tarjeta
    assert "formas de hacerlo: pulsa ⓘ" in tarjeta
    # Cerrar sin cambios con el botón no pide confirmación; clic fuera
    # y Escape mantienen el aviso con «No volver a mostrar» (punto 2).
    assert '$("plantillas-cerrar").addEventListener("click", () =>' in INTERFAZ
    assert "¿Seguro que quieres cerrar?" in INTERFAZ
    assert "No volver a mostrar este aviso" in INTERFAZ
    assert 'localStorage.getItem(\n      "etlmaster-aviso-cierre-plantillas")' in INTERFAZ


def test_zona_soltar_entrada_carga_de_verdad() -> None:
    seccion = _trozo('id="etapa-proyectos"', 'id="etapa-llegada"')
    assert "O suelta aquí tu archivo y empezamos por ver qué trae" in seccion
    assert 'id="zona-soltar-entrada"' in seccion
    carga = _trozo("async function cargarArchivoDesdeEntrada", "const zonaSoltarEntrada")
    # Crea proyecto con el nombre del archivo y sube con la misma
    # subida de Llegada (elección incluida), sin redirección.
    assert 'apiJson("/api/proyectos", "POST"' in carga
    assert "enviarArchivoConEleccion(" in carga
    assert '"/fuentes"' in carga
    assert "mostrarEtapa" not in carga
    assert "Te quedas en" not in carga  # aviso retirado en 0.10.59
    # Formato no admitido: no se crea ningún proyecto.
    assert "No se ha creado ningún proyecto." in carga
    # Cancelar la elección deja el proyecto vacío y el aviso lo dice.
    assert "quedó creado" in carga and "y vacío" in carga


def test_puertas_blanco_ejemplo_importar(cliente) -> None:
    seccion = _trozo('id="etapa-proyectos"', 'id="etapa-llegada"')
    for texto in (
        "Crear proyecto en blanco",
        'id="formulario-proyecto"',
        "Partir desde una plantilla",
        'id="boton-plantillas"',
        "Importar un proyecto",
        'id="boton-importar"',
    ):
        assert texto in seccion, texto
    # El ejemplo nace etiquetado como ejemplo en el resumen de tarjeta.
    ejemplo = cliente.post("/api/proyectos/ejemplo", json={}).json()
    assert ejemplo["es_ejemplo"] is True
    assert ejemplo["archivos_que_faltan"] == []
    tarjeta = _trozo("function tarjetaProyecto", "function coincideBusqueda")
    assert "Ejemplo · datos ficticios" in tarjeta


def test_tu_trabajo_de_este_mes_y_repetir(cliente) -> None:
    seccion = _trozo('id="etapa-proyectos"', 'id="etapa-llegada"')
    assert "Tu trabajo de este mes" in seccion
    tarjeta = _trozo("function tarjetaProyecto", "function coincideBusqueda")
    # Última ejecución real y progreso solo con datos reales.
    assert "p.ultima_ejecucion" in tarjeta
    assert "p.archivos_que_faltan" in tarjeta
    assert "Te falta" in tarjeta
    assert "Repetir con archivo nuevo" in tarjeta
    # Repetir es la acción pedida: abre y va a Llegada a recargar.
    repetir = _trozo(
        'document.querySelectorAll("[data-repetir]")',
        'document.querySelectorAll("[data-restaurar]")',
    )
    assert "abrirProyecto(boton.dataset.repetir)" in repetir
    assert 'mostrarEtapa("llegada")' in repetir
    # Sin ejecutar y con huecos: falta el archivo, nada inventado.
    proyecto = cliente.post(
        "/api/proyectos/desde-plantilla",
        json={"plantilla_id": "preparar-clientes-sin-repetidos"},
    ).json()
    assert proyecto["archivos_que_faltan"] == ["clientes.csv"]
    fuente = cliente.get(f"/api/proyectos/{proyecto['id']}").json()["fuentes"][0]
    recarga = cliente.post(
        f"/api/proyectos/{proyecto['id']}/fuentes/{fuente['id']}/recargar",
        files={
            "archivo": (
                "clientes.csv",
                b"nombre,correo,telefono\nAna,ana@ejemplo.es,600\n",
                "text/csv",
            )
        },
    )
    assert recarga.status_code in (200, 201), recarga.text
    despues = cliente.get("/api/proyectos").json()[0]
    assert despues["archivos_que_faltan"] == []
    assert despues["fuentes"][0]["sin_cargar"] is False


def test_arranque_vacio_y_estado_vacio_una_accion(cliente) -> None:
    assert cliente.get("/api/proyectos").json() == []
    pintar = _trozo("function pintarProyectos()", "function cerrarMenusProyecto")
    assert "la app arranca vacía, sin datos precargados" in pintar
    assert "Empezar limpiando mi archivo" in pintar
    assert pintar.count("data-camino-vacio=") == 1


def test_version_01045() -> None:
    assert 'version = "0.11.100"' in (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert '__version__ = "0.11.100"' in (RAIZ / "src" / "etlmaster" / "__init__.py").read_text(
        encoding="utf-8"
    )
    assert "## [0.10.48]" in (RAIZ / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "## Estado" not in (RAIZ / "README.md").read_text(encoding="utf-8")
