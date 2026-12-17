"""Regresión de la QA ciega F2 (0.11.54): defectos D1-D9.

D1 el vacío sumaba 1 en gráfico/desglose; D2 el detalle de volumen
fingía totalidad; D3 salud verde con datos rotos; D4 comparación
inventada o ausente y variación 0 «sube»; D5 propuestas que
duplican y no siguen reglas; D6 visual a 1366×768; D7 guía
genérica; D8 compactación parcial al borrar; D9 suite inestable
por desactivar durante una revisión del programador.
"""

from pathlib import Path

from etlmaster.dashboard_arranque import calcular_pieza_arranque, componer_arranque
from etlmaster.dashboard_contrato import producir_indicador, validar_pieza

RAIZ = Path(__file__).resolve().parents[1]
INTERFAZ = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
DASHBOARD_JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(encoding="utf-8")


def _salida(nombre, columnas, filas, **extra):
    salida = {
        "id": "s1",
        "nombre": nombre,
        "columnas": [{"nombre": n, "tipo": t} for n, t in columnas],
        "filas": filas,
        "num_filas": len(filas),
        "completo": True,
        "estado_datos": {
            "codigo": "actual",
            "etiqueta": "✓ Ejecutado y al día",
            "ejecutado_en": "2026-03-16",
        },
    }
    salida.update(extra)
    return salida


def _ventas():
    datos = [
        ("2026-01-05", 500, "web"),
        ("2026-01-12", 500, "tienda"),
        ("2026-02-02", 1000, "web"),
        ("2026-02-09", 1000, "tienda"),
        ("2026-03-02", 1000, "web"),
        ("2026-03-09", 1000, "tienda"),
        ("2026-03-16", 1000, "tienda"),
        ("2026-03-16", None, "web"),
    ]
    filas = [
        {
            "fecha": fecha,
            "importe": importe,
            "canal": canal,
            "provincia": ["Sevilla", "Cádiz"][i % 2],
            "pagado": i % 4 != 3,
            "cliente_id": f"C{i}",
        }
        for i, (fecha, importe, canal) in enumerate(datos)
    ]
    return _salida(
        "Ventas QA",
        [
            ("fecha", "fecha"),
            ("importe", "numero"),
            ("canal", "texto"),
            ("provincia", "texto"),
            ("pagado", "si_no"),
            ("cliente_id", "texto"),
        ],
        filas,
    )


def _pieza(arranque, id_):
    return next(p for p in arranque["definicion"]["piezas"] if p["id"] == id_)


def test_d1_vacio_nunca_suma_uno():
    salida = _ventas()
    arranque = componer_arranque(salida)
    tendencia = calcular_pieza_arranque(
        _pieza(arranque, "arranque-tendencia"), salida, arranque["perfil"], "ultimo"
    )
    # Total tendencia = total indicador de todo el periodo: 6.000.
    # Huecos nulos (final4 D4) no suman: total de los puntos con valor.
    assert sum(p["y"] or 0 for p in tendencia["puntos"]) == 6000
    assert tendencia["puntos"][-1]["y"] == 1000
    desglose = calcular_pieza_arranque(
        _pieza(arranque, "arranque-desglose"), salida, arranque["perfil"], "todo"
    )
    reparto = {p["x"]: p["y"] for p in desglose["puntos"]}
    assert reparto == {"tienda": 3500, "web": 2500}


def test_d2_detalle_volumen_declara_muestra_y_total():
    filas = [{"fecha": f"2026-0{1 + i % 3}-15", "importe": 10, "canal": "web"} for i in range(6000)]
    salida = _salida(
        "Volumen",
        [("fecha", "fecha"), ("importe", "numero"), ("canal", "texto")],
        filas,
    )
    arranque = componer_arranque(salida)
    detalle = calcular_pieza_arranque(
        _pieza(arranque, "arranque-detalle"), salida, arranque["perfil"], "ultimo"
    )
    assert detalle["cuentas"]["filas_entrada"] == 2000
    assert detalle["cuentas"]["ausentes"] == 2000 - len(detalle["filas"])
    assert "Muestra de" in detalle["resumen"] and "2.000" in detalle["resumen"]
    assert "Ver la muestra guardada" in DASHBOARD_JS


