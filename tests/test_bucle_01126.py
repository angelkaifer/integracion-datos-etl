"""0.11.26: cuota comprimida, salida fiel, desbordes y plantillas."""

import io
import json
import zipfile

import pytest

from etlmaster import __version__
from etlmaster.aplicacion import _aplicar_variante_plantilla
from etlmaster.banco import CableBanco, ErrorPiezaBanco, PiezaBanco, ejecutar_pieza
from etlmaster.catalogo_fase2 import MAPA_SECTORIAL_BASE, PLANTILLAS_GENERALES, metadatos_plantilla
from etlmaster.dominio import Columna, Tabla
from etlmaster.formatos import (
    bytes_para_cuota,
    escribir_json,
    escribir_sqlite,
    leer_archivo_con_avisos,
)
from etlmaster.nodos import ejecutar_accion
from etlmaster.plantillas import plantilla_por_id
from test_bucle_01110 import _ejecutar_plantilla


def test_version():
    assert __version__ == "0.11.121"


def test_cuota_zip_xlsx_ods_cuenta_descomprimido():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("a.csv", "a;b\n" + "1;2\n" * 30000)
    datos = buf.getvalue()
    assert bytes_para_cuota("a.zip", datos) > 100_000
    assert bytes_para_cuota("a.xlsx", datos) > 100_000
    assert bytes_para_cuota("a.ods", datos) > 100_000


def test_salida_no_convierte_diminutos_en_cero():
    tabla = Tabla((Columna("a", "numero"),), [{"a": 1e-11}, {"a": 1.234e-9}])
    assert json.loads(escribir_json(tabla)) == [{"a": 1e-11}, {"a": 1.234e-9}]


def test_sqlite_no_convierte_texto_ni_entero_enorme():
    tabla = Tabla(
        (Columna("a", "entero"), Columna("b", "numero")),
        [{"a": "00123", "b": 12345678901234567890}],
    )
    _c, filas, _a = leer_archivo_con_avisos("s.db", escribir_sqlite(tabla))
    assert filas[0]["a"] == "00123"
    assert str(filas[0]["b"]) == "12345678901234567890"


def test_agrupar_no_desborda():
    tabla = Tabla(
        (Columna("g", "texto"), Columna("x", "numero")),
        [{"g": "a", "x": "1e308"}, {"g": "a", "x": "1e308"}, {"g": "b", "x": "-1e308"}],
    )
    r = ejecutar_accion(
        "agrupar_resumir",
        {"agrupar": ["g"], "medidas": [{"campo": "x", "medida": "media", "nombre": "m"}]},
        [tabla],
    )
    assert r.tabla.filas[0]["m"] == pytest.approx(1e308)
    r2 = ejecutar_accion(
        "agrupar_resumir",
        {"agrupar": ["g"], "medidas": [{"campo": "x", "medida": "sumar", "nombre": "m"}]},
        [tabla],
    )
    assert r2.tabla.filas[0]["m"] is None
    assert any("demasiado grande" in a for a in r2.avisos)


def test_banco_desborde_es_error_de_pieza():
    tabla = Tabla((Columna("x", "numero"),), [{"x": "1e308"}, {"x": "1e308"}])
    entradas = [
        {
            "cable": CableBanco("k", "p", "e", "x"),
            "origen_id": "e",
            "resultado": {
                "tabla": {"columnas": [{"nombre": "x", "tipo": "numero"}], "filas": tabla.filas}
            },
        }
    ]
    with pytest.raises(ErrorPiezaBanco):
        ejecutar_pieza(
            PiezaBanco("x", "p", "descriptivos", "P", {"columna_valor": "x"}), entradas, {}
        )


def test_informe_plantilla_variante_apunta_a_salida():
    fallos = []
    for base in PLANTILLAS_GENERALES:
        for v in base["variantes"]:
            p = plantilla_por_id(base["id"])
            _aplicar_variante_plantilla(p, base["id"], v["id"], None)
            if p.get("informe"):
                cols = [c.nombre for c in _ejecutar_plantilla(p).columnas]
                inf = p["informe"]
                if any(c not in cols for c in inf["agrupar"]) or (
                    inf["campo_medida"] and inf["campo_medida"] not in cols
                ):
                    fallos.append((base["id"], v["id"], cols, inf))
    for sid, mapa in MAPA_SECTORIAL_BASE.items():
        for v in metadatos_plantilla(sid)["variantes"]:
            p = plantilla_por_id(sid)
            if v["id"] != mapa["variante_preseleccionada"]:
                _aplicar_variante_plantilla(p, mapa["base_id"], v["id"], None)
            if p.get("informe"):
                cols = [c.nombre for c in _ejecutar_plantilla(p).columnas]
                inf = p["informe"]
                if any(c not in cols for c in inf["agrupar"]) or (
                    inf["campo_medida"] and inf["campo_medida"] not in cols
                ):
                    fallos.append((sid, v["id"], cols, inf))
    assert fallos == []
