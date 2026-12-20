"""F5 Grupo 2: ventana flotante A + PDF A4 apaisado con anexo.

Matriz 20 puntos (matriz-grupo2-f5.md): D3 A anexo muestra+total,
D4 A imagen ECharts del cliente y textos/cifras servidor desde la
foto G1, D7 datos viejos confirmando con aviso impreso, D2
personales listados y ocultos por defecto. Cuentas a mano de la
siembra G1: marzo Sevilla web = 10; marzo Sevilla = 30.
Sin PNG/HTML/CSV (G3-G5 declarados aún no), sin registro (G6),
sin tocar Programar.
"""
import base64
import json
import re
import struct
import zlib
from copy import deepcopy
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from etlmaster import __version__
from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.dashboard_exportacion_pdf import decodificar_png
from etlmaster.persistencia import crear_repositorio
from test_dashboard_f5_grupo1_foto_exportacion import (
    AHORA,
    CSV,
    SECRETOS_PERSONALES,
    _definicion_marzo,
    _proyecto,
)

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(
    encoding="utf-8")
API = (RAIZ / "src/etlmaster/api.py").read_text(encoding="utf-8")


@pytest.fixture()
def entorno(tmp_path):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/f5g2.db")
    reloj = {"ahora": AHORA}
    servicio = Servicio(
        repo, retencion_cargas=0, reloj=lambda: reloj["ahora"])
    yield servicio, reloj
    repo.cerrar()


def _png_rgba(ancho=40, alto=20, color=(14, 124, 134, 255)):
    """PNG RGBA como el de ECharts getDataURL (filtro 0 por fila)."""
    crudo = b"".join(
        b"\x00" + bytes(color) * ancho for _ in range(alto))

    def trozo(clase, cuerpo):
        return (struct.pack(">I", len(cuerpo)) + clase + cuerpo
                + struct.pack(">I", zlib.crc32(clase + cuerpo)
                              & 0xFFFFFFFF))

    return (b"\x89PNG\r\n\x1a\n"
            + trozo(b"IHDR", struct.pack(
                ">IIBBBBB", ancho, alto, 8, 6, 0, 0, 0))
            + trozo(b"IDAT", zlib.compress(crudo))
            + trozo(b"IEND", b""))


def _paginas_texto(pdf: bytes) -> list[str]:
    """Texto Tj por página, en orden, decodificado WinAnsi."""
    paginas = []
    for flujo in re.findall(rb"stream\n(.*?)endstream", pdf, re.S):
        if b" Tj" not in flujo:
            continue
        textos = []
        for bruto in re.findall(
                rb"\((?:\\.|[^()\\])*\) Tj", flujo):
            interior = bruto[1:-4]
            interior = interior.replace(b"\\(", b"(").replace(
                b"\\)", b")").replace(b"\\\\", b"\\")
            textos.append(interior.decode("cp1252"))
        paginas.append("\n".join(textos))
    return paginas


def _texto_pdf(pdf: bytes) -> str:
    return "\n".join(_paginas_texto(pdf))


def _exportar(servicio, pid, panel, definicion=None, **kwargs):
    kwargs.setdefault("titulo", "Resumen de resultado · marzo de 2026")
    return servicio.exportar_panel_pdf(
        pid, panel["id"],
        definicion=definicion or _definicion_marzo(panel), **kwargs)


