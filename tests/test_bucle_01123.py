"""0.11.26: pérdidas silenciosas en XML, EIAC y SEPA.

Auditorías de los tres lectores XML: colisiones de nombres que
sobrescribían valores, textos y colas que se perdían, codificaciones
inventadas que explotaban sin llano, registros EIAC de un solo campo
que no eran filas, detalles camt que desaparecían o heredaban el signo
del apunte, totales contrastados sumando monedas distintas y datos
esenciales ausentes sin aviso.
"""

import json
import time

import pytest

from etlmaster import __version__
from etlmaster.formatos import leer_archivo_con_avisos


def _leer(nombre, datos):
    return leer_archivo_con_avisos(nombre, datos)


# ------------------------------------------------------------------ XML


def test_xml_atributos_namespace_tres_y_contra_hijo_sin_perder():
    datos = (
        b'<root xmlns:a="urn:a" xmlns:b="urn:b" xmlns:c="urn:c">'
        b'<item a:id="1" b:id="2" c:id="3"><id>hijo</id></item>'
        b'<item a:id="4" b:id="5" c:id="6"><id>hija</id></item></root>'
    )
    columnas, filas, _avisos = _leer("x.xml", datos)
    assert len(columnas) == len(set(columnas)) == 4
    assert sorted(filas[0].values()) == ["1", "2", "3", "hijo"]
    assert sorted(filas[1].values()) == ["4", "5", "6", "hija"]
    assert filas[0]["id"] == "hijo"


def test_xml_dict_anidado_atributo_y_texto_no_sobrescriben():
    # Atributo «id» contra hijo «id», atributo «texto» contra el texto
    # mixto y dos atributos de namespaces distintos con el mismo nombre.
    datos = (
        b'<root><item><detalle xmlns:a="urn:a" xmlns:b="urn:b" '
        b'id="atributo" texto="atributo-texto" a:ref="1" b:ref="2">'
        b"mixto<id>hijo</id>cola</detalle></item></root>"
    )
    _columnas, filas, _avisos = _leer("x.xml", datos)
    detalle = json.loads(filas[0]["detalle"])
    valores = [str(v) for v in detalle.values()]
    for esperado in ("atributo", "atributo-texto", "1", "2", "hijo"):
        assert esperado in valores, detalle
    assert any("mixto" in v and "cola" in v for v in valores), detalle


def test_xml_texto_mixto_con_hijo_texto_no_se_pierde():
    _c, filas, _a = _leer("x.xml", b"<root><item>mixto<texto>hijo</texto>cola</item></root>")
    item = json.loads(filas[0]["item"])
    assert item["texto"] == "hijo"
    assert any("mixto" in str(v) and "cola" in str(v) for v in item.values())
    # También a nivel de fila: hijo <texto> y texto propio de la fila.
    _c, filas, _a = _leer(
        "x.xml",
        b"<root><item>propio<texto>hijo</texto></item>"
        b"<item>propio2<texto>hija</texto></item></root>",
    )
    assert filas[0]["texto"] == "hijo"
    assert "propio" in filas[0].values()


def test_xml_raiz_atributos_texto_y_colas_en_columnas():
    datos = (
        b'<ventas empresa="ACME">cabecera'
        b"<venta><cliente>Ana</cliente></venta>entre"
        b"<venta><cliente>Luis</cliente></venta>final</ventas>"
    )
    columnas, filas, _avisos = _leer("x.xml", datos)
    assert [f["cliente"] for f in filas] == ["Ana", "Luis"]
    todo = " ".join(str(v) for f in filas for v in f.values() if v)
    for esperado in ("ACME", "cabecera", "entre", "final"):
        assert esperado in todo, (columnas, filas)
    # El atributo de la raíz se repite en cada fila, como cabecera.
    col_empresa = [c for c in columnas if filas[0][c] == "ACME"]
    assert col_empresa and filas[1][col_empresa[0]] == "ACME"


def test_xml_encoding_inventado_error_llano():
    for nombre in ("x.xml", "x.eiac", "x.sepa"):
        datos = (
            b'<?xml version="1.0" encoding="inventado-xyz"?>'
            b"<root><item>1</item><item>2</item></root>"
        )
        with pytest.raises(ValueError, match="codificación"):
            _leer(nombre, datos)


