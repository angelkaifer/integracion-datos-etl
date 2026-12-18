"""F5 Grupo 6: compartir archivo local + registro (D8 A).

Matriz 18 puntos (matriz-grupo6-f5.md): compartir es entregar el
archivo local a otra persona, que verá exactamente la vista
congelada con filtros/fecha/procedencia escritos; nadie se
conecta, cero enlaces del programa; nombre con proyecto, título
y fecha previsto en la ventana; confirmaciones de personales y
datos viejos en lenguaje de quien lo reciba; cada exportación
completada registra una línea en la actividad del proyecto
(formato, panel, recorte, personales sí/no) sin valores
personales, también con inclusión confirmada. Sin tocar
Programar. Cuentas a mano de la siembra G1: marzo Sevilla web
= 10, 1 fila.
"""
from copy import deepcopy
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from etlmaster import __version__
from etlmaster import aplicacion as aplicacion_mod
from etlmaster.api import crear_app
from etlmaster.aplicacion import ExportacionCanceladaError, Servicio
from etlmaster.persistencia import (
    MENSAJE_SIN_ESPACIO,
    ErrorEspacioDisco,
    crear_repositorio,
)
from test_dashboard_f5_grupo1_foto_exportacion import (
    AHORA,
    CSV,
    SECRETOS_PERSONALES,
    _definicion_marzo,
    _proyecto,
)
from test_dashboard_f5_grupo2_ventana_pdf import (
    _paginas_texto,
    _png_rgba,
)
from test_dashboard_f5_grupo5_datos_csv_excel import (
    _leer_csv,
    _leer_xlsx,
)

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(
    encoding="utf-8")
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(
    encoding="utf-8")
TITULO = "Resumen de resultado · marzo de 2026"
# P-B: el nombre compartido sale ASCII seguro (· pasa a -).
NOMBRE_BASE = ("Tienda - Resumen de resultado - marzo de 2026 "
               "2026-12-18")


@pytest.fixture()
def entorno(tmp_path):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/f5g6.db")
    reloj = {"ahora": AHORA}
    servicio = Servicio(
        repo, retencion_cargas=0, reloj=lambda: reloj["ahora"])
    yield servicio, reloj
    repo.cerrar()


def _exportar(servicio, pid, panel, formato, definicion=None,
              **kwargs):
    kwargs.setdefault("titulo", TITULO)
    definicion = definicion or _definicion_marzo(panel)
    if formato in ("csv", "xlsx"):
        return servicio.exportar_panel_datos(
            pid, panel["id"], formato_datos=formato,
            definicion=definicion, **kwargs)
    metodo = {
        "pdf": servicio.exportar_panel_pdf,
        "png": servicio.exportar_panel_png,
        "html": servicio.exportar_panel_html,
    }[formato]
    return metodo(pid, panel["id"], definicion=definicion, **kwargs)


def _compartidas(servicio, pid):
    """Líneas de actividad de vista compartida, última primero."""
    return [
        hecho for hecho in servicio.repo.listar_actividad(
            pid, limite=100)
        if hecho["texto"].startswith(
            "Vista compartida como archivo local")]


def test_p1_p2_ventana_compartir_y_nombre_previsto(entorno):
    # Ventana en lenguaje de compartir y nombre previsto.
    assert "Archivo local para enviar a otra persona" in HTML
    assert "verá exactamente" in HTML
    assert "nadie se conecta a tu" in HTML
    assert "no hay enlace, ni servidor, ni cuenta" in HTML
    assert 'id="exportar-nombre-previsto"' in HTML
    assert "pintarNombrePrevistoExportar" in JS
    assert "nombre-previsto-exportacion" in JS
    assert "Nombre del archivo que" in JS
    assert "carpeta de descargas ajena" in JS
    # Corrección P2/P3: sin réplica en cliente ni salvedad de
    # tapado; el previsto del servidor ya sale tapado y fiel.
    assert "saldrá tapado en el nombre real" not in JS
    assert "Comprobando el nombre del archivo" in JS
    assert "quien reciba el archivo verá el aviso" in JS
    assert "Quien reciba el archivo los verá" in JS
    assert "Queda registrado en la actividad del proyecto" in JS
    assert __version__ == "0.11.161"
    assert 'version = "0.11.161"' in (
        RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.161" in HTML
    # Preparación declara compartir desde servidor, sin registrar.
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    preparacion = servicio.preparar_exportacion_panel(
        pid, panel["id"], definicion=_definicion_marzo(panel))
    compartir = preparacion["compartir"]
    assert "verá exactamente esta vista congelada" in \
        compartir["que_vera"]
    assert "nadie se conecta" in compartir["archivo_local"]
    assert "no hay enlace" in compartir["archivo_local"]
    assert "carpeta de descargas ajena" in compartir["nombre"]
    assert "actividad del proyecto" in compartir["registro"]
    assert "sin valores personales" in compartir["registro"]
    assert _compartidas(servicio, pid) == []


def test_p3_p6_nombre_real_y_registro_cada_formato(entorno):
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    for formato in ("pdf", "png", "html", "csv", "xlsx"):
        _datos, nombre, _m = _exportar(
            servicio, pid, panel, formato)
        assert nombre == f"{NOMBRE_BASE}.{formato}", formato
    lineas = _compartidas(servicio, pid)
    assert len(lineas) == 5
    # Última primero: Excel fue la última exportación.
    assert "archivo local Excel" in lineas[0]["texto"]
    assert "archivo local PDF" in lineas[-1]["texto"]
    for linea, formato in zip(
            reversed(lineas),
            ("PDF", "imagen PNG", "HTML", "CSV", "Excel"),
            strict=True):
        texto = linea["texto"]
        assert f"archivo local {formato}" in texto
        assert "«Resumen de resultado»" in texto
        assert "Periodo: marzo de 2026" in texto
        assert "Provincia: Sevilla" in texto
        assert "Cruce puesto: canal = web" in texto
        assert "Personales incluidos: no (ocultadas: " in texto
        assert "cliente_nombre" in texto
        assert "Sin enlace: nadie se conecta" in texto
        assert linea["fecha"] == AHORA
        for secreto in SECRETOS_PERSONALES:
            assert secreto not in texto
    # Nombre con el proyecto ya en el título: sin duplicar.
    _d, nombre, _m = _exportar(
        servicio, pid, panel, "csv",
        titulo="Tienda · resumen de marzo")
    assert nombre == "Tienda - resumen de marzo 2026-12-18.csv"
    # Título vacío/largo: rechazo en llano y sin registro nuevo.
    antes = len(_compartidas(servicio, pid))
    with pytest.raises(ValueError, match="Pon un título"):
        _exportar(servicio, pid, panel, "csv", titulo="  ")
    with pytest.raises(ValueError, match="demasiado largo"):
        _exportar(servicio, pid, panel, "pdf", titulo="x" * 161)
    assert len(_compartidas(servicio, pid)) == antes


def test_p3_proyecto_largo_acotado_en_el_nombre(entorno):
    servicio, _reloj = entorno
    nombre_largo = "Proyecto " + "muy " * 20 + "largo"
    pid, _f, _s = _proyecto(servicio, nombre=nombre_largo)
    panel = servicio.crear_panel_arranque(pid)
    _d, nombre, _m = _exportar(
        servicio, pid, panel, "csv", titulo="Resumen marzo")
    assert nombre.startswith(nombre_largo[:40].rstrip() + " - ")
    assert nombre.endswith(
        "Resumen marzo 2026-12-18.csv")


def test_p4_p7_registro_sin_secretos_ni_con_inclusion(entorno):
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio, nombre="Persona Secreta2")
    panel = servicio.crear_panel_arranque(pid)
    panel = servicio.guardar_panel_dashboard(
        pid, panel["id"], nombre="Panel Persona Secreta2",
        definicion=_definicion_marzo(panel))
    # Comparación contra una categoría personal: el recorte
    # declarado lleva el valor; el registro lo tapa.
    definicion = _definicion_marzo(panel, cruce=False)
    definicion["arranque"]["interaccion"]["comparacion"] = {
        "modo": "categoria", "columna": "cliente_nombre",
        "valor": "Persona Secreta2"}
    datos, nombre, _m = _exportar(
        servicio, pid, panel, "csv", definicion=definicion,
        titulo="Para Persona Secreta2 11.111.112-C")
    for secreto in ("Persona Secreta", "11111112C",
                    "11.111.112-C", "secreta2@ejemplo.es"):
        assert secreto.encode() not in datos, secreto
        assert secreto not in nombre, secreto
    linea = _compartidas(servicio, pid)[0]["texto"]
    for secreto in ("Persona Secreta", "11111112C",
                    "11.111.112-C", "secreta2@ejemplo.es"):
        assert secreto not in linea, secreto
    assert "dato personal oculto" in linea
    assert "Personales incluidos: no" in linea
    # Con inclusión confirmada el archivo y el nombre llevan el
    # título entero y lo declaran; el registro sigue sin valores.
    datos, nombre, _m = _exportar(
        servicio, pid, panel, "csv", definicion=definicion,
        titulo="Para Persona Secreta2", incluir_personales=True)
    assert "Persona Secreta2" in datos.decode("utf-8-sig")
    assert "Persona Secreta2" in nombre
    declaracion, _filas = _leer_csv(datos)
    assert "incluidos porque se pidió" in "\n".join(declaracion)
    linea = _compartidas(servicio, pid)[0]["texto"]
    assert "Personales incluidos: sí (cliente_nombre" in linea
    assert "Persona Secreta" not in linea
    assert "secreta2@ejemplo.es" not in linea
    # El historial servido tampoco lleva secretos del registro.
    historial = servicio.historial_proyecto(pid)
    textos = [h["texto"] for h in historial["actividad"]]
    assert any(t.startswith("Vista compartida") for t in textos)
    assert not any("Persona Secreta" in t for t in textos
                   if t.startswith("Vista compartida"))


