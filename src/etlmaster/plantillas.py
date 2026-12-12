"""Catálogo de plantillas por tipo de negocio, como datos extensibles.

Cada plantilla es un dict declarativo: metadatos para el asistente
«¿Qué quieres resolver?» (sector, tipos de negocio, ritmo, palabras
clave, para quién, qué necesita y qué obtiene) y el flujo como grafo
(fuentes-hueco sin datos, pasos con sus entradas por clave, salida e
informe preparados). Añadir una plantilla nueva es añadir un dict a
``_CATALOGO``: la interfaz y la creación de proyecto no cambian.

Ninguna plantilla trae datos precargados: las fuentes quedan como
huecos que dicen qué archivo soltar y con qué columnas.
"""

import copy


def _fuente(clave, nombre, hueco, columnas):
    """Fuente-hueco de una plantilla: nombre esperado y columnas."""
    return {"clave": clave, "nombre": nombre, "hueco": hueco, "columnas": columnas}


def _paso(clave, accion, nombre, parametros, entradas):
    """Paso del flujo con las claves de sus entradas (fuente o paso)."""
    return {
        "clave": clave,
        "accion": accion,
        "nombre": nombre,
        "parametros": parametros,
        "entradas": entradas,
    }


def _plantilla(**datos):
    """Plantilla completa con valores por defecto de metadatos."""
    base = {
        "sector": "General",
        "tipos_negocio": [],
        "ritmo": "cuando lo necesites",
        "para_quien": "",
        "necesitas": "",
        "obtienes": "",
        "palabras_clave": [],
        "informe": None,
    }
    base.update(datos)
    return base