def test_xml_formato_propio_extras_avisados_no_silenciosos():
    datos = (
        b'<tabla extra="1">suelto<fila id="9">'
        b'<columna nombre="a" otro="x">1<sub>perdido</sub>cola</columna>'
        b"texto fila</fila>cola raiz</tabla>"
    )
    _c, filas, avisos = _leer("x.xml", datos)
    assert filas == [{"a": "1"}]
    assert any("no se han cargado" in a or "no se ha cargado" in a for a in avisos), avisos


def test_aviso_anidados_no_promete_sin_perder_nada():
    _c, _f, avisos = _leer(
        "x.xml", b"<root><item><a><b>1</b></a></item><item><a><b>2</b></a></item></root>"
    )
    assert any("texto JSON" in a for a in avisos)
    assert not any("sin perder nada" in a for a in avisos)


# ----------------------------------------------------------------- EIAC


def test_eiac_registro_de_un_solo_tipo_de_hijo_es_fila():
    datos = (
        b"<EIAC><Recibos><Recibo><Num>1</Num></Recibo>"
        b"<Recibo><Num>2</Num></Recibo></Recibos></EIAC>"
    )
    _c, filas, avisos = _leer("x.eiac", datos)
    assert [f["Num"] for f in filas] == ["1", "2"]
    assert any("2 elementos «Recibo»" in a for a in avisos)
    # Secciones repetidas con un solo registro dentro: una fila por sección.
    datos = (
        b"<EIAC><Seccion><Recibo><Num>1</Num></Recibo></Seccion>"
        b"<Seccion><Recibo><Num>2</Num></Recibo></Seccion></EIAC>"
    )
    _c, filas, _a = _leer("x.eiac", datos)
    assert [f["Recibo.Num"] for f in filas] == ["1", "2"]


def test_eiac_repetidos_atributos_y_texto_como_lista():
    datos = (
        b"<EIAC>"
        b'<Recibo><Num>1</Num><Cobertura id="c1">URGENTE<Detalle>x</Detalle></Cobertura>'
        b'<Cobertura id="c2">NORMAL<Detalle>y</Detalle></Cobertura></Recibo>'
        b'<Recibo><Num>2</Num><Cobertura id="c3">ok<Detalle>z</Detalle></Cobertura></Recibo>'
        b"</EIAC>"
    )
    _c, filas, _a = _leer("x.eiac", datos)
    assert json.loads(filas[0]["Cobertura@id"]) == ["c1", "c2"]
    assert json.loads(filas[0]["Cobertura.#texto"]) == ["URGENTE", "NORMAL"]
    assert json.loads(filas[0]["Cobertura.Detalle"]) == ["x", "y"]


def test_eiac_colas_y_texto_del_registro_conservados():
    datos = (
        b"<EIAC><Recibo>texto registro<Num>1</Num>cola num"
        b"<Prima>10</Prima>cola prima</Recibo>"
        b"<Recibo><Num>2</Num><Prima>20</Prima></Recibo>cola tras registro</EIAC>"
    )
    _c, filas, _a = _leer("x.eiac", datos)
    todo = " ".join(str(v) for v in filas[0].values() if v)
    for esperado in ("texto registro", "cola num", "cola prima"):
        assert esperado in todo, filas[0]
    todo = " ".join(str(v) for f in filas for v in f.values() if v)
    assert "cola tras registro" in todo
    # Cola del envoltorio que contiene los registros.
    _c, filas, _a = _leer(
        "x.eiac",
        b"<EIAC><Recibos><Recibo><Num>1</Num><Prima>10</Prima></Recibo>"
        b"<Recibo><Num>2</Num><Prima>20</Prima></Recibo></Recibos>"
        b"cola envoltorio</EIAC>",
    )
    todo = " ".join(str(v) for f in filas for v in f.values() if v)
    assert "cola envoltorio" in todo


def test_eiac_atributos_de_ancestros_como_cabecera():
    datos = (
        b'<EIAC compania="ACME" proceso="212"><Recibos lote="L1">'
        b"<Recibo><Num>1</Num><Prima>10</Prima></Recibo>"
        b"<Recibo><Num>2</Num><Prima>20</Prima></Recibo>"
        b"</Recibos></EIAC>"
    )
    columnas, filas, _a = _leer("x.eiac", datos)
    cabecera = {c: filas[0][c] for c in columnas if c.startswith("cabecera.")}
    assert "ACME" in cabecera.values(), cabecera
    assert "212" in cabecera.values(), cabecera
    assert "L1" in cabecera.values(), cabecera
    assert filas[1][[c for c in columnas if filas[0][c] == "ACME"][0]] == "ACME"


