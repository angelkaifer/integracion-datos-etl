"""Bucle contraste/mejoras 0.11.9: defectos confirmados con sonda.

- Programación: «Ejecutar ahora» con el proyecto archivado cerraba
  una vez nueva como omitida y dejaba la de la prueba en curso para
  siempre, con el proyecto bloqueado tras desarchivar.
- Tipos: 45.0 ya guardado no encajaba en columna entero aunque el
  texto «45,0» sí; 46.5 sigue apartado.
- Informes: la tarjeta ofrecía JSONL, YAML, HTML, SQLite, Avro,
  Parquet, Feather y ORC y la copia siempre fallaba al registrarla,
  aunque los escritores existen.
- PDF de informe: la duración salía en minutos crudos (2.265) en
  vez de h:mm (37:45) como en el CSV, y con 12 columnas cabeceras
  y valores se recortaban con «…» sin aviso.
"""

import importlib.util
import time
from pathlib import Path

import pytest

from etlmaster.aplicacion import Servicio
from etlmaster.dominio import FORMATOS_COPIA
from etlmaster.formatos import escribir_csv, escribir_pdf
from etlmaster.persistencia import crear_repositorio
from etlmaster.tipos import Columna, Tabla, encaja

RAIZ = Path(__file__).resolve().parents[1]


@pytest.fixture()
def servicio(tmp_path):
    """Servicio real con SQLite temporal y proyecto de ejemplo."""
    repo = crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db")
    servicio = Servicio(repo)
    servicio._proyecto_prueba = servicio.crear_proyecto_ejemplo()["id"]
    # G1.1 (D4): la pasada trae las fuentes o no ejecuta; el ejemplo
    # declara su ruta vigilada sobre una copia temporal del CSV.
    ruta_ejemplo = tmp_path / "ventas_sucias.csv"
    ruta_ejemplo.write_bytes(
        (RAIZ / "src/etlmaster/examples/ventas_sucias.csv").read_bytes())
    fuente_ejemplo = servicio.repo.listar_fuentes(servicio._proyecto_prueba)[0]
    servicio.declarar_ruta_vigilada(servicio._proyecto_prueba, fuente_ejemplo.id, str(ruta_ejemplo))
    yield servicio
    servicio.detener_programador()
    repo.cerrar()


def _esperar_estado(servicio, programacion_id, estado):
    for _ in range(100):
        datos = servicio.listar_programaciones(servicio._proyecto_prueba)
        programacion = next(p for p in datos["programaciones"] if p["id"] == programacion_id)
        if programacion["historial"] and programacion["historial"][0]["estado"] == estado:
            return programacion
        time.sleep(0.05)
    raise AssertionError(f"La vez no llegó a «{estado}»: {programacion['historial']}")


def test_ejecutar_ahora_archivado_no_deja_vez_en_curso_ni_bloquea(servicio):
    creada = servicio.crear_programacion(
        servicio._proyecto_prueba,
        {"nombre": "Ventas de cada mañana", "frecuencia": "diaria", "hora": "07:30"},
    )
    servicio.archivar_proyecto(servicio._proyecto_prueba, True)
    servicio.ejecutar_programacion_ahora(servicio._proyecto_prueba, creada["id"])
    programacion = _esperar_estado(servicio, creada["id"], "omitida")
    # Una sola vez, cerrada como omitida con su motivo: ninguna en curso.
    assert len(programacion["historial"]) == 1
    assert "archivado" in programacion["historial"][0]["error"]
    assert servicio._proyecto_prueba not in servicio._ejecuciones_en_curso
    # Tras desarchivar, la prueba vuelve a ejecutarse de verdad.
    servicio.archivar_proyecto(servicio._proyecto_prueba, False)
    servicio.ejecutar_programacion_ahora(servicio._proyecto_prueba, creada["id"])
    programacion = _esperar_estado(servicio, creada["id"], "terminada")
    assert [vez["estado"] for vez in programacion["historial"]] == ["terminada", "omitida"]


def test_numero_integral_guardado_encaja_en_entero():
    assert encaja(45.0, "entero") is True
    assert encaja("45,0", "entero") is True
    assert encaja(45, "entero") is True
    assert encaja(46.5, "entero") is False
    assert encaja("46,5", "entero") is False
    assert encaja(True, "entero") is False


