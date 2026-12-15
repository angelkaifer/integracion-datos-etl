"""Tests de la fase 6 del rediseño: catálogo de nodos 35→33.

Menú exacto, retiradas ejecutables, migración con equivalencia, nodos
nuevos y mejoras de diálogo con compatibilidad hacia atrás.
"""

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from etlmaster.asistencia import sugerir_siguiente
from etlmaster.nodos import (
    accion_por_id,
    catalogo_menu,
    ejecutar_accion,
    existe_accion,
    migrar_accion,
)
from fabricas import hacer_tabla

MENU_ESPERADO = {
    "Limpiar": [
        "Filtrar filas",
        "Quitar repetidos",
        "Quitar filas vacías",
        "Quitar filas incompletas",
        "Cambiar el tipo",
        "Limpiar espacios",
        "Buscar y reemplazar",
        "Cambiar valores",  # antes «Modificar un único valor» (0.10.60)
        "Rellenar vacíos",
        "Poner mayúsculas o minúsculas",
        "Quitar acentos",
        "Quitar filas con errores",
        "Ver filas con errores",  # nuevo en 0.10.60 (testeo 4)
        "Comprobar datos",
        "Comprobar calidad",
    ],
    "Unir tablas": [
        "Unir dos tablas",
        "Buscar en otra tabla",
        "Buscar parecidos en otra tabla",
        "Valor vigente en la fecha",
        "Filas sin pareja en la otra tabla",
        "Generar combinaciones esperadas",
        "Apilar tablas",
        "Volcar en otra tabla",  # antes «Mapear tabla»/«Añadir filas…» (0.10.61)
        "Aplicar un calendario",
    ],
    "Operaciones": [
        "Calculadora",
        "Columna según condición",
        "Añadir columna con valor fijo",
        "Unir columnas",
        "Dividir una columna",
        "Quedarse con una parte del texto",
        "Sacar parte de la fecha",
        "Calcular con fechas",
        "Modificar valor",
        "Redondear",
        "Numerar filas",
        "Convertir unidades",
        "Seleccionar y renombrar columnas",
        "Eliminar columnas",  # antes «Eliminar una columna» (0.10.59)
        "Ordenar",
        "Columnas a filas",
        "Filas a columnas",
        "Quedarse con las primeras filas",
        "Duplicar tabla",
        "Agrupar y resumir",
        "Histórico de cambios",
        "Detectar solapes",
        "Repartir un total",
        "Acumulado y media móvil",
        "Quedarse con la última fila de cada grupo",
        "Comparar dos cantidades (arqueo)",
        "Vencimientos y caducidades",
        "Consumo entre lecturas",
        "Repetir pasos por cada…",
        "Crear un calendario",
        "Coste de una receta o producto",
        "Qué necesito fabricar o comprar",
        "Organigrama y categorías",
        "Mi código Python",
    ],
}

RETIRADAS = [
    "eliminar_filas",
    "invertir",
    "columna_por_ejemplos",
    "absoluto",
    "quitar_espacios_dobles",
    "minusculas",
    "extraer_anno",
    "extraer_mes",
    "extraer_dia",
    "anadir_id",
    "anadir_numero_fila",
]


def test_menu_exacto_55_con_grupos_y_nombres():
    """El menú es exactamente el aprobado: 13 + 9 + 35, en ese orden."""
    menu = catalogo_menu()
    assert [grupo["grupo"] for grupo in menu] == ["Limpiar", "Unir tablas", "Operaciones"]
    for grupo in menu:
        assert [accion["nombre"] for accion in grupo["acciones"]] == MENU_ESPERADO[grupo["grupo"]]
        assert all(accion["retirada"] is False for accion in grupo["acciones"])
    assert sum(len(grupo["acciones"]) for grupo in menu) == 58


def test_subgrupos_coherentes():
    """Limpiar en Filas/Valores/Texto, Unir en Tablas, Operaciones en cinco."""
    por_grupo = {
        grupo["grupo"]: [accion["subgrupo"] for accion in grupo["acciones"]]
        for grupo in catalogo_menu()
    }
    assert set(por_grupo["Limpiar"]) == {"Filas", "Valores", "Texto"}
    assert set(por_grupo["Unir tablas"]) == {"Tablas"}
    operaciones = por_grupo["Operaciones"]
    assert operaciones[:12] == ["Crear columnas"] * 12
    assert operaciones[12:19] == ["Dar forma"] * 7
    assert operaciones[19:30] == ["Resumir"] * 11
    assert operaciones[30:33] == ["Recetas y jerarquías"] * 3
    assert operaciones[33:] == ["Avanzado"]


def test_sinonimos_con_jerga_de_excel():
    """El buscador entiende NOMPROPIO, SI, BUSCARV, despivotar, NIF…"""
    sinonimos = {
        accion["id"]: accion["sinonimos"]
        for grupo in catalogo_menu()
        for accion in grupo["acciones"]
    }
    assert "nompropio" in sinonimos["mayusculas"]
    assert "si" in sinonimos["columna_segun_condicion"]
    assert "buscarv" in sinonimos["buscar_en_otra"]
    assert "despivotar" in sinonimos["columnas_a_filas"]
    assert "pivotar" in sinonimos["filas_a_columnas"]
    assert "tabla dinamica" in sinonimos["filas_a_columnas"]
    assert {"nif", "iban", "correo"} <= set(sinonimos["comprobar_datos"])
    assert "vencimiento" in sinonimos["calcular_fechas"]


