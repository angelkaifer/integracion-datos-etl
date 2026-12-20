"""Flechas laterales y cuadros que vuelven a su sitio (0.10.36).

Puntos 1, 2 y 6 del testeo de Angel (2026-12-12): flechas izquierda y
derecha centradas en los laterales para navegar entre pestañas sin
estropear la vista; cuadro de plantillas con Cerrar visible sin bajar,
clic fuera con aviso «¿Seguro que quieres cerrar?» y opción de no
volver a mostrarlo; e info de un nodo que se cierra con clic fuera y
vuelve a donde estaba la persona sin cerrar todo lo de detrás.
"""

from pathlib import Path

HTML = (Path(__file__).resolve().parent.parent / "src" / "etlmaster" / "interfaz.html").read_text(
    encoding="utf-8"
)


def _trozo(inicio: str, fin: str) -> str:
    """Recorta el código entre dos marcas literales de la interfaz."""
    desde = HTML.index(inicio)
    return HTML[desde : HTML.index(fin, desde)]


# --- Punto 1: flechas laterales entre etapas -------------------------------


def test_flechas_laterales_presentes_y_discretas():
    assert 'id="flecha-etapa-anterior"' in HTML
    assert 'id="flecha-etapa-siguiente"' in HTML
    css = _trozo(".flecha-etapa{", ".flecha-etapa-izquierda{left")
    # Flotantes, centradas en vertical y con las variables de tema.
    assert "position:fixed" in css
    assert "top:50%" in css
    assert "translateY(-50%)" in css
    assert "var(--superficie)" in css
    assert ".flecha-etapa-izquierda{left:.5rem}" in HTML
    assert ".flecha-etapa-derecha{right:.5rem}" in HTML
    # En móvil se ocultan (0.10.50): tapaban el contenido y la
    # navegación superior ya cambia de etapa a la vista.
    assert "@media (max-width:760px){.flecha-etapa{display:none}}" in HTML
    # No imprimen y el foco visible es el general de la app.
    assert ".flecha-etapa{display:none!important}" in HTML
    assert ".flecha-etapa:focus-visible" in HTML


def test_flechas_siguen_el_orden_superior_con_herramientas():
    orden = _trozo("const ORDEN_ETAPAS", "const nombreEtapaCorto")
    posiciones = [
        orden.index(f'"{etapa}"')
        for etapa in (
            "proyectos",
            "llegada",
            "trabajo",
            "salida",
            "informes",
            "programar",
            "herramientas",
        )
    ]
    assert posiciones == sorted(posiciones)


def test_flechas_estado_por_etapa_y_destino_anunciado():
    actualizar = _trozo("function actualizarFlechasEtapa(etapa)", "function irEtapaVecina")
    # Ocultas en los extremos: sin anterior en Proyectos ni siguiente
    # en Herramientas.
    assert "anterior.hidden = indice <= 0;" in actualizar
    assert "siguiente.hidden = indice < 0 || indice >= ORDEN_ETAPAS.length - 1;" in actualizar
    # Cada flecha anuncia su destino, sin el número de etapa.
    assert '"Ir a " + nombreEtapaCorto(ORDEN_ETAPAS[indice - 1])' in actualizar
    assert '"Ir a " + nombreEtapaCorto(ORDEN_ETAPAS[indice + 1])' in actualizar
    assert 'setAttribute("aria-label", destino)' in actualizar
    # Se actualizan en cada cambio de etapa, también con la guarda.
    mostrar = _trozo("function mostrarEtapa(etapa)", "const MENSAJE_DE_ETAPA")
    assert "actualizarFlechasEtapa(etapa);" in mostrar
    assert "estado.etapa = etapa;" in mostrar


def test_flechas_navegan_por_mostrar_etapa_con_su_guarda():
    ir = _trozo("function irEtapaVecina(paso)", "function mostrarEtapa(etapa)")
    assert "mostrarEtapa(destino);" in ir
    assert '$("flecha-etapa-anterior").addEventListener("click", () => irEtapaVecina(-1));' in HTML
    assert '$("flecha-etapa-siguiente").addEventListener("click", () => irEtapaVecina(1));' in HTML
    # La guarda de proyecto activo sigue en mostrarEtapa, sin atajos.
    mostrar = _trozo("function mostrarEtapa(etapa)", "const MENSAJE_DE_ETAPA")
    assert 'if (!estado.proyectoId && etapa !== "proyectos" && etapa !== "herramientas")' in mostrar


# --- Punto 2: cuadro de plantillas -----------------------------------------


