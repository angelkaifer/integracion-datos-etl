"""F4 Grupo 3: fuente tarde o caída sin fingir (matriz 16 puntos).

D1 A (Angel, 2026-12-18): cadencia declarada por fuente («espero
datos nuevos cada…» día/semana/mes o N días), editable en el detalle
C, propuesta desde el historial confirmada por la persona; tarde =
pasó la cadencia sin carga nueva. Chip ámbar en cabecera que abre el
detalle C, aviso en el hueco de las piezas afectadas con la última
hora buena, resto vivo. «Actualizar ahora» llega en G4, sin fotos
históricas (G5), sin tocar Programar.
"""
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from etlmaster import __version__
from etlmaster.aplicacion import (
    Servicio,
    _cadencia_dias_valida,
    _cadencia_propuesta,
)
from etlmaster.dashboard_arranque import (
    _procedencia,
    _resumen_llegada,
    perfilar_salida,
)
from etlmaster.dominio import Carga
from etlmaster.persistencia import crear_repositorio

RAIZ = Path(__file__).resolve().parents[1]
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(encoding="utf-8")
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
AHORA = datetime(2026, 12, 18, 12, 0, tzinfo=UTC)
CSV = b"fecha,importe\n2026-12-01,100\n2026-12-02,50\n"


def _salida(fuentes):
    return {
        "id": "s1", "nombre": "Ventas",
        "columnas": [{"nombre": "fecha", "tipo": "fecha"},
                     {"nombre": "importe", "tipo": "numero"}],
        "filas": [{"fecha": "2026-12-01", "importe": 100},
                  {"fecha": "2026-12-02", "importe": 50}],
        "num_filas": 2, "completo": True,
        "estado_datos": {"codigo": "actual",
                         "etiqueta": "Ejecutado y al día",
                         "ejecutado_en": "2026-12-18T11:00:00+00:00"},
        "fuentes_alimentadoras": fuentes,
    }


def _fuente(nombre="ventas.csv", origen="archivo", llegada=None, **extra):
    return {"nombre": nombre, "origen": origen,
            "llegada_en": llegada.isoformat() if llegada else None,
            "num_filas": 2, "aviso_total": 0,
            "sin_cargar": llegada is None, "recarga_identica": False,
            "cadencia_dias": None, **extra}


def _reloj(fuentes, ahora=AHORA):
    salida = _salida(fuentes)
    return _resumen_llegada(perfilar_salida(salida), salida, ahora=ahora)


def test_p1_sin_cadencia_no_hay_tarde_aunque_sea_vieja():
    reloj = _reloj([_fuente(llegada=AHORA - timedelta(days=180))])
    assert reloj["tarde"] == []
    assert reloj["fuentes"][0]["tarde"] is False
    assert reloj["fuentes"][0]["esperada_en"] is None


def test_p4_tarde_solo_cuando_pasa_la_cadencia_limite_exacto():
    llegada = AHORA - timedelta(days=7)
    # En el límite exacto (llegada + 7 días = ahora) aún no es tarde.
    reloj = _reloj([_fuente(llegada=llegada, cadencia_dias=7)])
    assert reloj["tarde"] == []
    assert reloj["fuentes"][0]["esperada_en"] == AHORA.isoformat()
    # Un segundo después, tarde.
    reloj = _reloj([_fuente(llegada=llegada, cadencia_dias=7)],
                   ahora=AHORA + timedelta(seconds=1))
    assert reloj["tarde"] == ["ventas.csv"]
    assert reloj["fuentes"][0]["tarde"] is True
    # Hace 6 días con cadencia semanal: no tarde. Hace 8: tarde.
    assert _reloj([_fuente(llegada=AHORA - timedelta(days=6),
                           cadencia_dias=7)])["tarde"] == []
    assert _reloj([_fuente(llegada=AHORA - timedelta(days=8),
                           cadencia_dias=7)])["tarde"] == ["ventas.csv"]
    # Día, mes (30) y N días, misma fórmula.
    assert _reloj([_fuente(llegada=AHORA - timedelta(days=2),
                           cadencia_dias=1)])["tarde"] == ["ventas.csv"]
    assert _reloj([_fuente(llegada=AHORA - timedelta(days=29),
                           cadencia_dias=30)])["tarde"] == []
    assert _reloj([_fuente(llegada=AHORA - timedelta(days=31),
                           cadencia_dias=30)])["tarde"] == ["ventas.csv"]
    assert _reloj([_fuente(llegada=AHORA - timedelta(days=5),
                           cadencia_dias=3)])["tarde"] == ["ventas.csv"]