def _informe_ventas(servicio):
    proyecto = servicio.crear_proyecto("Ventas", "")
    servicio.subir_fuente(proyecto["id"], "enero.csv", b"sede;importe\nNorte;100\nSur;150\n")
    flujo = servicio.obtener_flujo(proyecto["id"])
    nodo_fuente = next(n for n in flujo["nodos"] if n["tipo"] == "fuente")
    servicio.guardar_flujo(
        proyecto["id"],
        list(flujo["nodos"])
        + [
            {
                "id": "salida-0119",
                "tipo": "salida",
                "accion": None,
                "fuente_id": None,
                "nombre": "ventas",
                "parametros": {},
                "x": 600,
                "y": 40,
            }
        ],
        [
            {
                "id": "c-0119",
                "origen_id": nodo_fuente["id"],
                "destino_id": "salida-0119",
                "salida": "correcta",
                "puerto": 0,
            }
        ],
    )
    servicio.ejecutar_transformacion(proyecto["id"])
    salida_id = servicio.listar_salidas(proyecto["id"])[0]["id"]
    informe = servicio.crear_informe(
        proyecto["id"], "Importe por sede", salida_id, ["sede"], "sumar", "importe"
    )
    return proyecto["id"], informe["id"]


def test_copia_informe_formatos_ofrecidos_en_la_tarjeta(servicio):
    proyecto_id, informe_id = _informe_ventas(servicio)
    # Los 8 que siempre fallaban están admitidos como copia.
    for formato in ("jsonl", "yaml", "html", "sqlite", "avro", "parquet", "feather", "orc"):
        assert formato in FORMATOS_COPIA
    # Los que no necesitan extra exportan de verdad y quedan registrados.
    for formato in ("jsonl", "yaml", "html", "sqlite", "avro"):
        contenido, nombre, _mime = servicio.exportar_copia_informe(proyecto_id, informe_id, formato)
        assert contenido
        assert nombre.endswith(f".{formato}")
    # Parquet/Feather/ORC: con pyarrow exportan; sin él, error llano
    # del extra opcional y ninguna copia fantasma registrada.
    copias_antes = len(servicio.repo.listar_copias(informe_id))
    for formato in ("parquet", "feather", "orc"):
        if importlib.util.find_spec("pyarrow") is not None:
            contenido, nombre, _mime = servicio.exportar_copia_informe(
                proyecto_id, informe_id, formato
            )
            assert contenido and nombre.endswith(f".{formato}")
        else:
            with pytest.raises(ValueError, match="(?i)parquet|extra"):
                servicio.exportar_copia_informe(proyecto_id, informe_id, formato)
    if importlib.util.find_spec("pyarrow") is None:
        assert len(servicio.repo.listar_copias(informe_id)) == copias_antes


def test_pdf_duracion_en_horas_y_minutos_como_el_csv():
    tabla = Tabla(
        (Columna("sede", "texto"), Columna("tiempo", "duracion")),
        ({"sede": "Norte", "tiempo": 2265},),
    )
    # En CSV viaja escrita como duración («37h 45min»): «37:45» se
    # re-detectaba como hora del día al volver a cargar (0.11.26).
    assert b"37h 45min" in escribir_csv(tabla)
    pdf = escribir_pdf(tabla, "Tiempo por sede", total=2265)
    assert b"37:45" in pdf
    assert b"2.265" not in pdf and b"2265" not in pdf


def test_pdf_doce_columnas_apaisado_y_sin_recortar():
    columnas = tuple(Columna(f"columna_numero_{indice}_muy_larga", "texto") for indice in range(12))
    fila = {
        columna.nombre: f"valor completo de la columna {indice} sin perder nada"
        for indice, columna in enumerate(columnas)
    }
    pdf = escribir_pdf(Tabla(columnas, (fila,)), "Informe ancho")
    # Apaisado A4 y ningún recorte con «…»: cabecera y valor enteros,
    # partidos en líneas si hace falta.
    assert b"/MediaBox [0 0 841.89 595.28]" in pdf
    assert "…".encode("cp1252") not in pdf
    texto = pdf.decode("cp1252", errors="ignore")
    assert "columna_numero" in texto and "_11_muy_larga" in texto
    assert "valor completo" in texto and "sin perder" in texto and "(nada)" in texto


def test_pdf_pocas_columnas_sigue_vertical():
    tabla = Tabla(
        (Columna("sede", "texto"), Columna("importe", "numero")),
        ({"sede": "Norte", "importe": 100},),
    )
    assert b"/MediaBox [0 0 595.28 841.89]" in escribir_pdf(tabla, "Ventas")


def test_version_0119():
    assert 'version = "0.11.122"' in (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert '__version__ = "0.11.122"' in (RAIZ / "src/etlmaster/__init__.py").read_text(
        encoding="utf-8"
    )
