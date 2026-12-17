"""QA entera F2 0.11.101: defectos válidos corregidos en 0.11.102.

Comparación de periodo incompleto equivalente (no falsa caída),
granularidad horaria, salud (huecos/duplicados/negativos/propuesta
de máximo), dimensión que más explica, guía con Enter, recortes
1366, velocidad 100k y títulos de propuestas. Decisiones de Angel
intactas: guía C opaca sin «Saltar», desplegables opacos, memoria
de filtros anunciada y objetivos ≥24 px. Parcial no es corregido:
estos tests fijan la corrección de Desarrollo; el cierre lo decide
la QA ciega entera.
"""

from pathlib import Path

from etlmaster.dashboard_arranque import (
    _avisos_salud,
    calcular_pieza_arranque,
    componer_arranque,
    perfilar_salida,
)

RAIZ = Path(__file__).resolve().parents[1]
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(encoding="utf-8")
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
CAPA = HTML.split("QA entera F2 0.11.101: títulos de propuestas enteros")[1]


def _salida(columnas, filas):
    return {
        "id": 1,
        "nombre": "Resultado",
        "columnas": [{"nombre": n, "tipo": t} for n, t in columnas],
        "filas": filas,
        "num_filas": len(filas),
        "completo": True,
    }


def _indicador(salida):
    arranque = componer_arranque(salida)
    perfil = perfilar_salida(salida)
    pieza = next(
        p for p in arranque["definicion"]["piezas"] if p["id"] == "arranque-medida"
    )
    return arranque, calcular_pieza_arranque(pieza, salida, perfil, "ultimo")


def test_mes_incompleto_compara_tramo_equivalente_no_falsa_caida():
    # Noviembre completo y diciembre 1-16, mismo importe diario:
    # contra el mes completo sería -46 %; equivalente, 0 %.
    filas = [
        {"fecha": f"2026-11-{d:02d}", "categoria": "A", "importe": 100}
        for d in range(1, 31)
    ] + [
        {"fecha": f"2026-12-{d:02d}", "categoria": "A", "importe": 100}
        for d in range(1, 17)
    ]
    # Rango largo para comparar por meses (como ventas QA).
    filas = [
        {"fecha": f"2026-{m:02d}-15", "categoria": "A", "importe": 100}
        for m in range(6, 11)
    ] + filas
    salida = _salida(
        [("fecha", "fecha"), ("categoria", "texto"), ("importe", "numero")], filas
    )
    arranque, datos = _indicador(salida)
    assert datos["valor"] == 1600
    assert datos["comparacion"]["valor_anterior"] == 1600
    assert datos["comparacion"]["variacion_porcentual"] == 0
    assert "equivalente" in datos["comparacion"]["etiqueta"]
    assert "Caída" not in arranque["contexto"]["alerta"]["mensaje"]


def test_semana_incompleta_lunes_contra_lunes():
    filas = [
        {"fecha": f"2026-12-{d:02d}", "categoria": "Deporte", "importe": 100}
        for d in range(1, 15)
    ]
    salida = _salida(
        [("fecha", "fecha"), ("categoria", "texto"), ("importe", "numero")], filas
    )
    arranque, datos = _indicador(salida)
    assert datos["valor"] == 100
    assert datos["comparacion"]["valor_anterior"] == 100
    assert datos["comparacion"]["variacion_porcentual"] == 0
    assert arranque["contexto"]["alerta"]["nivel"] == "verde"


def test_anterior_recortado_por_inicio_sin_comparacion_inventada():
    # Datos desde el 10/12 por horas: la semana anterior empieza
    # antes que los datos; no se inventa el tramo que falta.
    filas = []
    for dia in range(10, 20):
        for hora in range(24):
            filas.append(
                {
                    "momento": f"2026-12-{dia} {hora:02d}:00",
                    "categoria": "A",
                    "importe": 10,
                }
            )
    salida = _salida(
        [("momento", "fecha_hora"), ("categoria", "texto"), ("importe", "numero")],
        filas,
    )
    perfil = perfilar_salida(salida)
    # Con ritmo horario se compara día contra día equivalente.
    assert perfil["rango_tiempo"]["granularidad_comparacion"] == "dia"
    _arranque, datos = _indicador(salida)
    assert datos["comparacion"]["variacion_porcentual"] == 0


def test_horas_tendencia_por_hora():
    filas = []
    for dia in range(10, 20):
        for hora in range(24):
            for _ in range(3):
                filas.append(
                    {
                        "momento": f"2026-12-{dia} {hora:02d}:00",
                        "categoria": "A" if hora % 2 else "B",
                        "importe": 10 + hora,
                    }
                )
    salida = _salida(
        [("momento", "fecha_hora"), ("categoria", "texto"), ("importe", "numero")],
        filas,
    )
    perfil = perfilar_salida(salida)
    assert perfil["rango_tiempo"]["granularidad"] == "hora"
    assert perfil["rango_tiempo"]["puntos_tendencia"] == 240
    arranque = componer_arranque(salida)
    pieza = next(
        p for p in arranque["definicion"]["piezas"] if p["id"] == "arranque-tendencia"
    )
    datos = calcular_pieza_arranque(pieza, salida, perfil, "ultimo")
    assert len(datos["puntos"]) == 240
    assert datos["puntos"][0]["x"] == "10/12 00:00"


