"""Corrección Grupo 6 F3 Accesibilidad tras primera QA 0.11.129.

QA ciega: 16 = 10 cumple + 6 parcial + 0 defecto. Parciales:
1 foco a BODY tras «Ver» del mapa; 4 Ctrl+D/Supr sobre la
elegida y no la enfocada, Supr sin anuncio; 5 foco a BODY tras
Ctrl+S, Ctrl+Z y Mayús+Tab en Ayuda; 8 cerrar el detalle no se
anuncia y quitar el chip anuncia «todo» con el periodo puesto;
12 Mayús+F10 prometido en el banco General sin menú en el
Dashboard; 16 regresión de foco de lo anterior. Solo G6, sin
elemento visual nuevo. Desarrollo no declara 0/0/0: cierre solo
con re-QA acotada de parciales + vecinos y QA entera en 0/0/0.
"""

from pathlib import Path

from etlmaster import __version__

RAIZ = Path(__file__).resolve().parents[1]
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(
    encoding="utf-8")
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(
    encoding="utf-8")


def _trozo(inicio, fin, texto=JS):
    return texto.split(inicio, 1)[1].split(fin, 1)[0]


def test_foco_tras_ver_mapa_y_repintar_no_cae_a_body():
    # Parciales 1/5/16: sin equivalente exacto, «Ver» deja el
    # foco en la miga del nivel bajado y la tarjeta enfocada se
    # recupera tras repintar el lienzo (Ctrl+S/Ctrl+Z).
    restaurar = _trozo("function restaurarFoco",
                       "function enlazarActivacion")
    assert "capturado.datos.geoVer" in restaurar
    assert '[data-geo-nivel="provincia"]' in restaurar
    assert "Object.values(capturado.datos)" in restaurar
    assert "tabIndex >= 0" in restaurar
    # El respaldo va tras el casado exacto: el foco exacto de
    # barra/recálculo no se mueve a la tarjeta.
    assert restaurar.index("esRango") < restaurar.index("geoVer")
    # Bajar y subir de nivel en el mapa se anuncia en llano.
    profundizar = _trozo("function profundizarGeo",
                         "function nombreCortoGeo")
    assert "provincias de " in profundizar
    assert "anunciar(anuncioNivel)" in profundizar
    assert "comunidades de España" in JS
    # Entrar en edición desde el menú tampoco deja BODY.
    assert "ariaLabel" in restaurar
    deshacer = _trozo("function deshacer", "function claveGuardado")
    assert "esVisibleParaFoco" in deshacer
    entrar = _trozo("function entrarEdicion",
                    "function confirmarDashboard")
    assert "esVisibleParaFoco" in entrar
    assert "primera.focus" in entrar


def test_ctrl_d_y_supr_sobre_la_enfocada_y_supr_anuncia():
    # Parcial 4: el atajo resuelve la pieza desde el foco y solo
    # sin foco en ninguna pieza cae a la elegida; Supr anuncia
    # igual que el botón «Quitar» y la bloqueada también.
    ayudante = _trozo("function piezaDelAtajo",
                      "function duplicarPieza")
    assert 'closest("[data-pieza]")' in ayudante
    assert "return PD.seleccionada" in ayudante
    atajos = JS.split('evento.key === "Delete"', 1)[1][:2600]
    assert "piezaDelAtajo()" in atajos
    assert "» quitada. Puedes deshacerlo" in atajos
    assert "anunciar(textoBloqueada)" in atajos
    assert "PD.seleccionada" not in atajos.split(
        "piezaDelAtajo()", 1)[0]
    # Ayuda dice lo que el atajo hace ahora.
    assert "Duplicar la pieza enfocada (editando)" in HTML
    assert "Quitar la pieza enfocada (editando)" in HTML
    assert "duplicar la pieza elegida" not in HTML


def test_ayuda_mayus_tab_no_pasa_por_body():
    # Parcial 5: Tab circula dentro de dialogo-ayuda, con solo
    # «Cerrar» y también con las acciones de R visibles.
    trampa = _trozo('$("dialogo-ayuda").addEventListener("keydown"',
                    '$("dialogo-ayuda").addEventListener("close"',
                    HTML)
    assert 'evento.key !== "Tab"' in trampa
    assert "evento.shiftKey" in trampa
    assert "ultimo.focus" in trampa and "primero.focus" in trampa
    assert "offsetParent" in trampa


def test_anuncios_cerrar_detalle_y_quitar_cruce_veraces():
    # Parcial 8: cerrar el detalle anuncia (Escape, «Cerrar» y
    # clic fuera pasan por el mismo close) y quitar el cruce
    # dice lo que sigue puesto; «todo» solo sin nada puesto.
    cierre = _trozo('dialogo.addEventListener("close"',
                    "/* Clic fuera cierra")
    assert "Detalle cerrado" in cierre
    assert "PD.detalleAlcance" in cierre
    assert "PD.detalleAlcance = alcance" in JS
    motivo = _trozo("function motivoQuitarCruce",
                    "function ponerCruce")
    assert "Sigue puesto: " in motivo
    assert '"Filtro quitado: todo el dashboard"' in motivo
    assert 'datos.tipo_filtro === "periodo"' in motivo
    # Los dos sitios que quitaban el cruce usan el ayudante; el
    # literal solo queda dentro de él y en «Quitar filtros».
    assert JS.count("motivoQuitarCruce()") == 3  # definición + 2 usos
    assert JS.count('"Filtro quitado: todo el dashboard"') == 1


def test_mayus_f10_fuera_de_general_y_en_su_banco():
    # Parcial 12: sin menú de pieza en el Dashboard no se
    # promete en General; vive en Trabajo (nodo) y en el banco
    # de construcción (pieza), donde el menú existe.
    general = _trozo("<h3>General</h3>",
                     "<h3>Banco de Trabajo", HTML)
    assert "F10" not in general
    trabajo = _trozo("<h3>Banco de Trabajo",
                     "<h3>Banco de construcción", HTML)
    assert "Menú del nodo enfocado" in trabajo
    banco = _trozo("<h3>Banco de construcción",
                   "<h3>Dashboard</h3>", HTML)
    assert "Menú de la pieza" in banco
    dashboard = _trozo("<h3>Dashboard</h3>", "</details>", HTML)
    assert "F10" not in dashboard


def test_version_01130():
    assert __version__ == "0.11.130"
    assert "dashboard.js?v=0.11.130" in HTML