_CATALOGO = (
    _plantilla(
        id="conciliar-banco-facturas",
        nombre="Conciliar banco con facturas",
        sector="Autónomo y gestoría",
        tipos_negocio=["autónomo", "gestoría", "pyme", "asesoría"],
        ritmo="mensual",
        para_quien="Para quien cierra el mes cruzando el banco a mano.",
        necesitas="Extracto del banco + tus facturas emitidas y recibidas.",
        obtienes="Cobros y pagos conciliados y descuadres por revisar.",
        descripcion=(
            "Cruza tus facturas con los movimientos del banco por importe, "
            "con el signo según el tipo de factura. Espera en facturas: "
            "numero, cliente, tipo (emitida/recibida), fecha, total; en "
            "banco: fecha, concepto, importe."
        ),
        que_no_hace="No reclama ni paga nada: solo señala qué cuadra y qué no.",
        palabras_clave=["banco", "conciliar", "cobros", "pagos", "descuadre", "cierre"],
        fuentes=[
            _fuente(
                "facturas",
                "facturas.csv",
                "Suelta aquí tus facturas — CSV o Excel con numero, cliente, "
                "tipo, fecha y total. Aún sin cargar",
                [
                    ("numero", "texto"),
                    ("cliente", "texto"),
                    ("tipo", "texto"),
                    ("fecha", "fecha"),
                    ("total", "numero"),
                ],
            ),
            _fuente(
                "banco",
                "extracto-banco.csv",
                "Suelta aquí tu extracto del banco — CSV o Excel con fecha, "
                "concepto e importe. Aún sin cargar",
                [("fecha", "fecha"), ("concepto", "texto"), ("importe", "numero")],
            ),
        ],
        pasos=[
            _paso(
                "conciliar",
                "unir_tablas",
                "Conciliar facturas con el banco",
                {
                    "conciliar": True,
                    "columna_importe_principal": "total",
                    "columna_importe_secundaria": "importe",
                    "etiqueta_principal": "solo facturas",
                    "etiqueta_secundaria": "solo banco",
                    "etiqueta_ambas": "conciliada",
                    "signo_importes": "segun_valor",
                    "columna_signo_principal": "tipo",
                    "valor_signo_cambiado": "emitida",
                    "reparto_agrupado": True,
                },
                ["facturas", "banco"],
            )
        ],
        salida={"nombre": "Conciliación banco y facturas", "entrada": "conciliar"},
        informe={
            "nombre": "Resultado de la conciliación",
            "agrupar": ["está en"],
            "medida": "contar",
            "campo_medida": None,
        },
    ),
    _plantilla(
        id="resumen-trimestral-autonomo",
        nombre="Resumen trimestral del autónomo",
        sector="Autónomo y gestoría",
        tipos_negocio=["autónomo", "gestoría", "asesoría"],
        ritmo="trimestral",
        para_quien="Para preparar el trimestre sin sumar facturas a mano.",
        necesitas="Tus facturas emitidas y recibidas del trimestre.",
        obtienes="Base, IVA y total por trimestre y tipo de factura.",
        descripcion=(
            "Agrupa base, IVA y total por trimestre y tipo. Espera columnas: "
            "numero, tipo (emitida/recibida), fecha, base, iva, total."
        ),
        que_no_hace="No presenta impuestos ni calcula el modelo oficial: prepara las cifras.",
        palabras_clave=["trimestre", "iva", "autonomo", "impuestos", "modelo"],
        fuentes=[
            _fuente(
                "facturas",
                "facturas.csv",
                "Suelta aquí tus facturas — CSV o Excel con numero, tipo, "
                "fecha, base, iva y total. Aún sin cargar",
                [
                    ("numero", "texto"),
                    ("tipo", "texto"),
                    ("fecha", "fecha"),
                    ("base", "numero"),
                    ("iva", "numero"),
                    ("total", "numero"),
                ],
            )
        ],
        pasos=[
            _paso(
                "trimestre",
                "sacar_parte_fecha",
                "Sacar el trimestre",
                {"columna": "fecha", "parte": "trimestre_anno", "nueva_columna": "trimestre"},
                ["facturas"],
            ),
            _paso(
                "resumen",
                "agrupar_resumir",
                "Resumir por trimestre y tipo",
                {
                    "agrupar": ["trimestre", "tipo"],
                    "medidas": [
                        {"campo": "base", "medida": "sumar", "nombre": "base_total"},
                        {"campo": "iva", "medida": "sumar", "nombre": "iva_total"},
                        {"campo": "total", "medida": "sumar", "nombre": "total"},
                    ],
                },
                ["trimestre"],
            ),
        ],
        salida={"nombre": "Resumen trimestral", "entrada": "resumen"},
        informe={
            "nombre": "Total por tipo de factura",
            "agrupar": ["tipo"],
            "medida": "sumar",
            "campo_medida": "total",
        },
    ),
    _plantilla(
        id="ventas-stock-tienda",
        nombre="Ventas y stock de tienda",
        sector="Comercio",
        tipos_negocio=["tienda", "comercio", "retail"],
        ritmo="semanal",
        para_quien="Para ver qué se vende y qué está a punto de acabarse.",
        necesitas="Ventas por producto + tu inventario actual.",
        obtienes="Unidades e importe vendidos, stock y aviso de reposición.",
        descripcion=(
            "Resume ventas por producto y las cruza con el inventario. "
            "Espera en ventas: producto, unidades, importe; en inventario: "
            "producto, stock, stock_minimo, precio."
        ),
        que_no_hace="No hace pedidos al proveedor: señala qué conviene reponer.",
        palabras_clave=["tienda", "ventas", "stock", "inventario", "reposicion"],
        fuentes=[
            _fuente(
                "ventas",
                "ventas.csv",
                "Suelta aquí tus ventas — CSV o Excel con producto, "
                "unidades e importe. Aún sin cargar",
                [("producto", "texto"), ("unidades", "entero"), ("importe", "numero")],
            ),
            _fuente(
                "inventario",
                "inventario.csv",
                "Suelta aquí tu inventario — CSV o Excel con producto, "
                "stock, stock_minimo y precio. Aún sin cargar",
                [
                    ("producto", "texto"),
                    ("stock", "entero"),
                    ("stock_minimo", "entero"),
                    ("precio", "numero"),
                ],
            ),
        ],
        pasos=[
            _paso(
                "por_producto",
                "agrupar_resumir",
                "Ventas por producto",
                {
                    "agrupar": ["producto"],
                    "medidas": [
                        {"campo": "unidades", "medida": "sumar", "nombre": "unidades_vendidas"},
                        {"campo": "importe", "medida": "sumar", "nombre": "importe_vendido"},
                    ],
                },
                ["ventas"],
            ),
            _paso(
                "con_stock",
                "buscar_en_otra",
                "Traer el stock de cada producto",
                {
                    "clave_principal": "producto",
                    "clave_secundaria": "producto",
                    "columnas_a_traer": ["stock", "stock_minimo", "precio"],
                },
                ["por_producto", "inventario"],
            ),
            _paso(
                "situacion",
                "columna_segun_condicion",
                "Marcar qué hay que reponer",
                {
                    "nueva_columna": "situacion",
                    "reglas": [
                        {
                            "columna": "stock",
                            "operador": "igual",
                            "valor": "0",
                            "resultado": "sin stock",
                        },
                        {
                            "columna": "stock",
                            "operador": "menor",
                            "comparar_con": "columna",
                            "columna_comparar": "stock_minimo",
                            "resultado": "por debajo del mínimo",
                        },
                    ],
                    "valor_defecto": "correcto",
                },
                ["con_stock"],
            ),
        ],
        salida={"nombre": "Ventas y stock por producto", "entrada": "situacion"},
        informe={
            "nombre": "Productos por situación de stock",
            "agrupar": ["situacion"],
            "medida": "contar",
            "campo_medida": None,
        },
    ),
    _plantilla(
        id="pedidos-tienda-online",
        nombre="Pedidos de tienda online",
        sector="Comercio",
        tipos_negocio=["tienda online", "ecommerce", "comercio"],
        ritmo="mensual",
        para_quien="Para ver ventas por mes y canal sin pelear con la exportación.",
        necesitas="La exportación de pedidos de tu tienda online.",
        obtienes="Pedidos e importe por mes y canal.",
        descripcion=(
            "Resume pedidos e importe por mes y canal. Espera columnas: "
            "id_pedido, fecha, canal, cliente, importe, estado."
        ),
        que_no_hace="No se conecta a tu tienda: trabaja con el archivo que exportes.",
        palabras_clave=["pedidos", "online", "ecommerce", "canal", "ventas"],
        fuentes=[
            _fuente(
                "pedidos",
                "pedidos.csv",
                "Suelta aquí tus pedidos — CSV o Excel con id_pedido, fecha, "
                "canal, cliente, importe y estado. Aún sin cargar",
                [
                    ("id_pedido", "texto"),
                    ("fecha", "fecha"),
                    ("canal", "texto"),
                    ("cliente", "texto"),
                    ("importe", "numero"),
                    ("estado", "texto"),
                ],
            )
        ],
        pasos=[
            _paso("limpiar", "quitar_filas_vacias", "Quitar filas vacías", {}, ["pedidos"]),
            _paso(
                "mes",
                "sacar_parte_fecha",
                "Sacar el mes",
                {"columna": "fecha", "parte": "mes_anno", "nueva_columna": "mes"},
                ["limpiar"],
            ),
            _paso(
                "resumen",
                "agrupar_resumir",
                "Pedidos por mes y canal",
                {
                    "agrupar": ["mes", "canal"],
                    "medidas": [
                        {"campo": None, "medida": "contar", "nombre": "pedidos"},
                        {"campo": "importe", "medida": "sumar", "nombre": "importe_total"},
                    ],
                },
                ["mes"],
            ),
        ],
        salida={"nombre": "Pedidos por mes y canal", "entrada": "resumen"},
        informe={
            "nombre": "Importe por canal",
            "agrupar": ["canal"],
            "medida": "sumar",
            "campo_medida": "importe_total",
        },
    ),
    _plantilla(
        id="informe-mensual-agencia",
        nombre="Informe mensual de agencia",
        sector="Agencia y marketing",
        tipos_negocio=["agencia", "marketing", "publicidad"],
        ritmo="mensual",
        para_quien="Para cerrar el mes de cada cliente con coste por conversión y retorno.",
        necesitas="Resultados de campañas por cliente y canal.",
        obtienes="Inversión, conversiones, ingresos, coste por conversión y retorno.",
        descripcion=(
            "Calcula coste por conversión y retorno por cliente y canal. "
            "Espera columnas: cliente, mes, canal, inversion, conversiones, ingresos."
        ),
        que_no_hace="No descarga datos de las plataformas: usa tu exportación.",
        palabras_clave=["agencia", "campanas", "marketing", "cpa", "roas", "clientes"],
        fuentes=[
            _fuente(
                "campanas",
                "campanas.csv",
                "Suelta aquí tus campañas — CSV o Excel con cliente, mes, "
                "canal, inversion, conversiones e ingresos. Aún sin cargar",
                [
                    ("cliente", "texto"),
                    ("mes", "texto"),
                    ("canal", "texto"),
                    ("inversion", "numero"),
                    ("conversiones", "entero"),
                    ("ingresos", "numero"),
                ],
            )
        ],
        pasos=[
            _paso(
                "resumen",
                "agrupar_resumir",
                "Resumir por cliente, mes y canal",
                {
                    "agrupar": ["cliente", "mes", "canal"],
                    "medidas": [
                        {"campo": "inversion", "medida": "sumar", "nombre": "inversion_total"},
                        {
                            "campo": "conversiones",
                            "medida": "sumar",
                            "nombre": "conversiones_total",
                        },
                        {"campo": "ingresos", "medida": "sumar", "nombre": "ingresos_total"},
                    ],
                },
                ["campanas"],
            ),
            _paso(
                "cpa",
                "calculadora",
                "Coste por conversión",
                {
                    "nombre_nueva": "coste_por_conversion",
                    "expresion": "[inversion_total] / [conversiones_total]",
                },
                ["resumen"],
            ),
            _paso(
                "retorno",
                "calculadora",
                "Retorno de la inversión",
                {
                    "nombre_nueva": "retorno",
                    "expresion": "[ingresos_total] / [inversion_total]",
                },
                ["cpa"],
            ),
        ],
        salida={"nombre": "Informe mensual por cliente", "entrada": "retorno"},
        informe={
            "nombre": "Inversión por cliente",
            "agrupar": ["cliente"],
            "medida": "sumar",
            "campo_medida": "inversion_total",
        },
    ),
    _plantilla(
        id="food-cost-restaurante",
        nombre="Food cost de restaurante",
        sector="Hostelería",
        tipos_negocio=["restaurante", "bar", "hostelería", "cocina"],
        ritmo="mensual",
        para_quien="Para saber qué plato gana dinero y cuál se lo come.",
        necesitas="Ventas por plato + coste de cada plato.",
        obtienes="Ingreso, coste y porcentaje de coste por plato.",
        descripcion=(
            "Cruza ventas con el coste unitario de cada plato. Espera en "
            "ventas: plato, unidades, precio; en costes: plato, coste_unitario."
        ),
        que_no_hace="No calcula escandallos ni precios: usa el coste que ya tienes.",
        palabras_clave=["restaurante", "food cost", "platos", "cocina", "margen"],
        fuentes=[
            _fuente(
                "ventas",
                "ventas-platos.csv",
                "Suelta aquí tus ventas por plato — CSV o Excel con plato, "
                "unidades y precio. Aún sin cargar",
                [("plato", "texto"), ("unidades", "entero"), ("precio", "numero")],
            ),
            _fuente(
                "costes",
                "costes-platos.csv",
                "Suelta aquí el coste de cada plato — CSV o Excel con plato "
                "y coste_unitario. Aún sin cargar",
                [("plato", "texto"), ("coste_unitario", "numero")],
            ),
        ],
        pasos=[
            _paso(
                "por_plato",
                "agrupar_resumir",
                "Ventas por plato",
                {
                    "agrupar": ["plato"],
                    "medidas": [
                        {"campo": "unidades", "medida": "sumar", "nombre": "unidades_vendidas"},
                        {"campo": "precio", "medida": "media", "nombre": "precio_medio"},
                    ],
                },
                ["ventas"],
            ),
            _paso(
                "con_coste",
                "buscar_en_otra",
                "Traer el coste de cada plato",
                {
                    "clave_principal": "plato",
                    "clave_secundaria": "plato",
                    "columnas_a_traer": ["coste_unitario"],
                },
                ["por_plato", "costes"],
            ),
            _paso(
                "ingreso",
                "calculadora",
                "Ingreso por plato",
                {
                    "nombre_nueva": "ingreso",
                    "expresion": "[unidades_vendidas] * [precio_medio]",
                },
                ["con_coste"],
            ),
            _paso(
                "coste",
                "calculadora",
                "Coste por plato",
                {
                    "nombre_nueva": "coste_total",
                    "expresion": "[unidades_vendidas] * [coste_unitario]",
                },
                ["ingreso"],
            ),
            _paso(
                "porcentaje",
                "calculadora",
                "Porcentaje de coste sobre ingreso",
                {
                    "nombre_nueva": "food_cost_porcentaje",
                    "expresion": "[coste_total] / [ingreso] * 100",
                },
                ["coste"],
            ),
        ],
        salida={"nombre": "Food cost por plato", "entrada": "porcentaje"},
        informe={
            "nombre": "Coste total por plato",
            "agrupar": ["plato"],
            "medida": "sumar",
            "campo_medida": "coste_total",
        },
    ),
    _plantilla(
        id="control-economico-obra",
        nombre="Control económico de obra",
        sector="Construcción",
        tipos_negocio=["constructora", "obra", "reformas"],
        ritmo="mensual",
        para_quien="Para ver por capítulo cuánto queda de presupuesto.",
        necesitas="Partidas con presupuesto y certificado hasta hoy.",
        obtienes="Presupuesto, certificado, pendiente y porcentaje ejecutado por capítulo.",
        descripcion=(
            "Resume por capítulo y calcula lo pendiente. Espera columnas: "
            "capitulo, partida, presupuesto, certificado."
        ),
        que_no_hace="No certifica ni factura: prepara el control para revisarlo.",
        palabras_clave=["obra", "construccion", "capitulos", "certificacion", "presupuesto"],
        fuentes=[
            _fuente(
                "partidas",
                "partidas-obra.csv",
                "Suelta aquí tus partidas — CSV o Excel con capitulo, "
                "partida, presupuesto y certificado. Aún sin cargar",
                [
                    ("capitulo", "texto"),
                    ("partida", "texto"),
                    ("presupuesto", "numero"),
                    ("certificado", "numero"),
                ],
            )
        ],
        pasos=[
            _paso(
                "por_capitulo",
                "agrupar_resumir",
                "Resumir por capítulo",
                {
                    "agrupar": ["capitulo"],
                    "medidas": [
                        {"campo": "presupuesto", "medida": "sumar", "nombre": "presupuesto_total"},
                        {"campo": "certificado", "medida": "sumar", "nombre": "certificado_total"},
                    ],
                },
                ["partidas"],
            ),
            _paso(
                "pendiente",
                "calculadora",
                "Pendiente por capítulo",
                {
                    "nombre_nueva": "pendiente",
                    "expresion": "[presupuesto_total] - [certificado_total]",
                },
                ["por_capitulo"],
            ),
            _paso(
                "ejecutado",
                "calculadora",
                "Porcentaje ejecutado",
                {
                    "nombre_nueva": "porcentaje_ejecutado",
                    "expresion": "[certificado_total] / [presupuesto_total] * 100",
                },
                ["pendiente"],
            ),
        ],
        salida={"nombre": "Control económico por capítulo", "entrada": "ejecutado"},
        informe={
            "nombre": "Presupuesto por capítulo",
            "agrupar": ["capitulo"],
            "medida": "sumar",
            "campo_medida": "presupuesto_total",
        },
    ),
    _plantilla(
        id="cobros-impagos",
        nombre="Cobros e impagos",
        sector="Academia y clínica",
        tipos_negocio=["academia", "clínica", "escuela", "consulta"],
        ritmo="semanal",
        para_quien="Para tener la lista de cuotas pendientes ordenada por urgencia.",
        necesitas="Cuotas con cliente, importe, vencimiento y estado.",
        obtienes="Impagos ordenados: vencidos primero, con días de retraso.",
        descripcion=(
            "Se queda con lo no pagado y lo ordena por vencimiento. Espera "
            "columnas: cliente, concepto, cuota, vencimiento, estado "
            "(en estado, «pagada» para las cobradas)."
        ),
        que_no_hace="No reclama ni envía avisos: prepara la lista para que la revises.",
        palabras_clave=["impagos", "cobros", "cuotas", "academia", "clinica", "vencidas"],
        fuentes=[
            _fuente(
                "cuotas",
                "cuotas.csv",
                "Suelta aquí tus cuotas — CSV o Excel con cliente, concepto, "
                "cuota, vencimiento y estado. Aún sin cargar",
                [
                    ("cliente", "texto"),
                    ("concepto", "texto"),
                    ("cuota", "numero"),
                    ("vencimiento", "fecha"),
                    ("estado", "texto"),
                ],
            )
        ],
        pasos=[
            _paso(
                "pendientes",
                "filtrar",
                "Quedarse con lo no pagado",
                {"columna": "estado", "operador": "distinto", "valor": "pagada"},
                ["cuotas"],
            ),
            _paso(
                "urgencia",
                "vencimientos_caducidades",
                "Ordenar por urgencia de vencimiento",
                {"columna": "vencimiento"},
                ["pendientes"],
            ),
        ],
        salida={"nombre": "Cobros pendientes por urgencia", "entrada": "urgencia"},
        informe={
            "nombre": "Importe pendiente por estado",
            "agrupar": ["estado del vencimiento"],
            "medida": "sumar",
            "campo_medida": "cuota",
        },
    ),
    _plantilla(
        id="preparar-facturas-vencidas",
        nombre="Preparar facturas vencidas",
        descripcion=(
            "Deja la lista de facturas vencidas y sin pagar lista para "
            "revisar, ordenada por vencimiento. Espera columnas: "
            "numero, cliente, fecha_vencimiento, importe, estado "
            "(en estado, «pagada» para las cobradas)."
        ),
        para_quien="Para revisar qué facturas han vencido sin pagar.",
        necesitas="Tu lista de facturas con vencimiento y estado.",
        obtienes="Facturas vencidas ordenadas por vencimiento.",
        que_no_hace=(
            "No reclama el pago ni envía nada a nadie: solo prepara la lista para que la revises."
        ),
        palabras_clave=["facturas", "vencidas", "cobros"],
        fuentes=[
            _fuente(
                "facturas",
                "facturas.csv",
                "Suelta aquí tus facturas — CSV o Excel con numero, cliente, "
                "fecha_vencimiento, importe y estado. Aún sin cargar",
                [
                    ("numero", "texto"),
                    ("cliente", "texto"),
                    ("fecha_vencimiento", "fecha"),
                    ("importe", "numero"),
                    ("estado", "texto"),
                ],
            )
        ],
        pasos=[
            _paso("limpiar", "quitar_filas_vacias", "Quitar filas vacías", {}, ["facturas"]),
            _paso(
                "situacion",
                "columna_segun_condicion",
                "Marcar la situación de cada factura",
                {
                    "nueva_columna": "situacion",
                    "reglas": [
                        {
                            "columna": "estado",
                            "operador": "igual",
                            "valor": "pagada",
                            "resultado": "pagada",
                        },
                        {
                            "columna": "fecha_vencimiento",
                            "operador": "menor",
                            "comparar_con": "hoy",
                            "resultado": "vencida",
                        },
                    ],
                    "valor_defecto": "en plazo",
                },
                ["limpiar"],
            ),
            _paso(
                "vencidas",
                "filtrar",
                "Quedarse con las vencidas",
                {"columna": "situacion", "operador": "igual", "valor": "vencida"},
                ["situacion"],
            ),
            _paso(
                "ordenar",
                "ordenar",
                "Ordenar por vencimiento",
                {"columna": "fecha_vencimiento", "direccion": "ascendente"},
                ["vencidas"],
            ),
        ],
        salida={"nombre": "Facturas vencidas", "entrada": "ordenar"},
        informe={
            "nombre": "Importe vencido por cliente",
            "agrupar": ["cliente"],
            "medida": "sumar",
            "campo_medida": "importe",
        },
    ),
    _plantilla(
        id="preparar-clientes-sin-repetidos",
        nombre="Preparar la lista de clientes sin repetidos",
        descripcion=(
            "Limpia espacios, aparta las filas sin correo y deja un "
            "cliente por correo, ordenado por nombre. Espera "
            "columnas: nombre, correo, telefono."
        ),
        para_quien="Para dejar tu lista de clientes limpia de repetidos exactos.",
        necesitas="Tu lista de clientes con correo.",
        obtienes="Un cliente por correo, ordenado por nombre.",
        que_no_hace=(
            "No fusiona clientes parecidos ni borra nada de tu "
            "programa de clientes: solo prepara una lista sin "
            "repetidos exactos por correo."
        ),
        palabras_clave=["clientes", "duplicados", "correo", "limpiar"],
        fuentes=[
            _fuente(
                "clientes",
                "clientes.csv",
                "Suelta aquí tus clientes — CSV o Excel con nombre, correo "
                "y telefono. Aún sin cargar",
                [("nombre", "texto"), ("correo", "email"), ("telefono", "texto")],
            )
        ],
        pasos=[
            _paso(
                "espacios",
                "recortar_espacios",
                "Limpiar espacios",
                {"columnas": ["nombre", "correo"], "modo": "ambos"},
                ["clientes"],
            ),
            _paso(
                "sin_correo",
                "quitar_filas_con_celdas_vacias",
                "Quitar filas sin correo",
                {"columnas": ["correo"]},
                ["espacios"],
            ),
            _paso(
                "repetidos",
                "quitar_duplicados",
                "Quitar repetidos por correo",
                {"columnas": ["correo"]},
                ["sin_correo"],
            ),
            _paso(
                "ordenar",
                "ordenar",
                "Ordenar por nombre",
                {"columna": "nombre", "direccion": "ascendente"},
                ["repetidos"],
            ),
        ],
        salida={"nombre": "Clientes sin repetidos", "entrada": "ordenar"},
    ),
    _plantilla(
        id="preparar-inventario",
        nombre="Preparar el inventario para revisar",
        descripcion=(
            "Señala qué productos están sin stock o por debajo del "
            "mínimo y calcula el valor de lo que hay en almacén. "
            "Espera columnas: producto, stock, stock_minimo, precio."
        ),
        para_quien="Para revisar qué falta en el almacén y cuánto vale.",
        necesitas="Tu inventario con stock, mínimo y precio.",
        obtienes="Productos señalados y valor en almacén.",
        que_no_hace="No hace pedidos ni cambia tu almacén: solo señala qué conviene revisar.",
        palabras_clave=["inventario", "stock", "almacen"],
        fuentes=[
            _fuente(
                "inventario",
                "inventario.csv",
                "Suelta aquí tu inventario — CSV o Excel con producto, "
                "stock, stock_minimo y precio. Aún sin cargar",
                [
                    ("producto", "texto"),
                    ("stock", "entero"),
                    ("stock_minimo", "entero"),
                    ("precio", "numero"),
                ],
            )
        ],
        pasos=[
            _paso("limpiar", "quitar_filas_vacias", "Quitar filas vacías", {}, ["inventario"]),
            _paso(
                "situacion",
                "columna_segun_condicion",
                "Marcar la situación de cada producto",
                {
                    "nueva_columna": "situacion",
                    "reglas": [
                        {
                            "columna": "stock",
                            "operador": "igual",
                            "valor": "0",
                            "resultado": "sin stock",
                        },
                        {
                            "columna": "stock",
                            "operador": "menor",
                            "comparar_con": "columna",
                            "columna_comparar": "stock_minimo",
                            "resultado": "por debajo del mínimo",
                        },
                    ],
                    "valor_defecto": "correcto",
                },
                ["limpiar"],
            ),
            _paso(
                "valor",
                "calculadora",
                "Calcular el valor en almacén",
                {"nombre_nueva": "valor_en_almacen", "expresion": "[stock] * [precio]"},
                ["situacion"],
            ),
            _paso(
                "ordenar",
                "ordenar",
                "Ordenar por producto",
                {"columna": "producto", "direccion": "ascendente"},
                ["valor"],
            ),
        ],
        salida={"nombre": "Inventario para revisar", "entrada": "ordenar"},
        informe={
            "nombre": "Valor en almacén por situación",
            "agrupar": ["situacion"],
            "medida": "sumar",
            "campo_medida": "valor_en_almacen",
        },
    ),
)


def catalogo_plantillas() -> list[dict]:
    """Catálogo completo como datos nuevos en cada llamada.

    Returns:
        Lista de plantillas (copia profunda: mutarla no afecta al
        catálogo), en el orden de presentación del asistente.
    """
    return copy.deepcopy(list(_CATALOGO))


def plantilla_por_id(plantilla_id: str) -> dict | None:
    """Una plantilla del catálogo por su id, o ``None`` si no existe."""
    for plantilla in _CATALOGO:
        if plantilla["id"] == plantilla_id:
            return copy.deepcopy(plantilla)
    return None