def test_p1_p19_ventana_a_declarada_en_html_y_js():
    assert 'id="dashboard-exportar"' in HTML
    assert ">Exportar</button>" in HTML
    assert 'id="dialogo-exportar-panel"' in HTML
    assert "Exportar esta vista como documento" in HTML
    assert "PDF A4 apaisado + anexo de detalle" in HTML
    for formato in ("Imagen PNG", "HTML congelado",
                    "Datos CSV / Excel"):
        assert formato in HTML
    # Las cuatro salidas construidas (PNG G3, HTML G4, Datos
    # G5): ya ninguna se declara aún no ni finge.
    assert HTML.count("Aún no: llegará en su grupo") == 0
    assert 'value="datos" disabled' not in HTML
    assert 'id="exportar-titulo"' in HTML
    assert ">Exportar PDF</button>" in HTML
    assert ">Cancelar</button>" in HTML
    # Trabajando/cancelable, foco y Escape en el cliente.
    assert "Generando el PDF" in JS
    assert "AbortController" in JS
    assert "Cancelar la exportación" in JS
    assert "getDataURL" in JS
    assert "preparar-exportacion" in JS
    assert "exportar-pdf" in JS
    assert "#dialogo-exportar-panel" in JS  # en cerrarDialogos
    assert __version__ == "0.11.263"
    assert 'version = "0.11.263"' in (
        RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.263" in HTML


def test_p2_preparar_declara_sin_entregar_documento(entorno):
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    datos = servicio.preparar_exportacion_panel(
        pid, panel["id"], definicion=_definicion_marzo(panel))
    assert datos["titulo_sugerido"] == \
        "Resumen de resultado · marzo de 2026"
    assert datos["recorte_declarado"] == [
        "Periodo: marzo de 2026", "Provincia: Sevilla",
        "Cruce puesto: canal = web",
        "En este archivo el cruce «canal = web» filtra también "
        "la pieza de la que nace: sale solo con ese valor, sin "
        "los demás."]
    assert datos["personales"]["ocultadas"] == [
        "cliente_nombre", "cliente_email", "dni"]
    assert datos["salidas"][0]["fuentes"][0]["nombre"] == "ventas.csv"
    assert datos["detalle"]["total_filas"] == 1
    assert datos["avisos_datos"] == []
    # Preparar no entrega cifras de piezas ni valores personales.
    assert "piezas" not in datos
    texto = json.dumps(datos, ensure_ascii=False)
    for secreto in SECRETOS_PERSONALES:
        assert secreto not in texto


def test_p5_p6_p10_pdf_resumen_anexo_y_pie(entorno):
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    # Pantalla y foto dicen 10; el PDF dice lo mismo, sin recalcular.
    pantalla = servicio.recalcular_interaccion_dashboard(
        pid, _definicion_marzo(panel), ["arranque-medida"])
    assert pantalla["piezas"][0]["datos"]["valor"] == 10
    pdf, nombre, mime = _exportar(servicio, pid, panel)
    assert mime == "application/pdf"
    assert pdf.startswith(b"%PDF-1.4")
    assert b"/MediaBox [0 0 841.89 595.28]" in pdf  # A4 apaisado
    paginas = _paginas_texto(pdf)
    assert len(paginas) >= 2
    resumen = paginas[0]
    # Panel típico: resumen en la primera página, entero.
    for esperado in ("¿Cuánto importe en total?", "10 €",
                     "¿Cuántas filas?", "¿Cómo va importe en el tiempo?",
                     "Leyenda con valores:", "mar 2026: 10",
                     "Sevilla: 10", "¿Algo que avisar?",
                     "Recorte puesto: Periodo: marzo de 2026"):
        assert esperado in resumen, esperado
    texto = _texto_pdf(pdf)
    assert "Anexo de detalle" in texto
    assert "Detalle del recorte" in texto
    assert "Suma de importe sobre todas las filas filtradas: 10 €." \
        in texto
    assert "2026-03-05" in texto
    assert "Cifras exactas de los gráficos" in texto
    # Pie procedencia/frescura/recorte en cada página.
    for indice, pagina in enumerate(paginas, start=1):
        assert "Procedencia y frescura:" in pagina
        assert "ventas.csv" in pagina
        assert "Recorte: Periodo: marzo de 2026" in pagina
        assert f"Página {indice} de {len(paginas)}" in pagina
    assert "actualizado ahora" not in texto.casefold()
    assert "http://" not in texto and "https://" not in texto
    assert b"http://" not in pdf and b"https://" not in pdf
    assert nombre.endswith("2026-12-18.pdf")


def test_p4_personales_cero_e_incluir_confirmado_declara(entorno):
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    pdf, nombre, _mime = _exportar(servicio, pid, panel)
    texto = _texto_pdf(pdf)
    for secreto in SECRETOS_PERSONALES:
        assert secreto not in texto
        assert secreto.encode() not in pdf
        assert secreto not in nombre
    assert "Columnas personales ocultadas: cliente_nombre" in texto
    # Incluir expresamente: entran y el documento lo declara.
    pdf2, _n2, _m2 = _exportar(
        servicio, pid, panel, incluir_personales=True)
    texto2 = _texto_pdf(pdf2)
    assert "incluidas porque se pidió expresamente" in texto2
    assert "Persona Secreta2" in texto2
    assert "secreta2@ejemplo.es" in texto2


def test_p3_datos_viejos_confirmando_y_aviso_impreso(entorno):
    servicio, _reloj = entorno
    pid, fuente_id, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    servicio.recargar_fuente(
        pid, fuente_id, "ventas.csv",
        CSV.replace(b"11111112C,10", b"11111112C,90"))
    datos = servicio.preparar_exportacion_panel(
        pid, panel["id"], definicion=_definicion_marzo(panel))
    assert any("cambios sin ejecutar" in aviso
               for aviso in datos["avisos_datos"])
    with pytest.raises(ValueError, match="cambios sin ejecutar"):
        _exportar(servicio, pid, panel)
    pdf, _n, _m = _exportar(
        servicio, pid, panel, confirmar_datos_viejos=True)
    texto = _texto_pdf(pdf)
    assert "Aviso de datos:" in texto
    assert "cambios sin ejecutar" in texto
    # La cifra es la de la ejecución anterior (10), no la nueva (90).
    assert "10 €" in _paginas_texto(pdf)[0]


def test_p7_p8_imagen_cliente_valida_invalida_y_sin_imagen(entorno):
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    png = _png_rgba()
    assert decodificar_png(png)[:2] == (40, 20)
    assert decodificar_png(b"no es png") is None
    pdf, _n, _m = _exportar(servicio, pid, panel, imagenes=[
        {"pieza_id": "arranque-tendencia",
         "png_base64": base64.b64encode(png).decode()},
        {"pieza_id": "arranque-desglose",
         "png_base64": "data:image/png;base64,"
         + base64.b64encode(png).decode()},
        {"pieza_id": "pieza-ajena",
         "png_base64": base64.b64encode(png).decode()},
        {"pieza_id": "arranque-medida",
         "png_base64": base64.b64encode(png).decode()},
    ])
    # Solo las dos piezas gráfico del panel incrustan imagen.
    assert pdf.count(b"/Subtype /Image") == 2
    assert "Sin imagen de este gráfico" not in _texto_pdf(pdf)
    # Imagen inválida: se descarta declarada, cifras exactas van.
    pdf2, _n2, _m2 = _exportar(servicio, pid, panel, imagenes=[
        {"pieza_id": "arranque-tendencia",
         "png_base64": base64.b64encode(b"basura").decode()},
    ])
    texto2 = _texto_pdf(pdf2)
    assert pdf2.count(b"/Subtype /Image") == 0
    assert "no se ha podido incrustar" in texto2
    assert "mar 2026: 10" in texto2
    # Sin imagen entregada: declaración y tabla exacta en anexo.
    pdf3, _n3, _m3 = _exportar(servicio, pid, panel)
    texto3 = _texto_pdf(pdf3)
    assert "Sin imagen de este gráfico en el documento" in texto3
    assert "Cifras exactas de los gráficos" in texto3


def test_p9_anexo_muestra_mayor_que_total_declarado(entorno):
    servicio, _reloj = entorno
    filas = [b"fecha,canal,importe"]
    for indice in range(300):
        filas.append(f"2026-03-{(indice % 28) + 1:02d},web,2".encode())
    for mes in ("01", "02", "04", "05", "06"):
        filas.append(f"2026-{mes}-15,web,2".encode())
    pid, _f, _s = _proyecto(servicio, b"\n".join(filas) + b"\n")
    panel = servicio.crear_panel_arranque(pid)
    definicion = deepcopy(panel["definicion"])
    for filtro in definicion["filtros"]:
        receta = (filtro.get("opciones") or {}).get("arranque") or {}
        if receta.get("rol") == "filtro_periodo":
            filtro["datos"]["seleccion"] = "2026-03"
    pdf, _n, _m = servicio.exportar_panel_pdf(
        pid, panel["id"], definicion=definicion,
        titulo="Marzo entero")
    texto = _texto_pdf(pdf)
    # Marzo: 300 filas de 2 = 600; muestra 100 declarada, no el todo.
    assert "600" in _paginas_texto(pdf)[0]
    assert "100 de 300 filas" in texto
    assert "muestra declarada: no es el todo" in texto
    assert "Suma de importe sobre todas las filas filtradas: 600" \
        in texto


def test_p11_p12_documento_no_ventana_y_nombre_con_fecha(entorno):
    servicio, _reloj = entorno
    pid, fuente_id, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    pdf, nombre, _m = _exportar(servicio, pid, panel)
    assert nombre == \
        "Tienda - Resumen de resultado - marzo de 2026 2026-12-18.pdf"
    servicio.recargar_fuente(
        pid, fuente_id, "ventas.csv",
        CSV.replace(b"11111112C,10", b"11111112C,90"))
    servicio.ejecutar_transformacion(pid)
    assert "10 €" in _paginas_texto(pdf)[0]  # el ya generado no cambia
    pdf2, _n2, _m2 = _exportar(servicio, pid, panel)
    assert "90 €" in _paginas_texto(pdf2)[0]
    with pytest.raises(ValueError, match="título"):
        _exportar(servicio, pid, panel, titulo="  ")
    with pytest.raises(ValueError, match="demasiado largo"):
        _exportar(servicio, pid, panel, titulo="x" * 161)


def test_p14_p15_winansi_rechaza_en_llano(entorno):
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    definicion = _definicion_marzo(panel)
    definicion["piezas"].append({
        "id": "nota-emoji", "tipo": "texto", "titulo": "Nota",
        "posicion": {"x": 0, "y": 9, "ancho": 4, "alto": 2},
        "datos": {"texto": "Ventas \U0001f600 de marzo."},
        "opciones": {},
    })
    with pytest.raises(ValueError, match="fuente del PDF"):
        _exportar(servicio, pid, panel, definicion=definicion)
    with pytest.raises(ValueError, match="título del documento"):
        _exportar(servicio, pid, panel, titulo="Marzo \u4e2d\u6587")
    # Los símbolos conocidos de la foto se dicen en llano, no rompen
    # ni salen como «?» suelto (los títulos sí acaban en «?»).
    pdf, _n, _m = _exportar(servicio, pid, panel)
    assert "\n?\n" not in _texto_pdf(pdf)
    assert "Correcto:" in _texto_pdf(pdf) or \
        "Ejecutado y al día" in _texto_pdf(pdf)


def test_p16_texto_largo_entero_sin_truncar(entorno):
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
    pdf, _n, _m = _exportar(servicio, pid, panel, definicion=definicion)
    texto = " ".join(_texto_pdf(pdf).split())
    assert " ".join(largo.split()) in texto


def test_p17_pieza_rota_y_panel_manual(entorno):
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio)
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
    pdf, _n, _m = _exportar(
        servicio, pid, panel, definicion=definicion,
        confirmar_datos_viejos=True)
    texto = _texto_pdf(pdf)
    assert "Pieza rota" in texto
    assert "Aviso:" in texto
    assert "10 €" in _paginas_texto(pdf)[0]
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
    pdf2, _n2, _m2 = servicio.exportar_panel_pdf(
        pid, manual["id"], titulo="Manual de prueba")
    texto2 = _texto_pdf(pdf2)
    assert "Hola, documento." in texto2
    assert "no hay recorte único" in texto2
    assert "Procedencia y frescura:" in texto2