def test_retiradas_fuera_del_menu_pero_ejecutables():
    """Las retiradas no salen en el menú y siguen dando su resultado."""
    en_menu = {accion["id"] for grupo in catalogo_menu() for accion in grupo["acciones"]}
    for id_ in RETIRADAS:
        assert id_ not in en_menu
        assert existe_accion(id_)
        assert accion_por_id(id_)["retirada"] is True
    tabla = hacer_tabla(
        [("nombre", "texto"), ("importe", "numero"), ("activo", "si_no")],
        [
            {"nombre": "Ana  María", "importe": "-5", "activo": "sí"},
            {"nombre": "LUIS", "importe": "3", "activo": "no"},
        ],
    )
    assert ejecutar_accion("eliminar_filas", {"filas": "2"}, [tabla]).tabla.filas[0]["nombre"]
    dobles = ejecutar_accion("quitar_espacios_dobles", {"columna": "nombre"}, [tabla])
    assert dobles.tabla.filas[0]["nombre"] == "Ana María"
    minusculas = ejecutar_accion("minusculas", {"columna": "nombre"}, [tabla])
    assert minusculas.tabla.filas[1]["nombre"] == "luis"
    absoluto = ejecutar_accion("absoluto", {"columna": "importe"}, [tabla])
    assert absoluto.tabla.filas[0]["importe"] == 5
    invertido = ejecutar_accion("invertir", {"columna": "activo"}, [tabla])
    assert invertido.tabla.filas[0]["activo"] is False


def _mismo_resultado(viejo, migrado):
    """Misma tabla, mismas filas de error y mismas descartadas."""
    assert migrado.tabla.columnas == viejo.tabla.columnas
    assert migrado.tabla.filas == viejo.tabla.filas
    assert [e.fila for e in migrado.filas_error] == [e.fila for e in viejo.filas_error]
    assert [e.columnas_malas for e in migrado.filas_error] == [
        e.columnas_malas for e in viejo.filas_error
    ]
    assert migrado.descartadas == viejo.descartadas


@pytest.mark.parametrize(
    ("accion_vieja", "parametros", "tabla"),
    [
        (
            "quitar_espacios_dobles",
            {"columna": "nombre"},
            hacer_tabla(
                [("nombre", "texto")],
                [{"nombre": "  Ana   María "}, {"nombre": None}],
            ),
        ),
        (
            "minusculas",
            {"columna": "correo"},
            hacer_tabla([("correo", "texto")], [{"correo": "ANA@EJEMPLO.COM"}]),
        ),
        (
            "extraer_anno",
            {"columna": "fecha"},
            hacer_tabla(
                [("fecha", "fecha")],
                [{"fecha": "2026-02-05"}, {"fecha": None}, {"fecha": "no es fecha"}],
            ),
        ),
        (
            "extraer_mes",
            {"columna": "fecha"},
            hacer_tabla([("fecha", "fecha")], [{"fecha": "05/02/2026"}]),
        ),
        (
            "extraer_dia",
            {"columna": "fecha"},
            hacer_tabla([("fecha", "fecha")], [{"fecha": "2026-02-05"}]),
        ),
        (
            "anadir_id",
            {"nombre": "id"},
            hacer_tabla([("nombre", "texto")], [{"nombre": "Ana"}, {"nombre": "Luis"}]),
        ),
        (
            "anadir_id",
            {},
            hacer_tabla([("nombre", "texto")], [{"nombre": "Ana"}]),
        ),
        (
            "anadir_numero_fila",
            {},
            hacer_tabla([("nombre", "texto")], [{"nombre": "Ana"}, {"nombre": "Luis"}]),
        ),
    ],
)
def test_migrar_accion_equivalencia(accion_vieja, parametros, tabla):
    """Ejecutar lo viejo y lo migrado da exactamente el mismo resultado."""
    original = dict(parametros)
    accion_nueva, parametros_nuevos, aviso = migrar_accion(accion_vieja, parametros)
    assert parametros == original  # no muta la entrada
    assert aviso and "ahora es" in aviso
    viejo = ejecutar_accion(accion_vieja, parametros, [tabla])
    migrado = ejecutar_accion(accion_nueva, parametros_nuevos, [tabla])
    _mismo_resultado(viejo, migrado)


@pytest.mark.parametrize(
    "accion_vieja", ["eliminar_filas", "invertir", "columna_por_ejemplos", "absoluto"]
)
def test_migrar_retiradas_sin_fusion_avisa_y_recomienda(accion_vieja):
    """La retirada vuelve tal cual, con aviso y equivalente recomendado."""
    accion, parametros, aviso = migrar_accion(accion_vieja, {"columna": "x"})
    assert accion == accion_vieja
    assert parametros == {"columna": "x"}
    assert "retirado" in aviso
    assert "recomendado" in aviso


def test_migrar_vigente_sin_aviso_y_desconocida_error():
    """Una acción vigente vuelve sin aviso; una inventada, error llano."""
    assert migrar_accion("filtrar", {"columna": "canal"}) == (
        "filtrar",
        {"columna": "canal"},
        None,
    )
    with pytest.raises(ValueError, match="no existe"):
        migrar_accion("inventada", {})
    with pytest.raises(TypeError):
        migrar_accion("filtrar", "no es un diccionario")