def test_eiac_otros_grupos_repetidos_avisados():
    datos = (
        b"<EIAC><Recibo><Num>1</Num><Prima>10</Prima></Recibo>"
        b"<Recibo><Num>2</Num><Prima>20</Prima></Recibo>"
        b"<Siniestro><Ref>S1</Ref><Importe>5</Importe></Siniestro>"
        b"<Siniestro><Ref>S2</Ref><Importe>7</Importe></Siniestro></EIAC>"
    )
    _c, filas, avisos = _leer("x.eiac", datos)
    assert len(filas) == 2
    assert any("Siniestro" in a and "no se han cargado como filas" in a for a in avisos), avisos


def test_eiac_muchos_registros_no_cuadratico():
    recibos = b"".join(b"<Recibo><Num>%d</Num><Prima>10</Prima></Recibo>" % i for i in range(4000))
    datos = b"<EIAC><Cabecera><Proceso>212</Proceso></Cabecera>" + recibos + b"</EIAC>"
    inicio = time.perf_counter()
    _c, filas, _a = _leer("x.eiac", datos)
    assert len(filas) == 4000
    assert time.perf_counter() - inicio < 5


# ----------------------------------------------------------------- SEPA


def _camt(apuntes: bytes, resumen: bytes = b"", extra_stmt: bytes = b"") -> bytes:
    return (
        b'<Document xmlns="urn:iso:std:iso:20022:tech:xsd:camt.053.001.08">'
        b"<BkToCstmrStmt><GrpHdr><MsgId>M1</MsgId>"
        b"<CreDtTm>2027-01-02T07:00:00</CreDtTm></GrpHdr>"
        b"<Stmt><Id>E1</Id><Acct><Id><IBAN>ES7620770024003102575766</IBAN></Id>"
        b"<Ccy>EUR</Ccy><Ownr><Nm>Empresa SL</Nm></Ownr></Acct>"
        + extra_stmt
        + resumen
        + apuntes
        + b"</Stmt></BkToCstmrStmt></Document>"
    )


def test_camt_detalle_con_signo_propio():
    datos = _camt(
        b'<Ntry><Amt Ccy="EUR">100.00</Amt><CdtDbtInd>CRDT</CdtDbtInd>'
        b"<Sts><Cd>BOOK</Cd></Sts><BookgDt><Dt>2026-12-15</Dt></BookgDt>"
        b"<NtryDtls>"
        b'<TxDtls><AmtDtls><TxAmt><Amt Ccy="EUR">130.00</Amt></TxAmt></AmtDtls>'
        b"<CdtDbtInd>CRDT</CdtDbtInd><Refs><EndToEndId>A</EndToEndId></Refs></TxDtls>"
        b'<TxDtls><AmtDtls><TxAmt><Amt Ccy="EUR">30.00</Amt></TxAmt></AmtDtls>'
        b"<CdtDbtInd>DBIT</CdtDbtInd><Refs><EndToEndId>B</EndToEndId></Refs></TxDtls>"
        b"</NtryDtls></Ntry>"
    )
    _c, filas, avisos = _leer("extracto.xml", datos)
    assert [(f["referencia"], f["importe"], f["sentido"]) for f in filas] == [
        ("A", "130.00", "abono"),
        ("B", "-30.00", "cargo"),
    ]
    # 130 - 30 = 100: la suma de detalles cuadra con el apunte.
    assert not any("detalles" in a and "descuadre" in a for a in avisos), avisos


def test_camt_detalle_sin_importe_no_desaparece_y_descuadre_avisado():
    datos = _camt(
        b'<Ntry><Amt Ccy="EUR">100.00</Amt><CdtDbtInd>CRDT</CdtDbtInd>'
        b"<Sts>BOOK</Sts><BookgDt><Dt>2026-12-15</Dt></BookgDt><NtryDtls>"
        b'<TxDtls><AmtDtls><TxAmt><Amt Ccy="EUR">60.00</Amt></TxAmt></AmtDtls>'
        b"<Refs><EndToEndId>A</EndToEndId></Refs></TxDtls>"
        b"<TxDtls><Refs><EndToEndId>B</EndToEndId></Refs></TxDtls>"
        b"</NtryDtls></Ntry>"
        b'<Ntry><Amt Ccy="EUR">100.00</Amt><CdtDbtInd>CRDT</CdtDbtInd>'
        b"<Sts>BOOK</Sts><BookgDt><Dt>2026-12-16</Dt></BookgDt><NtryDtls>"
        b'<TxDtls><AmtDtls><TxAmt><Amt Ccy="EUR">60.00</Amt></TxAmt></AmtDtls>'
        b"<Refs><EndToEndId>C</EndToEndId></Refs></TxDtls>"
        b'<TxDtls><AmtDtls><TxAmt><Amt Ccy="EUR">30.00</Amt></TxAmt></AmtDtls>'
        b"<Refs><EndToEndId>D</EndToEndId></Refs></TxDtls>"
        b"</NtryDtls></Ntry>"
    )
    _c, filas, avisos = _leer("extracto.xml", datos)
    assert [f["referencia"] for f in filas] == ["A", "B", "C", "D"]
    sin_importe = filas[1]
    assert sin_importe["importe"] == ""
    assert any("sin importe" in a for a in avisos), avisos
    # 60 + 30 != 100 en el segundo apunte.
    assert any("detalles" in a and "90" in a and "100" in a for a in avisos), avisos


