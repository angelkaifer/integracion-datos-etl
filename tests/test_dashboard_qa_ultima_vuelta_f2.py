"""Regresión QA ciega última vuelta F2 (30 = 8 + 19 + 3).

Defectos D1-D12 de ``qa-ciega-ultima-vuelta.md`` sobre 0.11.66.
Cada test mide la cifra o el texto que ve la persona, no solo que
el código existe. Parcial no es corregido: cierra la QA ciega.
"""

from pathlib import Path

from etlmaster.dashboard_arranque import (
    calcular_pieza_arranque,
    componer_arranque,
    detalle_registros,
    perfilar_salida,
)

RAIZ = Path(__file__).resolve().parents[1]
INTERFAZ = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(encoding="utf-8")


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
            "ejecutado_en": "2026-12-16T12:00:00+00:00",
        },
    }


def _pieza(arranque, pieza_id):
    return next(p for p in arranque["definicion"]["piezas"] if p["id"] == pieza_id)


def _datos(arranque, salida, pieza_id, seleccion="ultimo"):
    return calcular_pieza_arranque(
        _pieza(arranque, pieza_id), salida, arranque["perfil"], seleccion
    )


def _ventas_base():
    filas = []
    for mes, importe in ((1, 5000), (2, 500)):
        for i in range(10):
            filas.append(
                {
                    "fecha": f"2026-{mes:02d}-15",
                    "importe_eur": importe // 10,
                    "tienda": f"Tienda {i % 3}",
                    "pagado": i < (9 if mes == 1 else 2),
                }
            )
    return _salida(
        [
            ("fecha", "fecha"),
            ("importe_eur", "numero"),
            ("tienda", "texto"),
            ("pagado", "si_no"),
        ],
        filas,
    )


def test_d4_caida_90_y_pagado_rojo_alertas_coherentes():
    salida = _ventas_base()
    arranque = componer_arranque(salida)
    # A mano: febrero 500 frente a enero 5.000 = -90 %; pagado 2/10.
    datos = _datos(arranque, salida, "arranque-medida")
    assert datos["valor"] == 500
    assert datos["comparacion"]["variacion_porcentual"] == -90
    assert datos["valor_formateado"].endswith("€")
    alertas = _datos(arranque, salida, "arranque-alertas")
    assert alertas["nivel"] == "rojo"
    assert "Sin alertas" not in alertas["mensaje"]
    # Pocas filas (20): el panel nace en «Todo» (grupo 2, F2-17) y
    # la cabecera habla de ese universo: pagado 11/20 = ámbar. La
    # caída del último periodo sigue en la pieza al elegir «Último».
    assert arranque["contexto"]["alerta"]["nivel"] == "ambar"
    assert "Sin alertas" not in arranque["contexto"]["alerta"]["mensaje"]


def test_d8_devuelto_alto_no_es_verde():
    filas = [
        {
            "fecha": "2026-02-15" if i >= 10 else "2026-01-15",
            "importe": 100,
            "devuelto": i >= 10 and i < 19,
        }
        for i in range(20)
    ]
    salida = _salida(
        [("fecha", "fecha"), ("importe", "numero"), ("devuelto", "si_no")],
        filas,
    )
    arranque = componer_arranque(salida)
    tercero = _datos(arranque, salida, "arranque-proporcion")
    assert tercero["valor"] == 90
    assert tercero["semaforo"]["nivel"] == "rojo"
    assert tercero["semaforo"]["direccion"] == "menor_mejor"
    alertas = _datos(arranque, salida, "arranque-alertas")
    assert alertas["nivel"] == "rojo"
    assert "devuelto" in alertas["mensaje"]


def test_d5_nota_pct_y_anio_no_se_suman():
    filas = [
        {
            "fecha": "2026-02-15" if i >= 4 else "2026-01-15",
            "nota": 4,
            "pct_descuento": 0.15,
            "descuento_pct": 20,
            "anio_fabricacion": 2020 + (i % 3),
            "tienda": "Norte" if i % 2 else "Sur",
        }
        for i in range(8)
    ]
    salida = _salida(
        [
            ("fecha", "fecha"),
            ("nota", "numero"),
            ("pct_descuento", "numero"),
            ("descuento_pct", "numero"),
            ("anio_fabricacion", "entero"),
            ("tienda", "texto"),
        ],
        filas,
    )
    perfil = perfilar_salida(salida)
    columnas = {c["nombre"]: c for c in perfil["columnas"]}
    assert columnas["nota"]["agregacion"] == "media"
    assert columnas["pct_descuento"]["agregacion"] == "porcentaje"
    assert columnas["pct_descuento"]["escala_porcentaje"] == 100
    assert columnas["anio_fabricacion"]["agregacion"] == "anio"
    assert perfil["medida_principal"] is None
    arranque = componer_arranque(salida)
    principal = _pieza(arranque, "arranque-medida")
    assert principal["titulo"] == "¿Media de nota?"
    datos = _datos(arranque, salida, "arranque-medida")
    assert datos["valor"] == 4  # media, no suma de 4 notas
    titulos = [p["titulo"] for p in arranque["propuestas"]]
    assert not any("pct_descuento" in t or "anio_fabricacion" in t for t in titulos)
    assert not any("dispers" in t.lower() for t in titulos)