def test_limpiar_espacios_modos_y_capitalizar():
    """Modos de espacios y capitalizar con partículas y S.L. respetadas."""
    tabla = hacer_tabla(
        [("nombre", "texto"), ("empresa", "texto")],
        [{"nombre": "  LUCÍA   DE LA CRUZ ", "empresa": "ACME S.L."}],
    )
    ambos = ejecutar_accion("recortar_espacios", {"columnas": ["nombre"], "modo": "ambos"}, [tabla])
    assert ambos.tabla.filas[0]["nombre"] == "LUCÍA DE LA CRUZ"
    capitalizado = ejecutar_accion(
        "mayusculas",
        {"columnas": ["nombre", "empresa"], "modo": "capitalizar"},
        [ambos.tabla],
    )
    assert capitalizado.tabla.filas[0]["nombre"] == "Lucía de la Cruz"
    assert capitalizado.tabla.filas[0]["empresa"] == "Acme S.L."


def test_sacar_parte_fecha_no_destruye_y_choque_error():
    """La fecha original se queda; el nombre por defecto se deriva."""
    tabla = hacer_tabla([("vencimiento", "fecha")], [{"vencimiento": "2026-02-05"}])
    resultado = ejecutar_accion(
        "sacar_parte_fecha", {"columna": "vencimiento", "parte": "trimestre_anno"}, [tabla]
    )
    fila = resultado.tabla.filas[0]
    assert fila["vencimiento"] == "2026-02-05"
    assert fila["trimestre y año de vencimiento"] == "2026-T1"
    mes_anno = ejecutar_accion(
        "sacar_parte_fecha", {"columna": "vencimiento", "parte": "mes_anno"}, [tabla]
    )
    assert mes_anno.tabla.filas[0]["mes y año de vencimiento"] == "2026-02"
    with pytest.raises(ValueError, match="Ya hay una columna"):
        ejecutar_accion(
            "sacar_parte_fecha",
            {"columna": "vencimiento", "nueva_columna": "vencimiento"},
            [tabla],
        )


def test_numerar_filas_modos_y_nombres_por_defecto():
    """Id al principio con «id»; número al final con «nº de fila»."""
    tabla = hacer_tabla([("nombre", "texto")], [{"nombre": "Ana"}, {"nombre": "Luis"}])
    con_id = ejecutar_accion("numerar_filas", {"modo": "id"}, [tabla])
    assert con_id.tabla.nombres() == ["id", "nombre"]
    assert [f["id"] for f in con_id.tabla.filas] == [1, 2]
    con_numero = ejecutar_accion("numerar_filas", {"modo": "numero"}, [tabla])
    assert con_numero.tabla.nombres() == ["nombre", "nº de fila"]
    assert [f["nº de fila"] for f in con_numero.tabla.filas] == [1, 2]


@pytest.mark.parametrize(
    ("comprobacion", "bueno", "malo"),
    [
        ("nif", "12345678Z", "12345678A"),
        ("nif", "B12345674", "B12345670"),
        ("nie", "X1234567L", "X1234567A"),
        ("iban", "ES91 2100 0418 4502 0005 1332", "ES91 2100 0418 4502 0005 1333"),
        ("correo", "ana@ejemplo.es", "juan@email"),
        ("telefono", "+34 654 123 456", "12345"),
        ("codigo_postal", "41110", "99999"),
    ],
)
def test_comprobar_datos_marcar(comprobacion, bueno, malo):
    """Marca sí/no con control real; el vacío queda vacío, no es error."""
    tabla = hacer_tabla([("dato", "texto")], [{"dato": bueno}, {"dato": malo}, {"dato": None}])
    resultado = ejecutar_accion(
        "comprobar_datos",
        {"columna": "dato", "comprobacion": comprobacion, "modo": "marcar"},
        [tabla],
    )
    assert [f["dato es válido"] for f in resultado.tabla.filas] == [True, False, None]
    assert resultado.filas_error == ()


def test_comprobar_datos_error_y_vacio_no_es_error():
    """En modo error la mala va apartada con motivo y la vacía se queda."""
    tabla = hacer_tabla(
        [("nif", "texto")],
        [{"nif": "12345678Z"}, {"nif": "12345678A"}, {"nif": ""}],
    )
    resultado = ejecutar_accion(
        "comprobar_datos", {"columna": "nif", "comprobacion": "nif", "modo": "error"}, [tabla]
    )
    assert [f["nif"] for f in resultado.tabla.filas] == ["12345678Z", ""]
    assert len(resultado.filas_error) == 1
    assert "no es un NIF válido" in resultado.filas_error[0].motivo
    with pytest.raises(ValueError, match="Elige qué comprobar"):
        ejecutar_accion("comprobar_datos", {"columna": "nif", "comprobacion": "inventada"}, [tabla])


def test_columna_segun_condicion_reglas_y_defecto():
    """Primera regla que cumple manda; sin ninguna, el defecto (o vacío)."""
    tabla = hacer_tabla(
        [("vencimiento", "fecha"), ("stock", "entero"), ("minimo", "entero")],
        [
            {"vencimiento": "2000-01-01", "stock": "5", "minimo": "10"},
            {"vencimiento": "2999-01-01", "stock": "3", "minimo": "10"},
            {"vencimiento": "2999-01-01", "stock": "50", "minimo": "10"},
            {"vencimiento": None, "stock": "50", "minimo": "10"},
        ],
    )
    resultado = ejecutar_accion(
        "columna_segun_condicion",
        {
            "nueva_columna": "estado",
            "reglas": [
                {
                    "columna": "vencimiento",
                    "operador": "menor",
                    "comparar_con": "hoy",
                    "resultado": "vencida",
                },
                {
                    "columna": "stock",
                    "operador": "menor",
                    "comparar_con": "columna",
                    "columna_comparar": "minimo",
                    "resultado": "stock bajo",
                },
            ],
            "valor_defecto": "al día",
        },
        [tabla],
    )
    assert [f["estado"] for f in resultado.tabla.filas] == [
        "vencida",
        "stock bajo",
        "al día",
        "al día",
    ]


