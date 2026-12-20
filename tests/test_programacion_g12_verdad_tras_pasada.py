"""G1.2 programación automática (0.11.228): verdad tras pasada.

Matriz G1.2: foto de cierre F4 y avisos F6 en la misma pasada
buena (idempotente, fecha real, retención 13 meses, episodios sin
duplicar), historial por pasos, registro firmado por la
programación con una línea por pasada, aviso de fallo/omitida que
solo limpia la pasada buena, cadencia que no se cambia sola y
pasada fallida que no finge foto ni avisos con dato viejo.
Cuentas a mano: marzo 30+30+30 = 90; renovado +10 el 25/03 = 100
y ese día la media (10) salta la regla «menor que 25».
"""

from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path

import pytest
from tests.test_programacion_g11_ruta_vigilada import (
    _conectar,
    _ejecutar_ahora,
    _programacion,
    _xlsx,
)

from etlmaster import __version__
from etlmaster.aplicacion import Servicio
from etlmaster.persistencia import crear_repositorio

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
AHORA = datetime(2026, 4, 10, 10, 0, tzinfo=UTC)
MARZO = [
    {"fecha": "2026-03-05", "importe": 30},
    {"fecha": "2026-03-12", "importe": 30},
    {"fecha": "2026-03-20", "importe": 30},
]
RENOVADO = MARZO + [{"fecha": "2026-03-25", "importe": 10}]


@pytest.fixture()
def servicio(tmp_path):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/g12.db")
    grabadas = []

    def notificador(titulo, mensaje):
        grabadas.append((titulo, mensaje))
        return {"intentada": True, "entregada": True, "motivo": ""}

    yield Servicio(
        repo, retencion_cargas=0, reloj=lambda: AHORA,
        notificador=notificador,
        # G1.3: reintento sin esperas reales en tests.
        dormir_pasada=lambda segundos: None)
    repo.cerrar()


def _escenario(servicio, tmp_path):
    """Proyecto con ruta vigilada, panel de marzo, cadencia y regla."""
    pid = servicio.crear_proyecto("Tienda")["id"]
    ruta = tmp_path / "carpeta" / "ventas.xlsx"
    ruta.parent.mkdir()
    ruta.write_bytes(_xlsx(MARZO))
    fuente = servicio.subir_fuente(pid, "ventas.xlsx", ruta.read_bytes())
    salida_id = _conectar(servicio, pid, [fuente["id"]])
    servicio.ejecutar_transformacion(pid)
    servicio.declarar_ruta_vigilada(pid, fuente["id"], str(ruta))
    servicio.guardar_cadencia_fuente(pid, salida_id, "ventas.xlsx", 7)
    panel = servicio.crear_panel_arranque(pid)
    definicion = deepcopy(panel["definicion"])
    for filtro in definicion["filtros"]:
        receta = (filtro.get("opciones") or {}).get("arranque") or {}
        if receta.get("rol") == "filtro_periodo":
            filtro["datos"]["seleccion"] = "2026-03"
    panel = servicio.guardar_panel_dashboard(
        pid, panel["id"], definicion=definicion)
    servicio.crear_regla_aviso(pid, {
        "salida_id": salida_id, "titulo_cifra": "ticket medio",
        "receta": {"rol": "indicador_media", "medida": "importe",
                   "agregacion": "media", "formato": "moneda"},
        "recorte": {"filtros": []},
        "ventana": {"granularidad": "dia"},
        "condicion": {"tipo": "umbral", "comparador": "menor",
                      "umbral": 25, "persistencia": 1},
    })
    assert servicio.listar_episodios_aviso(pid) == []
    assert servicio.listar_fotos_panel(pid, panel["id"])["fotos"] == []
    return pid, fuente["id"], salida_id, panel["id"], ruta


def _hechos_pasada(servicio, pid):
    return [
        hecho for hecho in servicio.listar_registro(pid)["hechos"]
        if hecho["tipo"] == "pasada_programada"
    ]