def test_p18_comparacion_foto_historica_en_pdf(entorno):
    servicio, _reloj = entorno
    pid, fuente_id, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    guardado = servicio.guardar_panel_dashboard(
        pid, panel["id"], definicion=_definicion_marzo(panel))
    historica = servicio.guardar_foto_panel(pid, panel["id"])
    servicio.recargar_fuente(
        pid, fuente_id, "ventas.csv",
        CSV.replace(b"11111112C,10", b"11111112C,90"))
    servicio.ejecutar_transformacion(pid)
    pdf, _n, _m = servicio.exportar_panel_pdf(
        pid, panel["id"], definicion=_definicion_marzo(guardado),
        titulo="Comparación marzo",
        foto_comparada_id=historica["id"])
    texto = _texto_pdf(pdf)
    assert "Comparación contra la foto histórica" in texto
    assert "90 €" in texto and "10 €" in texto
    assert "+80 €" in texto


def test_api_preparar_y_exportar_pdf(entorno):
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
    respuesta = cliente.post(base + "/exportar-pdf", json={
        **cuerpo, "titulo": "Resumen marzo",
        "imagenes": [{"pieza_id": "arranque-tendencia",
                      "png_base64": base64.b64encode(
                          _png_rgba()).decode()}],
    })
    assert respuesta.status_code == 200
    assert respuesta.headers["content-type"].startswith(
        "application/pdf")
    assert "2026-12-18.pdf" in respuesta.headers[
        "content-disposition"]
    assert respuesta.content.startswith(b"%PDF-")
    assert respuesta.content.count(b"/Subtype /Image") == 1
    # Título vacío: 422 en llano, sin documento.
    respuesta = cliente.post(base + "/exportar-pdf",
                             json={**cuerpo, "titulo": ""})
    assert respuesta.status_code == 422
    assert "título" in respuesta.json()["detail"]
    assert "/preparar-exportacion" in API
    assert "/exportar-pdf" in API