def test_d5_solo_pct_media_en_porcentaje():
    filas = [
        {"fecha": "2026-01-15", "pct_descuento": 0.10, "tienda": "Norte"},
        {"fecha": "2026-01-15", "pct_descuento": 0.20, "tienda": "Sur"},
        {"fecha": "2026-02-15", "pct_descuento": 0.30, "tienda": "Norte"},
        {"fecha": "2026-02-15", "pct_descuento": 0.10, "tienda": "Sur"},
    ]
    salida = _salida(
        [("fecha", "fecha"), ("pct_descuento", "numero"), ("tienda", "texto")],
        filas,
    )
    arranque = componer_arranque(salida)
    assert _pieza(arranque, "arranque-medida")["titulo"] == "¿Media de % de descuento?"
    datos = _datos(arranque, salida, "arranque-medida")
    assert datos["valor"] == 20
    assert datos["valor_formateado"] == "20,0 %"


def test_d6_ultimo_periodo_parcial_avisa_y_no_es_caida():
    filas = [{"fecha": f"2026-{mes:02d}-28", "importe": 280} for mes in (1, 2, 3)] + [
        {"fecha": "2026-04-01", "importe": 10}
    ]
    salida = _salida([("fecha", "fecha"), ("importe", "numero")], filas)
    arranque = componer_arranque(salida)
    datos = _datos(arranque, salida, "arranque-medida")
    assert any("incompleto" in a for a in datos["avisos"])
    alertas = _datos(arranque, salida, "arranque-alertas")
    assert alertas["nivel"] == "ambar"
    assert "incompleto" in alertas["mensaje"]


def test_d7_tendencia_60_meses_sin_recorte_silencioso():
    filas = [
        {
            "fecha": f"{2022 + i // 12}-{(i % 12) + 1:02d}-15",
            "importe": 100 + i,
        }
        for i in range(60)
    ]
    salida = _salida([("fecha", "fecha"), ("importe", "numero")], filas)
    arranque = componer_arranque(salida)
    datos = _datos(arranque, salida, "arranque-tendencia", seleccion=None)
    assert len(datos["puntos"]) == 60
    assert datos["extras"]["puntos"] == 60
    assert "Sem." not in datos["resumen"]


def test_f2_11_fecha_con_40_por_ciento_huecos_avisa():
    filas = []
    for i in range(100):
        filas.append(
            {
                "fecha": None if i < 40 else f"2026-{(i % 12) + 1:02d}-15",
                "importe": 10,
                "tienda": "Norte" if i % 2 else "Sur",
            }
        )
    salida = _salida([("fecha", "fecha"), ("importe", "numero"), ("tienda", "texto")], filas)
    arranque = componer_arranque(salida)
    alertas = _datos(arranque, salida, "arranque-alertas")
    assert alertas["nivel"] in ("ambar", "rojo")
    assert "fecha" in (alertas["mensaje"] + alertas["detalle"]).lower()


def test_d9_total_visible_solo_medidas_sumables():
    # La semántica viaja al detalle para que el total visible no
    # sume identificador, nota ni % (D9).
    filas = [
        {
            "fecha": "2026-01-15",
            "id_venta": 900000 + i,
            "importe_eur": 100,
            "nota": 5,
            "pct_descuento": 0.1,
        }
        for i in range(4)
    ]
    salida = _salida(
        [
            ("fecha", "fecha"),
            ("id_venta", "entero"),
            ("importe_eur", "numero"),
            ("nota", "numero"),
            ("pct_descuento", "numero"),
        ],
        filas,
    )
    arranque = componer_arranque(salida)
    detalle = _datos(arranque, salida, "arranque-detalle")
    semantica = detalle["extras"]["columnas_semantica"]
    assert semantica["importe_eur"]["agregacion"] == "suma"
    assert semantica["importe_eur"]["es_dinero"] is True
    assert semantica["nota"]["agregacion"] == "media"
    assert semantica["pct_descuento"]["agregacion"] == "porcentaje"
    assert semantica["id_venta"]["agregacion"] == "ninguna"
    assert 's.agregacion !== "suma"' in JS
    assert "Total de lo visible" in JS


