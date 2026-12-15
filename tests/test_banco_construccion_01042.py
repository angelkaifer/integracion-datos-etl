"""Banco de construcción de resultados paso a paso (0.10.42).

Propuesta A aprobada por Angel: lienzo de piezas justo debajo de las
salidas en la etapa Salida, sin botón de enviar a dashboard en esta
entrega. Grafo propio con puertos tipados, inspección intermedia con
cifras reconciliadas, resultado vivo en las piezas baratas, ejecutar
hasta aquí en la cara (comparar grupos con R y supuestos), componente
propio reutilizable y código R visible por pieza.
"""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text

from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.banco import CATALOGO_PIEZAS, codigo_r_pieza, validar_grafo
from etlmaster.dominio import CableBanco, PiezaBanco
from etlmaster.persistencia import aplicar_migraciones, crear_repositorio

AHORA = datetime(2026, 12, 13, 10, 0, tzinfo=UTC)
INTERFAZ = (
    Path(__file__).resolve().parent.parent / "src" / "etlmaster" / "interfaz.html"
).read_text(encoding="utf-8")

# Ventas: Online 2026 media 38 (40, 36); Tienda 2026 media 31 (30, 32 y
# un importe vacío); una fila de 2025 que el filtro deja fuera.
CSV_VENTAS = (
    b"canal,anio,importe\n"
    b"Online,2026,40\nOnline,2026,36\nOnline,2025,10\n"
    b"Tienda,2026,30\nTienda,2026,32\nTienda,2026,\n"
)


class MotorRSinR:
    """Motor R ausente: comparar avisa en llano y el resto sigue."""

    def estado(self):
        return {"disponible": False, "estado": "no_encontrado"}

    def comparar_grupos(self, tabla, columna_grupo, columna_valor, grupo_a, grupo_b):
        raise ValueError(
            "R no encontrado en este equipo, así que esta pieza no se "
            "puede contrastar. El resto del banco y el dashboard "
            "funcionan perfectos sin R."
        )


class MotorRSimulado:
    """Motor R de mentira con contraste fijo, para el camino con R."""

    def estado(self):
        return {"disponible": True, "estado": "listo"}

    def comparar_grupos(self, tabla, columna_grupo, columna_valor, grupo_a, grupo_b):
        return {
            "intervalo_min": 1.5,
            "intervalo_max": 12.5,
            "p_valor": 0.04,
            "p_valor_mann_whitney": 0.06,
            "shapiro_a": 0.5,
            "shapiro_b": 0.01,
        }


@pytest.fixture
def servicio(tmp_path: Path):
    repo = crear_repositorio(f"sqlite:///{tmp_path / 'prueba.db'}")
    yield Servicio(repo, reloj=lambda: AHORA, motor_r=MotorRSinR())
    repo.cerrar()


def _proyecto_con_salida(servicio: Servicio, csv: bytes = CSV_VENTAS) -> tuple[str, str]:
    proyecto = servicio.crear_proyecto("Ventas")
    sufijo = proyecto["id"][:8]
    servicio.subir_fuente(proyecto["id"], "ventas.csv", csv)
    flujo = servicio.obtener_flujo(proyecto["id"])
    fuente = next(n for n in flujo["nodos"] if n["tipo"] == "fuente")
    nodos = list(flujo["nodos"]) + [
        {
            "id": f"salida-{sufijo}",
            "tipo": "salida",
            "accion": None,
            "fuente_id": None,
            "nombre": "ventas limpias",
            "parametros": {},
            "x": 600,
            "y": 40,
        }
    ]
    servicio.guardar_flujo(
        proyecto["id"],
        nodos,
        [
            {
                "id": f"c-{sufijo}",
                "origen_id": fuente["id"],
                "destino_id": f"salida-{sufijo}",
                "salida": "correcta",
                "puerto": 0,
            }
        ],
    )
    servicio.ejecutar_transformacion(proyecto["id"])
    salida = servicio.listar_salidas(proyecto["id"])[0]
    return proyecto["id"], salida["id"]


