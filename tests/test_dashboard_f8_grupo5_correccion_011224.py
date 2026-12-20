"""F8 G5 corrección de bloqueantes D7 (0.11.225).

Javier T11: compartir la vista cruzada por un cliente no filtra los
importes de los demás en ningún formato ni en «Qué incluye»; vecino
F7: «cliente» con particulares se declara candidata para marcar sin
ocultarla por defecto. Carmen T9: «Deshacer» deshace el cambio de
periodo/filtro y dice antes qué deshace. Carmen T15: descargar la
copia no congela la pantalla (sin confirm nativo), declara progreso,
éxito o fallo con salida, y el ZIP abre válido; probar igual.
Sin re-simular ni declarar cierre G5. Cuentas a mano: diciembre
Hotel Alba 7.800; Taller 4.180; Ana Torres 840; noviembre Hotel 5.000.
"""
import io
import json
import zipfile
from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path

import pytest

from etlmaster import __version__
from etlmaster.aplicacion import Servicio
from etlmaster.dashboard_exportacion import es_columna_personal
from etlmaster.persistencia import crear_repositorio

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(
    encoding="utf-8")
PYPROJECT = (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
AHORA = datetime(2026, 12, 19, 10, 0, tzinfo=UTC)
CSV = (
    b"fecha,cliente,tipo_trabajo,estado,importe\n"
    b"2026-11-10,Hotel Alba,reforma,cobrada,5000\n"
    b"2026-12-03,Hotel Alba,reforma,pendiente,7800\n"
    b"2026-12-05,Taller Hermanos Ruiz,reforma,pendiente,4180\n"
    b"2026-12-07,Ana Torres,instalacion,cobrada,840\n"
    b"2026-12-09,Comunidad Jardines,reforma,cobrada,4080\n"
)


@pytest.fixture()
def entorno(tmp_path):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/g5.db")
    servicio = Servicio(
        repo, retencion_cargas=0, reloj=lambda: AHORA,
        datos_dir=tmp_path / "datos")
    yield servicio
    repo.cerrar()


def _proyecto(servicio):
    pid = servicio.crear_proyecto("Reformas Javier")["id"]
    servicio.subir_fuente(pid, "facturas.csv", CSV)
    flujo = servicio.obtener_flujo(pid)
    fuente = next(n for n in flujo["nodos"] if n["tipo"] == "fuente")
    servicio.guardar_flujo(pid, list(flujo["nodos"]) + [{
        "id": "salida-x", "tipo": "salida", "accion": None,
        "fuente_id": None, "nombre": "resultado", "parametros": {},
        "x": 600, "y": 40}], [{
        "id": "c-x", "origen_id": fuente["id"],
        "destino_id": "salida-x", "salida": "correcta", "puerto": 0}])
    servicio.ejecutar_transformacion(pid)
    return pid


def _definicion_cruzada(panel):
    """Diciembre cruzado por cliente = Hotel Alba desde su pieza."""
    definicion = deepcopy(panel["definicion"])
    for pieza in definicion["piezas"]:
        if pieza["id"] == "arranque-desglose":
            pieza["titulo"] = "¿Cómo se reparte por cliente?"
            pieza["opciones"]["arranque"]["columna"] = "cliente"
    for filtro in definicion["filtros"]:
        receta = (filtro.get("opciones") or {}).get("arranque") or {}
        if receta.get("rol") == "filtro_periodo":
            filtro["datos"]["seleccion"] = "todo"
    definicion.setdefault("arranque", {})["interaccion"] = {
        "cruce": {"columna": "cliente", "valor": "Hotel Alba",
                  "etiqueta": "Hotel Alba",
                  "pieza_id": "arranque-desglose"},
        "comparacion": None,
    }
    return definicion


def test_version_011224():
    assert __version__ == "0.11.263"
    assert 'version = "0.11.263"' in PYPROJECT
    assert "dashboard.js?v=0.11.263" in HTML
    assert "Declaración de la versión 0.11.227" in HTML


def test_javier_foto_cruzada_sin_otros_clientes(entorno):
    servicio = entorno
    pid = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    definicion = _definicion_cruzada(panel)
    # En pantalla la pieza origen sigue completa (F3 intacto).
    pantalla = servicio.recalcular_interaccion_dashboard(
        pid, deepcopy(definicion), ["arranque-desglose"])
    texto_pantalla = json.dumps(pantalla, ensure_ascii=False)
    assert "Taller Hermanos Ruiz" in texto_pantalla
    foto = servicio.componer_foto_exportacion(
        pid, panel["id"], definicion=definicion)
    texto = json.dumps(foto, ensure_ascii=False)
    for ajeno in ("Taller Hermanos Ruiz", "Ana Torres",
                  "Comunidad Jardines", "4.180", "4180"):
        assert ajeno not in texto, ajeno
    assert "Hotel Alba" in texto
    # Diciembre + noviembre del Hotel: 7.800 + 5.000.
    medida = next(p for p in foto["piezas"]
                  if p["id"] == "arranque-medida")
    assert medida["cifra"]["valor"] == 12800
    assert foto["detalle"]["total_filas"] == 2
    recorte = " ".join(foto["contexto"]["recorte_declarado"])
    assert "cliente = Hotel Alba" in recorte
    assert "sin los demás" in recorte
    # «Qué incluye» lo declara antes de generar, con la imagen.
    preparado = servicio.preparar_exportacion_panel(
        pid, panel["id"], definicion=definicion)
    declarado = json.dumps(preparado, ensure_ascii=False)
    assert "sin los demás" in declarado
    assert "sin imagen" in declarado
    assert "reparto completo" in declarado


def test_javier_formatos_sin_otros_clientes(entorno):
    servicio = entorno
    pid = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    definicion = _definicion_cruzada(panel)
    imagen_falsa = [{
        "pieza_id": "arranque-desglose",
        "png_base64": "iVBORw0KGgo=",
    }]
    for formato, exportar in (
            ("html", servicio.exportar_panel_html),
            ("pdf", servicio.exportar_panel_pdf),
            ("png", servicio.exportar_panel_png)):
        contenido, _nombre, _mime = exportar(
            pid, panel["id"], definicion=deepcopy(definicion),
            titulo="Vista Hotel Alba", imagenes=imagen_falsa)
        if formato == "html":
            texto = contenido.decode("utf-8")
            for ajeno in ("Taller Hermanos Ruiz", "Ana Torres",
                          "Comunidad Jardines"):
                assert ajeno not in texto, (formato, ajeno)
            assert "Hotel Alba" in texto
            assert "Este reparto es el completo" not in texto
            assert "ya va filtrado por el cruce" in texto
            assert "sin el cruce puesto" in texto  # imagen fuera
    for formato in ("csv", "xlsx"):
        contenido, _nombre, _mime = servicio.exportar_panel_datos(
            pid, panel["id"], formato_datos=formato,
            definicion=deepcopy(definicion), titulo="Vista Hotel Alba")
        if formato == "csv":
            texto = contenido.decode("utf-8")
            for ajeno in ("Taller Hermanos Ruiz", "Ana Torres",
                          "Comunidad Jardines"):
                assert ajeno not in texto, ajeno
            assert texto.count("Hotel Alba") >= 2
        else:
            with zipfile.ZipFile(io.BytesIO(contenido)) as libro:
                texto = b"".join(
                    libro.read(n) for n in libro.namelist()
                ).decode("utf-8", "ignore")
            for ajeno in ("Taller Hermanos Ruiz", "Ana Torres",
                          "Comunidad Jardines"):
                assert ajeno not in texto, ajeno


def test_vecino_f7_cliente_candidata_sin_ocultar(entorno):
    servicio = entorno
    pid = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    # No se oculta por defecto: puede ser empresas.
    assert not es_columna_personal("cliente")
    assert not es_columna_personal("cliente_id")
    estado = servicio.estado_proteccion_proyecto(pid)
    columnas = {c["columna"]: c
                for c in estado["personales"]["columnas"]}
    assert "cliente" in columnas
    assert columnas["cliente"]["candidata"] is True
    assert columnas["cliente"]["estado_actual"] == "se_puede_ensenar"
    assert "particulares" in columnas["cliente"]["declaracion"]
    assert "personales" in estado["pasos_aplicables"]
    # En «Qué incluye» se declara antes de generar que sale tal cual.
    preparado = servicio.preparar_exportacion_panel(pid, panel["id"])
    declarado = json.dumps(preparado, ensure_ascii=False)
    assert "candidata" in declarado
    assert "particulares" in declarado
    # Si Carmen confirma que se puede enseñar, deja de ser candidata.
    servicio.confirmar_marcas_personales(pid, {"marcas": [{
        "columna": "cliente", "estado": "se_puede_ensenar"}]})
    estado2 = servicio.estado_proteccion_proyecto(pid)
    cliente2 = next(c for c in estado2["personales"]["columnas"]
                    if c["columna"] == "cliente")
    assert cliente2["confirmado"] is True
    assert cliente2["candidata"] is False


def test_carmen_deshacer_periodo_en_la_barra():
    # Pila de vistas guardada al aplicar cualquier interacción fuera
    # de edición, botón que dice qué deshace y vuelta anunciada.
    assert "historialVista" in JS
    assert "Deshacer: volver a " in JS
    assert "Deshecho: vuelves a " in JS
    assert "periodo " in JS
    bloque = JS[JS.index("function aplicarInteraccion"):]
    assert "historialVista" in bloque[:4000]
    bloque_deshacer = JS[JS.index("function deshacer()"):]
    assert "historialVista" in bloque_deshacer[:4000]
    # El título sin nada que deshacer dice qué deshace y qué no.
    assert "periodo, un " in JS and "filtro o un cruce" in JS
    assert "restaura una versión" in JS


def test_carmen_copia_sin_congelar_y_con_salida(entorno):
    servicio = entorno
    _proyecto(servicio)
    copia = servicio.copia_local()
    with zipfile.ZipFile(io.BytesIO(copia)) as archivo:
        assert archivo.testzip() is None
        manifiesto = json.loads(archivo.read("manifiesto.json"))
    assert manifiesto["contenido"]["proyectos"] == 1
    # Sin confirm nativo en el camino de descargar la copia.
    bloque = HTML[HTML.index("async function descargarCopia"):]
    bloque = bloque[:bloque.index("async function probarCopia")]
    assert "confirm(" not in bloque
    assert "dialogo-descargar-copia" in HTML
    assert "Preparando tu copia" in HTML
    assert "Copia descargada" in HTML
    assert "Probando tu copia" in HTML
    # Fallo con salida en llano, nunca pantalla muda.
    assert "vuelve a intentarlo" in bloque
