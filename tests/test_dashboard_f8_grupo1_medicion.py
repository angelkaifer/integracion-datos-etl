"""F8 Grupo 1: medición honesta (matriz 16 puntos).

D1 presupuestos (algo verdadero ≤3 s, panel 100.000 ≤10 s,
interacción ≤1 s o dice trabajando, detalle ≤2 s), D2 declarar
lo medido, D4 salidas y D6/D7 quedan para sus grupos. G1 mide
antes de tocar: siembra determinista y banco repetible fuera
del producto (``f8_siembra_medicion.py``), sin optimizar, sin
cambiar límites y sin tocar Programar. La medición pesada
(1k→1M, paneles, exportaciones) corre con el guion en la app
real; aquí se fijan siembra, cuentas a mano y el banco con
volúmenes de suite. El equipo Windows de Angel (p.15) se mide
con el mismo guion en su PC: sin esa pasada no hay promesa D2.
"""
import json
from copy import deepcopy
from pathlib import Path

import pytest

from etlmaster import __version__
from etlmaster.aplicacion import Servicio
from etlmaster.ejecucion import (
    FILAS_MUESTRA_ALMACEN,
    MAX_FILAS_PASO_COMPLETO,
)
from etlmaster.persistencia import crear_repositorio
from f8_siembra_medicion import (
    PRESUPUESTOS,
    VOLUMENES,
    csv_siembra,
    cuentas_mano,
    definicion_piezas,
    definicion_todo,
    juzgar,
    medir,
    sembrar_proyecto,
)

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(
    encoding="utf-8")


@pytest.fixture()
def entorno(tmp_path):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/f8g1.db")
    servicio = Servicio(repo, retencion_cargas=0,
                        datos_dir=tmp_path / "datos")
    pid = sembrar_proyecto(servicio, 1_000)
    panel = servicio.crear_panel_arranque(pid)
    yield servicio, pid, panel
    servicio.detener_programador()
    repo.cerrar()


def _valor(respuesta, pieza_id="arranque-medida"):
    pieza = next(p for p in respuesta["piezas"]
                 if p["id"] == pieza_id)
    return pieza["datos"].get("valor")


def test_p1_siembra_determinista_y_cuentas_a_mano(entorno):
    # Misma generación, mismos bytes, en cada corrida.
    assert csv_siembra(1_000) == csv_siembra(1_000)
    assert csv_siembra(1_000) != csv_siembra(1_001)
    # Cuentas a mano de la siembra (datos-siembra-qa-f8.md).
    assert cuentas_mano(1_000)["suma"] == 5_500
    assert cuentas_mano(10_000)["suma"] == 55_000
    assert cuentas_mano(100_000)["suma"] == 550_000
    assert cuentas_mano(200_000)["suma"] == 1_100_000
    assert cuentas_mano(200_001)["suma"] == 1_100_001
    assert cuentas_mano(1_000_000)["suma"] == 5_500_000
    cien_mil = cuentas_mano(100_000)["por_provincia"]
    assert cien_mil["Sevilla"] == {"filas": 25_000, "suma": 125_000}
    assert cien_mil["Málaga"] == {"filas": 25_000, "suma": 150_000}
    assert cien_mil["Córdoba"] == {"filas": 25_000, "suma": 125_000}
    assert cien_mil["Granada"] == {"filas": 25_000, "suma": 150_000}
    # La app sembrada da la cuenta a mano, no otra.
    servicio, pid, panel = entorno
    respuesta = servicio.recalcular_interaccion_dashboard(
        pid, definicion_todo(panel), ["arranque-medida"])
    assert _valor(respuesta) == 5_500


def test_p2_p3_presupuestos_d1_juzgados_con_cifra(entorno):
    assert PRESUPUESTOS == {
        "algo_verdadero": 3.0,
        "panel_completo_100k": 10.0,
        "interaccion": 1.0,
        "detalle": 2.0,
    }
    assert juzgar("algo_verdadero", 2.9)["cumple"] is True
    assert juzgar("algo_verdadero", 3.1)["cumple"] is False
    assert juzgar("panel_completo_100k", 10.0)["cumple"] is True
    assert juzgar("interaccion", 1.4)["cumple"] is False
    # En suite, el panel sembrado pinta muy por debajo de D1;
    # la cifra de 100.000 sale del guion en la app real.
    servicio, pid, _panel = entorno
    dashboard, segundos = medir(lambda: servicio.dashboard(pid))
    assert segundos <= PRESUPUESTOS["algo_verdadero"]
    piezas = dashboard["paneles"][0]["definicion"]["piezas"]
    assert any((p.get("datos") or {}).get("valor") is not None
               for p in piezas)


