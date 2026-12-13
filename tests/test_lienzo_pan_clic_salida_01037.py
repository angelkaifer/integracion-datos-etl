"""Lienzo que se arrastra, clic que edita y Salida arrastrable (0.10.37).

Puntos 3, 4 y 7 del testeo de Angel (2026-12-12): arrastrar en el
lienzo vacío mueve la vista y al llevar un nodo al borde la vista se
desplaza sola, con botón «Volver al centro»; en los nodos de trabajo
el clic abre la edición y «Ver datos» queda en el clic derecho y en
la tarjeta de edición; y Salida se arrastra al lienzo como los demás
nodos, además de añadirse con clic.
"""

from pathlib import Path

HTML = (Path(__file__).resolve().parent.parent / "src" / "etlmaster" / "interfaz.html").read_text(
    encoding="utf-8"
)


def _trozo(inicio: str, fin: str) -> str:
    """Recorta el código entre dos marcas literales de la interfaz."""
    desde = HTML.index(inicio)
    return HTML[desde : HTML.index(fin, desde)]


# --- Punto 3: arrastrar en el vacío mueve la vista --------------------------


def test_pan_en_vacio_con_cursor_de_agarre():
    lienzo = _trozo(".lienzo{position:relative", ".lienzo svg.conexiones")
    assert "cursor:grab" in lienzo
    assert ".lienzo-envoltura.arrastrando-vista{cursor:grabbing" in HTML
    pan = _trozo(
        '$("lienzo-envoltura").addEventListener("pointerdown"',
        "function prepararNodo(elemento, nodo)",
    )
    # Solo botón izquierdo y solo desde el vacío: ni nodos ni flechas.
    assert 'if (evento.button !== 0 || evento.pointerType === "touch") return;' in pan
    assert 'destino === $("lienzo")' in pan
    assert 'destino === $("svg-conexiones")' in pan
    assert "if (!enVacio) return;" in pan
    # La vista sigue al ratón: desplazamiento inverso al arrastre.
    assert "envoltura.scrollLeft = inicioScrollX - dx;" in pan
    assert "envoltura.scrollTop = inicioScrollY - dy;" in pan
    # Umbral: un clic en el vacío sigue siendo clic (deselecciona).
    assert "Math.hypot(dx, dy) < 4" in pan
    assert "suprimirClicLienzo = true;" in pan
    clic = _trozo('$("lienzo").addEventListener("click"', "/* Pan del lienzo")
    assert "if (suprimirClicLienzo) { suprimirClicLienzo = false; return; }" in clic


def test_pan_tactil_es_el_desplazamiento_nativo():
    # Con tacto no se intercepta: el desplazamiento nativo del
    # contenedor (y el zoom de pinza) quedan intactos.
    pan = _trozo(
        '$("lienzo-envoltura").addEventListener("pointerdown"',
        "function prepararNodo(elemento, nodo)",
    )
    assert 'evento.pointerType === "touch"' in pan
    envoltura = _trozo(".lienzo-envoltura{background", ".lienzo{position:relative")
    assert "overflow:auto" in envoltura
    assert "touch-action:none" not in envoltura


def test_auto_pan_al_borde_mientras_se_arrastra():
    borde = _trozo("function desplazarVistaSiBorde(", "function crearAutoPan(")
    assert "const MARGEN_AUTO_PAN = 56;" in HTML
    assert "rect.left + MARGEN_AUTO_PAN" in borde
    assert "rect.right - MARGEN_AUTO_PAN" in borde
    assert "rect.top + MARGEN_AUTO_PAN" in borde
    assert "rect.bottom - MARGEN_AUTO_PAN" in borde
    assert "envoltura.scrollLeft += dx;" in borde
    assert "envoltura.scrollTop += dy;" in borde
    # Continuo con el puntero quieto en el borde, no solo al mover.
    auto = _trozo("function crearAutoPan(", "function volverAlCentro()")
    assert "requestAnimationFrame" in auto
    assert "cancelAnimationFrame" in auto


def test_auto_pan_arrastrando_nodo_compensa_el_desplazamiento():
    nodo = _trozo(
        'elemento.addEventListener("pointerdown", (evento) => {\n    if (evento.button !== 0',
        "/* Conexión arrastrando la flecha",
    )
    # El nodo se queda bajo el puntero aunque la vista se desplace.
    assert "envoltura.scrollLeft - scrollInicioX" in nodo
    assert "envoltura.scrollTop - scrollInicioY" in nodo
    assert "const autoPan = crearAutoPan(" in nodo
    assert "autoPan.actualizar(e.clientX, e.clientY);" in nodo
    assert "autoPan.parar();" in nodo
    # Sin arrastre (clic) junto al borde no hay auto-desplazamiento.
    assert "if (movido) autoPan.actualizar" in nodo


def test_auto_pan_al_conectar_flechas():
    conexion = _trozo("function empezarConexion(evento, origen)", "function mostrarSelectorSalida")
    assert "const autoPan = crearAutoPan(" in conexion
    assert "autoPan.actualizar(e.clientX, e.clientY);" in conexion
    assert "autoPan.parar();" in conexion
    # La punta se recalcula con el rectángulo ya desplazado.
    assert "const rect = lienzo.getBoundingClientRect();" in conexion


