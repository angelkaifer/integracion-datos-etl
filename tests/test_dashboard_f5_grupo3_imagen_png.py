"""F5 Grupo 3: imagen PNG de la vista, documento en claro (D5 A).

Matriz 18 puntos (matriz-grupo3-f5.md): panel entero recomponido
en claro con pie de procedencia desde la foto G1, ventana G2 con
la opción PNG habilitada, D2 personales ocultos y listados, D7
datos viejos confirmando, D4 gráficos imagen del cliente en claro
con cifras del servidor. Cuentas a mano de la siembra G1: marzo
Sevilla web = 10. Sin HTML/CSV (G4/G5 declarados aún no), sin
registro (G6), sin tocar Programar.
"""
import base64
import hashlib
import json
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
from etlmaster.dashboard_exportacion_png import (
    _caja_pieza,
    _fuente,
    _pie_lineas,
    escribir_png_panel,
)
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
    repo = crear_repositorio(f"sqlite:///{tmp_path}/f5g3.db")
    reloj = {"ahora": AHORA}
    servicio = Servicio(
        repo, retencion_cargas=0, reloj=lambda: reloj["ahora"])
    yield servicio, reloj
    repo.cerrar()


def _trozos(png: bytes) -> list[bytes]:
    clases = []
    pos = 8
    while pos + 8 <= len(png):
        largo = struct.unpack(">I", png[pos:pos + 4])[0]
        clases.append(png[pos + 4:pos + 8])
        pos += 12 + largo
    return clases


def _dimensiones(png: bytes) -> tuple[int, int]:
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    return struct.unpack(">II", png[16:24])


def _pixeles(png: bytes):
    """Decodifica el PNG del documento (RGB, filtro Sub/None)."""
    ancho, alto = _dimensiones(png)
    idat = bytearray()
    pos = 8
    while pos + 8 <= len(png):
        largo = struct.unpack(">I", png[pos:pos + 4])[0]
        if png[pos + 4:pos + 8] == b"IDAT":
            idat += png[pos + 8:pos + 8 + largo]
        pos += 12 + largo
    crudo = zlib.decompress(bytes(idat))
    paso = ancho * 3
    filas = []
    cursor = 0
    for _ in range(alto):
        filtro = crudo[cursor]
        cursor += 1
        fila = bytearray(crudo[cursor:cursor + paso])
        cursor += paso
        if filtro == 1:
            for i in range(3, paso):
                fila[i] = (fila[i] + fila[i - 3]) & 0xFF
        else:
            assert filtro == 0
        filas.append(bytes(fila))
    return ancho, alto, filas


def _exportar(servicio, pid, panel, definicion=None, **kwargs):
    kwargs.setdefault("titulo", "Resumen de resultado · marzo de 2026")
    return servicio.exportar_panel_png(
        pid, panel["id"],
        definicion=definicion or _definicion_marzo(panel), **kwargs)


def _textos_caja(foto, pieza_id, imagenes=None, descartadas=None):
    pieza = next(p for p in foto["piezas"] if p["id"] == pieza_id)
    caja = _caja_pieza(_fuente(), foto, pieza, 700,
                       imagenes or {}, descartadas or set())
    return " ".join(
        elemento[1] for elemento in caja.elementos
        if elemento[0] == "linea")