def test_p4_200k_dentro_o_fuera_con_cifra():
    # El volumen prometido D2 se decide con la cifra medida del
    # guion; el almacén ya guarda entero hasta 200.000.
    assert MAX_FILAS_PASO_COMPLETO == 200_000
    assert 200_000 in VOLUMENES and 200_001 in VOLUMENES
    assert cuentas_mano(200_000)["media"] == 5.5


def test_p5_por_encima_muestra_declarada_sin_silencio():
    assert FILAS_MUESTRA_ALMACEN == 1_000
    assert 1_000_000 in VOLUMENES
    # La declaración en pantalla ya existe y el guion la recoge
    # en avisos_muestra para 200.001 y 1.000.000.
    guion = (RAIZ / "tests/f8_siembra_medicion.py").read_text(
        encoding="utf-8")
    assert "avisos_muestra" in guion


def test_p6_interaccion_cruce_cuadra(entorno):
    servicio, pid, panel = entorno
    definicion = definicion_todo(panel)
    definicion.setdefault("arranque", {})["interaccion"] = {
        "cruce": {"columna": "provincia", "valor": "Málaga",
                  "pieza_id": "arranque-desglose"},
        "comparacion": None}
    respuesta, segundos = medir(
        lambda: servicio.recalcular_interaccion_dashboard(
            pid, definicion, ["arranque-medida"]))
    # Málaga con 1.000 filas: 1.500 € a mano.
    assert _valor(respuesta) == 1_500
    assert segundos <= PRESUPUESTOS["interaccion"]


def test_p7_detalle_total_entero_y_suma(entorno):
    servicio, pid, panel = entorno
    detalle, segundos = medir(
        lambda: servicio.detalle_interaccion_dashboard(
            pid, definicion_todo(panel), "arranque-medida",
            buscar="Sevilla", orden_columna="importe",
            orden_direccion="desc"))
    assert detalle["total_filas"] == 250
    assert detalle["suma_medida"] == 1_250
    # Sevilla (i mód 4 = 0) nunca lleva importe 10: su máximo
    # sembrado es 9 (i mód 10 ∈ {0,2,4,6,8}).
    assert detalle["filas"][0]["importe"] == 9
    assert segundos <= PRESUPUESTOS["detalle"]


def test_p8_paneles_10_30_60(entorno):
    servicio, pid, panel = entorno
    for cuantas in (10, 30, 60):
        definicion = definicion_piezas(panel, cuantas)
        assert len(definicion["piezas"]) == cuantas
        respuesta = servicio.recalcular_interaccion_dashboard(
            pid, deepcopy(definicion),
            [p["id"] for p in definicion["piezas"]])
        assert _valor(respuesta) == 5_500


def test_p9_mapa_geometria_versionada():
    geo = RAIZ / "src/etlmaster/activos/geo-espana"
    for nombre in ("espana.geojson", "provincias.geojson",
                   "indice.json"):
        assert (geo / nombre).stat().st_size > 0
    assert list((geo / "municipios").glob("*.geojson"))
    guion = (RAIZ / "tests/f8_siembra_medicion.py").read_text(
        encoding="utf-8")
    assert "con_municipio=True" in guion
    assert "geometria_bytes" in guion


def test_p10_exportaciones_cifras_de_pantalla(entorno):
    servicio, pid, panel = entorno
    definicion = definicion_todo(panel)
    datos, nombre, mime = servicio.exportar_panel_datos(
        pid, panel["id"], formato_datos="csv",
        definicion=deepcopy(definicion), titulo="Ventas")
    assert nombre.endswith(".csv") and "csv" in mime
    assert b"5.500" in datos or b"5500" in datos
    for exportar in (servicio.exportar_panel_pdf,
                     servicio.exportar_panel_png,
                     servicio.exportar_panel_html):
        datos, _nombre, _mime = exportar(
            pid, panel["id"], definicion=deepcopy(definicion),
            titulo="Ventas")
        assert len(datos) > 0


