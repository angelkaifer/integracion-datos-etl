"""SEPA de entrada (0.10.25): pain.008, pain.001 y camt.053 en llano.

Ejemplos sintéticos fieles a ISO 20022, sin datos reales. Una fila por
operación, totales de cabecera/lote/resumen contrastados y avisados.
"""

from decimal import Decimal

import pytest

from etlmaster.formatos import leer_archivo_con_avisos

PAIN_008 = b"""<?xml version="1.0" encoding="UTF-8"?>
<Document xmlns="urn:iso:std:iso:20022:tech:xsd:pain.008.001.02">
<CstmrDrctDbtInitn>
<GrpHdr><MsgId>REMESA-2026-12</MsgId><CreDtTm>2026-12-10T09:30:00</CreDtTm>
<NbOfTxs>3</NbOfTxs><CtrlSum>350.75</CtrlSum>
<InitgPty><Nm>Academia Ejemplo SL</Nm></InitgPty></GrpHdr>
<PmtInf><PmtInfId>LOTE-RCUR</PmtInfId><PmtMtd>DD</PmtMtd>
<NbOfTxs>2</NbOfTxs><CtrlSum>200.75</CtrlSum>
<PmtTpInf><SvcLvl><Cd>SEPA</Cd></SvcLvl><LclInstrm><Cd>CORE</Cd></LclInstrm>
<SeqTp>RCUR</SeqTp></PmtTpInf><ReqdColltnDt>2026-12-15</ReqdColltnDt>
<Cdtr><Nm>Academia Ejemplo SL</Nm></Cdtr>
<CdtrAcct><Id><IBAN>ES7620770024003102575766</IBAN></Id></CdtrAcct>
<CdtrAgt><FinInstnId><BIC>CAIXESBBXXX</BIC></FinInstnId></CdtrAgt>
<ChrgBr>SLEV</ChrgBr>
<CdtrSchmeId><Id><PrvtId><Othr><Id>ES12000B12345678</Id>
<SchmeNm><Prtry>SEPA</Prtry></SchmeNm></Othr></PrvtId></Id></CdtrSchmeId>
<DrctDbtTxInf><PmtId><InstrId>REC-1</InstrId><EndToEndId>CUOTA-ANA-12</EndToEndId></PmtId>
<InstdAmt Ccy="EUR">120.50</InstdAmt>
<DrctDbtTx><MndtRltdInf><MndtId>MANDATO-ANA</MndtId>
<DtOfSgntr>2025-09-01</DtOfSgntr></MndtRltdInf></DrctDbtTx>
<DbtrAgt><FinInstnId><BIC>BBVAESMMXXX</BIC></FinInstnId></DbtrAgt>
<Dbtr><Nm>Ana Lopez</Nm></Dbtr>
<DbtrAcct><Id><IBAN>ES9121000418450200051332</IBAN></Id></DbtrAcct>
<RmtInf><Ustrd>Cuota diciembre Ana</Ustrd></RmtInf></DrctDbtTxInf>
<DrctDbtTxInf><PmtId><EndToEndId>CUOTA-LUIS-12</EndToEndId></PmtId>
<InstdAmt Ccy="EUR">80.25</InstdAmt>
<DrctDbtTx><MndtRltdInf><MndtId>MANDATO-LUIS</MndtId>
<DtOfSgntr>2025-09-02</DtOfSgntr></MndtRltdInf></DrctDbtTx>
<Dbtr><Nm>Luis Perez</Nm></Dbtr>
<DbtrAcct><Id><IBAN>ES7921000813610123456789</IBAN></Id></DbtrAcct>
<RmtInf><Strd><CdtrRefInf><Tp><CdOrPrtry><Cd>SCOR</Cd></CdOrPrtry></Tp>
<Ref>RF18539007547034</Ref></CdtrRefInf></Strd></RmtInf></DrctDbtTxInf>
</PmtInf>
<PmtInf><PmtInfId>LOTE-FRST</PmtInfId><PmtMtd>DD</PmtMtd>
<NbOfTxs>1</NbOfTxs><CtrlSum>150.00</CtrlSum>
<PmtTpInf><SeqTp>FRST</SeqTp></PmtTpInf>
<ReqdColltnDt>2026-12-16</ReqdColltnDt>
<Cdtr><Nm>Academia Ejemplo SL</Nm></Cdtr>
<CdtrAcct><Id><IBAN>ES7620770024003102575766</IBAN></Id></CdtrAcct>
<CdtrSchmeId><Id><PrvtId><Othr><Id>ES12000B12345678</Id></Othr>
</PrvtId></Id></CdtrSchmeId>
<DrctDbtTxInf><PmtId><EndToEndId>MATRICULA-MARA</EndToEndId></PmtId>
<InstdAmt Ccy="EUR">150.00</InstdAmt>
<DrctDbtTx><MndtRltdInf><MndtId>MANDATO-MARA</MndtId>
<DtOfSgntr>2026-12-01</DtOfSgntr></MndtRltdInf></DrctDbtTx>
<Dbtr><Nm>Mara Diaz</Nm></Dbtr>
<DbtrAcct><Id><IBAN>ES6000491500051234567892</IBAN></Id></DbtrAcct>
<RmtInf><Ustrd>Matricula Mara</Ustrd></RmtInf></DrctDbtTxInf>
</PmtInf>
</CstmrDrctDbtInitn></Document>"""