def test_plantillas_cerrar_visible_en_cabecera_fija():
    cuadro = _trozo('<dialog id="dialogo-plantillas"', '<dialog id="dialogo-confirmar')
    # Un solo Cerrar, en la cabecera y antes de la lista: visible sin bajar.
    assert cuadro.count('id="plantillas-cerrar"') == 1
    assert cuadro.index('class="dialogo-cabecera"') < cuadro.index('id="plantillas-cerrar"')
    assert cuadro.index('id="plantillas-cerrar"') < cuadro.index('id="plantillas-recomendadas"')
    cabecera = _trozo(".dialogo-cabecera{", ".dialogo-cabecera h2")
    assert "position:sticky" in cabecera
    assert "top:0" in cabecera


def test_plantillas_cerrar_visible_cierra_directo_sin_aviso():
    # Acción explícita: no pasa por el aviso de confirmación.
    assert (
        '$("plantillas-cerrar").addEventListener("click", () =>\n'
        '  $("dialogo-plantillas").close());' in HTML
    )


def test_plantillas_clic_fuera_pide_confirmacion_y_escape_cierra():
    # Corrección 9 F8 G4 p.3: Escape cierra la capa superior
    # igual que Cerrar en todo el inventario; la confirmación
    # anti-descuido queda para el clic fuera.
    clic = _trozo(
        '$("dialogo-plantillas").addEventListener("click"',
        '$("dialogo-plantillas").addEventListener("cancel"',
    )
    assert "clicFueraDeDialogo(" in clic
    assert "intentarCerrarPlantillas();" in clic
    escape = _trozo(
        '$("dialogo-plantillas").addEventListener("cancel"',
        '$("plantillas-confirmar-cierre")',
    )
    # Escape cierra directo, igual que el botón Cerrar.
    assert "evento.preventDefault();" in escape
    assert '$("dialogo-plantillas").close();' in escape
    assert "intentarCerrarPlantillas();" not in escape
    # El aviso, con su casilla de no volver a mostrar.
    assert "¿Seguro que quieres cerrar?" in HTML
    assert 'id="plantillas-no-volver-avisar"' in HTML
    assert "No volver a mostrar este aviso" in HTML


def test_plantillas_no_volver_a_mostrar_es_persistente():
    intentar = _trozo("function intentarCerrarPlantillas()", '$("plantillas-cerrar")')
    assert (
        'localStorage.getItem(\n      "etlmaster-aviso-cierre-plantillas") === "no-mostrar"'
        in intentar
    )
    # Con la preferencia guardada, el clic fuera cierra directo.
    assert 'if (sinAviso) { $("dialogo-plantillas").close(); return; }' in intentar
    confirmar = _trozo(
        '$("plantillas-confirmar-cierre").addEventListener',
        '$("plantillas-cancelar-cierre")',
    )
    # Solo se guarda si la casilla está marcada al confirmar.
    assert 'if ($("plantillas-no-volver-avisar").checked)' in confirmar
    assert 'localStorage.setItem("etlmaster-aviso-cierre-plantillas", "no-mostrar")' in confirmar
    assert '$("dialogo-plantillas").close();' in confirmar


def test_plantillas_cancelar_aviso_sigue_donde_estaba():
    intentar = _trozo("function intentarCerrarPlantillas()", '$("plantillas-cerrar")')
    # Se guarda el desplazamiento del cuadro antes de avisar y el
    # cuadro de plantillas no se cierra mientras se decide.
    assert 'desplazamiento: $("dialogo-plantillas").scrollTop' in intentar
    assert (
        '$("dialogo-plantillas").close()'
        not in intentar.split("if (sinAviso)")[1].split("return; }")[1]
    )
    cierre_aviso = _trozo(
        '$("dialogo-confirmar-cierre-plantillas").addEventListener("close"',
        "/* Importar:",
    )
    assert (
        '$("dialogo-plantillas").scrollTop = retorno ? retorno.desplazamiento : 0;' in cierre_aviso
    )
    assert "elemento.focus({ preventScroll: true })" in cierre_aviso
    # Clic fuera del aviso = seguir aquí: solo se cierra el aviso.
    clic_aviso = _trozo(
        '$("dialogo-confirmar-cierre-plantillas").addEventListener("click"',
        '$("dialogo-confirmar-cierre-plantillas").addEventListener("close"',
    )
    assert '$("dialogo-confirmar-cierre-plantillas").close();' in clic_aviso
    assert '$("dialogo-plantillas").close()' not in clic_aviso


def test_clic_fuera_solo_cuenta_fuera_de_la_caja():
    ayuda = _trozo("function clicFueraDeDialogo(dialogo, evento)", "function abrirDialogoProyecto")
    assert "if (evento.target !== dialogo) return false;" in ayuda
    assert "getBoundingClientRect()" in ayuda
    assert "evento.clientX < caja.left" in ayuda
    assert "evento.clientY > caja.bottom" in ayuda


