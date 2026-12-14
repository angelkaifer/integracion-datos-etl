"""Testeo 5, banco (0.10.64): puntos 10 y 12 y Extra.

10. Recoger paleta y panel: ambas «Recoger» (fuera «Plegar»),
    independientes de verdad y con el contenido recogido, no solo
    la cabecera.
12. Sin pieza de errores en el banco R: no tiene sentido ahí.
Extra. El banco es muy chico: todo el bloque es el lienzo y las
    opciones van arriba como en Trabajo; la pieza nueva nace a la
    vista y la vista sube arrastrando al borde. Lo de debajo del
    banco sobra totalmente.

Y el nombre «Volcar en otra tabla» unificado en todas partes, con
el id interno «mapear» por compatibilidad y el buscador
encontrándolo por «mapear» (alias oculto).
"""

from pathlib import Path

from etlmaster.banco import CATALOGO_PIEZAS
from etlmaster.nodos import accion_por_id, catalogo_menu

RAIZ = Path(__file__).resolve().parent.parent
INTERFAZ = (RAIZ / "src" / "etlmaster" / "interfaz.html").read_text(encoding="utf-8")
README = (RAIZ / "README.md").read_text(encoding="utf-8")


def _segmento(desde: str, hasta: str) -> str:
    return INTERFAZ.split(desde, 1)[1].split(hasta, 1)[0]


def _banco() -> str:
    return _segmento('id="seccion-banco"', 'id="dialogo-pieza-banco"')


# --- Extra: todo el bloque es el lienzo, opciones arriba -------------------


def test_banco_lienzo_completo_sin_columnas_laterales():
    assert ".banco-zona{display:block}" in INTERFAZ
    assert "grid-template-columns:248px" not in INTERFAZ
    assert "368px" not in _segmento(".banco-zona{display:block}", ".mensaje{display:none")
    # Lienzo grande a todo el ancho, también en móvil.
    assert "height:min(720px,78vh)" in INTERFAZ
    assert ".banco-envoltura{height:min(560px,70vh)}" in INTERFAZ
    assert "height:min(560px,68vh)" not in INTERFAZ


def test_opciones_arriba_como_en_trabajo():
    banco = _banco()
    lienzo = banco.index('id="banco-envoltura"')
    for id_opcion in (
        "banco-buscador-piezas",
        "banco-grupos-piezas",
        "banco-ejecutar-todo",
        "banco-nombre-componente",
        "banco-guardar-componente",
        "banco-zoom-menos",
        "banco-zoom-mas",
        "banco-volver-centro",
        "banco-modo-enfoque",
        "banco-ver-lista",
    ):
        assert banco.index(f'id="{id_opcion}"') < lienzo, id_opcion
    # Letra A−/A+ también arriba, antes del lienzo.
    assert banco.index("data-letra-menos") < lienzo
    assert banco.index("data-letra-mas") < lienzo
    # Grupos por familia y buscador que despliegan la paleta.
    assert "function pintarGruposBanco" in INTERFAZ
    assert "data-banco-grupo" in INTERFAZ
    assert '$("banco-buscador-piezas").addEventListener("input"' in INTERFAZ
    # La paleta se despliega superpuesta, sin mover el lienzo, y al
    # entrar está recogida: no hay columna lateral permanente.
    assert ".banco-paleta{position:absolute" in INTERFAZ
    assert 'id="banco-paleta" aria-label="Paleta de piezas" hidden' in banco
    assert 'id="banco-paleta-cuerpo" hidden' in banco


def test_panel_inferior_recogido_que_no_roba_lienzo():
    banco = _banco()
    # El panel vive debajo del lienzo y entra recogido.
    assert banco.index('id="banco-envoltura"') < banco.index('id="banco-panel-titulo"')
    assert 'id="banco-panel-cuerpo" hidden' in banco
    assert 'aria-controls="banco-panel-cuerpo">Desplegar</button>' in banco
    # Elegir pieza o cable lo despliega; el lienzo conserva su altura.
    assert "function seleccionarPiezaBanco(piezaId) {\n  fijarPanelBanco(false);" in INTERFAZ
    assert "height:min(720px,78vh)" in INTERFAZ


