"""Fechas y decimales en todo estilo habitual (0.10.39).

Punto 8 del testeo de Angel: un Excel con fechas «dd/mm» se tomaba como
texto y al cambiar a tipo fecha no eran válidas; igual con decimales
con punto y con coma. La conversión central (tipos) acepta ahora todo
estilo habitual donde el usuario convierte (nodo «Cambiar el tipo»,
salida tipada, «Modificar un único valor») y la detección en llegada
solo avisa: los datos quedan en bruto tal cual.

Reglas ambiguas declaradas: en español manda día/mes siempre; sin año
vale el año en curso en Europe/Madrid; año de dos cifras 00–49 →
2000–2049 y 50–99 → 1950–1999; «1.234» y «1,234» con un solo signo
son decimales, como siempre en la app.
"""

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from etlmaster.nodos import accion_por_id, ejecutar_accion
from etlmaster.tipos import (
    aviso_tipos,
    clasificar_valor,
    convertir,
    detectar_tipos,
    encaja,
)
from fabricas import hacer_tabla

ANIO = datetime.now(ZoneInfo("Europe/Madrid")).year


@pytest.mark.parametrize(
    ("valor", "esperado"),
    [
        # Sin año: el año en curso (el caso de Angel).
        ("12/11", f"{ANIO}-11-12"),
        ("5/2", f"{ANIO}-02-05"),
        ("12-11", f"{ANIO}-11-12"),
        ("12 nov", f"{ANIO}-11-12"),
        # Con año de dos y de cuatro cifras, cualquier separador.
        ("12/11/26", "2026-11-12"),
        ("12/11/2026", "2026-11-12"),
        ("12-11-2026", "2026-11-12"),
        ("12.11.2026", "2026-11-12"),
        ("5/2/2026", "2026-02-05"),
        # Año primero.
        ("2026-11-12", "2026-11-12"),
        ("2026/11/12", "2026-11-12"),
        ("2026.11.12", "2026-11-12"),
        # Mes en texto español.
        ("12 nov 2026", "2026-11-12"),
        ("12-nov-2026", "2026-11-12"),
        ("12 de noviembre de 2026", "2026-11-12"),
        ("12 noviembre 2026", "2026-11-12"),
        ("noviembre 12, 2026", "2026-11-12"),
        ("nov 12 2026", "2026-11-12"),
        ("12 NOVIEMBRE 2026", "2026-11-12"),
        # Día de semana delante.
        ("lunes, 12 de noviembre de 2026", "2026-11-12"),
        ("jueves 12/11/2026", "2026-11-12"),
        # Día/mes manda siempre: 05/02 es 5 de febrero.
        ("05/02/2026", "2026-02-05"),
        # Año de dos cifras: 00–49 → 2000s, 50–99 → 1900s.
        ("12/11/49", "2049-11-12"),
        ("12/11/50", "1950-11-12"),
        ("12/11/99", "1999-11-12"),
        ("12/11/00", "2000-11-12"),
    ],
)
def test_fechas_validas(valor, esperado):
    assert convertir(valor, "fecha") == esperado
    assert clasificar_valor(valor) == "fecha"
    assert encaja(valor, "fecha")


@pytest.mark.parametrize(
    ("valor", "esperado"),
    [
        ("12/11/2026 09:30", "2026-11-12T09:30:00"),
        ("12/11/2026 09:30:15", "2026-11-12T09:30:15"),
        ("12/11 09:30", f"{ANIO}-11-12T09:30:00"),
        ("2026-11-12T09:30", "2026-11-12T09:30:00"),
        ("2026-11-12 09:30:15", "2026-11-12T09:30:15"),
        ("2026-11-12T09:30:00+01:00", "2026-11-12T09:30:00+01:00"),
        ("2026-11-12T09:30:00Z", "2026-11-12T09:30:00+00:00"),
        ("12 nov 2026 09:30", "2026-11-12T09:30:00"),
    ],
)
def test_fechas_con_hora(valor, esperado):
    assert convertir(valor, "fecha_hora") == esperado
    assert clasificar_valor(valor) == "fecha_hora"
    # A fecha a secas se queda el día.
    assert convertir(valor, "fecha") == esperado[:10]


@pytest.mark.parametrize(
    "valor",
    [
        "31/02",
        "31/02/2026",
        "32/01/2026",
        "00/05/2026",
        "12/13/2026",
        "2026-02-30",
        "sin fecha",
        "12 de nosiembre de 2026",
        "12/11/202",
    ],
)
def test_fechas_invalidas_error_en_llano(valor):
    assert clasificar_valor(valor) == "texto"
    assert not encaja(valor, "fecha")
    with pytest.raises(ValueError, match="no es una fecha válida"):
        convertir(valor, "fecha")


@pytest.mark.parametrize(
    ("valor", "esperado"),
    [
        ("1234.56", 1234.56),
        ("1234,56", 1234.56),
        ("1.234,56", 1234.56),
        ("1,234.56", 1234.56),
        ("1 234,56", 1234.56),
        ("1 234.56", 1234.56),
        ("1\u202f234,56", 1234.56),  # espacio fino de miles
        ("1\u00a0234,56", 1234.56),  # espacio duro de miles
        ("-1.234,56", -1234.56),
        ("+1234,56", 1234.56),
        ("(1.234,56)", -1234.56),  # contable
        (",5", 0.5),
        (".5", 0.5),
        ("5,", 5.0),
        ("5.", 5.0),
        ("45,99", 45.99),  # los de siempre siguen pasando
        ("1.250,50", 1250.50),
        ("120.50", 120.50),
        ("1,5e3", 1500.0),
        # Ambiguo con un solo signo: decimal, como siempre en la app.
        ("1.234", 1.234),
        ("1,234", 1.234),
    ],
)
def test_decimales_validos(valor, esperado):
    assert convertir(valor, "numero") == esperado
    assert clasificar_valor(valor) == "numero"
    assert encaja(valor, "numero")


