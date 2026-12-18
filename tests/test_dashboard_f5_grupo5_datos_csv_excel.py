"""F5 Grupo 5: datos CSV/Excel del detalle visible (D3 A).

Matriz 18 puntos (matriz-grupo5-f5.md): todas las filas del
recorte hasta el límite declarado de 100.000, desde la foto G1 y
el mismo camino que bajar al detalle en pantalla, ventana A con
la cuarta salida habilitada y elección CSV/Excel dentro, D2
personales ocultos y listados, D7 datos viejos confirmando,
declaración dentro del archivo (líneas # en CSV, hoja
«Procedencia» en Excel), columnas tipadas y fórmula inerte.
Cuentas a mano de la siembra G1: marzo Sevilla web = 10. Sin
registro (G6), sin tocar Programar.
"""
import csv
import io
from copy import deepcopy
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from etlmaster import __version__
from etlmaster import aplicacion as aplicacion_mod
from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.dashboard_exportacion_datos import (
    LIMITE_FILAS_DATOS,
    escribir_csv_panel,
    escribir_xlsx_panel,
)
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


@pytest.fixture()
def entorno(tmp_path):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/f5g5.db")
    reloj = {"ahora": AHORA}
    servicio = Servicio(
        repo, retencion_cargas=0, reloj=lambda: reloj["ahora"])
    yield servicio, reloj
    repo.cerrar()


def _exportar(servicio, pid, panel, formato="csv", definicion=None,
              **kwargs):
    kwargs.setdefault("titulo", "Resumen de resultado · marzo de 2026")
    return servicio.exportar_panel_datos(
        pid, panel["id"], formato_datos=formato,
        definicion=definicion or _definicion_marzo(panel), **kwargs)


def _leer_csv(datos: bytes):
    """Declaración # y filas de datos, como las leería una herramienta."""
    texto = datos.decode("utf-8-sig")
    declaracion, filas = [], []
    for fila in csv.reader(io.StringIO(texto), delimiter=";"):
        if fila and fila[0].startswith("# "):
            declaracion.append(fila[0][2:])
        elif fila:
            filas.append(fila)
    return declaracion, filas


def _leer_xlsx(datos: bytes):
    libro = load_workbook(io.BytesIO(datos))
    hojas = {}
    for hoja in libro.worksheets:
        hojas[hoja.title] = [
            [celda.value for celda in fila]
            for fila in hoja.iter_rows()]
    return libro, hojas


