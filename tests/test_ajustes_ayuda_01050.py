"""Ajustes/ayuda «A tu manera» y cierre transversal (0.10.50).

La antigua pantalla Herramientas pasa a «Ajustes y ayuda» sin duplicar
pantallas: apariencia claro/oscuro y letra A−/A+ (los mismos ajustes
de cabecera y Trabajo/Salida) y densidad cómoda o compacta,
persistentes; R en espera en ámbar con «Instalación automática de R» o listo
con versión y origen reales; ayuda ⓘ bajo demanda (ejemplo etiquetado,
qué significa cada aviso, atajos reales), sin párrafos permanentes.
Cierre transversal: oscuro legible, móvil una columna, objetivos de al
menos 44 px, foco visible, zoom 200 % y movimiento reducido.
"""

from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
INTERFAZ = (RAIZ / "src" / "etlmaster" / "interfaz.html").read_text(encoding="utf-8")
R_EXTERNO = (RAIZ / "src" / "etlmaster" / "r_externo.py").read_text(encoding="utf-8")


def test_pantalla_unica_ajustes_y_ayuda_sin_duplicar():
    """Una sola pantalla: nav, nombre de etapa y sección renombrados."""
    assert '<button type="button" data-etapa="herramientas">Ajustes y ayuda</button>' in INTERFAZ
    assert 'herramientas: "Ajustes y ayuda"' in INTERFAZ
    assert INTERFAZ.count('id="etapa-herramientas"') == 1
    assert '<p class="pastilla-etapa">Ajustes y ayuda</p>' in INTERFAZ
    assert "<h1>A tu manera</h1>" in INTERFAZ
    assert "Todo queda en tu equipo. Ayuda ⓘ junto a cada cosa" in INTERFAZ
    # Dónde queda cada cosa, en la misma pantalla.
    for tarjeta in (
        "<h2>Apariencia</h2>",
        "<h2>R, el lenguaje del banco</h2>",
        "<h2>Ayuda</h2>",
        "<h2>Qué es ETLMaster</h2>",
        "<h2>Qué viene después</h2>",
    ):
        assert tarjeta in INTERFAZ
    assert "Programación automática" in INTERFAZ
    # Desde 0.10.55 ya se puede usar: vive en «6 · Programar».
    assert "ya está en «6 · Programar»" in INTERFAZ
    assert "Todavía no se puede usar" not in INTERFAZ
    # Los mensajes del servidor ya no apuntan a la pantalla antigua
    # ni mandan a buscar el botón a Ajustes: cada aviso de falta de
    # R lleva «Instalación automática de R» en el propio aviso.
    assert "Herramientas" not in R_EXTERNO
    assert "desde Ajustes y ayuda" not in R_EXTERNO
    assert "en este aviso" in R_EXTERNO


def test_apariencia_tema_y_letra_persistentes_y_sincronizados():
    """Tema y letra son los ajustes de siempre, reunidos y recordados."""
    for opcion in (
        'data-tema-opcion="claro"',
        'data-tema-opcion="oscuro"',
        'data-tema-opcion="automatico"',
        'data-tema-opcion="sistema"',
    ):
        assert opcion in INTERFAZ
    assert 'aria-pressed="true">Claro</button>' in INTERFAZ
    # Mismo ajuste que la cabecera: aplicarTema sincroniza ambos.
    assert 'document.querySelectorAll("[data-tema-opcion]")' in INTERFAZ
    assert 'localStorage.setItem("etlmaster-tema", valido)' in INTERFAZ
    # Letra A−/A+ reutiliza el control global de Trabajo/Salida.
    seccion = INTERFAZ.split('id="etapa-herramientas"')[1].split("</main>")[0]
    assert "data-letra-menos" in seccion and "data-letra-mas" in seccion
    assert 'id="estado-letra-ajustes"' in seccion
    assert 'localStorage.setItem("etlmaster-letra", String(escala))' in INTERFAZ


def test_densidad_comoda_o_compacta_sin_bajar_objetivos():
    """Densidad persistente; compacta reduce rellenos, no objetivos."""
    assert 'data-densidad="comoda"' in INTERFAZ
    assert 'data-densidad-opcion="comoda"' in INTERFAZ
    assert 'data-densidad-opcion="compacta"' in INTERFAZ
    assert 'localStorage.getItem("etlmaster-densidad")' in INTERFAZ
    assert 'localStorage.setItem("etlmaster-densidad", valida)' in INTERFAZ
    assert ':root[data-densidad="compacta"]{--relleno-tarjeta:.8rem' in INTERFAZ
    assert "padding:var(--relleno-tarjeta)" in INTERFAZ
    assert "padding:var(--relleno-celda)" in INTERFAZ
    # Los objetivos no se tocan: botón y campos siguen a 44 px.
    assert "button{font:inherit;cursor:pointer;min-height:44px}" in INTERFAZ
    assert "siguen midiendo al menos 44 px" in INTERFAZ