def test_dimension_que_mas_explica_no_canal_parecido():
    filas = []
    for i in range(1080):
        categoria = ["Hogar", "Juguetes", "Libros", "Deporte"][i % 4]
        base = {"Hogar": 190, "Juguetes": 70, "Libros": 35, "Deporte": 120}[categoria]
        filas.append(
            {
                "fecha": "2026-01-15",
                "canal": ["Web", "Tienda", "Telefono"][(i // 4) % 3],
                "categoria": categoria,
                "ciudad": ["Sevilla", "Madrid", "Granada", "Bilbao", "Zaragoza"][
                    (i // 12) % 5
                ],
                "importe": base + (i % 7),
            }
        )
    salida = _salida(
        [
            ("fecha", "fecha"),
            ("canal", "texto"),
            ("categoria", "texto"),
            ("ciudad", "texto"),
            ("importe", "numero"),
        ],
        filas,
    )
    perfil = perfilar_salida(salida)
    assert perfil["dimension_explica"] == "categoria"


def test_salud_huecos_duplicados_negativos_y_sin_maximo():
    filas = []
    for i in range(100):
        filas.append(
            {
                "fecha": f"2026-{(i % 6) + 1:02d}-15",
                "categoria": None if i % 4 == 0 else "A",
                "importe": None if i % 5 == 0 else (-50 if i % 10 == 3 else 100 + i),
                "codigo_roto": None if i % 5 else "x",
            }
        )
    filas += [dict(filas[i]) for i in range(20)]
    salida = _salida(
        [
            ("fecha", "fecha"),
            ("categoria", "texto"),
            ("importe", "numero"),
            ("codigo_roto", "texto"),
        ],
        filas,
    )
    perfil = perfilar_salida(salida)
    mensajes = [m for _n, m, _d in _avisos_salud(salida, perfil)]
    assert any("categoría" in m and "25 %" in m for m in mensajes)
    assert any("importe" in m and "hueco" in m for m in mensajes)
    assert any("negativos" in m for m in mensajes)
    assert any("repetidas exactas" in m for m in mensajes)
    arranque = componer_arranque(salida)
    assert not any(
        p["titulo"].startswith("¿Mayor") for p in arranque["propuestas"]
    )


def test_guia_enter_y_decisiones_angel_intactas():
    assert "conTeclado" in JS
    assert 'evento.key === "Enter" || evento.key === " "' in JS
    assert "[data-guia-siguiente]" in JS
    # Sin «Saltar» y guía opaca: no se reintroduce el salto.
    assert "data-guia-saltar" not in JS
    assert ".dashboard-guia{position:fixed;z-index:90" in HTML
    assert "background:var(--superficie)" in HTML
    # Memoria de filtros anunciada, tal cual.
    assert "De la vez anterior (guardado automático): " in JS


def test_titulos_propuestas_y_recortes_1366():
    # El desplegable abierto va sobre la guía; títulos envolviendo.
    assert ".desplegable-flotante{z-index:92}" in CAPA
    assert ".propuesta-arranque strong{white-space:normal" in CAPA
    # «Ver filas detrás» en flujo, nunca absoluto sobre la nota.
    assert "float:right" in CAPA
    assert "position:static!important" in CAPA
    assert "min-height:24px" in CAPA
    assert "frente al tramo equivalente anterior" in JS


def test_velocidad_vias_rapidas_sin_cambiar_cifras():
    from etlmaster.dashboard_arranque import _booleano, _numero

    assert _numero("1234.56", "numero") == 1234.56
    assert _numero("1234,56", "numero") == 1234.56
    assert _numero("-42", "entero") == -42
    assert _numero("1.234,56", "numero") == 1234.56
    assert _booleano("sí") is True
    assert _booleano("no") is False
    # Listar salidas no carga 100k filas para metadatos.
    aplicacion = (RAIZ / "src/etlmaster/aplicacion.py").read_text(encoding="utf-8")
    assert "Sin cargar las filas (QA entera 0.11.101, 100k)" in aplicacion


def test_version_0_11_102():
    assert 'version = "0.11.119"' in (RAIZ / "pyproject.toml").read_text(
        encoding="utf-8"
    )
    assert '__version__ = "0.11.119"' in (
        RAIZ / "src/etlmaster/__init__.py"
    ).read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.119" in HTML
