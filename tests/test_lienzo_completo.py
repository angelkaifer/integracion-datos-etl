"""Lienzo completo: nodos nuevos, sugerencias, ejemplos y correcciones."""

import pytest
from fastapi.testclient import TestClient

from etlmaster.api import crear_app
from etlmaster.aplicacion import Servicio
from etlmaster.asistencia import correcciones_error, deducir_desde_ejemplos, sugerir_siguiente
from etlmaster.nodos import ejecutar_accion
from etlmaster.persistencia import crear_repositorio
from fabricas import EJEMPLOS, hacer_tabla, tabla_personas, tabla_ventas


def tabla_fechas():
    """Fechas con una mala para extraer partes."""
    return hacer_tabla(
        [("fecha", "fecha"), ("importe", "numero"), ("activo", "si_no")],
        [
            {"fecha": "2026-03-05", "importe": "-12.345", "activo": "sí"},
            {"fecha": "2025-12-31", "importe": "3.14159", "activo": "no"},
            {"fecha": "32/13/2026", "importe": "10", "activo": "quizá"},
        ],
    )


def test_quitar_espacios_dobles_y_acentos_conserva_enne():
    tabla = hacer_tabla(
        [("nombre", "texto")],
        [{"nombre": "Lucía   Ñoño"}, {"nombre": "José  María"}],
    )
    dobles = ejecutar_accion("quitar_espacios_dobles", {"columna": "nombre"}, [tabla])
    assert [f["nombre"] for f in dobles.tabla.filas] == ["Lucía Ñoño", "José María"]
    sin = ejecutar_accion("quitar_acentos", {"columna": "nombre"}, [tabla])
    assert [f["nombre"] for f in sin.tabla.filas] == ["Lucia   Ñoño", "Jose  Maria"]


def test_buscar_reemplazar_y_fallo_sin_buscar():
    tabla = tabla_ventas()
    resultado = ejecutar_accion(
        "buscar_reemplazar",
        {"columna": "canal", "buscar": "web", "reemplazo": "internet"},
        [tabla],
    )
    assert resultado.tabla.filas[0]["canal"] == "internet"
    with pytest.raises(ValueError, match="texto que quieres buscar"):
        ejecutar_accion("buscar_reemplazar", {"columna": "canal", "buscar": ""}, [tabla])


def test_eliminar_filas_por_numero_y_fuera_de_rango():
    resultado = ejecutar_accion("eliminar_filas", {"filas": "2, 3"}, [tabla_ventas()])
    assert resultado.descartadas == 2
    assert [f["cliente"] for f in resultado.tabla.filas] == [" Lucía ", None]
    with pytest.raises(ValueError, match="no existe"):
        ejecutar_accion("eliminar_filas", {"filas": "99"}, [tabla_ventas()])


def test_filtrar_compara_por_tipo_y_aparta_errores():
    resultado = ejecutar_accion(
        "filtrar",
        {"columna": "importe", "operador": "mayor", "valor": "50"},
        [tabla_ventas()],
    )
    assert [f["cliente"] for f in resultado.tabla.filas] == [" Lucía ", "Marcos"]
    assert len(resultado.filas_error) == 1  # NO ES NUMERO no desaparece
    assert resultado.descartadas == 2
    vacio = ejecutar_accion(
        "filtrar",
        {"columna": "cliente", "operador": "vacio", "valor": ""},
        [tabla_ventas()],
    )
    assert len(vacio.tabla.filas) == 1
    with pytest.raises(ValueError, match="no encaja"):
        ejecutar_accion(
            "filtrar",
            {"columna": "importe", "operador": "mayor", "valor": "abc"},
            [tabla_ventas()],
        )


@pytest.mark.parametrize(
    ("accion", "esperado"),
    [("extraer_anno", 2026), ("extraer_mes", 3), ("extraer_dia", 5)],
)
def test_extraer_partes_de_fecha(accion, esperado):
    resultado = ejecutar_accion(accion, {"columna": "fecha"}, [tabla_fechas()])
    assert resultado.tabla.filas[0]["fecha"] == esperado
    assert resultado.tabla.columna("fecha").tipo == "entero"
    assert len(resultado.filas_error) == 1