def test_r_en_espera_ambar_o_listo_con_version_y_origen_reales():
    """Ámbar con palabras y salida; listo con versión/origen reales."""
    assert "⏳ En espera: falta R. El resto funciona perfecto sin él. " in INTERFAZ
    assert 'caja.className = "estado-espera"' in INTERFAZ
    assert ".estado-espera{background:var(--aviso-fondo)" in INTERFAZ
    assert '"Instalación automática de R"' in INTERFAZ
    assert "Instalación automática de R</button>" in INTERFAZ
    # Consentimiento explícito en Windows y en Linux/macOS, huella y
    # firma intactas (0.10.41) y progreso/errores en llano.
    assert "huella fijada y su firma" in INTERFAZ
    assert "sin pedirte la contraseña" in INTERFAZ
    assert "if (!confirm(consentimiento)) {" in INTERFAZ
    assert "{ consentimiento: true }" in INTERFAZ
    assert "pintarProgresoR" in INTERFAZ and "seguirInstalacionR" in INTERFAZ
    # Listo: versión y origen que devuelve el servidor, sin inventar.
    assert '"✓ R listo" + version' in INTERFAZ
    assert '" · origen: " + estadoR.origen' in INTERFAZ
    assert 'estadoR.estado === "listo"' in INTERFAZ
    # El detalle largo de instalación espera bajo demanda, no permanente.
    assert "<summary>ⓘ Cómo se instala, con tu permiso</summary>" in INTERFAZ


def test_ayuda_bajo_demanda_ejemplo_avisos_y_atajos_reales():
    """Ejemplo etiquetado, avisos explicados y atajos que existen."""
    seccion = INTERFAZ.split('id="etapa-herramientas"')[1].split("</main>")[0]
    assert "<summary>Ver el ejemplo</summary>" in seccion
    assert "datos\n            <strong>ficticios</strong> etiquetados" in seccion
    assert 'id="ajustes-ejemplo"' in seccion
    assert '"/api/proyectos/ejemplo"' in INTERFAZ
    assert "Te quedas en" not in INTERFAZ  # aviso retirado en 0.10.59
    assert "<summary>Qué significa cada aviso</summary>" in seccion
    for aviso in (
        "✓ Sin avisos",
        "⚠ Valores que no encajan",
        "⚠ Todavía sin archivo",
        "no queda rastro",
        "Al día",
        "Cambios sin ejecutar",
        "⚠ Desactualizada",
        "⏳ En espera: falta R",
        "Guardado en tu equipo",
    ):
        assert aviso in seccion
    assert "<summary>Atajos de teclado</summary>" in seccion
    # Cada atajo anunciado tiene su manejador real en la interfaz.
    assert "<kbd>Ctrl</kbd>+<kbd>K</kbd>" in seccion
    assert 'evento.key.toLowerCase() === "k"' in INTERFAZ
    assert "<kbd>Ctrl</kbd>+<kbd>Z</kbd>" in seccion
    assert '(tecla === "z" || tecla === "y")' in INTERFAZ
    assert "<kbd>Mayús</kbd>+<kbd>F10</kbd>" in seccion
    assert "<kbd>Escape</kbd> cierra lo que esté abierto, de uno en uno" in seccion
    assert 'evento.key === "Escape"' in INTERFAZ
    # Sin párrafos permanentes de ayuda en la tarjeta: todo tras summary.
    tarjeta_ayuda = seccion.split("<h2>Ayuda</h2>")[1].split("<h2>Qué es ETLMaster</h2>")[0]
    assert tarjeta_ayuda.count("<details>") == 3


def test_transversal_oscuro_movil_foco_zoom_y_movimiento():
    """Cierre transversal fijado en CSS: oscuro, móvil, foco, zoom."""
    # Oscuro y automático con las mismas variables; impresión en claro.
    assert ':root[data-tema="oscuro"],' in INTERFAZ
    assert "@media (prefers-color-scheme:dark)" in INTERFAZ
    assert "@media print{" in INTERFAZ
    # Sin desplazamiento horizontal de página; tablas y lienzos, dentro.
    assert "html,body{overflow-x:clip}" in INTERFAZ
    assert ".rejilla-ajustes{display:grid;grid-template-columns:repeat(3,minmax(0,1fr))" in INTERFAZ
    assert (
        "@media (max-width:760px){.rejilla-ajustes"
        "{grid-template-columns:minmax(0,1fr)}}" in INTERFAZ
    )
    # Foco visible también sobre azul noche y movimiento reducido.
    assert ":focus-visible{outline:3px solid var(--foco);outline-offset:2px}" in INTERFAZ
    assert ".barra :focus-visible,.franja :focus-visible" in INTERFAZ
    assert "@media (prefers-reduced-motion:reduce)" in INTERFAZ
    # Estados con palabras, no solo color.
    assert "En espera: falta R" in INTERFAZ and "✓ R listo" in INTERFAZ
    # Correcciones que destapó esta pasada en pantallas ya entregadas:
    # flechas laterales sin tapar contenido, enlace CRAN de 44 px con
    # color del sistema y asa del panel de datos con agarre de 44 px.
    assert "@media (min-width:1100px){main{padding-left:4.5rem" in INTERFAZ
    assert "@media (max-width:760px){.flecha-etapa{display:none}}" in INTERFAZ
    assert "#enlace-r{display:inline-flex;align-items:center;min-height:44px" in INTERFAZ
    assert ".panel-datos-asa{position:absolute;top:-14px;left:0;right:0;height:44px" in INTERFAZ


def test_version_01050():
    """Versión en pyproject, paquete, CHANGELOG y README."""
    assert 'version = "0.11.39"' in (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert '__version__ = "0.11.39"' in (RAIZ / "src/etlmaster/__init__.py").read_text(
        encoding="utf-8"
    )
    assert "## [0.10.50]" in (RAIZ / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "## Estado" not in (RAIZ / "README.md").read_text(encoding="utf-8")