def test_p11_viajan_piezas_no_filas(entorno):
    servicio, pid, panel = entorno
    respuesta = servicio.recalcular_interaccion_dashboard(
        pid, definicion_todo(panel),
        [p["id"] for p in panel["definicion"]["piezas"]])
    crudo = json.dumps(respuesta, default=str)
    # 1.000 filas sembradas no viajan: viajan piezas cocinadas.
    assert "C999" not in crudo
    assert len(crudo.encode()) < len(csv_siembra(1_000))


def test_p12_cache_sin_cifra_vieja(entorno, tmp_path):
    servicio, pid, panel = entorno
    definicion = definicion_todo(panel)
    primera = servicio.recalcular_interaccion_dashboard(
        pid, deepcopy(definicion), ["arranque-medida"])
    segunda = servicio.recalcular_interaccion_dashboard(
        pid, deepcopy(definicion), ["arranque-medida"])
    assert _valor(primera) == _valor(segunda) == 5_500
    # Al cambiar los datos, ninguna cifra vieja sobrevive.
    otro = sembrar_proyecto(servicio, 10_000,
                            nombre="Medición F8 10000")
    panel_otro = servicio.crear_panel_arranque(otro)
    respuesta = servicio.recalcular_interaccion_dashboard(
        otro, definicion_todo(panel_otro), ["arranque-medida"])
    assert _valor(respuesta) == 55_000


def test_p13_memoria_medida_en_el_guion():
    guion = (RAIZ / "tests/f8_siembra_medicion.py").read_text(
        encoding="utf-8")
    assert "rss_mb" in guion and "ru_maxrss" in guion


def test_p14_repetible_mismo_veredicto(entorno):
    servicio, pid, _panel = entorno
    _d, primera = medir(lambda: servicio.dashboard(pid))
    _d, segunda = medir(lambda: servicio.dashboard(pid))
    assert juzgar("algo_verdadero", primera)["cumple"] == \
        juzgar("algo_verdadero", segunda)["cumple"] is True
    guion = (RAIZ / "tests/f8_siembra_medicion.py").read_text(
        encoding="utf-8")
    assert "dashboard_repetido_s" in guion
    assert "dashboard_frio_s" in guion
    assert "dashboard_caliente_s" in guion


def test_p15_dos_equipos_peor_manda_declarado():
    # El guion declara equipo y se corre igual en VM y en el
    # Windows de Angel; sin la pasada Windows no se promete D2.
    guion = (RAIZ / "tests/f8_siembra_medicion.py").read_text(
        encoding="utf-8")
    assert '"equipo"' in guion and "platform.platform()" in guion
    assert "Windows de Angel" in guion


def test_p16_cuello_por_tramo_no_lento_en_general():
    guion = (RAIZ / "tests/f8_siembra_medicion.py").read_text(
        encoding="utf-8")
    for tramo in ("dashboard_frio_s", "recalculo_todo_s",
                  "interacciones", "paneles", "exportaciones",
                  "detalle_buscar_ordenar"):
        assert tramo in guion


def test_correccion_detalle_orden_y_busqueda_sin_cambiar_cifras(entorno):
    # Corrección tras QA 0.11.199 p.7: buscar/ordenar ya no es
    # cuadrático ni re-normaliza por celda; total, suma y orden
    # (huecos al final, estable) son los de antes.
    servicio, pid, panel = entorno
    definicion = definicion_todo(panel)
    detalle = servicio.detalle_interaccion_dashboard(
        pid, deepcopy(definicion), "arranque-medida",
        buscar="malaga", orden_columna="importe",
        orden_direccion="asc")
    # «malaga» sin acento encuentra Málaga: 250 filas, 1.500 €.
    assert detalle["total_filas"] == 250
    assert detalle["suma_medida"] == 1_500
    importes = [f["importe"] for f in detalle["filas"]]
    assert importes == sorted(importes)
    assert importes[0] == 2  # Málaga (i mód 4 = 1): mínimo 2
    descendente = servicio.detalle_interaccion_dashboard(
        pid, deepcopy(definicion), "arranque-medida",
        buscar="Sevilla", orden_columna="importe",
        orden_direccion="desc")
    assert descendente["total_filas"] == 250
    assert descendente["suma_medida"] == 1_250
    assert descendente["filas"][0]["importe"] == 9