def test_p5_datos_viejos_confirmando_y_registro(entorno):
    servicio, _reloj = entorno
    pid, fuente_id, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    servicio.recargar_fuente(
        pid, fuente_id, "ventas.csv",
        CSV.replace(b"11111112C,10", b"11111112C,90"))
    with pytest.raises(ValueError, match="cambios sin ejecutar"):
        _exportar(servicio, pid, panel, "csv")
    assert _compartidas(servicio, pid) == []
    datos, _n, _m = _exportar(
        servicio, pid, panel, "csv", confirmar_datos_viejos=True)
    declaracion, filas = _leer_csv(datos)
    assert filas[1][3] == "10"
    assert "cambios sin ejecutar" in "\n".join(declaracion)
    linea = _compartidas(servicio, pid)[0]["texto"]
    assert "Datos viejos confirmados expresamente: sí" in linea


def test_p8_p15_sin_exito_no_registra_y_dos_lineas(entorno):
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    # Preparar varias veces y componer la foto no registra.
    for _ in range(3):
        servicio.preparar_exportacion_panel(
            pid, panel["id"],
            definicion=_definicion_marzo(panel))
    servicio.componer_foto_exportacion(
        pid, panel["id"], definicion=_definicion_marzo(panel))
    assert _compartidas(servicio, pid) == []
    # Errores provocados tampoco.
    manual = servicio.crear_panel_dashboard(
        pid, nombre="Manual", definicion={
            "piezas": [{
                "id": "nota", "tipo": "texto", "titulo": "Nota",
                "posicion": {"x": 0, "y": 0, "ancho": 12,
                             "alto": 2},
                "datos": {"texto": "Hola."}, "opciones": {},
            }],
            "filtros": [],
        })
    with pytest.raises(ValueError, match="detalle único"):
        servicio.exportar_panel_datos(
            pid, manual["id"], formato_datos="csv",
            titulo="Manual")
    definicion = _definicion_marzo(panel)
    for filtro in definicion["filtros"]:
        receta = (filtro.get("opciones") or {}).get(
            "arranque") or {}
        if receta.get("rol") == "filtro_periodo":
            filtro["datos"]["seleccion"] = "2099-01"
    with pytest.raises(ValueError):
        _exportar(servicio, pid, panel, "csv",
                  definicion=definicion)
    assert _compartidas(servicio, pid) == []
    # Dos exportaciones completadas: dos líneas, última primero.
    _exportar(servicio, pid, panel, "pdf")
    _exportar(servicio, pid, panel, "csv")
    lineas = _compartidas(servicio, pid)
    assert len(lineas) == 2
    assert "archivo local CSV" in lineas[0]["texto"]
    assert "archivo local PDF" in lineas[1]["texto"]


def test_p10_p11_vista_exacta_y_cero_enlaces(entorno):
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    pantalla = servicio.recalcular_interaccion_dashboard(
        pid, _definicion_marzo(panel), ["arranque-medida"])
    assert pantalla["piezas"][0]["datos"]["valor"] == 10
    pdf, _n, _m = _exportar(servicio, pid, panel, "pdf")
    texto_pdf = "\n".join(_paginas_texto(pdf))
    assert "10 €" in texto_pdf
    assert "marzo de 2026" in texto_pdf
    assert "nadie se conecta" in texto_pdf
    png, _n, _m = _exportar(servicio, pid, panel, "png")
    html_bytes, _n, _m = _exportar(servicio, pid, panel, "html")
    html = html_bytes.decode("utf-8")
    assert "10 €" in html
    assert "nadie se conecta" in html
    assert "<script" not in html
    assert "<a " not in html
    csv_bytes, _n, _m = _exportar(servicio, pid, panel, "csv")
    declaracion, filas = _leer_csv(csv_bytes)
    assert filas[1] == ["2026-03-05", "web", "Sevilla", "10"]
    assert "nadie se conecta" in "\n".join(declaracion)
    xlsx, _n, _m = _exportar(servicio, pid, panel, "xlsx")
    _libro, hojas = _leer_xlsx(xlsx)
    procedencia = "\n".join(
        str(f[0]) for f in hojas["Procedencia"] if f and f[0])
    assert "nadie se conecta" in procedencia
    for datos in (pdf, png, html_bytes, csv_bytes, xlsx):
        assert b"http://" not in datos
        assert b"https://" not in datos
        assert b"www." not in datos
        assert b"/home/" not in datos
    assert 'href="http' not in html
    assert 'src="http' not in html


