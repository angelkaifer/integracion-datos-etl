"""F5 Grupo 4: HTML congelado autónomo, estático sin JS ni red (D6 A).

Matriz 18 puntos (matriz-grupo4-f5.md): un solo archivo que se abre
en cualquier navegador sin ETLMaster y con la red cortada, desde la
foto G1 sin recalcular cifras, ventana G2 con la opción HTML
habilitada, D2 personales ocultos y listados, D7 datos viejos
confirmando, D4 gráficos imagen del cliente en claro con cifras del
servidor, textos escapados (valor hostil inerte). Cuentas a mano de
la siembra G1: marzo Sevilla web = 10. Sin CSV/Excel (G5 declarado
aún no), sin registro (G6), sin tocar Programar.
"""
import base64
import re
from copy import deepcopy
from html.parser import HTMLParser
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from etlmaster import __version__
from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.dashboard_exportacion_html import escribir_html_panel
from etlmaster.persistencia import crear_repositorio
from test_dashboard_f5_grupo1_foto_exportacion import (
    AHORA,
    CSV,
    SECRETOS_PERSONALES,
    _definicion_marzo,
    _proyecto,
)
from test_dashboard_f5_grupo2_ventana_pdf import _png_rgba

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(
    encoding="utf-8")
API = (RAIZ / "src/etlmaster/api.py").read_text(encoding="utf-8")


@pytest.fixture()
def entorno(tmp_path):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/f5g4.db")
    reloj = {"ahora": AHORA}
    servicio = Servicio(
        repo, retencion_cargas=0, reloj=lambda: reloj["ahora"])
    yield servicio, reloj
    repo.cerrar()


def _exportar(servicio, pid, panel, definicion=None, **kwargs):
    kwargs.setdefault("titulo", "Resumen de resultado · marzo de 2026")
    datos, nombre, mime = servicio.exportar_panel_html(
        pid, panel["id"],
        definicion=definicion or _definicion_marzo(panel), **kwargs)
    return datos.decode("utf-8"), nombre, mime


