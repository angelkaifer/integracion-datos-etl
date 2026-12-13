"""Lienzo: selección y franja sin hueco (0.10.52).

Puntos 2, 4, 6, 7 y 9 del testeo 3 de Angel. Las imágenes citadas
(``franja_disminuir``) no están en ``user/files``: el punto 2 se
reproduce por la descripción (letra lo más pequeña posible y
alejarse) y se declara en el documento de entrega.

2. Franja blanca entre «Sin avisos» y Proyecto/Etapa al poner la
   letra mínima y alejarse: ``--alto-barra`` quedaba con la altura
   anterior (entero) y la franja pegajosa se despegaba.
4. «Editar paso»: clic fuera del cuadro cierra, como los diálogos ya
   corregidos, avisando si hay cambios sin guardar.
6. Primer clic en un nodo solo lo selecciona; ya seleccionado, un
   clic abre edición o vista según el nodo. Doble clic y teclado
   siguen; arrastrar no abre.
7. Nodos de entrada (fuente) sin «Editar» en el menú de botón
   derecho; «Ver datos» sí. Los pasos conservan «Editar».
9. Ctrl+clic izquierdo arrastrado en el lienzo en blanco: marco de
   selección múltiple para eliminar varios a la vez, con cuentas en
   llano, confirmación y deshacer, sin romper el pan ni la selección
   simple; Ctrl+Espacio y Suprimir como equivalente de teclado.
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


# --- Punto 2: sin franja blanca entre barra y Proyecto/Etapa -----------------


def test_franja_pegada_a_la_barra_sin_hueco_subpixel():
    assert ".franja{position:sticky;top:calc(var(--alto-barra,0px) - 1px)" in INTERFAZ
    ajustar = _trozo("function ajustarAltoCabecera()", 'document.querySelectorAll("nav.etapas')
    # Altura real con decimales, no el entero que dejaba el hueco.
    assert "barra.getBoundingClientRect().height" in ajustar
    assert "barra.offsetHeight" not in ajustar
    # Cualquier cambio de alto (letra, zoom, giro) recoloca lo pegajoso.
    assert "new ResizeObserver(() => ajustarAltoCabecera())" in ajustar
    assert "observadorCabecera.observe(barraCabecera)" in ajustar


def test_cambiar_letra_recoloca_la_cabecera():
    cambiar = _trozo("function cambiarLetra(paso)", 'document.querySelectorAll("#boton-letra-menos')
    assert "ajustarAltoCabecera();" in cambiar
    assert "requestAnimationFrame(ajustarAltoCabecera);" in cambiar
    # La escala mínima sigue siendo la de siempre.
    assert "const ESCALAS_LETRA = [0.9, 1, 1.125, 1.25];" in INTERFAZ


# --- Punto 4: clic fuera de «Editar paso» cierra, avisando si hay cambios ----


def test_editar_paso_clic_fuera_cierra_como_los_demas_dialogos():
    cierre = _trozo("function fotoFormularioNodo()", "/* Cambiar parámetros:")
    assert '$("dialogo-nodo").addEventListener("click"' in cierre
    assert 'clicFueraDeDialogo($("dialogo-nodo"), evento)' in cierre
    assert "intentarCerrarEditorNodo();" in cierre
    # Cancelar y Escape pasan por el mismo sitio.
    assert '$("nodo-cerrar").addEventListener("click", intentarCerrarEditorNodo);' in cierre
    assert '$("dialogo-nodo").addEventListener("cancel"' in cierre


def test_editar_paso_avisa_antes_de_tirar_cambios_sin_guardar():
    cierre = _trozo("function fotoFormularioNodo()", "/* Cambiar parámetros:")
    assert "function hayCambiosSinGuardarNodo()" in cierre
    assert "Tienes cambios sin guardar en" in cierre
    assert "¿Cerrar sin guardar?" in cierre
    # La foto se toma al abrir, con el formulario ya pintado.
    abrir = _trozo("async function abrirEditor(nodo)", "function opcionesColumna")
    assert "estado.fotoFormularioNodo = fotoFormularioNodo();" in abrir
    assert abrir.index("pintarParametros(estado.borradorNodo, accion);") < abrir.index(
        "estado.fotoFormularioNodo = fotoFormularioNodo();"
    )


# --- Punto 6: primer clic selecciona, el siguiente abre ----------------------


def test_primer_clic_solo_selecciona_y_el_siguiente_abre():
    nodo = _trozo(
        'elemento.addEventListener("pointerdown", (evento) => {\n    if (evento.button !== 0',
        "/* Conexión arrastrando la flecha",
    )
    assert "if (!conCtrl && !yaSeleccionado) fijarSeleccionNodos([nodo.id]);" in nodo
    assert "seleccionado. " in nodo
    assert "Pulsa otra vez para editarlo." in nodo
    assert "Pulsa otra vez para ver sus datos." in nodo
    assert "abrirNodoSeleccionado(nodo, elemento);" in nodo
    abrir = _trozo("function abrirNodoSeleccionado", "async function eliminarSeleccionados")
    assert 'if (nodo.tipo === "accion") abrirEditor(nodo);' in abrir
    assert 'else abrirPanel(nodo, "vistazo", elemento);' in abrir
    # Arrastrar mueve y guarda, nunca abre.
    assert 'if (movido) { await guardarFlujo(""); return; }' in nodo
    # El segundo clic de un doble clic lo manda el dblclick de siempre.
    assert "if (e.detail >= 2) return;" in nodo


def test_doble_clic_y_teclado_siguen_funcionando():
    nodo = _trozo("function prepararNodo(elemento, nodo)", "/* Conexión arrastrando la flecha")
    doble = nodo.split('elemento.addEventListener("dblclick"')[1].split("});")[0]
    assert 'if (nodo.tipo === "fuente") abrirPanel(nodo, "amplio", elemento, true);' in doble
    assert 'nodo.tipo === "repetir" && !estado.cajaAbierta) abrirCaja(nodo);' in doble
    assert "else abrirEditor(nodo);" in doble
    # Enter/Espacio sigue abriendo el vistazo y llevando el foco.
    assert 'abrirPanel(nodo, "vistazo", elemento, true);' in nodo
    # La etiqueta anuncia el nuevo gesto en llano.
    assert "Primer clic para seleccionarlo" in INTERFAZ
    assert "Ctrl+clic o Ctrl+Espacio" in INTERFAZ


# --- Punto 7: fuente sin «Editar» en el menú, con «Ver datos» ----------------


def test_menu_fuente_sin_editar_y_con_ver_datos():
    menu = _trozo(
        "function abrirMenuContextual(nodo, x, y, conTeclado)", "function cerrarMenuContextual"
    )
    assert '(nodo.tipo !== "fuente"' in menu
    assert '\'<button type="button" role="menuitem" data-op="editar">\'' in menu
    assert '\'<button type="button" role="menuitem" data-op="ver">Ver datos</button>\'' in menu
    # Editar ya no lleva a ver datos en ninguna rama del menú.
    assert 'if (nodo.tipo === "fuente") abrirPanel(nodo, "amplio", null, true);' not in menu
    assert 'else if (op === "editar") abrirEditor(nodo);' in menu
    # La lista de pasos ya lo hacía así y se mantiene.
    assert 'data-lista-accion="editar"' in INTERFAZ


# --- Punto 9: marco Ctrl+arrastrar y eliminar varios a la vez ----------------


def test_marco_ctrl_arrastrar_sin_romper_el_pan():
    pan = _trozo(
        '$("lienzo-envoltura").addEventListener("pointerdown"',
        "function prepararNodo(elemento, nodo)",
    )
    assert "const conMarco = evento.ctrlKey || evento.metaKey;" in pan
    assert 'marco.className = "marco-seleccion";' in pan
    assert "if (conMarco) { pintarMarco(e); return; }" in pan
    # Sin Ctrl, el pan de siempre: la vista sigue al ratón.
    assert "envoltura.scrollLeft = inicioScrollX - dx;" in pan
    assert "envoltura.scrollTop = inicioScrollY - dy;" in pan
    # Solo desde el vacío y botón izquierdo, como el pan.
    assert 'if (evento.button !== 0 || evento.pointerType === "touch") return;' in pan
    assert "if (!enVacio) return;" in pan
    # El marco suma a lo ya seleccionado y anuncia las cuentas.
    assert "fijarSeleccionNodos([...seleccionPrevia, ...dentro]);" in pan
    assert "textoCuentasSeleccion(" in pan
    # Estilos del marco con tokens (claro y oscuro) y forzados.
    assert ".marco-seleccion{position:absolute" in INTERFAZ
    assert "border:2px dashed var(--flujo-oscuro)" in INTERFAZ
    assert ".marco-seleccion{border:2px dashed ButtonText" in INTERFAZ


def test_barra_seleccion_cuentas_en_llano_y_objetivos_44():
    assert 'id="barra-seleccion"' in INTERFAZ
    assert 'id="texto-seleccion" role="status"' in INTERFAZ
    assert 'id="boton-eliminar-seleccion"' in INTERFAZ
    assert 'id="boton-quitar-seleccion"' in INTERFAZ
    assert ".barra-seleccion .boton{min-height:44px}" in INTERFAZ
    cuentas = _trozo("function cuentasSeleccion(nodos)", "function pintarSeleccionNodos()")
    assert "nodos seleccionados" in cuentas
    assert "Al eliminar se quitan también" in cuentas
    assert "no se quita desde el lienzo: se queda" in cuentas
    assert "Puedes deshacerlo con Ctrl+Z." in cuentas
    # Contorno distinto del anillo del panel: cuentas y marcas cuadran.
    assert ".nodo.en-seleccion{outline:3px dashed var(--flujo-oscuro)" in INTERFAZ


def test_eliminar_seleccionados_confirma_y_se_puede_deshacer():
    eliminar = _trozo("async function eliminarSeleccionados()", "/* Pan del lienzo")
    assert "¿Seguro que quieres eliminar " in eliminar
    assert "if (!confirm(pregunta)) return;" in eliminar
    # Las fuentes se quedan; el resto sale con sus conexiones e hijos.
    assert 'nodos.filter((n) => n.tipo !== "fuente")' in _trozo(
        "function cuentasSeleccion(nodos)", "function textoCuentasSeleccion"
    )
    assert "cuentas.idsFuera.has(c.origen_id)" in eliminar
    # Guardar por el flujo de siempre: entra en el historial (Ctrl+Z).
    assert "await guardarFlujo(" in eliminar
    assert "Puedes deshacerlo con Ctrl+Z." in eliminar


def test_teclado_equivalente_ctrl_espacio_y_suprimir():
    nodo = _trozo("function prepararNodo(elemento, nodo)", "/* Conexión arrastrando la flecha")
    assert "(evento.ctrlKey || evento.metaKey)" in nodo
    assert "alternarSeleccionNodo(nodo);" in nodo
    assert "estado.nodosSeleccionados.length >= 2" in nodo
    assert "await eliminarSeleccionados();" in nodo
    # Escape quita la selección; clic en el vacío también.
    assert "limpiarSeleccionNodos(true);" in INTERFAZ
    # Atajos anunciados en Ajustes y ayuda.
    assert "selección múltiple" in INTERFAZ


def test_sin_redirecciones_ni_datos_precargados(cliente):
    respuesta = cliente.get("/")
    assert respuesta.status_code == 200
    assert "barra-seleccion" in respuesta.text
    proyectos = cliente.get("/api/proyectos")
    assert proyectos.status_code == 200
    datos = proyectos.json()
    lista = datos if isinstance(datos, list) else datos.get("proyectos", [])
    assert lista == []


def test_version_01052():
    assert 'version = "0.10.61"' in (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert '__version__ = "0.10.61"' in (RAIZ / "src" / "etlmaster" / "__init__.py").read_text(
        encoding="utf-8"
    )
    assert "## [0.10.52]" in (RAIZ / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "## Estado (0.10.61)" in (RAIZ / "README.md").read_text(encoding="utf-8")