# -- Corrección 2 F5 (0.11.155): residual título PDF/PNG/HTML -------

def test_correccion2_titulo_personal_tapado_pdf(entorno):
    # Un valor personal escrito en el título no viaja en el PDF ni
    # en el nombre de archivo, tampoco si es de una fila fuera del
    # recorte (enero) ni si el DNI va con separadores.
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    datos, nombre, _m = _exportar(
        servicio, pid, panel, titulo="../Persona Secreta2 y Persona Secreta0 "
              "11.111.112-C secreta2@ejemplo.es /etc/passwd")
    texto = _texto_pdf(datos)
    for secreto in ("Persona Secreta", "11111112C",
                    "11.111.112-C", "secreta2@ejemplo.es"):
        assert secreto not in texto, secreto
        assert secreto.encode() not in datos, secreto
        assert secreto not in nombre, secreto
    assert "dato personal oculto" in texto
    assert "dato personal oculto" in nombre
    assert nombre.endswith("2026-12-18.pdf")
    # Con inclusión confirmada el título no se tapa y se declara.
    datos, nombre, _m = _exportar(
        servicio, pid, panel, titulo="Persona Secreta2",
        incluir_personales=True)
    texto = _texto_pdf(datos)
    assert "Persona Secreta2" in texto
    assert "Persona Secreta2" in nombre
    assert "incluidas porque se pidió expresamente" in texto