def test_p10_foto_sin_cargar_y_futura_nunca_tarde():
    reloj = _reloj([
        _fuente("foto noviembre", origen="foto",
                llegada=AHORA - timedelta(days=90), cadencia_dias=7),
        _fuente("pendiente.csv", llegada=None, cadencia_dias=1),
        _fuente("futura.csv", llegada=AHORA + timedelta(days=3),
                cadencia_dias=1),
    ])
    assert reloj["tarde"] == []
    assert all(f["tarde"] is False for f in reloj["fuentes"])
    assert reloj["futuras"] == ["futura.csv"]
    assert reloj["sin_cargar"] == ["pendiente.csv"]


def test_p13_procedencia_declara_tarde_y_cadencia():
    salida = _salida([_fuente(llegada=AHORA - timedelta(days=10),
                              cadencia_dias=7)])
    proc = _procedencia(salida, perfilar_salida(salida), "suma",
                        ahora=AHORA)
    assert "llega tarde: esperabas datos nuevos cada semana" in proc
    assert "08/12/2026 a las 13:00 (hora de Madrid)" in proc
    salida = _salida([_fuente(llegada=AHORA - timedelta(days=2),
                              cadencia_dias=30)])
    proc = _procedencia(salida, perfilar_salida(salida), "suma",
                        ahora=AHORA)
    assert "esperas datos nuevos cada mes (30 días)" in proc
    assert "llega tarde" not in proc


def test_cadencia_valida_rango_y_corrupta():
    assert _cadencia_dias_valida(1) == 1
    assert _cadencia_dias_valida(365) == 365
    for mala in (0, 366, -3, True, "7", 7.0, None):
        assert _cadencia_dias_valida(mala) is None


def _carga(dias_atras, indice):
    return Carga(id=f"c{indice}", fuente_id="f1",
                 fecha=AHORA - timedelta(days=dias_atras),
                 num_filas=1, aviso_total=0)


def test_p3_propuesta_mediana_solo_con_tres_cargas():
    # Semanales: 21, 14, 7, 0 días atrás -> propuesta 7 con base 4.
    assert _cadencia_propuesta(
        [_carga(d, i) for i, d in enumerate([21, 14, 7, 0])]) == (7, 4)
    # Irregular: intervalos 1, 7, 30 -> mediana 7.
    assert _cadencia_propuesta(
        [_carga(d, i) for i, d in enumerate([38, 37, 30, 0])]) == (7, 4)
    # Menos de 3 cargas: sin propuesta, no se finge patrón.
    assert _cadencia_propuesta([_carga(7, 0), _carga(0, 1)]) is None
    assert _cadencia_propuesta([_carga(0, 0)]) is None
    assert _cadencia_propuesta([]) is None
    # Intervalos no positivos (fechas editadas) no cuentan.
    assert _cadencia_propuesta(
        [_carga(d, i) for i, d in enumerate([0, 7, 14])]) is None


@pytest.fixture()
def servicio(tmp_path):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/f4g3.db")
    yield Servicio(repo, retencion_cargas=0)
    repo.cerrar()


def _proyecto(servicio):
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
    servicio.ejecutar_transformacion(proyecto["id"])
    salida_id = servicio.dashboard(proyecto["id"])["arranque"][
        "contexto"]["reloj"]["salida_id"]
    return proyecto["id"], fuente["fuente_id"], salida_id


def _contexto(servicio, proyecto):
    return servicio.dashboard(proyecto)["arranque"]["contexto"]


def test_p2_guardar_cadencia_persiste_y_quitarla(servicio):
    proyecto, fuente_id, salida_id = _proyecto(servicio)
    respuesta = servicio.guardar_cadencia_fuente(
        proyecto, salida_id, "ventas.csv", 7)
    assert respuesta == {"nombre": "ventas.csv", "cadencia_dias": 7,
                         "cadencia_propuesta_dias": None,
                         "cadencia_propuesta_cargas": None}
    fuente = _contexto(servicio, proyecto)["fuentes"][0]
    assert fuente["cadencia_dias"] == 7
    assert fuente["cadencia_propuesta_dias"] is None
    # Sobrevive a recargar la fuente (detalle se conserva).
    servicio.recargar_fuente(proyecto, fuente_id, "ventas.csv",
                             b"fecha,importe\n2026-12-03,10\n")
    assert _contexto(servicio, proyecto)["fuentes"][0][
        "cadencia_dias"] == 7
    # Quitarla: sin cadencia y sin tarde.
    servicio.guardar_cadencia_fuente(proyecto, salida_id, "ventas.csv", None)
    contexto = _contexto(servicio, proyecto)
    assert contexto["fuentes"][0]["cadencia_dias"] is None
    assert contexto["reloj"]["tarde"] == []


