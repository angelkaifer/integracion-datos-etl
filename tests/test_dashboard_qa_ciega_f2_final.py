"""Regresión QA ciega final F2 + testeo sobre 0.11.59 (14 defectos).

Redimensionar con asa visible; tendencia semana por días y día por
horas; alerta roja con fecha e importe rotos y perfilado que no los
propone como identificador; cardinalidad >20 top 10 con «otros» en
barras, nunca anillo; propuestas calculadas con todo el periodo y
declarado; compactación que refluye sin truncar comparaciones,
alerta ni detalle, con total de lo visible y buscador; edición con
las cifras visibles; R consistente entre banner y Ajustes; botón de
ejecutar en el Dashboard; procedencia de cabecera entera con fechas
en llano y hora de Europe/Madrid; aviso obsoleto fuera al guardar;
pestaña «Resumen» sin duplicar tras la guía; plurales, media con
denominador y semáforo booleano.
"""

from pathlib import Path

from etlmaster import __version__
from etlmaster.dashboard_arranque import calcular_pieza_arranque, componer_arranque

RAIZ = Path(__file__).resolve().parents[1]
INTERFAZ = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")
DASHBOARD_JS = (RAIZ / "src/etlmaster/activos/dashboard.js").read_text(encoding="utf-8")
APLICACION = (RAIZ / "src/etlmaster/aplicacion.py").read_text(encoding="utf-8")


def _salida(columnas, filas, nombre="Resultado"):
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
            "ejecutado_en": "2026-12-16T09:30:14+00:00",
        },
    }


def _pieza(arranque, id_):
    return next(p for p in arranque["definicion"]["piezas"] if p["id"] == id_)