def _piezas_ventas(salida_id: str) -> tuple[list[dict], list[dict]]:
    piezas = [
        {
            "id": "e1",
            "tipo": "elegir_tabla",
            "nombre": "ventas limpias",
            "parametros": {"salida_id": salida_id},
            "x": 20,
            "y": 20,
        },
        {
            "id": "f1",
            "tipo": "filtrar",
            "nombre": "Filtrar: 2026",
            "parametros": {"columna": "anio", "operador": "igual", "valor": "2026"},
            "x": 260,
            "y": 20,
        },
        {
            "id": "a1",
            "tipo": "agrupar_resumir",
            "nombre": "Agrupar por canal",
            "parametros": {
                "agrupar": "canal",
                "medida": "media",
                "campo_medida": "importe",
            },
            "x": 500,
            "y": 20,
        },
        {
            "id": "g1",
            "tipo": "grafico",
            "nombre": "Gráfico de barras",
            "parametros": {
                "tipo_grafico": "barras",
                "columna_x": "canal",
                "columna_y": "media de importe",
            },
            "x": 500,
            "y": 190,
        },
        {
            "id": "cmp1",
            "tipo": "comparar_grupos",
            "nombre": "Comparar grupos",
            "parametros": {
                "columna_grupo": "canal",
                "columna_valor": "importe",
                "grupo_a": "Tienda",
                "grupo_b": "Online",
            },
            "x": 260,
            "y": 190,
        },
        {
            "id": "t1",
            "tipo": "texto_huecos",
            "nombre": "Texto con huecos",
            "parametros": {
                "plantilla": "Online supera a Tienda en un {x} %.",
                "huecos": [{"nombre": "x", "campo": "diferencia_porcentual", "origen_id": "cmp1"}],
            },
            "x": 20,
            "y": 190,
        },
    ]
    cables = [
        {
            "id": "k1",
            "origen_id": "e1",
            "destino_id": "f1",
            "puerto_origen": "tabla",
            "puerto_destino": "tabla",
        },
        {
            "id": "k2",
            "origen_id": "f1",
            "destino_id": "a1",
            "puerto_origen": "tabla",
            "puerto_destino": "tabla",
        },
        {
            "id": "k3",
            "origen_id": "a1",
            "destino_id": "g1",
            "puerto_origen": "tabla",
            "puerto_destino": "tabla",
        },
        {
            "id": "k4",
            "origen_id": "f1",
            "destino_id": "cmp1",
            "puerto_origen": "tabla",
            "puerto_destino": "tabla",
        },
        {
            "id": "k5",
            "origen_id": "cmp1",
            "destino_id": "t1",
            "puerto_origen": "cifra",
            "puerto_destino": "cifra",
        },
    ]
    return piezas, cables


def _estados(banco: dict) -> dict[str, str]:
    return {pieza["id"]: pieza["estado"]["codigo"] for pieza in banco["piezas"]}


def test_sin_salidas_estado_vacio_en_llano(servicio: Servicio) -> None:
    proyecto = servicio.crear_proyecto("Vacío")
    banco = servicio.obtener_banco(proyecto["id"])
    assert banco["sin_salidas"] is True
    assert "Primero hacen falta salidas" in banco["mensaje_vacio"]
    assert banco["piezas"] == []  # nada precargado
    ids = [pieza["id"] for pieza in banco["catalogo"]]
    assert len(ids) == 49  # 14 originales + palabras/ROC + 33 fase 2 (30 + 3 comodines)
    for original in (
        "elegir_tabla", "filtrar", "agrupar_resumir", "descriptivos",
        "frecuencias", "comparar_grupos", "contingencia", "correlacion",
        "regresion", "serie_temporal", "grafico_investigacion",
        "mi_codigo_r", "grafico", "texto_huecos",
    ):
        assert original in ids


def test_migracion_0011_idempotente_y_compatible(tmp_path: Path) -> None:
    motor = create_engine(f"sqlite:///{tmp_path / 'migracion.db'}")
    aplicar_migraciones(motor)
    tablas = set(inspect(motor).get_table_names())
    assert {
        "analisis_piezas",
        "analisis_conexiones",
        "analisis_resultados",
        "analisis_componentes",
    } <= tablas
    with motor.connect() as conexion:
        version = conexion.execute(text("SELECT version_num FROM alembic_version")).scalar()
    assert version == "0014"
    # Segunda pasada: idempotente, sin tocar nada.
    aplicar_migraciones(motor)
    motor.dispose()