def test_sepa_contraste_no_suma_monedas_distintas():
    datos = (
        b'<Document xmlns="urn:iso:std:iso:20022:tech:xsd:pain.001.001.09">'
        b"<CstmrCdtTrfInitn><GrpHdr><MsgId>M</MsgId>"
        b"<CreDtTm>2026-12-11T08:00:00</CreDtTm><NbOfTxs>2</NbOfTxs>"
        b"<CtrlSum>300.00</CtrlSum></GrpHdr>"
        b"<PmtInf><PmtInfId>L1</PmtInfId><NbOfTxs>2</NbOfTxs>"
        b"<CtrlSum>300.00</CtrlSum><ReqdExctnDt><Dt>2026-12-20</Dt></ReqdExctnDt>"
        b"<Dbtr><Nm>Empresa</Nm></Dbtr>"
        b"<DbtrAcct><Id><IBAN>ES7620770024003102575766</IBAN></Id></DbtrAcct>"
        b"<CdtTrfTxInf><PmtId><EndToEndId>A</EndToEndId></PmtId>"
        b'<Amt><InstdAmt Ccy="EUR">100.00</InstdAmt></Amt>'
        b"<Cdtr><Nm>Ana</Nm></Cdtr>"
        b"<CdtrAcct><Id><IBAN>ES9121000418450200051332</IBAN></Id></CdtrAcct>"
        b"</CdtTrfTxInf>"
        b"<CdtTrfTxInf><PmtId><EndToEndId>B</EndToEndId></PmtId>"
        b'<Amt><InstdAmt Ccy="USD">200.00</InstdAmt></Amt>'
        b"<Cdtr><Nm>Luis</Nm></Cdtr>"
        b"<CdtrAcct><Id><IBAN>ES7921000813610123456789</IBAN></Id></CdtrAcct>"
        b"</CdtTrfTxInf></PmtInf></CstmrCdtTrfInitn></Document>"
    )
    _c, _f, avisos = _leer("pagos.sepa", datos)
    assert any("monedas distintas" in a for a in avisos), avisos
    assert not any("contrastados: 2 operaciones que suman 300" in a for a in avisos)


def test_camt_saldos_moneda_distinta_no_contrastados():
    saldos = (
        b"<Bal><Tp><CdOrPrtry><Cd>OPBD</Cd></CdOrPrtry></Tp>"
        b'<Amt Ccy="USD">1000.00</Amt><CdtDbtInd>CRDT</CdtDbtInd></Bal>'
        b"<Bal><Tp><CdOrPrtry><Cd>CLBD</Cd></CdOrPrtry></Tp>"
        b'<Amt Ccy="EUR">1100.00</Amt><CdtDbtInd>CRDT</CdtDbtInd></Bal>'
    )
    datos = _camt(
        b'<Ntry><Amt Ccy="EUR">100.00</Amt><CdtDbtInd>CRDT</CdtDbtInd>'
        b"<Sts>BOOK</Sts><BookgDt><Dt>2026-12-15</Dt></BookgDt></Ntry>",
        extra_stmt=saldos,
    )
    _c, _f, avisos = _leer("extracto.xml", datos)
    assert any("saldos" in a.lower() and "moneda" in a for a in avisos), avisos
    assert not any("Saldos contrastados" in a for a in avisos)


def test_camt_estado_sts_cd_y_reversion_visible():
    datos = _camt(
        b'<Ntry><Amt Ccy="EUR">50.00</Amt><CdtDbtInd>DBIT</CdtDbtInd>'
        b"<RvslInd>true</RvslInd><Sts><Cd>PDNG</Cd></Sts>"
        b"<ValDt><DtTm>2026-12-15T10:30:00</DtTm></ValDt></Ntry>"
    )
    columnas, filas, avisos = _leer("extracto.xml", datos)
    assert filas[0]["estado"] == "PDNG"
    assert filas[0]["fecha"] == "2026-12-15T10:30:00"
    assert "reversion" in columnas
    assert filas[0]["reversion"] == "sí"
    assert any("reversión" in a for a in avisos), avisos


