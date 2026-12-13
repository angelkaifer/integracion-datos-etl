"""Testeo 4 (0.10.60): paso de errores y «Cambiar valores».

Angel pidió un paso tipo Write-To-Log / «No hace nada» de Spoon, con
su Error Handling, para visualizar las filas con errores y poder
mandarlas a una exportación; y sustituir el «Modificar un único
valor» (nefasto) por «Cambiar valores», eligiendo columna, fila o
celda viendo la tabla. Datos sintéticos.
"""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.dominio import Conexion, Nodo
from etlmaster.flujo import ejecutar_flujo
from etlmaster.nodos import accion_por_id, catalogo_menu, ejecutar_accion
from etlmaster.persistencia import crear_repositorio
from fabricas import hacer_tabla

RAIZ = Path(__file__).resolve().parent.parent
INTERFAZ = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")


def _ventas():
    return hacer_tabla(
        [("codigo", "texto"), ("precio", "numero")],
        [
            {"codigo": "A-123", "precio": "10,00"},
            {"codigo": "B-200", "precio": "NO ES UN NÚMERO"},
            {"codigo": "C-300", "precio": "30,00"},
            {"codigo": "D-400", "precio": "OTRO MALO"},
        ],
    )


def _nodo(id_, tipo, accion, nombre, fuente_id=None):
    return Nodo(id_, "p", tipo, accion, fuente_id, nombre, {}, 0, 0)


# --- A. Ver filas con errores -------------------------------------------


def test_catalogo_ver_filas_con_errores_descubrible():
    accion = accion_por_id("ver_filas_con_errores")
    assert accion["nombre"] == "Ver filas con errores"
    assert accion["grupo"] == "Limpiar"
    assert accion["subgrupo"] == "Filas"
    assert accion["max_entradas"] == 12
    assert "write to log" in accion["sinonimos"]
    assert "Dirigir errores a" in accion["descripcion"]
    assert "sin dejar rastro" in accion["descripcion"]
    menu = catalogo_menu()
    assert [len(g["acciones"]) for g in menu] == [15, 9, 33]
    limpiar = [a["id"] for a in menu[0]["acciones"]]
    assert limpiar.index("ver_filas_con_errores") == (limpiar.index("quitar_filas_con_errores") + 1)


def test_errores_dirigidos_se_ven_con_motivo_y_llegan_a_salida():
    nodos = [
        _nodo("f", "fuente", None, "Ventas", fuente_id="f1"),
        _nodo("v", "accion", "ver_filas_con_errores", "Ver filas con errores"),
        _nodo("s", "salida", None, "Errores para corregir"),
        _nodo("ok", "salida", None, "Ventas buenas"),
    ]
    conexiones = [
        Conexion("c1", "p", "f", "v", "error", 0),
        Conexion("c2", "p", "v", "s", "correcta", 0),
        Conexion("c3", "p", "f", "ok", "correcta", 0),
    ]
    r = ejecutar_flujo(nodos, conexiones, {"f1": _ventas()})
    # Cuentas reconciliadas: entraron 4 = 2 correctas + 2 dirigidas.
    assert len(r["ok"].tabla.filas) == 2
    assert len(r["v"].tabla.filas) == 2
    assert len(r["ok"].tabla.filas) + len(r["v"].tabla.filas) == 4
    assert [c.nombre for c in r["v"].tabla.columnas] == [
        "codigo",
        "precio",
        "motivo del error",
    ]
    assert [f["codigo"] for f in r["v"].tabla.filas] == ["B-200", "D-400"]
    assert all("precio" in f["motivo del error"] for f in r["v"].tabla.filas)
    # Tal cual, sin juzgar otra vez: no vuelve a apartarlas.
    assert r["v"].filas_error == ()
    assert r["v"].errores_previos == 0
    assert "entraron 2 filas de 1 paso y salen 2" in r["v"].avisos[0]
    # La salida recibe lo mismo, exportable como cualquier tabla.
    assert r["s"].tabla.filas == r["v"].tabla.filas
    assert r["s"].filas_error == ()


def test_sin_recoger_errores_todo_sigue_como_antes():
    nodos = [
        _nodo("f", "fuente", None, "Ventas", fuente_id="f1"),
        _nodo("s", "salida", None, "Ventas buenas"),
    ]
    conexiones = [Conexion("c1", "p", "f", "s", "correcta", 0)]
    r = ejecutar_flujo(nodos, conexiones, {"f1": _ventas()})
    assert [f["codigo"] for f in r["s"].tabla.filas] == ["A-123", "C-300"]
    assert len(r["s"].filas_error) == 2