def test_p11_valor_con_forma_de_url_inerte(entorno):
    # Matriz G6 P11: el valor con forma de URL sale como texto
    # inerte escapado, nunca como enlace y sin perder el dato
    # (corrección QA final2 0.11.157: antes se sustituía por
    # «[enlace omitido…]» en HTML/PDF/PNG).
    servicio, _reloj = entorno
    csv_url = (
        b"fecha,canal,provincia,cliente_nombre,nota,importe\n"
        b"2026-03-05,web,Sevilla,Persona Secreta2,"
        b"https://malo.example/x,10\n"
        b"2026-03-12,tienda,Sevilla,Persona Secreta3,vale,20\n")
    pid, _f, _s = _proyecto(servicio, csv=csv_url)
    panel = servicio.crear_panel_arranque(pid)
    definicion = deepcopy(panel["definicion"])
    foto = servicio.componer_foto_exportacion(
        pid, panel["id"], definicion=deepcopy(definicion))
    assert "https://malo.example/x" in str(foto["detalle"])
    assert "enlace omitido" not in str(foto)
    html = _exportar(
        servicio, pid, panel, "html",
        definicion=deepcopy(definicion))[0].decode("utf-8")
    assert "https://malo.example/x" in html
    assert "enlace omitido" not in html
    assert "<a " not in html
    assert 'href="http' not in html
    assert 'src="http' not in html
    pdf, _n, _m = _exportar(
        servicio, pid, panel, "pdf", definicion=deepcopy(definicion))
    texto_pdf = "\n".join(_paginas_texto(pdf))
    assert "https://malo.example/x" in texto_pdf
    assert "enlace omitido" not in texto_pdf
    assert b"/URI" not in pdf
    csv_bytes, _n, _m = _exportar(
        servicio, pid, panel, "csv", definicion=deepcopy(definicion))
    assert b"https://malo.example/x" in csv_bytes
    assert b"enlace omitido" not in csv_bytes
    xlsx, _n, _m = _exportar(
        servicio, pid, panel, "xlsx", definicion=deepcopy(definicion))
    _libro, hojas = _leer_xlsx(xlsx)
    celdas = [str(celda) for fila in hojas["Datos"] for celda in fila]
    assert "https://malo.example/x" in celdas
    assert not any("enlace omitido" in celda for celda in celdas)
    # El registro sigue sin enlaces ni el valor (P7).
    for hecho in _compartidas(servicio, pid):
        assert "malo.example" not in hecho["texto"]
        assert "http" not in hecho["texto"]


def test_p12_fecha_coherente_y_congelado(entorno):
    servicio, reloj = entorno
    pid, fuente_id, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    html, nombre, _m = _exportar(servicio, pid, panel, "html")
    assert nombre.endswith("2026-12-18.html")
    assert "18/12/2026 a las 11:00 (hora de Madrid)" in \
        html.decode("utf-8")
    linea = _compartidas(servicio, pid)[0]
    assert linea["fecha"] == AHORA
    assert "2026-12-18.html" in linea["texto"]
    # Recargar y reejecutar no cambia el archivo ni su línea;
    # exportar otra vez cuenta la verdad nueva con otra línea.
    servicio.recargar_fuente(
        pid, fuente_id, "ventas.csv",
        CSV.replace(b"11111112C,10", b"11111112C,90"))
    servicio.ejecutar_transformacion(pid)
    assert "90 €" not in html.decode("utf-8")
    reloj["ahora"] = AHORA.replace(day=19)
    html2, nombre2, _m = _exportar(servicio, pid, panel, "html")
    assert "90 €" in html2.decode("utf-8")
    assert nombre2.endswith("2026-12-19.html")
    lineas = _compartidas(servicio, pid)
    assert len(lineas) == 2
    assert lineas[0]["fecha"].day == 19
    assert lineas[1]["fecha"] == AHORA


def test_p14_manual_mixto_e_historica_en_registro(entorno):
    servicio, _reloj = entorno
    pid, fuente_id, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    manual = servicio.crear_panel_dashboard(
        pid, nombre="Manual", definicion={
            "piezas": [{
                "id": "nota", "tipo": "texto", "titulo": "Nota",
                "posicion": {"x": 0, "y": 0, "ancho": 12,
                             "alto": 2},
                "datos": {"texto": "Hola."}, "opciones": {},
            }],
            "filtros": [],
        })
    _exportar(servicio, pid, manual, "html",
              definicion=deepcopy(manual["definicion"]),
              titulo="Manual")
    linea = _compartidas(servicio, pid)[0]["texto"]
    assert "Panel manual o de banco: no hay recorte único" in linea
    # Mixto: alcance declarado en el registro.
    definicion = _definicion_marzo(panel)
    definicion["piezas"].append({
        "id": "nota-manual", "tipo": "texto", "titulo": "Nota",
        "posicion": {"x": 0, "y": 9, "ancho": 12, "alto": 2},
        "datos": {"texto": "Manual."}, "opciones": {},
    })
    _exportar(servicio, pid, panel, "csv", definicion=definicion)
    linea = _compartidas(servicio, pid)[0]["texto"]
    assert "Panel mixto" in linea
    # Comparación histórica: comparación fechada en el registro.
    guardado = servicio.guardar_panel_dashboard(
        pid, panel["id"], definicion=_definicion_marzo(panel))
    historica = servicio.guardar_foto_panel(pid, panel["id"])
    servicio.recargar_fuente(
        pid, fuente_id, "ventas.csv",
        CSV.replace(b"11111112C,10", b"11111112C,90"))
    servicio.ejecutar_transformacion(pid)
    _exportar(
        servicio, pid, panel, "csv",
        definicion=_definicion_marzo(guardado),
        foto_comparada_id=historica["id"])
    linea = _compartidas(servicio, pid)[0]["texto"]
    assert "Comparación contra la foto" in linea
    assert "18/12/2026" in linea


def test_p16_fallo_de_registro_sin_archivo(entorno, monkeypatch):
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    original = servicio.repo.registrar_actividad

    def sin_espacio(*_args, **_kwargs):
        raise ErrorEspacioDisco(MENSAJE_SIN_ESPACIO)

    monkeypatch.setattr(
        servicio.repo, "registrar_actividad", sin_espacio)
    with pytest.raises(ErrorEspacioDisco):
        _exportar(servicio, pid, panel, "csv")
    monkeypatch.setattr(
        servicio.repo, "registrar_actividad", original)
    assert _compartidas(servicio, pid) == []
    # Reintentar cuando se puede exporta y registra una vez.
    _exportar(servicio, pid, panel, "csv")
    assert len(_compartidas(servicio, pid)) == 1


