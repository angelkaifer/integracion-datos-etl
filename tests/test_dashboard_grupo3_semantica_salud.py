"""Grupo 3 F2: semántica y salud del Dashboard (0.11.93)."""

from etlmaster import __version__
from etlmaster.dashboard_arranque import (
    _avisos_salud,
    calcular_pieza_arranque,
    componer_arranque,
    perfilar_salida,
)


def salida(filas, columnas):
    return {
        "id": "salida-grupo3",
        "nombre": "Ventas",
        "columnas": [{"nombre": n, "tipo": t} for n, t in columnas],
        "filas": filas,
        "num_filas": len(filas),
        "completo": True,
        "estado_datos": {"codigo": "actual", "etiqueta": "al día"},
    }


def ventas_con_notas_y_extremo():
    filas = []
    for i in range(241):
        filas.append(
            {
                "fecha": f"2025-{i % 12 + 1:02d}-01",
                "importe": 100,
                "provincia": ["Sevilla", "Bilbao", "Madrid", "Valencia"][i % 4],
                "producto": f"Producto {i % 30}",
                "notas": f"Nota libre número {i} con frase" if i % 9 == 0 else None,
                "unidades": i % 7 + 1,
            }
        )
    filas[10]["importe"] = -999
    return salida(
        filas,
        [
            ("fecha", "fecha"),
            ("importe", "numero"),
            ("provincia", "texto"),
            ("producto", "texto"),
            ("notas", "texto"),
            ("unidades", "entero"),
        ],
    )


def test_notas_texto_libre_sin_alerta_roja_y_extremo_avisado_incluido():
    datos = ventas_con_notas_y_extremo()
    perfil = perfilar_salida(datos)
    columnas = {c["nombre"]: c for c in perfil["columnas"]}
    assert columnas["notas"]["rol"] == "texto"
    assert columnas["notas"]["sana"] is True
    assert columnas["importe"]["extremos"]["cuantos"] == 1
    avisos = _avisos_salud(datos, perfil, "todo")
    textos = " ".join(m + " " + d for _n, m, d in avisos)
    assert "notas" not in textos
    assert "−999" in textos or "-999" in textos
    assert "incluido tal cual" in textos.lower()


def test_negativos_normales_no_son_extremos():
    filas = [
        {"fecha": f"2025-01-{i % 28 + 1:02d}", "importe": -20 if i % 5 == 0 else 100}
        for i in range(100)
    ]
    perfil = perfilar_salida(salida(filas, [("fecha", "fecha"), ("importe", "numero")]))
    importe = next(c for c in perfil["columnas"] if c["nombre"] == "importe")
    assert importe["extremos"]["cuantos"] == 0


def test_porcentaje_imposible_y_nota_corta_repetida():
    filas = [
        {
            "pct_descuento": 150 if i == 0 else 10,
            "notas": "ok" if i % 2 else "pendiente",
            "importe": 50,
        }
        for i in range(40)
    ]
    perfil = perfilar_salida(
        salida(
            filas,
            [("pct_descuento", "porcentaje"), ("notas", "texto"), ("importe", "numero")],
        )
    )
    columnas = {c["nombre"]: c for c in perfil["columnas"]}
    assert columnas["pct_descuento"]["extremos"]["imposibles"] == 1
    assert columnas["notas"]["rol"] == "categorica"


def test_top10_titulo_veraz_y_dispersion_sin_muestra_241():
    datos = ventas_con_notas_y_extremo()
    arranque = componer_arranque(datos)
    perfil = arranque["perfil"]
    pieza_top = {
        "id": "top",
        "titulo": "Top 10 de producto y otros",
        "posicion": {"x": 0, "y": 0, "ancho": 6, "alto": 4},
        "opciones": {
            "arranque": {
                "rol": "desglose",
                "salida_id": perfil["salida_id"],
                "medida": "importe",
                "columna": "producto",
            }
        },
    }
    # Último periodo: diciembre solo trae parte de los productos.
    calculado = calcular_pieza_arranque(pieza_top, datos, perfil, "ultimo")
    assert (
        "Top 10" not in calculado["extras"]["titulo_visible"] or calculado["extras"]["top10_otros"]
    )
    assert calculado["resumen"]
    pieza_disp = {
        "id": "disp",
        "titulo": "Importe frente a unidades",
        "posicion": {"x": 0, "y": 0, "ancho": 6, "alto": 4},
        "opciones": {
            "arranque": {
                "rol": "dispersion",
                "salida_id": perfil["salida_id"],
                "medida": "importe",
                "columna": "unidades",
            }
        },
    }
    dispersion = calcular_pieza_arranque(pieza_disp, datos, perfil, "todo")
    assert len(dispersion["puntos"]) == 241
    assert "primeras 200" not in dispersion["resumen"]


