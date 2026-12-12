"""Pruebas de «sin rastro tras el aviso» (0.9.4).

Corrección de Angel: «si no pasan no pasaron ya esta olvidalas no las
menciones mas». El aviso de 10 segundos es la única mención; tarjeta,
nodo, panel, actividad e informes no mencionan las filas que no
pasaron, no hay descarga de rechazadas y el panel cuenta solo las
filas que lleva la salida (caso QA: entraron 7, la salida lleva 5).
"""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.persistencia import crear_repositorio

HTML = (Path(__file__).parent.parent / "src" / "etlmaster" / "interfaz.html").read_text(
    encoding="utf-8"
)

# Caso exacto de QA: 7 filas, 2 malas, la salida lleva 5.
VENTAS_7 = (
    b"cliente,canal,importe,fecha\n"
    b"Ana,online,100.25,2026-01-05\n"
    b"Luis,tienda,200.50,2026-01-06\n"
    b"Marta,online,40.50,2026-01-07\n"
    b"Pedro,tienda,120,2026-01-08\n"
    b"Sofia,online,10,2026-01-09\n"
    b"Roto,online,NO ES NUMERO,2026-01-10\n"
    b"Fecha,tienda,10,31/02/2026\n"
)

PROHIBIDOS = (
    "no han pasado",
    "no ha pasado",
    "salida de error",
    "filas_apartadas",
    "apartadas",
    "descargar-apartadas",
    "registradas en la tarjeta",
    "registro permanente",
)