def test_correccion_cache_por_huella_honesta_y_acotada(entorno):
    # Corrección p.2/p.6/p.12: misma huella reutiliza filas y
    # perfil refrescando lo volátil; huella distinta no reutiliza
    # nada y la caché está acotada en filas.
    servicio, pid, _panel = entorno
    servicio.dashboard(pid)
    finales = servicio._salidas_finales_para_arranque(pid)
    salida = next(s for s in finales if s["filas"])
    assert salida["_cache_dashboard"] is not None
    perfil = servicio._perfil_de_salida(salida)
    salida["nombre"] = "Nombre de hoy"
    salida["estado_datos"] = {"codigo": "cambios_sin_ejecutar",
                              "etiqueta": "Cambios sin ejecutar",
                              "ejecutado_en": None}
    reutilizado = servicio._perfil_de_salida(salida)
    assert reutilizado["nombre"] == "Nombre de hoy"
    assert reutilizado["estado_datos"]["codigo"] == \
        "cambios_sin_ejecutar"
    assert reutilizado["columnas"] == perfil["columnas"]
    # Huella distinta: ninguna entrada vieja se sirve.
    assert servicio._cache_dashboard_obtener(
        pid, salida["id"], "huella-distinta") is None
    # Tope declarado: una salida por encima no entra en caché.
    assert servicio._cache_dashboard_guardar(
        pid, "otra", "huella", [{}] * (
            servicio._MAX_FILAS_CACHE_DASHBOARD + 1)) is None


def test_correccion_piezas_duplicadas_mismos_datos_sin_contaminar(entorno):
    # Corrección p.8: piezas idénticas comparten cálculo en la
    # petición y cada una recibe su copia de datos.
    servicio, pid, panel = entorno
    definicion = definicion_piezas(panel, 14)
    respuesta = servicio.recalcular_interaccion_dashboard(
        pid, deepcopy(definicion),
        [p["id"] for p in definicion["piezas"]])
    por_id = {p["id"]: p["datos"] for p in respuesta["piezas"]}
    assert por_id["arranque-medida"]["valor"] == 5_500
    assert por_id["copia-7"]["valor"] == 5_500
    por_id["copia-7"]["valor"] = -1
    assert por_id["arranque-medida"]["valor"] == 5_500


def test_correccion_avisos_salud_extremo_sigue_avisando():
    # Corrección p.8: acotar el reparseo de _avisos_salud no
    # apaga el aviso de extremo cuando sí hay extremo buscado.
    from etlmaster.dashboard_arranque import _avisos_salud, perfilar_salida

    filas = [{"fecha": "2025-01-01", "provincia": "Sevilla",
              "importe": 10} for _ in range(200)]
    filas.append({"fecha": "2025-01-02", "provincia": "Sevilla",
                  "importe": 99999})
    salida = {
        "id": "s1", "nombre": "ventas",
        "columnas": [{"nombre": "fecha", "tipo": "fecha"},
                     {"nombre": "provincia", "tipo": "texto"},
                     {"nombre": "importe", "tipo": "numero"}],
        "filas": filas, "num_filas": len(filas), "completo": True,
        "estado_datos": {"codigo": "actual"},
        "fuentes_alimentadoras": [],
    }
    perfil = perfilar_salida(salida)
    mensajes = [m for _n, m, _d in _avisos_salud(salida, perfil, "todo")]
    assert any("extremo" in m or "imposible" in m for m in mensajes)


