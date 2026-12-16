"""Dashboard F0: contrato productor-lienzo, adaptadores y productores.

Contrato JSON versionado {version, id, tipo, titulo, posicion,
datos, opciones} con tipos indicador/grafico/tabla/texto/alerta/
filtro y validación estricta: una pieza mal formada sale como pieza
aviso en su hueco sin tumbar el lote (también con mutaciones al
azar). El mapeo de las 49 piezas del banco cuadra 44 directo + 2 con
adaptador + 3 que no encajan, cruzado con el catálogo real.
"""

import copy
import json
import math
import random
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from etlmaster import __version__
from etlmaster.banco import CATALOGO_PIEZAS
from etlmaster.dashboard_contrato import (
    MAPEO_CATALOGO_BANCO,
    TIPOS_PIEZA,
    adaptar_lote_banco,
    adaptar_resultado_banco,
    cuentas_mapeo_banco,
    esquema_json_contrato,
    formatear_valor_indicador,
    lote_a_json,
    mapeo_pieza_banco,
    pieza_aviso,
    producir_alerta,
    producir_filtro,
    producir_indicador,
    validar_lote,
    validar_pieza,
    validar_pieza_json,
)

RAIZ = Path(__file__).resolve().parent.parent


def _tabla_datos():
    return {
        "columnas": [
            {"nombre": "grupo", "tipo": "texto"},
            {"nombre": "media", "tipo": "numero"},
        ],
        "filas": [
            {"grupo": "Online", "media": 38},
            {"grupo": "Tienda", "media": 31.5},
        ],
    }


def _procedencia():
    return {"avisos": [], "supuestos": [], "resumen": None, "cuentas": None, "cifra": None}


def _pieza(tipo, datos, id=None):
    return {
        "version": 1,
        "id": id or f"pieza-{tipo}",
        "tipo": tipo,
        "titulo": f"Pieza {tipo}",
        "posicion": {"x": 0, "y": 0, "ancho": 6, "alto": 4},
        "datos": datos,
        "opciones": {},
    }


def _piezas_validas():
    return {
        "indicador": producir_indicador(
            "ind-1",
            "Ventas",
            1234.5,
            formato="moneda",
            valor_anterior=1000,
            etiqueta_comparacion="frente al mes pasado",
            umbral_ambar=1200,
            umbral_rojo=800,
        ),
        "grafico": _pieza(
            "grafico",
            {
                **_procedencia(),
                "tipo_grafico": "barras",
                "columna_x": "grupo",
                "columna_y": "media",
                "columna_grupo": None,
                "puntos": [
                    {"x": "Online", "y": 38, "serie": "2026", "extras": {"porcentaje": 54.7}},
                    {"x": "Tienda", "y": 31.5, "serie": None, "extras": {}},
                ],
                "extras": {"banda": [{"x": "Online", "min": 35, "max": 41}]},
                "tabla_exacta": _tabla_datos(),
            },
        ),
        "tabla": _pieza("tabla", {**_procedencia(), **_tabla_datos()}),
        "texto": _pieza(
            "texto",
            {
                **_procedencia(),
                "texto": "Las ventas subieron un 23,5 %.",
                "aviso": False,
                "motivo": None,
                "nivel": None,
            },
        ),
        "alerta": producir_alerta(
            "ale-1",
            "Stock",
            "rojo",
            "Stock bajo",
            detalle="Quedan 3",
            valor=3,
            umbral=10,
            comparador_umbral="menor",
        ),
        "filtro": producir_filtro(
            "fil-1",
            "Periodo",
            "periodo",
            [{"valor": "2026-01", "etiqueta": "enero de 2026"}],
            seleccion="2026-01",
            afectadas=["ind-1"],
        ),
    }


# ---------------------------------------------------------------------------
# Contrato válido
# ---------------------------------------------------------------------------


