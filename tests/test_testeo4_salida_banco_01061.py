"""Testeo 4 (0.10.61): Salida breve, banco y «Volcar en otra tabla».

Puntos 14, 15 y 17 de Angel, el extra del clic derecho en el banco
y su decisión de nombre: «Unión» es el JOIN de SQL y el paso de
mapear se llama «Volcar en otra tabla», con el mapeo de columnas
dentro del paso (id interno «mapear» por compatibilidad).
Datos sintéticos.
"""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from etlmaster.aplicacion import Servicio
from etlmaster.nodos import accion_por_id, catalogo_menu
from etlmaster.persistencia import crear_repositorio
from test_banco_construccion_01042 import MotorRSinR, _proyecto_con_salida

AHORA = datetime(2026, 12, 13, 10, 0, tzinfo=UTC)
RAIZ = Path(__file__).resolve().parent.parent
INTERFAZ = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")


@pytest.fixture
def servicio(tmp_path: Path):
    """Servicio con SQLite temporal y motor R ausente.

    Args:
        tmp_path: carpeta temporal de pytest.

    Yields:
        Servicio listo para salidas y banco sin R.
    """
    repo = crear_repositorio(f"sqlite:///{tmp_path / 'prueba.db'}")
    yield Servicio(repo, reloj=lambda: AHORA, motor_r=MotorRSinR())
    repo.cerrar()


def _segmento(inicio: str, fin: str) -> str:
    """Trozo de la interfaz entre dos marcas, para aserciones finas."""
    desde = INTERFAZ.index(inicio)
    return INTERFAZ[desde : INTERFAZ.index(fin, desde)]


# --- 14 · Salida breve ---------------------------------------------------


def test_tarjeta_salida_sin_filas_ni_columnas_y_ver_datos():
    tarjeta = _segmento("function pintarSalidas()", "function cerrarMenusExportar")
    # Ni conteo de filas ni chips de columnas por defecto.
    assert "filas en la salida" not in tarjeta
    assert "filasBuenasSalida(salida)" not in tarjeta
    assert tarjeta.count("chipsEsquema") == 2  # solo esquema cambiado
    assert 'class="detalle-columnas-salida"' in tarjeta
    assert "<details" in tarjeta and "open" not in tarjeta.split("<details")[1][:80]
    # Botón pequeño icono + texto que abre el panel como antes.
    assert "👁</span> Ver datos</button>" in tarjeta
    assert "boton-ver-datos" in tarjeta
    assert 'verSalida(salida, "amplio", boton)' in tarjeta
    assert "Ver esta salida" not in INTERFAZ
    # Ayudas actualizadas.
    assert "junto a «Ver datos»" in INTERFAZ
    assert "«Ver datos» lo abre en grande" in INTERFAZ


def test_aviso_salida_suave_no_amarillo():
    tarjeta = _segmento("function pintarSalidas()", "function cerrarMenusExportar")
    assert 'class="aviso-salida" role="note"' in tarjeta
    assert "⚠" not in tarjeta
    assert ".aviso-salida{" in INTERFAZ
    assert "background:var(--chip-fondo)" in _segmento(".aviso-salida{", ".boton-ver-datos")
    # El ámbar de espera R se mantiene donde aplica.
    assert "En espera: falta R" in INTERFAZ
    assert ".banco-espera-r{" in INTERFAZ


def test_avisos_salida_en_llano(servicio: Servicio):
    proyecto_id, _salida_id = _proyecto_con_salida(servicio)
    salida = servicio.listar_salidas(proyecto_id)[0]
    # Ejecutada y al día: sin aviso que abruma.
    assert salida["avisos"] == []
    # Sin ejecutar: aviso llano, sin alarma.
    proyecto2 = servicio.crear_proyecto("Sin ejecutar")
    servicio.subir_fuente(proyecto2["id"], "datos.csv", b"a,b\n1,2\n")
    flujo = servicio.obtener_flujo(proyecto2["id"])
    fuente = next(n for n in flujo["nodos"] if n["tipo"] == "fuente")
    servicio.guardar_flujo(
        proyecto2["id"],
        list(flujo["nodos"])
        + [
            {
                "id": "salida-x",
                "tipo": "salida",
                "accion": None,
                "fuente_id": None,
                "nombre": "salida",
                "parametros": {},
                "x": 600,
                "y": 40,
            }
        ],
        [
            {
                "id": "c-x",
                "origen_id": fuente["id"],
                "destino_id": "salida-x",
                "salida": "correcta",
                "puerto": 0,
            }
        ],
    )
    avisos = servicio.listar_salidas(proyecto2["id"])[0]["avisos"]
    assert avisos and avisos[0].startswith("Todavía sin ejecutar.")