def test_grafo_puertos_tipados_y_ciclos() -> None:
    piezas = [
        PiezaBanco("g", "p", "grafico", "Gráfico"),
        PiezaBanco("f", "p", "filtrar", "Filtrar"),
    ]
    with pytest.raises(ValueError, match="no produce tabla"):
        validar_grafo(piezas, [CableBanco("c", "p", "g", "f", "tabla", "tabla")])
    piezas = [
        PiezaBanco("a", "p", "filtrar", "A"),
        PiezaBanco("b", "p", "filtrar", "B"),
    ]
    with pytest.raises(ValueError, match="círculo"):
        validar_grafo(
            piezas,
            [CableBanco("c1", "p", "a", "b"), CableBanco("c2", "p", "b", "a")],
        )
    # El catálogo es datos extensibles con puertos tipados.
    for entrada in CATALOGO_PIEZAS:
        for puerto in entrada["entradas"] + entrada["salidas"]:
            assert puerto["tipo"] in ("tabla", "cifra", "grafico", "texto")


def test_construccion_ventas_en_vivo_e_inspeccion_reconciliada(
    servicio: Servicio,
) -> None:
    proyecto_id, salida_id = _proyecto_con_salida(servicio)
    piezas, cables = _piezas_ventas(salida_id)
    banco = servicio.guardar_banco(proyecto_id, piezas, cables)
    estados = _estados(banco)
    # Baratas en vivo al guardar; la cara espera a ejecutar.
    assert estados["e1"] == estados["f1"] == estados["a1"] == estados["g1"] == "al_dia"
    assert estados["cmp1"] == "desactualizada"
    assert estados["t1"] == "desactualizada"

    agrupar = servicio.inspeccionar_banco(proyecto_id, pieza_id="a1")
    assert agrupar["tabla"]["filas"] == [
        {"canal": "Online", "media de importe": 38, "filas": 2},
        {"canal": "Tienda", "media de importe": 31, "filas": 2},
    ]
    # Reconciliación: entraron 5 = usadas 4 + ausentes 1; salieron 2 grupos.
    assert agrupar["filas_entrada"] == 5
    assert agrupar["filas_usadas"] + agrupar["ausentes"] == 5
    assert agrupar["total_filas_tabla"] == agrupar["filas_salida"] == 2
    assert any("1 tiene «importe» vacío" in aviso for aviso in agrupar["avisos"])

    cable = servicio.inspeccionar_banco(proyecto_id, cable_id="k2")
    assert cable["total_filas_tabla"] == 5  # lo que pasa de Filtrar a Agrupar
    assert "Datos que pasan de" in cable["titulo"]

    grafico = servicio.inspeccionar_banco(proyecto_id, pieza_id="g1")
    assert grafico["grafico"]["tipo"] == "barras"
    assert grafico["grafico"]["puntos"] == [
        {"x": "Online", "y": 38},
        {"x": "Tienda", "y": 31},
    ]
    # Tabla exacta junto al gráfico: los mismos puntos dibujados.
    assert grafico["tabla"]["filas"] == [
        {"canal": "Online", "media de importe": 38},
        {"canal": "Tienda", "media de importe": 31},
    ]


def test_cada_pieza_medidas_graficos_y_texto(servicio: Servicio) -> None:
    proyecto_id, salida_id = _proyecto_con_salida(servicio)
    piezas, cables = _piezas_ventas(salida_id)
    for medida, esperado in (
        ("total", [76, 62]),
        ("mediana", [38, 31]),
        ("cuenta", [2, 3]),
    ):
        piezas[2]["parametros"]["medida"] = medida
        servicio.guardar_banco(proyecto_id, piezas, cables)
        filas = servicio.inspeccionar_banco(proyecto_id, pieza_id="a1")["tabla"]["filas"]
        columna = [clave for clave in filas[0] if clave not in ("canal", "filas")][0]
        assert [fila[columna] for fila in filas] == esperado
    piezas[2]["parametros"]["medida"] = "media"
    for tipo_grafico in ("linea", "dispersion"):
        piezas[3]["parametros"] = {
            "tipo_grafico": tipo_grafico,
            "columna_x": "media de importe" if tipo_grafico == "dispersion" else "canal",
            "columna_y": "filas",
        }
        servicio.guardar_banco(proyecto_id, piezas, cables)
        grafico = servicio.inspeccionar_banco(proyecto_id, pieza_id="g1")
        assert grafico["grafico"]["tipo"] == tipo_grafico
        assert len(grafico["grafico"]["puntos"]) == 2