class _Nodos(HTMLParser):
    """Etiquetas y atributos reales que un navegador crearía."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.etiquetas = []
        self.atributos = []

    def handle_starttag(self, etiqueta, atributos):
        self.etiquetas.append(etiqueta)
        self.atributos.extend(atributos)


def _sin_js_ni_red(documento: str, url_dato_inerte=False) -> None:
    bajo = documento.casefold()
    assert "<script" not in bajo
    assert "<form" not in bajo
    assert "<a " not in bajo and "<a>" not in bajo
    if not url_dato_inerte:
        assert "http://" not in bajo and "https://" not in bajo
        assert "www." not in bajo
    assert "@import" not in bajo and "url(" not in bajo
    assert "href=" not in bajo
    # El único src posible es la imagen de datos incrustada.
    for src in re.findall(r'src="([^"]*)"', documento):
        assert src.startswith("data:image/png;base64,")
    nodos = _Nodos()
    nodos.feed(documento)
    assert "script" not in nodos.etiquetas
    assert not [nombre for nombre, _v in nodos.atributos
                if nombre.casefold().startswith("on")]


def test_p1_p2_ventana_html_habilitada_y_declarada():
    assert 'value="html">' in HTML
    assert 'value="html" disabled' not in HTML
    assert "HTML congelado" in HTML
    assert "sin ETLMaster y sin red, sin JavaScript" in HTML
    # Datos CSV/Excel construido desde G5: ya ninguna salida
    # se declara aún no ni va deshabilitada.
    assert HTML.count("Aún no: llegará en su grupo") == 0
    assert 'value="datos">' in HTML
    assert 'value="datos" disabled' not in HTML
    assert "Exportar HTML" in JS
    assert "Generando el HTML" in JS
    assert "exportar-html" in JS
    assert "Detalle como tabla de la muestra declarada" in JS
    assert "pie del archivo" in JS
    assert "AbortController" in JS
    assert __version__ == "0.11.159"
    assert 'version = "0.11.159"' in (
        RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.159" in HTML


def test_p5_p6_p14_html_cifras_foto_detalle_y_pie(entorno):
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    pantalla = servicio.recalcular_interaccion_dashboard(
        pid, _definicion_marzo(panel), ["arranque-medida"])
    assert pantalla["piezas"][0]["datos"]["valor"] == 10
    foto = servicio.componer_foto_exportacion(
        pid, panel["id"], definicion=_definicion_marzo(panel))
    documento, nombre, mime = _exportar(servicio, pid, panel)
    assert mime == "text/html; charset=utf-8"
    assert nombre.endswith("2026-12-18.html")
    assert documento.startswith("<!DOCTYPE html>")
    assert '<meta charset="utf-8">' in documento
    # Cifras de la foto = pantalla = cuenta a mano (10).
    assert "10 €" in documento
    assert "mar 2026" in documento
    assert "Sevilla" in documento
    # Recorte, cabecera y pie enteros.
    assert "Periodo: marzo de 2026" in documento
    assert "Provincia: Sevilla" in documento
    assert "Cruce puesto: canal = web" in documento
    assert "Procedencia y frescura" in documento
    assert "ventas.csv" in documento
    assert "Europe/Madrid" in documento
    assert "Documento congelado" in documento
    assert "actualizado ahora" not in documento.casefold()
    # Detalle tabla con total/muestra/suma declarados.
    assert "Detalle del recorte" in documento
    assert foto["detalle"]["declaracion"] in documento
    assert "Suma de" in documento and "10 €" in documento
    assert "<table>" in documento or "<table" in documento
    _sin_js_ni_red(documento)


def test_p4_personales_cero_e_incluir_confirmado_declara(entorno):
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    documento, nombre, _mime = _exportar(servicio, pid, panel)
    for secreto in SECRETOS_PERSONALES:
        assert secreto not in documento
        assert secreto not in nombre
    assert "Personales ocultados: cliente_nombre" in documento
    # Incluir expresamente: salen y el documento lo declara.
    documento2, _n2, _m2 = _exportar(
        servicio, pid, panel, incluir_personales=True)
    assert "Datos personales incluidos porque se pidió" in documento2
    assert "Persona Secreta2" in documento2
    _sin_js_ni_red(documento2)


def test_p3_datos_viejos_confirmando_y_aviso_impreso(entorno):
    servicio, _reloj = entorno
    pid, fuente_id, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    servicio.recargar_fuente(
        pid, fuente_id, "ventas.csv",
        CSV.replace(b"11111112C,10", b"11111112C,90"))
    with pytest.raises(ValueError, match="cambios sin ejecutar"):
        _exportar(servicio, pid, panel)
    documento, _n, _m = _exportar(
        servicio, pid, panel, confirmar_datos_viejos=True)
    assert "cambios sin ejecutar" in documento
    assert "Se exportó confirmando estos avisos" in documento
    # La cifra es la de la ejecución anterior (10), no la nueva (90).
    assert "10 €" in documento


def test_p8_p9_imagen_incrustada_invalida_y_sin_imagen(entorno):
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    documento, _n, _m = _exportar(servicio, pid, panel, imagenes=[
        {"pieza_id": "arranque-tendencia",
         "png_base64": base64.b64encode(_png_rgba()).decode()},
        {"pieza_id": "pieza-ajena",
         "png_base64": base64.b64encode(_png_rgba()).decode()},
        {"pieza_id": "arranque-medida",
         "png_base64": base64.b64encode(_png_rgba()).decode()},
    ])
    # Solo la del gráfico del panel, incrustada como datos.
    assert documento.count("data:image/png;base64,") == 1
    assert 'alt="Gráfico «' in documento
    _sin_js_ni_red(documento)
    # Imagen inválida o disfrazada: descartada declarada, leyenda va.
    for basura in (b"basura",
                   b"<svg onload=alert(1)>",
                   b"<script>alert(1)</script>"):
        documento2, _n2, _m2 = _exportar(
            servicio, pid, panel, imagenes=[
                {"pieza_id": "arranque-tendencia",
                 "png_base64": base64.b64encode(basura).decode()}])
        assert "data:image/png;base64," not in documento2
        assert "no se ha podido incrustar" in documento2
        assert "mar 2026" in documento2
        _sin_js_ni_red(documento2)
    # Sin imagen entregada: declaración y leyenda exacta.
    documento3, _n3, _m3 = _exportar(servicio, pid, panel)
    assert "Sin imagen de este gráfico en el documento" in documento3
    assert "Leyenda con valores" in documento3


def test_p13_valor_hostil_inerte(entorno):
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    definicion = _definicion_marzo(panel)
    hostil = ('<script>alert("x")</script> '
              '<img src=x onerror="alert(1)"> & "comillas"')
    definicion["piezas"].append({
        "id": "hostil", "tipo": "texto",
        "titulo": hostil,
        "posicion": {"x": 0, "y": 9, "ancho": 12, "alto": 2},
        "datos": {"texto": hostil + " https://ejemplo.invalid/x"},
        "opciones": {},
    })
    documento, _n, _m = _exportar(
        servicio, pid, panel, definicion=definicion,
        titulo='Título <script>alert(2)</script>')
    # Sale como texto escapado, nunca como etiqueta ni código.
    # La URL del contenido sale como texto inerte, nunca enlace
    # (corrección QA final2 0.11.157 P11, matriz G6).
    assert "&lt;script&gt;" in documento
    assert "&lt;img" in documento
    assert "onerror=&quot;" in documento
    assert "https://ejemplo.invalid/x" in documento
    assert "enlace omitido" not in documento
    _sin_js_ni_red(documento, url_dato_inerte=True)
    nodos = _Nodos()
    nodos.feed(documento)
    assert "script" not in nodos.etiquetas
    assert "img" not in nodos.etiquetas


def test_p10_p12_panel_entero_y_documento_no_ventana(entorno):
    servicio, _reloj = entorno
    pid, fuente_id, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    definicion = _definicion_marzo(panel)
    for indice in range(30):
        definicion["piezas"].append({
            "id": f"nota-{indice}", "tipo": "texto",
            "titulo": f"Nota {indice}",
            "posicion": {"x": 0, "y": 20 + indice, "ancho": 12,
                         "alto": 2},
            "datos": {"texto": f"Texto de la nota {indice} del panel."},
            "opciones": {},
        })
    documento, nombre, _m = _exportar(
        servicio, pid, panel, definicion=definicion)
    for indice in range(30):
        assert f"Texto de la nota {indice} del panel." in documento
    assert nombre == \
        "Tienda - Resumen de resultado - marzo de 2026 2026-12-18.html"
    # El ya generado no cambia; el nuevo cuenta la verdad nueva.
    servicio.recargar_fuente(
        pid, fuente_id, "ventas.csv",
        CSV.replace(b"11111112C,10", b"11111112C,90"))
    servicio.ejecutar_transformacion(pid)
    documento2, _n2, _m2 = _exportar(servicio, pid, panel)
    assert "90 €" in documento2
    assert "90 €" not in documento
    _sin_js_ni_red(documento)


def test_p15_titulo_vacio_y_largo(entorno):
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    with pytest.raises(ValueError, match="título"):
        _exportar(servicio, pid, panel, titulo="  ")
    with pytest.raises(ValueError, match="demasiado largo"):
        _exportar(servicio, pid, panel, titulo="x" * 161)
    # Emoji y chino sí caben en HTML UTF-8: no se rechazan.
    documento, _n, _m = _exportar(
        servicio, pid, panel, titulo="Marzo \U0001f600 \u4e2d\u6587")
    assert "\U0001f600" in documento and "\u4e2d\u6587" in documento


def test_texto_largo_y_tabla_entera(entorno):
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    definicion = _definicion_marzo(panel)
    largo = ("La venta de marzo se concentra en Sevilla y en el "
             "canal web, con el ticket medio estable y sin "
             "devoluciones registradas en el periodo puesto. ") * 6
    definicion["piezas"].append({
        "id": "conclusion", "tipo": "texto", "titulo": "Conclusión",
        "posicion": {"x": 0, "y": 9, "ancho": 12, "alto": 3},
        "datos": {"texto": largo.strip()}, "opciones": {},
    })
    definicion["piezas"].append({
        "id": "tabla-larga", "tipo": "tabla", "titulo": "Tabla larga",
        "posicion": {"x": 0, "y": 12, "ancho": 12, "alto": 3},
        "datos": {
            "avisos": [], "supuestos": [], "resumen": None,
            "cuentas": None, "cifra": None,
            "columnas": [{"nombre": "ciudad", "tipo": "texto"},
                         {"nombre": "importe", "tipo": "numero"}],
            "filas": [{"ciudad": f"Ciudad {i}", "importe": i}
                      for i in range(20)],
        },
        "opciones": {},
    })
    documento, _n, _m = _exportar(
        servicio, pid, panel, definicion=definicion)
    assert largo.strip() in documento
    # La tabla del panel va entera de la foto, sin tope de imagen.
    assert "Ciudad 0" in documento and "Ciudad 19" in documento


def test_p17_pieza_rota_manual_y_comparacion(entorno):
    servicio, _reloj = entorno
    pid, fuente_id, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    definicion = _definicion_marzo(panel)
    definicion["piezas"].append({
        "id": "rota", "tipo": "indicador", "titulo": "Pieza rota",
        "posicion": {"x": 0, "y": 9, "ancho": 4, "alto": 2},
        "datos": {},
        "opciones": {"arranque": {
            "rol": "indicador_medida",
            "salida_id": "salida-que-ya-no-esta",
            "medida": "importe"}},
    })
    documento, _n, _m = _exportar(
        servicio, pid, panel, definicion=definicion,
        confirmar_datos_viejos=True)
    assert "Pieza rota" in documento
    assert "Aviso:" in documento
    assert "10 €" in documento
    manual = servicio.crear_panel_dashboard(
        pid, nombre="Manual", definicion={
            "piezas": [{
                "id": "nota", "tipo": "texto", "titulo": "Nota",
                "posicion": {"x": 0, "y": 0, "ancho": 12, "alto": 2},
                "datos": {"texto": "Hola, documento."},
                "opciones": {},
            }],
            "filtros": [],
        })
    datos, _n2, _m2 = servicio.exportar_panel_html(
        pid, manual["id"], titulo="Manual de prueba")
    documento2 = datos.decode("utf-8")
    assert "Hola, documento." in documento2
    assert "no hay recorte único" in documento2
    assert "Procedencia y frescura" in documento2
    # Comparación contra foto histórica entera.
    guardado = servicio.guardar_panel_dashboard(
        pid, panel["id"], definicion=_definicion_marzo(panel))
    historica = servicio.guardar_foto_panel(pid, panel["id"])
    servicio.recargar_fuente(
        pid, fuente_id, "ventas.csv",
        CSV.replace(b"11111112C,10", b"11111112C,90"))
    servicio.ejecutar_transformacion(pid)
    datos3, _n3, _m3 = servicio.exportar_panel_html(
        pid, panel["id"], definicion=_definicion_marzo(guardado),
        titulo="Comparación marzo",
        foto_comparada_id=historica["id"])
    documento3 = datos3.decode("utf-8")
    assert "Comparación contra la foto histórica" in documento3
    assert "90 €" in documento3 and "10 €" in documento3
    assert "+80 €" in documento3
    assert "Recorte de hoy:" in documento3
    assert "Recorte de la foto:" in documento3


def test_escritor_directo_sin_foto_de_servicio():
    foto = {
        "proyecto": {"nombre": "P"}, "panel": {"nombre": "Panel"},
        "exportada_texto": "18/12/2026 11:00", "zona": "Europe/Madrid",
        "contexto": {"recorte_declarado": ["Sin filtro puesto"]},
        "alcance": {"tipo_panel": "arranque",
                    "declaracion": "Panel de arranque."},
        "piezas": [{
            "id": "t", "titulo": "Nota", "tipo": "texto",
            "posicion": {"ancho": 12}, "datos": {"texto": "Hola."},
            "cifra": None, "aviso_en_su_hueco": None,
            "procedencia": "Manual.", "declaracion": None,
        }],
        "detalle": {"declaracion": None, "filas": []},
        "salidas": [], "avisos_datos": [], "comparacion_foto": None,
        "personales": {"ocultadas": [], "incluidas": [],
                       "declaracion": "Sin personales.",
                       "criterio": ""},
        "limites": {"declaracion": ""},
        "declaracion_archivo_local": "Archivo local.",
    }
    documento = escribir_html_panel(
        deepcopy(foto), "Directo").decode("utf-8")
    assert "Hola." in documento
    _sin_js_ni_red(documento)


def test_api_exportar_html(entorno):
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    cliente = TestClient(crear_app(servicio))
    base = f"/api/proyectos/{pid}/dashboard/paneles/{panel['id']}"
    cuerpo = {"definicion": _definicion_marzo(panel)}
    respuesta = cliente.post(base + "/preparar-exportacion",
                             json=cuerpo)
    assert respuesta.status_code == 200
    assert respuesta.json()["personales"]["ocultadas"]
    respuesta = cliente.post(base + "/exportar-html", json={
        **cuerpo, "titulo": "Resumen marzo",
        "imagenes": [{"pieza_id": "arranque-tendencia",
                      "png_base64": base64.b64encode(
                          _png_rgba()).decode()}],
    })
    assert respuesta.status_code == 200
    assert respuesta.headers["content-type"].startswith("text/html")
    assert "2026-12-18.html" in respuesta.headers[
        "content-disposition"]
    assert respuesta.content.startswith(b"<!DOCTYPE html>")
    assert respuesta.content.count(b"data:image/png;base64,") == 1
    # Título vacío: 422 en llano, sin documento.
    respuesta = cliente.post(base + "/exportar-html",
                             json={**cuerpo, "titulo": ""})
    assert respuesta.status_code == 422
    assert "título" in respuesta.json()["detail"]
    assert "/exportar-html" in API


# -- Corrección 2 F5 (0.11.155): residual título PDF/PNG/HTML -------

def test_correccion2_titulo_personal_tapado_html(entorno):
    # Un valor personal escrito en el título no viaja en el HTML
    # (<title> ni <h1>) ni en el nombre de archivo, tampoco si es
    # de una fila fuera del recorte (enero) ni si el DNI va con
    # separadores.
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    documento, nombre, _m = _exportar(
        servicio, pid, panel, titulo="../Persona Secreta2 y Persona Secreta0 "
              "11.111.112-C secreta2@ejemplo.es /etc/passwd")
    for secreto in ("Persona Secreta", "11111112C",
                    "11.111.112-C", "secreta2@ejemplo.es"):
        assert secreto not in documento, secreto
        assert secreto not in nombre, secreto
    assert "dato personal oculto" in documento
    assert "dato personal oculto" in nombre
    assert nombre.endswith("2026-12-18.html")
    # Con inclusión confirmada el título no se tapa y se declara.
    documento, nombre, _m = _exportar(
        servicio, pid, panel, titulo="Persona Secreta2",
        incluir_personales=True)
    assert "Persona Secreta2" in documento
    assert "Persona Secreta2" in nombre
    assert "Datos personales incluidos" in documento
    # Sin definición viva (panel guardado) también se tapa: los
    # valores salen de la definición guardada del panel.
    datos, nombre, _m = servicio.exportar_panel_html(
        pid, panel["id"], titulo="Persona Secreta2")
    assert "Persona Secreta" not in datos.decode("utf-8")
    assert "Persona Secreta" not in nombre
    assert "dato personal oculto" in nombre