def test_boton_volver_al_centro_encuadra_los_nodos():
    assert 'id="boton-volver-centro"' in HTML
    assert "Volver al centro" in HTML
    # Flotante sobre el lienzo: no se desplaza con el contenido.
    marco = _trozo(".lienzo-marco{", ".lienzo-envoltura{background")
    assert "position:relative" in marco
    boton = _trozo(".boton-volver-centro{", ".lienzo-envoltura{background")
    assert "position:absolute" in boton
    assert "z-index:5" in boton
    volver = _trozo("function volverAlCentro()", '$("boton-volver-centro")')
    # Sin nodos, la vista vuelve al principio.
    assert "envoltura.scrollLeft = 0;" in volver
    assert "envoltura.scrollTop = 0;" in volver
    # Con nodos, encuadra la caja que los contiene a todos.
    assert 'lienzo.querySelectorAll(".nodo")' in volver
    assert "el.offsetLeft" in volver
    assert "el.offsetTop" in volver
    assert "envoltura.clientWidth" in volver
    assert '$("boton-volver-centro").addEventListener("click", volverAlCentro);' in HTML


# --- Punto 4: clic en nodo de trabajo abre la edición -----------------------


def test_clic_en_paso_abre_edicion_y_en_el_resto_vistazo():
    # Desde 0.10.52 (punto 6): primer clic selecciona; ya seleccionado,
    # un clic abre edición en el paso y vistazo en el resto.
    nodo = _trozo(
        'elemento.addEventListener("pointerdown", (evento) => {\n    if (evento.button !== 0',
        "/* Conexión arrastrando la flecha",
    )
    # Clic sin arrastrar (umbral de 4 px): paso = edición.
    assert "Math.hypot(dxBruto, dyBruto) < 4" in nodo
    assert "if (!conCtrl && !yaSeleccionado) fijarSeleccionNodos([nodo.id]);" in nodo
    assert "abrirNodoSeleccionado(nodo, elemento);" in nodo
    abrir = _trozo("function abrirNodoSeleccionado", "async function eliminarSeleccionados")
    assert 'if (nodo.tipo === "accion") abrirEditor(nodo);' in abrir
    # Fuente, salida y caja conservan el vistazo al clic ya seleccionado.
    assert 'else abrirPanel(nodo, "vistazo", elemento);' in abrir
    # Arrastrar sigue moviendo y guardando, sin abrir nada.
    assert 'if (movido) { await guardarFlujo(""); return; }' in nodo


def test_ver_datos_en_clic_derecho_y_en_la_tarjeta_de_edicion():
    menu = _trozo(
        "function abrirMenuContextual(nodo, x, y, conTeclado)", "function cerrarMenuContextual"
    )
    assert '\'<button type="button" role="menuitem" data-op="ver">Ver datos</button>\'' in menu
    assert 'else if (op === "ver") abrirPanel(nodo, "amplio", null, true);' in menu
    # Y dentro de la tarjeta de edición, como ya estaba.
    assert 'id="nodo-ver-datos"' in HTML
    assert '$("nodo-ver-datos").addEventListener("click"' in HTML


def test_doble_clic_y_teclado_sin_cambio():
    nodo = _trozo("function prepararNodo(elemento, nodo)", "/* Conexión arrastrando la flecha")
    doble = nodo.split('elemento.addEventListener("dblclick"')[1].split("});")[0]
    assert 'if (nodo.tipo === "fuente") abrirPanel(nodo, "amplio", elemento, true);' in doble
    assert 'nodo.tipo === "repetir" && !estado.cajaAbierta) abrirCaja(nodo);' in doble
    assert "else abrirEditor(nodo);" in doble
    # Enter/Espacio sigue abriendo el vistazo y llevando el foco.
    assert 'abrirPanel(nodo, "vistazo", elemento, true);' in nodo
    # La etiqueta del paso anuncia seleccionar y luego editar.
    assert "Primer clic para seleccionarlo" in HTML
    assert "para editarlo" in HTML


# --- Punto 7: Salida arrastrable como los demás nodos -----------------------


def test_salida_arrastrable_desde_la_cinta_y_clic_para_anadir():
    boton = _trozo('id="boton-anadir-salida"', "</button>")
    assert 'draggable="true"' in HTML.split('id="boton-anadir-salida"')[0][-200:]
    assert "Salida" in boton
    arrastre = _trozo(
        '$("boton-anadir-salida").addEventListener("dragstart"', "function clonFlujo()"
    )
    assert 'evento.dataTransfer.setData("text/plain", "salida");' in arrastre
    assert 'evento.dataTransfer.effectAllowed = "copy";' in arrastre
    # El clic de siempre sigue añadiendo, por la misma creación.
    assert '$("boton-anadir-salida").addEventListener("click", () => anadirNodoSalida());' in HTML


def test_soltar_salida_en_el_lienzo_la_crea_en_ese_sitio():
    soltar = _trozo('$("lienzo-envoltura").addEventListener("drop"', "/* Colocación sin tapar")
    assert 'if (accionId === "salida") anadirNodoSalida({ x, y });' in soltar
    # Los pasos de la paleta siguen por su vía.
    assert "anadirDesdePanel(accionId, { x, y });" in soltar
    crear = _trozo("async function anadirNodoSalida(", "function clonFlujo()")
    # Una salida normal: mismo tipo que las existentes, sin conectar.
    assert 'tipo: "salida"' in crear
    assert "nombre: nombreSalidaLibre()" in crear
    assert "x: posicion.x, y: posicion.y" in crear
    assert "estado.flujo.nodos.push(nodoSalida);" in crear
    assert "await guardarFlujo(" in crear
    # Una sola creación compartida por clic y arrastre.
    assert HTML.count("async function anadirNodoSalida(") == 1
    assert HTML.count("nombreSalidaLibre(), parametros: {}") == 1