# --- 15 · Laterales del banco --------------------------------------------


def test_laterales_banco_anchos_titulos_y_plegado_digno():
    # 0.10.64 (testeo 5 Extra): fuera la rejilla 248/lienzo/368; todo
    # el bloque es el lienzo, opciones arriba y panel debajo recogido.
    assert "grid-template-columns:248px minmax(0,1fr) 368px" not in INTERFAZ
    assert ".banco-zona{display:block}" in INTERFAZ
    assert "height:min(720px,78vh)" in INTERFAZ
    assert 'class="banco-lateral-cabecera"' in INTERFAZ
    assert "<h3>Piezas</h3>" in INTERFAZ
    assert 'id="banco-panel-titulo" tabindex="-1">Datos que pasan aquí</h3>' in INTERFAZ
    assert "banco-lateral-ayuda" in INTERFAZ
    # Ambas zonas «Recoger», objetivo amplio, sin riel vertical.
    assert ">Recoger</button>" in INTERFAZ
    assert ">Plegar</button>" not in INTERFAZ
    assert ".banco-plegar{min-width:44px;min-height:44px" in INTERFAZ
    assert ".menu-contextual button{" in INTERFAZ
    assert "min-height:44px" in _segmento(
        ".menu-contextual button{", ".menu-contextual button:hover"
    )
    # Móvil sin scroll horizontal: lienzo a todo el ancho.
    movil = _segmento("@media (max-width:680px){", ".mensaje{display:none")
    assert ".banco-envoltura{height:min(560px,70vh)}" in movil
    assert ".banco-paleta,.banco-panel{width:100%" in movil


# --- 17 · Etiqueta avanzado y Mi código R en su editor -------------------


def test_etiqueta_paso_avanzado_con_espacio():
    fila = _segmento("function filaAccionPaso", "function cabeceraPanelPasos")
    assert "' <span class=\"grupo-resultado\">· paso avanzado</span>'" in fila
    # El chip vale en todo el listado, no solo en resultados.
    assert ".grupo-resultado{display:inline-block" in INTERFAZ
    assert ".resultados-pasos .grupo-resultado" not in INTERFAZ
    accion = accion_por_id("mi_codigo_python")
    assert accion["nombre"] == "Mi código Python"
    assert accion["avanzado"] is True


def test_mi_codigo_r_se_escribe_en_su_ventana_sin_conectar():
    editor = _segmento('pieza.tipo === "mi_codigo_r") {\n    /* Como', 'pieza.tipo === "grafico"')
    assert 'id="banco-editor-codigo-r"' in editor
    assert 'data-banco-param="codigo_r_editado"' in editor
    assert "Tu código R" in editor
    assert "sin tener que conectarla primero" in INTERFAZ
    assert "El código se escribe en «Ver código R" not in INTERFAZ
    # Deshacer y vuelta a la plantilla dentro del editor.
    assert 'id="banco-editor-deshacer-codigo">Deshacer</button>' in editor
    assert 'id="banco-editor-plantilla-codigo">Volver a la plantilla</button>' in editor
    # La plantilla se carga antes de pintar el editor.
    assert "estado.bancoPlantillaCodigoR" in INTERFAZ
    assert '"/codigo-r")' in INTERFAZ
    # Sin R: ámbar intacto en el editor.
    assert "«En espera: falta R»" in editor
    # El botón del panel ya no hace falta para esta pieza.
    assert 'seleccionadaBanco.tipo === "mi_codigo_r"' in INTERFAZ


