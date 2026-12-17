"""Regresión re-QA ciega F2 iter4 (parciales 4, 8, 18 y 19) sobre 0.11.59.

El select marca su periodo caducado y una selección fuera de las
opciones conserva filtro y receta declarando que se enseña todo; la
frase del detalle caducado es veraz y la alerta lo menciona; a
1366×768 con 9 piezas no hay recortes internos (comparación en una
línea, tendencia con pocas etiquetas, top 10 con cifra encima,
detalle con filas, pestaña y procedencia enteras); y el menú Editar
en edición cabe sin scroll interno.
"""

from pathlib import Path

from etlmaster import __version__
from etlmaster.dashboard_arranque import (
    calcular_pieza_arranque,
    componer_arranque,
    etiqueta_periodo_caducado,
    refrescar_filtro_periodo,
)
from etlmaster.dashboard_paneles import validar_definicion

RAIZ = Path(__file__).resolve().parents[1]
INTERFAZ = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
DASHBOARD_JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(encoding="utf-8")


def _salida(columnas, filas, nombre="Ventas"):
    return {
        "id": "s1",
        "nombre": nombre,
        "columnas": [{"nombre": n, "tipo": t} for n, t in columnas],
        "filas": filas,
        "num_filas": len(filas),
        "completo": True,
        "estado_datos": {
            "codigo": "actual",
            "etiqueta": "Ejecutado y al día",
            "ejecutado_en": "2026-12-16T08:00:00",
        },
    }


def _ventas():
    filas = [
        {
            "fecha": f"2025-{mes:02d}-{(i % 28) + 1:02d}",
            "importe": mes * 100 + i,
            "canal": "tienda" if i < 15 else "web",
        }
        for mes in range(1, 7)
        for i in range(25)
    ]
    return _salida(
        [("fecha", "fecha"), ("importe", "numero"), ("canal", "texto")], filas
    )


def _pieza(arranque, id_):
    return next(p for p in arranque["definicion"]["piezas"] if p["id"] == id_)


def test_version_01158():
    assert __version__ == "0.11.104"
    assert 'version = "0.11.104"' in (RAIZ / "pyproject.toml").read_text(encoding="utf-8")


def test_p4_select_marca_caducado_y_opciones_vivas():
    salida = _ventas()
    arranque = componer_arranque(salida)
    filtro = arranque["definicion"]["filtros"][0]
    # Caducado realista: la opción guardada existía, los datos ya no.
    filtro["datos"]["opciones"].append({"valor": "1999-01", "etiqueta": "ene 1999"})
    filtro["datos"]["seleccion"] = "1999-01"
    refrescar_filtro_periodo(filtro, arranque["perfil"])
    elegida = next(
        o for o in filtro["datos"]["opciones"] if o["valor"] == "1999-01"
    )
    assert elegida["etiqueta"] == "ene 1999 (caducado)"
    assert filtro["datos"]["seleccion"] == "1999-01"
    assert any("ya no existe" in aviso for aviso in filtro["datos"]["avisos"])
    assert any(o["valor"] == "2025-06" for o in filtro["datos"]["opciones"])
    assert etiqueta_periodo_caducado("1998-03") == "mar 1998 (caducado)"
    # El lienzo marca el propio select, no solo las piezas.
    assert "filtro-caducado" in DASHBOARD_JS
    assert ".dashboard-filtros select.filtro-caducado" in INTERFAZ