# -- Corrección QA entera 3 F5 (0.11.162): menos tipográfico ------
# G2-6/G2-14/G3-6/G3-15: la alerta que genera la app («Caída
# fuerte de importe: −98 %», U+2212) bloqueaba PDF y PNG pidiendo
# cambiar un carácter que el usuario no tecleó. Se traduce en el
# borde de exportación; emoji/chino sembrado sigue rechazado.

_CSV_CAIDA = (
    b"fecha,canal,provincia,importe\n"
    + b"2026-03-15,web,Sevilla,11.67\n" * 30   # marzo: 350,10
    + b"2026-04-15,web,Sevilla,0.23\n" * 30)   # abril: 6,90 (-98 %)


def test_qa_entera3_alerta_generada_exporta_pdf_y_png(entorno):
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio, csv=_CSV_CAIDA)
    panel = servicio.crear_panel_arranque(pid)
    # La foto G1 lleva el texto generado tal cual, con U+2212.
    foto = servicio.componer_foto_exportacion(pid, panel["id"])
    alerta = next(p for p in foto["piezas"]
                  if p["id"] == "arranque-alertas")
    assert "Caída fuerte de importe: −98 %" in alerta["datos"]["mensaje"]
    # PDF: sale y la cifra se lee con guion normal.
    pdf, _n, _m = servicio.exportar_panel_pdf(
        pid, panel["id"], titulo="Resumen de abril")
    texto = _texto_pdf(pdf)
    assert "Caída fuerte de importe: -98 %" in texto
    assert "−" not in texto
    # PNG: sale (misma tabla compartida) y es un PNG de verdad.
    png, _n, _m = servicio.exportar_panel_png(
        pid, panel["id"], titulo="Resumen de abril")
    assert png.startswith(b"\x89PNG\r\n\x1a\n") and len(png) > 10_000
    # HTML y CSV no cambian: el U+2212 viaja intacto en UTF-8.
    html, _n, _m = servicio.exportar_panel_html(
        pid, panel["id"], titulo="Resumen de abril")
    assert "−98 %".encode() in html
    csv, _n, _m = servicio.exportar_panel_datos(
        pid, panel["id"], titulo="Resumen de abril",
        formato_datos="csv")
    # El CSV lleva las filas del recorte (abril), no la alerta.
    assert csv.decode("utf-8-sig").count("0,23") == 30
    xlsx, _n, _m = servicio.exportar_panel_datos(
        pid, panel["id"], titulo="Resumen de abril",
        formato_datos="xlsx")
    assert xlsx.startswith(b"PK")


