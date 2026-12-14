"""Validación EIAC: registro repetido, cabecera, totales y avisos.

Sin ejemplos XML oficiales CIMA V07.1 accesibles en abierto, estas
pruebas fijan el comportamiento contra estructuras tipo oficial:
pocos registros con muchos subelementos, namespaces, atributos,
texto mixto y totales de pie repetidos en cabecera.
"""

from decimal import Decimal
from pathlib import Path

from etlmaster.formatos import leer_archivo_con_avisos

SINTETICO = (
    Path(__file__).resolve().parents[2]
    / "your_files"
    / "eiac-sintetico"
    / "recibos-cartera-212-sintetico.eiac"
)


def test_pocos_recibos_muchas_coberturas_fila_es_recibo():
    recibos = b"".join(
        b"<Recibo><NumPoliza>P%d</NumPoliza><Coberturas>" % indice
        + b"".join(
            b"<Cobertura><Nombre>C%d</Nombre></Cobertura>" % numero
            for numero in range(8)
        )
        + b"</Coberturas></Recibo>"
        for indice in range(2)
    )
    datos = (
        b"<EIAC><Cabecera><Proceso>212</Proceso></Cabecera><Recibos>"
        + recibos
        + b"</Recibos></EIAC>"
    )
    columnas, filas, avisos = leer_archivo_con_avisos("recibos.eiac", datos)
    assert len(filas) == 2
    assert [fila["NumPoliza"] for fila in filas] == ["P0", "P1"]
    assert filas[0]["cabecera.Cabecera.Proceso"] == "212"
    # Ningún otro recibo contamina la cabecera.
    assert not any("cabecera.Recibo" in columna for columna in columnas)
    assert any("2 elementos «Recibo»" in aviso for aviso in avisos)


def test_namespace_atributos_y_texto_mixto_sin_perder():
    datos = (
        b'<eiac:EIAC xmlns:eiac="urn:eiac">'
        b"<eiac:Cabecera><eiac:Proceso>212</eiac:Proceso></eiac:Cabecera>"
        b'<eiac:Recibo id="1"><eiac:Nota>URGENTE<eiac:Detalle>x</eiac:Detalle>'
        b"</eiac:Nota><eiac:Prima>10</eiac:Prima></eiac:Recibo>"
        b'<eiac:Recibo id="2"><eiac:Nota>ok<eiac:Detalle>y</eiac:Detalle>'
        b"</eiac:Nota><eiac:Prima>20</eiac:Prima></eiac:Recibo></eiac:EIAC>"
    )
    _columnas, filas, _avisos = leer_archivo_con_avisos("recibos.eiac", datos)
    assert [fila["@id"] for fila in filas] == ["1", "2"]
    assert filas[0]["Nota.#texto"] == "URGENTE"
    assert filas[0]["Nota.Detalle"] == "x"


def test_sintetico_212_totales_reconciliados_y_avisos_exactos():
    if not SINTETICO.exists():
        return
    columnas, filas, avisos = leer_archivo_con_avisos(
        SINTETICO.name, SINTETICO.read_bytes()
    )
    assert len(filas) == 12
    assert len(columnas) == 30
    assert sum(Decimal(fila["DatosRecibo.PrimaTotal"]) for fila in filas) == Decimal(
        "7778.05"
    )
    assert filas[0]["cabecera.Totales.TotalPrimaTotal"] == "7778.05"
    # 2 columnas de coberturas x 12 filas = 24 celdas JSON, no 48.
    assert any("Hay 24 valores" in aviso for aviso in avisos)
    assert any("no los sumes" in aviso for aviso in avisos)