def test_p17_vecinos_no_se_confunden(entorno):
    servicio, _reloj = entorno
    pid, _f, salida_id = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    servicio.guardar_foto_panel(pid, panel["id"])
    _d, nombre_salida, _m = servicio.descargar_salida(
        pid, salida_id, "csv")
    assert "Tienda ·" not in nombre_salida
    _d, nombre_proyecto, _m = servicio.exportar_proyecto(pid)
    assert nombre_proyecto.endswith(".etlmaster")
    assert _compartidas(servicio, pid) == []
    textos = [h["texto"] for h in
              servicio.repo.listar_actividad(pid, limite=100)]
    assert any("descargada en CSV" in t for t in textos)


def test_api_compartir_registra_y_nombre(entorno):
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    cliente = TestClient(crear_app(servicio))
    base = f"/api/proyectos/{pid}/dashboard/paneles/{panel['id']}"
    cuerpo = {"definicion": _definicion_marzo(panel)}
    respuesta = cliente.post(
        base + "/preparar-exportacion", json=cuerpo)
    assert respuesta.status_code == 200
    assert "nadie se conecta" in respuesta.json()[
        "compartir"]["archivo_local"]
    assert _compartidas(servicio, pid) == []
    respuesta = cliente.post(base + "/exportar-datos", json={
        **cuerpo, "titulo": TITULO, "formato_datos": "csv"})
    assert respuesta.status_code == 200
    cabecera = respuesta.headers["content-disposition"]
    assert "Tienda" in cabecera
    assert "2026-12-18.csv" in cabecera
    assert len(_compartidas(servicio, pid)) == 1
    historial = cliente.get(f"/api/proyectos/{pid}/historial")
    assert historial.status_code == 200
    textos = [h["texto"] for h in historial.json()["actividad"]]
    assert any(t.startswith("Vista compartida como archivo "
                            "local CSV") for t in textos)
    # Error en llano sin registro nuevo.
    respuesta = cliente.post(base + "/exportar-datos", json={
        **cuerpo, "titulo": "", "formato_datos": "csv"})
    assert respuesta.status_code == 422
    assert len(_compartidas(servicio, pid)) == 1


# -- Corrección QA 0.11.155 P2/P3/P13 (0.11.156) -------------------

def test_correccion_p2_p3_previsto_fiel_con_personales(entorno):
    # Proyecto personal + título personal sin incluir: el
    # previsto del servidor coincide con el real en los 5
    # formatos, con prefijo de proyecto (tapado) siempre.
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio, nombre="Persona Secreta2")
    panel = servicio.crear_panel_arranque(pid)
    definicion = _definicion_marzo(panel)
    titulo = "Para PERSONA SECRETA2 y Persona Secreta2"
    for formato in ("pdf", "png", "html", "csv", "xlsx"):
        previsto = servicio.nombre_previsto_exportacion_panel(
            pid, panel["id"], definicion=definicion,
            titulo=titulo, formato=formato)
        assert previsto["motivo"] == ""
        _datos, nombre, _m = _exportar(
            servicio, pid, panel, formato, titulo=titulo)
        assert previsto["nombre_previsto"] == nombre, formato
        assert nombre.startswith(
            "(dato personal oculto) - Para "
            "(dato personal oculto)"), nombre
        assert "Persona Secreta" not in nombre
        linea = _compartidas(servicio, pid)[0]["texto"]
        assert f"«{nombre}»" in linea
        assert "Persona Secreta" not in linea
    # Pedir el previsto no registra: 5 exportaciones, 5 líneas.
    assert len(_compartidas(servicio, pid)) == 5
    # Con inclusión confirmada: previsto fiel, título entero en
    # el nombre y prefijo de proyecto tapado siempre; el
    # registro sigue sin valores.
    previsto = servicio.nombre_previsto_exportacion_panel(
        pid, panel["id"], definicion=definicion, titulo=titulo,
        formato="csv", incluir_personales=True)
    _datos, nombre, _m = _exportar(
        servicio, pid, panel, "csv", titulo=titulo,
        incluir_personales=True)
    assert previsto["nombre_previsto"] == nombre
    assert nombre.startswith("(dato personal oculto) - Para ")
    assert "PERSONA SECRETA2" in nombre
    linea = _compartidas(servicio, pid)[0]["texto"]
    assert "Persona Secreta" not in linea
    assert "PERSONA SECRETA2" not in linea
    # Título vacío/largo: motivo en llano, sin nombre inventado.
    for malo in ("  ", "x" * 161):
        previsto = servicio.nombre_previsto_exportacion_panel(
            pid, panel["id"], definicion=definicion,
            titulo=malo, formato="csv")
        assert previsto["nombre_previsto"] == ""
        assert previsto["motivo"]


def test_correccion_p2_p3_previsto_sin_personales_vecino(entorno):
    # Sin marcador, el vecino juzgado cumple no cambia: sin
    # duplicar el proyecto si el título ya lo lleva (otra caja)
    # y previsto = real.
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    definicion = _definicion_marzo(panel)
    for titulo in (TITULO, "tienda resumen de marzo"):
        previsto = servicio.nombre_previsto_exportacion_panel(
            pid, panel["id"], definicion=definicion,
            titulo=titulo, formato="csv")
        _datos, nombre, _m = _exportar(
            servicio, pid, panel, "csv", titulo=titulo)
        assert previsto["nombre_previsto"] == nombre
    assert nombre == "tienda resumen de marzo 2026-12-18.csv"


def test_correccion_p13_cancelado_no_registra_ni_entrega(
        entorno, monkeypatch):
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    # Ya cancelado al generar: datos y documento, sin línea.
    for formato in ("csv", "xlsx", "pdf", "png", "html"):
        with pytest.raises(ExportacionCanceladaError,
                           match="cancelada"):
            _exportar(servicio, pid, panel, formato,
                      cancelado=lambda: True)
    assert _compartidas(servicio, pid) == []
    # Cancelación durante la escritura (la generación grande de
    # la sonda QA): la puerta previa al registro la frena.
    import threading
    evento = threading.Event()
    escribir_xlsx = aplicacion_mod.escribir_xlsx_panel

    def xlsx_que_cancela(*args, **kwargs):
        contenido = escribir_xlsx(*args, **kwargs)
        evento.set()  # el cliente cancela mientras se genera
        return contenido

    monkeypatch.setattr(
        aplicacion_mod, "escribir_xlsx_panel", xlsx_que_cancela)
    with pytest.raises(ExportacionCanceladaError):
        _exportar(servicio, pid, panel, "xlsx",
                  cancelado=evento.is_set)
    monkeypatch.undo()
    evento.clear()
    escribir_html = aplicacion_mod.escribir_html_panel

    def html_que_cancela(*args, **kwargs):
        contenido = escribir_html(*args, **kwargs)
        evento.set()
        return contenido

    monkeypatch.setattr(
        aplicacion_mod, "escribir_html_panel", html_que_cancela)
    with pytest.raises(ExportacionCanceladaError):
        _exportar(servicio, pid, panel, "html",
                  cancelado=evento.is_set)
    monkeypatch.undo()
    assert _compartidas(servicio, pid) == []
    # Sin cancelar, exporta y registra una vez (vecino P15/P16).
    _exportar(servicio, pid, panel, "csv",
              cancelado=lambda: False)
    assert len(_compartidas(servicio, pid)) == 1
    # La ventana declara el residual honesto al cancelar.
    assert "revisa la actividad del" in JS
    assert "por si quedó registrada" in JS