def test_p1_p2_ventana_datos_habilitada_y_declarada(entorno):
    assert 'value="datos">' in HTML
    assert 'value="datos" disabled' not in HTML
    assert "Datos CSV / Excel" in HTML
    assert "detalle completo filtrado" in HTML
    assert "100.000" in HTML
    assert HTML.count("Aún no: llegará en su grupo") == 0
    assert "Exportar CSV" in JS and "Exportar Excel" in JS
    assert "exportar-datos-formato" in JS
    assert "Generando el CSV" in JS and "Generando el Excel" in JS
    assert "exportar-datos" in JS
    assert "Detalle completo filtrado" in JS or \
        "detalle completo filtrado" in JS
    assert "AbortController" in JS
    assert __version__ == "0.11.152"
    assert 'version = "0.11.152"' in (
        RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.152" in HTML
    # Preparación declara filas/total/límite antes de exportar.
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    preparacion = servicio.preparar_exportacion_panel(
        pid, panel["id"], definicion=_definicion_marzo(panel))
    datos = preparacion["detalle_datos"]
    assert datos["disponible"] is True
    assert datos["filas_que_saldran"] == 1
    assert datos["total_filas"] == 1
    assert datos["total_salida"] == 8
    assert datos["limite"] == LIMITE_FILAS_DATOS == 100_000
    assert datos["acotado_por_limite"] is False
    assert "1 filas del recorte" in datos["declaracion"]


def test_p5_p6_p11_csv_filas_recorte_suma_y_declaracion(entorno):
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    pantalla = servicio.recalcular_interaccion_dashboard(
        pid, _definicion_marzo(panel), ["arranque-medida"])
    assert pantalla["piezas"][0]["datos"]["valor"] == 10
    foto = servicio.componer_foto_exportacion(
        pid, panel["id"], definicion=_definicion_marzo(panel))
    assert foto["detalle"]["total_filas"] == 1
    datos, nombre, mime = _exportar(servicio, pid, panel, "csv")
    assert mime == "text/csv; charset=utf-8"
    assert nombre.endswith("2026-12-18.csv")
    assert datos.startswith(b"\xef\xbb\xbf")  # BOM para Excel
    declaracion, filas = _leer_csv(datos)
    texto = "\n".join(declaracion)
    assert filas[0] == ["fecha", "canal", "provincia", "importe"]
    assert filas[1:] == [["2026-03-05", "web", "Sevilla", "10"]]
    # Suma del CSV cuadra con indicador y cuenta a mano.
    assert sum(float(f[3].replace(",", ".")) for f in filas[1:]) == 10
    assert "Periodo: marzo de 2026" in texto
    assert "Provincia: Sevilla" in texto
    assert "Cruce puesto: canal = web" in texto
    assert "salen 1 de 1 filas del recorte" in texto
    assert "todas las del recorte" in texto
    assert "límite declarado de 100.000" in texto
    assert "La salida entera tiene 8 filas" in texto
    assert "deja fuera 7" in texto
    assert "Suma de importe" in texto and "10 €" in texto
    assert "Procedencia y frescura" in texto
    assert "ventas.csv" in texto
    assert "Europe/Madrid" in texto
    assert "actualizado ahora" not in texto.casefold()
    assert "http://" not in texto and "https://" not in texto


def test_p5_p7_p11_excel_celda_a_celda_y_procedencia(entorno):
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    datos, nombre, mime = _exportar(servicio, pid, panel, "xlsx")
    assert mime.startswith("application/vnd.openxmlformats")
    assert nombre.endswith("2026-12-18.xlsx")
    libro, hojas = _leer_xlsx(datos)
    assert libro.sheetnames == ["Datos", "Procedencia"]
    assert hojas["Datos"][0] == [
        "fecha", "canal", "provincia", "importe"]
    fila = hojas["Datos"][1]
    assert str(fila[0].date()) == "2026-03-05"  # fecha real
    assert fila[1:] == ["web", "Sevilla", 10]
    assert isinstance(fila[3], int)  # celda numérica operable
    hoja = libro["Datos"]
    assert hoja.freeze_panes == "A2"
    assert hoja["A1"].font.bold
    assert not [c for f in hoja.iter_rows() for c in f
                if c.data_type == "f"]
    procedencia = "\n".join(
        str(f[0]) for f in hojas["Procedencia"] if f and f[0])
    assert "Periodo: marzo de 2026" in procedencia
    assert "salen 1 de 1 filas del recorte" in procedencia
    assert "Suma de importe" in procedencia and "10 €" in procedencia
    assert "Procedencia y frescura" in procedencia
    assert "ventas.csv" in procedencia


def test_p4_personales_cero_e_incluir_confirmado_declara(entorno):
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    for formato in ("csv", "xlsx"):
        datos, nombre, _m = _exportar(servicio, pid, panel, formato)
        for secreto in SECRETOS_PERSONALES:
            assert secreto.encode() not in datos
            assert secreto not in nombre
        if formato == "csv":
            declaracion, filas = _leer_csv(datos)
            assert "cliente_nombre" not in filas[0]
            assert "Columnas personales ocultadas: cliente_nombre" in \
                "\n".join(declaracion)
    # Incluir expresamente: salen y el archivo lo declara.
    datos, _n, _m = _exportar(
        servicio, pid, panel, "csv", incluir_personales=True)
    declaracion, filas = _leer_csv(datos)
    assert "cliente_nombre" in filas[0]
    assert "Persona Secreta2" in datos.decode("utf-8-sig")
    assert "Datos personales incluidos porque se pidió" in \
        "\n".join(declaracion)


def test_p3_datos_viejos_confirmando_y_aviso_en_archivo(entorno):
    servicio, _reloj = entorno
    pid, fuente_id, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    servicio.recargar_fuente(
        pid, fuente_id, "ventas.csv",
        CSV.replace(b"11111112C,10", b"11111112C,90"))
    with pytest.raises(ValueError, match="cambios sin ejecutar"):
        _exportar(servicio, pid, panel, "csv")
    for formato in ("csv", "xlsx"):
        datos, _n, _m = _exportar(
            servicio, pid, panel, formato,
            confirmar_datos_viejos=True)
        if formato == "csv":
            declaracion, filas = _leer_csv(datos)
            texto = "\n".join(declaracion)
            # La fila es la de la ejecución anterior (10), no 90.
            assert filas[1][3] == "10"
        else:
            _libro, hojas = _leer_xlsx(datos)
            texto = "\n".join(
                str(f[0]) for f in hojas["Procedencia"] if f and f[0])
            assert hojas["Datos"][1][3] == 10
        assert "cambios sin ejecutar" in texto
        assert "Se exportó confirmando estos avisos" in texto


def _csv_muchas(n=300):
    filas = [b"fecha,canal,provincia,cliente_nombre,importe"]
    for i in range(n):
        filas.append(
            f"2026-03-{(i % 28) + 1:02d},web,Sevilla,"
            f"Persona Secreta{i},1".encode())
    filas.append(b"2026-03-05,tienda,Sevilla,Persona SecretaX,50")
    filas.append(b"2026-02-05,web,Sevilla,Persona SecretaY,50")
    filas.append(b"2026-04-05,web,Sevilla,Persona SecretaZ,50")
    for i in range(10):
        filas.append(
            f"2026-03-05,web,Malaga,Persona SecretaM{i},50".encode())
    return b"\n".join(filas) + b"\n"


def test_p8_completo_mas_que_la_muestra_de_la_foto(entorno):
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio, _csv_muchas(300))
    panel = servicio.crear_panel_arranque(pid)
    foto = servicio.componer_foto_exportacion(
        pid, panel["id"], definicion=_definicion_marzo(panel))
    assert foto["detalle"]["total_filas"] == 300
    assert foto["detalle"]["mostradas"] == 100  # muestra de la foto
    datos, _n, _m = _exportar(servicio, pid, panel, "csv")
    declaracion, filas = _leer_csv(datos)
    assert len(filas) == 301  # cabecera + 300, no 100 ni 200
    assert sum(float(f[3]) for f in filas[1:]) == 300
    assert "salen 300 de 300 filas" in "\n".join(declaracion)
    datos_x, _n2, _m2 = _exportar(servicio, pid, panel, "xlsx")
    _libro, hojas = _leer_xlsx(datos_x)
    assert len(hojas["Datos"]) == 301
    assert sum(f[3] for f in hojas["Datos"][1:]) == 300