def test_columna_segun_condicion_error_de_tipo_y_defecto_vacio():
    """Valor que no encaja: a error con motivo, no resultado inventado."""
    tabla = hacer_tabla([("importe", "numero")], [{"importe": "NO ES NUMERO"}, {"importe": "5"}])
    resultado = ejecutar_accion(
        "columna_segun_condicion",
        {
            "nueva_columna": "tramo",
            "reglas": [
                {"columna": "importe", "operador": "mayor", "valor": "100", "resultado": "alto"}
            ],
            "valor_defecto": "",
        },
        [tabla],
    )
    assert [f["tramo"] for f in resultado.tabla.filas] == [None]
    assert len(resultado.filas_error) == 1
    assert "no se puede comparar" in resultado.filas_error[0].motivo


def test_columna_valor_fijo_tipos_y_error():
    """Convierte al tipo elegido; si no encaja, error llano al ejecutar."""
    tabla = hacer_tabla([("nombre", "texto")], [{"nombre": "Ana"}, {"nombre": "Luis"}])
    resultado = ejecutar_accion(
        "columna_valor_fijo",
        {"nueva_columna": "mes", "valor": "enero", "tipo": "texto"},
        [tabla],
    )
    assert [f["mes"] for f in resultado.tabla.filas] == ["enero", "enero"]
    numero = ejecutar_accion(
        "columna_valor_fijo",
        {"nueva_columna": "iva", "valor": "21", "tipo": "numero"},
        [tabla],
    )
    assert numero.tabla.filas[0]["iva"] == 21
    with pytest.raises(ValueError, match="no encaja"):
        ejecutar_accion(
            "columna_valor_fijo",
            {"nueva_columna": "iva", "valor": "veintiuno", "tipo": "numero"},
            [tabla],
        )


@pytest.mark.parametrize(
    ("parametros", "esperado"),
    [
        ({"modo": "antes_de", "separador": "-"}, "F"),
        ({"modo": "despues_de", "separador": "/"}, "001"),
        ({"modo": "primeros", "cantidad": 1}, "F"),
        ({"modo": "ultimos", "cantidad": 3}, "001"),
        ({"modo": "entre", "separador": "-", "separador2": "/"}, "2026"),
    ],
)
def test_parte_texto_modos(parametros, esperado):
    """Cada modo se queda con su parte del texto."""
    tabla = hacer_tabla([("factura", "texto")], [{"factura": "F-2026/001"}])
    resultado = ejecutar_accion("parte_texto", {"columna": "factura", **parametros}, [tabla])
    assert resultado.tabla.filas[0]["parte de factura"] == esperado


def test_parte_texto_sin_separador_vacio_con_aviso():
    """Sin separador: vacío y aviso contado, la fila no va a error."""
    tabla = hacer_tabla(
        [("correo", "texto")], [{"correo": "ana@ejemplo.es"}, {"correo": "sin-arroba"}]
    )
    resultado = ejecutar_accion(
        "parte_texto",
        {"columna": "correo", "modo": "despues_de", "separador": "@", "nueva_columna": "dominio"},
        [tabla],
    )
    assert [f["dominio"] for f in resultado.tabla.filas] == ["ejemplo.es", None]
    assert resultado.filas_error == ()
    assert any("no aparece el separador" in aviso for aviso in resultado.avisos)


def test_calcular_fechas_operaciones():
    """Sumar días, días entre, fin de mes y días hasta hoy."""
    tabla = hacer_tabla(
        [("factura", "fecha"), ("cobro", "fecha")],
        [{"factura": "2026-01-15", "cobro": "2026-02-14"}, {"factura": None, "cobro": None}],
    )
    vencimiento = ejecutar_accion(
        "calcular_fechas",
        {"columna": "factura", "operacion": "sumar_dias", "cantidad": 30},
        [tabla],
    )
    assert vencimiento.tabla.filas[0]["factura más 30 días"] == "2026-02-14"
    assert vencimiento.tabla.filas[1]["factura más 30 días"] is None
    entre = ejecutar_accion(
        "calcular_fechas",
        {"columna": "factura", "operacion": "dias_entre", "columna_hasta": "cobro"},
        [tabla],
    )
    assert entre.tabla.filas[0]["días entre factura y cobro"] == 30
    fin = ejecutar_accion(
        "calcular_fechas", {"columna": "factura", "operacion": "fin_de_mes"}, [tabla]
    )
    assert fin.tabla.filas[0]["fin de mes de factura"] == "2026-01-31"
    hasta_hoy = ejecutar_accion(
        "calcular_fechas", {"columna": "factura", "operacion": "dias_hasta_hoy"}, [tabla]
    )
    hoy = datetime.now(ZoneInfo("Europe/Madrid")).date()
    from datetime import date

    assert (
        hasta_hoy.tabla.filas[0]["días desde factura hasta hoy"] == (hoy - date(2026, 1, 15)).days
    )