@pytest.fixture()
def servicio(tmp_path):
    """Servicio real con SQLite temporal.

    Args:
        tmp_path: carpeta temporal de pytest.

    Returns:
        Servicio listo para usar.
    """
    return Servicio(crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db"))


@pytest.fixture()
def cliente(servicio):
    """Cliente HTTP sobre el servicio de la prueba.

    Args:
        servicio: servicio con SQLite temporal.

    Returns:
        TestClient de la aplicación.
    """
    return TestClient(crear_app(servicio))


def _proyecto_7(servicio):
    """Proyecto fuente → salida directa, ejecutado: 7 entran, 5 pasan.

    Args:
        servicio: servicio de la prueba.

    Returns:
        Par (id de proyecto, salida listada).
    """
    proyecto = servicio.crear_proyecto("Ventas QA", "")
    servicio.subir_fuente(proyecto["id"], "ventas.csv", VENTAS_7)
    flujo = servicio.obtener_flujo(proyecto["id"])
    nodo_fuente = next(nodo for nodo in flujo["nodos"] if nodo["tipo"] == "fuente")
    servicio.guardar_flujo(
        proyecto["id"],
        [
            nodo_fuente,
            {
                "id": "salida-1",
                "tipo": "salida",
                "accion": None,
                "fuente_id": None,
                "nombre": "Salida 1",
                "parametros": {},
                "x": 700,
                "y": 40,
            },
        ],
        [
            {
                "id": "c1",
                "origen_id": nodo_fuente["id"],
                "destino_id": "salida-1",
                "salida": "correcta",
                "puerto": 0,
            }
        ],
    )
    servicio.ejecutar_transformacion(proyecto["id"])
    return proyecto["id"], servicio.listar_salidas(proyecto["id"])[0]


def _sin_menciones(obj):
    """Ningún texto prohibido en la estructura serializada.

    Args:
        obj: estructura JSON-able a revisar.
    """
    texto = json.dumps(obj, ensure_ascii=False)
    for prohibido in PROHIBIDOS:
        assert prohibido not in texto, prohibido


def test_panel_dice_5_no_7(servicio):
    """Regresión QA: entraron 7, la salida lleva 5 y el panel dice 5."""
    proyecto_id, salida = _proyecto_7(servicio)
    assert salida["num_filas"] == 5
    panel = servicio.resultado_salida(proyecto_id, salida["id"])
    assert panel["total"] == 5
    assert panel["total_general"] == 5
    assert panel["total_filas_error"] == 0
    assert panel["filas_error"] == []
    _sin_menciones(panel)
    _sin_menciones(salida)


def test_sin_rastro_tarjeta_actividad_informe_pdf(servicio, cliente):
    """Tras ejecutar: silencio en tarjeta, actividad, informe y PDF."""
    proyecto_id, salida = _proyecto_7(servicio)
    servicio.crear_informe(
        proyecto_id, "Ventas por canal", salida["id"], ["canal"], "sumar", "importe"
    )
    servicio.descargar_salida(proyecto_id, salida["id"], "csv")

    _sin_menciones(servicio.listar_salidas(proyecto_id))
    _sin_menciones(servicio.historial_proyecto(proyecto_id))
    informe = servicio.dashboard(proyecto_id)["informes"][0]
    assert informe["total"] == pytest.approx(471.25)
    _sin_menciones(informe)

    # Informes (captura 123): ni «resume solo las buenas» ni «quedan
    # fuera» en pantalla, PDF ni copia exportada; cifra completa.
    for prohibido in ("resume solo", "quedan fuera", "filas buenas"):
        assert prohibido not in json.dumps(informe, ensure_ascii=False)
    datos, _nombre, _mime = servicio.exportar_copia_informe(proyecto_id, informe["id"], "pdf")
    texto_pdf = datos.decode("cp1252", errors="ignore")
    for prohibido in (
        "no han pasado",
        "quedan fuera",
        "descargarlas aparte",
        "resume solo",
        "filas buenas",
    ):
        assert prohibido not in texto_pdf
    datos_csv, _n, _m = servicio.exportar_copia_informe(proyecto_id, informe["id"], "csv")
    assert "no han pasado" not in datos_csv.decode("utf-8-sig")

    # La descarga de rechazadas ya no existe.
    assert not hasattr(servicio, "descargar_apartadas_salida")
    respuesta = cliente.get(
        f"/api/proyectos/{proyecto_id}/salidas/{salida['id']}/descargar-apartadas"
    )
    assert respuesta.status_code in (404, 405)

    # Recargar (listar de nuevo) no resucita menciones.
    _sin_menciones(servicio.listar_salidas(proyecto_id))


def test_aviso_sigue_siendo_la_unica_mencion(servicio):
    """El informe del momento sigue existiendo para el aviso de 10 s."""
    proyecto_id, salida = _proyecto_7(servicio)
    respuesta = servicio.informe_no_encajan_salida(proyecto_id, salida["id"])
    assert respuesta["informe"]["filas"] == 2
    assert {c["columna"] for c in respuesta["informe"]["columnas"]} == {
        "importe",
        "fecha",
    }


def test_interfaz_sin_rastro_ni_texto_viejo():
    """Grep de interfaz: solo el aviso menciona las que no pasaron."""
    for prohibido in (
        "apartadas-salida",
        "pintarApartadasSalida",
        "descargar-apartadas",
        "Descargar las filas que no han pasado",
        "registradas en la tarjeta",
        "registro permanente",
        "filas_apartadas",
        "han ido a la salida de error",
    ):
        assert prohibido not in HTML, prohibido
    # El aviso se queda, sin prometer registro ni descarga.
    assert 'id="aviso-no-encajan"' in HTML
    # 0.10.33: Deshacer ya no arrastra a Trabajo; te quedas donde estás.
    assert "«Deshacer» quita esa conexión y te quedas aquí." in HTML
    assert "descárgalas con su motivo" not in HTML


def test_aviso_pequeno_menor_que_el_lienzo():
    """Aviso pequeño de verdad: acotado, sin tapar ni desbordar."""
    assert "width:min(320px,calc(100vw - 1.5rem))" in HTML
    assert "max-height:min(46dvh,340px)" in HTML
    assert "@media (max-width:480px)" in HTML
    assert "width:min(420px" not in HTML
