"""Sin redirecciones entre pestañas y modal de plantillas (0.10.33).

Correcciones de Angel probando en su PC: importar el ejemplo mandaba
a otra etapa, conectar a Salida llevaba a Salida y, al elegir una
plantilla, el cuadro quedaba superpuesto durante tres pestañas. La
regla queda fijada: la persona se queda donde está, con un botón
opcional «Ir a…» si ayuda; solo navegan los botones que lo dicen, el
arranque que restaura la etapa guardada y la guarda sin proyecto.
"""

import re
from pathlib import Path

DASHBOARD_JS = (
    Path(__file__).resolve().parent.parent
    / "src" / "etlmaster" / "activos" / "dashboard.js"
).read_text(encoding="utf-8")
HTML = (Path(__file__).resolve().parent.parent / "src" / "etlmaster" / "interfaz.html").read_text(
    encoding="utf-8"
)


def _trozo(inicio: str, fin: str) -> str:
    """Recorta el código entre dos marcas literales de la interfaz."""
    desde = HTML.index(inicio)
    return HTML[desde : HTML.index(fin, desde)]


def test_abrir_proyecto_activa_sin_cambiar_de_etapa():
    abrir = _trozo("async function abrirProyecto(id)", "async function refrescarProyecto()")
    assert "mostrarEtapa(" not in abrir
    assert "await refrescarEtapaActual();" in abrir
    # El selector superior tampoco mueve (aviso «sigues en» retirado en 0.10.59).
    selector = _trozo('$("selector-proyecto").addEventListener', '$("formulario-proyecto")')
    assert "mostrarEtapa(" not in selector
    assert "Sigues en " not in selector


def test_crear_y_ejemplo_se_quedan_en_proyectos_con_ir_opcional():
    ejemplo = _trozo('document.querySelectorAll("[data-ejemplo-camino]")',
                     "/* Soltar un archivo en la entrada")
    assert "mostrarEtapa(" not in ejemplo
    assert "conEjemplo" in ejemplo or "true" in ejemplo

    crear = _trozo('$("formulario-proyecto").addEventListener', "async function abrirProyecto(id)")
    assert "mostrarEtapa(" not in crear
    assert "ensenarProyectoEnLista(proyecto.id);" in crear
    assert 'mensajeConIrA("mensaje-proyecto"' in crear
    assert '"llegada");' in crear


def test_plantilla_cierra_el_modal_al_elegir_y_se_queda_en_proyectos():
    crear = _trozo(
        "async function crearProyectoDesdePlantilla(plantillaId, boton, "
        "varianteId, ajusteColumnas, conEjemplo, respuestas, desdePreguntas)",
        "let plantillasDialogoToken",
    )
    # Sin preguntas, el modal se cierra antes de pedir la creación:
    # no puede quedar superpuesto mientras se crea ni al cambiar de
    # pestaña después. Desde el asistente de preguntas se cierra
    # solo cuando el proyecto ya existe: si una respuesta falla, el
    # diálogo y lo escrito se quedan para corregirlo (QA S1).
    assert (
        crear.index("if (desdePreguntas) {")
        < crear.index('$("dialogo-plantillas").close();')
        < crear.index('apiJson("/api/proyectos/desde-plantilla"')
    )
    assert crear.index('apiJson("/api/proyectos/desde-plantilla"') < crear.index(
        'if (desdePreguntas && $("dialogo-plantillas").open)'
    )
    assert "mostrarEtapa(" not in crear
    assert "ensenarProyectoEnLista(proyecto.id);" in crear
    assert 'mensajeConIrA("mensaje-proyecto"' in crear
    # La guía de tres pasos se ve en Proyectos, no solo en Llegada.
    assert 'id="guia-plantilla-proyectos"' in HTML
    assert "pintarGuiaPlantilla();" in crear


def test_ningun_dialogo_sobrevive_a_un_cambio_de_etapa():
    mostrar = _trozo("function mostrarEtapa(etapa)", "const MENSAJE_DE_ETAPA")
    assert 'document.querySelectorAll("dialog[open]")' in mostrar
    assert "dialogo.close()" in mostrar