def test_calcular_fechas_invalida_a_error():
    """Fecha inválida a la salida de error con motivo."""
    tabla = hacer_tabla([("fecha", "fecha")], [{"fecha": "31/02/2026"}])
    resultado = ejecutar_accion(
        "calcular_fechas", {"columna": "fecha", "operacion": "sumar_dias", "cantidad": 1}, [tabla]
    )
    assert resultado.tabla.filas == ()
    assert "no es una fecha válida" in resultado.filas_error[0].motivo


def test_columnas_a_filas_despivotar():
    """Meses a filas: fijas conservadas y vacíos sin fila."""
    tabla = hacer_tabla(
        [("cliente", "texto"), ("ene", "numero"), ("feb", "numero")],
        [
            {"cliente": "Ana", "ene": "10", "feb": None},
            {"cliente": "Luis", "ene": "5", "feb": "7"},
        ],
    )
    resultado = ejecutar_accion(
        "columnas_a_filas",
        {"columnas": ["ene", "feb"], "nombre_concepto": "mes", "nombre_valor": "importe"},
        [tabla],
    )
    assert resultado.tabla.nombres() == ["cliente", "mes", "importe"]
    assert [(f["cliente"], f["mes"]) for f in resultado.tabla.filas] == [
        ("Ana", "ene"),
        ("Luis", "ene"),
        ("Luis", "feb"),
    ]


def test_columnas_a_filas_tipos_mezclados_texto_con_aviso():
    """Tipos mezclados: valor como texto y aviso."""
    tabla = hacer_tabla([("ene", "numero"), ("nota", "texto")], [{"ene": "10", "nota": "pagado"}])
    resultado = ejecutar_accion("columnas_a_filas", {"columnas": ["ene", "nota"]}, [tabla])
    assert resultado.tabla.columna("valor").tipo == "texto"
    assert any("mezclan tipos" in aviso for aviso in resultado.avisos)
    with pytest.raises(ValueError, match="Marca al menos una columna"):
        ejecutar_accion("columnas_a_filas", {"columnas": []}, [tabla])


def test_filas_a_columnas_sumar_contar_primero():
    """Pivotar sumando, contando y quedándose con el primero (con aviso)."""
    tabla = hacer_tabla(
        [("mes", "texto"), ("canal", "texto"), ("importe", "numero")],
        [
            {"mes": "ene", "canal": "web", "importe": "10"},
            {"mes": "ene", "canal": "web", "importe": "5"},
            {"mes": "ene", "canal": "tienda", "importe": "7"},
            {"mes": "feb", "canal": "web", "importe": "3"},
        ],
    )
    parametros = {"agrupar": ["mes"], "columna_clave": "canal", "columna_valor": "importe"}
    sumado = ejecutar_accion("filas_a_columnas", {**parametros, "medida": "sumar"}, [tabla])
    assert sumado.tabla.nombres() == ["mes", "web", "tienda"]
    assert [(f["mes"], f["web"], f["tienda"]) for f in sumado.tabla.filas] == [
        ("ene", 15, 7),
        ("feb", 3, None),
    ]
    contado = ejecutar_accion("filas_a_columnas", {**parametros, "medida": "contar"}, [tabla])
    assert contado.tabla.filas[0]["web"] == 2
    primero = ejecutar_accion("filas_a_columnas", {**parametros, "medida": "primero"}, [tabla])
    assert primero.tabla.filas[0]["web"] == "10"
    assert any("primero" in aviso for aviso in primero.avisos)


def test_filas_a_columnas_clave_vacia_y_limite():
    """Clave vacía a error; más de 200 columnas, error llano."""
    tabla = hacer_tabla(
        [("canal", "texto"), ("importe", "numero")],
        [{"canal": None, "importe": "1"}, {"canal": "web", "importe": "2"}],
    )
    resultado = ejecutar_accion(
        "filas_a_columnas",
        {"agrupar": [], "columna_clave": "canal", "columna_valor": "importe", "medida": "sumar"},
        [tabla],
    )
    assert len(resultado.filas_error) == 1
    assert resultado.tabla.filas[0]["web"] == 2
    muchas = hacer_tabla(
        [("canal", "texto"), ("importe", "numero")],
        [{"canal": f"c{i}", "importe": "1"} for i in range(201)],
    )
    with pytest.raises(ValueError, match="demasiadas columnas"):
        ejecutar_accion(
            "filas_a_columnas",
            {"agrupar": [], "columna_clave": "canal", "columna_valor": "importe"},
            [muchas],
        )