def test_p1_p2_ventana_png_habilitada_y_declarada():
    assert 'value="png">' in HTML
    assert 'value="png" disabled' not in HTML
    assert "Imagen PNG del panel entero" in HTML
    assert "Documento en claro con todas las piezas" in HTML
    # HTML construido desde G4 y Datos CSV/Excel desde G5: ya
    # ninguna salida se declara aún no.
    assert HTML.count("Aún no: llegará en su grupo") == 0
    assert "Exportar imagen PNG" in JS
    assert "Generando la imagen PNG" in JS
    assert "exportar-png" in JS
    assert "capturarGraficoEnClaro" in JS
    assert "Detalle declarado en la imagen, sin filas" in JS
    assert "pie de la imagen" in JS
    assert "AbortController" in JS
    assert __version__ == "0.11.160"
    assert 'version = "0.11.160"' in (
        RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.160" in HTML
    # Atlas de glifos versionado con licencia y huella (sin red).
    manifiesto = json.loads(
        (RAIZ / "src/etlmaster/activos/MANIFIESTO-VENDOR.json")
        .read_text(encoding="utf-8"))
    entrada = next(a for a in manifiesto["activos"]
                   if a["nombre"] == "dejavu-atlas-png")
    atlas = RAIZ / "src/etlmaster/activos" / entrada["archivo"]
    assert hashlib.sha256(atlas.read_bytes()).hexdigest() == \
        entrada["sha256"]
    assert (RAIZ / "src/etlmaster/activos/LICENCIA-DEJAVU.txt").exists()


def test_p5_p6_png_documento_claro_con_cifras_de_la_foto(entorno):
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    pantalla = servicio.recalcular_interaccion_dashboard(
        pid, _definicion_marzo(panel), ["arranque-medida"])
    assert pantalla["piezas"][0]["datos"]["valor"] == 10
    foto = servicio.componer_foto_exportacion(
        pid, panel["id"], definicion=_definicion_marzo(panel))
    # Las cifras escritas en las cajas salen de la foto: 10 a mano.
    assert "10 €" in _textos_caja(foto, "arranque-medida")
    assert "mar 2026: 10" in _textos_caja(foto, "arranque-tendencia")
    assert "Sevilla: 10" in _textos_caja(foto, "arranque-desglose")
    png, nombre, mime = _exportar(servicio, pid, panel)
    assert mime == "image/png"
    ancho, alto = _dimensiones(png)
    assert ancho == 1600
    assert alto > 600
    assert nombre.endswith("2026-12-18.png")
    # Sin metadatos de texto: solo trozos de imagen.
    assert _trozos(png) == [b"IHDR", b"pHYs", b"IDAT", b"IEND"]
    _a, _h, filas = _pixeles(png)
    # Fondo papel claro en las esquinas y tinta oscura en el texto.
    assert filas[0][:3] == bytes((251, 251, 249))
    assert filas[-1][:3] == bytes((251, 251, 249))
    muestra = b"".join(filas[::37])
    claros = sum(1 for byte in muestra if byte > 200)
    assert claros / len(muestra) > 0.8
    assert any(byte < 80 for byte in muestra)


def test_p4_personales_cero_e_incluir_confirmado_declara(entorno):
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    png, nombre, _mime = _exportar(servicio, pid, panel)
    for secreto in SECRETOS_PERSONALES:
        assert secreto.encode() not in png
        assert secreto not in nombre
    foto = servicio.componer_foto_exportacion(
        pid, panel["id"], definicion=_definicion_marzo(panel))
    pie = " ".join(texto for texto, _n in _pie_lineas(foto))
    assert "Personales ocultados: cliente_nombre" in pie
    # Incluir expresamente: la imagen cambia y lo declara en el pie.
    png2, _n2, _m2 = _exportar(
        servicio, pid, panel, incluir_personales=True)
    assert png2 != png
    foto2 = servicio.componer_foto_exportacion(
        pid, panel["id"], definicion=_definicion_marzo(panel),
        incluir_personales=True)
    pie2 = " ".join(texto for texto, _n in _pie_lineas(foto2))
    assert "Personales incluidos porque se pidió expresamente" in pie2


def test_p3_datos_viejos_confirmando_y_aviso_impreso(entorno):
    servicio, _reloj = entorno
    pid, fuente_id, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    servicio.recargar_fuente(
        pid, fuente_id, "ventas.csv",
        CSV.replace(b"11111112C,10", b"11111112C,90"))
    with pytest.raises(ValueError, match="cambios sin ejecutar"):
        _exportar(servicio, pid, panel)
    png, _n, _m = _exportar(
        servicio, pid, panel, confirmar_datos_viejos=True)
    assert _dimensiones(png)[0] == 1600
    foto = servicio.componer_foto_exportacion(
        pid, panel["id"], definicion=_definicion_marzo(panel),
        confirmar_datos_viejos=True)
    pie = " ".join(texto for texto, _n in _pie_lineas(foto))
    assert "Aviso de datos:" in pie
    assert "cambios sin ejecutar" in pie
    # La cifra es la de la ejecución anterior (10), no la nueva (90).
    assert "10 €" in _textos_caja(foto, "arranque-medida")


def test_p8_p9_imagen_cliente_valida_invalida_y_sin_imagen(entorno):
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    color = bytes((14, 124, 134))
    png, _n, _m = _exportar(servicio, pid, panel, imagenes=[
        {"pieza_id": "arranque-tendencia",
         "png_base64": base64.b64encode(_png_rgba()).decode()},
        {"pieza_id": "pieza-ajena",
         "png_base64": base64.b64encode(_png_rgba()).decode()},
        {"pieza_id": "arranque-medida",
         "png_base64": base64.b64encode(_png_rgba()).decode()},
    ])
    _a, _h, filas = _pixeles(png)
    # La imagen del gráfico válido va incrustada (su color exacto).
    assert any(color in fila for fila in filas)
    foto = servicio.componer_foto_exportacion(
        pid, panel["id"], definicion=_definicion_marzo(panel))
    assert "Sin imagen" not in _textos_caja(
        foto, "arranque-tendencia",
        imagenes={"arranque-tendencia": (40, 20, b"")})
    # Imagen inválida: se descarta declarada, leyenda exacta va.
    png2, _n2, _m2 = _exportar(servicio, pid, panel, imagenes=[
        {"pieza_id": "arranque-tendencia",
         "png_base64": base64.b64encode(b"basura").decode()},
    ])
    _a2, _h2, filas2 = _pixeles(png2)
    assert not any(color in fila for fila in filas2)
    textos = _textos_caja(
        foto, "arranque-tendencia",
        descartadas={"arranque-tendencia"})
    assert "no se ha podido incrustar" in textos
    assert "mar 2026: 10" in textos
    # Sin imagen entregada: declaración y leyenda exacta.
    textos3 = _textos_caja(foto, "arranque-tendencia")
    assert "Sin imagen de este gráfico en el documento" in textos3
    assert "Leyenda con valores:" in textos3


def test_p10_panel_entero_muchas_piezas_y_tope_declarado(entorno):
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    base, _n, _m = _exportar(servicio, pid, panel)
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
    png, _n2, _m2 = _exportar(servicio, pid, panel,
                              definicion=definicion)
    # Una sola imagen alta con el panel entero, sin cortar piezas.
    assert _dimensiones(png)[1] > _dimensiones(base)[1] + 2000
    # Tope de altura legible: rechaza en llano, no recorta.
    definicion_larga = _definicion_marzo(panel)
    # El panel admite hasta 60 piezas: el tope se alcanza con
    # textos muy largos, no con más piezas de las que caben.
    for indice in range(50):
        definicion_larga["piezas"].append({
            "id": f"larga-{indice}", "tipo": "texto",
            "titulo": f"Nota larga {indice}",
            "posicion": {"x": 0, "y": 20 + indice, "ancho": 12,
                         "alto": 2},
            "datos": {"texto": ("Texto que alarga la imagen y se "
                                "envuelve en varias líneas dentro "
                                "de su caja sin truncarse. ") * 12},
            "opciones": {},
        })
    with pytest.raises(ValueError, match="demasiado largo"):
        _exportar(servicio, pid, panel, definicion=definicion_larga)


def test_p11_p12_pie_entero_y_documento_no_ventana(entorno):
    servicio, _reloj = entorno
    pid, fuente_id, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    foto = servicio.componer_foto_exportacion(
        pid, panel["id"], definicion=_definicion_marzo(panel))
    pie = " ".join(texto for texto, _n in _pie_lineas(foto))
    assert "Procedencia y frescura" in pie
    assert "ventas.csv" in pie
    assert "Recorte: Periodo: marzo de 2026" in pie
    assert "Exportado el" in pie
    assert "Europe/Madrid" in pie
    assert "Documento congelado local" in pie
    assert "actualizado ahora" not in pie.casefold()
    png, nombre, _m = _exportar(servicio, pid, panel)
    assert nombre == \
        "Tienda - Resumen de resultado - marzo de 2026 2026-12-18.png"
    servicio.recargar_fuente(
        pid, fuente_id, "ventas.csv",
        CSV.replace(b"11111112C,10", b"11111112C,90"))
    servicio.ejecutar_transformacion(pid)
    png2, _n2, _m2 = _exportar(servicio, pid, panel)
    # El ya generado no cambia; el nuevo cuenta la verdad nueva.
    assert png2 != png
    foto2 = servicio.componer_foto_exportacion(
        pid, panel["id"], definicion=_definicion_marzo(panel))
    assert "90 €" in _textos_caja(foto2, "arranque-medida")
    assert b"http://" not in png and b"https://" not in png


def test_p13_p15_titulo_vacio_y_caracter_no_escribible(entorno):
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    with pytest.raises(ValueError, match="título"):
        _exportar(servicio, pid, panel, titulo="  ")
    with pytest.raises(ValueError, match="demasiado largo"):
        _exportar(servicio, pid, panel, titulo="x" * 161)
    definicion = _definicion_marzo(panel)
    definicion["piezas"].append({
        "id": "nota-emoji", "tipo": "texto", "titulo": "Nota",
        "posicion": {"x": 0, "y": 9, "ancho": 4, "alto": 2},
        "datos": {"texto": "Ventas \U0001f600 de marzo."},
        "opciones": {},
    })
    with pytest.raises(ValueError, match="fuente del documento PNG"):
        _exportar(servicio, pid, panel, definicion=definicion)
    with pytest.raises(ValueError, match="título del documento"):
        _exportar(servicio, pid, panel, titulo="Marzo \u4e2d\u6587")


def test_p16_texto_largo_entero_y_tabla_con_tope_declarado(entorno):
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
    foto = servicio.componer_foto_exportacion(
        pid, panel["id"], definicion=definicion)
    textos = _textos_caja(foto, "conclusion")
    assert " ".join(largo.split()) in " ".join(textos.split())
    textos_tabla = _textos_caja(foto, "tabla-larga")
    assert "Ciudad 0" in textos_tabla
    assert "8 filas más de esta tabla" in textos_tabla
    png, _n, _m = _exportar(servicio, pid, panel, definicion=definicion)
    assert _dimensiones(png)[0] == 1600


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
    foto = servicio.componer_foto_exportacion(
        pid, panel["id"], definicion=definicion,
        confirmar_datos_viejos=True)
    assert "Aviso:" in _textos_caja(foto, "rota")
    png, _n, _m = _exportar(
        servicio, pid, panel, definicion=definicion,
        confirmar_datos_viejos=True)
    assert _dimensiones(png)[0] == 1600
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
    png2, _n2, _m2 = servicio.exportar_panel_png(
        pid, manual["id"], titulo="Manual de prueba")
    assert _dimensiones(png2)[0] == 1600
    foto_manual = servicio.componer_foto_exportacion(
        pid, manual["id"])
    assert "no hay recorte único" in (
        foto_manual["alcance"]["declaracion"])
    # Comparación contra foto histórica: ambas cifras fechadas.
    guardado = servicio.guardar_panel_dashboard(
        pid, panel["id"], definicion=_definicion_marzo(panel))
    historica = servicio.guardar_foto_panel(pid, panel["id"])
    servicio.recargar_fuente(
        pid, fuente_id, "ventas.csv",
        CSV.replace(b"11111112C,10", b"11111112C,90"))
    servicio.ejecutar_transformacion(pid)
    png3, _n3, _m3 = servicio.exportar_panel_png(
        pid, panel["id"], definicion=_definicion_marzo(guardado),
        titulo="Comparación marzo", foto_comparada_id=historica["id"])
    assert _dimensiones(png3)[1] > _dimensiones(png)[1]
    foto3 = servicio.componer_foto_exportacion(
        pid, panel["id"], definicion=_definicion_marzo(guardado),
        foto_comparada_id=historica["id"])
    from etlmaster.dashboard_exportacion_png import _caja_comparacion
    caja = _caja_comparacion(_fuente(), foto3)
    textos = " ".join(e[1] for e in caja.elementos if e[0] == "linea")
    assert "90 €" in textos and "10 €" in textos
    assert "+80 €" in textos


def test_escritor_directo_sin_foto_de_servicio():
    foto = {
        "proyecto": {"nombre": "Tienda"},
        "panel": {"nombre": "Resumen"},
        "exportada_texto": "18/12/2026 11:30",
        "zona": "Europe/Madrid",
        "contexto": {"recorte_declarado": ["Periodo: marzo de 2026"]},
        "alcance": {"tipo_panel": "arranque"},
        "avisos_datos": [],
        "personales": {"ocultadas": [], "incluidas": []},
        "piezas": [{
            "id": "m", "tipo": "indicador", "titulo": "Total",
            "posicion": {"x": 0, "y": 0, "ancho": 12, "alto": 2},
            "cifra": {"valor_formateado": "10 €"},
            "datos": {"valor": 10},
        }],
        "detalle": {},
        "salidas": [],
    }
    png = escribir_png_panel(deepcopy(foto), "Resumen marzo")
    assert _dimensiones(png)[0] == 1600
    with pytest.raises(ValueError, match="título"):
        escribir_png_panel(foto, " ")


def test_api_exportar_png(entorno):
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    cliente = TestClient(crear_app(servicio))
    base = f"/api/proyectos/{pid}/dashboard/paneles/{panel['id']}"
    cuerpo = {"definicion": _definicion_marzo(panel)}
    respuesta = cliente.post(base + "/exportar-png", json={
        **cuerpo, "titulo": "Resumen marzo",
        "imagenes": [{"pieza_id": "arranque-tendencia",
                      "png_base64": base64.b64encode(
                          _png_rgba()).decode()}],
    })
    assert respuesta.status_code == 200
    assert respuesta.headers["content-type"].startswith("image/png")
    assert "2026-12-18.png" in respuesta.headers[
        "content-disposition"]
    assert _dimensiones(respuesta.content)[0] == 1600
    # Título vacío: 422 en llano, sin documento.
    respuesta = cliente.post(base + "/exportar-png",
                             json={**cuerpo, "titulo": ""})
    assert respuesta.status_code == 422
    assert "título" in respuesta.json()["detail"]
    assert "/exportar-png" in API


def test_decodificar_png_todos_los_filtros():
    # La decodificación vectorizada (G3) da el mismo RGB que el
    # bucle por byte de G2 con cada filtro PNG.
    ancho, alto, paso = 5, 3, 3
    filas = [bytes((i * 37 + j * 11) % 256
                   for j in range(ancho * paso)) for i in range(alto)]

    def trozo(clase, cuerpo):
        return (struct.pack(">I", len(cuerpo)) + clase + cuerpo
                + struct.pack(">I", zlib.crc32(clase + cuerpo)
                              & 0xFFFFFFFF))

    for filtro in range(5):
        crudo = bytearray()
        anterior = bytes(ancho * paso)
        for fila in filas:
            filtrada = bytearray()
            for i, valor in enumerate(fila):
                izquierda = fila[i - paso] if i >= paso else 0
                arriba = anterior[i]
                arriba_izq = anterior[i - paso] if i >= paso else 0
                if filtro == 0:
                    predictor = 0
                elif filtro == 1:
                    predictor = izquierda
                elif filtro == 2:
                    predictor = arriba
                elif filtro == 3:
                    predictor = (izquierda + arriba) // 2
                else:
                    p = izquierda + arriba - arriba_izq
                    pa, pb, pc = (abs(p - izquierda), abs(p - arriba),
                                  abs(p - arriba_izq))
                    predictor = (izquierda if pa <= pb and pa <= pc
                                 else arriba if pb <= pc else arriba_izq)
                filtrada.append((valor - predictor) & 0xFF)
            crudo.append(filtro)
            crudo += filtrada
            anterior = fila
        png = (b"\x89PNG\r\n\x1a\n"
               + trozo(b"IHDR", struct.pack(
                   ">IIBBBBB", ancho, alto, 8, 2, 0, 0, 0))
               + trozo(b"IDAT", zlib.compress(bytes(crudo)))
               + trozo(b"IEND", b""))
        assert decodificar_png(png) == (ancho, alto, b"".join(filas))


# -- Corrección 2 F5 (0.11.155): residual título PDF/PNG/HTML -------

def test_correccion2_titulo_personal_tapado_png(entorno):
    # Un valor personal escrito en el título no viaja en los
    # píxeles ni en el nombre de archivo, tampoco si es de una
    # fila fuera del recorte (enero) ni si el DNI va con
    # separadores. Evidencia de píxeles: exportar con el título
    # secreto da exactamente la misma imagen que exportar con el
    # título ya tapado.
    servicio, _reloj = entorno
    pid, _f, _s = _proyecto(servicio)
    panel = servicio.crear_panel_arranque(pid)
    datos, nombre, _m = _exportar(
        servicio, pid, panel, titulo="../Persona Secreta2 y Persona Secreta0 "
              "11.111.112-C secreta2@ejemplo.es /etc/passwd")
    for secreto in ("Persona Secreta", "11111112C",
                    "11.111.112-C", "secreta2@ejemplo.es"):
        assert secreto.encode() not in datos, secreto
        assert secreto not in nombre, secreto
    assert "dato personal oculto" in nombre
    assert nombre.endswith("2026-12-18.png")
    secreto, nombre_secreto, _m = _exportar(
        servicio, pid, panel, titulo="Persona Secreta2")
    tapado, nombre_tapado, _m = _exportar(
        servicio, pid, panel,
        titulo="\u2022\u2022\u2022 (dato personal oculto)")
    assert secreto == tapado
    assert nombre_secreto == nombre_tapado
    # Con inclusión confirmada el título no se tapa (la imagen
    # cambia y el nombre lo lleva) y el pie lo declara.
    incluido, nombre_incluido, _m = _exportar(
        servicio, pid, panel, titulo="Persona Secreta2",
        incluir_personales=True)
    assert incluido != secreto
    assert "Persona Secreta2" in nombre_incluido
    foto = servicio.componer_foto_exportacion(
        pid, panel["id"], definicion=_definicion_marzo(panel),
        incluir_personales=True)
    pie = " ".join(texto for texto, _n in _pie_lineas(foto))
    assert "Personales incluidos porque se pidió expresamente" in pie


# -- Corrección F5 tras QA entera2 0.11.159: G3-16/G4-6 (0.11.160) --

def test_correccion_etiquetas_eje_captura_claro_png_html():
    # Parciales G3-16 (PNG) y G4-6 (HTML), misma raíz: la
    # captura en claro clonaba la opción con JSON (perdía el
    # formatter que acorta «semana del 09/02» a «09/02», el
    # interval de la tendencia y el formato € del eje), el
    # margen de documento nunca se aplicaba porque getOption()
    # devuelve el grid como array, y rotaba todo eje de
    # categorías sin margen: primera etiqueta y marca superior
    # cortadas en el borde. La leyenda exacta del servidor no
    # se toca y sigue llevando todas las cifras.
    ini = JS.index("function capturarGraficoEnClaro")
    fin = JS.index("function capturarImagenesGraficos")
    captura = JS[ini:fin]
    # Clon que conserva funciones, sin clon JSON.
    assert "JSON.parse(JSON.stringify" not in captura
    assert "const clonar" in captura
    assert "WeakMap" in captura
    # Margen aplicado a cada grid, array u objeto, con aire
    # arriba/lados/abajo según orientación y escala.
    assert "[].concat(opcion.grid || [])" in captura
    assert "containLabel: true" in captura
    assert "hayLeyenda" in captura
    assert "hayEscala" in captura
    # Rotación solo en categoría horizontal sin nombre envuelto;
    # el interval de pantalla se conserva (no se borra).
    assert "esX && !eje.axisLabel.width ? 25 : 0" in captura
    assert "delete eje.axisLabel.interval" not in captura
    # Nombre envuelto a letra de documento sin líneas pisadas y
    # nombre de eje centrado (no cortado en el borde).
    assert "eje.axisLabel.lineHeight = 24" in captura
    assert 'eje.nameLocation = "middle"' in captura
    # El mismo camino sirve a PNG y HTML; el PDF no pasa por él.
    assert 'formato === "png" || formato === "html"' in JS