def test_ejecutar_hasta_aqui_sin_r_fallo_aislado(servicio: Servicio) -> None:
    proyecto_id, salida_id = _proyecto_con_salida(servicio)
    piezas, cables = _piezas_ventas(salida_id)
    servicio.guardar_banco(proyecto_id, piezas, cables)
    banco = servicio.ejecutar_banco(proyecto_id, hasta_pieza_id="cmp1")
    assert banco["ejecucion"]["errores"][0]["pieza_id"] == "cmp1"
    estados = _estados(banco)
    assert estados["cmp1"] == "error"
    # Aislado: el resto del banco sigue al día sin R.
    assert estados["a1"] == estados["g1"] == "al_dia"
    comparar = servicio.inspeccionar_banco(proyecto_id, pieza_id="cmp1")
    assert "R no encontrado" in comparar["avisos"][0]
    assert comparar["filas_usadas"] == 4
    assert comparar["ausentes"] == 1
    assert any("no prueba que el grupo cause" in s for s in comparar["supuestos"])
    assert comparar["cifra"]["diferencia"] == 7
    assert "p_valor" not in comparar["cifra"]  # sin R no hay contraste inventado


def test_comparar_con_r_supuestos_y_texto(servicio: Servicio) -> None:
    servicio.motor_r = MotorRSimulado()
    proyecto_id, salida_id = _proyecto_con_salida(servicio)
    piezas, cables = _piezas_ventas(salida_id)
    servicio.guardar_banco(proyecto_id, piezas, cables)
    banco = servicio.ejecutar_banco(proyecto_id)
    assert _estados(banco)["cmp1"] == "al_dia"
    assert _estados(banco)["t1"] == "al_dia"
    comparar = servicio.inspeccionar_banco(proyecto_id, pieza_id="cmp1")
    assert comparar["cifra"]["p_valor"] == 0.04
    assert any("no es un veredicto" in s for s in comparar["supuestos"])
    assert any("Intervalo de confianza" in s for s in comparar["supuestos"])
    assert any("no parece de campana" in a for a in comparar["avisos"])
    texto = servicio.inspeccionar_banco(proyecto_id, pieza_id="t1")
    assert texto["texto"] == "Online supera a Tienda en un 22,58 %."


def test_desactualizada_al_cambiar_entrada(servicio: Servicio) -> None:
    servicio.motor_r = MotorRSimulado()
    proyecto_id, salida_id = _proyecto_con_salida(servicio)
    piezas, cables = _piezas_ventas(salida_id)
    servicio.guardar_banco(proyecto_id, piezas, cables)
    servicio.ejecutar_banco(proyecto_id, hasta_pieza_id="cmp1")
    assert _estados(servicio.obtener_banco(proyecto_id))["cmp1"] == "al_dia"
    # Cambiar el filtro cambia la huella encadenada de comparar.
    piezas[1]["parametros"]["valor"] = "2025"
    banco = servicio.guardar_banco(proyecto_id, piezas, cables)
    assert _estados(banco)["cmp1"] == "desactualizada"
    inspeccion = servicio.inspeccionar_banco(proyecto_id, pieza_id="cmp1")
    assert inspeccion["antiguo"] is True
    assert any("resultado anterior guardado" in a for a in inspeccion["avisos"])
    # Las baratas se recalculan en vivo con la entrada nueva.
    assert _estados(banco)["f1"] == "al_dia"


def test_componente_guardado_e_insertado(servicio: Servicio) -> None:
    proyecto_id, salida_id = _proyecto_con_salida(servicio)
    piezas, cables = _piezas_ventas(salida_id)
    servicio.guardar_banco(proyecto_id, piezas, cables)
    banco = servicio.guardar_componente_banco(
        proyecto_id, "mi análisis mensual", hasta_pieza_id="g1"
    )
    assert banco["componentes"][0]["nombre"] == "mi análisis mensual"
    assert banco["componentes"][0]["num_piezas"] == 4  # g1 y sus ancestros
    componente_id = banco["componentes"][0]["id"]
    banco = servicio.insertar_componente_banco(proyecto_id, componente_id)
    assert len(banco["piezas"]) == 10
    insertadas = [p for p in banco["piezas"] if p["id"] not in {x["id"] for x in piezas}]
    assert len(insertadas) == 4
    assert all(p["estado"]["codigo"] == "al_dia" for p in insertadas)


