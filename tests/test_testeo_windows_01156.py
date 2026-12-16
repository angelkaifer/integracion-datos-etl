"""Testeo de Angel en Windows sobre la 0.11.56 (corregido en 0.11.59).

Extra y puntos 2-7; el punto 1 (aviso de ejecutar y disponibles
tras ejecutar) era correcto y no se toca.
"""

from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
INTERFAZ = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
DASHBOARD_JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(
    encoding="utf-8"
)


def test_extra_botones_parejos_caminos_y_proyecto_activo():
    # Tres caminos: principal y ejemplo al mismo nivel visual.
    caminos = INTERFAZ.split('class="caminos"')[1].split("zona-soltar-entrada")[0]
    assert caminos.count('class="boton parejo"') == 6
    assert 'data-camino="gen-juntar-dos-archivos"' in INTERFAZ
    assert ".boton.parejo{" in INTERFAZ
    # Proyecto activo: Abrir y Repetir parejos; el resto, como antes.
    assert 'const clasePareja = esActivo ? "boton parejo" : null;' in INTERFAZ
    assert '(clasePareja || "boton")' in INTERFAZ
    assert '(clasePareja || "boton secundario")' in INTERFAZ


def test_punto2_guia_superpuesta_tipica():
    assert 'id="dashboard-guia-fondo"' in INTERFAZ
    assert ".dashboard-guia{position:fixed" in INTERFAZ
    assert ".guia-destacada{" in INTERFAZ
    for texto in (
        "Primera visita · Paso ",
        "data-guia-anterior",
        "data-guia-siguiente",
        "Saltar la visita",
        "destacarGuia(paso[2])",
    ):
        assert texto in DASHBOARD_JS, texto
    # La guía ya no vive en el flujo empujando el lienzo.
    assert ".dashboard-guia{position:static" not in INTERFAZ


def test_punto3_edicion_cifras_y_vista_visibles():
    # Barra de edición visible con vista, zoom y guardar.
    for texto in (
        'id="dashboard-barra-edicion"',
        'id="dashboard-modo"',
        'id="dashboard-guardar-salir"',
        'id="dashboard-restaurar-version"',
        "Mueve y redimensiona arrastrando; cambia las cifras",
    ):
        assert texto in INTERFAZ, texto
    # Cifras editables: indicador, gráfico, tabla y arranque.
    for texto in (
        "modificar-valor",
        "data-modificar-punto",
        "data-modificar-celda",
        "modificar-medida",
        "modificar-columna",
        "Cifra recalculada desde tu salida",
    ):
        assert texto in DASHBOARD_JS, texto


def test_punto4_propuestas_visibles_sin_abrir_menus():
    assert 'id="dashboard-propuestas-boton"' in INTERFAZ
    assert 'id="dashboard-propuestas-edicion"' in INTERFAZ
    assert "pintarBotonPropuestas(propuestas.length)" in DASHBOARD_JS
    assert "✦ Propuestas según tus datos (" in DASHBOARD_JS


def test_punto5_sesion_edicion_sin_autosave_y_duplicar_visible():
    # Sin guardado automático en la sesión; deshacer solo en ella.
    assert "Sin guardado automático en la sesión" in DASHBOARD_JS
    assert "if (!PD.editando) return;" in DASHBOARD_JS  # fotoParaDeshacer
    assert "Deshacer solo vale dentro de una sesión de edición" in DASHBOARD_JS
    # Al guardar se cierra el deshacer; restaurar versión pasada.
    assert "function cerrarDeshacerSesion()" in DASHBOARD_JS
    assert "Restaurar una versión pasada" in INTERFAZ
    assert "Versión pasada restaurada y guardada" in DASHBOARD_JS
    # Salir de editar guarda y no deja la sesión abierta.
    assert "async function salirEdicion(guardar)" in DASHBOARD_JS
    assert "Sesión de edición cerrada" in DASHBOARD_JS
    # Duplicar: copia debajo, resaltada, seleccionada y con aviso.
    assert "function huecoDebajoDe(original)" in DASHBOARD_JS
    assert "Copia creada debajo de «" in DASHBOARD_JS
    assert "pieza-recien-duplicada" in DASHBOARD_JS
    # Arrastrar confirma el estado sin guardar en la barra.
    assert "Cambios sin guardar en esta sesión" in DASHBOARD_JS


def test_punto6_pantalla_completa_sale_y_atajos_por_bancos():
    assert "function alternarPantallaCompleta(tarjeta)" in DASHBOARD_JS
    assert "document.exitFullscreen()" in DASHBOARD_JS
    assert "Salir de pantalla completa (Esc)" in DASHBOARD_JS
    assert "vista-ampliada" in DASHBOARD_JS
    assert "En detalle" in DASHBOARD_JS
    # Atajos por bancos en Ajustes y ayuda, con Ctrl+S real.
    for texto in (
        "<summary>Atajos de teclado, por bancos</summary>",
        "Banco de Trabajo (lienzo de pasos)",
        "Banco de construcción de resultados",
        "<h3>Dashboard</h3>",
    ):
        assert texto in INTERFAZ, texto
    assert 'evento.key.toLowerCase() === "s"' in DASHBOARD_JS


def test_punto7_tarjeta_r_breve_y_clara():
    tarjeta = INTERFAZ.split("<h2>R, el lenguaje del banco</h2>", 1)[1].split(
        "<h2>Parquet", 1
    )[0]
    assert "tarjeta-r" in INTERFAZ
    assert "Instalar R en 3 pasos" in tarjeta
    assert "Opcional y gratuito" in tarjeta
    assert "ETLMaster no lo instala" in tarjeta
    assert "Comprobar R" in tarjeta
    # Sin el texto largo de antes en la tarjeta.
    assert len(tarjeta) < 6000