def test_correccion_p13_api_vigila_desconexion(entorno):
    # El vigilante de la API marca la cancelación al detectar
    # la desconexión y la puerta impide registrar/entregar.
    import asyncio
    import time

    from etlmaster.api import _exportar_con_puerta_cancelacion

    class PeticionDesconectada:
        async def receive(self):
            return {"type": "http.disconnect"}

    def generar(cancelado):
        limite = time.monotonic() + 5
        while not cancelado() and time.monotonic() < limite:
            time.sleep(0.01)
        if cancelado():
            raise ExportacionCanceladaError("cancelada")
        return b"x", "x.csv", "text/csv"

    with pytest.raises(ExportacionCanceladaError):
        asyncio.run(_exportar_con_puerta_cancelacion(
            PeticionDesconectada(), generar))

    class PeticionConectada:
        async def receive(self):
            await asyncio.sleep(60)
            return {"type": "http.request"}

    datos, nombre, _mime = asyncio.run(
        _exportar_con_puerta_cancelacion(
            PeticionConectada(),
            lambda cancelado: (b"x", "x.csv", "text/csv")))
    assert (datos, nombre) == (b"x", "x.csv")
    api = (RAIZ / "src/etlmaster/api.py").read_text(
        encoding="utf-8")
    assert "http.disconnect" in api
    assert "_exportar_con_puerta_cancelacion" in api


def test_correccion_p2_p3_api_nombre_previsto(entorno):
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio, nombre="Persona Secreta2")
    panel = servicio.crear_panel_arranque(pid)
    cliente = TestClient(crear_app(servicio))
    base = f"/api/proyectos/{pid}/dashboard/paneles/{panel['id']}"
    cuerpo = {"definicion": _definicion_marzo(panel)}
    titulo = "Para Persona Secreta2"
    respuesta = cliente.post(
        base + "/nombre-previsto-exportacion",
        json={**cuerpo, "titulo": titulo, "formato": "csv"})
    assert respuesta.status_code == 200
    previsto = respuesta.json()["nombre_previsto"]
    assert previsto.startswith(
        "(dato personal oculto) - Para "
        "(dato personal oculto)")
    assert "Persona Secreta" not in previsto
    assert _compartidas(servicio, pid) == []
    respuesta = cliente.post(base + "/exportar-datos", json={
        **cuerpo, "titulo": titulo, "formato_datos": "csv"})
    assert respuesta.status_code == 200
    from urllib.parse import unquote
    cabecera = respuesta.headers["content-disposition"]
    real = unquote(cabecera.split("filename*=UTF-8''")[1])
    assert real == previsto
    assert len(_compartidas(servicio, pid)) == 1


# -- Corrección 2 QA final 0.11.156: manual/banco (0.11.157) ------

SECRETOS_MANUAL = (
    "Persona Secreta", "secreta2@ejemplo.es", "11111112C",
    "11.111.112-C")
MARCADOR = "••• (dato personal oculto)"
# En el nombre de archivo el marcador sale ASCII (P-B).
MARCADOR_NOMBRE = "(dato personal oculto)"


def _panel_manual_secreto(servicio, pid):
    """Manual/banco sin columnas personales; proyecto sí las trae."""
    return servicio.crear_panel_dashboard(
        pid, nombre="Panel Persona Secreta2", definicion={
            "piezas": [{
                "id": "nota", "tipo": "texto",
                "titulo": "Nota Persona Secreta2",
                "posicion": {"x": 0, "y": 0, "ancho": 12,
                             "alto": 2},
                "datos": {"texto": (
                    "Hola Persona Secreta2 "
                    "secreta2@ejemplo.es 11.111.112-C.")},
                "opciones": {},
            }],
            "filtros": [],
        })


def test_correccion2_manual_banco_proyecto_entero_tapado(entorno):
    # Raíz QA final 0.11.156: manual/banco sin columnas
    # personales en la foto dejaba salir el valor conocido del
    # proyecto en título/panel/proyecto, nombre previsto/real,
    # archivo y registro. Ahora se tapa en todos los formatos.
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio, nombre="Persona Secreta2")
    manual = _panel_manual_secreto(servicio, pid)
    definicion = deepcopy(manual["definicion"])
    titulo = "Para Persona Secreta2"
    foto = servicio.componer_foto_exportacion(
        pid, manual["id"], definicion=definicion)
    assert foto["alcance"]["tipo_panel"] == "manual_banco"
    assert foto["personales"]["ocultadas"] == [
        "cliente_nombre", "cliente_email", "dni"]
    assert foto["proyecto"]["nombre"] == MARCADOR
    assert foto["panel"]["nombre"] == f"Panel {MARCADOR}"
    assert foto["piezas"][0]["titulo"] == f"Nota {MARCADOR}"
    assert "proyecto entero" in foto["personales"]["declaracion"]
    for secreto in SECRETOS_MANUAL:
        assert secreto not in str(foto), secreto
    preparacion = servicio.preparar_exportacion_panel(
        pid, manual["id"], definicion=definicion)
    assert preparacion["personales"]["ocultadas"] == \
        foto["personales"]["ocultadas"]
    for secreto in SECRETOS_MANUAL:
        assert secreto not in str(preparacion), secreto
    # Previsto tapado y fiel en los cinco formatos, sin registrar.
    previstos = {}
    for formato in ("pdf", "png", "html", "csv", "xlsx"):
        previsto = servicio.nombre_previsto_exportacion_panel(
            pid, manual["id"], definicion=definicion,
            titulo=titulo, formato=formato)
        assert previsto["motivo"] == ""
        assert previsto["nombre_previsto"] == (
            f"{MARCADOR_NOMBRE} - Para {MARCADOR_NOMBRE} "
            f"2026-12-18.{formato}"), formato
        previstos[formato] = previsto["nombre_previsto"]
    assert _compartidas(servicio, pid) == []
    # Reales PDF/PNG/HTML: nombre = previsto, archivo sin secretos.
    textos = {}
    for formato, metodo in (
            ("pdf", servicio.exportar_panel_pdf),
            ("png", servicio.exportar_panel_png),
            ("html", servicio.exportar_panel_html)):
        datos, nombre, _m = metodo(
            pid, manual["id"], definicion=definicion, titulo=titulo)
        assert nombre == previstos[formato], formato
        textos[formato] = (
            "\n".join(_paginas_texto(datos)) if formato == "pdf"
            else datos.decode("utf-8", "ignore"))
        for secreto in SECRETOS_MANUAL:
            assert secreto.encode() not in datos, (formato, secreto)
            assert secreto not in nombre, (formato, secreto)
        linea = _compartidas(servicio, pid)[0]["texto"]
        assert f"«{nombre}»" in linea
        assert f"del panel «Panel {MARCADOR}»" in linea
        assert "Personales incluidos: no (ocultadas: " \
            "cliente_nombre, cliente_email, dni)" in linea
        for secreto in SECRETOS_MANUAL:
            assert secreto not in linea, secreto
    assert "Columnas personales ocultadas: cliente_nombre" \
        in textos["pdf"]
    assert "Columnas personales ocultadas: cliente_nombre" \
        in textos["html"]
    # PNG: los píxeles del título secreto son los del ya tapado.
    secreto_png, _n, _m = servicio.exportar_panel_png(
        pid, manual["id"], definicion=definicion, titulo=titulo)
    tapado_png, _n, _m = servicio.exportar_panel_png(
        pid, manual["id"], definicion=definicion,
        titulo=f"Para {MARCADOR}")
    assert secreto_png == tapado_png
    # Datos CSV/Excel: manual sin detalle único, rechazo en
    # llano sin archivo ni registro (el previsto ya va tapado).
    antes = len(_compartidas(servicio, pid))
    for formato in ("csv", "xlsx"):
        with pytest.raises(ValueError, match="detalle único"):
            servicio.exportar_panel_datos(
                pid, manual["id"], formato_datos=formato,
                definicion=definicion, titulo=titulo)
    assert len(_compartidas(servicio, pid)) == antes
    # Por API: previsto = Content-Disposition real, sin secretos.
    cliente = TestClient(crear_app(servicio))
    base = f"/api/proyectos/{pid}/dashboard/paneles/{manual['id']}"
    cuerpo = {"definicion": definicion}
    respuesta = cliente.post(
        base + "/nombre-previsto-exportacion",
        json={**cuerpo, "titulo": titulo, "formato": "html"})
    assert respuesta.status_code == 200
    assert respuesta.json()["nombre_previsto"] == previstos["html"]
    respuesta = cliente.post(base + "/exportar-html", json={
        **cuerpo, "titulo": titulo})
    assert respuesta.status_code == 200
    from urllib.parse import unquote
    real = unquote(respuesta.headers[
        "content-disposition"].split("filename*=UTF-8''")[1])
    assert real == previstos["html"]
    for secreto in SECRETOS_MANUAL:
        assert secreto.encode() not in respuesta.content, secreto


