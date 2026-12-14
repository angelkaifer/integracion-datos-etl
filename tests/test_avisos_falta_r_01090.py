"""Avisos de falta de R con instalación en un clic (0.10.90).

Decisión de Angel (2026-12-14): R es una dependencia externa guiada,
no viene incluido en ETLMaster. Mientras falte, el aviso es
permanente en el banco y en Ajustes, claro y orientativo, y todos
los avisos de que falta R llevan en el propio aviso «Instalación
automática de R» en un clic. Ninguno es solo informativo ni se
limita a llevar a Ajustes a buscar el botón.
"""

from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
INTERFAZ = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
BANCO = (RAIZ / "src/etlmaster/banco.py").read_text(encoding="utf-8")
APLICACION = (RAIZ / "src/etlmaster/aplicacion.py").read_text(encoding="utf-8")
R_EXTERNO = (RAIZ / "src/etlmaster/r_externo.py").read_text(encoding="utf-8")


def segmento(inicio: str, fin: str) -> str:
    desde = INTERFAZ.index(inicio)
    return INTERFAZ[desde : INTERFAZ.index(fin, desde)]


def test_mecanismo_central_un_solo_flujo_para_todos_los_avisos():
    # Detección central: también los mensajes del servidor nacen con acción.
    assert "function esAvisoFaltaR(texto)" in INTERFAZ
    assert "pintarMensajeConInstalacionR(caja, texto, tipo)" in INTERFAZ
    assert "data-instalar-r-automatico" in INTERFAZ
    assert "function botonInstalarRHtml(clase)" in INTERFAZ
    assert "function avisoConInstalacionRHtml(texto)" in INTERFAZ
    # Un solo manejador global y un solo flujo de instalación.
    assert 'document.addEventListener("click"' in INTERFAZ
    assert 'evento.target.closest("[data-instalar-r-automatico]")' in INTERFAZ
    assert "async function iniciarInstalacionRAutomatica()" in INTERFAZ
    flujo = segmento(
        "async function iniciarInstalacionRAutomatica()",
        'document.addEventListener("click"',
    )
    assert 'api("/api/r/estado"' in flujo
    assert 'apiJson("/api/r/instalar", "POST"' in flujo
    assert "{ consentimiento: true }" in flujo
    assert "confirm(consentimiento)" in flujo
    assert "dependencia " in flujo and "externa guiada" in flujo
    # Docker y móvil: camino bueno sin prometer lo imposible.
    assert 'estadoR.entorno === "docker"' in flujo
    assert "iniciar.bat" in flujo
    assert "propio equipo" in flujo
    # Editor con cambios sin guardar: se pregunta antes de cerrar.
    assert "hayCambiosSinGuardarPiezaBanco()" in flujo
    # Al instalar, banco e Informes se repintan y el aviso desaparece.
    assert "refrescarTrasInstalarR()" in INTERFAZ
    assert "cargarBanco()" in INTERFAZ and "cargarInformes()" in INTERFAZ
    # El botón de Ajustes usa el mismo flujo, no otro camino.
    assert '$("instalar-r").addEventListener("click", iniciarInstalacionRAutomatica)' in INTERFAZ


def test_aviso_permanente_en_salida_mientras_falte_r():
    bloque = segmento('id="descubrimiento-r"', 'class="banco-barra"')
    assert "Este aviso se queda aquí mientras falte R" in bloque
    assert "data-instalar-r-automatico>Instalación automática de R</button>" in bloque
    assert "Sin R sigue funcionando todo lo demás" in bloque
    # Se comprueba al entrar en Salida y solo desaparece con R listo.
    assert "comprobarAvisoPermanenteR();" in segmento(
        "async function cargarSalida()", "function pintarSalidas()"
    )
    permanente = segmento(
        "function pintarAvisoPermanenteR(estadoR, error)",
        "async function comprobarAvisoPermanenteR()",
    )
    assert 'estadoR.estado === "listo"' in permanente
    assert "zona.hidden = Boolean(listo)" in permanente
    assert "dependencia externa guiada" in permanente
    assert "no viene incluido en ETLMaster" in permanente


def test_pieza_lista_e_inspeccion_con_accion_directa_y_permanente():
    bloque = segmento("function bloqueEsperaRBanco(pieza)", "function conectarEsperaRBanco(zona)")
    assert "data-instalar-r-automatico" in bloque
    assert "«Instalación automática de R» en este aviso" in bloque
    assert "Seguir sin esta pieza" in bloque
    # Seguir sin ella recoge la explicación, pero deja la acción.
    assert "banco-espera-r-compacta" in bloque
    assert "aviso" in bloque and "permanente mientras falte" in bloque
    conectar = segmento("function conectarEsperaRBanco(zona)", "/* Recoger la paleta")
    # Ya no se limita a llevar a Ajustes.
    assert 'mostrarEtapa("herramientas")' not in conectar
    # Inspección: los avisos del servidor también llevan botón si falta R.
    assert "(datos.avisos || []).map(avisoConInstalacionRHtml)" in INTERFAZ