def test_version_del_repositorio():
    assert __version__ == "0.11.60"
    assert 'version = "0.11.60"' in (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert '__version__ = "0.11.60"' in (RAIZ / "src/etlmaster/__init__.py").read_text(
        encoding="utf-8"
    )


def test_cada_tipo_valido_y_orden_de_claves():
    piezas = _piezas_validas()
    assert set(piezas) == set(TIPOS_PIEZA)
    for tipo, pieza in piezas.items():
        validada = validar_pieza(pieza)
        assert validada["tipo"] == tipo
        assert list(validada) == [
            "version",
            "id",
            "tipo",
            "titulo",
            "posicion",
            "datos",
            "opciones",
        ]
        assert validar_pieza_json(json.dumps(validada, ensure_ascii=False)) == validada
    lote = validar_lote(list(piezas.values()))
    assert [p["tipo"] for p in lote] == list(piezas)
    assert json.loads(lote_a_json(list(piezas.values()))) == lote


def test_esquema_json_del_contrato():
    esquema = esquema_json_contrato()
    texto = json.dumps(esquema)
    for tipo in TIPOS_PIEZA:
        assert tipo in texto


def test_pieza_aviso_es_texto_marcado():
    aviso = pieza_aviso("h1", "Hueco", "Falta R.", motivo="espera_r")
    assert aviso["tipo"] == "texto"
    assert aviso["datos"]["aviso"] is True
    assert aviso["datos"]["motivo"] == "espera_r"
    assert aviso["datos"]["nivel"] == "ambar"


# ---------------------------------------------------------------------------
# Contrato inválido: cada tipo y lo común
# ---------------------------------------------------------------------------


def _mutar(pieza, ruta, valor):
    copia = copy.deepcopy(pieza)
    destino = copia
    for trozo in ruta[:-1]:
        destino = destino[trozo]
    if valor is _BORRAR:
        del destino[ruta[-1]]
    else:
        destino[ruta[-1]] = valor
    return copia


class _Borrar:
    pass


_BORRAR = _Borrar()


def _casos_invalidos():
    validas = _piezas_validas()
    tabla, grafico, texto = validas["tabla"], validas["grafico"], validas["texto"]
    indicador, alerta, filtro = validas["indicador"], validas["alerta"], validas["filtro"]
    casos = [
        ("no es objeto", [1, 2]),
        ("version futura", _mutar(tabla, ("version",), 2)),
        ("version texto", _mutar(tabla, ("version",), "1")),
        ("version booleana", _mutar(tabla, ("version",), True)),
        ("sin version", _mutar(tabla, ("version",), _BORRAR)),
        ("sin id", _mutar(tabla, ("id",), _BORRAR)),
        ("id vacío", _mutar(tabla, ("id",), "  ")),
        ("id con espacios", _mutar(tabla, ("id",), " pieza ")),
        ("tipo inventado", _mutar(tabla, ("tipo",), "mapa")),
        ("sin tipo", _mutar(tabla, ("tipo",), _BORRAR)),
        ("titulo vacío", _mutar(tabla, ("titulo",), "")),
        ("titulo número", _mutar(tabla, ("titulo",), 5)),
        ("sin posicion", _mutar(tabla, ("posicion",), _BORRAR)),
        ("posicion x negativa", _mutar(tabla, ("posicion", "x"), -1)),
        ("posicion x decimal", _mutar(tabla, ("posicion", "x"), 0.5)),
        ("posicion x texto", _mutar(tabla, ("posicion", "x"), "0")),
        ("posicion x booleana", _mutar(tabla, ("posicion", "x"), True)),
        ("ancho cero", _mutar(tabla, ("posicion", "ancho"), 0)),
        ("posicion con clave de más", _mutar(tabla, ("posicion", "z"), 1)),
        ("datos no objeto", _mutar(tabla, ("datos",), [])),
        ("opciones no objeto", _mutar(tabla, ("opciones",), [])),
        ("opciones con NaN", _mutar(tabla, ("opciones",), {"a": float("nan")})),
        ("opciones con tupla", _mutar(tabla, ("opciones",), {"a": (1, 2)})),
        ("opciones con conjunto", _mutar(tabla, ("opciones",), {"a": {1}})),
        ("clave de más en raíz", _mutar(tabla, ("extra",), 1)),
        ("clave de más en datos", _mutar(tabla, ("datos", "extra"), 1)),
        # indicador
        ("indicador valor texto", _mutar(indicador, ("datos", "valor"), "1234")),
        ("indicador valor booleano", _mutar(indicador, ("datos", "valor"), True)),
        ("indicador valor NaN", _mutar(indicador, ("datos", "valor"), float("nan"))),
        ("indicador valor infinito", _mutar(indicador, ("datos", "valor"), float("inf"))),
        ("indicador formato inventado", _mutar(indicador, ("datos", "formato"), "euros")),
        ("indicador moneda sin código", _mutar(indicador, ("datos", "moneda"), None)),
        ("indicador moneda minúscula", _mutar(indicador, ("datos", "moneda"), "eur")),
        ("indicador decimales 7", _mutar(indicador, ("datos", "decimales"), 7)),
        ("indicador decimales decimal", _mutar(indicador, ("datos", "decimales"), 1.5)),
        (
            "indicador formateado incoherente",
            _mutar(indicador, ("datos", "valor_formateado"), "1.234,51 €"),
        ),
        (
            "indicador variación incoherente",
            _mutar(indicador, ("datos", "comparacion", "variacion_absoluta"), 1),
        ),
        (
            "indicador porcentual incoherente",
            _mutar(indicador, ("datos", "comparacion", "variacion_porcentual"), 1),
        ),
        (
            "indicador semáforo incoherente",
            _mutar(indicador, ("datos", "semaforo", "nivel"), "rojo"),
        ),
        (
            "indicador umbrales al revés",
            _mutar(indicador, ("datos", "semaforo", "umbral_rojo"), 1300),
        ),
        # grafico
        ("grafico sin puntos", _mutar(grafico, ("datos", "puntos"), [])),
        ("grafico punto sin y", _mutar(grafico, ("datos", "puntos", 0), {"x": "Online"})),
        (
            "grafico punto x objeto",
            _mutar(grafico, ("datos", "puntos", 0, "x"), {"a": 1}),
        ),
        (
            "grafico punto y NaN",
            _mutar(grafico, ("datos", "puntos", 0, "y"), float("nan")),
        ),
        ("grafico extras tupla", _mutar(grafico, ("datos", "extras"), {"a": (1,)})),
        ("grafico tipo vacío", _mutar(grafico, ("datos", "tipo_grafico"), "")),
        (
            "grafico tabla exacta incoherente",
            _mutar(grafico, ("datos", "tabla_exacta", "filas"), [{"grupo": "Online"}]),
        ),
        # tabla
        ("tabla sin columnas", _mutar(tabla, ("datos", "columnas"), [])),
        (
            "tabla columnas repetidas",
            _mutar(
                tabla,
                ("datos", "columnas"),
                [{"nombre": "a", "tipo": "texto"}, {"nombre": "a", "tipo": "numero"}],
            ),
        ),
        ("tabla fila incompleta", _mutar(tabla, ("datos", "filas"), [{"grupo": "Online"}])),
        (
            "tabla fila con clave de más",
            _mutar(
                tabla,
                ("datos", "filas"),
                [{"grupo": "Online", "media": 1, "extra": 2}],
            ),
        ),
        (
            "tabla celda lista",
            _mutar(tabla, ("datos", "filas", 0, "media"), [38]),
        ),
        (
            "tabla celda NaN",
            _mutar(tabla, ("datos", "filas", 0, "media"), float("nan")),
        ),
        (
            "tabla columna sin tipo",
            _mutar(tabla, ("datos", "columnas", 0), {"nombre": "grupo"}),
        ),
        # texto
        ("texto vacío", _mutar(texto, ("datos", "texto"), "  ")),
        ("texto aviso sin motivo", _mutar(texto, ("datos", "aviso"), True)),
        (
            "texto motivo sin aviso",
            _mutar(texto, ("datos", "motivo"), "espera_r"),
        ),
        (
            "texto motivo con mayúsculas",
            _mutar(
                _mutar(texto, ("datos", "aviso"), True),
                ("datos", "motivo"),
                "EsperaR",
            ),
        ),
        # alerta
        ("alerta nivel inventado", _mutar(alerta, ("datos", "nivel"), "naranja")),
        ("alerta mensaje vacío", _mutar(alerta, ("datos", "mensaje"), "")),
        ("alerta cruza y verde", _mutar(alerta, ("datos", "nivel"), "verde")),
        (
            "alerta no cruza y rojo",
            _mutar(alerta, ("datos", "valor"), 50),
        ),
        (
            "alerta comparador inventado",
            _mutar(alerta, ("datos", "umbral", "comparador"), "parecido"),
        ),
        # filtro
        ("filtro tipo inventado", _mutar(filtro, ("datos", "tipo_filtro"), "fecha")),
        (
            "filtro periodo selección fuera",
            _mutar(filtro, ("datos", "seleccion"), "2026-02"),
        ),
        (
            "filtro periodo opción entera",
            _mutar(
                filtro,
                ("datos", "opciones"),
                [{"valor": 202601, "etiqueta": "enero"}],
            ),
        ),
        (
            "filtro opciones repetidas",
            _mutar(
                filtro,
                ("datos", "opciones"),
                [
                    {"valor": "2026-01", "etiqueta": "enero"},
                    {"valor": "2026-01", "etiqueta": "enero otra vez"},
                ],
            ),
        ),
        (
            "filtro afectadas repetidas",
            _mutar(filtro, ("datos", "afectadas"), ["ind-1", "ind-1"]),
        ),
        (
            "filtro se afecta a sí mismo",
            _mutar(filtro, ("datos", "afectadas"), ["fil-1"]),
        ),
    ]
    categoria = producir_filtro(
        "fil-cat",
        "Canal",
        "categoria",
        [{"valor": "online", "etiqueta": "Online"}, {"valor": "tienda", "etiqueta": "Tienda"}],
        seleccion=["online"],
        afectadas=["ind-1"],
    )
    rango = producir_filtro(
        "fil-rango",
        "Importe",
        "rango",
        minimo=0,
        maximo=100,
        seleccion={"desde": 10, "hasta": 50},
        afectadas=["ind-1"],
    )
    casos += [
        ("categoria selección vacía", _mutar(categoria, ("datos", "seleccion"), [])),
        (
            "categoria selección fuera",
            _mutar(categoria, ("datos", "seleccion"), ["telefono"]),
        ),
        (
            "categoria selección repetida",
            _mutar(categoria, ("datos", "seleccion"), ["online", "online"]),
        ),
        ("categoria selección suelta", _mutar(categoria, ("datos", "seleccion"), "online")),
        ("rango sin límites", _mutar(rango, ("datos", "limites"), None)),
        (
            "rango con opciones",
            _mutar(rango, ("datos", "opciones"), [{"valor": "a", "etiqueta": "A"}]),
        ),
        (
            "rango selección fuera",
            _mutar(rango, ("datos", "seleccion"), {"desde": 10, "hasta": 150}),
        ),
        (
            "rango desde mayor que hasta",
            _mutar(rango, ("datos", "seleccion"), {"desde": 60, "hasta": 50}),
        ),
        (
            "rango mínimo mayor que máximo",
            _mutar(rango, ("datos", "limites"), {"minimo": 100, "maximo": 0}),
        ),
    ]
    return casos


@pytest.mark.parametrize("nombre,pieza", _casos_invalidos(), ids=lambda c: str(c)[:60])
def test_piezas_mal_formadas_se_rechazan(nombre, pieza):
    with pytest.raises(ValueError, match="mal formada|objeto JSON"):
        validar_pieza(pieza)


def test_validar_pieza_json_mal_formado():
    with pytest.raises(ValueError):
        validar_pieza_json("{no es json")
    with pytest.raises(TypeError):
        validar_pieza_json(5)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# Lote: aviso en su hueco sin tumbar el resto
# ---------------------------------------------------------------------------


def test_lote_sustituye_lo_mal_formado_en_su_hueco():
    validas = _piezas_validas()
    corrupta = _mutar(validas["tabla"], ("datos", "filas"), [{"grupo": "Online"}])
    corrupta["posicion"] = {"x": 6, "y": 4, "ancho": 6, "alto": 4}
    futura = _mutar(validas["texto"], ("version",), 2)
    lote = validar_lote(
        [validas["indicador"], corrupta, futura, None, "basura", validas["indicador"]]
    )
    assert len(lote) == 6
    assert lote[0]["tipo"] == "indicador"
    aviso = lote[1]
    assert aviso["tipo"] == "texto" and aviso["datos"]["aviso"] is True
    assert aviso["id"] == corrupta["id"]
    assert aviso["titulo"] == corrupta["titulo"]
    assert aviso["posicion"] == {"x": 6, "y": 4, "ancho": 6, "alto": 4}
    assert aviso["datos"]["motivo"] == "pieza_mal_formada"
    assert lote[2]["datos"]["motivo"] == "version_no_soportada"
    assert lote[3]["datos"]["aviso"] is True and lote[4]["datos"]["aviso"] is True
    assert lote[5]["datos"]["motivo"] == "id_duplicado"
    assert len({p["id"] for p in lote}) == 6
    for pieza in lote:
        assert validar_pieza(pieza) == pieza
    json.dumps(lote, allow_nan=False)


def test_lote_vacio_y_no_lista():
    assert validar_lote([]) == []
    with pytest.raises(TypeError):
        validar_lote({"id": "x"})  # type: ignore[arg-type]


def test_lote_anidamiento_extremo_no_tumba():
    anidado = {"a": 1}
    for _ in range(40):
        anidado = {"a": anidado}
    pieza = _mutar(_piezas_validas()["texto"], ("opciones",), anidado)
    lote = validar_lote([pieza, _piezas_validas()["indicador"]])
    assert lote[0]["datos"]["aviso"] is True
    assert lote[1]["tipo"] == "indicador"


def _rutas(valor, prefijo=()):
    if isinstance(valor, dict):
        for clave, elemento in valor.items():
            yield prefijo + (clave,)
            yield from _rutas(elemento, prefijo + (clave,))
    elif isinstance(valor, list):
        for indice, elemento in enumerate(valor):
            yield prefijo + (indice,)
            yield from _rutas(elemento, prefijo + (indice,))


def test_fuzz_mutaciones_pieza_corrupta_no_tumba_el_lote():
    azar = random.Random(20261216)
    validas = list(_piezas_validas().values())
    corrupciones = [
        None,
        True,
        False,
        "x",
        "",
        -1,
        0,
        0.5,
        float("nan"),
        float("inf"),
        [],
        {},
        [1, "a"],
        {"a": 1},
        {1, 2},
        (1, 2),
        object(),
    ]
    avisos = 0
    for vuelta in range(600):
        base = copy.deepcopy(azar.choice(validas))
        ruta = azar.choice(list(_rutas(base)))
        if azar.random() < 0.35:
            mutada = _mutar(base, ruta, _BORRAR)
        else:
            mutada = _mutar(base, ruta, copy.deepcopy(azar.choice(corrupciones)))
        buena_a = producir_indicador(f"buena-a-{vuelta}", "Buena A", vuelta, valor_anterior=0)
        buena_b = producir_alerta(f"buena-b-{vuelta}", "Buena B", "verde", "Todo bien")
        lote = validar_lote([buena_a, mutada, buena_b])
        assert len(lote) == 3
        assert lote[0] == buena_a and lote[2] == buena_b
        assert len({p["id"] for p in lote}) == 3
        for pieza in lote:
            assert validar_pieza(pieza) == pieza
        json.dumps(lote, allow_nan=False)
        try:
            validar_pieza(mutada)
        except Exception:
            avisos += 1
            assert lote[1]["tipo"] == "texto"
            assert lote[1]["datos"]["aviso"] is True
    # La mayoría de mutaciones corrompen de verdad: si no, el fuzz no prueba nada.
    assert avisos > 400


# ---------------------------------------------------------------------------
# Mapeo de las 49 piezas
# ---------------------------------------------------------------------------


def test_mapeo_49_cuentas_cuadradas():
    cuentas = cuentas_mapeo_banco()
    assert cuentas == {
        "total": 49,
        "directo": 44,
        "adaptador": 2,
        "no_encaja": 3,
        "directo_por_tipo": {"tabla": 39, "grafico": 4, "texto": 1},
    }
    assert cuentas["directo"] + cuentas["adaptador"] + cuentas["no_encaja"] == 49


def test_mapeo_cruzado_con_el_catalogo_real():
    catalogo = {pieza["id"]: pieza for pieza in CATALOGO_PIEZAS}
    assert len(catalogo) == 49
    assert {e["pieza"] for e in MAPEO_CATALOGO_BANCO} == set(catalogo)
    for entrada in MAPEO_CATALOGO_BANCO:
        real = catalogo[entrada["pieza"]]
        assert entrada["titulo"] == real["titulo"]
        assert entrada["clase_resultado"] == real["resultado_dashboard"]
        if entrada["encaje"] == "directo":
            assert entrada["tipos_contrato"] == (real["resultado_dashboard"],)
    adaptadores = {e["pieza"] for e in MAPEO_CATALOGO_BANCO if e["encaje"] == "adaptador"}
    no_encajan = {e["pieza"] for e in MAPEO_CATALOGO_BANCO if e["encaje"] == "no_encaja"}
    assert adaptadores == {"comparar_grupos", "mi_codigo_r"}
    assert no_encajan == {"comodin_factorial", "comodin_bayes", "comodin_mapa"}
    assert mapeo_pieza_banco("comparar_grupos")["tipos_contrato"] == ("tabla", "indicador")
    assert mapeo_pieza_banco("mi_codigo_r")["tipos_contrato"] == ("tabla",)
    assert mapeo_pieza_banco("inventada") is None
    copia = mapeo_pieza_banco("grafico")
    copia["encaje"] = "roto"
    assert mapeo_pieza_banco("grafico")["encaje"] == "directo"


# ---------------------------------------------------------------------------
# Adaptadores con resultados sintéticos de cada clase
# ---------------------------------------------------------------------------


def _resultado_base(tipo="tabla", **cambios):
    """La forma de banco._resultado_base, con lo que se pida cambiado."""
    resultado = {
        "tipo": tipo,
        "tabla": None,
        "tabla_coeficientes": None,
        "cifra": None,
        "grafico": None,
        "texto": None,
        "avisos": [],
        "supuestos": ["Supuesto declarado."],
        "filas_entrada": 10,
        "filas_salida": 2,
        "filas_usadas": 9,
        "ausentes": 1,
        "resumen": "resumen de la pieza",
        "error": None,
        "codigo_tocado": False,
        "espera_r": False,
        "sin_contraste_r": False,
        "semilla": None,
    }
    resultado.update(cambios)
    return resultado


def _resultado_tabla(**cambios):
    base = {"tabla": _tabla_datos(), "cifra": {"media": 34.75}}
    base.update(cambios)
    return _resultado_base(**base)


def _resultado_grafico(**cambios):
    base = {
        "tabla": _tabla_datos(),
        "grafico": {
            "tipo": "serie_prevision",
            "columna_x": "mes",
            "columna_y": "ventas",
            "puntos": [
                {"x": "2026-01", "y": 10, "serie": "valor"},
                {"x": "2026-02", "y": 12, "serie": "previsión", "desde": 11, "hasta": 13},
            ],
            "banda": [{"x": "2026-02", "min": 11, "max": 13}],
        },
    }
    base.update(cambios)
    return _resultado_base("grafico", **base)


def _resultado_comparar(**cambios):
    base = {
        "tabla": {
            "columnas": [
                {"nombre": "canal", "tipo": "texto"},
                {"nombre": "media de importe", "tipo": "numero"},
                {"nombre": "filas", "tipo": "entero"},
            ],
            "filas": [
                {"canal": "Online", "media de importe": 38, "filas": 2},
                {"canal": "Tienda", "media de importe": 31, "filas": 3},
            ],
        },
        "cifra": {"diferencia": -7, "diferencia_porcentual": -18.42, "p_valor": 0.04},
    }
    base.update(cambios)
    return _resultado_base("cifra", **base)


def test_adaptador_tabla_directa_conserva_procedencia():
    piezas = adaptar_resultado_banco("descriptivos", _resultado_tabla(), id="d1")
    assert len(piezas) == 1
    pieza = piezas[0]
    assert pieza["tipo"] == "tabla" and pieza["titulo"] == "Descriptivos"
    assert pieza["datos"]["filas"] == _tabla_datos()["filas"]
    assert pieza["datos"]["cifra"] == {"media": 34.75}
    assert pieza["datos"]["supuestos"] == ["Supuesto declarado."]
    assert pieza["datos"]["cuentas"]["filas_usadas"] == 9
    assert pieza["opciones"]["origen"] == {
        "banco_pieza": "descriptivos",
        "clase_resultado": "tabla",
    }


def test_adaptador_tabla_fase2_con_estado_al_dia():
    resultado = _resultado_tabla(tipo="variante_anova", estado="al_dia", forma="variante")
    piezas = adaptar_resultado_banco("variante_anova", resultado, id="a1", titulo="ANOVA")
    assert piezas[0]["tipo"] == "tabla" and piezas[0]["titulo"] == "ANOVA"


def test_adaptador_grafico_con_extras_y_tabla_exacta():
    piezas = adaptar_resultado_banco("serie_temporal", _resultado_grafico(), id="g1")
    datos = piezas[0]["datos"]
    assert piezas[0]["tipo"] == "grafico"
    # Catálogo cerrado: la serie con previsión se enseña como línea,
    # declarando la traducción y conservando el tipo original.
    assert datos["tipo_grafico"] == "linea"
    assert datos["extras"]["tipo_banco"] == "serie_prevision"
    assert any("serie_prevision" in aviso for aviso in datos["avisos"])
    assert datos["extras"]["banda"][0]["max"] == 13
    assert datos["puntos"][1]["extras"] == {"desde": 11, "hasta": 13}
    assert datos["tabla_exacta"]["filas"] == _tabla_datos()["filas"]


def test_adaptador_texto():
    resultado = _resultado_base("texto", texto="Subió un 7 %.")
    piezas = adaptar_resultado_banco("texto_huecos", resultado, id="t1")
    assert piezas[0]["tipo"] == "texto"
    assert piezas[0]["datos"]["texto"] == "Subió un 7 %."
    assert piezas[0]["datos"]["aviso"] is False


def test_adaptador_comparar_grupos_tabla_e_indicador():
    piezas = adaptar_resultado_banco("comparar_grupos", _resultado_comparar(), id="c1")
    assert [p["tipo"] for p in piezas] == ["tabla", "indicador"]
    assert [p["id"] for p in piezas] == ["c1:tabla", "c1:indicador"]
    indicador = piezas[1]["datos"]
    assert indicador["valor"] == 31
    assert indicador["etiqueta"] == "media de Tienda"
    assert indicador["comparacion"]["valor_anterior"] == 38
    assert indicador["comparacion"]["variacion_absoluta"] == -7
    assert indicador["comparacion"]["etiqueta"] == "frente a Online"
    assert indicador["cifra"]["p_valor"] == 0.04
    assert piezas[0]["datos"]["cifra"]["diferencia"] == -7


def test_adaptador_mi_codigo_r_tabla_validada():
    resultado = _resultado_tabla(codigo_propio=True, filas_usadas=None, ausentes=None)
    piezas = adaptar_resultado_banco("mi_codigo_r", resultado, id="r1")
    assert piezas[0]["tipo"] == "tabla"
    assert piezas[0]["opciones"]["codigo_propio"] is True
    assert any("Mi código R" in aviso for aviso in piezas[0]["datos"]["avisos"])
    assert piezas[0]["datos"]["cuentas"]["filas_usadas"] is None


@pytest.mark.parametrize("pieza", ["comodin_factorial", "comodin_bayes", "comodin_mapa"])
def test_adaptador_comodines_no_encajan_con_aviso_explicito(pieza):
    piezas = adaptar_resultado_banco(pieza, _resultado_tabla(), id="x1")
    assert len(piezas) == 1
    assert piezas[0]["datos"]["aviso"] is True
    assert piezas[0]["datos"]["motivo"] == "no_encaja"
    assert "no encaja" in piezas[0]["datos"]["texto"]
    assert "Mi código R" in piezas[0]["datos"]["texto"]


def test_adaptador_espera_r_sin_datos_aviso_en_su_hueco():
    resultado = _resultado_base(
        "variante_anova",
        estado="espera_r",
        espera_r=True,
        sin_contraste_r=True,
        avisos=["Sin contraste: falta R en este equipo."],
    )
    piezas = adaptar_resultado_banco(
        "variante_anova", resultado, id="e1", posicion={"x": 6, "y": 0, "ancho": 6, "alto": 4}
    )
    assert piezas[0]["datos"]["motivo"] == "espera_r"
    assert "falta R" in piezas[0]["datos"]["texto"]
    assert piezas[0]["posicion"] == {"x": 6, "y": 0, "ancho": 6, "alto": 4}


def test_adaptador_error_sin_datos_y_con_datos_sin_marca():
    sin_datos = _resultado_base(error="La columna ya no está.")
    piezas = adaptar_resultado_banco("filtrar", sin_datos, id="e2")
    assert piezas[0]["datos"]["motivo"] == "error"
    assert piezas[0]["datos"]["nivel"] == "rojo"
    con_datos = _resultado_tabla(error="Algo falló a medias.")
    piezas = adaptar_resultado_banco("filtrar", con_datos, id="e3")
    assert piezas[0]["datos"]["motivo"] == "error"


def test_adaptador_sin_contraste_r_adapta_con_aviso_dentro():
    resultado = _resultado_comparar(
        error="Sin contraste: falta R.", espera_r=True, sin_contraste_r=True
    )
    resultado["cifra"] = {"diferencia": -7, "diferencia_porcentual": -18.42}
    piezas = adaptar_resultado_banco("comparar_grupos", resultado, id="c2")
    assert [p["tipo"] for p in piezas] == ["tabla", "indicador"]
    for pieza in piezas:
        assert pieza["opciones"]["sin_contraste_r"] is True
        assert any("Sin contraste" in aviso for aviso in pieza["datos"]["avisos"])
    grafico = _resultado_grafico(espera_r=True, sin_contraste_r=True)
    piezas = adaptar_resultado_banco("serie_temporal", grafico, id="g2")
    assert piezas[0]["tipo"] == "grafico"
    assert piezas[0]["opciones"]["sin_contraste_r"] is True


@pytest.mark.parametrize(
    "pieza,resultado,motivo",
    [
        ("filtrar", None, "sin_resultado"),
        ("filtrar", "basura", "sin_resultado"),
        (
            "filtrar",
            _resultado_base(tabla={"columnas": _tabla_datos()["columnas"], "filas": []}),
            "sin_datos",
        ),
        (
            "grafico",
            _resultado_base("grafico", grafico={"tipo": "barras", "puntos": []}),
            "sin_datos",
        ),
        ("texto_huecos", _resultado_base("texto", texto="  "), "sin_datos"),
        ("filtrar", _resultado_base(tabla={"columnas": [], "filas": []}), "resultado_mal_formado"),
        (
            "filtrar",
            _resultado_base(
                tabla={
                    "columnas": _tabla_datos()["columnas"],
                    "filas": [{"grupo": "Online"}],
                }
            ),
            "resultado_mal_formado",
        ),
        (
            "mi_codigo_r",
            _resultado_base(
                tabla={
                    "columnas": _tabla_datos()["columnas"],
                    "filas": [{"grupo": "A", "media": float("nan")}],
                }
            ),
            "resultado_mal_formado",
        ),
        ("mi_codigo_r", _resultado_base(cifra={"x": 1}), "sin_datos"),
        ("comparar_grupos", _resultado_comparar(cifra={"diferencia": 99}), "resultado_mal_formado"),
        ("comparar_grupos", _resultado_comparar(cifra={}), "sin_datos"),
        (
            "mixtos",
            _resultado_base(
                tipo="mixtos", estado="no_disponible_hasta_fijar", avisos=["Paquete sin fijar."]
            ),
            "no_disponible_hasta_fijar",
        ),
        ("descriptivos", _resultado_tabla(avisos="no es lista"), "resultado_mal_formado"),
        ("descriptivos", _resultado_tabla(filas_usadas="nueve"), "resultado_mal_formado"),
    ],
)
def test_adaptador_sin_nada_presentable_aviso(pieza, resultado, motivo):
    piezas = adaptar_resultado_banco(pieza, resultado, id="h1")
    assert len(piezas) == 1
    assert piezas[0]["datos"]["aviso"] is True
    assert piezas[0]["datos"]["motivo"] == motivo


def test_adaptador_convierte_decimal_y_fecha_y_cifra_no_finita():
    resultado = _resultado_base(
        tabla={
            "columnas": [
                {"nombre": "fecha", "tipo": "fecha"},
                {"nombre": "importe", "tipo": "numero"},
            ],
            "filas": [{"fecha": date(2026, 1, 31), "importe": Decimal("12.50")}],
        },
        cifra={"media": float("nan"), "filas": 1},
    )
    piezas = adaptar_resultado_banco("elegir_tabla", resultado, id="d2")
    assert piezas[0]["datos"]["filas"] == [{"fecha": "2026-01-31", "importe": 12.5}]
    assert piezas[0]["datos"]["cifra"] == {"media": None, "filas": 1}
    assert any("no salió finita" in aviso for aviso in piezas[0]["datos"]["avisos"])


def test_adaptador_argumentos_de_programacion_lanzan():
    with pytest.raises(ValueError):
        adaptar_resultado_banco("inventada", _resultado_tabla(), id="x")
    with pytest.raises(ValueError):
        adaptar_resultado_banco("filtrar", _resultado_tabla(), id=" con espacios ")
    with pytest.raises(ValueError):
        adaptar_resultado_banco(
            "filtrar", _resultado_tabla(), id="x", posicion={"x": -1, "y": 0, "ancho": 1, "alto": 1}
        )


def test_adaptador_las_49_piezas_con_resultado_sintetico():
    por_clase = {
        "tabla": _resultado_tabla,
        "grafico": _resultado_grafico,
        "texto": lambda: _resultado_base("texto", texto="Texto con cifras: 7."),
        "comparacion": _resultado_comparar,
    }
    for entrada in MAPEO_CATALOGO_BANCO:
        piezas = adaptar_resultado_banco(
            entrada["pieza"], por_clase[entrada["clase_resultado"]](), id=f"p-{entrada['pieza']}"
        )
        if entrada["encaje"] == "no_encaja":
            assert piezas[0]["datos"]["motivo"] == "no_encaja", entrada["pieza"]
        else:
            assert tuple(p["tipo"] for p in piezas) == entrada["tipos_contrato"], entrada["pieza"]
            assert all(not p["datos"].get("aviso") for p in piezas), entrada["pieza"]


def test_adaptar_lote_banco_no_tumba_y_caza_duplicados():
    lote = adaptar_lote_banco(
        [
            {"pieza": "descriptivos", "resultado": _resultado_tabla(), "id": "a"},
            {"pieza": "comodin_mapa", "resultado": None, "id": "b"},
            {"pieza": "inventada", "resultado": None, "id": "c"},
            "basura",
            {"pieza": "descriptivos", "resultado": _resultado_tabla(), "id": "a"},
        ]
    )
    assert len(lote) == 5
    assert lote[0]["tipo"] == "tabla"
    assert lote[1]["datos"]["motivo"] == "no_encaja"
    assert lote[2]["datos"]["aviso"] is True
    assert lote[3]["datos"]["aviso"] is True
    assert lote[4]["datos"]["motivo"] == "id_duplicado"
    with pytest.raises(TypeError):
        adaptar_lote_banco({"pieza": "filtrar"})  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# Productores
# ---------------------------------------------------------------------------


def test_formatear_valor_indicador():
    assert formatear_valor_indicador(1234567.891, "moneda", "EUR") == "1.234.567,89 €"
    assert formatear_valor_indicador(12.34, "porcentaje", decimales=1) == "12,3 %"
    assert formatear_valor_indicador(-0.0, "numero") == "0,00"
    assert formatear_valor_indicador(5, "numero", decimales=0, con_signo=True) == "+5"
    assert formatear_valor_indicador(5, "moneda", "CHF") == "5,00 CHF"
    with pytest.raises(TypeError):
        formatear_valor_indicador("5")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        formatear_valor_indicador(5, "euros")
    with pytest.raises(ValueError):
        formatear_valor_indicador(float("inf"))


def test_productor_indicador_formatos_comparacion_y_semaforo():
    moneda = producir_indicador("i", "Ventas", 100, valor_anterior=80, formato="moneda")
    assert moneda["datos"]["valor_formateado"] == "100,00 €"
    porcentaje = producir_indicador("i", "Margen", 12.34, valor_anterior=10, formato="porcentaje")
    assert porcentaje["datos"]["valor_formateado"] == "12,3 %"
    sin_anterior = producir_indicador("i", "Ventas", 100, valor_anterior=0)
    assert sin_anterior["datos"]["comparacion"]["variacion_porcentual"] is None
    assert sin_anterior["datos"]["comparacion"]["variacion_formateada"] == "+100,00"
    for valor, nivel in [
        (120, "verde"),
        (100, "verde"),
        (80, "ambar"),
        (50, "ambar"),
        (49, "rojo"),
    ]:
        pieza = producir_indicador(
            "i", "Ventas", valor, valor_anterior=90, umbral_ambar=100, umbral_rojo=50
        )
        assert pieza["datos"]["semaforo"]["nivel"] == nivel
    for valor, nivel in [(5, "verde"), (10, "verde"), (20, "ambar"), (30, "ambar"), (31, "rojo")]:
        pieza = producir_indicador(
            "i",
            "Errores",
            valor,
            valor_anterior=15,
            umbral_ambar=10,
            umbral_rojo=30,
            direccion_semaforo="menor_mejor",
        )
        assert pieza["datos"]["semaforo"]["nivel"] == nivel


@pytest.mark.parametrize(
    "kwargs",
    [
        {"formato": "euros"},
        {"formato": "moneda", "moneda": "eur"},
        {"formato": "numero", "moneda": "EUR"},
        {"decimales": 9},
        {"umbral_ambar": 100},
        {"umbral_rojo": 50},
        {"umbral_ambar": 50, "umbral_rojo": 100},
        {"valor_anterior": None},
        {"ocultar_comparacion": "sí"},
    ],
)
def test_productor_indicador_errores(kwargs):
    kwargs.setdefault("valor_anterior", 90)
    with pytest.raises(ValueError):
        producir_indicador("i", "Ventas", 100, **kwargs)
    with pytest.raises(TypeError):
        producir_indicador("i", "Ventas", "100", valor_anterior=90)  # type: ignore[arg-type]


def test_productor_alerta_niveles_y_umbral():
    for nivel in ("verde", "ambar", "rojo"):
        pieza = producir_alerta("a", "Aviso", nivel, "Mensaje", detalle="Detalle")
        assert pieza["datos"]["nivel"] == nivel
    cruzada = producir_alerta(
        "a",
        "Stock",
        "ambar",
        "Stock justo",
        valor=10,
        umbral=10,
        comparador_umbral="menor_igual",
        descripcion_umbral="mínimo de seguridad",
    )
    assert cruzada["datos"]["umbral"]["descripcion"] == "mínimo de seguridad"
    with pytest.raises(ValueError):
        producir_alerta(
            "a", "Stock", "verde", "Bien", valor=3, umbral=10, comparador_umbral="menor"
        )
    with pytest.raises(ValueError):
        producir_alerta("a", "Stock", "rojo", "Mal", valor=30, umbral=10, comparador_umbral="menor")
    with pytest.raises(ValueError):
        producir_alerta("a", "Stock", "naranja", "Mal")


def test_productor_filtro_tres_tipos():
    periodo = producir_filtro(
        "f",
        "Periodo",
        "periodo",
        [{"valor": "2026-01", "etiqueta": "enero"}, {"valor": "2026-02", "etiqueta": "febrero"}],
        afectadas=["ind-1", "tab-1"],
    )
    assert periodo["datos"]["seleccion"] is None
    assert periodo["datos"]["afectadas"] == ["ind-1", "tab-1"]
    categoria = producir_filtro(
        "f",
        "Canal",
        "categoria",
        [{"valor": 1, "etiqueta": "Online"}, {"valor": "1", "etiqueta": "Tienda"}],
        seleccion=[1, "1"],
    )
    assert categoria["datos"]["seleccion"] == [1, "1"]
    rango = producir_filtro(
        "f",
        "Importe",
        "rango",
        minimo=0,
        maximo=100,
        paso=5,
        seleccion={"desde": 10, "hasta": 50},
    )
    assert rango["datos"]["limites"] == {"minimo": 0, "maximo": 100, "paso": 5}
    assert rango["datos"]["opciones"] == []


@pytest.mark.parametrize(
    "args,kwargs",
    [
        (("f", "F", "fecha"), {}),
        (("f", "F", "periodo"), {"seleccion": "2026-01"}),
        (("f", "F", "rango"), {"minimo": 0}),
        (("f", "F", "rango"), {"minimo": 100, "maximo": 0}),
        (("f", "F", "categoria", [{"valor": "a", "etiqueta": "A"}]), {"seleccion": []}),
        (("f", "F", "categoria", [{"valor": "a", "etiqueta": "A"}]), {"afectadas": ["f"]}),
        (("f", "F", "periodo", [{"valor": "a", "etiqueta": "A"}]), {"minimo": 0}),
    ],
)
def test_productor_filtro_errores(args, kwargs):
    with pytest.raises(ValueError):
        producir_filtro(*args, **kwargs)


def test_productores_posicion_y_opciones():
    pieza = producir_indicador(
        "i",
        "Ventas",
        5,
        valor_anterior=4,
        posicion={"x": 3, "y": 2, "ancho": 3, "alto": 2},
        opciones={"color": "azul"},
    )
    assert pieza["posicion"] == {"x": 3, "y": 2, "ancho": 3, "alto": 2}
    assert pieza["opciones"] == {"color": "azul"}
    assert math.isfinite(pieza["datos"]["valor"])


# ---------------------------------------------------------------------------
# Regresión QA ciega F0: los cinco defectos
# ---------------------------------------------------------------------------


def test_qa1_celda_contra_tipo_declarado_de_su_columna():
    from etlmaster.dashboard_contrato import TIPOS_COLUMNA
    from etlmaster.tipos import TIPOS

    assert TIPOS_COLUMNA == TIPOS
    tabla = _piezas_validas()["tabla"]
    casos_malos = [
        ("numero", "diez"),
        ("texto", 42),
        ("texto", True),
        ("fecha", "no-fecha"),
        ("si_no", "quizas"),
        ("entero", 1.5),
        ("numero", True),
        ("email", "juan@email"),
        ("hora", "25:99"),
        ("booleano", True),  # tipo inventado: el de la casa es si_no
        ("inventado", "x"),
    ]
    for tipo, celda in casos_malos:
        pieza = _mutar(
            tabla,
            ("datos",),
            {
                **_procedencia(),
                "columnas": [{"nombre": "c", "tipo": tipo}],
                "filas": [{"c": celda}],
            },
        )
        with pytest.raises(ValueError):
            validar_pieza(pieza)
        lote = validar_lote([pieza])
        assert lote[0]["datos"]["aviso"] is True, (tipo, celda)
    # El valor en bruto que encaja en su tipo vale tal cual, y el
    # vacío encaja siempre.
    casos_buenos = [
        ("numero", "1.250,50"),
        ("numero", 12.5),
        ("entero", 45),
        ("porcentaje", 28.5),
        ("fecha", "2026-11-12"),
        ("fecha", "12/11/2026"),
        ("si_no", True),
        ("si_no", "sí"),
        ("texto", "42"),
        ("numero", None),
        ("texto", None),
    ]
    for tipo, celda in casos_buenos:
        pieza = _mutar(
            tabla,
            ("datos",),
            {
                **_procedencia(),
                "columnas": [{"nombre": "c", "tipo": tipo}],
                "filas": [{"c": celda}],
            },
        )
        assert validar_pieza(pieza)["datos"]["filas"] == [{"c": celda}], (tipo, celda)
    # También en la tabla exacta de un gráfico.
    grafico = _mutar(
        _piezas_validas()["grafico"],
        ("datos", "tabla_exacta", "filas"),
        [{"grupo": "Online", "media": "diez"}],
    )
    with pytest.raises(ValueError):
        validar_pieza(grafico)


def test_qa1_mi_codigo_r_celda_que_no_encaja_sale_aviso():
    resultado = _resultado_base(
        tabla={
            "columnas": [{"nombre": "media", "tipo": "numero"}],
            "filas": [{"media": "diez"}],
        }
    )
    piezas = adaptar_resultado_banco("mi_codigo_r", resultado, id="r-malo")
    assert len(piezas) == 1
    assert piezas[0]["tipo"] == "texto"
    assert piezas[0]["datos"]["aviso"] is True
    resultado["tabla"]["columnas"] = [{"nombre": "media", "tipo": "inventado"}]
    resultado["tabla"]["filas"] = [{"media": 10}]
    piezas = adaptar_resultado_banco("mi_codigo_r", resultado, id="r-malo-2")
    assert piezas[0]["datos"]["aviso"] is True


def test_qa2_indicador_sin_comparacion_no_producible_ni_valido():
    with pytest.raises(TypeError):
        producir_indicador("i", "Ventas", 100)  # type: ignore[call-arg]
    with pytest.raises(ValueError):
        producir_indicador("i", "Ventas", 100, valor_anterior=None)  # type: ignore[arg-type]
    indicador = _piezas_validas()["indicador"]
    for mutada in (
        _mutar(indicador, ("datos", "comparacion"), None),
        _mutar(indicador, ("datos", "comparacion"), _BORRAR),
    ):
        with pytest.raises(ValueError):
            validar_pieza(mutada)
        assert validar_lote([mutada])[0]["datos"]["aviso"] is True
    # Ocultable en opciones, pero la comparación sigue en los datos.
    oculto = producir_indicador("i", "Ventas", 120, valor_anterior=100, ocultar_comparacion=True)
    assert oculto["opciones"]["ocultar_comparacion"] is True
    assert oculto["datos"]["comparacion"]["variacion_absoluta"] == 20
    assert validar_pieza(oculto) == oculto
    mentiroso = _mutar(oculto, ("opciones", "ocultar_comparacion"), "sí")
    with pytest.raises(ValueError):
        validar_pieza(mentiroso)


def test_qa3_variacion_porcentual_con_anterior_negativo_signo_correcto():
    # A mano: 50 frente a -100 sube 150, y 150 sobre |-100| es +150 %.
    pieza = producir_indicador("i", "Resultado", 50, valor_anterior=-100)
    comparacion = pieza["datos"]["comparacion"]
    assert comparacion["variacion_absoluta"] == 150
    assert comparacion["variacion_porcentual"] == 150
    # -50 frente a -100 sube 50: +50 %, no -50 %.
    pieza = producir_indicador("i", "Resultado", -50, valor_anterior=-100)
    assert pieza["datos"]["comparacion"]["variacion_porcentual"] == 50
    # El porcentaje con el signo al revés no valida.
    mentiroso = _mutar(pieza, ("datos", "comparacion", "variacion_porcentual"), -50)
    with pytest.raises(ValueError):
        validar_pieza(mentiroso)
    # Y en comparar_grupos: media 14 frente a -10, +24 y +240 %.
    resultado = _resultado_comparar(
        tabla={
            "columnas": [
                {"nombre": "canal", "tipo": "texto"},
                {"nombre": "media", "tipo": "numero"},
            ],
            "filas": [
                {"canal": "Online", "media": -10},
                {"canal": "Tienda", "media": 14},
            ],
        },
        cifra={"diferencia": 24},
    )
    indicador = adaptar_resultado_banco("comparar_grupos", resultado, id="c-neg")[1]
    assert indicador["datos"]["comparacion"]["variacion_absoluta"] == 24
    assert indicador["datos"]["comparacion"]["variacion_porcentual"] == 240


def test_qa4_filtro_con_afectada_inexistente_en_el_lote_sale_aviso():
    validas = _piezas_validas()
    filtro = _mutar(validas["filtro"], ("datos", "afectadas"), ["ind-1", "fantasma"])
    lote = validar_lote([validas["indicador"], filtro])
    assert lote[0] == validas["indicador"]
    aviso = lote[1]
    assert aviso["tipo"] == "texto" and aviso["datos"]["aviso"] is True
    assert aviso["datos"]["motivo"] == "afectada_inexistente"
    assert "fantasma" in aviso["datos"]["texto"]
    assert aviso["id"] == filtro["id"]
    assert aviso["titulo"] == filtro["titulo"]
    assert aviso["posicion"] == filtro["posicion"]
    # Con la afectada en el lote, el filtro se queda como está.
    lote = validar_lote([validas["indicador"], validas["filtro"]])
    assert lote[1]["tipo"] == "filtro"
    # Y un filtro solo, cuya afectada no viene, también sale aviso.
    lote = validar_lote([validas["filtro"]])
    assert lote[0]["datos"]["motivo"] == "afectada_inexistente"


def _pieza_grafico(tipo_grafico, puntos):
    return _pieza(
        "grafico",
        {
            **_procedencia(),
            "tipo_grafico": tipo_grafico,
            "columna_x": "grupo",
            "columna_y": "media",
            "columna_grupo": None,
            "puntos": puntos,
            "extras": {},
            "tabla_exacta": None,
        },
    )


def _resultado_grafico_tipo(tipo, puntos):
    return _resultado_base(
        "grafico",
        grafico={"tipo": tipo, "columna_x": "grupo", "columna_y": "media", "puntos": puntos},
    )


def test_qa5_tipo_grafico_catalogo_cerrado_bloque_4():
    from etlmaster.dashboard_contrato import TIPOS_GRAFICO

    assert TIPOS_GRAFICO == (
        "linea",
        "barras",
        "barras_apiladas",
        "anillo",
        "dispersion",
        "mapa",
        "mapa_calor",
    )
    puntos = [{"x": "A", "y": 1, "serie": None, "extras": {}}]
    for tipo in TIPOS_GRAFICO:
        pieza = _pieza_grafico(
            tipo,
            puntos
            if tipo != "anillo"
            else [
                {"x": "A", "y": 1, "serie": None, "extras": {}},
                {"x": "B", "y": 2, "serie": None, "extras": {}},
            ],
        )
        assert validar_pieza(pieza)["datos"]["tipo_grafico"] == tipo
    for tipo in ("tarta", "tarta_3d", "doble_eje", "inventado", "serie_prevision", ""):
        with pytest.raises(ValueError):
            validar_pieza(_pieza_grafico(tipo, puntos))
    # Anillo solo con dos a seis categorías y porciones no negativas.
    siete = [{"x": f"C{i}", "y": 1, "serie": None, "extras": {}} for i in range(7)]
    with pytest.raises(ValueError):
        validar_pieza(_pieza_grafico("anillo", siete))
    with pytest.raises(ValueError):
        validar_pieza(_pieza_grafico("anillo", puntos))
    with pytest.raises(ValueError):
        validar_pieza(
            _pieza_grafico(
                "anillo",
                [
                    {"x": "A", "y": -1, "serie": None, "extras": {}},
                    {"x": "B", "y": 2, "serie": None, "extras": {}},
                ],
            )
        )


def test_qa5_adaptador_grafico_fuera_de_catalogo_y_traducciones():
    # Inventado, 3D y doble eje: aviso, no gráfico pintado.
    for tipo in ("tarta_3d", "doble_eje", "inventado"):
        piezas = adaptar_resultado_banco(
            "grafico",
            _resultado_grafico_tipo(tipo, [{"x": "A", "y": 1}]),
            id=f"g-{tipo}",
        )
        assert piezas[0]["tipo"] == "texto", tipo
        assert piezas[0]["datos"]["aviso"] is True, tipo
        assert piezas[0]["datos"]["motivo"] == "no_encaja", tipo
    # Tarta de pocas porciones -> anillo; de muchas -> barras.
    tres = [{"x": c, "y": 1} for c in "ABC"]
    piezas = adaptar_resultado_banco("grafico", _resultado_grafico_tipo("tarta", tres), id="g-t3")
    assert piezas[0]["datos"]["tipo_grafico"] == "anillo"
    assert piezas[0]["datos"]["extras"]["tipo_banco"] == "tarta"
    diez = [{"x": f"C{i}", "y": 1} for i in range(10)]
    piezas = adaptar_resultado_banco("grafico", _resultado_grafico_tipo("tarta", diez), id="g-t10")
    assert piezas[0]["datos"]["tipo_grafico"] == "barras"
    piezas = adaptar_resultado_banco(
        "grafico", _resultado_grafico_tipo("rosquilla", tres), id="g-r3"
    )
    assert piezas[0]["datos"]["tipo_grafico"] == "anillo"
    # Tipos conocidos del banco -> subtipo del catálogo, declarado.
    traducciones = {
        "barras_horizontales": "barras",
        "barras_agrupadas": "barras",
        "area": "linea",
        "embudo": "barras",
        "cascada": "barras",
        "residuos": "dispersion",
        "dispersion_recta": "dispersion",
        "histograma": "barras",
        "densidad": "linea",
        "curva_roc": "linea",
        "serie_prevision": "linea",
        "caja_grupo": "barras",
        "violin": "barras",
        "mapa_calor": "mapa_calor",
        "barras_apiladas": "barras_apiladas",
    }
    for tipo_banco, tipo_contrato in traducciones.items():
        piezas = adaptar_resultado_banco(
            "grafico",
            _resultado_grafico_tipo(tipo_banco, [{"x": "A", "y": 1}, {"x": "B", "y": 2}]),
            id=f"g-{tipo_banco}",
        )
        datos = piezas[0]["datos"]
        assert datos["tipo_grafico"] == tipo_contrato, tipo_banco
        if tipo_banco != tipo_contrato:
            assert datos["extras"]["tipo_banco"] == tipo_banco
            assert any(tipo_banco in aviso for aviso in datos["avisos"])
    # Pirámide: a barras con el valor real, sin el signo de dibujo.
    piramide = _resultado_grafico_tipo(
        "piramide",
        [
            {"x": "0-10", "y": -5, "grupo": "A", "valor": 5},
            {"x": "0-10", "y": 7, "grupo": "B", "valor": 7},
        ],
    )
    piezas = adaptar_resultado_banco("grafico", piramide, id="g-piramide")
    puntos = piezas[0]["datos"]["puntos"]
    assert piezas[0]["datos"]["tipo_grafico"] == "barras"
    assert [p["y"] for p in puntos] == [5, 7]
    assert [p["serie"] for p in puntos] == ["A", "B"]