def test_d3_salud_datos_rotos_alerta_y_contexto():
    filas = [
        {"fecha": "2026-01-05", "importe_roto": 100 if i < 2 else None, "unidades": 5}
        for i in range(10)
    ]
    salida = _salida(
        "Rota QA",
        [("fecha", "fecha"), ("importe_roto", "numero"), ("unidades", "entero")],
        filas,
        filas_entrada=20,
        descartadas=10,
    )
    arranque = componer_arranque(salida)
    assert arranque["contexto"]["alerta"]["nivel"] == "rojo"
    assert "10 de 20 descartadas" in arranque["contexto"]["periodo"]
    alerta = calcular_pieza_arranque(
        _pieza(arranque, "arranque-alertas"), salida, arranque["perfil"], "ultimo"
    )
    assert alerta["nivel"] == "rojo"
    assert "descartadas" in alerta["mensaje"]
    assert "importe_roto" in alerta["detalle"]  # la columna rota también consta
    # Tendencia de un punto no se pinta; sin gráfico no queda hueco.
    ids = [p["id"] for p in arranque["definicion"]["piezas"]]
    assert "arranque-tendencia" not in ids
    assert _pieza(arranque, "arranque-detalle")["posicion"]["y"] == 2


def test_d4_comparacion_honesta_y_variacion_cero_neutra():
    salida = _ventas()
    arranque = componer_arranque(salida)
    medida = _pieza(arranque, "arranque-medida")
    todo = calcular_pieza_arranque(medida, salida, arranque["perfil"], "todo")
    assert todo["comparacion"]["valor_anterior"] is None
    assert "todo el periodo" in todo["comparacion"]["etiqueta"]
    # El filtro declara «sin comparación» y ofrece cada periodo.
    opciones = arranque["definicion"]["filtros"][0]["datos"]["opciones"]
    assert any("sin comparación" in o["etiqueta"] for o in opciones)
    assert [o["valor"] for o in opciones if o["valor"].startswith("2026")] == [
        "2026-01",
        "2026-02",
        "2026-03",
    ]
    # Sin temporal: anterior null, nunca 0 ni él mismo.
    filas = [{"almacen": "Norte", "unidades": 10}, {"almacen": "Sur", "unidades": 20}]
    stock = _salida("Stock", [("almacen", "texto"), ("unidades", "entero")], filas)
    arranque_stock = componer_arranque(stock)
    for pieza in arranque_stock["definicion"]["piezas"]:
        if pieza["tipo"] == "indicador":
            datos = calcular_pieza_arranque(pieza, stock, arranque_stock["perfil"], None)
            assert datos["comparacion"]["valor_anterior"] is None
            assert "sin columna temporal" in datos["comparacion"]["etiqueta"]
    assert "sin columna temporal" in arranque_stock["contexto"]["periodo"]
    # Contrato: sin anterior exige etiqueta; variación inventada no valida.
    pieza = producir_indicador(
        "i",
        "Ventas",
        100,
        valor_anterior=None,
        etiqueta_comparacion="sin periodo anterior con el que comparar",
    )
    assert validar_pieza(pieza) == pieza
    # Variación 0 neutra en el lienzo, nunca «▲ sube».
    assert '"que el anterior"' in DASHBOARD_JS  # neutra según comparación
    assert "variacion === 0" in DASHBOARD_JS


