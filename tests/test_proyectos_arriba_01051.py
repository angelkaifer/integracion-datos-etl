"""Proyectos arriba del todo con al menos un proyecto (0.10.51).

Punto 1 del testeo 3: con al menos un proyecto, la visualización y
elección de proyectos va arriba del todo en la pestaña 1 · Proyectos,
lo primero que se ve, y caminos, plantillas y crear quedan debajo.
Sin proyectos, la entrada «¿Qué quieres resolver hoy?» tal cual.
El reordenado es del DOM (tabulación y lector de pantalla siguen el
orden visual), solo cuando el estado cambia para no perder el foco
al buscar, con niveles de encabezado acordes y sin redirecciones.
Solo papelera no cuenta: no hay proyecto que elegir.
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


def test_sin_proyectos_entrada_tal_cual_en_el_html() -> None:
    """El HTML nace en orden sin proyectos: empezar primero, lista debajo."""
    seccion = _trozo('id="etapa-proyectos"', 'id="etapa-llegada"')
    orden = [
        seccion.index("1 · Proyectos"),
        seccion.index('id="mensaje-proyecto"'),
        seccion.index('id="bloque-empezar-nuevo"'),
        seccion.index('<h1 id="titulo-entrada">¿Qué quieres resolver hoy?</h1>'),
        seccion.index("Limpiar el Excel de cada mes"),
        seccion.index("Ver las 42 plantillas por sector y problema"),
        seccion.index('id="zona-soltar-entrada"'),
        seccion.index("Crear proyecto en blanco"),
        seccion.index('id="guia-plantilla-proyectos"'),
        seccion.index('id="bloque-tus-proyectos"'),
        seccion.index("Tu trabajo de este mes"),
        seccion.index('id="lista-proyectos"'),
    ]
    assert orden == sorted(orden)
    # El aviso de estado va arriba y es invisible vacío: sin cambio visual.
    assert ".mensaje{display:none" in INTERFAZ


def test_con_proyectos_tus_proyectos_arriba_y_empezar_debajo() -> None:
    """ordenarEntradaProyectos pone tus proyectos primero en el DOM."""
    ordenar = _trozo("function ordenarEntradaProyectos", "function pintarProyectos()")
    con = ordenar.index(
        '["bloque-tus-proyectos", "guia-plantilla-proyectos", "bloque-empezar-nuevo"]'
    )
    sin = ordenar.index(
        '["bloque-empezar-nuevo", "guia-plantilla-proyectos", "bloque-tus-proyectos"]'
    )
    assert con < sin
    # Reordenado del DOM, no solo visual: tabulación y lector coinciden.
    assert "seccion.appendChild($(id))" in ordenar
    assert 'seccion.classList.toggle("con-proyectos", hayProyectos)' in ordenar
    # Separación visual de empezar algo nuevo debajo (claro y oscuro:
    # tokens del sistema, sin colores fijos nuevos).
    assert "#etapa-proyectos.con-proyectos #bloque-empezar-nuevo" in INTERFAZ
    assert "border-top:2px solid var(--linea)" in INTERFAZ
    # La ayuda declara el orden en llano.
    assert "los ves primero arriba del todo" in INTERFAZ


def test_condicion_un_proyecto_vivo_y_papelera_no_cuenta(cliente) -> None:
    """La condición es vivos > 0; solo papelera deja crear primero."""
    pintar = _trozo("function pintarProyectos()", "function cerrarMenusProyecto")
    assert "const vivos = proyectosCache.filter((p) => !p.eliminado_en);" in pintar
    assert "ordenarEntradaProyectos(vivos.length > 0);" in pintar
    assert '$("barra-lista-proyectos").hidden = vivos.length === 0;' in pintar
    assert "No tienes proyectos activos: lo que está en la papelera sigue " in pintar
    # Arranque vacío y, al crear uno, ya hay proyecto que elegir.
    assert cliente.get("/api/proyectos").json() == []
    creado = cliente.post("/api/proyectos", json={"nombre": "Cierre mensual"})
    assert creado.status_code == 201, creado.text
    lista = cliente.get("/api/proyectos").json()
    assert len(lista) == 1 and lista[0]["eliminado_en"] is None
    # Al eliminarlo queda solo papelera: no cuenta como proyecto vivo.
    borrado = cliente.delete(f"/api/proyectos/{lista[0]['id']}")
    assert borrado.status_code == 200
    lista = cliente.get("/api/proyectos").json()
    assert len(lista) == 1 and lista[0]["eliminado_en"]


def test_solo_reordena_al_cambiar_para_no_perder_el_foco() -> None:
    """Buscar u ordenar no mueve bloques: el foco se queda donde está."""
    ordenar = _trozo("function ordenarEntradaProyectos", "function pintarProyectos()")
    assert "if (seccion.dataset.ordenEntrada === orden) return;" in ordenar
    assert "seccion.dataset.ordenEntrada = orden;" in ordenar
    # Sin redirección automática al reordenar ni al pintar.
    assert "mostrarEtapa" not in ordenar
    pintar = _trozo("function pintarProyectos()", "function cerrarMenusProyecto")
    assert "mostrarEtapa" not in pintar


def test_encabezados_acordes_al_orden() -> None:
    """Con proyectos: Tu trabajo h1, ¿Qué quieres…? h2, apartados h3."""
    ordenar = _trozo("function ordenarEntradaProyectos", "function pintarProyectos()")
    assert 'cambiarNivelEncabezado($("titulo-trabajo-mes"), hayProyectos ? "H1" : "H2")' in ordenar
    assert 'cambiarNivelEncabezado($("titulo-entrada"), hayProyectos ? "H2" : "H1")' in ordenar
    assert 'cambiarNivelEncabezado(encabezado, hayProyectos ? "H3" : "H2")' in ordenar
    # Los siete apartados de empezar llevan la clase que se ajusta.
    seccion = _trozo('id="etapa-proyectos"', 'id="etapa-llegada"')
    assert seccion.count('class="encabezado-empezar"') == 7
    # Al cambiar de nivel se conservan atributos y contenido.
    cambiar = _trozo("function cambiarNivelEncabezado", "function ordenarEntradaProyectos")
    assert "nuevo.setAttribute(atributo.name, atributo.value)" in cambiar
    assert "elemento.replaceWith(nuevo)" in cambiar
    # Estilos del nivel h3 en caminos, zona de soltar y puertas.
    for regla in (".camino h3{margin:0}", ".zona-soltar-entrada h3{margin-top:0}"):
        assert regla in INTERFAZ, regla


def test_objetivos_y_caminos_intactos_debajo() -> None:
    """Debajo siguen caminos, plantillas y crear, con objetivos ≥44 px."""
    seccion = _trozo('id="etapa-proyectos"', 'id="etapa-llegada"')
    for texto in (
        'data-camino="preparar-clientes-sin-repetidos"',
        'data-camino="conciliar-banco-facturas"',
        'data-camino="pedidos-tienda-online"',
        'id="boton-plantillas"',
        'id="formulario-proyecto"',
        'id="puerta-ejemplo"',
        'id="boton-importar"',
        'id="buscar-proyecto"',
        'id="orden-proyectos"',
        'id="vista-proyectos"',
    ):
        assert texto in seccion, texto
    assert ".enlace-boton{background:none;border:0;padding:.6rem .2rem;min-height:44px" in INTERFAZ
    assert ".boton-menu{min-width:44px;min-height:44px" in INTERFAZ


def test_version_01051() -> None:
    """Versión en pyproject, paquete, CHANGELOG y README."""
    assert 'version = "0.10.88"' in (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert '__version__ = "0.10.88"' in (RAIZ / "src" / "etlmaster" / "__init__.py").read_text(
        encoding="utf-8"
    )
    assert "## [0.10.51]" in (RAIZ / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "## Estado (0.10.88)" in (RAIZ / "README.md").read_text(encoding="utf-8")
