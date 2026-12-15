"""Fase 2 integrada: catálogo, variantes, banco híbrido y cuarentena."""

from etlmaster.aplicacion import Servicio
from etlmaster.banco import CATALOGO_PIEZAS
from etlmaster.catalogo_fase2 import huella_codigo
from etlmaster.nodos import ejecutar_accion
from etlmaster.persistencia import crear_repositorio
from etlmaster.tipos import Columna, Tabla


def servicio(tmp_path):
    return Servicio(crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db"))


def test_catalogo_62_general_segunda_y_54_50(tmp_path):
    s = servicio(tmp_path)
    plantillas = s.listar_plantillas()
    # 64 de siempre (43 General + 21 sectoriales) y 304
    # contextualizadas de sector, ocultas en Todos sin búsqueda.
    assert len(plantillas) == 368
    assert sum(p["tipo_catalogo"] != "sector_contextualizada" for p in plantillas) == 64
    assert sum(p["tipo_catalogo"] == "sector_contextualizada" for p in plantillas) == 304
    assert plantillas[0]["sector"] == "General"
    assert sum(p["sector"] == "General" for p in plantillas) == 43
    catalogo = s.catalogo_fase2()
    assert len(catalogo["problemas"]) == 54
    assert len(catalogo["preguntas_guiadas"]) == 50
    assert catalogo["filtros"][:2] == ["Todos", "General"]
    assert len([p for p in catalogo["paquetes_r"] if p["origen"] == "cran"]) == 17
    assert all(p["sha256"] is None for p in catalogo["paquetes_r"])
    assert catalogo["plan_medicion_sesion_r"]["mediciones_realizadas"] is False
    primera = s.buscar_plantillas("sin pareja")[0]
    assert primera["plantilla_id"] == "gen-juntar-dos-archivos"
    assert primera["variante_id"] == "lo-que-no-tiene-pareja"


def test_variante_y_ajuste_columnas_aplicados(tmp_path):
    s = servicio(tmp_path)
    proyecto = s.crear_proyecto_desde_plantilla(
        "gen-juntar-dos-archivos", "lo-que-no-tiene-pareja", ["entidad"]
    )
    flujo = s.obtener_flujo(proyecto["id"])
    acciones = [n for n in flujo["nodos"] if n.get("accion")]
    unir = next(n for n in acciones if n["accion"] == "unir_tablas")
    assert unir["parametros"]["modo"] == "solo_sin_coincidencia_principal"
    assert acciones[-1]["accion"] == "seleccionar_renombrar"


def test_banco_49_piezas_y_pregunta_crea_pieza_real(tmp_path):
    s = servicio(tmp_path)
    assert len(CATALOGO_PIEZAS) == 49  # 47 + palabras repetidas + curva ROC
    proyecto = s.crear_proyecto("análisis")
    banco = s.crear_pieza_desde_pregunta(proyecto["id"], "pregunta-09")
    assert [p["tipo"] for p in banco["piezas"]] == ["variante_anova"]
    banco = s.crear_pieza_desde_pregunta(proyecto["id"], "pregunta-39")
    assert banco["piezas"][-1]["tipo"] == "mi_codigo_r"
    assert "comodín" in banco["piezas"][-1]["parametros"]["codigo_r_editado"].lower()


def test_cuarentena_banco_aprobacion_por_huella(tmp_path):
    s = servicio(tmp_path)
    proyecto = s.crear_proyecto("importado")
    banco = s.crear_pieza_desde_pregunta(proyecto["id"], "pregunta-39")
    pieza = banco["piezas"][-1]
    codigo = pieza["parametros"]["codigo_r_editado"]
    pieza["parametros"]["codigo_importado_sin_aprobar"] = True
    pieza["parametros"]["huella_codigo_importado"] = huella_codigo(codigo)
    pieza["parametros"]["huellas_codigo_aprobadas"] = []
    guardado = s.guardar_banco(proyecto["id"], banco["piezas"], banco["cables"])
    assert guardado["piezas"][-1]["cuarentena"]["puede_ejecutar"] is False
    assert "cuarentena" in guardado["piezas"][-1]["estado"]["etiqueta"].lower()
    pieza = guardado["piezas"][-1]
    pieza["parametros"]["aprobar_codigo_huella"] = huella_codigo(codigo)
    guardado = s.guardar_banco(proyecto["id"], guardado["piezas"], guardado["cables"])
    assert guardado["piezas"][-1]["cuarentena"] is None


def test_simulaciones_perfil_cuentas_reconciliadas():
    # Administrativa: modificar total por clave, filas reordenadas.
    tabla = Tabla(
        (Columna("codigo", "texto"), Columna("importe", "numero")),
        [
            {"codigo": "TOTAL", "importe": 0},
            {"codigo": "B", "importe": 100},
            {"codigo": "A", "importe": 80},
        ],
    )
    resultado = ejecutar_accion(
        "modificar_valor",
        {
            "columna_clave": "codigo",
            "operandos": [
                {"valor_clave": "A", "columna": "importe"},
                {"valor_clave": "B", "columna": "importe"},
            ],
            "operacion": "sumar",
            "destino": {"valor_clave": "TOTAL", "columna": "importe"},
        },
        [tabla],
    )
    assert resultado.tabla.filas[0]["importe"] == 180
    assert len(resultado.tabla.filas) + len(resultado.filas_error) == 3
    # Autónomo y analista: operaciones generales existen como base.
    from etlmaster.plantillas import plantilla_por_id

    assert plantilla_por_id("gen-juntar-dos-archivos")["sector"] == "General"
    assert plantilla_por_id("gen-estadistica-comparada")["sector"] == "General"
