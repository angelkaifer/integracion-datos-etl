"""BC3 y EIAC de entrada (0.10.8): construcción y seguros en llano."""

from decimal import Decimal

import pytest

from etlmaster.formatos import leer_archivo_con_avisos

BC3 = (
    "~V|Constructora|FIEBDC-3/2024\\121226|Presto|Presupuesto|ANSI|\n"
    "~K|\\2\\2\\2\\2\\2\\2\\2\\2|13|\n"
    "~C|OBRA##||Reforma|888.00|121226|0|\n"
    "~C|01#||Demoliciones|444.00|121226|0|\n"
    "~C|01.01|m2|Retirada pavimento|18.50|121226|0|\n"
    "~T|01.01|Retirada de pavimento existente.|\n"
    "~C|01.02|ud|Contenedor|100.00|121226|0|\n"
    "~C|MO1|h|Peón|20.00|121226|1|\n"
    "~D|OBRA##|01#\\1\\1\\|\n"
    "~D|01#|01.01\\1\\24\\01.02\\2\\2.22\\|\n"
    "~D|01.01|MO1\\1\\0.5\\|\n"
    "~M|01#\\01.01|1|24|\\Planta baja\\24\\\\\\|\n"
    "~L|01.01|DES\\Texto de pliego no cargado\\|\n"
).encode("cp1252")

EIAC = b"""<?xml version="1.0" encoding="UTF-8"?>
<EIAC><Cabecera><Proceso>212</Proceso><Compania>Seguros SA</Compania></Cabecera>
<Recibos>
<Recibo><NumPoliza>P1</NumPoliza><DatosRecibo><PrimaTotal>120.50</PrimaTotal>
<Comision>12.05</Comision></DatosRecibo></Recibo>
<Recibo><NumPoliza>P2</NumPoliza><DatosRecibo><PrimaTotal>80.00</PrimaTotal>
<Comision>8.00</Comision></DatosRecibo></Recibo>
</Recibos></EIAC>"""


def test_bc3_niveles_cantidad_precio_importe_exacto():
    columnas, filas, avisos = leer_archivo_con_avisos("obra.bc3", BC3)
    assert "importe" in columnas
    por_codigo = {fila["codigo"]: fila for fila in filas}
    partida = por_codigo["01.01"]
    assert partida["nivel"] == "partida"
    assert partida["padre"] == "Demoliciones"
    assert partida["cantidad"] == "24"
    assert partida["precio"] == "18.50"
    assert partida["importe"] == "444.00"
    assert partida["medicion_total"] == "24"
    assert partida["descripcion"] == "Retirada de pavimento existente."
    # Factor 2 × rendimiento 2,22 = 4,44; × 100,00 = 444,00.
    assert por_codigo["01.02"]["cantidad"] == "4.44"
    assert por_codigo["01.02"]["importe"] == "444.00"
    partidas = [f for f in filas if f["nivel"] == "partida"]
    assert sum(Decimal(f["importe"]) for f in partidas) == Decimal("888.00")
    assert por_codigo["MO1"]["tipo"] == "mano de obra"
    assert por_codigo["01#"]["nivel"] == "capítulo"
    assert por_codigo["OBRA##"]["nivel"] == "obra"
    assert any("no sumes el importe de todos los niveles" in a for a in avisos)
    assert any("sin aplicar los coeficientes" in a for a in avisos)
    assert any("~L (1)" in a for a in avisos)


def test_bc3_cp850_y_error_en_llano():
    texto = "~V|X|FIEBDC-3/2020|Programa||850|\n~C|A|ud|Café ñ|1.00||0|\n"
    _c, filas, _a = leer_archivo_con_avisos("base.bc3", texto.encode("cp850"))
    assert filas[0]["resumen"] == "Café ñ"
    with pytest.raises(ValueError, match="no parece un BC3"):
        leer_archivo_con_avisos("malo.bc3", b"esto no es un presupuesto")


def test_eiac_recibos_aplanados_con_cabecera():
    columnas, filas, avisos = leer_archivo_con_avisos("recibos.eiac", EIAC)
    assert filas[0]["NumPoliza"] == "P1"
    assert filas[0]["DatosRecibo.PrimaTotal"] == "120.50"
    assert filas[0]["cabecera.Cabecera.Proceso"] == "212"
    total = sum(Decimal(f["DatosRecibo.PrimaTotal"]) for f in filas)
    assert total == Decimal("200.50")
    assert "cabecera.Cabecera.Compania" in columnas
    assert any("No se ha validado el esquema EIAC" in a for a in avisos)


def test_eiac_no_xml_error_en_llano_y_xxe_rechazado():
    with pytest.raises(ValueError, match="los ficheros EIAC son XML"):
        leer_archivo_con_avisos("malo.eiac", b"Proceso;212\nP1;120")
    xxe = b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY e SYSTEM "file:///etc/passwd">]><x>&e;</x>'
    with pytest.raises(ValueError, match="seguridad"):
        leer_archivo_con_avisos("xxe.eiac", xxe)