def test_redondear_absoluto_invertir():
    tabla = tabla_fechas()
    redondeado = ejecutar_accion("redondear", {"columna": "importe", "decimales": 2}, [tabla])
    assert (
        redondeado.tabla.filas[0]["importe"] == -12.35
        or redondeado.tabla.filas[0]["importe"] == -12.34
    )
    absoluto = ejecutar_accion("absoluto", {"columna": "importe"}, [tabla])
    assert absoluto.tabla.filas[0]["importe"] > 0
    invertido = ejecutar_accion("invertir", {"columna": "activo"}, [tabla])
    assert invertido.tabla.filas[0]["activo"] is False
    assert len(invertido.filas_error) == 1
    with pytest.raises(ValueError, match="decimales"):
        ejecutar_accion("redondear", {"columna": "importe", "decimales": 99}, [tabla])


def test_dividir_y_unir_columnas():
    tabla = tabla_personas()
    dividido = ejecutar_accion(
        "dividir_columna",
        {
            "columna": "correo",
            "separador": "@",
            "nueva_columna_1": "usuario",
            "nueva_columna_2": "dominio",
        },
        [tabla],
    )
    assert dividido.tabla.filas[0]["usuario"] == "lucia"
    assert dividido.tabla.filas[0]["dominio"] == "example.com"
    assert dividido.tabla.filas[0]["correo"] == "lucia@example.com"
    unido = ejecutar_accion(
        "unir_columnas",
        {"columnas": ["nombre", "correo"], "separador": " <", "nueva_columna": "contacto"},
        [tabla],
    )
    assert unido.tabla.filas[0]["contacto"] == "Lucía <lucia@example.com"
    with pytest.raises(ValueError, match="Ya hay una columna"):
        ejecutar_accion(
            "unir_columnas",
            {"columnas": ["nombre", "correo"], "separador": " ", "nueva_columna": "nombre"},
            [tabla],
        )


def test_columna_por_ejemplos_deduce_y_falla_llano():
    tabla = tabla_personas()
    resultado = ejecutar_accion(
        "columna_por_ejemplos",
        {
            "nueva_columna": "mayus",
            "ejemplos": [{"fila": 0, "valor": "LUCÍA"}, {"fila": 1, "valor": "MARCOS"}],
        },
        [tabla],
    )
    assert [f["mayus"] for f in resultado.tabla.filas] == ["LUCÍA", "MARCOS"]
    assert "mayúsculas" in resultado.avisos[0]
    with pytest.raises(ValueError, match="no he podido deducir"):
        ejecutar_accion(
            "columna_por_ejemplos",
            {
                "nueva_columna": "rara",
                "ejemplos": [{"fila": 0, "valor": "zzz"}, {"fila": 1, "valor": "qqq"}],
            },
            [tabla],
        )


@pytest.mark.parametrize(
    ("ejemplos", "accion"),
    [
        ([{"fila": 0, "valor": "Lucía"}, {"fila": 1, "valor": "Marcos"}], "copiar"),
        ([{"fila": 0, "valor": "lucía"}, {"fila": 1, "valor": "marcos"}], "minusculas"),
        (
            [
                {"fila": 0, "valor": "Lucía (lucia@example.com)"},
                {"fila": 1, "valor": "Marcos (marcos@example.com)"},
            ],
            None,
        ),
        (
            [
                {"fila": 0, "valor": "Lucía - lucia@example.com"},
                {"fila": 1, "valor": "Marcos - marcos@example.com"},
            ],
            "concatenar",
        ),
        ([{"fila": 0, "valor": "FIJO"}, {"fila": 1, "valor": "FIJO"}], "constante"),
    ],
)
def test_deduccion_patrones(ejemplos, accion):
    tabla = tabla_personas()
    deduccion = deducir_desde_ejemplos(tabla.nombres(), list(tabla.filas), ejemplos)
    if accion is None:
        assert deduccion is None
    else:
        assert deduccion["accion"] == accion