def test_correccion2_manual_inclusion_confirmada_declarada(entorno):
    # Con inclusión confirmada el archivo y el título llevan el
    # valor conocido del proyecto y cada formato lo declara; el
    # prefijo de proyecto y el registro siguen tapados.
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio, nombre="Persona Secreta2")
    manual = _panel_manual_secreto(servicio, pid)
    definicion = deepcopy(manual["definicion"])
    titulo = "Para Persona Secreta2"
    foto = servicio.componer_foto_exportacion(
        pid, manual["id"], definicion=definicion,
        incluir_personales=True)
    assert foto["personales"]["incluidas"] == [
        "cliente_nombre", "cliente_email", "dni"]
    assert foto["personales"]["ocultadas"] == []
    assert "incluidas porque se pidió expresamente" in \
        foto["personales"]["declaracion"]
    assert "proyecto entero" in foto["personales"]["declaracion"]
    for formato in ("pdf", "png", "html", "csv", "xlsx"):
        previsto = servicio.nombre_previsto_exportacion_panel(
            pid, manual["id"], definicion=definicion,
            titulo=titulo, formato=formato,
            incluir_personales=True)
        assert previsto["nombre_previsto"] == (
            f"{MARCADOR_NOMBRE} - Para Persona Secreta2 "
            f"2026-12-18.{formato}"), formato
    assert _compartidas(servicio, pid) == []
    for formato, metodo in (
            ("pdf", servicio.exportar_panel_pdf),
            ("png", servicio.exportar_panel_png),
            ("html", servicio.exportar_panel_html)):
        datos, nombre, _m = metodo(
            pid, manual["id"], definicion=definicion,
            titulo=titulo, incluir_personales=True)
        assert nombre == (
            f"{MARCADOR_NOMBRE} - Para Persona Secreta2 "
            f"2026-12-18.{formato}"), formato
        texto = (
            "\n".join(_paginas_texto(datos)) if formato == "pdf"
            else datos.decode("utf-8", "ignore"))
        if formato != "png":
            assert "Persona Secreta2" in texto, formato
            assert "incluidas porque se pidió expresamente" \
                in texto, formato
        linea = _compartidas(servicio, pid)[0]["texto"]
        assert "Personales incluidos: sí (cliente_nombre, " \
            "cliente_email, dni)" in linea
        for secreto in SECRETOS_MANUAL:
            assert secreto not in linea, secreto
    # El pie PNG declara la inclusión (textos que pinta).
    from etlmaster.dashboard_exportacion_png import _pie_lineas
    pie = " ".join(texto for texto, _n in _pie_lineas(foto))
    assert "Personales incluidos porque se pidió " \
        "expresamente" in pie


def test_correccion2_manual_fuente_sin_ejecutar_y_vecino(entorno):
    # La siembra también es la fuente en bruto sin ejecutar: no
    # hace falta salida para que el valor conocido se tape.
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(
        servicio, nombre="Persona Secreta2", ejecutar=False)
    manual = _panel_manual_secreto(servicio, pid)
    definicion = deepcopy(manual["definicion"])
    foto = servicio.componer_foto_exportacion(
        pid, manual["id"], definicion=definicion)
    assert foto["personales"]["ocultadas"] == [
        "cliente_nombre", "cliente_email", "dni"]
    previsto = servicio.nombre_previsto_exportacion_panel(
        pid, manual["id"], definicion=definicion,
        titulo="Para Persona Secreta2", formato="html")
    assert previsto["nombre_previsto"] == (
        f"{MARCADOR_NOMBRE} - Para {MARCADOR_NOMBRE} 2026-12-18.html")
    # Vecino: manual sin personales en el proyecto, intacto.
    pid2, _f2, _s2 = _proyecto(
        servicio,
        csv=b"fecha,canal,importe\n2026-03-05,web,10\n")
    manual2 = servicio.crear_panel_dashboard(
        pid2, nombre="Manual", definicion={
            "piezas": [{
                "id": "nota", "tipo": "texto", "titulo": "Nota",
                "posicion": {"x": 0, "y": 0, "ancho": 12,
                             "alto": 2},
                "datos": {"texto": "Hola."}, "opciones": {},
            }],
            "filtros": [],
        })
    foto2 = servicio.componer_foto_exportacion(
        pid2, manual2["id"],
        definicion=deepcopy(manual2["definicion"]))
    assert foto2["personales"]["ocultadas"] == []
    assert "ninguna" in foto2["personales"]["declaracion"]
    datos, nombre, _m = servicio.exportar_panel_html(
        pid2, manual2["id"],
        definicion=deepcopy(manual2["definicion"]),
        titulo="Manual")
    assert nombre == "Tienda - Manual 2026-12-18.html"
    assert MARCADOR not in datos.decode("utf-8")
    linea = _compartidas(servicio, pid2)[0]["texto"]
    assert "ninguna columna personal detectada" in linea