def test_mi_codigo_r_sin_conectar_codigo_y_ambar(servicio: Servicio):
    proyecto_id, _salida_id = _proyecto_con_salida(servicio)
    # Pieza creada sin conectar: la plantilla ya está disponible.
    servicio.guardar_banco(
        proyecto_id,
        [
            {
                "id": "r1",
                "tipo": "mi_codigo_r",
                "nombre": "Mi código R",
                "parametros": {"semilla": "20261213"},
                "x": 20,
                "y": 20,
            }
        ],
        [],
    )
    codigo = servicio.codigo_r_banco(proyecto_id, "r1")
    assert codigo["propio"] is True and codigo["editable"] is True
    assert "resultado <- datos" in codigo["codigo_generado"]
    assert "sin archivos, red ni sistema" in codigo["limites"]
    # Escribir el código en su editor = guardar codigo_r_editado,
    # todavía sin conectar; sandbox y límites intactos al guardar.
    mio = "resultado <- datos[datos$importe > 0, ]\n"
    banco = servicio.guardar_banco(
        proyecto_id,
        [
            {
                "id": "r1",
                "tipo": "mi_codigo_r",
                "nombre": "Mi código R",
                "parametros": {"semilla": "20261213", "codigo_r_editado": mio},
                "x": 20,
                "y": 20,
            }
        ],
        [],
    )
    pieza = banco["piezas"][0]
    assert pieza["codigo_propio"] is True
    assert servicio.codigo_r_banco(proyecto_id, "r1")["codigo"] == mio
    # Volver a la plantilla: codigo_r_editado vacío.
    servicio.guardar_banco(
        proyecto_id,
        [
            {
                "id": "r1",
                "tipo": "mi_codigo_r",
                "nombre": "Mi código R",
                "parametros": {"semilla": "20261213", "codigo_r_editado": ""},
                "x": 20,
                "y": 20,
            }
        ],
        [],
    )
    assert "resultado <- datos" in servicio.codigo_r_banco(proyecto_id, "r1")["codigo"]


# --- Extra · Clic derecho en el banco ------------------------------------


def test_menu_contextual_banco_como_trabajo():
    menu = _segmento("function abrirMenuContextualBanco", "function abrirMenuContextualCableBanco")
    for opcion in (
        "Editar pieza",
        "Ver datos",
        "Ayuda",
        "▶ Ejecutar hasta aquí",
        "Conectar desde aquí",
        "Ver código R de esta pieza",
        "Enviar a dashboard",
        "Eliminar",
    ):
        assert opcion in menu, opcion
    # Enviar solo si aplica, deshabilitado con motivo si no es apta.
    assert "panel.apto" in menu and "motivo-enviar-banco" in menu
    # Clic derecho y Mayús+F10 en la pieza; también en la lista.
    assert 'elemento.addEventListener("contextmenu"' in INTERFAZ
    assert 'evento.shiftKey && evento.key === "F10"' in INTERFAZ
    assert "[data-lista-banco]" in INTERFAZ
    # Cable: ver datos y quitar.
    cable = _segmento("function abrirMenuContextualCableBanco", "async function ejecutarBanco")
    assert "Ver datos que pasan aquí" in cable
    assert "Quitar cable" in cable
    # Teclado del menú: flechas, Escape con vuelta de foco.
    assert "function navegarMenuContextual" in INTERFAZ
    assert "menu._piezaBanco" in INTERFAZ


# --- Decisión Angel · Volcar en otra tabla / Unión JOIN ------------------


def test_volcar_en_otra_tabla_nombre_mapeo_y_buscador():
    accion = accion_por_id("mapear")  # id interno por compatibilidad
    assert accion["nombre"] == "Volcar en otra tabla"
    assert "mapeo de columnas" in accion["descripcion"]
    assert "no un paso" in accion["descripcion"]
    assert "conserva sus filas" in accion["descripcion"]
    assert "se descartan" in accion["descripcion"]
    # El buscador sigue encontrándolo por los nombres de antes.
    for sinonimo in ("mapear", "añadir filas a otra tabla", "volcar en otra tabla"):
        assert sinonimo in accion["sinonimos"], sinonimo
    # Ningún nodo «mapear» suelto en el catálogo.
    nombres = [a["nombre"] for g in catalogo_menu() for a in g["acciones"]]
    assert "Volcar en otra tabla" in nombres
    assert not any("mapear" in nombre.lower() for nombre in nombres)
    assert "Añadir filas a otra tabla" not in nombres
    # Editor: el mapeo vive dentro del paso.
    assert "Mapeo de columnas: elige de qué columna de origen" in INTERFAZ
    assert "«Volcar en otra tabla» (id interno mapear" in INTERFAZ


def test_union_es_el_join_de_sql():
    accion = accion_por_id("unir_tablas")
    assert "JOIN" in accion["descripcion"]
    assert "comparte una" in accion["descripcion"] and "clave" in accion["descripcion"]
    assert "Apilar tablas" in accion["descripcion"]


def test_version_01061_en_todo():
    assert 'version = "0.11.100"' in (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert '__version__ = "0.11.100"' in (RAIZ / "src/etlmaster/__init__.py").read_text(
        encoding="utf-8"
    )
    assert "## Estado" not in (RAIZ / "README.md").read_text(encoding="utf-8")
    assert "## [0.10.61]" in (RAIZ / "CHANGELOG.md").read_text(encoding="utf-8")