PAIN_001 = b"""<?xml version="1.0" encoding="UTF-8"?>
<Document xmlns="urn:iso:std:iso:20022:tech:xsd:pain.001.001.03">
<CstmrCdtTrfInitn>
<GrpHdr><MsgId>PAGOS-12</MsgId><CreDtTm>2026-12-11T08:00:00</CreDtTm>
<NbOfTxs>2</NbOfTxs><CtrlSum>999.99</CtrlSum></GrpHdr>
<PmtInf><PmtInfId>NOMINAS</PmtInfId><PmtMtd>TRF</PmtMtd>
<NbOfTxs>2</NbOfTxs><CtrlSum>1000.00</CtrlSum>
<ReqdExctnDt>2026-12-20</ReqdExctnDt>
<Dbtr><Nm>Empresa Ejemplo SL</Nm></Dbtr>
<DbtrAcct><Id><IBAN>ES7620770024003102575766</IBAN></Id></DbtrAcct>
<CdtTrfTxInf><PmtId><InstrId>PAGO-1</InstrId><EndToEndId>NOMINA-ANA</EndToEndId></PmtId>
<Amt><InstdAmt Ccy="EUR">600.00</InstdAmt></Amt>
<Cdtr><Nm>Ana Lopez</Nm></Cdtr>
<CdtrAcct><Id><IBAN>ES9121000418450200051332</IBAN></Id></CdtrAcct>
<RmtInf><Ustrd>Nomina diciembre</Ustrd></RmtInf></CdtTrfTxInf>
<CdtTrfTxInf><PmtId><EndToEndId>NOMINA-LUIS</EndToEndId></PmtId>
<Amt><InstdAmt Ccy="EUR">400.00</InstdAmt></Amt>
<Cdtr><Nm>Luis Perez</Nm></Cdtr>
<CdtrAcct><Id><IBAN>ES7921000813610123456789</IBAN></Id></CdtrAcct>
<RmtInf><Ustrd>Nomina diciembre</Ustrd></RmtInf></CdtTrfTxInf>
</PmtInf></CstmrCdtTrfInitn></Document>"""