def test_d5_propuestas_sin_duplicar_geo_top10_id():
    salida = _ventas()
    arranque = componer_arranque(salida)
    claves = [p["clave"] for p in arranque["propuestas"]]
    # Provincia es segunda dimensión y geográfica: una sola propuesta, mapa.
    assert claves.count("segunda-provincia") == 1
    assert not any(c.startswith("geo-") for c in claves)
    assert not any(c.startswith("cambiar-desglose") for c in claves)
    segunda = arranque["propuestas"][0]
    assert "Mapa por comunidades" in segunda["titulo"]
    datos = calcular_pieza_arranque(segunda["pieza"], salida, arranque["perfil"], "ultimo")
    assert datos["tipo_grafico"] == "mapa"
    # Identificador con propuesta de distintos.
    assert "distintos-cliente_id" in claves

    filas = [
        {
            "producto": f"Producto {i % 25}",
            "almacen": ["Norte", "Sur"][i % 2],
            "ciudad": ["Sevilla", "Cádiz", "Huelva"][i % 3],
            "unidades": 10 + i,
            "activo": i % 3 != 0,
            "referencia": f"REF-{i}",
        }
        for i in range(50)
    ]
    stock = _salida(
        "Stock",
        [
            ("producto", "texto"),
            ("almacen", "texto"),
            ("ciudad", "texto"),
            ("unidades", "entero"),
            ("activo", "si_no"),
            ("referencia", "texto"),
        ],
        filas,
    )
    arranque_stock = componer_arranque(stock)
    roles = {c["nombre"]: c["rol"] for c in arranque_stock["perfil"]["columnas"]}
    assert roles["producto"] == "categorica"  # 25 valores no es identificador
    titulos = [p["titulo"] for p in arranque_stock["propuestas"]]
    assert "¿Top 10 de producto y otros?" in titulos
    # Ciudad ya es la segunda pieza del panel: no se propone otra
    # vez como mapa (QA última vuelta F2-9, propuesta duplicada).
    assert "Dónde pasa: mapa de ciudad" not in titulos
    top10 = next(p for p in arranque_stock["propuestas"] if "Top 10" in p["titulo"])
    datos = calcular_pieza_arranque(top10["pieza"], stock, arranque_stock["perfil"], None)
    assert len(datos["puntos"]) == 11
    assert "Otros" in [p["x"] for p in datos["puntos"]]
    assert datos["extras"]["top10_otros"] is True
    # Ninguna propuesta repite columna visible sin ser «cambia»,
    # salvo cruces (calor/puntos/dispersión/apiladas): cruzar dos
    # columnas ya visibles es su gracia y añadir el mapa no debe
    # consumir el calor (QA entera F2-9).
    columnas_panel = {
        (p.get("opciones") or {}).get("arranque", {}).get("columna")
        for p in arranque_stock["definicion"]["piezas"]
    }
    for propuesta in arranque_stock["propuestas"]:
        receta = propuesta["pieza"]["opciones"]["arranque"]
        columna = receta.get("columna")
        if columna in columnas_panel and receta.get("rol") not in (
            "mapa_calor", "mapa_puntos", "dispersion", "barras_apiladas"
        ):
            assert propuesta.get("cambia")


def test_d6_d7_visual_y_guia_segun_datos():
    # Procedencia en flujo, guía en flujo, cabeceras compactas.
    assert ".pieza-dashboard .procedencia{position:static" in INTERFAZ
    assert ".dashboard-guia{position:fixed" in INTERFAZ  # superpuesta (0.11.59)
    assert "#etapa-informes .pastilla-etapa{display:none}" in INTERFAZ
    # Calcular acotado a la pantalla y celda que compacta.
    assert "menu.style.maxHeight" in DASHBOARD_JS
    assert "disponible / filas" in DASHBOARD_JS
    # Anillo con cifras y detalle con más filas visibles.
    assert "totalAnillo" in DASHBOARD_JS
    assert "FILAS_DETALLE_VISIBLES" in DASHBOARD_JS
    # Guía según datos y acción final siempre.
    assert "function pasosGuia()" in DASHBOARD_JS
    assert "Sin columna temporal no hay periodo anterior" in DASHBOARD_JS
    assert "Hacerla mía: editar el panel" in DASHBOARD_JS
    # Aceptada en primer hueco libre, no debajo de todo.
    assert "Primer hueco libre" in DASHBOARD_JS


def test_d8_compactacion_completa_al_borrar():
    assert "hasta punto" in DASHBOARD_JS and "fijo" in DASHBOARD_JS
    assert "choca(pieza, candidata)" in DASHBOARD_JS


def test_d9_desactivar_durante_revision_no_es_409(tmp_path):
    from etlmaster.servidor import GestorServidor

    gestor = GestorServidor(tmp_path / "servidor", iniciar_programadores=True)
    gestor.registrar("ana@ejemplo.es", "frase larga y segura", "127.0.0.1")
    cuenta, _token = gestor.registrar("luis@ejemplo.es", "frase larga y segura", "127.0.0.1")
    servicio = gestor.servicio_de(cuenta)
    # Revisión en marcha sin ejecución: desactivar espera y procede.
    import threading

    servicio._programador_revisando = True
    servicio._revision_terminada.clear()

    def terminar_revision():
        with servicio._cerrojo_estado_programador:
            servicio._programador_revisando = False
        servicio._revision_terminada.set()

    hilo = threading.Timer(0.2, terminar_revision)
    hilo.start()
    gestor.fijar_cuenta_activa(cuenta, False)
    hilo.join()
    assert gestor.cuenta_por_correo("luis@ejemplo.es").activa is False
    gestor._descartar_servicio(cuenta.id)