def test_qa_entera3_emoji_chino_usuario_sigue_rechazado(entorno):
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio, csv=_CSV_CAIDA)
    panel = servicio.crear_panel_arranque(pid)
    definicion = deepcopy(panel["definicion"])
    definicion["piezas"].append({
        "id": "nota-emoji", "tipo": "texto", "titulo": "Nota",
        "posicion": {"x": 0, "y": 9, "ancho": 4, "alto": 2},
        "datos": {"texto": "Ventas \U0001f600 y \u4e2d\u6587."},
        "opciones": {},
    })
    for exportar in (servicio.exportar_panel_pdf,
                     servicio.exportar_panel_png):
        with pytest.raises(ValueError, match="no puede escribir"):
            exportar(pid, panel["id"], titulo="Resumen de abril",
                     definicion=definicion)


def test_qa_entera3_simbolos_generados_se_dicen_en_llano():
    # Vecinos de la misma raíz: iconos de estado de la procedencia
    # y flechas, traducidos en el borde; sin traducción conocida,
    # rechazo llano como siempre.
    from etlmaster.dashboard_exportacion_pdf import _llano
    assert _llano("Caída: −98 %", "la alerta") == "Caída: -98 %"
    assert _llano("✕ Error en la última ejecución", "la procedencia") \
        == "Error: Error en la última ejecución"
    assert _llano("○ Sin ejecutar todavía", "la procedencia") \
        == "Sin ejecutar todavía"
    assert _llano("■ Ejecución detenida", "la procedencia") \
        == "Ejecución detenida"
    assert _llano("↑ 5 y ↓ 3", "un resumen") == "sube 5 y baja 3"
    # Lo que ya salía bien en cp1252 no se toca (× ya se decía x).
    assert _llano("«Sevilla» — 1.250 €… ¿vale? ×2 · ñ", "una nota") \
        == "«Sevilla» — 1.250 €… ¿vale? x2 · ñ"
    with pytest.raises(ValueError, match="no puede escribir"):
        _llano("Ventas \U0001f600", "una nota")
