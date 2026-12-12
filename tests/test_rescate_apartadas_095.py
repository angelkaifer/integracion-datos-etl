"""Rescate de apartadas (0.9.5): «Cambiar el tipo» en la rama buena.

Caso del entorno inmobiliaria: presupuesto detectado como número con
texto («hasta 200 mil») apartaba 100 de 368 leads en la fuente y el
nodo Cambiar el tipo sobre la rama buena no los rescataba, pese al
aviso «cambia la columna a Texto». Seguir el consejo de la app nunca
pierde filas; lo que sigue sin encajar no se resucita.
"""

from etlmaster.asistencia import correcciones_error, sugerir_siguiente
from etlmaster.flujo import ejecutar_flujo
from etlmaster.nodos import particionar
from fabricas import conexion, hacer_tabla, nodo_accion, nodo_fuente, nodo_salida


def tabla_leads(total=368, en_texto=100):
    """Leads con presupuesto número y una parte en texto, como el entorno."""
    filas = []
    for i in range(total):
        presupuesto = "hasta 200 mil" if i < en_texto else str(150000 + i)
        filas.append(
            {
                "correo": f"lead{i}@ejemplo.es",
                "inmueble": f"INM-{i % 120}",
                "presupuesto": presupuesto,
            }
        )
    return hacer_tabla(
        [("correo", "email"), ("inmueble", "texto"), ("presupuesto", "numero")],
        filas,
    )


def flujo_rescate(tabla, parametros=None, salida_conexion="correcta"):
    """Fuente → Cambiar el tipo presupuesto→texto → Salida."""
    nodos = [
        nodo_fuente("n-fuente", "fuente-leads", "leads.csv"),
        nodo_accion(
            "n-tipo",
            "cambiar_tipo",
            parametros or {"columna": "presupuesto", "tipo_nuevo": "texto"},
        ),
        nodo_salida("n-salida", "Leads"),
    ]
    conexiones = [
        conexion("c1", "n-fuente", "n-tipo", salida=salida_conexion),
        conexion("c2", "n-tipo", "n-salida"),
    ]
    return ejecutar_flujo(nodos, conexiones, {"fuente-leads": tabla})


def test_inmobiliaria_cambiar_tipo_en_rama_buena_recupera_todos():
    resultados = flujo_rescate(tabla_leads())
    assert len(resultados["n-fuente"].filas_error) == 100
    paso = resultados["n-tipo"]
    assert len(paso.tabla.filas) == 368
    assert paso.filas_error == ()
    assert paso.errores_previos == 0
    assert paso.filas_entrada == 368
    assert any(
        "Ha recuperado 100 filas que no encajaban en «presupuesto»" in aviso
        for aviso in paso.avisos
    )
    salida = resultados["n-salida"]
    assert len(salida.tabla.filas) == 368
    presupuestos = [fila["presupuesto"] for fila in salida.tabla.filas]
    assert presupuestos.count("hasta 200 mil") == 100
    # Las buenas también quedan como texto, sin perder su valor.
    assert "150100" in presupuestos


def test_lo_que_sigue_sin_encajar_no_se_rescata():
    """Cambiar a un tipo donde tampoco encaja: sigue apartada, sin duplicar."""
    resultados = flujo_rescate(
        tabla_leads(total=10, en_texto=3),
        parametros={"columna": "presupuesto", "tipo_nuevo": "entero"},
    )
    paso = resultados["n-tipo"]
    assert len(paso.tabla.filas) == 7
    assert len(paso.filas_error) == 3
    assert all(error.columnas_malas == ("presupuesto",) for error in paso.filas_error)
    assert not any("recuperado" in aviso for aviso in paso.avisos)
    assert len(resultados["n-salida"].tabla.filas) == 7


def test_apartada_por_otra_columna_no_se_resucita():
    """Mala en dos columnas y solo cambia una: queda apartada con motivo."""
    tabla = hacer_tabla(
        [("correo", "email"), ("presupuesto", "numero")],
        [
            {"correo": "ana@ejemplo.es", "presupuesto": "200000"},
            {"correo": "no-es-correo", "presupuesto": "hasta 200 mil"},
            {"correo": "luis@ejemplo.es", "presupuesto": "hasta 200 mil"},
        ],
    )
    resultados = flujo_rescate(tabla)
    paso = resultados["n-tipo"]
    assert [fila["correo"] for fila in paso.tabla.filas] == [
        "ana@ejemplo.es",
        "luis@ejemplo.es",
    ]
    assert len(paso.filas_error) == 1
    assert set(paso.filas_error[0].columnas_malas) == {"correo", "presupuesto"}
    assert any("Ha recuperado 1 fila" in aviso for aviso in paso.avisos)


def test_cambiar_varias_columnas_rescata_si_todas_encajan():
    tabla = hacer_tabla(
        [("correo", "email"), ("presupuesto", "numero")],
        [
            {"correo": "ana@ejemplo.es", "presupuesto": "200000"},
            {"correo": "por-telefono", "presupuesto": "hasta 200 mil"},
        ],
    )
    resultados = flujo_rescate(
        tabla,
        parametros={"columnas": ["correo", "presupuesto"], "tipo_nuevo": "texto"},
    )
    paso = resultados["n-tipo"]
    assert len(paso.tabla.filas) == 2
    assert paso.filas_error == ()