def test_pain008_identificador_acreedor_de_operacion_manda_y_fecha_dt():
    datos = (
        b'<Document xmlns="urn:iso:std:iso:20022:tech:xsd:pain.008.001.08">'
        b"<CstmrDrctDbtInitn><GrpHdr><MsgId>M</MsgId>"
        b"<CreDtTm>2026-12-10T09:30:00</CreDtTm><NbOfTxs>1</NbOfTxs>"
        b"<CtrlSum>10.00</CtrlSum></GrpHdr>"
        b"<PmtInf><PmtInfId>L1</PmtInfId><NbOfTxs>1</NbOfTxs>"
        b"<CtrlSum>10.00</CtrlSum>"
        b"<ReqdColltnDt><Dt>2026-12-15</Dt></ReqdColltnDt>"
        b"<Cdtr><Nm>Empresa</Nm></Cdtr>"
        b"<CdtrAcct><Id><IBAN>ES7620770024003102575766</IBAN></Id></CdtrAcct>"
        b"<CdtrSchmeId><Id><PrvtId><Othr><Id>ES12000LOTE</Id></Othr>"
        b"</PrvtId></Id></CdtrSchmeId>"
        b"<DrctDbtTxInf><PmtId><EndToEndId>A</EndToEndId></PmtId>"
        b'<InstdAmt Ccy="EUR">10.00</InstdAmt>'
        b"<DrctDbtTx><MndtRltdInf><MndtId>MAND-1</MndtId>"
        b"<DtOfSgntr>2025-09-01</DtOfSgntr></MndtRltdInf>"
        b"<CdtrSchmeId><Id><PrvtId><Othr><Id>ES12000OPERACION</Id></Othr>"
        b"</PrvtId></Id></CdtrSchmeId></DrctDbtTx>"
        b"<Dbtr><Nm>Ana</Nm></Dbtr>"
        b"<DbtrAcct><Id><IBAN>ES9121000418450200051332</IBAN></Id></DbtrAcct>"
        b"<RmtInf><Ustrd>Cuota</Ustrd>"
        b"<Strd><CdtrRefInf><Ref>RF1</Ref></CdtrRefInf>"
        b"<AddtlRmtInf>extra uno</AddtlRmtInf></Strd>"
        b"<Strd><CdtrRefInf><Ref>RF2</Ref></CdtrRefInf>"
        b"<AddtlRmtInf>extra dos</AddtlRmtInf>"
        b"<AddtlRmtInf>extra tres</AddtlRmtInf></Strd></RmtInf>"
        b"</DrctDbtTxInf></PmtInf></CstmrDrctDbtInitn></Document>"
    )
    _c, filas, _a = _leer("remesa.xml", datos)
    assert filas[0]["identificador_acreedor"] == "ES12000OPERACION"
    assert filas[0]["fecha"] == "2026-12-15"
    assert "RF1" in filas[0]["referencia_estructurada"]
    assert "RF2" in filas[0]["referencia_estructurada"]
    for extra in ("extra uno", "extra dos", "extra tres"):
        assert extra in filas[0]["concepto"], filas[0]


def test_sepa_segundo_cuerpo_avisado_y_esenciales_ausentes():
    datos = (
        b'<Document xmlns="urn:iso:std:iso:20022:tech:xsd:pain.008.001.02">'
        b"<CstmrDrctDbtInitn><GrpHdr><MsgId>M</MsgId></GrpHdr>"
        b"<PmtInf><PmtInfId>L1</PmtInfId>"
        b"<DrctDbtTxInf><PmtId><EndToEndId>A</EndToEndId></PmtId>"
        b"</DrctDbtTxInf></PmtInf></CstmrDrctDbtInitn>"
        b"<BkToCstmrStmt><Stmt><Id>E1</Id></Stmt></BkToCstmrStmt></Document>"
    )
    _c, filas, avisos = _leer("remesa.sepa", datos)
    assert len(filas) == 1
    assert any("BkToCstmrStmt" in a and "no se ha cargado" in a for a in avisos), avisos
    assert any("esenciales" in a and "importe" in a for a in avisos), avisos


def test_version_01123():
    assert __version__ == "0.11.113"