def test_editor_y_mi_codigo_r_con_accion_en_el_aviso():
    editor = segmento("function pintarConfigBanco()", "/* Ventana «Editar pieza»")
    assert "const usaR =" in editor
    for tipo in (
        "comparar_grupos",
        "contingencia",
        "correlacion",
        "regresion",
        "serie_temporal",
        "mi_codigo_r",
    ):
        assert tipo in editor
    assert "Si falta R, esta " in editor
    assert "botonInstalarRHtml()" in editor
    # «Mi código R» lo dice en su propio aviso avanzado.
    assert "R no viene incluido: es una " in editor
    assert "dependencia externa guiada y este aviso lleva su instalación " in editor


def test_enviar_a_dashboard_informes_y_ayuda_con_accion():
    assert 'id="banco-enviar-instalar-r"' in INTERFAZ
    enviar = segmento("function pintarEnviarBanco()", "async function enviarPiezaBanco")
    assert "Sin contraste: falta R" in enviar
    assert "banco-enviar-instalar-r" in enviar
    cierre = segmento("function pintarCierreInformes(dashboard)", "function pintarDashboard()")
    assert "porque falta R" in cierre
    assert "botonInstalarRHtml" in cierre
    assert "instalar R con ayuda" not in cierre
    dashboard = segmento("function pintarDashboard()", "async function exportarCopia")
    assert ".map(avisoConInstalacionRHtml)" in dashboard
    assert "informe.sin_contraste_r" in dashboard
    assert "data-instalar-r-automatico>Instalación automática de R</button>" in dashboard
    # Ayuda: lista de avisos y diálogo de ayuda llevan la acción.
    assert "Cada aviso así lleva su botón en el propio" in INTERFAZ
    assert 'id="ayuda-instalar-r"' in INTERFAZ
    ayuda = segmento("function abrirAyudaTexto", '$("ayuda-cerrar")')
    assert "esAvisoFaltaR(descripcion" in ayuda
    assert '$("ayuda-instalar-r").hidden' in ayuda


def test_ajustes_aviso_permanente_y_dependencia_externa():
    ajustes = segmento("<h2>R, el lenguaje del banco</h2>", "<h2>Parquet, Feather y ORC</h2>")
    assert "dependencia externa guiada: no viene incluido en ETLMaster" in ajustes
    assert "Mientras falte, este aviso se queda aquí" in ajustes
    assert "cada aviso de que" in ajustes
    assert 'id="instalar-r">' in ajustes
    # El botón solo se oculta con R listo, tampoco en Docker; en modo
    # servidor (0.11.7) no se ofrece: instala administración.
    pintar = segmento("function pintarEstadoR(estadoR)", "function pintarProgresoR")
    assert '$("instalar-r").hidden = estadoR.instalacion_automatica === false ||' in pintar
    assert '(estadoR.disponible && estadoR.estado === "listo");' in pintar
    assert "Reintentar: instalación automática de R" in INTERFAZ
    assert "instalar R con ayuda" not in INTERFAZ


def test_textos_del_servidor_apuntan_al_propio_aviso():
    for texto in (BANCO, APLICACION, R_EXTERNO):
        assert "«Instalación automática de R» en este aviso" in texto
        assert "instalar R desde Ajustes y ayuda" not in texto
        assert "Instalar R con ayuda" not in texto
    assert "externa guiada, no viene incluido en ETLMaster" in R_EXTERNO
    assert "En espera: falta R en esta copia de Docker" in R_EXTERNO
    assert "iniciar.bat" in R_EXTERNO
    # La copia congelada en PDF no finge un botón: dice dónde está.
    assert "cada aviso de que falta R " in APLICACION
    assert "lleva «Instalación automática de R» en un " in APLICACION


def test_ningun_texto_viejo_manda_a_buscar_el_boton():
    for viejo in (
        "instalar R con ayuda",
        "Instalar R con ayuda",
        "sigue en Ajustes",
        "instalar R cuando quieras",
        "Puedes instalar R desde Ajustes",
        "no se ofrece. Además, un R instalado",
    ):
        assert viejo not in INTERFAZ, viejo
        assert viejo not in BANCO, viejo
        assert viejo not in R_EXTERNO, viejo


def test_version_01090():
    assert 'version = "0.11.10"' in (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert '__version__ = "0.11.10"' in (RAIZ / "src/etlmaster/__init__.py").read_text(
        encoding="utf-8"
    )
    assert "## [0.10.90]" in (RAIZ / "CHANGELOG.md").read_text(encoding="utf-8")
