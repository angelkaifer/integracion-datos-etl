"""Parciales QA ciega grupo 6 (0.11.94 -> 0.11.95, versión 0.11.96).

Cuatro focos: foco que caía en BODY al tabular saliendo del
inspector «De dónde sale»; mapa/calor sin propuesta ni conclusión
verificable (latitud/longitud sin mapa, calor sin proponer y con
conclusión «sin valores»); pieza en espera de R sin ámbar ni
acciones en el dashboard; y concordancia semana/año inalcanzable
en pantalla. La QA ciega la hace otro; aquí solo dirigidos.
"""

from datetime import date, timedelta
from pathlib import Path

from etlmaster import __version__
from etlmaster.dashboard_paneles import validar_definicion
from etlmaster.dashboard_arranque import (
    calcular_pieza_arranque,
    componer_arranque,
    perfilar_salida,
)

RAIZ = Path(__file__).resolve().parent.parent
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(encoding="utf-8")
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")


def _salida(filas, columnas):
    return {
        "id": "s1",
        "nombre": "Ventas",
        "columnas": [{"nombre": n, "tipo": t} for n, t in columnas],
        "filas": filas,
        "num_filas": len(filas),
        "completo": True,
        "estado_datos": {"codigo": "actual", "etiqueta": "al día"},
    }


def test_version_parciales_grupo6():
    assert __version__ == "0.11.117"
    assert "dashboard.js?v=0.11.117" in HTML


def test_foco_procedencia_no_cae_en_body():
    # Tab circula dentro del diálogo flotante y cerrar devuelve el
    # foco a un control vivo, nunca al cuerpo.
    assert "function atraparTabProcedencia" in JS
    assert 'addEventListener("keydown",\n      atraparTabProcedencia)' in JS
    assert "function devolverFocoSinCaerEnBody" in JS
    # D2 QA ciega 0.11.105: con selector equivalente tras repintado.
    assert "devolverFocoSinCaerEnBody(focoAntesProcedencia," in JS
    assert "devolverFocoSinCaerEnBody(focoAntesInspector," in JS


def _salida_geo_calor():
    filas = []
    inicio = date(2025, 1, 6)
    for i in range(120):
        filas.append({
            "fecha": (inicio + timedelta(weeks=i % 60)).isoformat(),
            "canal": ["tienda", "web", "telefono"][i % 3],
            "cliente": ["ana", "luis", "marta", "paco"][i % 4],
            "importe": 50 + (i % 7) * 10,
            "unidades": 1 + i % 5,
            "latitud": 36.7 + (i % 10) * 0.31,
            "longitud": -6.3 + (i % 12) * 0.47,
        })
    return _salida(filas, [
        ("fecha", "fecha"), ("canal", "texto"), ("cliente", "texto"),
        ("importe", "numero"), ("unidades", "entero"),
        ("latitud", "numero"), ("longitud", "numero"),
    ])


def test_latitud_longitud_proponen_mapa_de_puntos():
    salida = _salida_geo_calor()
    perfil = perfilar_salida(salida)
    coords = {c["nombre"]: c for c in perfil["columnas"]}
    assert coords["latitud"]["coordenada"] == "latitud"
    assert coords["longitud"]["coordenada"] == "longitud"
    # Una coordenada no es medida que se suma.
    assert coords["latitud"]["es_medida"] is False
    assert perfil["medida_principal"] == "importe"
    arranque = componer_arranque(salida)
    claves = {p["clave"] for p in arranque["propuestas"]}
    assert "mapa-puntos" in claves
    propuesta = next(p for p in arranque["propuestas"]
                     if p["clave"] == "mapa-puntos")
    datos = calcular_pieza_arranque(
        propuesta["pieza"], salida, perfil, "todo")
    assert datos["tipo_grafico"] == "mapa_puntos"
    assert len(datos["puntos"]) == 120
    assert "Cada punto es una fila en su sitio" in datos["resumen"]
    assert datos["tabla_exacta"]["filas"][0].keys() == {"longitud", "latitud"}
    # La receta se puede guardar en el panel (no solo proponer).
    definicion = validar_definicion({"piezas": [propuesta["pieza"]]})
    assert definicion["piezas"][0]["opciones"]["arranque"]["rol"] == "mapa_puntos"


