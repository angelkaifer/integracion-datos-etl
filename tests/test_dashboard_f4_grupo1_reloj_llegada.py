"""F4 Grupo 1: reloj de verdad de llegada (matriz 16 puntos).

Llegada (última carga de cada alimentadora, manda la más antigua)
≠ ejecución (resultado guardado que se enseña). D4 vía, D5 Madrid
declarada, D6 alcance salida del arranque. Sin chip (G3), sin
botón (G4), sin tocar Programar.
"""
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from etlmaster import __version__
from etlmaster.aplicacion import Servicio
from etlmaster.dashboard_arranque import (
    _frescura_llana,
    calcular_pieza_arranque,
    componer_arranque,
    perfilar_salida,
)
from etlmaster.persistencia import crear_repositorio

RAIZ = Path(__file__).resolve().parents[1]
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(encoding="utf-8")
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
AHORA = datetime(2026, 12, 18, 12, 0, tzinfo=UTC)


def _salida(fuentes, ejecutado="2026-12-18T11:00:00+00:00",
            codigo="actual", etiqueta="Ejecutado y al día"):
    return {
        "id": "s1", "nombre": "Ventas",
        "columnas": [{"nombre": "fecha", "tipo": "fecha"},
                     {"nombre": "importe", "tipo": "numero"}],
        "filas": [{"fecha": "2026-12-01", "importe": 100},
                  {"fecha": "2026-12-02", "importe": 50}],
        "num_filas": 2, "completo": True,
        "estado_datos": {"codigo": codigo, "etiqueta": etiqueta,
                         "ejecutado_en": ejecutado},
        "fuentes_alimentadoras": fuentes,
    }


def _fuente(nombre="ventas.csv", origen="archivo", dias=30, **extra):
    llegada = (AHORA - timedelta(days=dias)).isoformat() if dias is not None else None
    return {"id": nombre, "nombre": nombre, "origen": origen,
            "llegada_en": llegada, "num_filas": 2, "aviso_total": 0,
            "sin_cargar": llegada is None, "recarga_identica": False, **extra}


def test_p1_llegada_antigua_no_se_disfraza_de_ejecucion_hoy():
    perfil = perfilar_salida(_salida([_fuente(dias=30)]))
    texto = _frescura_llana(perfil, ahora=AHORA)
    assert texto == "datos llegados hace 30 días · ejecutado hace 1 hora"
    assert "actualizado ahora mismo" not in texto


def test_p2_manda_la_mas_antigua_y_la_nombra():
    salida = _salida([_fuente("hoy.csv", dias=0), _fuente("vieja.csv", dias=10)])
    arranque = componer_arranque(salida)
    reloj = arranque["contexto"]["reloj"]
    assert reloj["fuente_mas_antigua"] == "vieja.csv"
    assert reloj["llegada_en"] == (AHORA - timedelta(days=10)).isoformat()
    assert arranque["contexto"]["llegada_en"] == reloj["llegada_en"]
    texto = _frescura_llana(arranque["perfil"], ahora=AHORA)
    assert "hace 10 días (lo más antiguo, «vieja.csv»)" in texto


def test_p4_sin_cargar_manda_y_no_inventa_fecha():
    perfil = perfilar_salida(_salida([_fuente(dias=0), _fuente("Ventas", dias=None)]))
    texto = _frescura_llana(perfil, ahora=AHORA)
    assert texto.startswith("«Ventas» aún sin cargar")
    assert "hace 0" not in texto


def test_p5_sin_ejecutar_se_dice_aparte():
    perfil = perfilar_salida(_salida([_fuente(dias=2)], ejecutado=None,
                                     codigo="sin_ejecutar", etiqueta="Sin ejecutar"))
    assert _frescura_llana(perfil, ahora=AHORA) == \
        "datos llegados hace 2 días · sin ejecutar todavía"


def test_p6_carga_nueva_sin_ejecutar_declara_lo_ensenado():
    perfil = perfilar_salida(_salida(
        [_fuente(dias=0)], ejecutado="2026-12-17T12:00:00+00:00",
        codigo="cambios_sin_ejecutar", etiqueta="Cambios sin ejecutar"))
    texto = _frescura_llana(perfil, ahora=AHORA)
    assert "llegó dato nuevo y lo que se ve es de la ejecución anterior" in texto
    assert "ejecutado hace 1 día" in texto


def test_p9_p11_p13_procedencia_via_madrid_y_alcance():
    # Llegada 2026-11-18T12:00Z = 13:00 Madrid (invierno, UTC+1).
    salida = _salida([_fuente(dias=30),
                      _fuente("clientes", origen="base_datos", dias=1)])
    arranque = componer_arranque(salida)
    proc = arranque["contexto"]["procedencia"]
    assert "la trajiste tú, a mano, desde un archivo" in proc
    assert "desde una tabla de tu base de datos" in proc
    assert "18/11/2026 a las 13:00 (hora de Madrid)" in proc
    assert "Este reloj es de esa salida" in proc
    assert "conservan su procedencia propia" in proc