def test_correccion2_manual_grafico_con_marcador_sin_imagen(entorno):
    # Gráfico manual cuyas etiquetas llevan el valor conocido:
    # la foto lo tapa y la imagen del cliente no se incrusta
    # (píxeles), declarado en su hueco; con inclusión, sí.
    import base64

    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio)
    manual = servicio.crear_panel_dashboard(
        pid, nombre="Manual", definicion={
            "piezas": [{
                "id": "grafico", "tipo": "grafico",
                "titulo": "Gráfico",
                "posicion": {"x": 0, "y": 0, "ancho": 12,
                             "alto": 4},
                "datos": {
                    "avisos": [], "supuestos": [],
                    "resumen": None, "cuentas": None,
                    "cifra": None,
                    "tipo_grafico": "barras",
                    "columna_x": "grupo",
                    "columna_y": "media",
                    "columna_grupo": None,
                    "puntos": [{
                        "x": "Persona Secreta2", "y": 10,
                        "serie": None, "extras": {},
                    }],
                    "extras": {},
                    "tabla_exacta": None,
                },
                "opciones": {},
            }],
            "filtros": [],
        })
    definicion = deepcopy(manual["definicion"])
    imagenes = [{
        "pieza_id": "grafico",
        "png_base64": base64.b64encode(_png_rgba()).decode(),
    }]
    datos, _n, _m = servicio.exportar_panel_html(
        pid, manual["id"], definicion=definicion,
        titulo="Manual", imagenes=imagenes)
    html = datos.decode("utf-8")
    assert "Persona Secreta" not in html
    assert MARCADOR in html
    assert "data:image/png;base64," not in html
    assert "no se ha podido incrustar" in html
    datos, _n, _m = servicio.exportar_panel_html(
        pid, manual["id"], definicion=definicion,
        titulo="Manual", imagenes=imagenes,
        incluir_personales=True)
    html = datos.decode("utf-8")
    assert "Persona Secreta2" in html
    assert "data:image/png;base64," in html
    assert "incluidas porque se pidió expresamente" in html


# -- Corrección 3 QA final2 0.11.157: P10/P11 (0.11.159) ---------

def _png_lineas_pintadas(servicio, pid, panel, definicion,
                        monkeypatch, **kwargs):
    """PNG real capturando cada línea que el escritor pinta."""
    from etlmaster import dashboard_exportacion_png as png_mod

    lineas = []
    original = png_mod._Fuente.dibujar

    def captura(self, lienzo, x, y, texto, tamano, negrita, color):
        lineas.append((x, texto, tamano, negrita))
        return original(self, lienzo, x, y, texto, tamano,
                        negrita, color)

    monkeypatch.setattr(png_mod._Fuente, "dibujar", captura)
    datos, nombre, _m = servicio.exportar_panel_png(
        pid, panel["id"], definicion=definicion, **kwargs)
    monkeypatch.undo()
    return png_mod, datos, nombre, lineas


def test_correccion3_p10_cabecera_png_envuelta_con_marcadores(
        entorno, monkeypatch):
    # P10: con marcadores en proyecto y panel, la línea
    # Proyecto/Panel/Exportado no cabía y «(hora de Madrid)»
    # quedaba recortada por la derecha (arranque y manual).
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(
        servicio, nombre="Tienda Persona Secreta2")
    manual = _panel_manual_secreto(servicio, pid)
    arranque = servicio.crear_panel_arranque(pid)
    arranque_nombre = servicio.crear_panel_dashboard(
        pid, nombre="Panel Persona Secreta2",
        definicion=deepcopy(arranque["definicion"]))
    casos = (
        (manual, deepcopy(manual["definicion"])),
        (arranque_nombre, _definicion_marzo(arranque_nombre)),
    )
    for panel, definicion in casos:
        png_mod, datos, _nombre, lineas = _png_lineas_pintadas(
            servicio, pid, panel, definicion, monkeypatch,
            titulo=TITULO)
        assert datos.startswith(b"\x89PNG")
        fuente = png_mod._fuente()
        for x, texto, tamano, negrita in lineas:
            assert x + fuente.ancho_texto(
                texto, tamano, negrita) \
                <= png_mod.ANCHO - png_mod.MARGEN + 1, texto
        pintado = " ".join(texto for _x, texto, _t, _n in lineas)
        assert f"Proyecto «Tienda {MARCADOR}»" in pintado
        assert f"Panel «Panel {MARCADOR}»" in pintado
        assert "Exportado el 18/12/2026 a las 11:00 " \
            "(hora de Madrid)" in pintado
        for secreto in SECRETOS_MANUAL:
            assert secreto not in pintado, secreto


def test_correccion3_p11_url_contenido_inerte_y_vecinos(
        entorno, monkeypatch):
    # P11: URL en pieza de texto manual como texto inerte en
    # HTML/PDF; ruta omitida; personal dentro de la URL tapado;
    # URL en procedencia/proyecto/título-nombre/registro sigue
    # omitida (vecinos P4/P7).
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(
        servicio, nombre="Tienda https://proyecto.example")
    manual = servicio.crear_panel_dashboard(
        pid, nombre="Manual", definicion={
            "piezas": [{
                "id": "nota", "tipo": "texto", "titulo": "Nota",
                "posicion": {"x": 0, "y": 0, "ancho": 12,
                             "alto": 2},
                "datos": {"texto": (
                    "Ver https://ejemplo.invalid/nota y "
                    "https://ejemplo.invalid/secreta2@ejemplo.es "
                    "y /home/angel/secreto.txt")},
                "opciones": {
                    "procedencia":
                        "Fuente https://interna.example/datos"},
            }],
            "filtros": [],
        })
    definicion = deepcopy(manual["definicion"])
    foto = servicio.componer_foto_exportacion(
        pid, manual["id"], definicion=deepcopy(definicion))
    assert "proyecto.example" not in foto["proyecto"]["nombre"]
    assert "enlace omitido" in foto["proyecto"]["nombre"]
    assert "interna.example" not in foto["piezas"][0]["procedencia"]
    texto_pieza = foto["piezas"][0]["datos"]["texto"]
    assert "https://ejemplo.invalid/nota" in texto_pieza
    assert "secreta2@ejemplo.es" not in texto_pieza
    assert MARCADOR in texto_pieza
    assert "/home/angel" not in texto_pieza
    titulo = "Ver https://titulo.example/x"
    previsto = servicio.nombre_previsto_exportacion_panel(
        pid, manual["id"], definicion=deepcopy(definicion),
        titulo=titulo, formato="html")["nombre_previsto"]
    assert "titulo.example" not in previsto
    assert "http" not in previsto
    html_bytes, nombre, _m = servicio.exportar_panel_html(
        pid, manual["id"], definicion=deepcopy(definicion),
        titulo=titulo)
    html = html_bytes.decode("utf-8")
    assert nombre == previsto
    assert "https://ejemplo.invalid/nota" in html
    assert "https://titulo.example/x" in html
    assert "<a " not in html
    assert 'href="http' not in html
    assert "interna.example" not in html
    assert "proyecto.example" not in html
    assert "secreta2@ejemplo.es" not in html
    assert "/home/angel" not in html
    pdf, _n, _m = servicio.exportar_panel_pdf(
        pid, manual["id"], definicion=deepcopy(definicion),
        titulo=titulo)
    texto_pdf = "\n".join(_paginas_texto(pdf))
    assert "https://ejemplo.invalid/nota" in texto_pdf
    assert b"/URI" not in pdf
    assert "interna.example" not in texto_pdf
    # PNG: la URL se pinta como texto en su pieza, sin enlace
    # posible (píxeles) y sin salirse del ancho útil.
    png_mod, _datos, _n, lineas = _png_lineas_pintadas(
        servicio, pid, manual, deepcopy(definicion), monkeypatch,
        titulo=titulo)
    pintado = " ".join(texto for _x, texto, _t, _n in lineas)
    assert "https://ejemplo.invalid/nota" in pintado
    assert "interna.example" not in pintado
    fuente = png_mod._fuente()
    for x, texto, tamano, negrita in lineas:
        assert x + fuente.ancho_texto(texto, tamano, negrita) \
            <= png_mod.ANCHO - png_mod.MARGEN + 1, texto
    for hecho in _compartidas(servicio, pid):
        assert "http" not in hecho["texto"]
        assert "example" not in hecho["texto"]