def test_conectar_a_salida_y_corregir_desde_fuente_no_mueven():
    conectar = _trozo("async function conectar(origen, destino, salida)", "/* Menú contextual")
    assert "mostrarEtapa(" not in conectar
    assert 'mensajeConIrA("mensaje-lienzo"' in conectar
    assert '"salida");' in conectar

    corregir = _trozo("async function corregirDesdeFuente(boton)", "function cerrarMenusFuente()")
    assert "mostrarEtapa(" not in corregir
    assert "sinAbrirPanel: true" in corregir
    assert 'mensajeConIrA("mensaje-subida"' in corregir
    assert '"trabajo");' in corregir


def test_aviso_de_apartadas_y_deshacer_no_mueven():
    deshacer = _trozo("async function deshacerAvisoNoEncajan()", "function omitirAvisoNoEncajan()")
    assert "mostrarEtapa(" not in deshacer
    assert "await refrescarEtapaActual();" in deshacer
    assert 'mensajeConIrA(mensajeId, texto, "trabajo")' in deshacer
    # El aviso ya no promete volver a Trabajo.
    assert "«Deshacer» quita esa conexión." in HTML
    assert "vuelve a Trabajo" not in HTML


def test_solo_navegan_los_botones_que_lo_dicen_y_el_arranque():
    llamadas = [
        linea.strip()
        for linea in HTML.splitlines()
        if "mostrarEtapa(" in linea and "function mostrarEtapa" not in linea
    ]
    # Auditoría completa 1-5: flechas laterales entre etapas (0.10.36,
    # navegación pedida por la persona), botón «Ir a…», navegación de
    # etapas, contador de avisos, «Enviar a exportar», «Corregir en
    # Trabajo» y arranque (restaurar etapa guardada / sin proyecto /
    # error).
    assert llamadas == [
        "mostrarEtapa(destino);",
        "() => mostrarEtapa(etapaDestino));",
        'boton.addEventListener("click", () => mostrarEtapa(boton.dataset.etapa));',
        'if (estado.proyectoId) mostrarEtapa("llegada");',
        # «Repetir con archivo nuevo» (0.10.45): botón que dice la
        # acción; al pulsarlo abre el proyecto en Llegada a recargar.
        'mostrarEtapa("llegada");',
        # «Ir a 3 · Trabajo» del progreso de Llegada (0.10.46): botón
        # opcional; cargar no redirige.
        '() => mostrarEtapa("trabajo"));',
        'mostrarEtapa("salida");',
        # «Repetir con archivo nuevo» del cierre al exportar (0.10.48):
        # botón explícito, exportar no redirige. «Instalación
        # automática de R» ya no se limita a llevar a Ajustes
        # (0.10.90): arranca la instalación desde el propio aviso.
        '$("exito-repetir").addEventListener("click", () => mostrarEtapa("llegada"));',
        # «Ir a Informes» del aviso «Enviado al dashboard» (0.10.43):
        # botón opcional, enviar no redirige.
        '"Ir a Dashboard", () => mostrarEtapa("informes"));',
        # 0.10.64: fuera los botones «Ir a Informes»/«Ir a Programar»
        # bajo el banco en Salida; cada cosa en su pestaña.
        # «Repetir con el archivo de {mes siguiente}» del cierre de
        # Informes (0.10.49): botón explícito que va a Llegada a
        # recargar; «Guardar y cerrar» no mueve de pestaña.
        'mostrarEtapa("llegada");',
        # F1: «Ver la pieza en el banco» y «Corregir en Trabajo» de la
        # pieza viven en activos/dashboard.js, botones explícitos.
        # «Construir en el banco» de Informes (0.10.54): botón
        # explícito a Salida; nada navega solo.
        'mostrarEtapa("salida");',
        # R manual (0.11.42): enlace oficial + Comprobar R, sin llevar a Ajustes.
        'mostrarEtapa(["llegada", "trabajo", "salida", "informes", "programar",',
        'mostrarEtapa("proyectos");',
        'mostrarEtapa("proyectos");',
    ]
    # Esos dos botones explícitos dicen a dónde van.
    assert ">Enviar a exportar</button>" in HTML
    assert "Corregir en Trabajo" in DASHBOARD_JS
    assert "Ver la pieza en el banco" in DASHBOARD_JS
    assert re.search(r'"Ir a " \+ NOMBRES_ETAPA\[etapaDestino\]', HTML)