# --- Punto 10: recoger independientes, ambas «Recoger» ---------------------


def test_recoger_ambas_independientes_y_de_verdad():
    # Fuera «Plegar» como etiqueta; ambas dicen «Recoger».
    assert ">Plegar</button>" not in INTERFAZ
    assert '"Plegar"' not in INTERFAZ
    banco = _banco()
    assert banco.count(">Recoger</button>") == 1  # paleta desplegada
    assert ">Desplegar</button>" in banco  # panel recogido al entrar
    # Recoger la paleta cierra paleta y cuerpo, sin tocar el panel.
    paleta = _segmento("function recogerPaletaBanco", "function pintarPiezasBanco")
    assert '$("banco-paleta").hidden = recoger' in paleta
    assert '$("banco-paleta-cuerpo").hidden = recoger' in paleta
    assert "banco-panel" not in paleta
    assert 'textContent = "Recoger"' in paleta
    # Recoger el panel oculta su cuerpo, sin tocar la paleta.
    panel = _segmento("function fijarPanelBanco", '$("banco-plegar-panel").addEventListener')
    assert '$("banco-panel-cuerpo").hidden = recogido' in panel
    assert "banco-paleta" not in panel
    assert 'recogido ? "Desplegar" : "Recoger"' in panel
    # Sin clases de rejilla que muevan la otra zona.
    assert "paleta-recogida" not in INTERFAZ
    assert "panel-plegado" not in INTERFAZ


# --- Extra: pieza nueva siempre visible y auto-pan -------------------------


def test_pieza_nueva_visible_y_vista_que_sube_arrastrando():
    # Nace debajo de la elegida si el hueco está libre y se encuadra.
    assert "function posicionNuevaPiezaBanco()" in INTERFAZ
    assert "rect.y + rect.alto + 36" in INTERFAZ
    assert "function encuadrarPiezaBanco(pieza)" in INTERFAZ
    anadir = _segmento("async function anadirPiezaBanco", "function puertoCompatibleBanco")
    assert "encuadrarPiezaBanco(guardada)" in anadir
    # Insertar un conjunto también encuadra su primera pieza nueva.
    assert "if (nueva) encuadrarPiezaBanco(nueva);" in INTERFAZ
    # Auto-pan al arrastrar pieza y al conectar, como en Trabajo.
    arrastre = _segmento("function empezarArrastrePiezaBanco", "function empezarConexionBanco")
    assert (
        'crearAutoPan(\n    (punto) => { ultimo = punto; aplicar(); }, "banco-envoltura")'
        in arrastre
    )
    conexion = _segmento("function empezarConexionBanco", "async function inspeccionarBanco")
    assert 'crearAutoPan(() => {}, "banco-envoltura")' in conexion
    # Arrastrar en el vacío mueve la vista; Volver al centro encuadra.
    assert "function volverAlCentroBanco()" in INTERFAZ
    assert "Vista centrada en tus piezas." in INTERFAZ
    # Intactos: cables centro-lado, clic derecho/Mayús+F10, primer
    # clic selecciona y segundo abre, lista alternativa.
    assert "geometriaConexion(" in INTERFAZ
    assert 'evento.shiftKey && evento.key === "F10"' in INTERFAZ
    assert "if (estado.bancoSeleccionada === piezaId) abrirEditorPiezaBanco(piezaId);" in INTERFAZ
    assert 'id="lista-pasos-banco"' in INTERFAZ


# --- Extra: debajo del banco no queda nada ---------------------------------