def test_p4_seleccion_fuera_de_opciones_conserva_receta():
    definicion = validar_definicion(
        {
            "filtros": [
                {
                    "id": "arranque-periodo",
                    "tipo": "filtro",
                    "titulo": "Periodo",
                    "posicion": {"x": 0, "y": 0, "ancho": 3, "alto": 2},
                    "datos": {
                        "avisos": [],
                        "tipo_filtro": "periodo",
                        "opciones": [
                            {"valor": "ultimo", "etiqueta": "Último (frente al anterior)"},
                            {"valor": "todo", "etiqueta": "Todo (sin comparación)"},
                        ],
                        "seleccion": "1998-03",
                        "limites": None,
                        "afectadas": ["arranque-medida"],
                    },
                    "opciones": {
                        "arranque": {"rol": "filtro_periodo", "salida_id": "s1"}
                    },
                }
            ],
            "piezas": [
                {
                    "id": "arranque-medida",
                    "tipo": "indicador",
                    "titulo": "Total",
                    "posicion": {"x": 0, "y": 0, "ancho": 4, "alto": 2},
                    "datos": {},
                    "opciones": {"arranque": {"rol": "indicador_medida", "salida_id": "s1"}},
                }
            ],
        }
    )
    filtro = definicion["filtros"][0]
    # Ni degradado a aviso ni receta perdida: filtro con su selección.
    assert filtro["tipo"] == "filtro"
    assert filtro["datos"]["seleccion"] == "1998-03"
    assert filtro["opciones"]["arranque"]["rol"] == "filtro_periodo"
    assert any(
        o["etiqueta"] == "mar 1998 (caducado)" for o in filtro["datos"]["opciones"]
    )
    assert any("se enseña todo" in aviso for aviso in filtro["datos"]["avisos"])


def test_p8_detalle_caducado_frase_veraz_y_alerta_lo_menciona():
    salida = _ventas()
    arranque = componer_arranque(salida)
    detalle = calcular_pieza_arranque(
        _pieza(arranque, "arranque-detalle"), salida, arranque["perfil"], "1999-01"
    )
    assert "filas de todo el periodo" in detalle["resumen"]
    assert "filas del periodo" not in detalle["resumen"]
    alerta = calcular_pieza_arranque(
        _pieza(arranque, "arranque-alertas"), salida, arranque["perfil"], "1999-01"
    )
    assert "Periodo caducado: se enseña todo." in alerta["detalle"]


def test_p18_visual_9_piezas_sin_recortes_internos():
    # Comparación en una línea, sin «· sube» que la partía en dos.
    assert "periodo caducado: todo, sin comparación" in DASHBOARD_JS
    assert '" · " + (sube ? "sube" : "baja")' not in DASHBOARD_JS
    assert (
        ".dashboard-lienzo .indicador-comparacion{display:block;"
        "white-space:nowrap;" in INTERFAZ
    )
    # Tendencia con unas seis etiquetas y gráfico que sigue su hueco.
    assert "indicesTendencia" in DASHBOARD_JS  # seis etiquetas con la última (final3)
    assert "ResizeObserver" in DASHBOARD_JS
    assert "opcion.animation = false" in DASHBOARD_JS
    # Top 10: cifra encima de la barra (a la derecha en horizontal,
    # final3) y plot sin márgenes duplicados.
    assert 'position: esHorizontal ? "right" : "top"' in DASHBOARD_JS
    assert "containLabel: true" in DASHBOARD_JS
    # La tabla exacta de la procedencia no roba alto al gráfico.
    assert (
        ".dashboard-lienzo .pieza-dashboard:has(.pieza-grafico)"
        "{padding-bottom:.35rem}" in INTERFAZ
    )
    # Detalle con filas, pestaña y procedencia enteras.
    assert (
        ".dashboard-lienzo .pieza-dashboard:has(.resumen-detalle) "
        "table.datos{font-size:.75em}" in INTERFAZ
    )
    assert ".pestana-panel{font-size:.94rem;max-width:none}" in INTERFAZ
    assert ".dashboard-contexto .procedencia summary{white-space:nowrap}" in INTERFAZ


def test_p19_menu_editar_edicion_sin_scroll_interno():
    assert "#menu-dashboard-editar{gap:.3rem;padding:.55rem}" in INTERFAZ
    assert "#menu-dashboard-editar .boton{min-height:38px" in INTERFAZ
    # El menú se reacota si la página se desplaza con él abierto.
    assert 'window.addEventListener("scroll", alDesplazar, true)' in DASHBOARD_JS