def test_codigo_r_visible_por_pieza(servicio: Servicio) -> None:
    proyecto_id, salida_id = _proyecto_con_salida(servicio)
    piezas, cables = _piezas_ventas(salida_id)
    servicio.guardar_banco(proyecto_id, piezas, cables)
    for pieza_id, fragmento in (
        ("e1", "read.csv"),
        ("f1", "quedan <-"),
        ("a1", "aggregate"),
        ("cmp1", "t.test(b, a, var.equal = FALSE)"),
        ("g1", "barplot"),
        ("t1", "sprintf"),
    ):
        datos = servicio.codigo_r_banco(proyecto_id, pieza_id)
        assert fragmento in datos["codigo"]
        assert "código generado v3" in datos["codigo"]
        assert "library(" not in datos["codigo"]  # R base, sin paquetes
    # También directo desde el catálogo, sin servicio.
    assert "wilcox.test" in codigo_r_pieza(
        PiezaBanco("c", "p", "comparar_grupos", "Comparar", {"columna_grupo": "canal"})
    )


def test_exportar_importar_con_banco_version_3(servicio: Servicio) -> None:
    proyecto_id, salida_id = _proyecto_con_salida(servicio)
    piezas, cables = _piezas_ventas(salida_id)
    servicio.guardar_banco(proyecto_id, piezas, cables)
    servicio.guardar_componente_banco(proyecto_id, "mi análisis mensual")
    datos, _nombre, _mime = servicio.exportar_proyecto(proyecto_id, con_datos=True)
    archivo = json.loads(datos)
    assert archivo["version"] == 3
    assert len(archivo["banco"]["piezas"]) == 6
    assert servicio.revisar_importacion(datos)["num_piezas_banco"] == 6
    importado = servicio.importar_proyecto(datos)
    banco = servicio.obtener_banco(importado["id"])
    assert len(banco["piezas"]) == 6
    assert banco["componentes"][0]["nombre"] == "mi análisis mensual"
    # Sin ejecutar la salida importada, elegir queda desactualizada en
    # llano, nunca con cifras viejas como actuales.
    elegir = next(p for p in banco["piezas"] if p["tipo"] == "elegir_tabla")
    assert elegir["estado"]["codigo"] == "desactualizada"
    # Sin banco, el formato sigue siendo el de siempre (versión 1).
    otro_id, _ = _proyecto_con_salida(servicio)
    datos_sin, _n, _m = servicio.exportar_proyecto(otro_id)
    assert json.loads(datos_sin)["version"] == 1
    assert "banco" not in json.loads(datos_sin)


def test_api_banco_e_interfaz(servicio: Servicio) -> None:
    cliente = TestClient(crear_app(servicio))
    proyecto_id, salida_id = _proyecto_con_salida(servicio)
    piezas, cables = _piezas_ventas(salida_id)
    respuesta = cliente.put(
        f"/api/proyectos/{proyecto_id}/banco",
        json={"piezas": piezas, "cables": cables},
    )
    assert respuesta.status_code == 200, respuesta.text
    respuesta = cliente.get(
        f"/api/proyectos/{proyecto_id}/banco/inspeccion", params={"pieza_id": "a1"}
    )
    assert respuesta.json()["total_filas_tabla"] == 2
    respuesta = cliente.post(
        f"/api/proyectos/{proyecto_id}/banco/ejecutar",
        json={"hasta_pieza_id": "g1"},
    )
    assert respuesta.status_code == 200
    respuesta = cliente.get(f"/api/proyectos/{proyecto_id}/banco/piezas/a1/codigo-r")
    assert "aggregate" in respuesta.json()["codigo"]
    # Interfaz: banco justo debajo de las salidas. Debajo del banco
    # no queda nada (0.10.64): Informes vive en su pestaña 5.
    # El botón de enviar a dashboard llegó en 0.10.43.
    posicion_salidas = INTERFAZ.index('id="lista-salidas"')
    posicion_banco = INTERFAZ.index('id="seccion-banco"')
    assert posicion_salidas < posicion_banco
    assert 'id="seccion-informes-salida"' not in INTERFAZ
    assert "Construye tu resultado paso a paso" in INTERFAZ
    assert "Datos que pasan aquí" in INTERFAZ
    assert "Ver código R de esta pieza" in INTERFAZ
    assert "Enviar a dashboard" in INTERFAZ