def test_correccion3_p11_declaracion_csv_sin_url_del_titulo(entorno):
    # Vecino G5: la declaración CSV sigue sin URLs aunque el
    # título la lleve; la fila con URL viaja como dato.
    servicio, _reloj = entorno
    csv_url = (
        b"fecha,canal,provincia,cliente_nombre,nota,importe\n"
        b"2026-03-05,web,Sevilla,Persona Secreta2,"
        b"https://malo.example/x,10\n")
    pid, _f, _s = _proyecto(servicio, csv=csv_url)
    panel = servicio.crear_panel_arranque(pid)
    datos, nombre, _m = _exportar(
        servicio, pid, panel, "csv",
        definicion=deepcopy(panel["definicion"]),
        titulo="Ver https://titulo.example/x")
    assert "titulo.example" not in nombre
    declaracion, filas = _leer_csv(datos)
    assert "titulo.example" not in "\n".join(declaracion)
    assert "https://malo.example/x" in str(filas)


def test_correccion4_pa_ruta_equipo_filas_csv_xlsx(entorno):
    # P-A (QA entera 0.11.158): la ruta del equipo en texto
    # libre salía entera en las filas del detalle completo
    # CSV/XLSX, aunque la foto/PDF/PNG/HTML la omitía. Ahora
    # sale omitida igual, también con inclusión confirmada;
    # vecino: la URL de la celda sigue como dato inerte.
    servicio, _reloj = entorno
    csv_ruta = (
        "fecha,canal,provincia,cliente_nombre,nota,importe\n"
        '2026-03-05,web,Sevilla,Persona Secreta2,'
        '"Guardado en C:\\Users\\Angel\\secreto.txt y en '
        '/home/angel/otro.txt, ver '
        'https://ejemplo.invalid/nota",10\n').encode("utf-8")
    pid, _f, _s = _proyecto(servicio, csv=csv_ruta)
    panel = servicio.crear_panel_arranque(pid)
    definicion = deepcopy(panel["definicion"])
    for formato in ("csv", "xlsx"):
        for incluir in (False, True):
            datos, _nombre, _m = _exportar(
                servicio, pid, panel, formato,
                definicion=deepcopy(definicion),
                incluir_personales=incluir)
            if formato == "csv":
                declaracion, filas = _leer_csv(datos)
                texto_filas = str(filas)
                texto_declaracion = "\n".join(declaracion)
            else:
                _libro, hojas = _leer_xlsx(datos)
                texto_filas = str(hojas["Datos"])
                texto_declaracion = str(hojas["Procedencia"])
            assert "C:\\Users" not in texto_filas, formato
            assert "/home/angel" not in texto_filas, formato
            assert "secreto.txt" not in texto_filas, formato
            assert texto_filas.count(
                "[ruta del equipo omitida]") == 2, formato
            assert "https://ejemplo.invalid/nota" in \
                texto_filas, formato
            assert "ruta del equipo" in texto_declaracion, formato


def test_correccion4_pb_nombre_ascii_previsto_real(entorno):
    # P-B (QA entera 0.11.158): nombre no ASCII en la descarga
    # UI caía a «download» sin extensión en Chromium. El
    # nombre compartido sale ASCII seguro (sin acentos ni
    # símbolos) por el mismo camino previsto=real=registro y
    # se declara fiel en ventana y preparación.
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(
        servicio, nombre="Tienda Ávila · Ñandú")
    panel = servicio.crear_panel_arranque(pid)
    titulo = "Resumen · año 2026 ¡qué bien! «marzo»"
    esperado_base = (
        "Tienda Avila - Nandu - Resumen - ano 2026 "
        "que bien marzo 2026-12-18")
    for formato in ("pdf", "png", "html", "csv", "xlsx"):
        previsto = servicio.nombre_previsto_exportacion_panel(
            pid, panel["id"],
            definicion=_definicion_marzo(panel),
            titulo=titulo, formato=formato)["nombre_previsto"]
        assert previsto == f"{esperado_base}.{formato}", formato
        assert previsto.isascii(), formato
        _datos, nombre, _m = _exportar(
            servicio, pid, panel, formato, titulo=titulo)
        assert nombre == previsto, formato
        linea = _compartidas(servicio, pid)[0]["texto"]
        assert f"«{nombre}»" in linea, formato
    preparacion = servicio.preparar_exportacion_panel(
        pid, panel["id"], definicion=_definicion_marzo(panel))
    declaracion = preparacion["compartir"]["nombre"]
    assert "sin acentos ni símbolos" in declaracion
    assert "exactamente el nombre real" in declaracion
    assert "exactamente el nombre real" in JS
    # Por API la cabecera lleva el mismo nombre fiel en
    # filename y en filename*, con su extensión.
    cliente = TestClient(crear_app(servicio))
    base = f"/api/proyectos/{pid}/dashboard/paneles/{panel['id']}"
    respuesta = cliente.post(base + "/exportar-datos", json={
        "definicion": _definicion_marzo(panel),
        "titulo": titulo, "formato_datos": "csv"})
    assert respuesta.status_code == 200
    cabecera = respuesta.headers["content-disposition"]
    assert f'filename="{esperado_base}.csv"' in cabecera
    from urllib.parse import unquote
    assert unquote(cabecera.split(
        "filename*=UTF-8''")[1]) == f"{esperado_base}.csv"