def test_sin_secciones_debajo_del_banco_en_salida():
    for id_retirado in (
        "detalle-salida",
        "seccion-informes-salida",
        "resumen-informes-salida",
        "ir-a-informes-desde-salida",
        "ir-a-programar-desde-salida",
        "ir-banco-desde-detalle",
        "banco-ejecutar-ayuda",
    ):
        assert f'id="{id_retirado}"' not in INTERFAZ, id_retirado
    for texto in (
        "Calcular sobre esta salida",
        "informes resumidos",
        "cargarResumenInformesSalida",
        "lista-informes-salida",
    ):
        assert texto not in INTERFAZ, texto
    # Lo que Angel usa, en su sitio y sin duplicar: enviar en la
    # pieza/panel, Informes en su pestaña 5 y Programar en la 6.
    assert "Enviar a dashboard" in _banco()
    assert 'id="etapa-informes"' in INTERFAZ
    assert 'id="etapa-programar"' in INTERFAZ
    # La explicación larga vive en el ⓘ del banco, no bajo el lienzo.
    assert "la vista se encuadra en ella" in _banco()
    assert "«Ejecutar todo» (recalcula todas las piezas" in _banco()


def test_sin_pieza_de_errores_en_el_banco_r():
    # Punto 12: en el banco R no hay pieza de errores, y está bien.
    ids = [pieza["id"] for pieza in CATALOGO_PIEZAS]
    titulos = [pieza["titulo"].lower() for pieza in CATALOGO_PIEZAS]
    assert not any("error" in id_pieza for id_pieza in ids)
    assert not any("error" in titulo for titulo in titulos)


# --- Nombre unificado «Volcar en otra tabla» -------------------------------


def test_volcar_en_otra_tabla_nombre_unificado_y_alias_mapear():
    accion = accion_por_id("mapear")  # id interno por compatibilidad
    assert accion["nombre"] == "Volcar en otra tabla"
    # El buscador sigue encontrándolo por «mapear» (alias oculto).
    assert "mapear" in accion["sinonimos"]
    assert "volcar en otra tabla" in accion["sinonimos"]
    # Ningún otro nombre visible en el catálogo.
    nombres = [a["nombre"] for g in catalogo_menu() for a in g["acciones"]]
    assert "Volcar en otra tabla" in nombres
    assert "Añadir filas a otra tabla" not in nombres
    assert "Mapear tabla" not in nombres
    assert not any("mapear" in nombre.lower() for nombre in nombres)
    # Descripción, ejemplo y ayudas del paso sin nombres viejos.
    textos = [accion["descripcion"], accion["ejemplo"]]
    textos += [p.get("ayuda", "") for p in accion["parametros"]]
    for texto in textos:
        assert "Añadir filas a otra tabla" not in texto
        assert "Mapear tabla" not in texto
    # Interfaz, README, plantillas y asistencia sin nombre viejo visible.
    for nombre, contenido in (
        ("interfaz", INTERFAZ),
        ("README", README),
        (
            "plantillas",
            (RAIZ / "src" / "etlmaster" / "plantillas.py").read_text(encoding="utf-8"),
        ),
        (
            "asistencia",
            (RAIZ / "src" / "etlmaster" / "asistencia.py").read_text(encoding="utf-8"),
        ),
    ):
        assert "Añadir filas a otra tabla" not in contenido, nombre
        assert "Mapear tabla" not in contenido, nombre
        assert "Mapear a otra tabla" not in contenido, nombre
    assert "«Volcar en otra tabla»" in README
    # La entrada nueva del CHANGELOG tampoco presenta nombre viejo.
    changelog = (RAIZ / "CHANGELOG.md").read_text(encoding="utf-8")
    entrada = changelog.split("## [0.10.64]", 1)[1].split("## [0.10.63]", 1)[0]
    assert "«Volcar en otra tabla» en todas partes" in entrada
    assert "Añadir filas a otra tabla" not in entrada
    assert "Mapear tabla" not in entrada


def test_version_01064():
    assert 'version = "0.10.78"' in (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert '__version__ = "0.10.78"' in (RAIZ / "src" / "etlmaster" / "__init__.py").read_text(
        encoding="utf-8"
    )
    assert "## Estado (0.10.78)" in README
    assert "## [0.10.64]" in (RAIZ / "CHANGELOG.md").read_text(encoding="utf-8")