def test_catalogo_manual_todos_los_subtipos_recalculan():
    datos = ventas_con_notas_y_extremo()
    perfil = perfilar_salida(datos)
    casos = {
        "linea": {},
        "barras": {"columna": "provincia"},
        "anillo": {"columna": "provincia"},
        "barras_apiladas": {"columna": "provincia", "columna2": "producto"},
        "dispersion": {"columna": "unidades"},
        "mapa": {"columna": "provincia"},
        "mapa_calor": {"columna": "provincia", "columna2": "producto"},
    }
    esperado = {
        "linea": "linea",
        "barras": "barras",
        "anillo": "anillo",
        "barras_apiladas": "barras_apiladas",
        "dispersion": "dispersion",
        "mapa": "mapa",
        "mapa_calor": "mapa_calor",
    }
    for subtipo, extra in casos.items():
        pieza = {
            "id": f"manual-{subtipo}",
            "titulo": subtipo,
            "posicion": {"x": 0, "y": 0, "ancho": 6, "alto": 4},
            "opciones": {
                "arranque": {
                    "rol": "grafico_manual",
                    "subtipo": subtipo,
                    "salida_id": perfil["salida_id"],
                    "medida": "importe",
                    **extra,
                }
            },
        }
        calculado = calcular_pieza_arranque(pieza, datos, perfil, "todo")
        assert calculado["tipo_grafico"] == esperado[subtipo], subtipo
        assert calculado["puntos"], subtipo


def test_una_sola_categoria_explicada_por_filtro():
    datos = ventas_con_notas_y_extremo()
    perfil = perfilar_salida(datos)
    pieza = {
        "id": "geo",
        "titulo": "Dónde pasa: mapa de provincia",
        "posicion": {"x": 0, "y": 0, "ancho": 6, "alto": 4},
        "opciones": {
            "arranque": {
                "rol": "geo",
                "salida_id": perfil["salida_id"],
                "medida": "importe",
                "columna": "provincia",
            }
        },
    }
    calculado = calcular_pieza_arranque(
        pieza,
        datos,
        perfil,
        "todo",
        filtros_extra=[{"columna": "provincia", "valores": ["Sevilla"]}],
    )
    assert "Solo queda «Sevilla» con el filtro puesto" in calculado["resumen"]


def test_version_01171():
    assert __version__ == "0.11.102"


def test_mapa_geo_niveles_codigos_ine_y_no_reconocidos():
    from etlmaster.dashboard_geo import emparejar_geo, indice_geo

    indice = indice_geo()
    assert len(indice["comunidades"]) == 19
    assert len(indice["provincias"]) == 52
    assert len(indice["municipios"]) == 8132
    provincias = emparejar_geo(
        "provincia", [("Sevilla", 100), ("Bilbao", 50), ("41", 10), ("Narnia", 5)]
    )
    assert provincias["nivel_datos"] == "provincia"
    sevilla = next(t for t in provincias["territorios"] if t["codigo"] == "41")
    assert sevilla["valor"] == 110
    assert sevilla["comunidad_nombre"] == "Andalucía"
    assert provincias["no_reconocidos"][0]["nombre"] == "Narnia"
    municipios = emparejar_geo("ciudad", [("Dos Hermanas", 7), ("Sevilla", 3)])
    assert municipios["nivel_datos"] == "municipio"
    assert {t["provincia_codigo"] for t in municipios["territorios"]} == {"41"}
    comunidades = emparejar_geo("comunidad", [("País Vasco", 5), ("Euskadi", 2)])
    assert comunidades["territorios"][0]["valor"] == 7
    assert "CC-BY 4.0 ign.es" in provincias["fuente"]


def test_cruce_territorio_agregado_valido_y_afectadas_dinamicas():
    from pathlib import Path

    from etlmaster.dashboard_paneles import validar_definicion

    definicion = {
        "version": 1,
        "piezas": [],
        "filtros": [],
        "arranque": {
            "salida_id": "x",
            "interaccion": {
                "cruce": {
                    "columna": "provincia",
                    "valor": "Sevilla",
                    "valores": ["Sevilla", "Málaga"],
                    "etiqueta": "Andalucía",
                    "pieza_id": "mapa",
                }
            },
        },
    }
    validada = validar_definicion(definicion)
    cruce = validada["arranque"]["interaccion"]["cruce"]
    assert cruce["valores"] == ["Sevilla", "Málaga"]
    assert cruce["etiqueta"] == "Andalucía"
    js = Path("src/etlmaster/activos/dashboard.js").read_text(encoding="utf-8")
    assert "function afectadasFiltro" in js
    assert "layoutSize" in js