@pytest.mark.parametrize(
    ("valor", "esperado"),
    [
        ("85", 85),
        ("-42", -42),
        ("1.250.000", 1250000),
        ("1,250,000", 1250000),
        ("1 250 000", 1250000),
        ("1 250", 1250),
        ("(1.250)", -1.25),  # un solo signo dentro: decimal
    ],
)
def test_enteros_con_miles(valor, esperado):
    assert convertir(valor, "numero") == esperado
    if isinstance(esperado, int):
        assert clasificar_valor(valor) == "entero"
        assert convertir(valor, "entero") == esperado


@pytest.mark.parametrize(
    ("valor", "esperado"), [("12,5%", 12.5), ("12.5%", 12.5), ("1.234,5 %", 1234.5)]
)
def test_porcentajes(valor, esperado):
    assert convertir(valor, "porcentaje") == esperado
    assert clasificar_valor(valor) == "porcentaje"


@pytest.mark.parametrize(
    "valor",
    ["abc", "1.23,45", "12,34,56", "1 23,45", "1.234,56,7", "--5", "(1.234,56", "12,5 €/mes"],
)
def test_numeros_invalidos_error_no_cero(valor):
    assert clasificar_valor(valor) == "texto"
    with pytest.raises(ValueError, match="no es un número"):
        convertir(valor, "numero")


def test_telefono_sigue_texto_pero_convierte_a_proposito():
    assert clasificar_valor("654 987 321") == "texto"
    assert convertir("654 987 321", "entero") == 654987321
    columnas = detectar_tipos(["telefono"], [{"telefono": "654 987 321"}] * 2)
    assert columnas[0].tipo == "texto"


def test_deteccion_en_llegada_solo_avisa_y_no_toca_el_bruto():
    filas = [
        {"fecha": "12/11", "importe": "1.234,56"},
        {"fecha": "03/12", "importe": "2,5"},
        {"fecha": "31/02", "importe": "3.5"},
    ]
    columnas = detectar_tipos(["fecha", "importe"], filas)
    assert [c.tipo for c in columnas] == ["fecha", "numero"]
    aviso = aviso_tipos(["fecha", "importe"], filas)
    # Solo la fecha imposible avisa; las cifras cuadran con la salida.
    assert aviso["total"] == 1
    assert aviso["columnas"][0]["no_encajan"] == 1
    assert aviso["columnas"][0]["ejemplos"] == ["31/02"]
    # Llegada en bruto intacta: detectar no reescribe nada.
    assert filas[0] == {"fecha": "12/11", "importe": "1.234,56"}


def test_caso_angel_cambiar_tipo_dd_mm_y_decimales_mezclados():
    tabla = hacer_tabla(
        [("fecha", "texto"), ("importe", "texto")],
        [
            {"fecha": "12/11", "importe": "1.234,56"},
            {"fecha": "03/12", "importe": "2.5"},
            {"fecha": "28/02", "importe": "3,75"},
        ],
    )
    r = ejecutar_accion("cambiar_tipo", {"columnas": ["fecha"], "tipo_nuevo": "fecha"}, [tabla])
    assert [f["fecha"] for f in r.tabla.filas] == [
        f"{ANIO}-11-12",
        f"{ANIO}-12-03",
        f"{ANIO}-02-28",
    ]
    assert r.filas_error == ()
    r = ejecutar_accion(
        "cambiar_tipo", {"columnas": ["importe"], "tipo_nuevo": "numero"}, [r.tabla]
    )
    assert [f["importe"] for f in r.tabla.filas] == [1234.56, 2.5, 3.75]
    assert r.filas_error == ()


def test_modificar_unico_valor_con_dd_mm():
    tabla = hacer_tabla(
        [("codigo", "texto"), ("fecha", "fecha")],
        [{"codigo": "A-1", "fecha": "2026-01-05"}],
    )
    r = ejecutar_accion(
        "modificar_unico_valor",
        {
            "columna": "fecha",
            "columna_referencia": "codigo",
            "valor_referencia": "A-1",
            "valor_nuevo": "12/11",
        },
        [tabla],
    )
    assert r.tabla.filas[0]["fecha"] == f"{ANIO}-11-12"


def test_ayuda_en_llano_donde_se_convierte():
    accion = accion_por_id("cambiar_tipo")
    texto = accion["descripcion"] + accion["ejemplo"]
    assert "año en curso" in texto
    assert "día/mes siempre" in texto
    ayuda = next(p["ayuda"] for p in accion["parametros"] if p["clave"] == "tipo_nuevo")
    assert "05/02" in ayuda and "1.234,56" in ayuda


def test_dd_mm_con_puntos_sin_anio_solo_al_convertir_a_proposito():
    # «12.11» a secas es un decimal (como siempre); a fecha, a propósito.
    assert clasificar_valor("12.11") == "numero"
    assert convertir("12.11", "fecha") == f"{ANIO}-11-12"