def test_deduccion_anno_y_contradiccion():
    tabla = tabla_fechas()
    deduccion = deducir_desde_ejemplos(
        tabla.nombres(),
        list(tabla.filas),
        [{"fila": 0, "valor": "2026"}, {"fila": 1, "valor": "2025"}],
    )
    assert deduccion["accion"] == "anno"
    assert (
        deducir_desde_ejemplos(
            tabla.nombres(),
            list(tabla.filas),
            [{"fila": 0, "valor": "uno"}, {"fila": 0, "valor": "dos"}],
        )
        is None
    )


def test_sugerencias_segun_datos():
    tabla = tabla_ventas()
    resultado = ejecutar_accion("recortar_espacios", {"columna": "todas"}, [tabla])
    sugerencias = sugerir_siguiente(resultado.tabla, resultado.filas_error, es_hoja=True)
    assert len(sugerencias) <= 4
    acciones = [s["accion"] for s in sugerencias]
    assert acciones[0] == "quitar_filas_con_errores"
    assert sugerencias[0]["salida"] == "error"
    assert "rellenar_vacios" in acciones
    limpia = hacer_tabla([("nombre", "texto")], [{"nombre": "Ana"}])
    sugerencias = sugerir_siguiente(limpia, es_hoja=True)
    assert [s["accion"] for s in sugerencias] == ["anadir_id", "salida"]
    tras_union = sugerir_siguiente(limpia, accion="unir_tablas", es_hoja=False)
    assert "agrupar_resumir" in [s["accion"] for s in tras_union]


def test_sugerencia_duplicados_y_dobles_espacios():
    tabla = hacer_tabla(
        [("id", "entero"), ("nombre", "texto")],
        [{"id": "1", "nombre": "Ana  María"}, {"id": "1", "nombre": "Ana  María"}],
    )
    acciones = [s["accion"] for s in sugerir_siguiente(tabla)]
    assert "quitar_espacios_dobles" in acciones
    assert "quitar_duplicados" in acciones


def test_correcciones_error_un_clic():
    tabla = tabla_ventas()
    resultado = ejecutar_accion("recortar_espacios", {"columna": "todas"}, [tabla])
    correcciones = correcciones_error(resultado.tabla, resultado.filas_error)
    assert correcciones[0]["accion"] == "quitar_filas_con_errores"
    assert correcciones[0]["salida"] == "error"
    cambiar = [c for c in correcciones if c["accion"] == "cambiar_tipo"]
    assert cambiar and cambiar[0]["parametros"]["columna"] == "importe"
    assert "importe" in cambiar[0]["nombre"]


def _cliente(tmp_path):
    repo = crear_repositorio(f"sqlite:///{tmp_path}/bd.db")
    return TestClient(crear_app(Servicio(repo)))


def _subir(cliente, proyecto_id, nombre):
    ruta = EJEMPLOS / nombre
    with ruta.open("rb") as archivo:
        respuesta = cliente.post(
            f"/api/proyectos/{proyecto_id}/fuentes",
            files={"archivo": (nombre, archivo, "text/csv")},
        )
    assert respuesta.status_code == 201, respuesta.text
    return respuesta.json()


