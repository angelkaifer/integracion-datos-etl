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
        "entornos": [],
    }
    base.update(datos)
    return base


_CATALOGO = (
    _plantilla(
        id="conciliar-banco-facturas",
        entornos=["autonomo", "gestoria"],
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
        entornos=["autonomo", "gestoria"],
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
        entornos=["tienda"],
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
        entornos=["ecommerce"],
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
        entornos=["agencia"],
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
        entornos=["restaurante"],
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
        entornos=["constructora"],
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
        entornos=["clinica", "academia"],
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
        id="consolidar-sedes-analista",
        entornos=["analista"],
        nombre="Consolidar ventas de varias sedes",
        sector="Empresa y análisis",
        tipos_negocio=["analista de datos", "macroempresa", "empresa", "analista"],
        ritmo="mensual",
        para_quien="Para consolidar exportaciones de varias sedes en un resumen mensual.",
        necesitas="Pedidos con sede, fecha e importe.",
        obtienes="Pedidos e importe por sede y mes.",
        descripcion=(
            "Resume pedidos e importe por sede y mes. Espera columnas: sede, fecha, importe."
        ),
        que_no_hace="No se conecta a tus sistemas: trabaja con las exportaciones que sueltes.",
        palabras_clave=["sedes", "consolidar", "analista", "macroempresa", "mensual"],
        fuentes=[
            _fuente(
                "pedidos",
                "pedidos-sedes.csv",
                "Suelta aquí tus pedidos — CSV o Excel con sede, fecha e importe. Aún sin cargar",
                [("sede", "texto"), ("fecha", "fecha"), ("importe", "numero")],
            )
        ],
        pasos=[
            _paso(
                "mes",
                "sacar_parte_fecha",
                "Sacar el mes",
                {"columna": "fecha", "parte": "mes_anno", "nueva_columna": "mes"},
                ["pedidos"],
            ),
            _paso(
                "resumen",
                "agrupar_resumir",
                "Resumir por sede y mes",
                {
                    "agrupar": ["sede", "mes"],
                    "medidas": [
                        {"campo": None, "medida": "contar", "nombre": "pedidos"},
                        {"campo": "importe", "medida": "sumar", "nombre": "importe_total"},
                    ],
                },
                ["mes"],
            ),
        ],
        salida={"nombre": "Ventas por sede y mes", "entrada": "resumen"},
        informe={
            "nombre": "Importe por sede",
            "agrupar": ["sede"],
            "medida": "sumar",
            "campo_medida": "importe_total",
        },
    ),
    _plantilla(
        id="descuadres-almacen-distribuidora",
        entornos=["distribuidora"],
        nombre="Descuadres de almacén",
        sector="Distribución y almacén",
        tipos_negocio=["distribuidora", "almacén", "distribución", "logística"],
        ritmo="semanal",
        para_quien="Para cruzar el stock del programa con el recuento de estanterías.",
        necesitas="Stock del programa + recuento físico por referencia.",
        obtienes="Diferencia por referencia y qué cuadra o no.",
        descripcion=(
            "Cruza por referencia el stock del programa con el contado. "
            "Espera en programa: referencia, stock_sistema; en recuento: "
            "referencia, stock_contado."
        ),
        que_no_hace="No ajusta tu almacén ni tu programa: señala los descuadres.",
        palabras_clave=["distribuidora", "almacen", "recuento", "descuadre", "stock"],
        fuentes=[
            _fuente(
                "sistema",
                "stock-programa.csv",
                "Suelta aquí el stock del programa — CSV o Excel con "
                "referencia y stock_sistema. Aún sin cargar",
                [("referencia", "texto"), ("stock_sistema", "entero")],
            ),
            _fuente(
                "recuento",
                "recuento.csv",
                "Suelta aquí tu recuento — CSV o Excel con referencia y "
                "stock_contado. Aún sin cargar",
                [("referencia", "texto"), ("stock_contado", "entero")],
            ),
        ],
        pasos=[
            _paso(
                "cruce",
                "buscar_en_otra",
                "Traer lo contado de cada referencia",
                {
                    "clave_principal": "referencia",
                    "clave_secundaria": "referencia",
                    "columnas_a_traer": ["stock_contado"],
                },
                ["sistema", "recuento"],
            ),
            _paso(
                "diferencia",
                "calculadora",
                "Diferencia contado menos programa",
                {
                    "nombre_nueva": "diferencia",
                    "expresion": "[stock_contado] - [stock_sistema]",
                },
                ["cruce"],
            ),
            _paso(
                "situacion",
                "columna_segun_condicion",
                "Marcar si cuadra",
                {
                    "nueva_columna": "situacion",
                    "reglas": [
                        {
                            "columna": "diferencia",
                            "operador": "igual",
                            "valor": "0",
                            "resultado": "cuadra",
                        }
                    ],
                    "valor_defecto": "descuadre",
                },
                ["diferencia"],
            ),
        ],
        salida={"nombre": "Descuadres por referencia", "entrada": "situacion"},
        informe={
            "nombre": "Referencias por situación",
            "agrupar": ["situacion"],
            "medida": "contar",
            "campo_medida": None,
        },
    ),
    _plantilla(
        id="leads-portales-inmobiliaria",
        entornos=["inmobiliaria"],
        nombre="Leads de portales sin repetidos",
        sector="Inmobiliaria",
        tipos_negocio=["inmobiliaria", "agencia inmobiliaria"],
        ritmo="semanal",
        para_quien="Para juntar leads de portales sin contar dos veces a la misma persona.",
        necesitas="Leads con portal, cliente, correo y fecha.",
        obtienes="Un lead por correo, ordenado por fecha, y conteo por portal.",
        descripcion=(
            "Quita repetidos exactos por correo y ordena por fecha. "
            "Espera columnas: portal, cliente, correo, fecha."
        ),
        que_no_hace="No contacta con nadie ni fusiona parecidos: solo repetidos exactos.",
        palabras_clave=["inmobiliaria", "leads", "portales", "clientes", "demanda"],
        fuentes=[
            _fuente(
                "leads",
                "leads.csv",
                "Suelta aquí tus leads — CSV o Excel con portal, cliente, "
                "correo y fecha. Aún sin cargar",
                [
                    ("portal", "texto"),
                    ("cliente", "texto"),
                    ("correo", "email"),
                    ("fecha", "fecha"),
                ],
            )
        ],
        pasos=[
            _paso(
                "repetidos",
                "quitar_duplicados",
                "Quitar repetidos por correo",
                {"columnas": ["correo"]},
                ["leads"],
            ),
            _paso(
                "ordenar",
                "ordenar",
                "Ordenar por fecha",
                {"columna": "fecha", "direccion": "ascendente"},
                ["repetidos"],
            ),
        ],
        salida={"nombre": "Leads sin repetidos", "entrada": "ordenar"},
        informe={
            "nombre": "Leads por portal",
            "agrupar": ["portal"],
            "medida": "contar",
            "campo_medida": None,
        },
    ),
    _plantilla(
        id="produccion-calidad-fabrica",
        entornos=["fabrica"],
        nombre="Producción y calidad por orden",
        sector="Fábrica e industria",
        tipos_negocio=["fábrica", "industria", "producción"],
        ritmo="semanal",
        para_quien="Para ver por orden cuánto se fabricó bien y cuánto se desechó.",
        necesitas="Partes de turno con orden, piezas buenas y malas.",
        obtienes="Piezas buenas, malas, total y porcentaje bueno por orden.",
        descripcion=(
            "Resume los partes por orden y calcula el porcentaje bueno. "
            "Espera columnas: orden, turno, piezas_buenas, piezas_malas."
        ),
        que_no_hace="No para máquinas ni planifica producción: resume tus partes.",
        palabras_clave=["fabrica", "produccion", "calidad", "orden", "turno", "piezas"],
        fuentes=[
            _fuente(
                "partes",
                "partes-turno.csv",
                "Suelta aquí tus partes de turno — CSV o Excel con orden, "
                "turno, piezas_buenas y piezas_malas. Aún sin cargar",
                [
                    ("orden", "texto"),
                    ("turno", "texto"),
                    ("piezas_buenas", "entero"),
                    ("piezas_malas", "entero"),
                ],
            )
        ],
        pasos=[
            _paso(
                "por_orden",
                "agrupar_resumir",
                "Resumir por orden",
                {
                    "agrupar": ["orden"],
                    "medidas": [
                        {"campo": "piezas_buenas", "medida": "sumar", "nombre": "buenas"},
                        {"campo": "piezas_malas", "medida": "sumar", "nombre": "malas"},
                    ],
                },
                ["partes"],
            ),
            _paso(
                "total",
                "calculadora",
                "Total de piezas",
                {"nombre_nueva": "total", "expresion": "[buenas] + [malas]"},
                ["por_orden"],
            ),
            _paso(
                "porcentaje",
                "calculadora",
                "Porcentaje de piezas buenas",
                {
                    "nombre_nueva": "porcentaje_buenas",
                    "expresion": "[buenas] / [total] * 100",
                },
                ["total"],
            ),
        ],
        salida={"nombre": "Producción por orden", "entrada": "porcentaje"},
        informe={
            "nombre": "Piezas buenas por orden",
            "agrupar": ["orden"],
            "medida": "sumar",
            "campo_medida": "buenas",
        },
    ),
    _plantilla(
        id="renovaciones-correduria",
        entornos=["correduria"],
        nombre="Renovaciones de pólizas",
        sector="Seguros",
        tipos_negocio=["correduría", "seguros", "corredor de seguros"],
        ritmo="mensual",
        para_quien="Para que ninguna renovación se escape por fecha.",
        necesitas="Pólizas con cliente, ramo, prima, vencimiento y estado.",
        obtienes="Pólizas no anuladas ordenadas por urgencia de vencimiento.",
        descripcion=(
            "Aparta las anuladas y ordena por vencimiento. Espera "
            "columnas: cliente, ramo, prima, vencimiento, estado "
            "(en estado, «anulada» para las canceladas)."
        ),
        que_no_hace="No renueva ni avisa a clientes: prepara la lista por urgencia.",
        palabras_clave=["correduria", "seguros", "polizas", "renovaciones", "cartera"],
        fuentes=[
            _fuente(
                "polizas",
                "polizas.csv",
                "Suelta aquí tus pólizas — CSV o Excel con cliente, ramo, "
                "prima, vencimiento y estado. Aún sin cargar",
                [
                    ("cliente", "texto"),
                    ("ramo", "texto"),
                    ("prima", "numero"),
                    ("vencimiento", "fecha"),
                    ("estado", "texto"),
                ],
            )
        ],
        pasos=[
            _paso(
                "vigentes",
                "filtrar",
                "Quedarse con las no anuladas",
                {"columna": "estado", "operador": "distinto", "valor": "anulada"},
                ["polizas"],
            ),
            _paso(
                "urgencia",
                "vencimientos_caducidades",
                "Ordenar por urgencia de vencimiento",
                {"columna": "vencimiento"},
                ["vigentes"],
            ),
        ],
        salida={"nombre": "Renovaciones por urgencia", "entrada": "urgencia"},
        informe={
            "nombre": "Prima por estado del vencimiento",
            "agrupar": ["estado del vencimiento"],
            "medida": "sumar",
            "campo_medida": "prima",
        },
    ),
    _plantilla(
        id="consumo-energia",
        entornos=["energia"],
        nombre="Consumo por suministro y mes",
        sector="Energía",
        tipos_negocio=["energía", "asesoría energética", "electricidad"],
        ritmo="mensual",
        para_quien="Para resumir la curva de carga por suministro sin sumar horas a mano.",
        necesitas="Lecturas o curva con suministro, fecha y kWh.",
        obtienes="kWh por suministro y mes.",
        descripcion=("Suma los kWh por suministro y mes. Espera columnas: suministro, fecha, kwh."),
        que_no_hace="No factura ni aplica tarifas oficiales: suma tu consumo.",
        palabras_clave=["energia", "consumo", "kwh", "cups", "curva", "suministro"],
        fuentes=[
            _fuente(
                "lecturas",
                "curva-consumo.csv",
                "Suelta aquí tu curva o lecturas — CSV o Excel con "
                "suministro, fecha y kwh. Aún sin cargar",
                [("suministro", "texto"), ("fecha", "fecha"), ("kwh", "numero")],
            )
        ],
        pasos=[
            _paso(
                "mes",
                "sacar_parte_fecha",
                "Sacar el mes",
                {"columna": "fecha", "parte": "mes_anno", "nueva_columna": "mes"},
                ["lecturas"],
            ),
            _paso(
                "resumen",
                "agrupar_resumir",
                "Consumo por suministro y mes",
                {
                    "agrupar": ["suministro", "mes"],
                    "medidas": [{"campo": "kwh", "medida": "sumar", "nombre": "kwh_total"}],
                },
                ["mes"],
            ),
        ],
        salida={"nombre": "Consumo por suministro y mes", "entrada": "resumen"},
        informe={
            "nombre": "Consumo por suministro",
            "agrupar": ["suministro"],
            "medida": "sumar",
            "campo_medida": "kwh_total",
        },
    ),
    _plantilla(
        id="entregas-cooperativa",
        entornos=["cooperativa"],
        nombre="Entregas por socio y parcela",
        sector="Cooperativa y campo",
        tipos_negocio=["cooperativa", "agrícola", "campo"],
        ritmo="mensual",
        para_quien="Para cerrar la campaña por socio sin sumar entregas a mano.",
        necesitas="Entregas con socio, parcela, kilos e importe.",
        obtienes="Kilos, importe y precio medio por kilo por socio y parcela.",
        descripcion=(
            "Resume entregas por socio y parcela. Espera columnas: socio, parcela, kilos, importe."
        ),
        que_no_hace="No liquida ni paga a socios: prepara las cifras de campaña.",
        palabras_clave=["cooperativa", "socios", "parcela", "entregas", "campana"],
        fuentes=[
            _fuente(
                "entregas",
                "entregas.csv",
                "Suelta aquí tus entregas — CSV o Excel con socio, parcela, "
                "kilos e importe. Aún sin cargar",
                [
                    ("socio", "texto"),
                    ("parcela", "texto"),
                    ("kilos", "numero"),
                    ("importe", "numero"),
                ],
            )
        ],
        pasos=[
            _paso(
                "resumen",
                "agrupar_resumir",
                "Resumir por socio y parcela",
                {
                    "agrupar": ["socio", "parcela"],
                    "medidas": [
                        {"campo": "kilos", "medida": "sumar", "nombre": "kilos_total"},
                        {"campo": "importe", "medida": "sumar", "nombre": "importe_total"},
                    ],
                },
                ["entregas"],
            ),
            _paso(
                "precio",
                "calculadora",
                "Precio medio por kilo",
                {
                    "nombre_nueva": "precio_por_kilo",
                    "expresion": "[importe_total] / [kilos_total]",
                },
                ["resumen"],
            ),
        ],
        salida={"nombre": "Entregas por socio y parcela", "entrada": "precio"},
        informe={
            "nombre": "Kilos por socio",
            "agrupar": ["socio"],
            "medida": "sumar",
            "campo_medida": "kilos_total",
        },
    ),
    _plantilla(
        id="ejecucion-presupuestaria-municipal",
        entornos=["municipal"],
        nombre="Ejecución presupuestaria por capítulo",
        sector="Administración y municipal",
        tipos_negocio=["municipal", "ayuntamiento", "administración"],
        ritmo="trimestral",
        para_quien="Para publicar la ejecución por capítulo con lo pendiente a la vista.",
        necesitas="Partidas con capítulo, crédito y obligaciones.",
        obtienes="Crédito, obligaciones, pendiente y porcentaje ejecutado por capítulo.",
        descripcion=(
            "Resume por capítulo y calcula lo pendiente. Espera columnas: "
            "capitulo, partida, credito, obligaciones."
        ),
        que_no_hace="No certifica la contabilidad oficial: prepara la foto para revisarla.",
        palabras_clave=["municipal", "ayuntamiento", "presupuesto", "ejecucion", "transparencia"],
        fuentes=[
            _fuente(
                "partidas",
                "ejecucion.csv",
                "Suelta aquí tu ejecución — CSV o Excel con capitulo, "
                "partida, credito y obligaciones. Aún sin cargar",
                [
                    ("capitulo", "texto"),
                    ("partida", "texto"),
                    ("credito", "numero"),
                    ("obligaciones", "numero"),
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
                        {"campo": "credito", "medida": "sumar", "nombre": "credito_total"},
                        {
                            "campo": "obligaciones",
                            "medida": "sumar",
                            "nombre": "obligaciones_total",
                        },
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
                    "expresion": "[credito_total] - [obligaciones_total]",
                },
                ["por_capitulo"],
            ),
            _paso(
                "ejecutado",
                "calculadora",
                "Porcentaje ejecutado",
                {
                    "nombre_nueva": "porcentaje_ejecutado",
                    "expresion": "[obligaciones_total] / [credito_total] * 100",
                },
                ["pendiente"],
            ),
        ],
        salida={"nombre": "Ejecución por capítulo", "entrada": "ejecutado"},
        informe={
            "nombre": "Crédito por capítulo",
            "agrupar": ["capitulo"],
            "medida": "sumar",
            "campo_medida": "credito_total",
        },
    ),
    _plantilla(
        id="horas-rrhh",
        entornos=["rrhh"],
        nombre="Horas por empleado y centro",
        sector="Recursos humanos",
        tipos_negocio=["rrhh", "recursos humanos", "personal"],
        ritmo="mensual",
        para_quien="Para preparar la prenómina con horas por persona y centro.",
        necesitas="Fichajes o jornadas con empleado, centro, fecha y horas.",
        obtienes="Jornadas y horas por empleado y centro.",
        descripcion=(
            "Resume jornadas y horas por empleado y centro. Espera "
            "columnas: empleado, centro, fecha, horas. Usa códigos, "
            "sin nombres, si lo prefieres."
        ),
        que_no_hace="No hace nóminas ni juzga incidencias: suma las horas que traes.",
        palabras_clave=["rrhh", "horas", "fichajes", "jornada", "prenomina", "centro"],
        fuentes=[
            _fuente(
                "fichajes",
                "fichajes.csv",
                "Suelta aquí tus fichajes — CSV o Excel con empleado, "
                "centro, fecha y horas. Aún sin cargar",
                [
                    ("empleado", "texto"),
                    ("centro", "texto"),
                    ("fecha", "fecha"),
                    ("horas", "numero"),
                ],
            )
        ],
        pasos=[
            _paso(
                "resumen",
                "agrupar_resumir",
                "Horas por empleado y centro",
                {
                    "agrupar": ["empleado", "centro"],
                    "medidas": [
                        {"campo": None, "medida": "contar", "nombre": "jornadas"},
                        {"campo": "horas", "medida": "sumar", "nombre": "horas_total"},
                    ],
                },
                ["fichajes"],
            )
        ],
        salida={"nombre": "Horas por empleado y centro", "entrada": "resumen"},
        informe={
            "nombre": "Horas por centro",
            "agrupar": ["centro"],
            "medida": "sumar",
            "campo_medida": "horas_total",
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