def test_version_011228():
    assert __version__ == "0.11.263"
    assert 'version = "0.11.263"' in (
        RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.263" in HTML
    assert "texto_cadencia" in HTML
    assert "vez.pasos" in HTML


def test_pasada_buena_foto_avisos_historial_registro_y_cadencia(
        servicio, tmp_path):
    pid, fuente_id, _salida, panel_id, ruta = _escenario(servicio, tmp_path)
    # Horario y cadencia se enseñan sin mezclar antes de pasar.
    datos = servicio.listar_programaciones(pid)
    fuente_pasada = datos["fuentes"][0]
    assert fuente_pasada["cadencia_dias"] == 7
    assert "cada semana" in fuente_pasada["texto_cadencia"]
    assert "programar no la cambia sola" in fuente_pasada["texto_cadencia"]
    assert "foto de cierre" in datos["que_hace"]
    assert "firmada por la programación automática" in datos["que_hace"]

    ruta.write_bytes(_xlsx(RENOVADO))
    programacion = _programacion(servicio, pid)
    _datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "terminada"
    pasos = "\n".join(vez["pasos"])
    assert "datos nuevos traídos, 4 filas" in pasos
    assert "Ejecución:" in pasos
    assert "Foto automática de semana del 23/03/2026" in pasos
    assert "fecha real de toma" in pasos
    assert "Avisos comprobados en esta misma pasada" in pasos
    assert "1 episodio abierto" in pasos
    assert "Última pasada buena: esta" in pasos

    # Foto en la misma pasada, fecha real y retención 13 meses.
    historico = servicio.listar_fotos_panel(pid, panel_id)
    assert len(historico["fotos"]) == 1
    assert historico["fotos"][0]["tomada_en"].startswith("2026-04-10")
    assert "13 meses" in historico["retencion"]["texto"]
    # Avisos en la misma pasada, fecha real de comprobación.
    episodios = servicio.listar_episodios_aviso(pid)
    assert len(episodios) == 1
    assert episodios[0]["estado"] == "abierto"
    assert episodios[0]["cifra"] == 10
    assert episodios[0]["abierta_en"].startswith("2026-04-10")
    # Cadencia intacta tras la pasada.
    fuente = next(
        f for f in servicio.repo.listar_fuentes(pid) if f.id == fuente_id)
    assert fuente.detalle["cadencia_dias"] == 7
    # Una línea de registro, firmada programación, sin ruta ni IP.
    hechos = _hechos_pasada(servicio, pid)
    assert len(hechos) == 1
    assert hechos[0]["quien"] == "la programación automática"
    assert hechos[0]["actor_tipo"] == "programacion"
    assert hechos[0]["resultado"] == "hecho"
    assert str(tmp_path) not in hechos[0]["texto"]
    assert str(tmp_path) not in str(hechos[0]["detalle"])
    # La actividad de la carga también firma la programación.
    actividad = servicio.repo.listar_actividad(pid, limite=50)
    assert any(
        linea["actor_tipo"] == "programacion"
        and "actualizada desde su origen" in linea["texto"]
        for linea in actividad)

    # Segunda pasada sin cambios: idempotente, sin duplicar nada.
    _datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "terminada"
    pasos = "\n".join(vez["pasos"])
    assert "sin cambios" in pasos
    assert "ninguna foto nueva tocaba" in pasos
    assert "sin duplicar episodios" in pasos
    assert len(servicio.listar_fotos_panel(pid, panel_id)["fotos"]) == 1
    assert len(servicio.listar_episodios_aviso(pid)) == 1
    assert len(_hechos_pasada(servicio, pid)) == 2
    fuente = next(
        f for f in servicio.repo.listar_fuentes(pid) if f.id == fuente_id)
    assert fuente.detalle["cadencia_dias"] == 7


def test_fallida_y_omitida_no_fingen_y_aviso_solo_limpia_la_buena(
        servicio, tmp_path):
    pid, _fid, _salida, panel_id, ruta = _escenario(servicio, tmp_path)
    ruta.write_bytes(_xlsx(RENOVADO))
    programacion = _programacion(servicio, pid)
    _datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "terminada"
    comprobacion_buena = servicio.listar_reglas_aviso(pid)[0][
        "ultima_comprobacion"]

    # Pasada fallida: ni foto nueva ni avisos reevaluados.
    ruta.write_bytes(b"esto ya no es un excel")
    datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "con_error"
    pasos = "\n".join(vez["pasos"])
    assert "no se ha importado ninguna fuente" in pasos
    assert "Foto de cierre y avisos: no se han comprobado" in pasos
    assert "pasada fallida" in pasos
    assert "Última pasada buena: terminó el" in pasos
    assert len(servicio.listar_fotos_panel(pid, panel_id)["fotos"]) == 1
    assert len(servicio.listar_episodios_aviso(pid)) == 1
    assert servicio.listar_reglas_aviso(pid)[0][
        "ultima_comprobacion"] == comprobacion_buena
    # Aviso visible en Programar, proyecto y Dashboard.
    assert datos["aviso_ultima_pasada"] is not None
    assert servicio.detalle_proyecto(pid)["aviso_ultima_pasada"] is not None
    assert servicio.dashboard(pid)["aviso_ultima_pasada"] is not None
    hechos = _hechos_pasada(servicio, pid)
    assert len(hechos) == 2
    assert hechos[0]["resultado"] == "fallo"
    assert hechos[0]["quien"] == "la programación automática"

    # Omitida posterior: no limpia el aviso del fallo.
    servicio.archivar_proyecto(pid, True)
    _datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "omitida"
    pasos = "\n".join(vez["pasos"])
    assert "No se ha traído ninguna fuente" in pasos
    assert "vez omitida" in pasos
    aviso = servicio.listar_programaciones(pid)["aviso_ultima_pasada"]
    assert aviso is not None
    assert aviso["estado"] == "con_error"
    assert len(_hechos_pasada(servicio, pid)) == 3

    # Solo la pasada buena limpia el aviso en los tres sitios.
    servicio.archivar_proyecto(pid, False)
    ruta.write_bytes(_xlsx(
        RENOVADO + [{"fecha": "2026-04-05", "importe": 50}]))
    datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "terminada"
    assert datos["aviso_ultima_pasada"] is None
    assert servicio.detalle_proyecto(pid)["aviso_ultima_pasada"] is None
    assert servicio.dashboard(pid)["aviso_ultima_pasada"] is None
    assert len(_hechos_pasada(servicio, pid)) == 4


def test_omitida_sin_fallo_previo_tambien_avisa(servicio, tmp_path):
    pid, _fid, _salida, _panel, _ruta = _escenario(servicio, tmp_path)
    programacion = _programacion(servicio, pid)
    servicio.archivar_proyecto(pid, True)
    datos, vez = _ejecutar_ahora(servicio, pid, programacion["id"])
    assert vez["estado"] == "omitida"
    aviso = datos["aviso_ultima_pasada"]
    assert aviso is not None
    assert aviso["estado"] == "omitida"
    assert "archivado" in aviso["texto"]
    assert servicio.detalle_proyecto(pid)["aviso_ultima_pasada"] is not None
    assert servicio.dashboard(pid)["aviso_ultima_pasada"] is not None
    hechos = _hechos_pasada(servicio, pid)
    assert len(hechos) == 1
    assert hechos[0]["detalle"]["estado_pasada"] == "omitida"
