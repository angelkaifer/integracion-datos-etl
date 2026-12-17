"""Regresión última vuelta F2 Dashboard sobre 0.11.66 (F3 pausada).

16 parciales de la re-QA ciega final4 (30 = 14 + 16 + 0):
F2-1,5,7,10,11,14,15,17,18,20,21,22,T1,T4,T6,T7. Lo que la
0.11.63 no re-midió se corrige en raíz: perfilado (nota libre de
1 valor no es categórica útil, producto largo repetido sí es
dimensión, id_venta no es dinero), salud (importe roto encabeza
la alerta y la cabecera, categoría 50 % vacía no sana ni manda),
detalle que pinta las filas que caben, guía con foco en cada
paso sin tapar lo explicado, objetivos de 44 y marca de
«Actualizando…». Parcial no es corregido: cierra la QA ciega.
"""

from pathlib import Path

from etlmaster import __version__
from etlmaster.dashboard_arranque import componer_arranque, perfilar_salida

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
            "ejecutado_en": "2026-12-16T12:00:00+00:00",
        },
    }


def _columna(perfil, nombre):
    return next(c for c in perfil["columnas"] if c["nombre"] == nombre)


def test_version_01165():
    assert __version__ == "0.11.106"
    assert 'version = "0.11.106"' in (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert "dashboard.js?v=0.11.106" in INTERFAZ


def test_f2_10_nota_libre_un_valor_no_es_categorica():
    filas = [
        {
            "fecha": f"2026-{(i % 12) + 1:02d}-15",
            "importe": 10 + i,
            "nota": "El cliente pidió que se le llamara antes de entregar "
            "el pedido en su domicilio habitual",
            "estado": "activo",
        }
        for i in range(60)
    ]
    perfil = perfilar_salida(
        _salida(
            [("fecha", "fecha"), ("importe", "numero"), ("nota", "texto"), ("estado", "texto")],
            filas,
        )
    )
    assert _columna(perfil, "nota")["rol"] == "texto"
    assert _columna(perfil, "estado")["rol"] == "categorica"
    assert "nota" not in perfil["dimensiones"]


def test_f2_10_producto_largo_repetido_es_dimension_top10():
    filas = [
        {
            "fecha": f"2026-{(i % 12) + 1:02d}-15",
            "importe": 10 + i,
            "producto": "Producto artesanal de temporada número "
            f"{i % 25:02d} con denominación de origen protegida",
        }
        for i in range(100)
    ]
    salida = _salida(
        [("fecha", "fecha"), ("importe", "numero"), ("producto", "texto")], filas
    )
    perfil = perfilar_salida(salida)
    assert _columna(perfil, "producto")["rol"] == "categorica"
    assert perfil["dimension_explica"] == "producto"
    piezas = {p["id"]: p for p in componer_arranque(salida)["definicion"]["piezas"]}
    # Top 10 principal con sitio: 6×4, no 4×3 diminuto.
    assert piezas["arranque-desglose"]["posicion"] == {
        "x": 6,
        "y": 2,
        "ancho": 6,
        "alto": 4,
    }
    assert piezas["arranque-detalle"]["posicion"]["alto"] == 4


def test_f2_10_id_venta_no_es_dinero():
    filas = [
        {"id_venta": 1000 + i, "importe": 5, "venta": "tienda" if i % 2 else "web"}
        for i in range(40)
    ]
    perfil = perfilar_salida(
        _salida([("id_venta", "entero"), ("importe", "numero"), ("venta", "texto")], filas)
    )
    assert _columna(perfil, "id_venta")["rol"] == "identificador"
    assert _columna(perfil, "id_venta")["es_dinero"] is False
    assert _columna(perfil, "venta")["es_dinero"] is False
    assert perfil["medida_principal"] == "importe"


def test_f2_11_categoria_mitad_vacia_no_sana_ni_manda():
    filas = [
        {
            "fecha": f"2026-{(i % 12) + 1:02d}-15",
            "importe": 5,
            "categoria": None if i % 2 else ("A" if i % 4 == 0 else "B"),
            "canal": "web" if i % 3 else "tienda",
        }
        for i in range(100)
    ]
    salida = _salida(
        [("fecha", "fecha"), ("importe", "numero"), ("categoria", "texto"), ("canal", "texto")],
        filas,
    )
    perfil = perfilar_salida(salida)
    assert _columna(perfil, "categoria")["pct_vacios"] == 50.0
    assert _columna(perfil, "categoria")["sana"] is False
    assert perfil["dimension_explica"] == "canal"
    resultado = componer_arranque(salida)
    alerta = resultado["contexto"]["alerta"]
    assert "categoria" in alerta["mensaje"] and "50 %" in alerta["mensaje"]


def test_f2_11_importe_roto_encabeza_alerta_y_cabecera():
    # Otra columna imposible va antes en el orden de columnas:
    # aun así el importe roto encabeza (es la medida que manda).
    filas = [
        {"fecha": f"2026-{(i % 12) + 1:02d}-15", "pagado": "quiza", "importe": "roto"}
        for i in range(60)
    ]
    salida = _salida([("fecha", "fecha"), ("pagado", "si_no"), ("importe", "numero")], filas)
    resultado = componer_arranque(salida)
    assert resultado["perfil"]["medida_principal"] is None
    assert resultado["contexto"]["alerta"]["nivel"] == "rojo"
    assert resultado["contexto"]["alerta"]["mensaje"].startswith("«importe» está roto")
    titulos = [p["titulo"] for p in resultado["definicion"]["piezas"]]
    assert not any(t.startswith("Total de importe") for t in titulos)


def test_f2_11_importe_mas_de_mitad_vacio_no_se_propone_total():
    filas = [
        {"fecha": f"2026-{(i % 12) + 1:02d}-15", "importe": None if i % 5 < 3 else 10}
        for i in range(60)
    ]
    salida = _salida([("fecha", "fecha"), ("importe", "numero")], filas)
    resultado = componer_arranque(salida)
    assert resultado["perfil"]["medida_principal"] is None
    assert "importe" in resultado["contexto"]["alerta"]["mensaje"]


def test_f2_17_detalle_pinta_las_que_caben_y_cuenta_reales():
    assert "const FILAS_DETALLE_VISIBLES = 8;" in DASHBOARD_JS
    assert "ajustarTotalesVisibles" in DASHBOARD_JS
    assert "se enseñan" in DASHBOARD_JS


def test_f2_14_t1_guia_con_foco_en_cada_paso_sin_tapar():
    assert "#dashboard-propuestas-boton" in DASHBOARD_JS
    assert "posicionarGuia" in DASHBOARD_JS
    assert "guia-destacada" in INTERFAZ


def test_f2_15_borrar_todo_y_deshacer_en_sesion():
    assert 'id="dashboard-borrar-todo"' in INTERFAZ
    assert "Borrar todo y empezar en blanco" in DASHBOARD_JS
    assert "fotoParaDeshacer" in DASHBOARD_JS
    assert "Panel en blanco" in DASHBOARD_JS


def test_f2_22_marca_actualizando_visible_sin_tapar_completa():
    assert "marca-actualizando" in DASHBOARD_JS
    assert "aria-busy" in DASHBOARD_JS
    assert ".marca-actualizando{top:3.4rem" in INTERFAZ


def test_t6_atajos_por_bancos_y_enlace_r_44():
    assert 'id="atajos-teclado"' in INTERFAZ
    assert "Atajos de teclado, por bancos" in INTERFAZ
    assert "#atajos-teclado>summary{min-height:44px" in INTERFAZ
    assert "a.boton{min-height:44px" in INTERFAZ


def test_t7_objetivos_44_en_menus_propuestas_y_summaries():
    assert ".desplegable-flotante .boton,.propuesta-arranque .boton" in INTERFAZ
    assert ".dashboard-lienzo .pieza-dashboard summary{min-height:44px" in INTERFAZ
    assert ".dashboard-filtros select,.dashboard-filtros input" in INTERFAZ