def test_varios_pasos_dirigidos_se_juntan_uno_debajo_de_otro():
    otra = hacer_tabla(
        [("codigo", "texto"), ("extra", "texto")],
        [{"codigo": "X-1", "extra": "algo"}],
    )
    con_motivo_1 = hacer_tabla(
        [("codigo", "texto"), ("precio", "numero"), ("motivo del error", "texto")],
        [{"codigo": "B-200", "precio": "MALO", "motivo del error": "precio no es número"}],
    )
    con_motivo_2 = hacer_tabla(
        [("codigo", "texto"), ("extra", "texto"), ("motivo del error", "texto")],
        [{"codigo": "X-1", "extra": "algo", "motivo del error": "otro motivo"}],
    )
    r = ejecutar_accion("ver_filas_con_errores", {}, [con_motivo_1, con_motivo_2])
    assert [c.nombre for c in r.tabla.columnas] == [
        "codigo",
        "precio",
        "motivo del error",
        "extra",
    ]
    assert len(r.tabla.filas) == 2
    assert r.tabla.filas[1]["precio"] is None
    assert "entraron 2 filas de 2 pasos y salen 2" in r.avisos[0]
    assert otra.filas  # la tabla de partida no se toca


def test_ver_sin_errores_sale_vacio_y_lo_dice():
    vacia = hacer_tabla([("codigo", "texto"), ("motivo del error", "texto")], [])
    r = ejecutar_accion("ver_filas_con_errores", {}, [vacia])
    assert r.tabla.filas == ()
    assert "No ha llegado ninguna fila con errores: salen 0" in r.avisos[0]


def test_previa_de_ver_ensena_las_apartadas_con_motivo(tmp_path):
    cliente = TestClient(crear_app(Servicio(crear_repositorio(f"sqlite:///{tmp_path}/e.db"))))
    pid = cliente.post("/api/proyectos", json={"nombre": "Errores"}).json()["id"]
    cliente.post(
        f"/api/proyectos/{pid}/fuentes",
        files={
            "archivo": (
                "ventas.csv",
                b"codigo,precio\nA-123,10\nB-200,MALO\nC-300,30\n",
                "text/csv",
            )
        },
    )
    flujo = cliente.get(f"/api/proyectos/{pid}/flujo").json()
    fuente = next(n for n in flujo["nodos"] if n["tipo"] == "fuente")
    respuesta = cliente.post(
        f"/api/proyectos/{pid}/nodos/previa-impacto",
        json={
            "accion": "ver_filas_con_errores",
            "parametros": {},
            "entradas": [fuente["id"]],
        },
    )
    assert respuesta.status_code == 200, respuesta.text
    previa = respuesta.json()
    assert previa["filas_antes"] == 1
    assert previa["filas_despues"] == 1
    assert "motivo del error" in previa["columnas_despues"]


def test_interfaz_dirigir_errores_descubrible():
    assert "Dirigir errores a…" in INTERFAZ
    assert "abrirMenuDirigirErrores" in INTERFAZ
    assert "Crear «Ver filas con errores» y dirigirlos ahí" in INTERFAZ
    assert "con su motivo en una columna final" in INTERFAZ
    assert "sin dejar rastro tras el aviso" in INTERFAZ


# --- B. Cambiar valores --------------------------------------------------


def test_catalogo_cambiar_valores_sustituye_al_antiguo():
    accion = accion_por_id("modificar_unico_valor")
    assert accion["nombre"] == "Cambiar valores"
    assert "cambiar valores" in accion["sinonimos"]
    assert "modificar un unico valor" in accion["sinonimos"]
    tipos = {p["clave"]: p["tipo"] for p in accion["parametros"]}
    assert tipos["cambios"] == "cambios"


def test_varios_cambios_en_un_paso_con_cuentas():
    tabla = _ventas()
    r = ejecutar_accion(
        "modificar_unico_valor",
        {
            "cambios": [
                {
                    "columna": "precio",
                    "fila": 1,
                    "valor_actual": "10,00",
                    "valor_nuevo": "45,99",
                },
                {
                    "columna": "codigo",
                    "fila": 3,
                    "valor_actual": "C-300",
                    "valor_nuevo": "C-301",
                },
            ]
        },
        [tabla],
    )
    assert r.tabla.filas[0]["precio"] == 45.99
    assert r.tabla.filas[1]["codigo"] == "C-301"
    # Entraron 4 = 2 buenas + 2 apartadas por su precio, como antes.
    assert len(r.tabla.filas) + len(r.filas_error) == 4
    assert "Se han cambiado 2 celdas en 2 filas" in r.avisos[0]
    assert (
        "entraron 4 filas y salen 4 (2 en la salida correcta y 2 en la de error)" in (r.avisos[0])
    )
    assert tabla.filas[0]["precio"] == "10,00"  # la entrada no se toca