def test_p8_recarga_identica_en_procedencia():
    salida = _salida([_fuente(dias=0, recarga_identica=True)])
    proc = componer_arranque(salida)["contexto"]["procedencia"]
    assert "los datos no han cambiado" in proc


def test_p10_procedencia_pieza_regenerada_con_llegada_nueva():
    salida = _salida([_fuente(dias=30)])
    arranque = componer_arranque(salida)
    pieza = arranque["definicion"]["piezas"][0]
    antes = calcular_pieza_arranque(pieza, salida, arranque["perfil"], "todo")
    assert "18/11/2026" in antes["extras"]["procedencia"]
    salida2 = _salida([_fuente(dias=0)])
    perfil2 = perfilar_salida(salida2)
    despues = calcular_pieza_arranque(pieza, salida2, perfil2, "todo")
    assert "18/12/2026" in despues["extras"]["procedencia"]


def test_p12_fecha_futura_se_declara_no_se_disfraza():
    perfil = perfilar_salida(_salida([_fuente(dias=-2)]))
    texto = _frescura_llana(perfil, ahora=AHORA)
    assert "fecha futura" in texto and "hace -" not in texto
    assert "ahora mismo" not in texto.split("·")[0]


def test_p14_foto_fija_dice_que_es_foto():
    perfil = perfilar_salida(_salida([_fuente("cierre", origen="foto", dias=15)]))
    texto = _frescura_llana(perfil, ahora=AHORA)
    assert texto.startswith("datos de foto fija de hace 15 días, no se actualiza")
    proc = componer_arranque(_salida(
        [_fuente("cierre", origen="foto", dias=15)]))["contexto"]["procedencia"]
    assert "foto fija de una salida, no se actualiza" in proc


def test_p12_p15_js_reloj_avanza_sin_recargar_y_css_no_trunca():
    assert "function textoRelojLlegada" in JS
    assert "data-reloj-llegada" in JS
    assert "setInterval" in JS.split("function programarRelojLlegada")[1][:600]
    assert "span.reloj-llegada" in HTML
    assert "white-space:normal" in HTML.split("span.reloj-llegada")[1][:200]
    # Sin chip de tarde ni botón nuevo en G1.
    assert "llega tarde" not in JS
    assert "Actualizar ahora" not in JS


def test_version_01133():
    assert __version__ == "0.11.133"
    assert 'version = "0.11.133"' in (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.133" in HTML


@pytest.fixture()
def servicio(tmp_path):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/f4g1.db")
    yield Servicio(repo)
    repo.cerrar()


CSV = b"fecha,importe\n2026-12-01,100\n2026-12-02,50\n"


def _proyecto(servicio, csv=CSV):
    proyecto = servicio.crear_proyecto("Tienda")
    servicio.subir_fuente(proyecto["id"], "ventas.csv", csv)
    flujo = servicio.obtener_flujo(proyecto["id"])
    fuente = next(n for n in flujo["nodos"] if n["tipo"] == "fuente")
    nodos = list(flujo["nodos"]) + [{
        "id": "salida-1", "tipo": "salida", "accion": None,
        "fuente_id": None, "nombre": "resultado", "parametros": {},
        "x": 600, "y": 40}]
    servicio.guardar_flujo(proyecto["id"], nodos, [{
        "id": "c-1", "origen_id": fuente["id"], "destino_id": "salida-1",
        "salida": "correcta", "puerto": 0}])
    servicio.ejecutar_transformacion(proyecto["id"])
    return proyecto["id"]


def test_integracion_llegada_real_y_no_conectada_no_cuenta(servicio):
    proyecto = _proyecto(servicio)
    # Fuente del proyecto sin conectar, cargada hoy: no rejuvenece (p3).
    servicio.subir_fuente(proyecto, "otra.csv",
                          b"fecha,importe\n2026-12-03,9\n")
    contexto = servicio.dashboard(proyecto)["arranque"]["contexto"]
    assert [f["nombre"] for f in contexto["fuentes"]] == ["ventas.csv"]
    assert contexto["reloj"]["llegada_en"] is not None
    assert contexto["frescura"].startswith("datos llegados ahora mismo")
    assert "ejecutado ahora mismo" in contexto["frescura"]


def test_integracion_recarga_identica_y_reejecutar_no_mueve_llegada(servicio):
    proyecto = _proyecto(servicio)
    fuente_id = next(
        n["fuente_id"] for n in servicio.obtener_flujo(proyecto)["nodos"]
        if n["tipo"] == "fuente")
    servicio.recargar_fuente(proyecto, fuente_id, "ventas.csv", CSV)
    contexto = servicio.dashboard(proyecto)["arranque"]["contexto"]
    assert contexto["fuentes"][0]["recarga_identica"] is True
    assert "los datos no han cambiado" in contexto["procedencia"]
    llegada = contexto["reloj"]["llegada_en"]
    servicio.ejecutar_transformacion(proyecto)
    contexto2 = servicio.dashboard(proyecto)["arranque"]["contexto"]
    assert contexto2["reloj"]["llegada_en"] == llegada