def test_flujo_api_nodos_nuevos_sugerencias_y_ejemplos(tmp_path):
    cliente = _cliente(tmp_path)
    proyecto = cliente.post("/api/proyectos", json={"nombre": "Lienzo"}).json()
    pid = proyecto["id"]
    fuente = _subir(cliente, pid, "ventas_sucias.csv")
    flujo = cliente.get(f"/api/proyectos/{pid}/flujo").json()
    fuente_nodo = flujo["nodos"][0]
    nodos = [
        fuente_nodo,
        {
            "id": "filtro",
            "tipo": "accion",
            "accion": "filtrar",
            "nombre": "Filtrar",
            "parametros": {"columna": "canal", "operador": "igual", "valor": "web"},
            "fuente_id": None,
            "x": 350,
            "y": 40,
        },
        {
            "id": "ejemplos",
            "tipo": "accion",
            "accion": "columna_por_ejemplos",
            "nombre": "Columna por ejemplos",
            "parametros": {
                "nueva_columna": "cliente_mayus",
                "ejemplos": [
                    {"fila": 0, "valor": " LUCÍA FERNÁNDEZ "},
                    {"fila": 1, "valor": "ANA TORRES"},
                ],
            },
            "fuente_id": None,
            "x": 650,
            "y": 40,
        },
        {
            "id": "salida",
            "tipo": "salida",
            "accion": None,
            "nombre": "Ventas web",
            "parametros": {},
            "fuente_id": None,
            "x": 950,
            "y": 40,
        },
    ]
    conexiones = [
        {
            "id": "c1",
            "origen_id": fuente_nodo["id"],
            "destino_id": "filtro",
            "salida": "correcta",
            "puerto": 0,
        },
        {
            "id": "c2",
            "origen_id": "filtro",
            "destino_id": "ejemplos",
            "salida": "correcta",
            "puerto": 0,
        },
        {
            "id": "c3",
            "origen_id": "ejemplos",
            "destino_id": "salida",
            "salida": "correcta",
            "puerto": 0,
        },
    ]
    respuesta = cliente.put(
        f"/api/proyectos/{pid}/flujo", json={"nodos": nodos, "conexiones": conexiones}
    )
    assert respuesta.status_code == 200, respuesta.text
    vista_fuente = cliente.get(
        f"/api/proyectos/{pid}/nodos/{fuente_nodo['id']}/vista-previa"
    ).json()
    assert vista_fuente["sugerencias"]
    assert vista_fuente["correcciones"][0]["accion"] == "quitar_filas_con_errores"
    vista = cliente.get(f"/api/proyectos/{pid}/nodos/ejemplos/vista-previa").json()
    assert vista["total"] >= 2
    assert any(c["nombre"] == "cliente_mayus" for c in vista["columnas"])
    deduccion = cliente.post(
        f"/api/proyectos/{pid}/deducir-ejemplos",
        json={
            "entrada_nodo_id": "filtro",
            "nueva_columna": "otra",
            "ejemplos": [
                {"fila": 0, "valor": " LUCÍA FERNÁNDEZ "},
                {"fila": 1, "valor": "ANA TORRES"},
            ],
        },
    )
    assert deduccion.status_code == 200, deduccion.text
    assert "mayúsculas" in deduccion.json()["descripcion"]
    assert fuente["aviso"]["total"] > 0


def test_flujo_api_ventas_grandes_y_menu_35(tmp_path):
    cliente = _cliente(tmp_path)
    menu = cliente.get("/api/menu").json()["grupos"]
    assert [len(g["acciones"]) for g in menu] == [14, 3, 18]
    assert all(a["descripcion"] and a["ejemplo"] for g in menu for a in g["acciones"])
    proyecto = cliente.post("/api/proyectos", json={"nombre": "Grandes"}).json()
    pid = proyecto["id"]
    _subir(cliente, pid, "ventas_grandes.csv")
    flujo = cliente.get(f"/api/proyectos/{pid}/flujo").json()
    vista = cliente.get(f"/api/proyectos/{pid}/nodos/{flujo['nodos'][0]['id']}/vista-previa").json()
    assert vista["total"] + vista["total_filas_error"] == 300
    assert len(vista["sugerencias"]) <= 4


def test_interfaz_deshacer_sugerencias_y_ayuda(tmp_path):
    cliente = _cliente(tmp_path)
    html = cliente.get("/").text
    for texto in (
        "boton-deshacer",
        "boton-rehacer",
        "¿Qué quieres hacer ahora?",
        "Deducir la transformación",
        "Corregir con un clic",
        "data-corregir-fuente",
        "historialFlujo",
        "Ctrl+Z",
    ):
        assert texto in html
