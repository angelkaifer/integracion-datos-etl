"""Pruebas de la fase 10 del rediseño: accesibilidad, oscuro y QA.

Cierre de las observaciones bajas acumuladas (nodos que tapaban, panel
que no se refrescaba, conteo de pasos, historial duplicado, mensajes
viejos, horas mezcladas, miles sin punto, chips sin etiquetar, previa
conviviendo con el resultado, barra del panel en estrecho y texto
técnico en Sheets) y contraste AA calculado desde las variables.
"""

import re

import pytest
from fastapi.testclient import TestClient

from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.config import Config
from etlmaster.persistencia import crear_repositorio

VENTAS = (
    b"cliente,canal,importe,fecha\n"
    b"Ana,online,100.25,2026-01-05\n"
    b"Roto,online,NO ES NUMERO,2026-01-09\n"
)


@pytest.fixture()
def servicio(tmp_path):
    """Servicio real con SQLite temporal.

    Args:
        tmp_path: carpeta temporal de pytest.

    Returns:
        Servicio listo para usar.
    """
    return Servicio(crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db"))


@pytest.fixture()
def cliente(servicio):
    """Cliente HTTP sobre el servicio de la prueba.

    Args:
        servicio: servicio con SQLite temporal.

    Returns:
        TestClient de la aplicación.
    """
    return TestClient(crear_app(servicio))


def _proyecto_ejecutado(servicio):
    """Proyecto fuente → quitar errores → salida, ya ejecutado.

    Args:
        servicio: servicio de la prueba.

    Returns:
        Id del proyecto.
    """
    proyecto = servicio.crear_proyecto("Ventas", "")
    servicio.subir_fuente(proyecto["id"], "ventas.csv", VENTAS)
    flujo = servicio.obtener_flujo(proyecto["id"])
    fuente = next(n for n in flujo["nodos"] if n["tipo"] == "fuente")
    nodos = [
        fuente,
        {
            "id": "paso",
            "tipo": "accion",
            "accion": "quitar_filas_con_errores",
            "fuente_id": None,
            "nombre": "Quitar filas con errores",
            "parametros": {},
            "x": 340,
            "y": 40,
        },
        {
            "id": "salida",
            "tipo": "salida",
            "accion": None,
            "fuente_id": None,
            "nombre": "Ventas limpias",
            "parametros": {},
            "x": 700,
            "y": 40,
        },
    ]
    conexiones = [
        {
            "id": "c1",
            "origen_id": fuente["id"],
            "destino_id": "paso",
            "salida": "correcta",
            "puerto": 0,
        },
        {
            "id": "c2",
            "origen_id": "paso",
            "destino_id": "salida",
            "salida": "correcta",
            "puerto": 0,
        },
    ]
    servicio.guardar_flujo(proyecto["id"], nodos, conexiones)
    servicio.ejecutar_transformacion(proyecto["id"])
    return proyecto["id"]


def test_historial_sin_duplicar_ejecucion_y_actividad(servicio):
    """La ejecución consta una vez; la descarga sigue en actividad."""
    proyecto_id = _proyecto_ejecutado(servicio)
    salida = servicio.listar_salidas(proyecto_id)[0]
    servicio.descargar_salida(proyecto_id, salida["id"], "csv")

    historial = servicio.historial_proyecto(proyecto_id)
    resumenes = [e["resumen"] for e in historial["ejecuciones"] if e["resumen"]]
    textos = [a["texto"] for a in historial["actividad"]]
    assert resumenes
    assert not any(texto in resumenes for texto in textos)
    assert any("descargada en CSV" in texto for texto in textos)


def test_conteo_pasos_solo_acciones_y_esquema_guardado(servicio):
    """Tarjeta y Trabajo cuentan pasos igual: solo acciones."""
    proyecto_id = _proyecto_ejecutado(servicio)
    resumen = servicio.listar_proyectos()[0]
    assert resumen["num_fuentes"] == 1
    assert resumen["num_pasos"] == 1
    assert resumen["num_salidas"] == 1

    salida = servicio.listar_salidas(proyecto_id)[0]
    assert [c["nombre"] for c in salida["esquema_guardado"]] == [
        c["nombre"] for c in salida["esquema"]
    ]


def test_env_junto_a_la_app_se_lee(tmp_path, monkeypatch):
    """El .env prometido en los textos ahora sí se carga."""
    (tmp_path / ".env").write_text("ETLMASTER_FUENTE_API_CLAVE=clave-de-prueba\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("ETLMASTER_FUENTE_API_CLAVE", raising=False)
    assert Config().fuente_api_clave == "clave-de-prueba"


def _variables(html, selector):
    """Variables CSS de un bloque :root concreto.

    Args:
        html: página servida.
        selector: selector del bloque, p. ej. ``:root{``.

    Returns:
        Dict nombre → valor hexadecimal.
    """
    inicio = html.index(selector)
    bloque = html[inicio : html.index("}", inicio)]
    return dict(re.findall(r"(--[a-z-]+):(#[0-9a-f]{6})", bloque))


def _luminancia(hexadecimal):
    """Luminancia relativa WCAG de un color.

    Args:
        hexadecimal: color ``#rrggbb``.

    Returns:
        Luminancia entre 0 y 1.
    """
    canales = [int(hexadecimal[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    lineales = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in canales]
    return 0.2126 * lineales[0] + 0.7152 * lineales[1] + 0.0722 * lineales[2]


def _contraste(a, b):
    """Ratio de contraste WCAG entre dos colores.

    Args:
        a: primer color ``#rrggbb``.
        b: segundo color ``#rrggbb``.

    Returns:
        Ratio mayor o igual que 1.
    """
    la, lb = _luminancia(a), _luminancia(b)
    mayor, menor = max(la, lb), min(la, lb)
    return (mayor + 0.05) / (menor + 0.05)


PARES_TEXTO = [
    ("--tinta", "--fondo"),
    ("--tinta", "--superficie"),
    ("--tinta-suave", "--fondo"),
    ("--tinta-suave", "--superficie"),
    ("--boton-texto", "--boton-fondo"),
    ("--boton-texto", "--boton-fondo-hover"),
    ("--ok", "--ok-fondo"),
    ("--aviso-texto", "--aviso-fondo"),
    ("--error", "--error-fondo"),
    ("--chip-texto", "--chip-fondo"),
    ("--familia-limpieza", "--familia-limpieza-fondo"),
    ("--familia-uniones", "--familia-uniones-fondo"),
    ("--familia-operaciones", "--familia-operaciones-fondo"),
    ("--familia-fuente", "--familia-fuente-fondo"),
    ("--familia-salida", "--familia-salida-fondo"),
    ("--consola-suave", "--consola"),
    ("--consola-nav", "--consola"),
    ("--desactivado-texto", "--desactivado-fondo"),
]


def test_contraste_aa_claro_y_oscuro(cliente):
    """Todo texto principal pasa AA 4,5:1 en claro y en oscuro."""
    html = cliente.get("/").text + cliente.get("/activos/dashboard.js").text
    claro = _variables(html, ":root{")
    oscuro = _variables(html, ':root[data-tema="oscuro"],')
    assert set(claro) == set(oscuro)  # sin deriva entre temas
    for nombre, variables in (("claro", claro), ("oscuro", oscuro)):
        for texto, fondo in PARES_TEXTO:
            ratio = _contraste(variables[texto], variables[fondo])
            assert ratio >= 4.5, f"{nombre} {texto} sobre {fondo}: {ratio:.2f}"
        # Foco y bordes de control: componentes, mínimo 3:1.
        assert _contraste(variables["--foco"], variables["--superficie"]) >= 3
        assert _contraste(variables["--borde-control"], variables["--superficie"]) >= 3


def test_observaciones_qa_en_la_interfaz(cliente):
    """Cada observación cerrada deja su marca comprobable en la página."""
    html = cliente.get("/").text + cliente.get("/activos/dashboard.js").text
    # a) colocación sin tapar y dentro del lienzo.
    assert "function posicionLibre()" in html
    assert "Math.abs((n.x || 0) - x) < 250" in html
    assert "2600 - 216" in html
    # b) panel refrescado al conectar/desconectar/quitar/deshacer.
    assert html.count("invalidarPanelTrasFlujo()") >= 5
    # c) Trabajo cuenta solo acciones, como la tarjeta.
    assert 'n.tipo === "accion").length, "paso", "pasos"' in html
    # e) mensajes: éxito que caduca, fallo como alerta, limpieza al navegar.
    assert "temporizadoresMensaje" in html
    assert 'tipo === "fallo" ? "alert" : "status"' in html
    assert "function limpiarMensajes()" in html
    # f) una sola hora: Europe/Madrid también en «Guardado a las».
    assert 'timeZone: "Europe/Madrid", hour: "2-digit", minute: "2-digit",' in html
    # g) miles con punto en pantalla.
    assert html.count('useGrouping: "always"') >= 3
    # h) chips etiquetadas al cambiar el esquema.
    assert "Columnas del resultado guardado" in html
    assert "Columnas nuevas al ejecutar" in html
    assert "esquema_guardado" in html
    # i) previa y resultado no conviven; exportar consume la previa.
    assert "function limpiarPreviaExportar(limpiarResultado)" in html
    assert "Para repetir, mira otra vez la vista previa." in html
    # j) barra del panel con hueco para el asa.
    assert "padding:1.15rem 1rem .35rem" in html
    # k) Sheets en llano, sin jerga en la tarjeta.
    assert "Google Sheets todavía no está preparado en" in html
    assert "credenciales de Google en el archivo" not in html


def test_accesibilidad_fase10(cliente):
    """Teclado, lector, foco y estrecho según la propuesta aprobada."""
    html = cliente.get("/").text + cliente.get("/activos/dashboard.js").text
    # Conexiones quitables con teclado desde el menú del nodo.
    assert "data-quitar-conexion" in html
    assert 'role="menuitem" data-op="editar"' in html
    # Nombre accesible del nodo con tipo, conexiones y estado.
    assert "Recibe de «" in html and "Envía a «" in html
    assert "etiquetaBase" in html
    # Foco no tapado por barra fija ni panel inferior.
    assert "scroll-padding-top" in html and "scroll-padding-bottom" in html
    # Buscador como combobox con estado.
    assert 'role="combobox"' in html and 'aria-controls="panel-pasos"' in html
    # Grupos de parámetros con fieldset/legend.
    assert 'fieldset class="campo grupo-param"' in html
    # Botones repetidos con nombre propio.
    assert "Ver datos de la fuente «" in html
    assert "Editar el informe «" in html
    # Tabla de informe enfocable y gráfico con título fuera del role=img.
    # 0.10.49: la tabla se nombra exacta junto al resumen textual.
    assert 'aria-label="Tabla exacta del informe «' in html
    assert '<th scope="col">' in html
    # Cinta de pasos repartida en estrecho, sin scroll horizontal.
    assert "@media (max-width:860px)" in html
    assert ".cinta-pasos{flex-wrap:wrap}" in html
    # Tema completo y persistente.
    assert 'localStorage.setItem("etlmaster-tema", valido)' in html
    assert 'id="selector-tema"' in html