CAMT_053 = b"""<?xml version="1.0" encoding="UTF-8"?>
<Document xmlns="urn:iso:std:iso:20022:tech:xsd:camt.053.001.02">
<BkToCstmrStmt>
<GrpHdr><MsgId>EXTRACTO-12</MsgId><CreDtTm>2027-01-02T07:00:00</CreDtTm></GrpHdr>
<Stmt><Id>ES7620770024003102575766-202612</Id>
<Acct><Id><IBAN>ES7620770024003102575766</IBAN></Id><Ccy>EUR</Ccy>
<Ownr><Nm>Academia Ejemplo SL</Nm></Ownr></Acct>
<Bal><Tp><CdOrPrtry><Cd>OPBD</Cd></CdOrPrtry></Tp>
<Amt Ccy="EUR">1000.00</Amt><CdtDbtInd>CRDT</CdtDbtInd>
<Dt><Dt>2026-12-01</Dt></Dt></Bal>
<Bal><Tp><CdOrPrtry><Cd>CLBD</Cd></CdOrPrtry></Tp>
<Amt Ccy="EUR">1150.75</Amt><CdtDbtInd>CRDT</CdtDbtInd>
<Dt><Dt>2026-12-31</Dt></Dt></Bal>
<TxsSummry>
<TotalEntries><NbOfNtries>3</NbOfNtries><Sum>401.25</Sum></TotalEntries>
<TotalCdtNtries><NbOfNtries>2</NbOfNtries><Sum>276.00</Sum></TotalCdtNtries>
<TotalDbtNtries><NbOfNtries>1</NbOfNtries><Sum>125.25</Sum></TotalDbtNtries>
</TxsSummry>
<Ntry><Amt Ccy="EUR">200.75</Amt><CdtDbtInd>CRDT</CdtDbtInd><Sts>BOOK</Sts>
<BookgDt><Dt>2026-12-15</Dt></BookgDt><ValDt><Dt>2026-12-15</Dt></ValDt>
<AcctSvcrRef>BANCO-001</AcctSvcrRef>
<NtryDtls><TxDtls><Refs><EndToEndId>CUOTA-ANA-12</EndToEndId>
<MndtId>MANDATO-ANA</MndtId></Refs>
<RltdPties><Dbtr><Nm>Ana Lopez</Nm></Dbtr>
<DbtrAcct><Id><IBAN>ES9121000418450200051332</IBAN></Id></DbtrAcct></RltdPties>
<RmtInf><Ustrd>Cuota diciembre Ana</Ustrd></RmtInf></TxDtls></NtryDtls></Ntry>
<Ntry><Amt Ccy="EUR">75.25</Amt><CdtDbtInd>CRDT</CdtDbtInd><Sts>BOOK</Sts>
<BookgDt><Dt>2026-12-16</Dt></BookgDt><AcctSvcrRef>BANCO-002</AcctSvcrRef>
<AddtlNtryInf>Transferencia recibida</AddtlNtryInf></Ntry>
<Ntry><Amt Ccy="EUR">125.25</Amt><CdtDbtInd>DBIT</CdtDbtInd><Sts>BOOK</Sts>
<BookgDt><Dt>2026-12-20</Dt></BookgDt><AcctSvcrRef>BANCO-003</AcctSvcrRef>
<NtryDtls><TxDtls><Refs><EndToEndId>NOMINA-ANA</EndToEndId></Refs>
<RltdPties><Cdtr><Nm>Ana Lopez</Nm></Cdtr>
<CdtrAcct><Id><IBAN>ES9121000418450200051332</IBAN></Id></CdtrAcct></RltdPties>
<RmtInf><Ustrd>Nomina diciembre</Ustrd></RmtInf></TxDtls></NtryDtls></Ntry>
</Stmt></BkToCstmrStmt></Document>"""