def test_p9_limite_declarado_nunca_corte_silencioso(
        entorno, monkeypatch):
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio, _csv_muchas(300))
    panel = servicio.crear_panel_arranque(pid)
    # Misma regla D3 con límite reducido para la prueba.
    monkeypatch.setattr(aplicacion_mod, "LIMITE_FILAS_DATOS", 5)
    preparacion = servicio.preparar_exportacion_panel(
        pid, panel["id"], definicion=_definicion_marzo(panel))
    assert preparacion["detalle_datos"]["acotado_por_limite"] is True
    assert preparacion["detalle_datos"]["filas_que_saldran"] == 5
    datos, _n, _m = _exportar(servicio, pid, panel, "csv")
    declaracion, filas = _leer_csv(datos)
    assert len(filas) == 6  # cabecera + 5
    texto = "\n".join(declaracion)
    assert "salen 5 de 300 filas del recorte" in texto
    assert "quedan fuera 295 filas por ese límite" in texto
    assert "No es el recorte entero" in texto
    assert "Suma de importe sobre todas las filas filtradas" in texto
    assert "300 €" in texto
    assert "Suma de importe sobre las 5 filas exportadas: 5 €" in texto
    # Exactamente el límite: sale entero y se declara completo.
    monkeypatch.setattr(aplicacion_mod, "LIMITE_FILAS_DATOS", 300)
    datos2, _n2, _m2 = _exportar(servicio, pid, panel, "csv")
    declaracion2, filas2 = _leer_csv(datos2)
    assert len(filas2) == 301
    assert "todas las del recorte" in "\n".join(declaracion2)


def test_p10_salida_no_completa_declarada():
    # Escritor y preparación directos con salida no completa:
    # salen las guardadas y el total real no se finge.
    declarado = Servicio._detalle_datos_declarado({
        "pieza_id": "arranque-detalle", "total_filas": 40,
        "total_salida": 60000, "completo": False,
        "filas_guardadas": 1000,
    })
    assert declarado["disponible"] is True
    assert "sobre lo guardado" in declarado["declaracion"]
    assert "60.000" in declarado["declaracion"]
    assert "no se finge" in declarado["declaracion"]
    foto = {
        "proyecto": {"nombre": "P"}, "panel": {"nombre": "Panel"},
        "exportada_texto": "18/12/2026 11:00", "zona": "Europe/Madrid",
        "contexto": {"recorte_declarado": ["Sin filtro puesto"]},
        "alcance": {"tipo_panel": "arranque", "declaracion": ""},
        "salidas": [], "avisos_datos": [], "comparacion_foto": None,
        "personales": {"ocultadas": [], "incluidas": [],
                       "declaracion": "Sin personales.",
                       "criterio": ""},
        "declaracion_archivo_local": "Archivo local.",
    }
    detalle = {
        "columnas": [{"nombre": "importe", "tipo": "numero"}],
        "filas": [{"importe": 1}, {"importe": 2}],
        "total_filas": 2, "exportadas": 2,
        "limite": LIMITE_FILAS_DATOS, "completo": False,
        "total_salida": 60000, "filas_guardadas": 1000,
        "filas_fuera_del_recorte": None,
        "medida": "importe", "medida_llana": "importe",
        "suma_medida": 3, "suma_exportada": 3, "formato": "moneda",
    }
    declaracion, filas = _leer_csv(
        escribir_csv_panel(deepcopy(foto), "Directo", detalle))
    texto = "\n".join(declaracion)
    assert "solo se guarda una muestra de 1.000 filas" in texto
    assert "60.000 filas reales" in texto
    assert "total real del recorte no se finge" in texto
    assert filas[1:] == [["1"], ["2"]]
    _libro, hojas = _leer_xlsx(
        escribir_xlsx_panel(deepcopy(foto), "Directo", detalle))
    assert "60.000" in "\n".join(
        str(f[0]) for f in hojas["Procedencia"] if f and f[0])


