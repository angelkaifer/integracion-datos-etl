"""Serie nocturna 0.11.6: un defecto real por ciclo, con su test.

1 Catálogo: General primera/activa, tarjeta sin variantes.
2 R 30/33: cuentas del catálogo (la ejecución real va en el informe).
3 Modificar valor: porcentaje como fracción al multiplicar/dividir.
4 Validaciones: signo en no-número, decimales con miles, único y
  lista por tipo, cuentas finales reconciliadas.
5 Aislamiento: flujo/banco no apuntan a otro proyecto.
6 R seguridad: referencia indirecta y «:::» rechazados.
7 Copias: las programaciones viajan y entran pausadas.
8 Formatos: CSV de una columna, XLSX inf/nan, SQLite entero grande.
"""

import math
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from etlmaster import formatos as fmt
from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.nodos import ejecutar_accion
from etlmaster.persistencia import crear_repositorio
from etlmaster.r_externo import validar_codigo_r_editado
from etlmaster.tipos import Columna, Tabla
from fabricas import hacer_tabla

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ / "src/etlmaster/interfaz.html").read_text(encoding="utf-8")


def _cliente(tmp_path):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/e.db")
    return TestClient(crear_app(Servicio(repo)), raise_server_exceptions=False)


# 1 -----------------------------------------------------------------
def test_catalogo_general_primera_activa_y_tarjeta_compacta():
    menu = HTML.split('id="menu-categorias-plantillas"')[1].split("</nav>")[0]
    # Todos primero, General segunda (y activa al abrir).
    assert menu.index("Todos") < menu.index("⭐ General")
    assert "categoria-general activa" in menu
    tarjeta = HTML.split("function tarjetaPlantilla")[1].split("function puntuarPlantilla")[0]
    assert "data-variante-radio" not in tarjeta
    assert "formas de hacerlo: pulsa ⓘ" in tarjeta
    # Al abrir se restaura la primera pantalla del modelo.
    assert '$("sector-plantilla").value = "General";' in HTML
    # Buscar mira en todo el catálogo, con el backend (0.11.10).
    assert '"/api/plantillas/buscar?texto="' in HTML


# 3 -----------------------------------------------------------------
def _modificar(operacion, operandos, columnas, filas):
    tabla = hacer_tabla(columnas, filas)
    return ejecutar_accion(
        "modificar_valor",
        {
            "columna_clave": "id",
            "operandos": operandos,
            "operacion": operacion,
            "columna_destino": "r",
        },
        [tabla],
    )


def test_modificar_porcentaje_es_fraccion_al_multiplicar_y_dividir():
    cols = [("id", "texto"), ("p", "porcentaje"), ("n", "numero")]
    filas = [{"id": "a", "p": "10 %", "n": 200}, {"id": "b", "p": "20 %", "n": 50}]
    r = _modificar(
        "multiplicar",
        [{"valor_clave": "a", "columna": "p"}, {"valor_clave": "a", "columna": "n"}],
        cols,
        filas,
    )
    assert r.tabla.filas[0]["r"] == 20  # 10 % de 200, no 2.000
    r = _modificar(
        "multiplicar",
        [{"valor_clave": "a", "columna": "p"}, {"valor_clave": "b", "columna": "p"}],
        cols,
        filas,
    )
    assert r.tabla.filas[0]["r"] == 2  # 10 % × 20 % = 2 %
    assert r.tabla.columnas[-1].tipo == "porcentaje"
    r = _modificar(
        "dividir",
        [{"valor_clave": "a", "columna": "p"}, {"valor_clave": "b", "columna": "n"}],
        cols,
        filas,
    )
    assert r.tabla.filas[0]["r"] == pytest.approx(0.2)  # 10 % ÷ 50 = 0,2 %
    r = _modificar(
        "dividir",
        [{"valor_clave": "b", "columna": "p"}, {"valor_clave": "a", "columna": "p"}],
        cols,
        filas,
    )
    assert r.tabla.filas[0]["r"] == 2  # 20 % ÷ 10 % = 2 (número)
    assert r.tabla.columnas[-1].tipo == "numero"


# 4 -----------------------------------------------------------------
def _calidad(cols, filas, reglas):
    return ejecutar_accion(
        "comprobar_calidad",
        {"reglas_calidad": reglas, "modo": "error"},
        [hacer_tabla(cols, filas)],
    )


def test_validaciones_signo_solo_en_numeros_sin_reventar():
    with pytest.raises(ValueError, match="solo vale en columnas de número"):
        _calidad([("f", "fecha")], [{"f": "2026-01-01"}], [{"columna": "f", "regla": "positivo"}])