def test_pain008_adeudos_lotes_mandatos_y_totales_exactos():
    columnas, filas, avisos = leer_archivo_con_avisos("remesa.xml", PAIN_008)
    assert columnas[:3] == ["tipo", "mensaje", "fecha_creacion"]
    assert len(filas) == 3
    ana = filas[0]
    assert ana["tipo"] == "adeudo SEPA"
    assert ana["mensaje"] == "REMESA-2026-12"
    assert ana["lote"] == "LOTE-RCUR"
    assert ana["fecha"] == "2026-12-15"
    assert ana["deudor"] == "Ana Lopez"
    assert ana["iban_deudor"] == "ES9121000418450200051332"
    assert ana["acreedor"] == "Academia Ejemplo SL"
    assert ana["iban_acreedor"] == "ES7620770024003102575766"
    assert ana["importe"] == "120.50"
    assert ana["moneda"] == "EUR"
    assert ana["mandato"] == "MANDATO-ANA"
    assert ana["fecha_mandato"] == "2025-09-01"
    assert ana["tipo_adeudo"] == "RCUR"
    assert ana["identificador_acreedor"] == "ES12000B12345678"
    assert ana["referencia"] == "CUOTA-ANA-12"
    assert ana["referencia_interna"] == "REC-1"
    assert ana["concepto"] == "Cuota diciembre Ana"
    assert filas[1]["referencia_estructurada"] == "RF18539007547034"
    assert filas[2]["tipo_adeudo"] == "FRST"
    assert sum(Decimal(f["importe"]) for f in filas) == Decimal("350.75")
    assert any("pain.008.001.02 cargado: 3 operaciones" in a for a in avisos)
    assert any("cabecera del mensaje contrastados: 3 operaciones" in a for a in avisos)
    assert any("no se ha validado el esquema oficial SEPA" in a for a in avisos)
    assert not any(a.startswith("Ojo") for a in avisos)


def test_pain001_transferencias_y_descuadre_cabecera_avisado():
    _columnas, filas, avisos = leer_archivo_con_avisos("pagos.sepa", PAIN_001)
    assert len(filas) == 2
    assert filas[0]["tipo"] == "transferencia SEPA"
    assert filas[0]["deudor"] == "Empresa Ejemplo SL"
    assert filas[0]["acreedor"] == "Ana Lopez"
    assert filas[0]["fecha"] == "2026-12-20"
    assert sum(Decimal(f["importe"]) for f in filas) == Decimal("1000.00")
    # El lote cuadra; la cabecera declara 999.99 y se avisa sin corregir.
    assert any("lote «NOMINAS» contrastados" in a for a in avisos)
    assert any("Ojo con la cabecera del mensaje" in a and "diferencia 0.01" in a for a in avisos)


def test_camt053_apuntes_con_signo_resumen_y_saldos_exactos():
    _columnas, filas, avisos = leer_archivo_con_avisos("extracto.xml", CAMT_053)
    assert len(filas) == 3
    assert [f["importe"] for f in filas] == ["200.75", "75.25", "-125.25"]
    assert [f["sentido"] for f in filas] == ["abono", "abono", "cargo"]
    assert sum(Decimal(f["importe"]) for f in filas) == Decimal("150.75")
    assert filas[0]["cuenta_extracto"] == "ES7620770024003102575766"
    assert filas[0]["acreedor"] == "Academia Ejemplo SL"
    assert filas[0]["mandato"] == "MANDATO-ANA"
    assert filas[2]["deudor"] == "Academia Ejemplo SL"
    assert filas[2]["iban_deudor"] == "ES7620770024003102575766"
    assert filas[2]["estado"] == "BOOK"
    assert any("resumen del extracto contrastados: 3 operaciones" in a for a in avisos)
    assert any("Saldos contrastados: apertura 1000.00" in a for a in avisos)
    assert not any(a.startswith("Ojo") for a in avisos)


def test_sepa_no_xml_no_sepa_y_xxe_en_llano():
    with pytest.raises(ValueError, match="los ficheros SEPA son XML"):
        leer_archivo_con_avisos("malo.sepa", b"esto no es xml")
    with pytest.raises(ValueError, match="no parece un SEPA"):
        leer_archivo_con_avisos("otro.sepa", b"<Document><OtraCosa/></Document>")
    xxe = (
        b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY e SYSTEM '
        b'"file:///etc/passwd">]><Document>&e;</Document>'
    )
    with pytest.raises(ValueError, match="seguridad"):
        leer_archivo_con_avisos("xxe.xml", xxe)


def test_xml_generico_no_se_confunde_con_sepa():
    _columnas, filas, _avisos = leer_archivo_con_avisos(
        "datos.xml",
        b"<raiz><fila><nombre>Ana</nombre></fila><fila><nombre>Luis</nombre></fila></raiz>",
    )
    assert [f["nombre"] for f in filas] == ["Ana", "Luis"]