def test_p12_p13_hostil_formula_tipos_y_huecos(entorno):
    servicio, _reloj = entorno
    csv_tipos = (
        "fecha,canal,provincia,nota,importe,descuento,activo\n"
        '2026-03-05,web,Sevilla,"=HYPERLINK(""http://malo"")",'
        '"10,50","28,5 %",sí\n'
        '2026-03-06,web,Sevilla,"<script>alert(1)</script>; '
        'con ""comillas""",20,10 %,no\n'
        "2026-03-07,web,Sevilla,emoji 😀 chino 中文,,,\n"
        "2026-02-07,web,Sevilla,fuera de marzo,99,10 %,sí\n"
        "2026-04-07,web,Sevilla,fuera de marzo,99,10 %,sí\n"
    ).encode()
    pid, _f, _s = _proyecto(servicio, csv_tipos)
    panel = servicio.crear_panel_arranque(pid)
    definicion = _definicion_marzo(panel, provincia=False, cruce=False)
    datos, _n, _m = _exportar(
        servicio, pid, panel, "csv", definicion=definicion)
    texto = datos.decode("utf-8-sig")
    declaracion, filas = _leer_csv(datos)
    notas = [f[3] for f in filas[1:]]
    # Fórmula inerte con apóstrofo; hostil entero como texto.
    assert notas[0].startswith("'=HYPERLINK")
    assert '<script>alert(1)</script>; con "comillas"' in notas
    assert "emoji 😀 chino 中文" in notas
    assert "http://malo" in texto  # es dato del usuario, inerte
    assert "http://" not in "\n".join(declaracion)
    datos_x, _n2, _m2 = _exportar(
        servicio, pid, panel, "xlsx", definicion=definicion)
    libro, hojas = _leer_xlsx(datos_x)
    hoja = libro["Datos"]
    assert not [c for f in hoja.iter_rows() for c in f
                if c.data_type == "f"]
    cabecera = hojas["Datos"][0]
    assert cabecera[:4] == ["fecha", "canal", "provincia", "nota"]
    valores = {c: [f[i] for f in hojas["Datos"][1:]]
               for i, c in enumerate(cabecera)}
    assert valores["nota"][0].startswith("=HYPERLINK")
    assert valores["importe"][0] == 10.5
    assert valores["importe"][2] is None  # hueco vacío


def test_p14_nombre_titulo_vacio_y_largo(entorno):
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    for formato, extension in (("csv", ".csv"), ("xlsx", ".xlsx")):
        _d, nombre, _m = _exportar(servicio, pid, panel, formato)
        assert nombre.endswith(f"2026-12-18{extension}")
        assert "/" not in nombre and "\\" not in nombre
    with pytest.raises(ValueError, match="Pon un título"):
        _exportar(servicio, pid, panel, "csv", titulo="  ")
    with pytest.raises(ValueError, match="demasiado largo"):
        _exportar(servicio, pid, panel, "xlsx", titulo="x" * 161)
    with pytest.raises(ValueError, match="CSV o Excel"):
        _exportar(servicio, pid, panel, "pdf")