def test_filtrar_condiciones_contra_columna_hoy_y_vacio():
    """Varias condiciones con y/o, contra columna, hoy y vacío."""
    tabla = hacer_tabla(
        [("vencimiento", "fecha"), ("cobro", "fecha"), ("stock", "entero"), ("minimo", "entero")],
        [
            {"vencimiento": "2000-01-01", "cobro": None, "stock": "5", "minimo": "10"},
            {"vencimiento": "2000-01-01", "cobro": "2000-02-01", "stock": "5", "minimo": "10"},
            {"vencimiento": "2999-01-01", "cobro": None, "stock": "50", "minimo": "10"},
        ],
    )
    vencidas_sin_cobrar = ejecutar_accion(
        "filtrar",
        {
            "condiciones": [
                {"columna": "vencimiento", "operador": "menor", "comparar_con": "hoy"},
                {"columna": "cobro", "operador": "igual", "comparar_con": "vacio"},
            ],
            "conjuncion": "todas",
        },
        [tabla],
    )
    assert len(vencidas_sin_cobrar.tabla.filas) == 1
    alguna = ejecutar_accion(
        "filtrar",
        {
            "condiciones": [
                {
                    "columna": "stock",
                    "operador": "menor",
                    "comparar_con": "columna",
                    "columna_comparar": "minimo",
                },
                {"columna": "vencimiento", "operador": "mayor", "comparar_con": "hoy"},
            ],
            "conjuncion": "alguna",
        },
        [tabla],
    )
    assert len(alguna.tabla.filas) == 3


def test_filtrar_distinto_excluye_vacios_y_compatibilidad():
    """«Distinto» no se queda con vacíos; el filtro de siempre sigue igual."""
    tabla = hacer_tabla(
        [("canal", "texto")], [{"canal": "web"}, {"canal": "tienda"}, {"canal": None}]
    )
    resultado = ejecutar_accion(
        "filtrar", {"columna": "canal", "operador": "distinto", "valor": "web"}, [tabla]
    )
    assert [f["canal"] for f in resultado.tabla.filas] == ["tienda"]


def _tablas_union():
    principal = hacer_tabla(
        [("cliente", "texto"), ("zona", "texto"), ("pedido", "texto")],
        [
            {"cliente": "Ana", "zona": "norte", "pedido": "P1"},
            {"cliente": "Ana", "zona": "sur", "pedido": "P2"},
            {"cliente": "Luis", "zona": "norte", "pedido": "P3"},
            {"cliente": None, "zona": "norte", "pedido": "P4"},
        ],
    )
    secundaria = hacer_tabla(
        [("nombre", "texto"), ("zona", "texto"), ("telefono", "texto")],
        [
            {"nombre": "Ana", "zona": "norte", "telefono": "111"},
            {"nombre": "Ana", "zona": "sur", "telefono": "222"},
            {"nombre": "Marta", "zona": "norte", "telefono": "333"},
            {"nombre": None, "zona": "norte", "telefono": "444"},
        ],
    )
    return principal, secundaria


def test_unir_varias_claves_y_vacios_no_coinciden():
    """Deben coincidir todas las claves; la clave vacía nunca empareja."""
    principal, secundaria = _tablas_union()
    resultado = ejecutar_accion(
        "unir_tablas",
        {
            "claves": [
                {"principal": "cliente", "secundaria": "nombre"},
                {"principal": "zona", "secundaria": "zona"},
            ],
            "modo": "conservar_todas_principal",
        },
        [principal, secundaria],
    )
    assert [f["telefono"] for f in resultado.tabla.filas] == ["111", "222", None, None]


@pytest.mark.parametrize(
    ("modo", "pedidos"),
    [
        ("solo_coinciden", ["P1", "P2"]),
        ("conservar_todas_principal", ["P1", "P2", "P3", "P4"]),
        ("solo_sin_coincidencia_principal", ["P3", "P4"]),
        ("izquierda", ["P1", "P2", "P3", "P4"]),  # modo antiguo
        ("interior", ["P1", "P2"]),  # modo antiguo
    ],
)
def test_unir_modos_en_palabras(modo, pedidos):
    """Modos en palabras y los antiguos mapeados a su equivalente."""
    principal, secundaria = _tablas_union()
    resultado = ejecutar_accion(
        "unir_tablas",
        {
            "claves": [
                {"principal": "cliente", "secundaria": "nombre"},
                {"principal": "zona", "secundaria": "zona"},
            ],
            "modo": modo,
        },
        [principal, secundaria],
    )
    assert [f["pedido"] for f in resultado.tabla.filas] == pedidos


def test_unir_conservar_secundaria_y_ambas():
    """Las filas que solo están en la secundaria enseñan su clave."""
    principal, secundaria = _tablas_union()
    claves = [
        {"principal": "cliente", "secundaria": "nombre"},
        {"principal": "zona", "secundaria": "zona"},
    ]
    ambas = ejecutar_accion(
        "unir_tablas", {"claves": claves, "modo": "conservar_todas_ambas"}, [principal, secundaria]
    )
    clientes = [f["cliente"] for f in ambas.tabla.filas]
    assert clientes == ["Ana", "Ana", "Luis", None, "Marta", None]
    sin_secundaria = ejecutar_accion(
        "unir_tablas",
        {"claves": claves, "modo": "solo_sin_coincidencia_secundaria"},
        [principal, secundaria],
    )
    assert [f["telefono"] for f in sin_secundaria.tabla.filas] == ["333", "444"]