def test_f2_9_sin_propuesta_geo_duplicada_ni_dispersion_inutil():
    filas = []
    for i in range(60):
        filas.append(
            {
                "fecha": f"2026-{(i % 6) + 1:02d}-15",
                "importe": 100 + i,
                "nota": 3 + (i % 3),
                "provincia": ["Sevilla", "Cádiz", "Huelva"][i % 3],
                "canal": "Online" if i % 2 else "Tienda",
            }
        )
    salida = _salida(
        [
            ("fecha", "fecha"),
            ("importe", "numero"),
            ("nota", "numero"),
            ("provincia", "texto"),
            ("canal", "texto"),
        ],
        filas,
    )
    arranque = componer_arranque(salida)
    claves = [p["clave"] for p in arranque["propuestas"]]
    # Provincia ya es el desglose: no se propone otra vez como mapa.
    assert "geo-provincia" not in claves
    # Dispersión importe↔nota no se propone: la nota no se suma.
    assert not any(c.startswith("dispersion") for c in claves)


def test_d1_desglose_9_y_20_categorias_lista_legible():
    for cuantas in (9, 20):
        filas = [
            {
                "fecha": f"2026-{(j % 6) + 1:02d}-15",
                "importe": 100 * (i + 1),
                "tienda": f"Tienda número {i} con nombre comercial muy largo",
            }
            for i in range(cuantas)
            for j in range(12)
        ]
        salida = _salida(
            [("fecha", "fecha"), ("importe", "numero"), ("tienda", "texto")],
            filas,
        )
        arranque = componer_arranque(salida)
        desglose = _pieza(arranque, "arranque-desglose")
        assert desglose["posicion"]["ancho"] == 6
        assert desglose["posicion"]["alto"] == 4
        assert _pieza(arranque, "arranque-detalle")["posicion"]["alto"] == 4
    # La lista con nombre entero, barra y cifra vive en el JS.
    assert "desglose-lista" in JS
    assert "desglose-nombre" in JS
    assert "Desplaza la lista para ver" in JS
    assert ".desglose-lista{overflow:auto" in INTERFAZ


def test_f2_7_otros_ordenado_en_su_sitio():
    filas = []
    for i in range(25):
        filas.append(
            {
                "fecha": "2026-01-15",
                "importe": 1000 if i >= 10 else 10,
                "producto": f"Producto {i:02d}",
            }
        )
    salida = _salida(
        [("fecha", "fecha"), ("importe", "numero"), ("producto", "texto")],
        filas,
    )
    arranque = componer_arranque(salida)
    datos = _datos(arranque, salida, "arranque-desglose", seleccion=None)
    valores = [p["y"] for p in datos["puntos"][:-1]]
    assert valores == sorted(valores, reverse=True)
    otros = next(p for p in datos["puntos"] if p["x"] == "Otros")
    assert datos["puntos"][-1]["x"] == "Otros"  # QA 0.11.66, F2-5
    assert otros["y"] == 5 * 1000 + 10 * 10


def test_f2_2_frescura_actualizado_hace():
    # F4 G1: sin alimentadoras conocidas la cabecera ya no dice
    # «actualizado» (eso fingía llegada); dice la ejecución como
    # ejecución. Con fuentes manda la llegada (test F4 G1).
    salida = _ventas_base()
    arranque = componer_arranque(salida)
    assert arranque["contexto"]["frescura"].startswith("ejecutado hace")
    assert "Frescura:" not in JS
    assert (
        '"al día"'
        not in JS.split("function pintarContexto")[1].split("function propuestasVisibles")[0]
    )