def test_p16_sin_detalle_manual_mixto_y_comparacion(entorno):
    servicio, _reloj = entorno
    pid, fuente_id, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    manual = servicio.crear_panel_dashboard(
        pid, nombre="Manual", definicion={
            "piezas": [{
                "id": "nota", "tipo": "texto", "titulo": "Nota",
                "posicion": {"x": 0, "y": 0, "ancho": 12, "alto": 2},
                "datos": {"texto": "Hola."}, "opciones": {},
            }],
            "filtros": [],
        })
    preparacion = servicio.preparar_exportacion_panel(
        pid, manual["id"])
    assert preparacion["detalle_datos"]["disponible"] is False
    assert "Sin detalle único" in \
        preparacion["detalle_datos"]["declaracion"]
    with pytest.raises(ValueError, match="detalle único"):
        servicio.exportar_panel_datos(
            pid, manual["id"], formato_datos="csv", titulo="Manual")
    # Mixto: detalle de arranque + pieza manual declarada fuera.
    definicion = _definicion_marzo(panel)
    definicion["piezas"].append({
        "id": "nota-manual", "tipo": "texto", "titulo": "Nota",
        "posicion": {"x": 0, "y": 9, "ancho": 12, "alto": 2},
        "datos": {"texto": "Manual."}, "opciones": {},
    })
    datos, _n, _m = _exportar(
        servicio, pid, panel, "csv", definicion=definicion)
    declaracion, filas = _leer_csv(datos)
    assert "Panel mixto" in "\n".join(declaracion)
    assert len(filas) == 2
    # Comparación histórica: filas de hoy, declaración fechada.
    guardado = servicio.guardar_panel_dashboard(
        pid, panel["id"], definicion=_definicion_marzo(panel))
    historica = servicio.guardar_foto_panel(pid, panel["id"])
    servicio.recargar_fuente(
        pid, fuente_id, "ventas.csv",
        CSV.replace(b"11111112C,10", b"11111112C,90"))
    servicio.ejecutar_transformacion(pid)
    datos2, _n2, _m2 = servicio.exportar_panel_datos(
        pid, panel["id"], formato_datos="csv",
        definicion=_definicion_marzo(guardado),
        titulo="Comparación marzo",
        foto_comparada_id=historica["id"])
    declaracion2, filas2 = _leer_csv(datos2)
    texto2 = "\n".join(declaracion2)
    assert "foto histórica" in texto2
    assert "filas son las de hoy" in texto2
    assert filas2[1][3] == "90"


def test_p17_congelado_no_ventana(entorno):
    servicio, _reloj = entorno
    pid, fuente_id, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    antes, _n, _m = _exportar(servicio, pid, panel, "csv")
    servicio.recargar_fuente(
        pid, fuente_id, "ventas.csv",
        CSV.replace(b"11111112C,10", b"11111112C,90"))
    servicio.ejecutar_transformacion(pid)
    # El archivo ya generado no se mueve; otro cuenta la verdad nueva.
    _d, filas_antes = _leer_csv(antes)
    assert filas_antes[1][3] == "10"
    despues, _n2, _m2 = _exportar(servicio, pid, panel, "csv")
    _d2, filas_despues = _leer_csv(despues)
    assert filas_despues[1][3] == "90"


def test_api_exportar_datos(entorno):
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    cliente = TestClient(crear_app(servicio))
    base = f"/api/proyectos/{pid}/dashboard/paneles/{panel['id']}"
    cuerpo = {"definicion": _definicion_marzo(panel)}
    respuesta = cliente.post(base + "/preparar-exportacion",
                             json=cuerpo)
    assert respuesta.status_code == 200
    assert respuesta.json()["detalle_datos"]["disponible"] is True
    respuesta = cliente.post(base + "/exportar-datos", json={
        **cuerpo, "titulo": "Resumen marzo", "formato_datos": "csv"})
    assert respuesta.status_code == 200
    assert respuesta.headers["content-type"].startswith("text/csv")
    assert "2026-12-18.csv" in respuesta.headers[
        "content-disposition"]
    _declaracion, filas = _leer_csv(respuesta.content)
    assert filas[1] == ["2026-03-05", "web", "Sevilla", "10"]
    respuesta = cliente.post(base + "/exportar-datos", json={
        **cuerpo, "titulo": "Resumen marzo", "formato_datos": "xlsx"})
    assert respuesta.status_code == 200
    assert "2026-12-18.xlsx" in respuesta.headers[
        "content-disposition"]
    _libro, hojas = _leer_xlsx(respuesta.content)
    assert hojas["Datos"][1][3] == 10
    # Formato no cerrado y título vacío: rechazo sin archivo.
    respuesta = cliente.post(base + "/exportar-datos", json={
        **cuerpo, "titulo": "Resumen", "formato_datos": "pdf"})
    assert respuesta.status_code == 422
    respuesta = cliente.post(base + "/exportar-datos", json={
        **cuerpo, "titulo": "", "formato_datos": "csv"})
    assert respuesta.status_code == 422