# --- Punto 6: info de un nodo ----------------------------------------------


def test_info_clic_fuera_escape_y_cerrar_solo_cierran_la_info():
    clic = _trozo(
        '$("dialogo-ayuda").addEventListener("click"',
        '$("dialogo-ayuda").addEventListener("cancel"',
    )
    assert "clicFueraDeDialogo(" in clic
    assert '$("dialogo-ayuda").close();' in clic
    assert '$("dialogo-nodo").close()' not in clic
    escape = _trozo(
        '$("dialogo-ayuda").addEventListener("cancel"',
        '$("dialogo-ayuda").addEventListener("close"',
    )
    assert "evento.preventDefault();" in escape
    assert '$("dialogo-ayuda").close();' in escape
    assert '$("dialogo-nodo").close()' not in escape
    assert '$("ayuda-cerrar").addEventListener("click", () => $("dialogo-ayuda").close());' in HTML


def test_info_guarda_y_devuelve_donde_estaba_la_persona():
    abrir = _trozo("function abrirAyudaTexto(", '$("ayuda-cerrar")')
    assert "estado.ayudaRetorno = {" in abrir
    assert "elemento: elementoFoco || null" in abrir
    assert "nodo: nodo || null" in abrir
    assert "etapa: estado.etapa" in abrir
    assert "desplazamientoPagina: window.scrollY" in abrir
    assert '$("panel-pasos").scrollTop' in abrir
    assert '$("dialogo-nodo").scrollTop' in abrir
    cerrar = _trozo(
        '$("dialogo-ayuda").addEventListener("close"',
        "/* El cuadro de edición tiene su propio retorno",
    )
    # Foco devuelto sin desplazar, y desplazamientos restaurados.
    assert "retorno.elemento.focus({ preventScroll: true })" in cerrar
    assert "elemento.focus({ preventScroll: true })" in cerrar
    assert '$("dialogo-nodo").scrollTop = retorno.desplazamientoEdicion;' in cerrar
    assert '$("panel-pasos").scrollTop = retorno.desplazamientoPaleta;' in cerrar
    assert "window.scrollTo(0, retorno.desplazamientoPagina);" in cerrar
    # Cerrar la info no cierra el cuadro de edición de detrás.
    assert '$("dialogo-nodo").close()' not in cerrar


def test_info_desde_edicion_paleta_y_etapa_usan_el_mismo_retorno():
    # Desde la tarjeta de edición: el foco vuelve al botón Ayuda.
    assert 'abrirAyudaAccion(estado.accionEditando, $("nodo-ayuda"), null);' in HTML
    # Desde la paleta (ⓘ y clic derecho) y el menú del nodo.
    assert "abrirAyudaAccion(accionDe(boton.dataset.ayudaAccion), boton)" in HTML
    assert "abrirAyudaAccion(accionDe(boton.dataset.accion), boton);" in HTML
    assert "abrirAyudaAccion(accionDeNodo(nodo), null, nodo);" in HTML
    # Desde los ⓘ de cada etapa.
    assert "abrirAyudaTexto(boton.dataset.ayudaTitulo" in HTML


def test_clics_en_un_dialogo_no_cierran_lo_de_detras():
    # La causa de «al cerrar cierra todo»: el clic en Cerrar de la info
    # llegaba al documento y cerraba la paleta de pasos trasera.
    paleta = _trozo(
        'document.addEventListener("click", (evento) => {\n  const panel = $("panel-pasos");',
        'document.addEventListener("keydown", (evento) => {\n  if ((evento.ctrlKey',
    )
    assert 'if (evento.target.closest("dialog")) return;' in paleta
    assert "cerrarPanelPasos(null);" in paleta
    # Los menús de proyecto y fuente, la misma guarda.
    assert HTML.count('if (evento.target.closest("dialog")) return;') == 3


def test_edicion_e_info_no_comparten_manejador_de_cierre():
    # Antes un solo manejador para ambos cuadros mezclaba los retornos.
    assert 'for (const idDialogo of ["dialogo-nodo", "dialogo-ayuda"])' not in HTML
    assert "estado.elementoFocoAlCerrar" not in HTML
    edicion = _trozo(
        '$("dialogo-nodo").addEventListener("close", () => {\n  const nodo = estado.focoAlCerrar;',
        "/* Editor de nodo generado",
    )
    assert "estado.focoAlCerrar = null;" in edicion
    assert '$("dialogo-ayuda").open' in edicion