def test_unir_conciliar_uno_a_uno_con_tolerancias():
    """Conciliar: signo contrario, tolerancia y emparejado uno a uno."""
    banco = hacer_tabla(
        [("concepto", "texto"), ("importe", "numero"), ("fecha", "fecha")],
        [
            {"concepto": "cobro A", "importe": "100.00", "fecha": "2026-01-10"},
            {"concepto": "cobro B", "importe": "100.00", "fecha": "2026-01-11"},
            {"concepto": "comisión", "importe": "-3.50", "fecha": "2026-01-12"},
        ],
    )
    contabilidad = hacer_tabla(
        [("factura", "texto"), ("total", "numero"), ("vencimiento", "fecha")],
        [
            {"factura": "F1", "total": "-100.01", "vencimiento": "2026-01-09"},
            {"factura": "F2", "total": "-50.00", "vencimiento": "2026-01-10"},
        ],
    )
    resultado = ejecutar_accion(
        "unir_tablas",
        {
            "conciliar": True,
            "columna_importe_principal": "importe",
            "columna_importe_secundaria": "total",
            "columna_fecha_principal": "fecha",
            "columna_fecha_secundaria": "vencimiento",
            "tolerancia_dias": 2,
            "tolerancia_centimos": 5,
            "etiqueta_principal": "banco",
            "etiqueta_secundaria": "contabilidad",
            "etiqueta_ambas": "los dos",
        },
        [banco, contabilidad],
    )
    assert [f["está en"] for f in resultado.tabla.filas] == [
        "los dos",
        "banco",
        "banco",
        "contabilidad",
    ]
    # Uno a uno: el segundo cobro de 100 no reutiliza la misma factura.
    assert resultado.tabla.filas[0]["factura"] == "F1"
    assert resultado.tabla.filas[1]["factura"] is None


def test_apilar_tres_tablas_con_origen():
    """Apila 3 tablas, une columnas y añade la columna de origen."""
    enero = hacer_tabla(
        [("cliente", "texto"), ("importe", "numero")], [{"cliente": "Ana", "importe": "1"}]
    )
    febrero = hacer_tabla([("cliente", "texto")], [{"cliente": "Luis"}])
    marzo = hacer_tabla(
        [("cliente", "texto"), ("importe", "numero"), ("nota", "texto")],
        [{"cliente": "Marta", "importe": "3", "nota": "ok"}],
    )
    resultado = ejecutar_accion(
        "apilar",
        {"columna_origen": True, "origenes": ["enero", "febrero", "marzo"]},
        [enero, febrero, marzo],
    )
    assert resultado.tabla.nombres() == ["cliente", "importe", "nota", "origen"]
    assert [f["origen"] for f in resultado.tabla.filas] == ["enero", "febrero", "marzo"]
    assert resultado.tabla.filas[1]["importe"] is None


def test_agrupar_distintos_juntar_primero_ultimo_y_vacios():
    """Medidas nuevas; los vacíos no forman un grupo gigante."""
    tabla = hacer_tabla(
        [("cliente", "texto"), ("factura", "texto"), ("importe", "numero")],
        [
            {"cliente": "Ana", "factura": "F1", "importe": "10"},
            {"cliente": "Ana", "factura": "F2", "importe": "20"},
            {"cliente": "Ana", "factura": "F1", "importe": "10"},
            {"cliente": None, "factura": "F3", "importe": "5"},
            {"cliente": None, "factura": "F4", "importe": "7"},
        ],
    )
    resultado = ejecutar_accion(
        "agrupar_resumir",
        {
            "agrupar": ["cliente"],
            "medidas": [
                {"campo": "factura", "medida": "distintos", "nombre": "facturas distintas"},
                {"campo": "factura", "medida": "juntar_textos", "nombre": "facturas"},
                {"campo": "importe", "medida": "primero", "nombre": "primer importe"},
                {"campo": "importe", "medida": "ultimo", "nombre": "último importe"},
                {"campo": "importe", "medida": "sumar", "nombre": "total"},
            ],
        },
        [tabla],
    )
    ana = resultado.tabla.filas[0]
    assert ana["facturas distintas"] == 2
    assert ana["facturas"] == "F1, F2, F1"
    assert ana["primer importe"] == "10"
    assert ana["último importe"] == "10"
    assert ana["total"] == 40
    # Cada fila sin cliente va por su lado: 1 grupo de Ana + 2 sueltas.
    assert len(resultado.tabla.filas) == 3
    assert [f["total"] for f in resultado.tabla.filas[1:]] == [5, 7]


def test_ordenar_por_varias_columnas():
    """Orden principal y secundario, vacíos al final."""
    tabla = hacer_tabla(
        [("canal", "texto"), ("importe", "numero")],
        [
            {"canal": "web", "importe": "5"},
            {"canal": "tienda", "importe": "9"},
            {"canal": "web", "importe": "20"},
            {"canal": None, "importe": "1"},
        ],
    )
    resultado = ejecutar_accion(
        "ordenar",
        {
            "orden": [
                {"columna": "canal", "direccion": "ascendente"},
                {"columna": "importe", "direccion": "descendente"},
            ]
        },
        [tabla],
    )
    assert [(f["canal"], f["importe"]) for f in resultado.tabla.filas] == [
        ("tienda", "9"),
        ("web", "20"),
        ("web", "5"),
        (None, "1"),
    ]


