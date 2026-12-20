"""Corrección 10 F8 Grupo 4 tras re-QA ciega entera 0.11.221
(17 cumple / 3 parcial (2, 3, 20) / 0 defecto; NVDA aparte).

Los tres parciales son el mismo hecho: al pulsar «Exportar HTML»
el foco caía a BODY durante «Generando…» (el botón enfocado se
deshabilitaba), Escape cancelaba y el foco seguía en BODY, y la
declaración no listaba el hueco. Fija el foco visible en
«Cancelar la exportación» antes de deshabilitar, error con foco
al error, guarda anti-BODY, vecinos con aria-disabled sin caída
a BODY, Escape de comparar foto por capas y declaración sin
afirmar el foco de exportar cerrado hasta la re-QA posterior.
El recorrido en app real va en el informe de corrección 10 (sin
declarar 0/0/0).
"""
from pathlib import Path

from etlmaster import __version__

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(
    encoding="utf-8")
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(
    encoding="utf-8")
PYPROJECT = (RAIZ / "pyproject.toml").read_text(encoding="utf-8")


def test_version_011222_en_todas_partes():
    assert __version__ == "0.11.263"
    assert "dashboard.js?v=0.11.263" in HTML
    assert 'version = "0.11.263"' in PYPROJECT


def test_exportar_generando_foco_en_cancelar_p2_p3():
    # El foco va visible a «Cancelar la exportación» ANTES de
    # deshabilitar inputs/confirmar: deshabilitar el botón
    # enfocado echaba el foco a BODY durante «Generando…».
    generar = JS.split("async function exportarDocumentoPanel()",
                       1)[1]
    generar = generar.split("function enlazarExportarPanel()",
                            1)[0]
    foco = generar.index('enfocarVisible($("exportar-cancelar"))')
    deshabilita = generar.index("nodo.disabled = true")
    assert foco < deshabilita
    assert '"Cancelar la exportación"' in generar


def test_exportar_error_foco_al_error_y_guarda_anti_body_p2_p3():
    generar = JS.split("async function exportarDocumentoPanel()",
                       1)[1]
    generar = generar.split("function enlazarExportarPanel()",
                            1)[0]
    # Error de generación: foco al error, patrón p.13, y en
    # llano desde la corrección 11 (sin texto técnico crudo).
    assert "errorExportar(textoError, true)" in generar
    assert "detalleErrorLlano(error)" in generar
    # Guarda en el finally: diálogo abierto y foco en BODY por
    # cualquier vía vuelve visible a «Cancelar», nunca BODY.
    finally_ = generar.split("} finally {", 1)[1]
    assert "dialogo.open" in finally_
    assert "document.body" in finally_
    assert 'enfocarVisible($("exportar-cancelar"))' in finally_


def test_vecinos_aria_disabled_sin_caida_a_body_p2_p3():
    # Mismo defecto en vecinos: aria-disabled (patrón «Actualizar
    # ahora») y no disabled, con el foco visible en el botón.
    banco = JS.split('querySelector(\n      "[data-productor-actualizar]")',
                     1)[1].split("$(\"modificar-pieza-titulo\")", 1)[0]
    assert 'setAttribute("aria-disabled", "true")' in banco
    assert "botonActualizar.disabled = true" not in banco

    foto = JS.split('zona.querySelector("[data-guardar-foto-hoy]")',
                    1)[1].split('zona.querySelectorAll("[data-comparar-foto]")',
                                1)[0]
    assert 'setAttribute("aria-disabled", "true")' in foto
    assert "guardar.disabled = true" not in foto

    cadencia = JS.split('cuerpo.querySelectorAll("[data-cadencia-guardar]")',
                        1)[1].split("function abrirDetalleFuentes", 1)[0]
    assert 'setAttribute("aria-disabled", "true")' in cadencia
    assert "boton.disabled = true" not in cadencia
    # En error el foco vuelve al botón, no queda en BODY.
    assert "boton.focus({ preventScroll: true })" in cadencia

    aviso = JS.split("async function guardarEditorAviso()", 1)[1]
    aviso = aviso.split("function htmlNoAlertableAviso", 1)[0]
    assert 'setAttribute("aria-disabled", "true")' in aviso
    assert "boton.disabled = true" not in aviso
    assert "boton.disabled = false" not in aviso

    ejecutar = JS.split("function pintarBotonEjecutar()", 1)[1]
    ejecutar = ejecutar.split("function pintarTodo()", 1)[0]
    assert "aria-disabled" in ejecutar
    assert "boton.disabled" not in ejecutar
    # Si se oculta estando enfocado, el foco va a «Exportar».
    assert '$("dashboard-exportar")' in ejecutar


def test_escape_comparar_foto_solo_capa_superior_p3():
    # Comparación abierta dentro de procedencia: Escape sale solo
    # de la comparación (como su botón) y la procedencia sigue;
    # el siguiente Escape ya cierra la procedencia.
    cadena = JS.split("const dialogoAbierto = document.querySelector(",
                      1)[1]
    assert "salirComparacionFoto" in cadena
    assert cadena.index("salirComparacionFoto") < \
        cadena.index("cerrarProcedencia();")
    salir = JS.split("function salirComparacionFoto(", 1)[1]
    salir = salir.split("function ", 1)[0]
    assert "comparacionFotoAbierta = null" in salir
    assert "data-comparar-foto" in salir
    assert "enfocarVisible" in salir


def test_declaracion_verdadera_sin_afirmar_foco_exportar_p20():
    declaracion = HTML.split('id="declaracion-accesibilidad"', 1)[1]
    declaracion = declaracion.split("</details>", 1)[0]
    llano = " ".join(declaracion.split())
    assert "Declaración de la versión 0.11.227" in declaracion
    assert "Cancelar la exportación" in llano
    assert "2.4.7" in declaracion
    assert "no se afirma" in llano
    assert "revisión ciega entera posterior" in llano
    assert "NVDA" in declaracion
    assert "Carmen" in declaracion
    assert "no se firma el AA completo" in llano