def test_atomico_fila_que_ya_no_existe_no_cambia_ni_una_celda():
    tabla = _ventas()
    with pytest.raises(ValueError, match="fila 9") as error:
        ejecutar_accion(
            "modificar_unico_valor",
            {
                "cambios": [
                    {
                        "columna": "precio",
                        "fila": 1,
                        "valor_actual": "10,00",
                        "valor_nuevo": "45,99",
                    },
                    {"columna": "precio", "fila": 9, "valor_nuevo": "1"},
                ]
            },
            [tabla],
        )
    assert "No se ha cambiado nada (de 2 cambios en la lista)" in str(error.value)
    assert "tiene 4 filas" in str(error.value)
    assert tabla.filas == _ventas().filas


def test_atomico_celda_que_ya_no_vale_lo_visto():
    with pytest.raises(ValueError, match="ya no vale") as error:
        ejecutar_accion(
            "modificar_unico_valor",
            {
                "cambios": [
                    {
                        "columna": "precio",
                        "fila": 1,
                        "valor_actual": "99,99",
                        "valor_nuevo": "45,99",
                    }
                ]
            },
            [_ventas()],
        )
    assert "ahora vale «10,00»" in str(error.value)


def test_atomico_valor_nuevo_incompatible_y_celda_repetida():
    with pytest.raises(ValueError, match="no encaja"):
        ejecutar_accion(
            "modificar_unico_valor",
            {"cambios": [{"columna": "precio", "fila": 1, "valor_nuevo": "abc"}]},
            [_ventas()],
        )
    with pytest.raises(ValueError, match="aparece dos veces"):
        ejecutar_accion(
            "modificar_unico_valor",
            {
                "cambios": [
                    {"columna": "precio", "fila": 1, "valor_nuevo": "1"},
                    {"columna": "precio", "fila": 1, "valor_nuevo": "2"},
                ]
            },
            [_ventas()],
        )


def test_cambio_por_referencia_y_paso_antiguo_siguen_igual():
    por_referencia = ejecutar_accion(
        "modificar_unico_valor",
        {
            "cambios": [
                {
                    "columna": "precio",
                    "columna_referencia": "codigo",
                    "valor_referencia": "A-123",
                    "valor_nuevo": "45,99",
                }
            ]
        },
        [_ventas()],
    )
    assert por_referencia.tabla.filas[0]["precio"] == 45.99
    antiguo = ejecutar_accion(
        "modificar_unico_valor",
        {
            "columna": "precio",
            "columna_referencia": "codigo",
            "valor_referencia": "A-123",
            "valor_nuevo": "45,99",
        },
        [_ventas()],
    )
    assert antiguo.tabla.filas == por_referencia.tabla.filas
    assert "una sola celda" in antiguo.avisos[0]


def test_columna_siempre_de_la_lista_real():
    with pytest.raises(ValueError, match="Columnas disponibles"):
        ejecutar_accion(
            "modificar_unico_valor",
            {"cambios": [{"columna": "inventada", "fila": 1, "valor_nuevo": "1"}]},
            [_ventas()],
        )


def test_interfaz_editor_visual_de_celdas():
    assert "tablaCambiosHtml" in INTERFAZ
    assert "data-celda-cambio" in INTERFAZ
    assert "Pulsa la celda que quieres cambiar" in INTERFAZ
    assert "data-cambio-fila" in INTERFAZ
    assert "controlColumnaEditor" in INTERFAZ
    assert "＋ Añadir otro cambio" in INTERFAZ


def test_version_01060():
    assert 'version = "0.10.63"' in (RAIZ / "pyproject.toml").read_text(encoding="utf-8")
    assert '__version__ = "0.10.63"' in (RAIZ / "src/etlmaster/__init__.py").read_text(
        encoding="utf-8"
    )
    assert "## Estado (0.10.63)" in (RAIZ / "README.md").read_text(encoding="utf-8")