def test_version_y_sin_tocar_programar():
    assert __version__ == "0.11.201"
    assert 'version = "0.11.201"' in (
        RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.201" in HTML


def test_correccion2_ocultar_repetidos_mismo_tapado():
    # Corrección 2 tras re-QA 0.11.201 p.10: memoizar por valor
    # distinto no destapa nada: personal sembrado, teléfono y
    # correo de la red libre y enseñable exento, repetidos.
    from etlmaster.dashboard_exportacion import (
        TEXTO_PERSONAL_OCULTO, ocultar_valores_personales)

    fila = {"telefono": "612345678",
            "nota": "llama al 612 345 678 o escribe a ana@ejemplo.es",
            "provincia": "Sevilla", "tienda": "954123456"}
    filas = [dict(fila) for _ in range(50)]
    salida = ocultar_valores_personales(
        filas, ["telefono"], {"612345678"}, red_libre=True,
        valores_ensenables={"954123456"})
    for tapada in salida:
        assert "telefono" not in tapada
        assert "612" not in tapada["nota"]
        assert "ana@ejemplo.es" not in tapada["nota"]
        assert TEXTO_PERSONAL_OCULTO in tapada["nota"]
        assert tapada["provincia"] == "Sevilla"
        assert tapada["tienda"] == "954123456"
    # Sin dígito ni «@» la red libre no toca el texto (salida
    # inmediata de la corrección); un correo de 8+ sí tapa.
    assert ocultar_valores_personales(
        ["Sevilla", "escribe a ana@b.es"], [], set(),
        red_libre=True) == [
        "Sevilla", "escribe a " + TEXTO_PERSONAL_OCULTO]


def test_correccion2_texto_seguro_hoja_mismo_resultado():
    # Corrección 2 p.10: salida inmediata sin regex solo cuando
    # el primer carácter no puede ser fórmula ni despojo.
    from etlmaster.formatos import _texto_seguro_hoja

    assert _texto_seguro_hoja("Sevilla") == "Sevilla"
    assert _texto_seguro_hoja("2025-01-01") == "2025-01-01"
    assert _texto_seguro_hoja("=HYPERLINK(x)") == "'=HYPERLINK(x)"
    assert _texto_seguro_hoja(" =HYPERLINK(x)") == "' =HYPERLINK(x)"
    assert _texto_seguro_hoja("-123,45") == "-123,45"
    assert _texto_seguro_hoja("-2+3") == "'-2+3"
    assert _texto_seguro_hoja("-1h 30min") == "-1h 30min"
    assert _texto_seguro_hoja("") == ""


def test_correccion2_tabla_detalle_repetidos_misma_tabla():
    # Corrección 2 p.10: valor tipado y ruta omitida memoizados
    # por valor distinto; bool y entero no se confunden.
    from etlmaster.dashboard_exportacion_datos import _tabla_detalle

    detalle = {
        "columnas": [{"nombre": "importe", "tipo": "numero"},
                     {"nombre": "nota", "tipo": "texto"},
                     {"nombre": "activo", "tipo": "texto"}],
        "filas": [{"importe": "10.50", "nota": "/home/angel/x.csv",
                   "activo": True},
                  {"importe": "10.50", "nota": "/home/angel/x.csv",
                   "activo": 1},
                  {"importe": "no-numero", "nota": "Sevilla",
                   "activo": True}] * 20,
    }
    tabla = _tabla_detalle(detalle)
    assert tabla.filas[0]["importe"] == 10.5
    assert tabla.filas[0]["nota"] == "[ruta del equipo omitida]"
    assert tabla.filas[0]["activo"] is True
    assert tabla.filas[1]["activo"] == 1
    assert tabla.filas[2]["importe"] is None
    assert tabla.filas[2]["nota"] == "Sevilla"


def test_correccion2_exportaciones_cifras_en_archivo(entorno):
    # Corrección 2 p.10: las cifras van dentro del archivo, no
    # solo cabecera/tamaño: CSV/PDF/HTML llevan la suma de la
    # siembra (1.000 filas, periodo todo: 5.500 €) y el PNG es
    # PNG de verdad (su cifra se mira en la medición real).
    servicio, pid, panel = entorno
    definicion = definicion_todo(panel)
    csv_datos, _n, _m = servicio.exportar_panel_datos(
        pid, panel["id"], formato_datos="csv",
        definicion=deepcopy(definicion), titulo="Ventas")
    assert "5.500" in csv_datos.decode("utf-8-sig")
    xlsx_datos, _n, _m = servicio.exportar_panel_datos(
        pid, panel["id"], formato_datos="xlsx",
        definicion=deepcopy(definicion), titulo="Ventas")
    assert xlsx_datos[:2] == b"PK"
    pdf_datos, _n, _m = servicio.exportar_panel_pdf(
        pid, panel["id"], definicion=deepcopy(definicion),
        titulo="Ventas")
    assert pdf_datos.startswith(b"%PDF")
    assert b"5.500" in pdf_datos
    png_datos, _n, _m = servicio.exportar_panel_png(
        pid, panel["id"], definicion=deepcopy(definicion),
        titulo="Ventas")
    assert png_datos.startswith(b"\x89PNG")
    html_datos, _n, _m = servicio.exportar_panel_html(
        pid, panel["id"], definicion=deepcopy(definicion),
        titulo="Ventas")
    assert "5.500" in html_datos.decode("utf-8")