def test_mapa_calor_se_propone_y_concluye_con_cifras():
    salida = _salida_geo_calor()
    perfil = perfilar_salida(salida)
    arranque = componer_arranque(salida)
    calor = [p for p in arranque["propuestas"]
             if p["clave"].startswith("mapa-calor-")]
    assert calor, [p["clave"] for p in arranque["propuestas"]]
    datos = calcular_pieza_arranque(calor[0]["pieza"], salida, perfil, "todo")
    assert datos["tipo_grafico"] == "mapa_calor"
    assert datos["puntos"]
    assert all(p["extras"]["valor"] is not None for p in datos["puntos"])
    # La conclusión lee extras.valor, no la categoría de y.
    assert 'datos.tipo_grafico === "mapa_calor"' in JS
    assert "es la celda mayor con" in JS
    assert 'datos.tipo_grafico === "mapa_puntos"' in JS
    assert '"Mapa de puntos"' in JS and '"Mapa de calor"' in JS


def test_pieza_espera_r_ambar_con_acciones_en_dashboard():
    assert "pieza-espera-r" in JS
    assert 'datos.motivo === "espera_r"' in JS
    assert "aviso-caja pieza-aviso pieza-espera-r" in JS
    assert "accionesRHtml()" in JS.split("pieza-espera-r")[1][:400]
    # Sin contraste dentro de pieza propia también se pinta.
    assert "function avisosRPropiaHtml" in JS
    assert "sin contraste de R" in HTML  # regex esAvisoFaltaR


def _frases_visibles(salida):
    """Resumen de indicador y tendencia tal como se pintan."""
    perfil = perfilar_salida(salida)
    arranque = componer_arranque(salida)
    frases = []
    for pieza in arranque["definicion"]["piezas"]:
        rol = (pieza.get("opciones") or {}).get("arranque", {}).get("rol")
        if rol in ("indicador_medida", "tendencia"):
            datos = calcular_pieza_arranque(pieza, salida, perfil, "ultimo")
            frases.append(datos.get("resumen") or "")
    return perfil, " ".join(frases)


def test_semana_incompleta_alcanzable_en_pantalla():
    # 35 días con 3 filas/día terminando en miércoles: comparación
    # semanal y arranque en «último» (>50 filas).
    fin = date(2026, 12, 16)  # miércoles
    filas = [{
        "fecha": (fin - timedelta(days=d)).isoformat(),
        "importe": 100 + d,
        "canal": ["tienda", "web"][d % 2],
    } for d in range(35) for _ in range(3)]
    salida = _salida(filas, [("fecha", "fecha"), ("importe", "numero"),
                             ("canal", "texto")])
    perfil, frases = _frases_visibles(salida)
    assert perfil["rango_tiempo"]["granularidad_comparacion"] == "semana"
    assert "la semana termina el 20/12/2026" in frases
    assert "el semana" not in frases


def test_ano_incompleto_alcanzable_en_pantalla():
    # Diario 2024-01-01 a 2026-06-15: comparación anual, año a medias.
    inicio = date(2024, 1, 1)
    filas = [{
        "fecha": (inicio + timedelta(days=d)).isoformat(),
        "importe": 100 + d % 9,
        "canal": ["tienda", "web"][d % 2],
    } for d in range((date(2026, 6, 15) - inicio).days + 1)]
    salida = _salida(filas, [("fecha", "fecha"), ("importe", "numero"),
                             ("canal", "texto")])
    perfil, frases = _frases_visibles(salida)
    assert perfil["rango_tiempo"]["granularidad_comparacion"] == "ano"
    assert "el año termina el 31/12/2026" in frases
    assert "la año" not in frases