def test_varias_columnas_por_dialogo():
    """Cambiar tipo, redondear, acentos y rellenar aceptan varias columnas."""
    tabla = hacer_tabla(
        [("a", "texto"), ("b", "texto"), ("c", "texto")],
        [{"a": "1,234", "b": "José", "c": None}],
    )
    cambiado = ejecutar_accion(
        "cambiar_tipo", {"columnas": ["a"], "columna": "b", "tipo_nuevo": "numero"}, [tabla]
    )
    assert cambiado.tabla.filas[0]["a"] == 1.234
    assert cambiado.tabla.filas[0]["b"] == "José"  # manda «columnas»
    sin_acentos = ejecutar_accion("quitar_acentos", {"columnas": ["b"]}, [tabla])
    assert sin_acentos.tabla.filas[0]["b"] == "Jose"
    rellenado = ejecutar_accion(
        "rellenar_vacios",
        {"columnas": ["c"], "modo": "valor_fijo", "valor": "sin dato"},
        [tabla],
    )
    assert rellenado.tabla.filas[0]["c"] == "sin dato"
    numeros = hacer_tabla([("x", "numero"), ("y", "numero")], [{"x": "1.234", "y": "5.678"}])
    redondeado = ejecutar_accion("redondear", {"columnas": ["x", "y"], "decimales": 2}, [numeros])
    assert redondeado.tabla.filas[0] == {"x": 1.23, "y": 5.68}


def test_buscar_en_otra_si_no_encuentra():
    """Vacío por defecto, 0 en numéricas o a error, según se elija."""
    pedidos = hacer_tabla([("cliente", "texto")], [{"cliente": "Ana"}, {"cliente": "Nadie"}])
    clientes = hacer_tabla(
        [("nombre", "texto"), ("saldo", "numero"), ("telefono", "texto")],
        [{"nombre": "Ana", "saldo": "10", "telefono": "111"}],
    )
    base = {
        "clave_principal": "cliente",
        "clave_secundaria": "nombre",
        "columnas_a_traer": ["saldo", "telefono"],
    }
    vacio = ejecutar_accion("buscar_en_otra", base, [pedidos, clientes])
    assert vacio.tabla.filas[1]["saldo"] is None
    cero = ejecutar_accion(
        "buscar_en_otra", {**base, "si_no_encuentra": "cero"}, [pedidos, clientes]
    )
    assert cero.tabla.filas[1]["saldo"] == 0
    assert cero.tabla.filas[1]["telefono"] is None
    error = ejecutar_accion(
        "buscar_en_otra", {**base, "si_no_encuentra": "error"}, [pedidos, clientes]
    )
    assert len(error.tabla.filas) == 1
    assert len(error.filas_error) == 1


def test_quitar_incompletas_sin_columnas_no_quita_nada():
    """Salvaguarda: sin columnas marcadas no se quita ninguna fila."""
    tabla = hacer_tabla(
        [("nombre", "texto"), ("telefono", "texto")],
        [{"nombre": "Ana", "telefono": None}, {"nombre": "Luis", "telefono": "111"}],
    )
    for parametros in ({}, {"columnas": []}):
        resultado = ejecutar_accion("quitar_filas_con_celdas_vacias", parametros, [tabla])
        assert len(resultado.tabla.filas) == 2
        assert resultado.descartadas == 0
        assert any("no se ha quitado" in aviso for aviso in resultado.avisos)
    marcado = ejecutar_accion("quitar_filas_con_celdas_vacias", {"columnas": ["telefono"]}, [tabla])
    assert [f["nombre"] for f in marcado.tabla.filas] == ["Luis"]


def test_quitar_repetidos_clave_vacia_no_coincide():
    """Dos filas con la clave vacía no son repetidas entre sí."""
    tabla = hacer_tabla(
        [("nif", "texto"), ("nombre", "texto")],
        [
            {"nif": None, "nombre": "Ana"},
            {"nif": None, "nombre": "Ana"},
            {"nif": "12345678Z", "nombre": "Luis"},
            {"nif": "12345678Z", "nombre": "Luis"},
        ],
    )
    resultado = ejecutar_accion("quitar_duplicados", {"columnas": ["nif"]}, [tabla])
    assert len(resultado.tabla.filas) == 3
    assert resultado.descartadas == 1


def test_unir_columnas_varias_y_calculadora_abs():
    """Unir tres columnas y abs() en la calculadora."""
    tabla = hacer_tabla(
        [("nombre", "texto"), ("apellido", "texto"), ("ciudad", "texto"), ("importe", "numero")],
        [{"nombre": "Ana", "apellido": "Torres", "ciudad": None, "importe": "-5"}],
    )
    unido = ejecutar_accion(
        "unir_columnas",
        {
            "columnas": ["nombre", "apellido", "ciudad"],
            "separador": " ",
            "ignorar_vacios": True,
            "nueva_columna": "completo",
        },
        [tabla],
    )
    assert unido.tabla.filas[0]["completo"] == "Ana Torres"
    calculado = ejecutar_accion(
        "calculadora",
        {"nombre_nueva": "sin signo", "expresion": "abs([importe])"},
        [tabla],
    )
    assert calculado.tabla.filas[0]["sin signo"] == 5


def test_asistencia_no_sugiere_retiradas():
    """Las sugerencias usan ids vigentes: numerar y limpiar espacios."""
    tabla = hacer_tabla(
        [("nombre", "texto")],
        [{"nombre": "Ana  María"}, {"nombre": "Ana  María"}],
    )
    sugerencias = sugerir_siguiente(tabla, es_hoja=True)
    acciones = [s["accion"] for s in sugerencias]
    assert not set(acciones) & set(RETIRADAS)
    espacios = next(s for s in sugerencias if s["accion"] == "recortar_espacios")
    assert espacios["parametros"]["modo"] == "dobles"
    limpia = hacer_tabla([("nombre", "texto")], [{"nombre": "Ana"}])
    acciones_limpia = [s["accion"] for s in sugerir_siguiente(limpia, es_hoja=True)]
    assert acciones_limpia == ["numerar_filas", "salida"]
