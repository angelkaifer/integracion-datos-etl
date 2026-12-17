"""Corrección QA ciega F2 0.11.66 (30 = 12 + 15 + 3, 18 defectos).

Cada test nombra el defecto que regresa. La QA ciega posterior es
quien cierra; aquí solo se fija el comportamiento corregido.
"""

from pathlib import Path

from etlmaster import __version__
from etlmaster.dashboard_arranque import (
    calcular_pieza_arranque,
    componer_arranque,
    perfilar_salida,
)

RAIZ = Path(__file__).resolve().parents[1]
INTERFAZ = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(encoding="utf-8")


def _salida(columnas, filas):
    return {
        "id": "s1",
        "nombre": "Resultado final",
        "columnas": [{"nombre": n, "tipo": t} for n, t in columnas],
        "filas": filas,
        "num_filas": len(filas),
        "completo": True,
        "estado_datos": {"codigo": "actual", "etiqueta": "Al día"},
    }


def _pieza(arranque, rol):
    return next(
        p for p in arranque["definicion"]["piezas"] if p["opciones"]["arranque"]["rol"] == rol
    )


def _datos(arranque, salida, rol, seleccion="ultimo"):
    return calcular_pieza_arranque(_pieza(arranque, rol), salida, arranque["perfil"], seleccion)


def test_version_01167():
    assert __version__ == "0.11.117"


def test_f2_2_y_18_texto_con_sitio_reservado():
    # Procedencia y «Ver filas» ya no se montan sobre el texto.
    assert ".dashboard-lienzo .pieza-dashboard .nota-mapa{" in INTERFAZ
    assert "padding-right:9.5rem;white-space:nowrap" in INTERFAZ
    assert ".dashboard-lienzo .pieza-dashboard .pieza-alerta strong" in INTERFAZ
    assert "max-width:calc(100% - 9.8rem)" in INTERFAZ
    assert "text-overflow:ellipsis" in INTERFAZ


def test_f2_3_dos_meses_grano_mes_y_eje_completo():
    filas = [
        {"fecha": f"2026-{mes:02d}-15", "categoria": f"C{i}", "importe": 10}
        for mes in (1, 2)
        for i in range(9)
    ]
    salida = _salida(
        [("fecha", "fecha"), ("categoria", "texto"), ("importe", "numero")],
        filas,
    )
    perfil = perfilar_salida(salida)
    assert perfil["rango_tiempo"]["granularidad"] == "mes"
    assert perfil["rango_tiempo"]["granularidad_comparacion"] == "mes"
    assert "categorias.length <= 12" in JS


def test_f2_4_desglose_una_linea_por_nombre():
    assert ".dashboard-lienzo .desglose-nombre{white-space:nowrap" in INTERFAZ
    assert "min-height:26px" in INTERFAZ
    assert 'title="' in JS  # nombre completo accesible


def test_f2_5_otros_al_final_aunque_mande():
    filas = [{"fecha": "2026-01-15", "categoria": f"C{i:02d}", "importe": 100} for i in range(25)]
    salida = _salida(
        [("fecha", "fecha"), ("categoria", "texto"), ("importe", "numero")],
        filas,
    )
    arranque = componer_arranque(salida)
    datos = _datos(arranque, salida, "desglose")
    assert datos["puntos"][-1]["x"] == "Otros"


def test_f2_6_total_de_lo_filtrado_no_de_la_pantalla():
    filas = [{"fecha": "2026-01-15", "categoria": "A", "importe": 10} for _ in range(30)]
    salida = _salida(
        [("fecha", "fecha"), ("categoria", "texto"), ("importe", "numero")],
        filas,
    )
    arranque = componer_arranque(salida)
    datos = _datos(arranque, salida, "detalle")
    totales = datos["extras"]["totales_filtrado"]
    assert totales == {"filas": 30, "sumas": {"importe": 300.0}, "completo": True}
    assert "totales_filtrado" in JS
    assert "filasCoincidentes" in JS


def test_f2_7_caida_90_alerta_y_ambar_con_tilde():
    filas = []
    for mes, total in ((1, 10000), (2, 1000)):
        for i in range(25):
            filas.append(
                {
                    "fecha": f"2026-{mes:02d}-15",
                    "categoria": f"C{i}",
                    "importe": total / 25,
                    "devuelto": "si" if i < 20 else "no",
                }
            )
    salida = _salida(
        [
            ("fecha", "fecha"),
            ("categoria", "texto"),
            ("importe", "numero"),
            ("devuelto", "si_no"),
        ],
        filas,
    )
    arranque = componer_arranque(salida)
    alerta = _datos(arranque, salida, "alertas")
    assert alerta["nivel"] == "rojo"
    assert "Caída fuerte" in alerta["mensaje"]
    assert "en ambar" not in arranque["contexto"]["alerta"]["mensaje"]
    # Ámbar con tilde en el aviso booleano intermedio.
    filas2 = [
        {
            "fecha": f"2026-{mes:02d}-15",
            "importe": 10,
            "devuelto": "si" if i < 7 else "no",
        }
        for mes in (1, 2)
        for i in range(20)
    ]
    salida2 = _salida(
        [("fecha", "fecha"), ("importe", "numero"), ("devuelto", "si_no")],
        filas2,
    )
    mensaje = componer_arranque(salida2)["contexto"]["alerta"]["mensaje"]
    assert "en ámbar" in mensaje


