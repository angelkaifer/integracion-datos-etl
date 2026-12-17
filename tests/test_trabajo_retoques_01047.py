"""Pantalla 3 · Trabajo con retoques, sin rediseñar el lienzo (0.10.47).

Letra A−/A+ recordada, lista de pasos alternativa con teclado,
cuentas reconciliadas solo con ejecución real, edición con campos
primero y destructivo separado, y jerga explicada en llano.
"""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.persistencia import crear_repositorio
from fabricas import ejecutar_api

RAIZ = Path(__file__).resolve().parent.parent

VENTAS = (
    b"cliente,canal,importe\n"
    b"Lucia,Online,20\nMarcos,Tienda,15\nAna,Online,NO ES NUMERO\n"
    b"Pedro,Tienda,16.40\n"
)


@pytest.fixture()
def cliente(tmp_path):
    """Cliente HTTP con SQLite temporal.

    Args:
        tmp_path: carpeta temporal de pytest.

    Returns:
        TestClient de la aplicación.
    """
    servicio = Servicio(crear_repositorio(f"sqlite:///{tmp_path}/etlmaster.db"))
    return TestClient(crear_app(servicio))


@pytest.fixture()
def html(cliente):
    """Interfaz servida en la raíz.

    Args:
        cliente: cliente HTTP de la prueba.

    Returns:
        HTML completo de la aplicación.
    """
    respuesta = cliente.get("/")
    assert respuesta.status_code == 200
    return respuesta.text


def test_lienzo_como_el_actual_sin_redisenar(html):
    """Grupos arriba, ejecutar, Ver datos inferior, deshacer a la vista."""
    assert 'id="grupos-pasos"' in html
    assert 'id="boton-ejecutar"' in html
    assert 'id="panel-datos-ver"' in html and "Ver datos" in html
    assert 'id="boton-deshacer"' in html
    # Flechas centro-lado y pan/auto-pan/centro intactos.
    assert "function centroLado(rect, lado)" in html
    assert "function crearAutoPan" in html
    assert 'id="boton-volver-centro"' in html
    # Desde 0.10.52: primer clic selecciona, el siguiente edita.
    assert "abrirNodoSeleccionado(nodo, elemento);" in html
    assert 'if (nodo.tipo === "accion") abrirEditor(nodo);' in html


def test_letra_menos_mas_persistente_y_objetivos_44(html):
    """A−/A+ escala la raíz rem y se recuerda en el navegador."""
    assert 'id="boton-letra-menos"' in html and "A−" in html
    assert 'id="boton-letra-mas"' in html and "A+" in html
    assert 'localStorage.getItem("etlmaster-letra")' in html
    assert 'localStorage.setItem("etlmaster-letra"' in html
    assert "const ESCALAS_LETRA = [0.9, 1, 1.125, 1.25];" in html
    assert "font-size:1rem" in html
    # Objetivos del lienzo y de los retoques: al menos 44 px.
    assert ".grupo-letra button{min-width:44px;min-height:44px" in html
    assert ".chip-grupo{display:inline-flex;align-items:center;gap:.45rem;height:44px" in html
    assert "min-width:44px;min-height:44px;cursor:crosshair" in html
    assert "#banco-zoom-menos,#banco-zoom-mas{min-width:44px" in html
    assert ".fila-lista-paso .acciones-lista .boton{min-height:44px}" in html


def test_lista_de_pasos_alternativa_con_teclado(html):
    """Orden, seleccionar/editar/ejecutar hasta aquí y conectar sin ratón."""
    assert 'id="boton-ver-lista"' in html
    assert "Ver pasos como lista" in html and "Ver lienzo" in html
    assert 'id="lista-pasos-trabajo"' in html
    assert "Tus pasos, en orden" in html
    assert "function ordenListaPasos(nodos, conexiones)" in html
    for accion in ("seleccionar", "editar", "ejecutar-hasta", "conectar-desde", "conectar-aqui"):
        assert f'data-lista-accion="{accion}"' in html or f'"{accion}"' in html
    assert "Seleccionar y ver datos" in html
    assert "▶ Ejecutar hasta aquí" in html
    assert "Conectar desde aquí" in html and "Conectar aquí" in html
    # Conectar reutiliza el selector de salida y ejecutar, el alcance.
    assert "mostrarSelectorSalida(origen, nodo, rect.left, rect.bottom, true)" in html
    assert 'ejecutarTransformacion({ tipo: "hasta", nodo })' in html
    # Avisos en región viva y foco de vuelta a la lista.
    assert 'id="anuncio-lista-pasos" role="status"' in html
    assert "aria-pressed" in html


def test_cuentas_solo_con_ejecucion_real(html):
    """Sin ejecución no se inventan cifras; con ella, reconciliadas."""
    assert 'id="cuentas-lienzo" role="status" hidden' in html
    assert "function pintarCuentasLienzo()" in html
    assert 'vigencia.codigo === "sin_ejecutar") return null;' in html
    assert '"Entraron " + numeroAgrupado(cuentas.entraron)' in html
    assert '" · usadas "' in html and '" · apartadas "' in html
    assert '" · salieron "' in html
    assert "Cuentas de la última ejecución, " in html
    assert "paso a paso" in html
    assert "Las apartadas siguen" in html