def test_validaciones_decimales_con_miles_y_unico_lista_por_tipo():
    r = _calidad(
        [("n", "numero")],
        [{"n": "1.234,56"}, {"n": "1,5"}, {"n": "1.234"}],
        [{"columna": "n", "regla": "decimales", "valor": 1}],
    )
    assert len(r.tabla.filas) == 2 and len(r.filas_error) == 1
    r = _calidad(
        [("n", "numero")],
        [{"n": 1}, {"n": 1.0}, {"n": "01"}, {"n": 2}],
        [{"columna": "n", "regla": "unico"}],
    )
    assert len(r.tabla.filas) == 1 and len(r.filas_error) == 3
    r = _calidad(
        [("n", "numero")],
        [{"n": "1,0"}, {"n": "2"}],
        [{"columna": "n", "regla": "lista", "valor": "1;2"}],
    )
    assert len(r.tabla.filas) == 2 and not r.filas_error


def test_validaciones_cuentas_finales_reconciliadas():
    r = _calidad(
        [("n", "numero"), ("m", "numero")],
        [{"n": 1, "m": "abc"}, {"n": -1, "m": 2}, {"n": 3, "m": 4}],
        [{"columna": "n", "regla": "positivo"}],
    )
    assert len(r.tabla.filas) + len(r.filas_error) == 3
    assert "1 fila buena y 2 apartadas de 3" in r.avisos[0]


# 5 -----------------------------------------------------------------
def test_aislamiento_flujo_no_apunta_a_fuente_de_otro_proyecto(tmp_path):
    cliente = _cliente(tmp_path)
    a = cliente.post("/api/proyectos", json={"nombre": "A"}).json()
    b = cliente.post("/api/proyectos", json={"nombre": "B"}).json()
    cliente.post(
        f"/api/proyectos/{a['id']}/fuentes",
        files={"archivo": ("x.csv", b"id,importe\n1,10\n", "text/csv")},
    )
    nodo = cliente.get(f"/api/proyectos/{a['id']}/flujo").json()["nodos"][0]
    nodo = {**nodo, "id": "nodo-ajeno"}
    r = cliente.put(
        f"/api/proyectos/{b['id']}/flujo",
        json={"nodos": [nodo], "conexiones": []},
    )
    assert r.status_code == 422
    assert "no es de este proyecto" in r.text


# 6 -----------------------------------------------------------------
@pytest.mark.parametrize(
    "codigo",
    [
        "f <- scan; resultado <- datos",
        "resultado <- data.frame(v = commandArgs())",
        "f <- stats:::sd; resultado <- datos",
        "resultado <- data.frame(v = Sys.info()[1])",
    ],
)
def test_r_referencia_indirecta_rechazada(codigo):
    with pytest.raises(ValueError):
        validar_codigo_r_editado(codigo)


def test_r_codigo_normal_y_campos_siguen_valiendo():
    validar_codigo_r_editado("modelo <- lm(y ~ x, data = datos); resultado <- datos$file")


# 7 -----------------------------------------------------------------
def test_copia_programaciones_viajan_y_entran_pausadas(tmp_path):
    cliente = _cliente(tmp_path)
    a = cliente.post("/api/proyectos", json={"nombre": "Cierre"}).json()
    r = cliente.post(
        f"/api/proyectos/{a['id']}/programaciones",
        json={"nombre": "Diaria", "frecuencia": "diaria", "hora": "07:30"},
    )
    assert r.status_code == 201, r.text
    exportado = cliente.get(f"/api/proyectos/{a['id']}/exportar")
    assert exportado.status_code == 200
    revision = cliente.post(
        "/api/proyectos/importar/revisar",
        files={"archivo": ("copia.etlmaster", exportado.content, "application/json")},
    )
    assert revision.status_code == 200, revision.text
    assert revision.json()["num_programaciones"] == 1
    assert any("pausada" in aviso for aviso in revision.json()["avisos"])
    importado = cliente.post(
        "/api/proyectos/importar",
        files={"archivo": ("copia.etlmaster", exportado.content, "application/json")},
    )
    assert importado.status_code == 201, importado.text
    programaciones = cliente.get(f"/api/proyectos/{importado.json()['id']}/programaciones").json()[
        "programaciones"
    ]
    assert len(programaciones) == 1
    assert programaciones[0]["nombre"] == "Diaria"
    assert programaciones[0]["activa"] is False
    assert programaciones[0]["hora"] == "07:30"


# 8 -----------------------------------------------------------------
def test_formatos_ida_vuelta_casos_limite():
    tabla = Tabla(
        (Columna("p", "porcentaje"),),
        [{"p": 28.5}, {"p": 0}, {"p": None}],
    )
    _cols, filas = fmt.leer_archivo("s.csv", fmt.escribir_csv(tabla))
    assert [f["p"] for f in filas] == ["28,5 %", "0 %", ""]
    tabla = Tabla((Columna("n", "numero"),), [{"n": math.inf}, {"n": math.nan}])
    _cols, filas = fmt.leer_archivo("s.xlsx", fmt.escribir_xlsx(tabla))
    assert [f["n"] for f in filas] == ["inf", "nan"]
    grande = 2**70
    tabla = Tabla((Columna("n", "entero"),), [{"n": grande}])
    _cols, filas = fmt.leer_archivo("s.sqlite", fmt.escribir_sqlite(tabla))
    assert filas == [{"n": str(grande)}]