def test_f2_8_propuestas_nota_porcentaje_y_anio():
    filas = [
        {
            "fecha": f"2026-{mes:02d}-15",
            "ciudad": ciudad,
            "importe": 100,
            "nota": "7.5",
            "pct_descuento": "0.25",
            "anio": 2020 + mes,
        }
        for mes in range(1, 4)
        for ciudad in ("Sevilla", "Cadiz")
    ]
    salida = _salida(
        [
            ("fecha", "fecha"),
            ("ciudad", "texto"),
            ("importe", "numero"),
            ("nota", "numero"),
            ("pct_descuento", "numero"),
            ("anio", "entero"),
        ],
        filas,
    )
    arranque = componer_arranque(salida)
    titulos = [p["titulo"] for p in arranque["propuestas"]]
    assert any("descuento" in t for t in titulos), titulos
    assert any("Año" in t for t in titulos), titulos


def test_f2_9_guia_junto_a_la_pieza_sin_empujar():
    # Guía C (grupo 4/5): flotante fija al lado con más sitio de la
    # pieza destacada, acotada a la pantalla, sin empujar el lienzo.
    assert 'zona.style.position = "fixed"' in JS
    # D7 QA ciega 0.11.105: rejilla fina de candidatos.
    assert "Rejilla fina de candidatos" in JS
    assert "acotarY(rect.bottom - alto)" in JS


def test_f2_11_ciudad_es_mapa_no_anillo():
    filas = [
        {"fecha": f"2026-{mes:02d}-15", "ciudad": ciudad, "importe": 100}
        for mes in range(1, 4)
        for ciudad in ("Sevilla", "Cadiz", "Malaga", "Granada")
    ]
    salida = _salida(
        [("fecha", "fecha"), ("ciudad", "texto"), ("importe", "numero")],
        filas,
    )
    arranque = componer_arranque(salida)
    geo = _pieza(arranque, "geo")
    assert "Mapa por comunidades" in geo["titulo"]
    datos = _datos(arranque, salida, "geo")
    assert datos["tipo_grafico"] == "mapa"


def test_f2_12_detalle_formato_espanol():
    filas = [
        {
            "fecha": "2026-01-15",
            "importe": 100,
            "nota": "7.5",
            "pct_descuento": "0.25",
            "anio": 2026,
        }
    ]
    salida = _salida(
        [
            ("fecha", "fecha"),
            ("importe", "numero"),
            ("nota", "numero"),
            ("pct_descuento", "numero"),
            ("anio", "entero"),
        ],
        filas,
    )
    arranque = componer_arranque(salida)
    datos = _datos(arranque, salida, "detalle")
    fila = datos["filas"][0]
    assert fila["nota"] == 7.5
    assert fila["pct_descuento"] == 0.25
    assert "tablaHtmlDetalle" in JS
    assert 'useGrouping: "always"' in JS


def test_f2_13_hueco_no_salta_al_anterior_con_datos():
    filas = [
        {"fecha": f"2026-{mes:02d}-15", "importe": importe}
        for mes, importe in ((1, 100), (3, 300), (5, 500), (7, 700))
    ]
    salida = _salida([("fecha", "fecha"), ("importe", "numero")], filas)
    arranque = componer_arranque(salida)
    datos = _datos(arranque, salida, "indicador_medida")
    comparacion = datos["comparacion"]
    assert comparacion["valor_anterior"] is None
    assert "jun 2026" in comparacion["etiqueta"]
    assert "no tiene filas" in comparacion["etiqueta"]
    # Foto mensual cerrada: no «periodo incompleto».
    assert arranque["perfil"]["rango_tiempo"]["foto_periodica"] is True
    assert "incompleto" not in (datos.get("resumen") or "")


def test_f2_15_rango_constante_presente_y_explicado():
    filas = [{"fecha": f"2026-{mes:02d}-15", "importe": 10} for mes in range(1, 4)]
    salida = _salida([("fecha", "fecha"), ("importe", "numero")], filas)
    arranque = componer_arranque(salida)
    rangos = [f for f in arranque["definicion"]["filtros"] if f["datos"]["tipo_filtro"] == "rango"]
    assert rangos and rangos[0]["datos"]["constante"] is True
    assert "sin rango que filtrar" in JS


def test_f2_20_tab_no_pierde_el_foco():
    assert "function capturarFoco" in JS
    assert "function restaurarFoco" in JS
    assert JS.count("restaurarFoco(") >= 3


def test_f2_21_pantalla_completa_portal_limpia():
    assert "huecoVistaAmpliada" in JS
    assert "document.body.appendChild(tarjeta)" in JS
    # Grupo 5: la procedencia ya no es un details en la tarjeta;
    # al ampliar se cierra el flotante y su texto vive en detalle.
    assert "details.procedencia" not in JS
    assert "cerrarProcedencia();" in JS
    assert ".pieza-dashboard.vista-ampliada{position:fixed;inset:1rem" in INTERFAZ


def test_f2_22_memoria_periodo_y_objetivo():
    assert 'programarGuardado("Recordar periodo, filtros y objetivo")' in JS


def test_extra_guia_sin_autosave_encubierto():
    assert 'programarGuardado("Primera visita guiada", true)' in JS
    assert "entrada.silencioso" in JS


def test_t7_r_listo_no_se_degrada_por_error_de_fondo():
    assert "yaListo" in INTERFAZ
    assert "comprobacionREnCurso" in INTERFAZ