def test_d12_lenguaje_sin_columnas_crudas_ni_vs():
    salida = _ventas_base()
    arranque = componer_arranque(salida)
    titulos = [p["titulo"] for p in arranque["definicion"]["piezas"]]
    assert "¿Cuántas filas?" in titulos
    assert "Registros" not in titulos
    filtro = arranque["definicion"]["filtros"][0]
    etiquetas = [o["etiqueta"] for o in filtro["datos"]["opciones"]]
    assert etiquetas[0] == "Último (frente al anterior)"
    assert not any("vs." in e for e in etiquetas)
    assert "Ver filas detrás" in JS
    assert "Ver los registros detrás" not in JS
    assert "frente al objetivo" in Path(RAIZ / "src/etlmaster/dashboard_arranque.py").read_text(
        encoding="utf-8"
    )


def test_d2_objetivo_vacio_no_es_cero_y_se_preserva():
    assert 'textoObjetivo === "" ? NaN' in JS
    assert "objetivoSinAplicar" in JS
    assert 'Number("") === 0' in JS  # el porqué, declarado


def test_t4_filtro_no_autoguardada_y_guardar_conserva_periodo():
    # Memoria (QA 0.11.66, F2-22): periodo, filtros y objetivo se
    # recuerdan al ir a Proyectos y volver; en edición, sucio.
    aplicar = JS.split("function aplicarInteraccion")[1].split("function ponerCruce")[0]
    assert 'programarGuardado("Recordar periodo, filtros y objetivo")' in aplicar
    assert "soloFiltrosDifieren" in JS
    assert "guardar conserva el periodo" in JS


def test_t2_modificar_no_guarda_todo_ni_cierra_deshacer():
    assert "Pieza modificada. Cambios sin guardar en esta" in JS
    assert "el deshacer sigue disponible" in JS
    assert "se guarda el panel y el deshacer de la sesión" not in JS
    assert "Solo hay una cifra que se puede" in JS
    assert '"media", "porcentaje"' in JS


def test_f2_15_quitar_sin_confirmacion_y_mover_con_teclado():
    quitar = JS.split('querySelectorAll("[data-quitar-pieza]")')[1].split(
        'querySelectorAll("[data-bloquear]")'
    )[0]
    assert "confirm(" not in quitar
    assert "Puedes deshacerlo" in quitar
    assert "data-asa-pieza" in JS
    assert "Mayúsculas y flechas" in JS
    assert "ArrowLeft" in JS and "redimensiona" in JS


def test_f2_14_t1_guia_en_flujo_y_foco_entra():
    assert ".dashboard-guia{position:static" in INTERFAZ
    assert "data-guia-titulo" in JS
    assert "tituloGuia.focus" in JS
    # D7 re-QA 0.11.102: candidatos puntuados por solape, sin tapar la destacada
    assert "solape(x, y, rect) * 50" in JS.split("function posicionarGuia")[1].split("function pintarGuia")[0]


def test_extra_modal_cierra_menus():
    abrir = JS.split("function abrirDialogoDashboard")[1].split("function limpiarAvisoCopia")[0]
    assert "cerrarMenus()" in abrir


def test_f2_16_procedencia_flotante_sin_tapar_cifra():
    assert ".pieza-dashboard:has(.procedencia[open])" in INTERFAZ
    assert "backdrop-filter:blur(8px)" in INTERFAZ
    assert "top:2.85rem" in INTERFAZ


def test_f2_1_filtros_sin_scroll_horizontal_comparar_visible():
    assert ".dashboard-contexto .dashboard-filtros{flex:1 1 100%;flex-wrap:wrap" in INTERFAZ
    assert "filtro-categoria-panel" in JS
    assert "width:44px;height:44px" in INTERFAZ  # checkbox de 44


def test_f2_22_apertura_dice_trabajando_inmediato():
    assert "mostrarTrabajandoDashboard" in INTERFAZ
    cargar = INTERFAZ.split("async function cargarInformes()")[1].split(
        "function tablaInformeHtml"
    )[0]
    assert cargar.index("mostrarTrabajandoDashboard()") < cargar.index("await refrescarProyecto()")
    assert "Trabajando: cargando tu dashboard" in INTERFAZ


def test_detalle_registros_media_y_nombre_llano():
    filas = [
        {"fecha": "2026-01-15", "nota": 4, "tienda": "Norte"},
        {"fecha": "2026-01-16", "nota": 2, "tienda": "Sur"},
    ]
    salida = _salida([("fecha", "fecha"), ("nota", "numero"), ("tienda", "texto")], filas)
    arranque = componer_arranque(salida)
    detalle = detalle_registros(
        _pieza(arranque, "arranque-medida"), salida, arranque["perfil"], None
    )
    assert detalle["agregacion"] == "media"
    assert detalle["suma_medida"] == 3
    assert detalle["medida_llana"] == "nota"