def test_p2_p14_errores_en_llano_nada_guardado(servicio):
    proyecto, _fuente_id, salida_id = _proyecto(servicio)
    servicio.subir_fuente(proyecto, "otra.csv",
                          b"fecha,importe\n2026-12-03,9\n")
    for dias in (0, 366, -1, True, "7"):
        with pytest.raises(ValueError, match="No se ha guardado nada"):
            servicio.guardar_cadencia_fuente(
                proyecto, salida_id, "ventas.csv", dias)
    # Fuente del proyecto que no alimenta esa salida.
    with pytest.raises(ValueError, match="no alimenta esa salida"):
        servicio.guardar_cadencia_fuente(
            proyecto, salida_id, "otra.csv", 7)
    with pytest.raises(ValueError, match="no alimenta esa salida"):
        servicio.guardar_cadencia_fuente(
            proyecto, salida_id, "no-existe.csv", 7)
    # Salida de otro proyecto (esta salida no es suya).
    otro = servicio.crear_proyecto("Otro")
    with pytest.raises(ValueError):
        servicio.guardar_cadencia_fuente(
            otro["id"], salida_id, "ventas.csv", 7)
    assert _contexto(servicio, proyecto)["fuentes"][0][
        "cadencia_dias"] is None


def test_p3_propuesta_en_payload_sin_aplicar(servicio):
    proyecto, fuente_id, _salida_id = _proyecto(servicio)
    ahora = datetime.now(UTC)
    for indice, dias in enumerate([21, 14, 7]):
        servicio.repo.guardar_carga(Carga(
            id=f"semana-{indice}", fuente_id=fuente_id,
            fecha=ahora - timedelta(days=dias),
            num_filas=2, aviso_total=0),
            [{"fecha": "2026-12-01", "importe": 1}])
    # La última carga es la de la subida (hoy): intervalos 7,7,7,hoy.
    fuente = _contexto(servicio, proyecto)["fuentes"][0]
    assert fuente["cadencia_dias"] is None
    assert fuente["cadencia_propuesta_dias"] == 7
    assert fuente["cadencia_propuesta_cargas"] == 4
    # Sin confirmar no hay tarde aunque la propuesta exista.
    assert _contexto(servicio, proyecto)["reloj"]["tarde"] == []


def test_p14_payload_sin_id_de_fuente_con_cadencia(servicio):
    proyecto, fuente_id, salida_id = _proyecto(servicio)
    servicio.guardar_cadencia_fuente(proyecto, salida_id, "ventas.csv", 1)
    tablero = servicio.dashboard(proyecto)
    payload = json.dumps(tablero, ensure_ascii=False)
    assert fuente_id not in payload
    arranque = tablero["arranque"]
    listas = [arranque["contexto"]["fuentes"],
              arranque["contexto"]["reloj"]["fuentes"],
              arranque["perfil"]["fuentes_alimentadoras"]]
    listas += [s["contexto"]["fuentes"]
               for s in arranque["por_salida"].values()
               if s.get("contexto")]
    for lista in listas:
        for alimentadora in lista:
            assert "id" not in alimentadora
            assert alimentadora["cadencia_dias"] == 1


def test_p5_p6_p7_p12_js_chip_aviso_y_temporizador():
    assert "function fuenteTarde" in JS
    assert "function fuentesTardeDeContexto" in JS
    assert "data-chip-tarde" in JS
    assert "chip-alerta nivel-ambar" in JS
    assert "llega tarde: " in JS
    assert "última vez el " in JS
    assert "última hora buena el " in JS
    assert "Las cifras son de esa última llegada." in JS
    assert "avisoTardePiezaHtml(pieza)" in JS
    # El chip abre el mismo detalle C y el foco vuelve al chip.
    assert '"[data-chip-tarde]"' in JS
    assert "abrirDetalleFuentes(botonChip)" in JS
    # Editor de cadencia con propuesta confirmable, sin aplicar sola.
    assert "Espero datos nuevos cada…" in JS
    assert "data-cadencia-guardar" in JS
    assert "data-cadencia-propuesta" in JS
    assert "Usar la propuesta (" in JS
    assert "Aún no se ha guardado nada." in JS
    assert "cadencia-fuente" in JS
    assert "/dashboard/cadencia-fuente" in JS
    # Nace con el tiempo: el temporizador repinta chip y avisos.
    temporizador = JS.split("function programarRelojLlegada")[1]
    assert "claveTardeEnPantalla" in temporizador[:2600]
    assert "repintarAvisosTarde" in temporizador[:2600]
    # «Actualizar ahora» llega en G4; CSS de chip/aviso/editor.
    assert "Actualizar ahora" in JS  # G4 ya lo trae (0.11.138)
    assert "button.chip-tarde" in HTML
    assert "aviso-fuente-tarde" in HTML
    assert "cadencia-fuente" in HTML


def test_version_01137():
    assert __version__ == "0.11.157"
    assert 'version = "0.11.157"' in \
        (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.157" in HTML
