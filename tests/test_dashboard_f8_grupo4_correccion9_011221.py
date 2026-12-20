"""Corrección 9 F8 Grupo 4 tras re-QA ciega entera 0.11.221
(18 cumple / 2 parcial (3, 15) / 0 defecto; NVDA/Windows aparte).

Fija Escape explícito en todo el inventario de diálogos y
flotantes (una capa por Escape, igual que Cancelar, retorno
exacto sin BODY), los retornos menores del chip de cruce y de
la miga del mapa, la ayuda de atajos verdadera y la declaración
sin afirmar Escape cerrado hasta la re-QA ciega posterior. El
recorrido en app real va en el informe de corrección 9 (sin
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


def test_version_011221_en_todas_partes():
    assert __version__ == "0.11.263"
    assert "dashboard.js?v=0.11.263" in HTML
    assert 'version = "0.11.263"' in PYPROJECT


def test_escape_central_modal_una_capa_p3_p15():
    # Un solo manejador Escape en captura: manda el modal de
    # encima, se le despacha su cancel (la vía de Cancelar de
    # cada diálogo) y solo cierra si nadie lo impide; el keydown
    # no sigue a las capas de debajo.
    central = HTML.split("Escape explícito en todo el inventario",
                         1)[1]
    central = central.split("const numeroLegible", 1)[0]
    assert 'document.addEventListener("keydown"' in central
    assert "true);" in central  # captura
    assert 'querySelectorAll("dialog:modal")' in central
    assert "contains(document.activeElement)" in central
    assert 'new Event("cancel", { cancelable: true })' in central
    assert "dispatchEvent" in central
    assert "evento.preventDefault();" in central
    assert "evento.stopPropagation();" in central
    # Sin modal no toca nada: mandan las cadenas de flotantes.
    assert "if (!modales.length) return;" in central


def test_escape_plantillas_cierra_como_cerrar_p3():
    # Plantillas de Proyectos: Escape cierra directo como su
    # botón Cerrar; el clic fuera conserva la confirmación.
    cancel = HTML.split(
        '$("dialogo-plantillas").addEventListener("cancel"', 1)[1]
    cancel = cancel.split("});", 1)[0]
    assert '$("dialogo-plantillas").close();' in cancel
    assert "intentarCerrarPlantillas" not in cancel
    clic = HTML.split(
        '$("dialogo-plantillas").addEventListener("click"', 1)[1]
    clic = clic.split("});", 1)[0]
    assert "intentarCerrarPlantillas();" in clic


def test_escape_actualizar_ahora_igual_que_cancelar_p3():
    # Actualizar ahora: Escape limpia contraseñas, anuncia y
    # devuelve el foco, igual que su botón Cancelar.
    enlazar = JS.split("function enlazar() {", 1)[1]
    assert '$("dialogo-actualizar-ahora").addEventListener("cancel"' \
        in enlazar
    trozo = enlazar.split(
        '$("dialogo-actualizar-ahora").addEventListener("cancel"',
        1)[1].split("});", 1)[0]
    assert "evento.preventDefault();" in trozo
    assert "cerrarDialogoActualizar();" in trozo
    assert "Actualización cancelada" in trozo


def test_escape_comparar_y_guia_en_cadena_dashboard_p3():
    cadena = JS.split("const dialogoAbierto = document.querySelector(", 1)[1]
    # Comparar entra en la cadena común, no solo con el foco
    # dentro de su ventana.
    assert "PD.compararAbierta" in cadena
    assert "PD.cerrarComparar" in cadena
    # La guía expandida se minimiza con Escape (no se salta),
    # solo si ninguna capa superior lo consumió antes.
    # F8 G5 correccion 2: Escape minimiza por minimizarGuia(),
    # que ademas recuerda por proyecto (antes solo ponia la
    # pastilla en memoria y la guia reaparecia).
    assert "minimizarGuia();" in cadena
    assert cadena.index("PD.menuAbiertoId") < \
        cadena.index("minimizarGuia();")
    # Con un modal encima, Escape es del modal y no cierra el
    # editor ni la página de debajo.
    assert 'document.querySelector("dialog:modal")' in cadena


def test_chip_cruce_vuelve_al_control_que_cruzo_p3():
    # Al poner el cruce se guarda quién lo puso (sin persistir).
    poner = JS.split("function ponerCruce(", 1)[1]
    poner = poner.split("function filtrosQueRecortanDetalle", 1)[0]
    assert "PD.cruceOrigen" in poner
    assert "aria-label" in poner
    # Al quitar desde el chip, el foco vuelve a ese control
    # equivalente visible, no al primer filtro (Periodo).
    quitar = JS.split("const quitarCruceAccion", 1)[1]
    quitar = quitar.split("enlazarActivacion(quitarCruce", 1)[0]
    assert "destinoChipCruce" in quitar
    assert "enfocarVisible" in quitar


def test_mapa_municipios_foco_en_miga_actual_p3():
    # La provincia actual es miga enfocable (tabindex -1) y al
    # bajar a municipios el foco va a ella, no a Andalucía.
    geo = JS.split("function geoHtml(", 1)[1]
    geo = geo.split("function ", 1)[0]
    assert 'data-geo-actual="1"' in geo
    assert 'tabindex="-1"' in geo
    restaurar = JS.split("function restaurarFoco", 1)[1]
    restaurar = restaurar.split("function enlazarActivacion", 1)[0]
    assert "[data-geo-actual]" in restaurar
    assert restaurar.index("[data-geo-actual]") < \
        restaurar.index('[data-geo-nivel="provincia"]')


def test_ayuda_atajos_verdadera_p15():
    atajos = HTML.split('id="atajos-teclado"', 1)[1]
    atajos = atajos.split("</details>", 1)[0]
    assert "capa superior" in atajos
    assert "de uno en uno" in atajos
    assert "igual que Cancelar" in " ".join(atajos.split())
    # Excepciones verdaderas declaradas.
    assert "generando" in atajos
    assert "sin guardar" in atajos
    assert "minimiza" in atajos
    # La fila vieja que prometía sin cumplir ya no está.
    assert "Salir de pantalla completa o cerrar menús y la guía" \
        not in atajos


def test_declaracion_verdadera_sin_afirmar_escape_cerrado_p20():
    declaracion = HTML.split('id="declaracion-accesibilidad"', 1)[1]
    declaracion = declaracion.split("</details>", 1)[0]
    assert "Declaración de la versión 0.11.227" in declaracion
    assert "Escape" in declaracion
    assert "no se afirma" in declaracion
    assert "revisión ciega entera posterior" in declaracion
    assert "NVDA" in declaracion
    assert "Carmen" in declaracion
    assert "no se firma el AA completo" in " ".join(declaracion.split())