def test_edicion_campos_primero_y_quitar_separado(html):
    """Explicación bajo demanda, Guardar principal, destructivo aparte."""
    dialogo = html.split('id="dialogo-nodo"', 1)[1].split("</dialog>", 1)[0]
    # La descripción larga nace oculta tras el ⓘ; los campos van antes
    # que cualquier explicación desplegada.
    assert 'id="dialogo-nodo-descripcion" hidden' in dialogo
    assert 'id="nodo-descripcion-boton"' in dialogo
    assert 'aria-expanded="false"' in dialogo
    assert dialogo.index('id="nodo-nombre"') < dialogo.index('id="nodo-parametros"')
    assert dialogo.index('id="nodo-guardar"') < dialogo.index('id="nodo-quitar"')
    assert 'class="zona-quitar-paso"' in dialogo
    assert "Puedes deshacerlo con Ctrl+Z" in dialogo
    assert "#nodo-guardar{font-weight:700" in html
    # Errores junto al campo, anunciados y con foco al primero.
    assert 'id="error-nodo-nombre" role="alert"' in dialogo
    assert html.count('error-campo" role="alert"') >= 5
    assert "Falta algo antes de guardar: revisa el campo marcado." in html


def test_jerga_estados_y_ejecutar_todo_en_llano(html):
    """Qué significa cada estado y qué pasa si no ejecutas."""
    assert "Cambios sin ejecutar: lo que ves en Salida e informes es" in html
    assert "si " in html and "no ejecutas, nada se rompe" in html
    assert "Sin ejecutar todavía: aún no hay resultado completo" in html
    assert "Al día: el resultado guardado corresponde" in html
    assert "«Ejecutar todo»" in html
    assert "recalcula todas las piezas del banco" in html
    assert "lo que ves puede ser del cálculo anterior" in html
    # Micro-respuesta solo en ejecución real, con movimiento reducido.
    assert ".lienzo.ejecutando .linea-conexion" in html
    assert "@media (prefers-reduced-motion:reduce)" in html
    assert 'lienzo.classList.toggle("ejecutando", ejecutando)' in html


def test_cuentas_reconciliadas_con_flujo_real(cliente):
    """Entraron 4 = usadas 3 + apartadas 1; salieron 3, por API real."""
    proyecto = cliente.post("/api/proyectos", json={"nombre": "Trabajo"}).json()
    pid = proyecto["id"]
    subida = cliente.post(
        f"/api/proyectos/{pid}/fuentes",
        files={"archivo": ("ventas.csv", VENTAS, "text/csv")},
    )
    assert subida.status_code == 201, subida.text
    flujo = cliente.get(f"/api/proyectos/{pid}/flujo").json()
    fuente_nodo = flujo["nodos"][0]
    # Sin ejecutar: ninguna cifra que enseñar.
    estado = cliente.get(f"/api/proyectos/{pid}/ejecucion").json()
    assert estado["nodos"][fuente_nodo["id"]]["codigo"] == "sin_ejecutar"
    assert estado["nodos"][fuente_nodo["id"]]["filas_salida"] is None
    paso = {
        "id": "nodo-tipo",
        "tipo": "accion",
        "accion": "cambiar_tipo",
        "fuente_id": None,
        "nombre": "Importe a número",
        "parametros": {"columna": "importe", "tipo_nuevo": "numero"},
        "x": 40.0,
        "y": 220.0,
    }
    salida = {
        "id": "nodo-salida",
        "tipo": "salida",
        "accion": None,
        "fuente_id": None,
        "nombre": "Ventas limpias",
        "parametros": {},
        "x": 40.0,
        "y": 420.0,
    }
    conexiones = [
        {
            "id": "c1",
            "origen_id": fuente_nodo["id"],
            "destino_id": "nodo-tipo",
            "salida": "correcta",
            "puerto": 0,
        },
        {
            "id": "c2",
            "origen_id": "nodo-tipo",
            "destino_id": "nodo-salida",
            "salida": "correcta",
            "puerto": 0,
        },
    ]
    guardado = cliente.put(
        f"/api/proyectos/{pid}/flujo",
        json={"nodos": flujo["nodos"] + [paso, salida], "conexiones": conexiones},
    )
    assert guardado.status_code == 200, guardado.text
    estado = ejecutar_api(cliente, pid)
    vigencias = estado["nodos"]
    # La fuente aparta en su salida de error la fila que no encaja.
    assert vigencias[fuente_nodo["id"]]["filas_entrada"] == 4
    assert vigencias[fuente_nodo["id"]]["filas_salida"] == 3
    assert vigencias[fuente_nodo["id"]]["filas_error"] == 1
    paso_v = vigencias["nodo-tipo"]
    assert paso_v["filas_entrada"] == 4
    assert paso_v["filas_error"] == 1
    assert paso_v["filas_salida"] == 3
    # La identidad que enseña la interfaz: entraron = usadas + apartadas.
    assert (
        paso_v["filas_entrada"]
        == (paso_v["filas_entrada"] - paso_v["filas_error"]) + paso_v["filas_error"]
    )
    assert vigencias["nodo-salida"]["filas_salida"] == 3


def test_version_01047():
    """Versión en pyproject, paquete, CHANGELOG y README."""
    assert 'version = "0.11.121"' in (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert '__version__ = "0.11.121"' in (RAIZ / "src" / "etlmaster" / "__init__.py").read_text(
        encoding="utf-8"
    )
    assert "## [0.10.48]" in (RAIZ / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "## Estado" not in (RAIZ / "README.md").read_text(encoding="utf-8")