def test_tipo_mas_estricto_aparta_sin_perder():
    tabla = hacer_tabla(
        [("nombre", "texto"), ("importe", "numero")],
        [
            {"nombre": "Ana", "importe": "10"},
            {"nombre": "Luis", "importe": "10,50"},
            {"nombre": "Eva", "importe": "NO ES NUMERO"},
        ],
    )
    nodos = [
        nodo_fuente("n-fuente", "fuente-x", "x.csv"),
        nodo_accion("n-tipo", "cambiar_tipo", {"columna": "importe", "tipo_nuevo": "entero"}),
        nodo_salida("n-salida", "Salida"),
    ]
    conexiones = [conexion("c1", "n-fuente", "n-tipo"), conexion("c2", "n-tipo", "n-salida")]
    resultados = ejecutar_flujo(nodos, conexiones, {"fuente-x": tabla})
    paso = resultados["n-tipo"]
    assert [fila["nombre"] for fila in paso.tabla.filas] == ["Ana"]
    assert {error.fila["nombre"] for error in paso.filas_error} == {"Luis", "Eva"}


def test_rama_de_error_sigue_funcionando_como_antes():
    """Conectado desde la salida de error, trabaja solo esas filas."""
    resultados = flujo_rescate(tabla_leads(total=10, en_texto=3), salida_conexion="error")
    paso = resultados["n-tipo"]
    assert len(paso.tabla.filas) == 3
    assert all(fila["presupuesto"] == "hasta 200 mil" for fila in paso.tabla.filas)
    assert not any("recuperado" in aviso for aviso in paso.avisos)


def test_re_ejecutar_es_idempotente_y_sin_duplicados():
    tabla = tabla_leads(total=20, en_texto=5)
    primera = flujo_rescate(tabla)
    segunda = flujo_rescate(tabla)
    for resultados in (primera, segunda):
        correos = [fila["correo"] for fila in resultados["n-salida"].tabla.filas]
        assert len(correos) == 20
        assert len(set(correos)) == 20


def test_varias_fuentes_cada_una_rescata_las_suyas():
    nodos = [
        nodo_fuente("n-a", "fuente-a", "a.csv"),
        nodo_fuente("n-b", "fuente-b", "b.csv"),
        nodo_accion("n-tipo-a", "cambiar_tipo", {"columna": "presupuesto", "tipo_nuevo": "texto"}),
        nodo_accion("n-tipo-b", "cambiar_tipo", {"columna": "presupuesto", "tipo_nuevo": "texto"}),
        nodo_accion("n-apilar", "apilar", {}),
        nodo_salida("n-salida", "Leads"),
    ]
    conexiones = [
        conexion("c1", "n-a", "n-tipo-a"),
        conexion("c2", "n-b", "n-tipo-b"),
        conexion("c3", "n-tipo-a", "n-apilar", puerto=0),
        conexion("c4", "n-tipo-b", "n-apilar", puerto=1),
        conexion("c5", "n-apilar", "n-salida"),
    ]
    resultados = ejecutar_flujo(
        nodos,
        conexiones,
        {"fuente-a": tabla_leads(10, 3), "fuente-b": tabla_leads(10, 4)},
    )
    assert len(resultados["n-salida"].tabla.filas) == 20
    assert resultados["n-apilar"].errores_previos == 0


def test_rescate_en_cadena_dos_cambiar_tipo():
    """Apartada por dos columnas: cada Cambiar el tipo rescata su parte."""
    tabla = hacer_tabla(
        [("correo", "email"), ("presupuesto", "numero")],
        [
            {"correo": "ana@ejemplo.es", "presupuesto": "200000"},
            {"correo": "por-telefono", "presupuesto": "hasta 200 mil"},
        ],
    )
    nodos = [
        nodo_fuente("n-fuente", "fuente-x", "x.csv"),
        nodo_accion("n-tipo-1", "cambiar_tipo", {"columna": "presupuesto", "tipo_nuevo": "texto"}),
        nodo_accion("n-tipo-2", "cambiar_tipo", {"columna": "correo", "tipo_nuevo": "texto"}),
        nodo_salida("n-salida", "Leads"),
    ]
    conexiones = [
        conexion("c1", "n-fuente", "n-tipo-1"),
        conexion("c2", "n-tipo-1", "n-tipo-2"),
        conexion("c3", "n-tipo-2", "n-salida"),
    ]
    resultados = ejecutar_flujo(nodos, conexiones, {"fuente-x": tabla})
    assert len(resultados["n-tipo-1"].tabla.filas) == 1
    assert len(resultados["n-tipo-1"].filas_error) == 1
    assert len(resultados["n-salida"].tabla.filas) == 2
    assert resultados["n-tipo-2"].filas_error == ()


def test_sugerencias_apuntan_a_la_rama_buena():
    tabla = tabla_leads(total=10, en_texto=3)
    resultado = particionar(tabla)
    sugerencias = sugerir_siguiente(resultado.tabla, filas_error=resultado.filas_error)
    cambiar = [s for s in sugerencias if s["accion"] == "cambiar_tipo"]
    assert cambiar and cambiar[0]["salida"] == "correcta"
    assert "vuelven con las buenas" in cambiar[0]["motivo"]
    correcciones = correcciones_error(resultado.tabla, resultado.filas_error)
    cambiar = [c for c in correcciones if c["accion"] == "cambiar_tipo"]
    assert cambiar and cambiar[0]["salida"] == "correcta"
    assert "Recupera" in cambiar[0]["motivo"]
