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
    _avisos_salud,
    _frescura_llana,
    _procedencia,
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
    # G3 ya trae el chip de tarde; «Actualizar ahora» llega en G4 (0.11.138).
    assert "data-chip-tarde" in JS
    assert "Actualizar ahora" in JS  # G4 ya lo trae (0.11.138)


def test_version_01135():
    assert __version__ == "0.11.160"
    assert 'version = "0.11.160"' in (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.160" in HTML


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


# --- Corrección QA 0.11.133 (16 = 12 + 3 parcial + 1 defecto) ---
# Combinaciones de los puntos 5, 6, 8 y 12 y sus vecinos; la
# re-QA juzga, estos tests no declaran 0/0/0.

def test_correccion_p5_sin_ejecutar_panel_blanco_con_reloj():
    llegada = (datetime.now(UTC) - timedelta(days=2)).isoformat()
    salida = _salida(
        [_fuente(dias=None, llegada_en=llegada, sin_cargar=False)],
        ejecutado=None, codigo="sin_ejecutar", etiqueta="Sin ejecutar")
    salida["filas"] = []
    salida["num_filas"] = 0
    arranque = componer_arranque(salida)
    assert arranque["hay_datos"] is False
    assert arranque["definicion"] is None
    contexto = arranque["contexto"]
    assert contexto is not None
    assert contexto["frescura"] == \
        "datos llegados hace 2 días · sin ejecutar todavía"
    assert contexto["alerta"] is None
    assert contexto["reloj"]["llegada_en"] == llegada
    assert "sin ejecutar todavía" in contexto["procedencia"]
    assert "ventas.csv" in contexto["procedencia"]


def test_correccion_p5_sin_cargar_y_sin_ejecutar_y_vacio_ejecutado():
    salida = _salida([_fuente("Ventas", dias=None)], ejecutado=None,
                     codigo="sin_ejecutar", etiqueta="Sin ejecutar")
    salida["filas"] = []
    contexto = componer_arranque(salida)["contexto"]
    assert contexto["frescura"] == \
        "«Ventas» aún sin cargar · sin ejecutar todavía"
    # Vecino D5 F2: ejecutada con 0 filas no dice sin ejecutar.
    llegada = (datetime.now(UTC) - timedelta(days=3)).isoformat()
    ejecutada = _salida(
        [_fuente(dias=None, llegada_en=llegada, sin_cargar=False)],
        ejecutado=(datetime.now(UTC) - timedelta(hours=1)).isoformat())
    ejecutada["filas"] = []
    contexto2 = componer_arranque(ejecutada)["contexto"]
    assert "sin ejecutar todavía" not in contexto2["frescura"]
    assert "ejecutado" in contexto2["frescura"]
    assert "0 filas" in contexto2["procedencia"]


def test_correccion_p6_recarga_una_de_dos_declara_dato_nuevo():
    # B2 de QA: antigua de 10 días manda el resumen y la reciente
    # recargada tras ejecutar no queda escondida; ambas horas.
    salida = _salida(
        [_fuente("antigua.csv", dias=10),
         _fuente("reciente.csv", dias=None, sin_cargar=False,
                 llegada_en=(AHORA - timedelta(hours=1)).isoformat())],
        ejecutado=(AHORA - timedelta(hours=2)).isoformat(),
        codigo="cambios_sin_ejecutar", etiqueta="Cambios sin ejecutar")
    texto = _frescura_llana(perfilar_salida(salida), ahora=AHORA)
    assert "datos llegados hace 10 días (lo más antiguo, «antigua.csv»)" in texto
    assert "llegó dato nuevo y lo que se ve es de la ejecución anterior" in texto
    assert "«reciente.csv» llegó hace 1 hora" in texto
    assert "ejecutado hace 2 horas" in texto


def test_correccion_p6_nueva_con_otra_sin_cargar_no_se_esconde():
    salida = _salida(
        [_fuente("nueva.csv", dias=0), _fuente("Ventas", dias=None)],
        ejecutado=(AHORA - timedelta(days=1)).isoformat(),
        codigo="cambios_sin_ejecutar", etiqueta="Cambios sin ejecutar")
    texto = _frescura_llana(perfilar_salida(salida), ahora=AHORA)
    assert "«Ventas» aún sin cargar" in texto
    assert "llegó dato nuevo" in texto and "«nueva.csv»" in texto


def test_correccion_p8_identica_no_dice_dato_nuevo_ni_chip():
    ahora_real = datetime.now(UTC)
    salida = _salida(
        [_fuente(dias=None, sin_cargar=False, recarga_identica=True,
                 llegada_en=(ahora_real - timedelta(hours=1)).isoformat())],
        ejecutado=(ahora_real - timedelta(days=1)).isoformat(),
        codigo="cambios_sin_ejecutar", etiqueta="Cambios sin ejecutar")
    perfil = perfilar_salida(salida)
    texto = _frescura_llana(perfil, ahora=ahora_real)
    assert "llegó dato nuevo" not in texto
    assert "era idéntica a la anterior, así que los datos no han cambiado" in texto
    mensajes = [m for _n, m, _d in _avisos_salud(salida, perfil, "todo")]
    assert "Estos datos no están al día" not in mensajes
    contexto = componer_arranque(salida)["contexto"]
    assert contexto["alerta"]["mensaje"] != "Estos datos no están al día"
    assert contexto["reloj"]["solo_recarga_identica"] is True
    assert "Cambios sin ejecutar" not in contexto["procedencia"]


def test_correccion_p8_identica_con_otra_nueva_si_avisa():
    salida = _salida(
        [_fuente("igual.csv", dias=0, recarga_identica=True),
         _fuente("nueva.csv", dias=0)],
        ejecutado=(AHORA - timedelta(days=1)).isoformat(),
        codigo="cambios_sin_ejecutar", etiqueta="Cambios sin ejecutar")
    perfil = perfilar_salida(salida)
    texto = _frescura_llana(perfil, ahora=AHORA)
    assert "llegó dato nuevo" in texto and "«nueva.csv»" in texto
    mensajes = [m for _n, m, _d in _avisos_salud(salida, perfil, "todo")]
    assert "Estos datos no están al día" in mensajes


def test_correccion_p8_identica_con_paso_editado_no_se_esconde():
    # La app real certifica solo_recarga_identica=False si además
    # cambió un paso: cabecera y chip siguen declarando cambios.
    salida = _salida(
        [_fuente(dias=0, recarga_identica=True)],
        ejecutado=(AHORA - timedelta(days=1)).isoformat(),
        codigo="cambios_sin_ejecutar", etiqueta="Cambios sin ejecutar")
    salida["estado_datos"]["solo_recarga_identica"] = False
    perfil = perfilar_salida(salida)
    texto = _frescura_llana(perfil, ahora=AHORA)
    assert texto.startswith("Cambios sin ejecutar · ")
    assert "llegó dato nuevo" not in texto
    mensajes = [m for _n, m, _d in _avisos_salud(salida, perfil, "todo")]
    assert "Estos datos no están al día" in mensajes


def test_correccion_p12_vieja_con_futura_declara_la_futura():
    # H2 de QA: la vieja manda el resumen y la futura se declara
    # en cabecera y procedencia, con su hora de Madrid.
    salida = _salida([_fuente("vieja.csv", dias=10),
                      _fuente("futura.csv", dias=-2)])
    perfil = perfilar_salida(salida)
    texto = _frescura_llana(perfil, ahora=AHORA)
    assert "datos llegados hace 10 días (lo más antiguo, «vieja.csv»)" in texto
    assert "la llegada de «futura.csv» tiene fecha futura" in texto
    assert "20/12/2026 a las 13:00 (hora de Madrid)" in texto
    assert "hace -" not in texto
    proc = _procedencia(salida, perfil, "suma", ahora=AHORA)
    assert "«futura.csv»" in proc
    assert "esa llegada tiene fecha futura" in proc
    reloj = componer_arranque(salida)["contexto"]["reloj"]
    assert reloj["futuras"] == ["futura.csv"]
    mensajes = [m for _n, m, _d in _avisos_salud(salida, perfil, "todo")]
    assert "La llegada de «futura.csv» tiene fecha futura" in mensajes


def test_correccion_p12_futura_sola_sin_ejecutar_y_con_nueva():
    sola = _salida([_fuente("futura.csv", dias=-2)], ejecutado=None,
                   codigo="sin_ejecutar", etiqueta="Sin ejecutar")
    texto = _frescura_llana(perfilar_salida(sola), ahora=AHORA)
    assert "fecha futura" in texto and "sin ejecutar todavía" in texto
    assert "datos llegados" not in texto
    mezcla = _salida(
        [_fuente("futura.csv", dias=-2), _fuente("nueva.csv", dias=0)],
        ejecutado=(AHORA - timedelta(days=1)).isoformat(),
        codigo="cambios_sin_ejecutar", etiqueta="Cambios sin ejecutar")
    texto2 = _frescura_llana(perfilar_salida(mezcla), ahora=AHORA)
    assert "fecha futura" in texto2 and "llegó dato nuevo" in texto2
    ahora_real = datetime.now(UTC)
    mezcla_real = _salida(
        [_fuente("futura.csv", dias=None, sin_cargar=False,
                 llegada_en=(ahora_real + timedelta(days=2)).isoformat()),
         _fuente("nueva.csv", dias=None, sin_cargar=False,
                 llegada_en=(ahora_real - timedelta(hours=1)).isoformat())],
        ejecutado=(ahora_real - timedelta(days=1)).isoformat(),
        codigo="cambios_sin_ejecutar", etiqueta="Cambios sin ejecutar")
    reloj = componer_arranque(mezcla_real)["contexto"]["reloj"]
    assert reloj["nuevas_sin_ejecutar"] == ["nueva.csv"]
    assert reloj["futuras"] == ["futura.csv"]


def test_correccion_js_espejo_y_panel_blanco_con_reloj():
    assert "sinDatosConReloj" in JS
    assert "recarga_identica" in JS.split("function textoRelojLlegada")[1][:2600]
    assert "solo_recarga_identica" in JS
    assert "momentoMadridLlano" in JS
    assert "llega tarde" in JS
    assert "Actualizar ahora" in JS  # G4 ya lo trae (0.11.138)


def test_correccion_integracion_sin_ejecutar_reloj_en_dashboard(servicio):
    proyecto = servicio.crear_proyecto("Tienda")
    servicio.subir_fuente(proyecto["id"], "ventas.csv", CSV)
    flujo = servicio.obtener_flujo(proyecto["id"])
    fuente = next(n for n in flujo["nodos"] if n["tipo"] == "fuente")
    nodos = list(flujo["nodos"]) + [{
        "id": "salida-1", "tipo": "salida", "accion": None,
        "fuente_id": None, "nombre": "resultado", "parametros": {},
        "x": 600, "y": 40}]
    servicio.guardar_flujo(proyecto["id"], nodos, [{
        "id": "c-1", "origen_id": fuente["id"], "destino_id": "salida-1",
        "salida": "correcta", "puerto": 0}])
    arranque = servicio.dashboard(proyecto["id"])["arranque"]
    assert arranque["hay_datos"] is False
    contexto = arranque["contexto"]
    assert contexto is not None
    assert "sin ejecutar todavía" in contexto["frescura"]
    assert "datos llegados" in contexto["frescura"]
    assert contexto["alerta"] is None
    assert "sin ejecutar todavía" in contexto["procedencia"].casefold()
    por_salida = list(arranque["por_salida"].values())
    assert por_salida and por_salida[0]["contexto"]["reloj"]["fuentes"]


def test_correccion_integracion_identica_chip_y_cifra_intacta(servicio):
    proyecto = _proyecto(servicio)
    fuente_id = next(
        n["fuente_id"] for n in servicio.obtener_flujo(proyecto)["nodos"]
        if n["tipo"] == "fuente")
    servicio.recargar_fuente(proyecto, fuente_id, "ventas.csv", CSV)
    panel = servicio.dashboard(proyecto)
    contexto = panel["arranque"]["contexto"]
    assert "llegó dato nuevo" not in contexto["frescura"]
    assert "los datos no han cambiado" in contexto["frescura"]
    assert contexto["alerta"]["mensaje"] != "Estos datos no están al día"
    assert contexto["reloj"]["solo_recarga_identica"] is True
    piezas = {p["id"]: p for p in
              panel["paneles"][0]["definicion"]["piezas"]}
    assert piezas["arranque-medida"]["datos"]["valor"] == 150