def test_version_01160():
    assert __version__ == "0.11.109"
    assert 'version = "0.11.109"' in (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.109" in INTERFAZ


def test_d1_asa_redimensionar_visible_y_sin_autohide():
    assert 'resizable: { handles: "se,e,s", autoHide: false }' in DASHBOARD_JS
    assert ".ui-resizable-se" in INTERFAZ
    assert "cursor:nwse-resize" in INTERFAZ


def test_d2_tendencia_semana_por_dias_y_dia_por_horas():
    semana = _salida(
        [("fecha", "fecha"), ("importe", "entero"), ("canal", "texto")],
        [{"fecha": f"2026-03-{d:02d}", "importe": 10 + d, "canal": "web"} for d in range(1, 15)],
    )
    arranque = componer_arranque(semana)
    tendencia = _pieza(arranque, "arranque-tendencia")
    datos = calcular_pieza_arranque(tendencia, semana, arranque["perfil"], "ultimo")
    assert len(datos["puntos"]) == 14
    # Comparación semana a semana: hay anterior.
    indicador = calcular_pieza_arranque(
        _pieza(arranque, "arranque-medida"), semana, arranque["perfil"], "ultimo"
    )
    assert indicador["comparacion"]["valor_anterior"] is not None

    horas = _salida(
        [("momento", "fecha_hora"), ("importe", "entero"), ("canal", "texto")],
        [
            {
                "momento": f"2026-03-05T{h:02d}:00:00",
                "importe": h + 1,
                "canal": "web" if h % 2 else "tienda",
            }
            for h in range(24)
        ],
    )
    arranque = componer_arranque(horas)
    tendencia = _pieza(arranque, "arranque-tendencia")
    datos = calcular_pieza_arranque(tendencia, horas, arranque["perfil"], "ultimo")
    assert len(datos["puntos"]) == 24


def test_d3_alerta_roja_con_fecha_e_importe_rotos():
    rota = _salida(
        [("fecha", "texto"), ("importe", "texto"), ("canal", "texto")],
        [
            {
                "fecha": f"no-es-fecha{i}",
                "importe": f"tampoco{i}",
                "canal": "tienda" if i % 2 else "web",
            }
            for i in range(20)
        ],
    )
    arranque = componer_arranque(rota)
    columnas = {c["nombre"]: c for c in arranque["perfil"]["columnas"]}
    assert columnas["fecha"]["rol"] == "temporal"
    assert columnas["fecha"]["imposibles"] == 20
    assert columnas["importe"]["rol"] == "numerica"
    assert columnas["importe"]["imposibles"] == 20
    assert arranque["contexto"]["alerta"]["nivel"] == "rojo"
    titulos = [p["titulo"] for p in arranque["definicion"]["piezas"]]
    assert "importe distintos" not in titulos
    alerta = calcular_pieza_arranque(
        _pieza(arranque, "arranque-alertas"), rota, arranque["perfil"], None
    )
    assert alerta["nivel"] == "rojo"
    assert "importe" in alerta["detalle"]


def test_d4_cardinalidad_mayor_20_top10_otros_en_barras():
    salida = _salida(
        [("fecha", "fecha"), ("importe", "entero"), ("producto", "texto")],
        [
            {
                "fecha": f"2026-{1 + i % 6:02d}-{(i % 27) + 1:02d}",
                "importe": i + 1,
                "producto": f"prod{i % 35:02d}",
            }
            for i in range(105)
        ],
    )
    arranque = componer_arranque(salida)
    desglose = _pieza(arranque, "arranque-desglose")
    datos = calcular_pieza_arranque(desglose, salida, arranque["perfil"], "ultimo")
    assert datos["tipo_grafico"] == "barras"
    assert len(datos["puntos"]) == 11
    # «Otros» siempre al final aunque mande (QA 0.11.66, F2-5);
    # el top 10 sí va ordenado por valor.
    assert datos["puntos"][-1]["x"] == "Otros"
    assert [p["y"] for p in datos["puntos"][:-1]] == sorted(
        (p["y"] for p in datos["puntos"][:-1]), reverse=True)
    assert "35 valores en total" in datos["resumen"]


def test_d5_propuestas_con_todo_el_periodo_declarado():
    salida = _salida(
        [
            ("fecha", "fecha"),
            ("importe", "numero"),
            ("cantidad", "entero"),
            ("categoria", "texto"),
            ("region", "texto"),
            ("activo", "si_no"),
            ("cliente", "texto"),
        ],
        [
            {
                "fecha": f"2026-{1 + i % 12:02d}-05",
                "importe": 100 + i,
                "cantidad": i % 7 + 1,
                "categoria": ["web", "tienda", "socio", "telefono"][i % 4],
                "region": ["Madrid", "Valencia", "Sevilla"][i % 3],
                "activo": i % 3 != 0,
                "cliente": f"C{i % 30:02d}",
            }
            for i in range(120)
        ],
    )
    arranque = componer_arranque(salida)
    assert arranque["propuestas"]
    for propuesta in arranque["propuestas"]:
        assert "Calculada con todo el periodo" in propuesta["motivo"]
    dispersion = next(p for p in arranque["propuestas"] if p["clave"].startswith("dispersion"))
    datos = calcular_pieza_arranque(dispersion["pieza"], salida, arranque["perfil"], "todo")
    assert len(datos["puntos"]) == 120
    assert "De todo el periodo" in datos["resumen"]
    # En la aplicación las propuestas se calculan con «todo», no «ultimo».
    assert 'propuesta["pieza"], principal, arranque["perfil"], "todo"' in APLICACION


def test_d6_compactacion_refluye_y_detalle_con_buscador_y_total():
    assert "Math.max(38," in DASHBOARD_JS  # QA entera: caber a 1366×768
    assert "white-space:normal;overflow:visible" in INTERFAZ
    assert "data-buscador-detalle" in DASHBOARD_JS
    assert "Total de lo visible" in DASHBOARD_JS
    assert "totalVisibleDetalle" in DASHBOARD_JS


def test_d7_edicion_con_cifras_visibles():
    assert ".dashboard-lienzo.editando .pieza-dashboard>h3{display:none}" in INTERFAZ
    assert "PD.editando ? 2 : 1" in DASHBOARD_JS
    # Sin botones de pantalla completa en la barra de edición.
    barra = DASHBOARD_JS.split("function barraEdicion")[1].split("function procedenciaHtml")[0]
    assert barra.count("data-completa") == 1  # solo en lectura


def test_d8_r_consistente_una_sola_secuencia():
    assert "secuenciaComprobacionR" in INTERFAZ
    assert INTERFAZ.count("++secuenciaComprobacionR") >= 3
    assert "turno !== secuenciaComprobacionR" in INTERFAZ


def test_d9_boton_ejecutar_en_dashboard():
    assert 'id="dashboard-ejecutar"' in INTERFAZ
    assert "pintarBotonEjecutar" in DASHBOARD_JS
    assert "data-ejecutar-dashboard" in DASHBOARD_JS
    assert 'if (estado.etapa === "informes") cargarInformes();' in INTERFAZ


def test_d10_procedencia_llana_y_hora_madrid():
    salida = _salida(
        [("fecha", "fecha"), ("importe", "numero"), ("canal", "texto")],
        [{"fecha": "2026-03-05", "importe": 10, "canal": "web"}],
    )
    arranque = componer_arranque(salida)
    procedencia = arranque["contexto"]["procedencia"]
    assert "05/03/2026" in procedencia
    assert "2026-03-05" not in procedencia
    # 09:30 UTC en diciembre son las 10:30 en Madrid.
    assert "16/12/2026 a las 10:30 (hora de Madrid)" in procedencia
    assert 'timeZone: "Europe/Madrid"' in DASHBOARD_JS
    assert ".dashboard-contexto{flex-wrap:wrap" in INTERFAZ


def test_d11_aviso_obsoleto_fuera_al_guardar():
    assert "/sin guardar/i.test(caja.textContent)" in DASHBOARD_JS


def test_d12_pestana_resumen_no_duplica_tras_guia():
    assert "actualizarCachePaneles(guardado, proyectoId, panel.id)" in DASHBOARD_JS
    assert "idAnterior" in DASHBOARD_JS


def test_d14_plurales_media_con_denominador_y_semaforo_booleano():
    una = _salida(
        [("fecha", "fecha"), ("importe", "entero"), ("canal", "texto")],
        [{"fecha": "2026-03-05", "importe": 10, "canal": "web"}],
    )
    arranque = componer_arranque(una)
    assert arranque["contexto"]["periodo"].startswith("1 fila ·")
    assert "(1 fila)" in arranque["contexto"]["procedencia"]

    salida = _salida(
        [("fecha", "fecha"), ("importe", "numero"), ("canal", "texto")],
        [
            {
                "fecha": f"2026-01-{d:02d}",
                "importe": None if d > 8 else d * 10,
                "canal": "web",
            }
            for d in range(1, 11)
        ],
    )
    arranque = componer_arranque(salida)
    media = calcular_pieza_arranque(
        _pieza(arranque, "arranque-media"), salida, arranque["perfil"], "todo"
    )
    assert media["valor"] == 45.0
    assert "Entre 8 de 10 filas con valor" in media["resumen"]

    salida = _salida(
        [("fecha", "fecha"), ("importe", "numero"), ("activo", "si_no")],
        [{"fecha": f"2026-01-{d:02d}", "importe": d, "activo": d <= 4} for d in range(1, 11)],
    )
    arranque = componer_arranque(salida)
    proporcion = calcular_pieza_arranque(
        _pieza(arranque, "arranque-proporcion"), salida, arranque["perfil"], "todo"
    )
    assert proporcion["semaforo"]["nivel"] == "rojo"
    assert "4 de 10 filas en sí" in proporcion["resumen"]
    assert "chip-semaforo" in DASHBOARD_JS

    hueco = _salida(
        [("fecha", "fecha"), ("importe", "numero"), ("canal", "texto")],
        [
            {"fecha": "2026-01-05", "importe": None, "canal": "web"},
            {"fecha": "2026-02-05", "importe": 10, "canal": "web"},
        ],
    )
    arranque = componer_arranque(hueco)
    alerta = calcular_pieza_arranque(
        _pieza(arranque, "arranque-alertas"), hueco, arranque["perfil"], None
    )
    texto = alerta["mensaje"] + alerta["detalle"]
    assert "1 huecos" not in texto
