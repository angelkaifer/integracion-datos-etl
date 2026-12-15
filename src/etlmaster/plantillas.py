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
import unicodedata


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
        "tarea_llano": "",
        "ejemplo_guiado": None,
        "informe": None,
        "entornos": [],
        # Plantillas sectoriales contextualizadas (registro de tareas):
        # preguntas simples y mapeo de columnas; vacíos en el resto.
        "preguntas": [],
        "mapeo_columnas": {},
        "contextualizada": False,
        "tarea_id": None,
        "patron": None,
    }
    base.update(datos)
    return base


def _ejemplo(entrada, salida):
    """Ejemplo guiado ficticio: qué entra y qué sale, sin datos reales.

    Solo se enseña en la tarjeta de la plantilla; no se carga nada ni
    se crea proyecto hasta que la persona pulsa «Usar esta plantilla».
    """
    return {"entrada": entrada, "salida": salida}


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
                    "reparto": True,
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
        palabras_clave=[
            "trimestre",
            "iva",
            "autonomo",
            "impuestos",
            "modelo",
            "asesoria",
            "fiscal",
            "gestoria",
            "nominas",
            "clientes",
        ],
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
                "ingreso_linea",
                "calculadora",
                "Ingreso de cada venta",
                {"nombre_nueva": "ingreso_linea", "expresion": "[unidades] * [precio]"},
                ["ventas"],
            ),
            _paso(
                "por_plato",
                "agrupar_resumir",
                "Ventas por plato",
                {
                    "agrupar": ["plato"],
                    "medidas": [
                        {"campo": "unidades", "medida": "sumar", "nombre": "unidades_vendidas"},
                        {"campo": "ingreso_linea", "medida": "sumar", "nombre": "ingreso"},
                    ],
                },
                ["ingreso_linea"],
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
                "coste",
                "calculadora",
                "Coste por plato",
                {
                    "nombre_nueva": "coste_total",
                    "expresion": "[unidades_vendidas] * [coste_unitario]",
                },
                ["con_coste"],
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
        palabras_clave=[
            "obra",
            "construccion",
            "constructora",
            "capitulos",
            "certificacion",
            "certificaciones",
            "mediciones",
            "subcontratas",
            "subcontratistas",
            "gremios",
            "jefe de obra",
            "encargado",
            "partidas",
            "presupuesto",
            "desviacion",
            "acopios",
            "materiales",
            "reformas",
            "edificacion",
            "promocion",
            "viviendas",
            "cuanto queda por certificar",
        ],
        tarea_llano="Soy una constructora y quiero ver cuánto queda por "
        "certificar en cada obra y capítulo.",
        ejemplo_guiado=_ejemplo(
            "Partidas ficticias: capítulo «Cimentación», "
            "presupuesto 10.000 € y certificado 6.000 €.",
            "Cimentación: pendiente 4.000 €, ejecutado el 60 %. Sin "
            "tus datos: solo para ver el recorrido.",
        ),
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
        tipos_negocio=[
            "analista de datos",
            "macroempresa",
            "empresa",
            "analista",
            "integrador de datos",
            "consultora de datos",
        ],
        ritmo="mensual",
        para_quien="Para consolidar exportaciones de varias sedes en un resumen mensual.",
        necesitas="Pedidos con sede, fecha e importe.",
        obtienes="Pedidos e importe por sede y mes.",
        descripcion=(
            "Resume pedidos e importe por sede y mes. Espera columnas: sede, fecha, importe."
        ),
        que_no_hace="No se conecta a tus sistemas: trabaja con las exportaciones que sueltes.",
        palabras_clave=[
            "sedes",
            "consolidar",
            "analista",
            "macroempresa",
            "mensual",
            "integrador",
            "integracion",
            "migracion",
            "sistemas",
            "erp",
        ],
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
        palabras_clave=[
            "distribuidora",
            "distribucion",
            "mayorista",
            "almacen",
            "recuento",
            "descuadre",
            "stock",
            "existencias",
            "inventario",
            "reparto",
            "repartidor",
            "rutas",
            "albaranes",
            "albaran",
            "cajas",
            "palets",
            "pedidos",
            "clientes",
            "furgoneta",
            "entregas",
            "genero",
            "mercancia",
            "picking",
            "referencias",
            "roturas",
            "mermas",
            "lo que dice el programa no cuadra con las estanterias",
        ],
        tarea_llano="Somos una distribuidora y lo que dice el programa "
        "no cuadra con las estanterías.",
        ejemplo_guiado=_ejemplo(
            "Recuento ficticio: referencia A1, programa 10, contado 8.",
            "A1: diferencia −2, marcada «descuadre» para revisarla. "
            "Sin tus datos: solo para ver el recorrido.",
        ),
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
        palabras_clave=[
            "energia",
            "consumo",
            "kwh",
            "cups",
            "curva",
            "suministro",
            "luz",
            "factura electrica",
            "placas solares",
            "autoconsumo",
            "fotovoltaica",
            "comercializadora",
            "contador",
            "lecturas",
            "tarifa",
            "peajes",
            "potencia",
            "excedentes",
            "vertido",
            "gas",
            "calefaccion",
            "cuanto gasto de luz cada mes",
        ],
        tarea_llano="Quiero saber cuánto gasto de luz (o genero con "
        "placas) cada mes y por suministro.",
        ejemplo_guiado=_ejemplo(
            "Lecturas ficticias de un suministro: 10 kWh un día y 9,5 kWh al siguiente.",
            "Ese mes suma 19,5 kWh para ese suministro. Sin tus datos: solo para ver el recorrido.",
        ),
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
        palabras_clave=[
            "municipal",
            "ayuntamiento",
            "presupuesto",
            "ejecucion",
            "transparencia",
            "intervencion",
            "tesoreria",
            "gasto publico",
            "capitulos",
            "partidas presupuestarias",
            "obligaciones reconocidas",
            "credito disponible",
            "concejalia",
            "pleno",
            "administracion local",
            "corporacion",
            "recaudacion",
            "cuanto presupuesto queda",
        ],
        tarea_llano="Trabajo en un ayuntamiento y quiero publicar "
        "cuánto presupuesto queda por capítulo.",
        ejemplo_guiado=_ejemplo(
            "Partidas ficticias: capítulo 1, crédito 1.500 € y obligaciones 1.300 €.",
            "Capítulo 1: pendiente 200 €, ejecutado el 86,7 %. Sin "
            "tus datos: solo para ver el recorrido.",
        ),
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
        palabras_clave=[
            "rrhh",
            "recursos humanos",
            "horas",
            "fichajes",
            "fichar",
            "jornada",
            "prenomina",
            "nominas",
            "nomina",
            "vacaciones",
            "bajas",
            "altas",
            "turnos",
            "cuadrantes",
            "empleados",
            "plantilla",
            "personal",
            "absentismo",
            "horas extra",
            "extras",
            "convenio",
            "centro",
            "centro de trabajo",
            "control horario",
            "permisos",
            "contratos",
            "horas de cada empleado para la nomina",
        ],
        tarea_llano="Llevo RRHH y necesito las horas de cada empleado y "
        "centro para preparar la nómina.",
        ejemplo_guiado=_ejemplo(
            "Fichajes ficticios: E1 en Norte, 8 h un día y 7,5 h al siguiente.",
            "E1 · Norte: 2 jornadas, 15,5 horas. Sin tus datos: solo para ver el recorrido.",
        ),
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
        id="coste-rutas-transporte",
        entornos=["transporte"],
        nombre="Coste por camión y ruta",
        sector="Transporte y flota",
        tipos_negocio=["transporte", "empresa de transporte", "flota", "mensajería"],
        ritmo="mensual",
        para_quien="Para ver qué camión gasta más por kilómetro, sin sumar partes a mano.",
        necesitas="Viajes o partes con matrícula, fecha, kilómetros, litros e importe.",
        obtienes="Viajes, kilómetros, litros, coste por kilómetro y consumo a los 100.",
        descripcion=(
            "Resume por matrícula y calcula coste por kilómetro y litros "
            "a los 100. Espera columnas: matricula, conductor, fecha, "
            "kilometros, litros, importe."
        ),
        que_no_hace="No planifica rutas ni controla tacógrafos: resume tus partes de viaje.",
        palabras_clave=[
            "transporte",
            "camiones",
            "camion",
            "flota",
            "conductores",
            "conductor",
            "rutas",
            "kilometros",
            "gasoil",
            "combustible",
            "entregas",
            "portes",
            "carga",
            "mercancias",
            "vehiculos",
            "tacografo",
            "dietas",
            "peajes",
            "coste por kilometro",
        ],
        tarea_llano="Tengo camiones y quiero saber cuánto me cuesta cada ruta y cada vehículo.",
        ejemplo_guiado=_ejemplo(
            "Viajes ficticios: camión 1234ABC, 200 km, 60 litros, 90 €.",
            "1234ABC: 0,45 €/km y 30 litros a los 100. Sin tus datos: solo para ver el recorrido.",
        ),
        fuentes=[
            _fuente(
                "viajes",
                "viajes.csv",
                "Suelta aquí tus viajes — CSV o Excel con matricula, "
                "conductor, fecha, kilometros, litros e importe. Aún sin cargar",
                [
                    ("matricula", "texto"),
                    ("conductor", "texto"),
                    ("fecha", "fecha"),
                    ("kilometros", "numero"),
                    ("litros", "numero"),
                    ("importe", "numero"),
                ],
            )
        ],
        pasos=[
            _paso(
                "por_vehiculo",
                "agrupar_resumir",
                "Resumir por vehículo",
                {
                    "agrupar": ["matricula"],
                    "medidas": [
                        {"campo": None, "medida": "contar", "nombre": "viajes"},
                        {"campo": "kilometros", "medida": "sumar", "nombre": "kilometros_total"},
                        {"campo": "litros", "medida": "sumar", "nombre": "litros_total"},
                        {"campo": "importe", "medida": "sumar", "nombre": "importe_total"},
                    ],
                },
                ["viajes"],
            ),
            _paso(
                "coste_km",
                "calculadora",
                "Coste por kilómetro",
                {
                    "nombre_nueva": "coste_por_kilometro",
                    "expresion": "[importe_total] / [kilometros_total]",
                },
                ["por_vehiculo"],
            ),
            _paso(
                "consumo",
                "calculadora",
                "Litros a los 100 kilómetros",
                {
                    "nombre_nueva": "litros_a_los_100",
                    "expresion": "[litros_total] / [kilometros_total] * 100",
                },
                ["coste_km"],
            ),
        ],
        salida={"nombre": "Coste por vehículo", "entrada": "consumo"},
        informe={
            "nombre": "Kilómetros por vehículo",
            "agrupar": ["matricula"],
            "medida": "sumar",
            "campo_medida": "kilometros_total",
        },
    ),
    _plantilla(
        id="ocupacion-alojamiento",
        entornos=["alojamiento"],
        nombre="Ocupación e ingresos por mes y canal",
        sector="Alojamiento y turismo",
        tipos_negocio=["hotel", "hostal", "alojamiento", "casa rural", "apartamento turístico"],
        ritmo="mensual",
        para_quien="Para ver qué canal trae reservas y a qué precio por noche.",
        necesitas="Reservas con habitación, fecha de entrada, noches, importe y canal.",
        obtienes="Reservas, noches, ingresos e importe por noche por mes y canal.",
        descripcion=(
            "Resume reservas por mes de entrada y canal. Espera columnas: "
            "habitacion, fecha_entrada, noches, importe, canal."
        ),
        que_no_hace="No se conecta a Booking ni a tu PMS: trabaja con la exportación que sueltes.",
        palabras_clave=[
            "alojamiento",
            "hotel",
            "hostal",
            "apartamento turistico",
            "casa rural",
            "pension",
            "reservas",
            "huespedes",
            "habitaciones",
            "ocupacion",
            "pernoctaciones",
            "booking",
            "canal",
            "temporada",
            "recepcion",
            "precio por noche",
        ],
        tarea_llano="Llevo un alojamiento y quiero ver reservas, "
        "noches e ingresos por mes y canal.",
        ejemplo_guiado=_ejemplo(
            "Reservas ficticias de enero por web: 2 reservas, 5 noches, 400 €.",
            "Enero · web: 80 € por noche. Sin tus datos: solo para ver el recorrido.",
        ),
        fuentes=[
            _fuente(
                "reservas",
                "reservas.csv",
                "Suelta aquí tus reservas — CSV o Excel con habitacion, "
                "fecha_entrada, noches, importe y canal. Aún sin cargar",
                [
                    ("habitacion", "texto"),
                    ("fecha_entrada", "fecha"),
                    ("noches", "entero"),
                    ("importe", "numero"),
                    ("canal", "texto"),
                ],
            )
        ],
        pasos=[
            _paso(
                "mes",
                "sacar_parte_fecha",
                "Sacar el mes de entrada",
                {"columna": "fecha_entrada", "parte": "mes_anno", "nueva_columna": "mes"},
                ["reservas"],
            ),
            _paso(
                "resumen",
                "agrupar_resumir",
                "Reservas por mes y canal",
                {
                    "agrupar": ["mes", "canal"],
                    "medidas": [
                        {"campo": None, "medida": "contar", "nombre": "reservas"},
                        {"campo": "noches", "medida": "sumar", "nombre": "noches_total"},
                        {"campo": "importe", "medida": "sumar", "nombre": "importe_total"},
                    ],
                },
                ["mes"],
            ),
            _paso(
                "precio_noche",
                "calculadora",
                "Importe por noche",
                {
                    "nombre_nueva": "importe_por_noche",
                    "expresion": "[importe_total] / [noches_total]",
                },
                ["resumen"],
            ),
        ],
        salida={"nombre": "Ocupación por mes y canal", "entrada": "precio_noche"},
        informe={
            "nombre": "Ingresos por canal",
            "agrupar": ["canal"],
            "medida": "sumar",
            "campo_medida": "importe_total",
        },
    ),
    _plantilla(
        id="avisos-servicios-tecnicos",
        entornos=["servicios-tecnicos"],
        nombre="Avisos y reparaciones por técnico",
        sector="Servicios técnicos",
        tipos_negocio=["servicios técnicos", "servicio técnico", "mantenimiento", "instalaciones"],
        ritmo="semanal",
        para_quien="Para ver avisos, horas e importe por técnico y estado, sin contar a mano.",
        necesitas="Avisos u órdenes con técnico, fecha, estado, horas e importe.",
        obtienes="Avisos, horas e importe por técnico y estado (pendiente, hecho…).",
        descripcion=(
            "Resume avisos por técnico y estado. Espera columnas: "
            "tecnico, cliente, fecha, estado, horas, importe."
        ),
        que_no_hace="No asigna avisos ni avisa a clientes: resume tus partes para revisarlos.",
        palabras_clave=[
            "servicios tecnicos",
            "servicio tecnico",
            "avisos",
            "reparaciones",
            "tecnicos",
            "ordenes de trabajo",
            "averias",
            "mantenimiento",
            "instalaciones",
            "visitas",
            "partes de trabajo",
            "incidencias",
            "sat",
            "climatizacion",
            "fontaneria",
            "avisos pendientes",
        ],
        tarea_llano="Tenemos técnicos en la calle y quiero ver avisos "
        "pendientes y horas por técnico.",
        ejemplo_guiado=_ejemplo(
            "Avisos ficticios: Ana, 2 hechos (3 h, 180 €) y 1 pendiente.",
            "Ana · hecho: 2 avisos, 3 horas, 180 €; Ana · pendiente: 1 aviso. Sin tus datos.",
        ),
        fuentes=[
            _fuente(
                "avisos",
                "avisos.csv",
                "Suelta aquí tus avisos — CSV o Excel con tecnico, cliente, "
                "fecha, estado, horas e importe. Aún sin cargar",
                [
                    ("tecnico", "texto"),
                    ("cliente", "texto"),
                    ("fecha", "fecha"),
                    ("estado", "texto"),
                    ("horas", "numero"),
                    ("importe", "numero"),
                ],
            )
        ],
        pasos=[
            _paso(
                "resumen",
                "agrupar_resumir",
                "Avisos por técnico y estado",
                {
                    "agrupar": ["tecnico", "estado"],
                    "medidas": [
                        {"campo": None, "medida": "contar", "nombre": "avisos"},
                        {"campo": "horas", "medida": "sumar", "nombre": "horas_total"},
                        {"campo": "importe", "medida": "sumar", "nombre": "importe_total"},
                    ],
                },
                ["avisos"],
            )
        ],
        salida={"nombre": "Avisos por técnico y estado", "entrada": "resumen"},
        informe={
            "nombre": "Avisos por estado",
            "agrupar": ["estado"],
            "medida": "sumar",
            "campo_medida": "avisos",
        },
    ),
    _plantilla(
        id="cuotas-comunidades-fincas",
        entornos=["fincas"],
        nombre="Cuotas pendientes por comunidad",
        sector="Administración de fincas",
        tipos_negocio=["administración de fincas", "administrador de fincas", "comunidades"],
        ritmo="mensual",
        para_quien="Para ver qué comunidad debe cuánto, sin repasar recibo a recibo.",
        necesitas="Recibos con comunidad, propietario, concepto, cuota, vencimiento y estado.",
        obtienes="Recibos e importe pendientes por comunidad, ordenados por importe.",
        descripcion=(
            "Se queda con lo no pagado y lo resume por comunidad. Espera "
            "columnas: comunidad, propietario, concepto, cuota, "
            "vencimiento, estado (en estado, «pagada» para las cobradas)."
        ),
        que_no_hace="No reclama a vecinos ni emite recibos: prepara la deuda por comunidad.",
        palabras_clave=[
            "administracion de fincas",
            "administrador de fincas",
            "fincas",
            "comunidad de propietarios",
            "comunidades",
            "vecinos",
            "cuotas",
            "derramas",
            "propietarios",
            "recibos",
            "morosos",
            "morosidad",
            "junta",
            "portal",
            "escalera",
            "garajes",
            "trasteros",
            "vecinos que no pagan",
        ],
        tarea_llano="Administro fincas y quiero saber qué vecinos no "
        "pagan y cuánto debe cada comunidad.",
        ejemplo_guiado=_ejemplo(
            "Recibos ficticios de «Portal A»: 2 pendientes de 50 € y 1 pagada.",
            "Portal A: 2 recibos pendientes, 100 €. Sin tus datos: solo para ver el recorrido.",
        ),
        fuentes=[
            _fuente(
                "recibos",
                "recibos-comunidades.csv",
                "Suelta aquí tus recibos — CSV o Excel con comunidad, "
                "propietario, concepto, cuota, vencimiento y estado. Aún sin cargar",
                [
                    ("comunidad", "texto"),
                    ("propietario", "texto"),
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
                ["recibos"],
            ),
            _paso(
                "por_comunidad",
                "agrupar_resumir",
                "Pendiente por comunidad",
                {
                    "agrupar": ["comunidad"],
                    "medidas": [
                        {"campo": None, "medida": "contar", "nombre": "recibos_pendientes"},
                        {"campo": "cuota", "medida": "sumar", "nombre": "importe_pendiente"},
                    ],
                },
                ["pendientes"],
            ),
            _paso(
                "ordenar",
                "ordenar",
                "Ordenar por importe pendiente",
                {"columna": "importe_pendiente", "direccion": "descendente"},
                ["por_comunidad"],
            ),
        ],
        salida={"nombre": "Cuotas pendientes por comunidad", "entrada": "ordenar"},
        informe={
            "nombre": "Importe pendiente por comunidad",
            "agrupar": ["comunidad"],
            "medida": "sumar",
            "campo_medida": "importe_pendiente",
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


# --- Bases generales por operación y problema (fase 2) ---
# Cada una resuelve un problema que las guías de sector listan como
# secundario; se encuentra con las palabras del problema y del sector,
# y el flujo se parametriza cambiando las columnas del hueco.


def _secundaria(
    id_,
    nombre,
    palabras,
    necesitas,
    obtienes,
    descripcion,
    que_no_hace,
    fuentes,
    pasos,
    salida,
    informe,
    ejemplo,
    para_quien="Para quien tiene este problema concreto, sea cual sea su sector.",
):
    """Plantilla secundaria con metadatos comunes de descubrimiento."""
    return _plantilla(
        id=id_,
        nombre=nombre,
        sector="General",
        tipos_negocio=["pyme", "autónomo", "gestoría", "administración"],
        ritmo="cuando lo necesites",
        para_quien=para_quien,
        necesitas=necesitas,
        obtienes=obtienes,
        descripcion=descripcion,
        que_no_hace=que_no_hace,
        palabras_clave=palabras,
        tarea_llano=nombre,
        ejemplo_guiado=_ejemplo(ejemplo[0], ejemplo[1]),
        fuentes=fuentes,
        pasos=pasos,
        salida={"nombre": salida, "entrada": pasos[-1]["clave"]},
        informe=informe,
    )


def _hueco(clave, nombre, columnas):
    """Hueco secundario: archivo del usuario, sin datos precargados."""
    cols = ", ".join(c for c, _ in columnas)
    return _fuente(
        clave, nombre, f"Suelta aquí tu archivo — CSV o Excel con {cols}. Aún sin cargar", columnas
    )


_CATALOGO = _CATALOGO + (
    _secundaria(
        "sec-duplicados-calidad",
        "Quitar repetidos y filas imposibles",
        [
            "repetidos",
            "duplicados",
            "dos veces",
            "exportado dos veces",
            "filas vacias",
            "sin importe",
            "cuotas duplicadas",
            "leads repetidos",
            "fichajes repetidos",
            "poliza dos veces",
            "avisos repetidos",
        ],
        "Tu archivo tal cual llega, con entidad, fecha e importe.",
        "Una fila por entidad, fecha e importe; lo incompleto apartado y contado.",
        "Aparta filas sin entidad o sin importe y quita repetidos exactos "
        "por entidad, fecha e importe. Espera columnas: entidad, fecha, importe.",
        "No decide qué repetido es el bueno si difieren: esos quedan para que los mires.",
        [
            _hueco(
                "principal",
                "principal.csv",
                [("entidad", "texto"), ("fecha", "fecha"), ("importe", "numero")],
            )
        ],
        [
            _paso(
                "completas",
                "quitar_filas_con_celdas_vacias",
                "Apartar filas incompletas",
                {"columnas": ["entidad", "importe"]},
                ["principal"],
            ),
            _paso(
                "sin_repetidos",
                "quitar_duplicados",
                "Quitar repetidos exactos",
                {"columnas": ["entidad", "fecha", "importe"]},
                ["completas"],
            ),
        ],
        "Sin repetidos ni incompletas",
        {
            "nombre": "Filas que quedan por entidad",
            "agrupar": ["entidad"],
            "medida": "contar",
            "campo_medida": None,
        },
        (
            "Archivo ficticio con la misma fila dos veces y una sin importe.",
            "Queda una vez la fila buena; la incompleta queda apartada y contada.",
        ),
    ),
    _secundaria(
        "sec-variantes-limpieza",
        "Unificar nombres y estados escritos de varias formas",
        [
            "escrito de varias formas",
            "mayusculas",
            "espacios",
            "mismo canal",
            "misma sede",
            "matricula dos maneras",
            "estado pagada pagado",
            "nombre distinto",
            "variantes",
        ],
        "Tu archivo tal cual, con entidad y estado.",
        "Entidad y estado en una sola forma, sin partir el mismo en tres.",
        "Limpia espacios y pasa entidad y estado a mayúsculas para que la "
        "misma cosa escrita de varias formas cuente una. Espera: entidad, estado, importe.",
        "No adivina que dos nombres distintos son la misma persona: eso lo confirmas tú.",
        [
            _hueco(
                "principal",
                "principal.csv",
                [("entidad", "texto"), ("estado", "texto"), ("importe", "numero")],
            )
        ],
        [
            _paso(
                "espacios",
                "recortar_espacios",
                "Limpiar espacios",
                {"columna": "todas"},
                ["principal"],
            ),
            _paso(
                "entidad",
                "mayusculas",
                "Entidad en una sola forma",
                {"columna": "entidad", "modo": "mayusculas"},
                ["espacios"],
            ),
            _paso(
                "estado",
                "mayusculas",
                "Estado en una sola forma",
                {"columna": "estado", "modo": "mayusculas"},
                ["entidad"],
            ),
        ],
        "Nombres y estados unificados",
        {
            "nombre": "Importe por estado unificado",
            "agrupar": ["estado"],
            "medida": "sumar",
            "campo_medida": "importe",
        },
        (
            "Archivo ficticio con «web», « WEB » y «Web» como canal.",
            "Los tres quedan como WEB y suman juntos.",
        ),
    ),
    _secundaria(
        "sec-texto-a-numeros",
        "Importes y cantidades que vienen como texto",
        [
            "importe como texto",
            "coma decimal",
            "simbolo euro",
            "no suma",
            "kwh texto",
            "horas texto",
            "primas texto",
            "stock texto",
        ],
        "Tu archivo con el importe como texto, con coma o símbolo.",
        "Importe como número de verdad, listo para sumar; lo que no encaja apartado.",
        "Cambia el tipo de importe a número. Espera columnas: entidad, importe "
        "(texto con coma decimal o símbolo de euro).",
        "No inventa el importe de una fila ilegible: queda apartada con su motivo.",
        [_hueco("principal", "principal.csv", [("entidad", "texto"), ("importe", "texto")])],
        [
            _paso(
                "numero",
                "cambiar_tipo",
                "Importe a número",
                {"columna": "importe", "tipo_nuevo": "numero"},
                ["principal"],
            )
        ],
        "Importes como números",
        {
            "nombre": "Total por entidad",
            "agrupar": ["entidad"],
            "medida": "sumar",
            "campo_medida": "importe",
        },
        (
            "Archivo ficticio con importes «1.234,56 €» y «80,00».",
            "Salen como números 1234.56 y 80, sumables.",
        ),
    ),
    _secundaria(
        "sec-sin-pareja",
        "Filas que no tienen pareja en la otra lista",
        [
            "sin pareja",
            "no esta en la otra lista",
            "huerfanos",
            "sin cuota",
            "sin pareja banco",
            "producto no esta inventario",
            "sin coste plato",
            "recibos devueltos",
            "clientes dados de baja",
        ],
        "Tu lista principal + la lista con la que debe cuadrar, por entidad.",
        "Las filas de tu lista que no aparecen en la otra, para revisarlas.",
        "Busca filas de la principal sin pareja en la maestra por entidad. "
        "Espera en ambas: entidad, importe.",
        "No borra ni crea la pareja que falta: solo enseña cuáles faltan.",
        [
            _hueco("principal", "principal.csv", [("entidad", "texto"), ("importe", "numero")]),
            _hueco("maestra", "lista-maestra.csv", [("entidad", "texto"), ("importe", "numero")]),
        ],
        [
            _paso(
                "sin_pareja",
                "filas_sin_pareja",
                "Filas sin pareja",
                {
                    "claves": [{"principal": "entidad", "secundaria": "entidad"}],
                    "lado": "principal",
                },
                ["principal", "maestra"],
            )
        ],
        "Filas sin pareja",
        {
            "nombre": "Sin pareja por entidad",
            "agrupar": ["entidad"],
            "medida": "sumar",
            "campo_medida": "importe",
        },
        (
            "Listas ficticias: tres entidades en la principal, dos en la maestra.",
            "Sale la entidad que falta en la maestra, con su importe.",
        ),
    ),
    _secundaria(
        "sec-agrupar-total",
        "Total por cliente, comunidad, sede o producto",
        [
            "total por cliente",
            "cuanto debe cada uno",
            "sumar por entidad",
            "deuda total",
            "total por comunidad",
            "total por sede",
            "quien debe mas",
            "resumen por grupo",
        ],
        "Tu archivo con entidad e importe.",
        "Total y número de filas por entidad, de mayor a menor.",
        "Agrupa y suma importe por entidad y ordena de mayor a menor. "
        "Espera columnas: entidad, importe.",
        "No reparte ni reclama: solo suma lo que hay.",
        [_hueco("principal", "principal.csv", [("entidad", "texto"), ("importe", "numero")])],
        [
            _paso(
                "totales",
                "agrupar_resumir",
                "Total por entidad",
                {
                    "agrupar": ["entidad"],
                    "medidas": [
                        {"campo": "importe", "medida": "sumar", "nombre": "importe_total"},
                        {"campo": "entidad", "medida": "contar", "nombre": "filas"},
                    ],
                },
                ["principal"],
            ),
            _paso(
                "orden",
                "ordenar",
                "De mayor a menor",
                {"columna": "importe_total", "direccion": "descendente"},
                ["totales"],
            ),
        ],
        "Total por entidad",
        {
            "nombre": "Importe total por entidad",
            "agrupar": ["entidad"],
            "medida": "sumar",
            "campo_medida": "importe_total",
        },
        (
            "Archivo ficticio con tres filas de dos entidades.",
            "Sale el total de cada entidad, la mayor primero.",
        ),
    ),
    _secundaria(
        "sec-arqueo-parcial",
        "Pagos parciales: cuánto falta de verdad",
        [
            "pago parcial",
            "paga una parte",
            "arqueo",
            "esperado cobrado",
            "resto pendiente",
            "no cuadra banco",
            "descuadre dinero",
        ],
        "Tu archivo con lo esperado y lo cobrado por entidad.",
        "Cada fila con su estado de arqueo y la diferencia exacta.",
        "Compara esperado frente a cobrado con tolerancia de redondeo. "
        "Espera columnas: entidad, esperado, cobrado.",
        "No reclama la diferencia: dice cuánto falta y en qué fila.",
        [
            _hueco(
                "principal",
                "principal.csv",
                [("entidad", "texto"), ("esperado", "numero"), ("cobrado", "numero")],
            )
        ],
        [
            _paso(
                "arqueo",
                "comparar_cantidades",
                "Arqueo esperado frente a cobrado",
                {"columna_esperada": "esperado", "columna_real": "cobrado"},
                ["principal"],
            )
        ],
        "Arqueo con resto pendiente",
        {
            "nombre": "Filas por estado del arqueo",
            "agrupar": ["estado del arqueo"],
            "medida": "contar",
            "campo_medida": None,
        },
        (
            "Archivo ficticio: cuota de 100 con 60 cobrados y otra de 50 pagada entera.",
            "La primera sale «no cuadra» con su diferencia; la segunda cuadra.",
        ),
    ),
)


_CATALOGO = _CATALOGO + (
    _secundaria(
        "sec-vencimientos-proximos",
        "Vencimientos por urgencia: vencido, esta semana, próximo",
        [
            "vencimientos proximos",
            "vence esta semana",
            "caducan lotes",
            "avisar antes venza",
            "renovaciones vencidas",
            "certificaciones plazo",
        ],
        "Tu archivo con entidad, importe y fecha de vencimiento.",
        "Lo vencido primero, con días de retraso y tramo de urgencia.",
        "Ordena por urgencia de vencimiento y marca el tramo. Espera "
        "columnas: entidad, importe, vencimiento.",
        "No avisa ni reclama a nadie: deja la lista ordenada para que actúes.",
        [
            _hueco(
                "principal",
                "principal.csv",
                [("entidad", "texto"), ("importe", "numero"), ("vencimiento", "fecha")],
            )
        ],
        [
            _paso(
                "urgencia",
                "vencimientos_caducidades",
                "Ordenar por urgencia de vencimiento",
                {"columna": "vencimiento"},
                ["principal"],
            )
        ],
        "Vencimientos por urgencia",
        {
            "nombre": "Importe por tramo de vencimiento",
            "agrupar": ["estado del vencimiento"],
            "medida": "sumar",
            "campo_medida": "importe",
        },
        (
            "Archivo ficticio con un vencimiento pasado y otro futuro.",
            "El vencido sale primero con sus días de retraso.",
        ),
    ),
    _secundaria(
        "sec-excepciones-reglas",
        "Excepciones que rompen la regla, apartadas con motivo",
        [
            "excepciones",
            "supera presupuesto",
            "cero conversiones",
            "cancelados devueltos",
            "stock negativo",
            "consumo raro",
            "pagadas mezcladas pendientes",
            "fuera de regla",
        ],
        "Tu archivo con entidad, estado e importe.",
        "Solo las filas que incumplen la regla, para revisarlas primero.",
        "Se queda con lo no pagado o en excepción y lo ordena por importe. "
        "Espera columnas: entidad, estado, importe. Ajusta la regla en el paso.",
        "No corrige la excepción: la señala para que decidas.",
        [
            _hueco(
                "principal",
                "principal.csv",
                [("entidad", "texto"), ("estado", "texto"), ("importe", "numero")],
            )
        ],
        [
            _paso(
                "excepciones",
                "filtrar",
                "Quedarse con las excepciones",
                {"columna": "estado", "operador": "distinto", "valor": "pagada"},
                ["principal"],
            ),
            _paso(
                "orden",
                "ordenar",
                "Mayor importe primero",
                {"columna": "importe", "direccion": "descendente"},
                ["excepciones"],
            ),
        ],
        "Excepciones por revisar",
        {
            "nombre": "Importe en excepción por estado",
            "agrupar": ["estado"],
            "medida": "sumar",
            "campo_medida": "importe",
        },
        (
            "Archivo ficticio con filas pagadas y pendientes mezcladas.",
            "Salen solo las pendientes, la mayor primero.",
        ),
    ),
    _secundaria(
        "sec-apilar-archivos",
        "Juntar archivos de cada plataforma, conductor o centro",
        [
            "apilar archivos",
            "cada plataforma archivo distinto",
            "partes cada conductor",
            "juntar exportaciones",
            "un archivo por centro",
        ],
        "Un archivo por origen, con las mismas columnas.",
        "Una sola tabla con la procedencia de cada fila.",
        "Apila los dos archivos y marca el origen. Espera en ambos: "
        "entidad, fecha, importe. Añade más orígenes en el lienzo si hace falta.",
        "No mezcla columnas distintas a la fuerza: lo que no encaja queda apartado.",
        [
            _hueco(
                "origen_a",
                "origen-a.csv",
                [("entidad", "texto"), ("fecha", "fecha"), ("importe", "numero")],
            ),
            _hueco(
                "origen_b",
                "origen-b.csv",
                [("entidad", "texto"), ("fecha", "fecha"), ("importe", "numero")],
            ),
        ],
        [
            _paso(
                "apilado",
                "apilar",
                "Apilar archivos con procedencia",
                {"columna_origen": True, "origenes": ["origen A", "origen B"]},
                ["origen_a", "origen_b"],
            )
        ],
        "Archivos apilados",
        {
            "nombre": "Importe por origen",
            "agrupar": ["origen"],
            "medida": "sumar",
            "campo_medida": "importe",
        },
        (
            "Dos archivos ficticios de dos plataformas con dos filas cada uno.",
            "Sale una tabla de cuatro filas con su origen.",
        ),
    ),
    _secundaria(
        "sec-mes-nuevo-repetir",
        "Repetir el cierre con el archivo del mes nuevo",
        [
            "mes nuevo repetir",
            "archivo nuevo cada mes",
            "rehacer resumen",
            "canal nuevo",
            "comunidad nueva",
            "empleado nuevo",
            "cada semana repito",
        ],
        "El archivo del periodo nuevo, con entidad, fecha e importe.",
        "El mismo resumen de siempre sin rehacerlo, repetidos fuera.",
        "Quita repetidos del solape y resume por entidad: el flujo queda "
        "guardado para recargar el mes siguiente. Espera: entidad, fecha, importe.",
        "No guarda tus datos precargados: cada periodo sueltas tu archivo.",
        [
            _hueco(
                "principal",
                "principal.csv",
                [("entidad", "texto"), ("fecha", "fecha"), ("importe", "numero")],
            )
        ],
        [
            _paso(
                "sin_repetidos",
                "quitar_duplicados",
                "Quitar el solape con el periodo anterior",
                {"columnas": ["entidad", "fecha", "importe"]},
                ["principal"],
            ),
            _paso(
                "resumen",
                "agrupar_resumir",
                "Resumen del periodo",
                {
                    "agrupar": ["entidad"],
                    "medidas": [{"campo": "importe", "medida": "sumar", "nombre": "importe_total"}],
                },
                ["sin_repetidos"],
            ),
        ],
        "Resumen del periodo nuevo",
        {
            "nombre": "Importe del periodo por entidad",
            "agrupar": ["entidad"],
            "medida": "sumar",
            "campo_medida": "importe_total",
        },
        (
            "Archivo ficticio del mes nuevo con un día solapado repetido.",
            "El solape cuenta una vez y el resumen cuadra.",
        ),
    ),
    _secundaria(
        "sec-serie-temporal",
        "Evolución mes a mes: sube, baja o se dispara",
        [
            "evolucion mes a mes",
            "comparar mes anterior",
            "temporada anterior",
            "morosidad sube baja",
            "consumo mes pasado",
            "historico meses",
        ],
        "Tu archivo con entidad, fecha e importe de varios meses.",
        "Total por mes y entidad para ver la evolución y comparar.",
        "Saca el mes de la fecha y resume por mes y entidad. Espera "
        "columnas: entidad, fecha, importe.",
        "No predice el mes que viene: enseña lo que ya pasó, mes a mes.",
        [
            _hueco(
                "principal",
                "principal.csv",
                [("entidad", "texto"), ("fecha", "fecha"), ("importe", "numero")],
            )
        ],
        [
            _paso(
                "mes",
                "sacar_parte_fecha",
                "Sacar el mes",
                {"columna": "fecha", "parte": "mes_anno", "nueva_columna": "mes"},
                ["principal"],
            ),
            _paso(
                "serie",
                "agrupar_resumir",
                "Total por mes y entidad",
                {
                    "agrupar": ["mes", "entidad"],
                    "medidas": [{"campo": "importe", "medida": "sumar", "nombre": "importe_total"}],
                },
                ["mes"],
            ),
        ],
        "Evolución mes a mes",
        {
            "nombre": "Importe por mes",
            "agrupar": ["mes"],
            "medida": "sumar",
            "campo_medida": "importe_total",
        },
        (
            "Archivo ficticio con filas de enero y febrero.",
            "Sale el total de cada mes para comparar de un vistazo.",
        ),
    ),
    _secundaria(
        "sec-repetir-por-grupo",
        "El mismo resumen separado por sede, cliente o responsable",
        [
            "separado por sede",
            "lista por comunidad",
            "resumen por tecnico",
            "cada responsable lo suyo",
            "por centro",
            "por cliente separado",
            "varias obras",
            "varios locales",
        ],
        "Tu archivo con grupo, entidad e importe.",
        "Total por grupo y entidad, listo para repartir a cada responsable.",
        "Agrupa por grupo y entidad con el mismo criterio para todos. "
        "Espera columnas: grupo, entidad, importe.",
        "No envía nada a nadie: prepara cada lista para que la repartas tú.",
        [
            _hueco(
                "principal",
                "principal.csv",
                [("grupo", "texto"), ("entidad", "texto"), ("importe", "numero")],
            )
        ],
        [
            _paso(
                "por_grupo",
                "agrupar_resumir",
                "Total por grupo y entidad",
                {
                    "agrupar": ["grupo", "entidad"],
                    "medidas": [{"campo": "importe", "medida": "sumar", "nombre": "importe_total"}],
                },
                ["principal"],
            ),
            _paso(
                "orden",
                "ordenar",
                "Ordenar por grupo",
                {"columna": "grupo", "direccion": "ascendente"},
                ["por_grupo"],
            ),
        ],
        "Resumen separado por grupo",
        {
            "nombre": "Importe por grupo",
            "agrupar": ["grupo"],
            "medida": "sumar",
            "campo_medida": "importe_total",
        },
        (
            "Archivo ficticio con dos sedes y tres filas.",
            "Sale el total de cada entidad dentro de su sede.",
        ),
    ),
)


_CATALOGO = _CATALOGO + (
    _secundaria(
        "sec-informe-direccion",
        "Informe para enseñar, sin pasar la tabla entera",
        [
            "informe para direccion",
            "ensenar a mi socio",
            "informe propietario",
            "foto para junta",
            "resumen para ensenar",
            "informe cliente solo lo suyo",
        ],
        "Tu archivo con entidad e importe ya limpio.",
        "Resumen por entidad listo para enviar a dashboard y congelar en PDF.",
        "Resume por entidad y deja el informe preparado en Informes para "
        "congelarlo con título y fecha. Espera columnas: entidad, importe.",
        "No envía el informe a nadie: lo prepara para que lo enseñes tú.",
        [_hueco("principal", "principal.csv", [("entidad", "texto"), ("importe", "numero")])],
        [
            _paso(
                "resumen",
                "agrupar_resumir",
                "Resumen para enseñar",
                {
                    "agrupar": ["entidad"],
                    "medidas": [
                        {"campo": "importe", "medida": "sumar", "nombre": "importe_total"},
                        {"campo": "importe", "medida": "contar", "nombre": "filas"},
                    ],
                },
                ["principal"],
            )
        ],
        "Informe resumido por entidad",
        {
            "nombre": "Importe por entidad para enseñar",
            "agrupar": ["entidad"],
            "medida": "sumar",
            "campo_medida": "importe_total",
        },
        (
            "Archivo ficticio con filas de dos entidades.",
            "Sale el resumen por entidad, sin la tabla entera.",
        ),
    ),
    _secundaria(
        "sec-ratio-rendimiento",
        "Rendimiento por unidad: coste, margen o conversión",
        [
            "ratio rendimiento",
            "coste por unidad",
            "por superficie",
            "que portal trae demanda",
            "margen por plato",
            "rendimiento parcela",
        ],
        "Tu archivo con entidad, importe y base de comparación.",
        "Ratio por entidad ordenado, para ver quién rinde más.",
        "Calcula importe entre base por fila y ordena de mayor a menor. "
        "Espera columnas: entidad, importe, base.",
        "No dice por qué rinde más: pone el número comparable delante.",
        [
            _hueco(
                "principal",
                "principal.csv",
                [("entidad", "texto"), ("importe", "numero"), ("base", "numero")],
            )
        ],
        [
            _paso(
                "ratio",
                "calculadora",
                "Ratio por unidad",
                {"nombre_nueva": "ratio", "expresion": "[importe] / [base]"},
                ["principal"],
            ),
            _paso(
                "orden",
                "ordenar",
                "Mayor rendimiento primero",
                {"columna": "ratio", "direccion": "descendente"},
                ["ratio"],
            ),
        ],
        "Rendimiento por unidad",
        {
            "nombre": "Ratio medio por entidad",
            "agrupar": ["entidad"],
            "medida": "media",
            "campo_medida": "ratio",
        },
        (
            "Archivo ficticio con importe y base de dos entidades.",
            "Sale el ratio de cada una, el mayor primero.",
        ),
    ),
    _secundaria(
        "sec-reponer-fabricar",
        "Qué hay que reponer o fabricar, y cuánto",
        [
            "reponer stock",
            "bajo minimo",
            "lista reposicion",
            "fabricar comprar",
            "cuanto pedir",
            "stock minimo",
        ],
        "Tu archivo con producto, stock actual y stock mínimo.",
        "Solo lo que está bajo mínimo, con la cantidad que falta.",
        "Calcula mínimo menos stock y se queda con lo que falta. Espera "
        "columnas: entidad, stock, stock_minimo.",
        "No hace el pedido: deja la lista de reposición preparada.",
        [
            _hueco(
                "principal",
                "principal.csv",
                [("entidad", "texto"), ("stock", "numero"), ("stock_minimo", "numero")],
            )
        ],
        [
            _paso(
                "falta",
                "calculadora",
                "Cuánto falta hasta el mínimo",
                {"nombre_nueva": "cantidad_a_reponer", "expresion": "[stock_minimo] - [stock]"},
                ["principal"],
            ),
            _paso(
                "reponer",
                "filtrar",
                "Solo lo que hay que reponer",
                {"columna": "cantidad_a_reponer", "operador": "mayor", "valor": "0"},
                ["falta"],
            ),
        ],
        "Lista de reposición",
        {
            "nombre": "Cantidad a reponer por entidad",
            "agrupar": ["entidad"],
            "medida": "sumar",
            "campo_medida": "cantidad_a_reponer",
        },
        (
            "Archivo ficticio con un producto bajo mínimo y otro sobrado.",
            "Sale solo el que falta, con su cantidad a reponer.",
        ),
    ),
    _secundaria(
        "sec-prorrateo-reparto",
        "Repartir un gasto entre socios, obras o platos",
        [
            "prorrateo",
            "repartir gasto",
            "reparto proporcional",
            "gasto entre socios",
            "anticipo repartir",
            "cuadre reparto",
        ],
        "Tu archivo con entidad y peso de reparto; el total se ajusta en el paso.",
        "La parte de cada entidad, cuadrando el total al céntimo.",
        "Reparte un total fijo en proporción al peso de cada entidad. "
        "Espera columnas: entidad, peso. Cambia el total en el paso.",
        "No cobra ni paga las partes: calcula el reparto exacto.",
        [_hueco("principal", "principal.csv", [("entidad", "texto"), ("peso", "numero")])],
        [
            _paso(
                "reparto",
                "repartir_total",
                "Repartir el total por peso",
                {"columna_peso": "peso", "origen_total": "fijo", "total_fijo": "1000"},
                ["principal"],
            )
        ],
        "Reparto proporcional",
        {
            "nombre": "Parte por entidad",
            "agrupar": ["entidad"],
            "medida": "sumar",
            "campo_medida": "parte del total",
        },
        (
            "Archivo ficticio con pesos 1, 2 y 2 para repartir 1.000.",
            "Salen partes de 200, 400 y 400 que suman el total exacto.",
        ),
    ),
    _secundaria(
        "sec-solapes",
        "Fechas que se pisan: pólizas, reservas o turnos solapados",
        [
            "solapes fechas",
            "se pisan",
            "polizas solapadas",
            "reservas solapadas",
            "turnos solapados",
            "doble reserva",
        ],
        "Tu archivo con entidad, inicio y fin de cada periodo.",
        "Cada fila con cuántos solapes tiene y con cuál se pisa.",
        "Detecta periodos que se pisan dentro de la misma entidad. Espera "
        "columnas: entidad, inicio, fin.",
        "No anula ninguna fecha: señala el solape para que lo resuelvas.",
        [
            _hueco(
                "principal",
                "principal.csv",
                [("entidad", "texto"), ("inicio", "fecha"), ("fin", "fecha")],
            )
        ],
        [
            _paso(
                "solapes",
                "detectar_solapes",
                "Detectar fechas que se pisan",
                {"columnas_grupo": ["entidad"], "columna_inicio": "inicio", "columna_fin": "fin"},
                ["principal"],
            )
        ],
        "Solapes detectados",
        {
            "nombre": "Solapes por entidad",
            "agrupar": ["entidad"],
            "medida": "sumar",
            "campo_medida": "nº de solapes",
        },
        (
            "Archivo ficticio con dos periodos que se pisan y uno que no.",
            "Los que se pisan salen marcados con su pareja.",
        ),
    ),
    _secundaria(
        "sec-relacionar-externa",
        "Cruzar tu consumo con clima, precios u otra serie",
        [
            "relacionar externa",
            "consumo clima",
            "serie externa",
            "cruzar precios fecha",
            "correlacion consumo temperatura",
        ],
        "Tu archivo por fecha + la serie externa por la misma fecha.",
        "Cada fecha con tu valor y el externo al lado, para comparar.",
        "Trae el valor externo de cada fecha a tu tabla. Espera en la "
        "principal: fecha, importe; en la externa: fecha, valor_externo.",
        "No afirma que una cosa cause la otra: pone ambas series juntas.",
        [
            _hueco("principal", "principal.csv", [("fecha", "fecha"), ("importe", "numero")]),
            _hueco(
                "externa", "serie-externa.csv", [("fecha", "fecha"), ("valor_externo", "numero")]
            ),
        ],
        [
            _paso(
                "cruce",
                "buscar_en_otra",
                "Traer la serie externa por fecha",
                {
                    "clave_principal": "fecha",
                    "clave_secundaria": "fecha",
                    "columnas_a_traer": ["valor_externo"],
                },
                ["principal", "externa"],
            )
        ],
        "Tu serie con la externa",
        {
            "nombre": "Importe por fecha",
            "agrupar": ["fecha"],
            "medida": "sumar",
            "campo_medida": "importe",
        },
        (
            "Archivos ficticios de consumo y temperatura por fecha.",
            "Cada fecha sale con consumo y temperatura al lado.",
        ),
    ),
)


# Plantillas generales que faltaban: una entrada por operación en
# llano. Las variantes viven dentro de cada plantilla (catálogo fase 2)
# y las sectoriales declaran esta base; aquí va el flujo ejecutable.
_CATALOGO = _CATALOGO + (
    _secundaria(
        "gen-juntar-dos-archivos",
        "Juntar dos archivos por una columna común",
        [
            "juntar dos archivos",
            "unir dos archivos",
            "solo coincidencias",
            "todo lo del primer archivo",
            "lo que no tiene pareja",
            "cruzar archivos",
        ],
        "Dos archivos con una columna común, por ejemplo entidad.",
        "Las filas juntadas según la variante elegida, con cuentas de coincidencias y sin pareja.",
        "Une principal y secundaria por entidad. Espera entidad e importe en ambas.",
        "No adivina parejas parecidas: para nombres casi iguales usa Buscar parecidos.",
        [
            _hueco("principal", "principal.csv", [("entidad", "texto"), ("importe", "numero")]),
            _hueco(
                "secundaria",
                "secundaria.csv",
                [("entidad", "texto"), ("importe_secundario", "numero")],
            ),
        ],
        [
            _paso(
                "juntar",
                "unir_tablas",
                "Juntar por la columna común",
                {
                    "clave_principal": "entidad",
                    "clave_secundaria": "entidad",
                    "columnas_secundaria_a_anadir": ["importe_secundario"],
                    "modo": "solo_coinciden",
                },
                ["principal", "secundaria"],
            )
        ],
        "Archivos juntados",
        {
            "nombre": "Importe por entidad",
            "agrupar": ["entidad"],
            "medida": "sumar",
            "campo_medida": "importe",
        },
        (
            "Dos archivos ficticios con entidades comunes y alguna sin pareja.",
            "Salen las coincidencias y las cuentas dicen cuántas quedaron fuera.",
        ),
    ),
    _secundaria(
        "gen-traer-datos-otra-lista",
        "Traer datos de otra lista",
        ["traer datos", "buscarv", "buscar en otra lista", "añadir columna de otra tabla"],
        "Tu tabla + la lista maestra con la clave y el dato a traer.",
        "Tu tabla con el dato traído al lado.",
        "Busca entidad en la maestra y trae descripcion. "
        "Espera entidad/importe y entidad/descripcion.",
        "No inventa el dato si la clave no está: queda vacío y contado.",
        [
            _hueco("principal", "principal.csv", [("entidad", "texto"), ("importe", "numero")]),
            _hueco("maestra", "maestra.csv", [("entidad", "texto"), ("descripcion", "texto")]),
        ],
        [
            _paso(
                "traer",
                "buscar_en_otra",
                "Traer la descripción",
                {
                    "clave_principal": "entidad",
                    "clave_secundaria": "entidad",
                    "columnas_a_traer": ["descripcion"],
                },
                ["principal", "maestra"],
            )
        ],
        "Datos traídos",
        {
            "nombre": "Importe por entidad",
            "agrupar": ["entidad"],
            "medida": "sumar",
            "campo_medida": "importe",
        },
        (
            "Ventas ficticias sin nombre de cliente y maestra con nombres.",
            "Cada venta sale con su nombre al lado.",
        ),
    ),
    _secundaria(
        "gen-buscar-parecidos",
        "Buscar parecidos cuando el nombre no coincide exacto",
        ["nombres parecidos", "casi igual", "mismo cliente escrito distinto", "fuzzy"],
        "Tu lista + la lista buena de nombres.",
        "Parejas propuestas con su parecido para confirmar.",
        "Propone parecidos por entidad con umbral 85. Espera entidad/importe en ambas.",
        "No fusiona sola: propone y tú confirmas.",
        [
            _hueco("principal", "principal.csv", [("entidad", "texto"), ("importe", "numero")]),
            _hueco("maestra", "maestra.csv", [("entidad", "texto"), ("descripcion", "texto")]),
        ],
        [
            _paso(
                "parecidos",
                "buscar_parecidos",
                "Proponer parecidos",
                {
                    "columna_principal": "entidad",
                    "columna_secundaria": "entidad",
                    "columnas_a_traer": ["descripcion"],
                    "umbral": 85,
                },
                ["principal", "maestra"],
            )
        ],
        "Parecidos propuestos",
        {
            "nombre": "Filas por entidad",
            "agrupar": ["entidad"],
            "medida": "contar",
            "campo_medida": None,
        },
        (
            "«Acme SL» y «ACME S.L.» ficticios.",
            "La pareja se propone con su parecido, sin fusionar.",
        ),
    ),
    _secundaria(
        "gen-volcar-otra-tabla",
        "Volcar filas en otra tabla con mapeo",
        ["volcar en otra tabla", "mapear columnas", "pasar filas a otra tabla"],
        "Archivo de origen + tabla destino con sus columnas.",
        "Destino con sus filas más las volcadas según el mapeo.",
        "Vuelca entidad e importe al destino. Espera entidad/importe en ambas.",
        "No conserva lo no especificado: se descarta y se dice.",
        [
            _hueco("origen", "origen.csv", [("entidad", "texto"), ("importe", "numero")]),
            _hueco("destino", "destino.csv", [("entidad", "texto"), ("importe", "numero")]),
        ],
        [
            _paso(
                "volcar",
                "mapear",
                "Volcar según el mapeo",
                {
                    "asignaciones": [
                        {"campo_receptor": "entidad", "origen": "campo", "valor": "entidad"},
                        {"campo_receptor": "importe", "origen": "campo", "valor": "importe"},
                    ]
                },
                ["origen", "destino"],
            )
        ],
        "Tabla destino completada",
        {
            "nombre": "Importe por entidad",
            "agrupar": ["entidad"],
            "medida": "sumar",
            "campo_medida": "importe",
        },
        ("Origen y destino ficticios.", "El destino conserva lo suyo y recibe lo volcado."),
    ),
    _secundaria(
        "gen-combinaciones-esperadas",
        "Qué debería haber y falta",
        ["combinaciones esperadas", "deberia haber", "cliente por mes falta"],
        "Lista de entidades + lista de periodos.",
        "Todas las combinaciones esperadas para cruzar con lo llegado.",
        "Combina entidad con periodo. Espera entidad y periodo.",
        "No afirma que falte hasta cruzar con lo real.",
        [
            _hueco("entidades", "entidades.csv", [("entidad", "texto")]),
            _hueco("periodos", "periodos.csv", [("periodo", "texto")]),
        ],
        [
            _paso(
                "esperadas",
                "generar_esperadas",
                "Generar esperadas",
                {"columnas_principal": ["entidad"], "columnas_secundaria": ["periodo"]},
                ["entidades", "periodos"],
            )
        ],
        "Combinaciones esperadas",
        {
            "nombre": "Esperadas por entidad",
            "agrupar": ["entidad"],
            "medida": "contar",
            "campo_medida": None,
        },
        ("3 clientes y 4 meses ficticios.", "Salen 12 combinaciones esperadas."),
    ),
    _secundaria(
        "gen-valor-vigente-fecha",
        "Valor que valía en cada fecha",
        ["precio vigente", "tarifa en la fecha", "valor de entonces"],
        "Movimientos con fecha + tarifas con vigencia desde.",
        "Cada movimiento con el valor vigente en su fecha.",
        "Trae tarifa vigente por entidad y fecha. "
        "Espera entidad/fecha/importe y entidad/desde/tarifa.",
        "No inventa precio sin vigencia comprobable: precio.",
        [
            _hueco(
                "principal",
                "principal.csv",
                [("entidad", "texto"), ("fecha", "fecha"), ("importe", "numero")],
            ),
            _hueco(
                "tarifas",
                "tarifas.csv",
                [("entidad", "texto"), ("desde", "fecha"), ("tarifa", "numero")],
            ),
        ],
        [
            _paso(
                "vigente",
                "valor_vigente_fecha",
                "Traer el valor vigente",
                {
                    "claves_principal": ["entidad"],
                    "fecha_principal": "fecha",
                    "claves_secundaria": ["entidad"],
                    "vigencia_desde_secundaria": "desde",
                    "columnas_a_traer": ["tarifa"],
                },
                ["principal", "tarifas"],
            )
        ],
        "Valor vigente aplicado",
        {
            "nombre": "Importe por entidad",
            "agrupar": ["entidad"],
            "medida": "sumar",
            "campo_medida": "importe",
        },
        ("Precio ficticio que cambia en marzo.", "Febrero usa el viejo y abril el nuevo."),
    ),
    _secundaria(
        "gen-calendario",
        "Aplicar un calendario",
        ["dias laborables", "festivos", "calendario laboral", "turnos"],
        "Tus fechas + un calendario creado o importado con procedencia.",
        "Fechas marcadas según el calendario declarado.",
        "Aplica el calendario a fecha. Espera fecha/importe y fecha del calendario.",
        "No trae festivos oficiales precargados: fuera de vigencia, sin comprobar.",
        [
            _hueco("principal", "principal.csv", [("fecha", "fecha"), ("importe", "numero")]),
            _hueco("calendario", "calendario.csv", [("fecha", "fecha"), ("laborable", "texto")]),
        ],
        [
            _paso(
                "aplicar",
                "aplicar_calendario",
                "Aplicar el calendario",
                {"columna": "fecha", "fecha_secundaria": "fecha", "modo": "marcar"},
                ["principal", "calendario"],
            )
        ],
        "Fechas con calendario",
        {
            "nombre": "Importe por fecha",
            "agrupar": ["fecha"],
            "medida": "sumar",
            "campo_medida": "importe",
        },
        (
            "Fechas ficticias y calendario declarado.",
            "Cada fecha queda marcada con su procedencia.",
        ),
    ),
    _secundaria(
        "gen-rellenar-huecos",
        "Rellenar huecos con el valor anterior o uno fijo",
        ["rellenar vacios", "huecos", "valor anterior", "completar celdas"],
        "Tu archivo con huecos en una columna.",
        "Huecos rellenados según la regla elegida y contados.",
        "Rellena descripcion con el valor anterior. Espera entidad/descripcion/importe.",
        "No rellena a ciegas: la regla queda en el paso.",
        [
            _hueco(
                "principal",
                "principal.csv",
                [("entidad", "texto"), ("descripcion", "texto"), ("importe", "numero")],
            )
        ],
        [
            _paso(
                "rellenar",
                "rellenar_vacios",
                "Rellenar con el anterior",
                {"columnas": ["descripcion"], "modo": "anterior"},
                ["principal"],
            )
        ],
        "Huecos rellenados",
        {
            "nombre": "Importe por entidad",
            "agrupar": ["entidad"],
            "medida": "sumar",
            "campo_medida": "importe",
        },
        (
            "Descripción ficticia solo en la primera fila del grupo.",
            "Las siguientes heredan ese valor.",
        ),
    ),
    _secundaria(
        "gen-filtrar-filas",
        "Quedarme solo con las filas que cumplen…",
        ["filtrar filas", "solo las que", "quedarme con", "condicion"],
        "Tu archivo tal cual.",
        "Solo las filas que cumplen la condición, con cuentas.",
        "Filtra importe mayor que cero. Espera entidad/importe.",
        "No borra el original: el filtro es un paso visible.",
        [_hueco("principal", "principal.csv", [("entidad", "texto"), ("importe", "numero")])],
        [
            _paso(
                "filtrar",
                "filtrar",
                "Quedarme con importe positivo",
                {"columna": "importe", "operador": "mayor", "valor": "0"},
                ["principal"],
            )
        ],
        "Filas filtradas",
        {
            "nombre": "Importe por entidad",
            "agrupar": ["entidad"],
            "medida": "sumar",
            "campo_medida": "importe",
        },
        (
            "Importes ficticios positivos y negativos.",
            "Quedan los positivos y se cuentan los fuera.",
        ),
    ),
    _secundaria(
        "gen-comparar-dos-archivos",
        "Comparar dos meses o dos archivos: qué cambió",
        ["comparar dos meses", "que cambio", "diferencias entre archivos", "historico cambios"],
        "Archivo nuevo con clave, fecha e importe.",
        "Cambios por clave con vigencia, sin pisar el anterior.",
        "Histórico de cambios por entidad vigilando importe. Espera entidad/fecha/importe.",
        "No decide cuál es correcto: enseña el cambio.",
        [
            _hueco(
                "principal",
                "principal.csv",
                [("entidad", "texto"), ("fecha", "fecha"), ("importe", "numero")],
            )
        ],
        [
            _paso(
                "cambios",
                "historico_cambios",
                "Ver qué cambió",
                {
                    "columnas_clave": ["entidad"],
                    "columnas_vigilar": ["importe"],
                    "columna_fecha": "fecha",
                },
                ["principal"],
            )
        ],
        "Cambios entre archivos",
        {
            "nombre": "Filas por entidad",
            "agrupar": ["entidad"],
            "medida": "contar",
            "campo_medida": None,
        },
        (
            "Misma entidad ficticia con importe distinto en dos meses.",
            "Salen las dos vigencias y el cambio.",
        ),
    ),
    _secundaria(
        "gen-acumulado-media-movil",
        "Acumulado y media móvil",
        ["acumulado", "media movil", "running total", "tendencia suavizada"],
        "Serie por fecha e importe.",
        "Acumulado y media móvil junto a cada fecha.",
        "Calcula acumulado y media móvil de importe por fecha. Espera fecha/importe.",
        "No rellena bordes sin ventana completa: se declaran.",
        [_hueco("principal", "principal.csv", [("fecha", "fecha"), ("importe", "numero")])],
        [
            _paso(
                "acumulado",
                "acumulado_media_movil",
                "Acumulado y media móvil",
                {
                    "columna_fecha": "fecha",
                    "columna_valor": "importe",
                    "ventana_tipo": "filas",
                    "ventana_n": 3,
                },
                ["principal"],
            )
        ],
        "Serie acumulada",
        {
            "nombre": "Importe por fecha",
            "agrupar": ["fecha"],
            "medida": "sumar",
            "campo_medida": "importe",
        },
        ("Importes mensuales ficticios.", "Cada mes lleva acumulado y media de tres."),
    ),
    _secundaria(
        "gen-ultima-fila-grupo",
        "Última fila de cada grupo",
        ["ultima fila por grupo", "ultimo estado", "foto actual"],
        "Historial por entidad y fecha.",
        "La fila más reciente de cada entidad.",
        "Se queda con la última por entidad según fecha. Espera entidad/fecha/importe.",
        "No resuelve empates en silencio: quedan declarados en silencio.",
        [
            _hueco(
                "principal",
                "principal.csv",
                [("entidad", "texto"), ("fecha", "fecha"), ("importe", "numero")],
            )
        ],
        [
            _paso(
                "ultima",
                "ultima_fila_grupo",
                "Última de cada entidad",
                {"columnas_grupo": ["entidad"], "columna_orden": "fecha", "modo": "ultima"},
                ["principal"],
            )
        ],
        "Última fila por grupo",
        {
            "nombre": "Importe por entidad",
            "agrupar": ["entidad"],
            "medida": "sumar",
            "campo_medida": "importe",
        },
        ("Estados ficticios repetidos por entidad.", "Queda el estado más reciente de cada una."),
    ),
    _secundaria(
        "gen-ranking-n-primeros",
        "Los N primeros: ranking",
        ["ranking", "top 10", "n mayores", "primeros"],
        "Tu tabla con entidad e importe.",
        "Ordenada de mayor a menor y recortada a N.",
        "Ordena por importe descendente y toma 10. Espera entidad/importe.",
        "No esconde empates en el corte: quedan visibles al ordenar.",
        [_hueco("principal", "principal.csv", [("entidad", "texto"), ("importe", "numero")])],
        [
            _paso(
                "ordenar",
                "ordenar",
                "Ordenar de mayor a menor",
                {"columna": "importe", "direccion": "descendente"},
                ["principal"],
            ),
            _paso(
                "primeros",
                "tomar_muestra",
                "Quedarme con los 10 primeros",
                {"cantidad": 10},
                ["ordenar"],
            ),
        ],
        "Ranking",
        {
            "nombre": "Importe por entidad",
            "agrupar": ["entidad"],
            "medida": "sumar",
            "campo_medida": "importe",
        },
        ("Importes ficticios desordenados.", "Salen los diez mayores en orden."),
    ),
    _secundaria(
        "gen-columna-calculada",
        "Calcular una columna nueva",
        ["columna calculada", "formula", "iva", "porcentaje", "calcular columna"],
        "Tu tabla con importe.",
        "Columna nueva calculada fila a fila.",
        "Calcula importe con IVA como ejemplo editable. Espera entidad/importe.",
        "No esconde la fórmula: queda visible en el paso.",
        [_hueco("principal", "principal.csv", [("entidad", "texto"), ("importe", "numero")])],
        [
            _paso(
                "calcular",
                "calculadora",
                "Calcular importe con IVA",
                {"nombre_nueva": "importe_con_iva", "expresion": "[importe] * 1.21"},
                ["principal"],
            )
        ],
        "Columna calculada",
        {
            "nombre": "Total con IVA por entidad",
            "agrupar": ["entidad"],
            "medida": "sumar",
            "campo_medida": "importe_con_iva",
        },
        ("Importe ficticio 100.", "Sale 121 en la columna nueva."),
    ),
    _secundaria(
        "gen-consumo-entre-lecturas",
        "Consumo entre lecturas",
        ["consumo entre lecturas", "contador", "lectura anterior", "diferencia contador"],
        "Lecturas por entidad y fecha.",
        "Consumo entre cada lectura y la anterior.",
        "Calcula consumo por entidad desde lectura. Espera entidad/fecha/lectura.",
        "No esconde bajadas de contador: se declaran según la regla elegida.",
        [
            _hueco(
                "principal",
                "principal.csv",
                [("entidad", "texto"), ("fecha", "fecha"), ("lectura", "numero")],
            )
        ],
        [
            _paso(
                "consumo",
                "consumo_entre_lecturas",
                "Consumo entre lecturas",
                {
                    "columnas_grupo": ["entidad"],
                    "columna_fecha": "fecha",
                    "columna_lectura": "lectura",
                },
                ["principal"],
            )
        ],
        "Consumo calculado",
        {
            "nombre": "Filas por entidad",
            "agrupar": ["entidad"],
            "medida": "contar",
            "campo_medida": None,
        },
        ("Contador ficticio 100, 130, 175.", "Consumos 30 y 45."),
    ),
    _secundaria(
        "gen-girar-tabla",
        "Columnas a filas y filas a columnas: girar la tabla",
        ["girar tabla", "columnas a filas", "filas a columnas", "pivot", "unpivote"],
        "Tabla ancha por entidad y meses.",
        "Tabla larga entidad/concepto/valor lista para agrupar.",
        "Pasa enero y febrero a filas. Espera entidad/enero/febrero.",
        "No pierde celdas: cada una sale como fila contada.",
        [
            _hueco(
                "principal",
                "principal.csv",
                [("entidad", "texto"), ("enero", "numero"), ("febrero", "numero")],
            )
        ],
        [
            _paso(
                "girar",
                "columnas_a_filas",
                "Columnas a filas",
                {
                    "columnas": ["enero", "febrero"],
                    "nombre_concepto": "mes",
                    "nombre_valor": "importe",
                },
                ["principal"],
            )
        ],
        "Tabla girada",
        {
            "nombre": "Importe por mes",
            "agrupar": ["mes"],
            "medida": "sumar",
            "campo_medida": "importe",
        },
        ("Una fila ficticia con enero y febrero.", "Salen dos filas, una por mes."),
    ),
    _secundaria(
        "gen-partir-unir-texto",
        "Partir o unir columnas de texto",
        ["partir texto", "unir columnas", "separar nombre", "concatenar"],
        "Tu tabla con una columna de texto compuesto, otra de texto y un importe.",
        "Texto partido en nombre y apellidos, unido con la ciudad o "
        "reducido a su primera parte, según la variante.",
        "Parte «entidad» por el primer espacio en nombre y apellidos; "
        "la variante de unir junta entidad y ciudad. Espera "
        "entidad/ciudad/importe.",
        "No inventa un corte donde no hay espacio: apellidos queda "
        "vacío y se cuenta.",
        [
            _hueco(
                "principal",
                "principal.csv",
                [("entidad", "texto"), ("ciudad", "texto"), ("importe", "numero")],
            )
        ],
        [
            _paso(
                "espacios",
                "recortar_espacios",
                "Recortar espacios",
                {"columna": "todas"},
                ["principal"],
            ),
            _paso(
                "partir",
                "dividir_columna",
                "Partir el texto",
                {
                    "columna": "entidad",
                    "separador": " ",
                    "nueva_columna_1": "nombre",
                    "nueva_columna_2": "apellidos",
                },
                ["espacios"],
            )
        ],
        "Texto partido",
        {
            "nombre": "Importe por nombre",
            "agrupar": ["nombre"],
            "medida": "sumar",
            "campo_medida": "importe",
        },
        (
            "«Ana García» ficticio en una sola columna.",
            "«Ana García» → nombre «Ana» y apellidos «García», en dos columnas.",
        ),
    ),
    _secundaria(
        "gen-calcular-fechas",
        "Calcular con fechas",
        ["dias entre fechas", "sumar meses", "sumar dias", "fin de mes", "calcular fechas"],
        "Tu tabla con fecha.",
        "Fecha calculada o días entre fechas en columna nueva.",
        "Suma 30 días como ejemplo editable. Espera entidad/fecha.",
        "No esconde la operación: queda escrita en el paso.",
        [_hueco("principal", "principal.csv", [("entidad", "texto"), ("fecha", "fecha")])],
        [
            _paso(
                "fechas",
                "calcular_fechas",
                "Sumar 30 días",
                {
                    "columna": "fecha",
                    "operacion": "sumar_dias",
                    "cantidad": 30,
                    "nueva_columna": "fecha_mas_30",
                },
                ["principal"],
            )
        ],
        "Fechas calculadas",
        {
            "nombre": "Filas por entidad",
            "agrupar": ["entidad"],
            "medida": "contar",
            "campo_medida": None,
        },
        ("Fecha ficticia 1 de enero.", "Sale 31 de enero."),
    ),
    _secundaria(
        "gen-descriptivos-frecuencias",
        "Cómo es una columna: descriptivos y frecuencias",
        ["descriptivos", "media mediana", "frecuencias", "como es una columna", "atipicos"],
        "Tu tabla limpia con grupo e importe.",
        "Resumen por grupo y banco preparado con descriptivos y frecuencias.",
        "Agrupa por grupo para la salida y prepara piezas de análisis. Espera grupo/importe.",
        "No inventa contraste sin R; descriptivos sí.",
        [_hueco("principal", "principal.csv", [("grupo", "texto"), ("importe", "numero")])],
        [
            _paso(
                "resumen",
                "agrupar_resumir",
                "Resumen por grupo",
                {
                    "agrupar": ["grupo"],
                    "medidas": [
                        {"campo": "importe", "medida": "media", "nombre": "media"},
                        {"campo": "importe", "medida": "mediana", "nombre": "mediana"},
                    ],
                },
                ["principal"],
            )
        ],
        "Resumen descriptivo",
        {
            "nombre": "Media por grupo",
            "agrupar": ["grupo"],
            "medida": "media",
            "campo_medida": "media",
        },
        ("Importes ficticios por grupo.", "Media y mediana por grupo con cuentas."),
    ),
    _secundaria(
        "gen-estadistica-comparada",
        "Comparar grupos y relaciones: estadística",
        ["comparar grupos", "estadistica", "correlacion", "regresion", "diferencias grupos"],
        "Tu tabla limpia con grupo, importe y otra cantidad.",
        "Salida lista y banco preparado para comparar y relacionar con R.",
        "Resume por grupo y prepara Comparar grupos, Correlación y Regresión. "
        "Espera grupo/importe/otra.",
        "No inventa ningún p sin R: queda en espera en ámbar, con el enlace "
        "oficial de la última versión de R y «Comprobar R»; ningún p inventado.",
        [
            _hueco(
                "principal",
                "principal.csv",
                [("grupo", "texto"), ("importe", "numero"), ("otra", "numero")],
            )
        ],
        [
            _paso(
                "resumen",
                "agrupar_resumir",
                "Resumen por grupo",
                {
                    "agrupar": ["grupo"],
                    "medidas": [{"campo": "importe", "medida": "media", "nombre": "media"}],
                },
                ["principal"],
            )
        ],
        "Base para estadística",
        {
            "nombre": "Media por grupo",
            "agrupar": ["grupo"],
            "medida": "media",
            "campo_medida": "media",
        },
        ("Dos grupos ficticios.", "Medias primero; contraste con R después."),
    ),
)


_CATALOGO = _CATALOGO + (
    _secundaria(
        "gen-limpiar-excel",
        "Limpiar un Excel",
        [
            "limpiar un excel",
            "limpiar excel",
            "excel sucio",
            "hoja de calculo sucia",
            "arreglar excel",
            "limpiar hoja",
            "excel de cada mes",
            "xlsx",
            "limpiar xlsx",
        ],
        "Tu Excel o CSV tal cual llega, con entidad, fecha e importe como texto.",
        "El archivo limpio: espacios recortados, importe como número, "
        "incompletas apartadas y repetidos fuera, con sus cuentas.",
        "Recorta espacios, pasa el importe a número y la fecha a fecha, "
        "aparta las filas sin entidad, fecha o importe y quita repetidos exactos en "
        "todas las columnas. Espera columnas: entidad, fecha, importe.",
        "No decide qué repetido es el bueno si difieren en algo más: "
        "esos quedan para que los mires, y lo apartado nunca desaparece "
        "en silencio.",
        [
            _hueco(
                "principal",
                "excel-sucio.csv",
                [("entidad", "texto"), ("fecha", "fecha"), ("importe", "texto")],
            )
        ],
        [
            _paso(
                "espacios",
                "recortar_espacios",
                "Recortar espacios",
                {"columna": "todas"},
                ["principal"],
            ),
            _paso(
                "numero",
                "cambiar_tipo",
                "Importe a número",
                {"columna": "importe", "tipo_nuevo": "numero"},
                ["espacios"],
            ),
            _paso(
                "fecha",
                "cambiar_tipo",
                "Fecha a fecha",
                {"columna": "fecha", "tipo_nuevo": "fecha"},
                ["numero"],
            ),
            _paso(
                "completas",
                "quitar_filas_con_celdas_vacias",
                "Apartar filas incompletas",
                {"columnas": ["entidad", "fecha", "importe"]},
                ["fecha"],
            ),
            _paso(
                "sin_repetidos",
                "quitar_duplicados",
                "Quitar repetidos exactos",
                {"columnas": []},  # repetido exacto: todas las columnas
                ["completas"],
            ),
        ],
        "Excel limpio",
        {
            "nombre": "Importe limpio por entidad",
            "agrupar": ["entidad"],
            "medida": "sumar",
            "campo_medida": "importe",
        },
        (
            "Excel ficticio con « Ana García » repetida, importe «1.234,56 €» "
            "como texto y una fila sin importe.",
            "Queda Ana García una vez con 1.234,56 como número; la fila "
            "sin importe queda apartada y contada.",
        ),
        para_quien="Para quien recibe cada mes un Excel o CSV sucio con "
        "espacios, importes como texto, repetidos y filas incompletas.",
    ),
    _secundaria(
        "gen-hacer-grafico",
        "Hacer un gráfico de tus datos",
        [
            "hacer un grafico",
            "grafico de tus datos",
            "grafico",
            "grafico de barras",
            "ensenar un grafico",
            "dibujar datos",
            "grafica",
        ],
        "Tu tabla con una columna de grupo y una cantidad.",
        "El total por grupo ordenado, su informe con gráfico y la pieza "
        "«Gráfico» del banco preparada sobre la salida.",
        "Agrupa y suma importe por grupo, ordena de mayor a menor y "
        "prepara el informe y el gráfico de barras. Espera columnas: "
        "grupo, importe.",
        "No inventa el gráfico sin datos: sin cargar tu archivo, el "
        "proyecto queda montado con su hueco y nada calculado.",
        [_hueco("principal", "datos.csv", [("grupo", "texto"), ("importe", "numero")])],
        [
            _paso(
                "espacios",
                "recortar_espacios",
                "Recortar espacios del grupo",
                {"columna": "grupo"},
                ["principal"],
            ),
            _paso(
                "con_grupo",
                "quitar_filas_con_celdas_vacias",
                "Apartar filas sin grupo",
                {"columnas": ["grupo"]},
                ["espacios"],
            ),
            _paso(
                "totales",
                "agrupar_resumir",
                "Total por grupo",
                {
                    "agrupar": ["grupo"],
                    "medidas": [
                        {"campo": "importe", "medida": "sumar", "nombre": "importe_total"},
                        {"campo": "grupo", "medida": "contar", "nombre": "filas"},
                    ],
                },
                ["con_grupo"],
            ),
            _paso(
                "orden",
                "ordenar",
                "De mayor a menor",
                {"columna": "importe_total", "direccion": "descendente"},
                ["totales"],
            ),
        ],
        "Datos para el gráfico",
        {
            "nombre": "Gráfico: importe total por grupo",
            "agrupar": ["grupo"],
            "medida": "sumar",
            "campo_medida": "importe_total",
            "orden": "medida_desc",
        },
        (
            "Datos ficticios: Tienda 100, Online 50 y Tienda 25.",
            "El gráfico enseña Tienda 125 primero y Online 50 después, con su tabla exacta detrás.",
        ),
        para_quien="Para quien tiene una tabla por grupos y quiere "
        "enseñar el total de cada grupo en un gráfico con su tabla exacta.",
    ),
)


def _ritmo_de_frecuencia(frecuencia: str) -> str:
    """Frecuencia de la tarea al ritmo que ya usa el asistente."""
    for ritmo in ("semanal", "mensual", "trimestral"):
        if ritmo in frecuencia:
            return ritmo
    return "cuando lo necesites"


def _contextualizada(tarea: dict, base: dict) -> dict:
    """Plantilla sectorial generada desde la base general de su patrón.

    Hereda fuentes-hueco, pasos y salida de la base (todo editable en
    el lienzo) y pone los nombres del sector: la tarea tal como la
    nombra su gente, qué se obtiene, qué suele venir mal, preguntas
    simples y mapeo de columnas esperadas a preguntas.
    """
    from etlmaster.registro_tareas import OBJETIVO_PREGUNTA_POR_PATRON, preguntas_tarea

    plantilla = copy.deepcopy(base)
    plantilla.update(
        id=tarea["id"],
        nombre=tarea["nombre"],
        sector=tarea["sector"],
        tipos_negocio=[tarea["profesion"]],
        ritmo=_ritmo_de_frecuencia(tarea["frecuencia"]),
        para_quien=f"Para {tarea['profesion']}: {tarea['nombre'].lower()}.",
        necesitas=(f"Tu archivo de {tarea['profesion']} para «{tarea['nombre']}» (CSV o Excel)."),
        obtienes=f"Obtienes: {tarea['salida']}.",
        descripcion=(
            f"{tarea['nombre']}, con los nombres de tu sector. "
            f"Se hace {tarea['frecuencia']} y obtienes: {tarea['salida']}."
            + (
                f" Ojo con lo que suele venir mal: {tarea['errores_tipicos']}."
                if tarea["errores_tipicos"]
                else ""
            )
        ),
        que_no_hace=(
            "No decide por ti: deja el resultado preparado y editable "
            "para que lo revises antes de usarlo."
        ),
        palabras_clave=[
            tarea["nombre"],
            tarea["sector"],
            tarea["profesion"],
            tarea["salida"],
        ],
        tarea_llano=tarea["nombre"],
        ejemplo_guiado=None,
        preguntas=preguntas_tarea(tarea),
        contextualizada=True,
        tarea_id=tarea["id"],
        patron=tarea["patron"],
    )
    # Huecos con el nombre de la tarea y mapeo honesto: solo las
    # columnas que una pregunta renombra de verdad van mapeadas a
    # esa pregunta (ver OBJETIVO_PREGUNTA_POR_PATRON); pasar a filas
    # mapea sus columnas de meses a la pregunta de lista. El resto
    # de columnas esperadas no las nombra ninguna pregunta.
    objetivos = OBJETIVO_PREGUNTA_POR_PATRON.get(tarea["patron"], {})
    mapeo: dict[str, dict[str, str]] = {}
    for fuente in plantilla["fuentes"]:
        columnas = ", ".join(nombre for nombre, _tipo in fuente["columnas"])
        fuente["hueco"] = (
            f"Suelta aquí tu archivo de {tarea['profesion']} para "
            f"«{tarea['nombre']}» — CSV o Excel con {columnas}. Aún sin cargar"
        )
        mapeo_fuente: dict[str, str] = {}
        for nombre, _tipo in fuente["columnas"]:
            for pregunta_id, objetivo in objetivos.items():
                if nombre == objetivo:
                    mapeo_fuente[nombre] = pregunta_id
            if tarea["patron"] == "desdinamizar" and nombre not in mapeo_fuente:
                # Las columnas que pasan a filas (enero, febrero…)
                # son la respuesta en lista de la pregunta clave;
                # la que identifica la fila no se renombra.
                paso = next(
                    (p for p in plantilla["pasos"] if p["accion"] == "columnas_a_filas"),
                    None,
                )
                if paso and nombre in (paso["parametros"].get("columnas") or []):
                    mapeo_fuente[nombre] = "columna-clave"
        mapeo[fuente["clave"]] = mapeo_fuente
    plantilla["mapeo_columnas"] = mapeo
    return plantilla


# Categorías del catálogo: las sectoriales antiguas con sector
# compuesto («Academia y clínica», «Autónomo y gestoría») no crean
# una categoría duplicada junto a las contextualizadas de Academia,
# Clínica, Autónomo y Gestoría: aparecen en las dos categorías que
# nombran. En «Todos» cada plantilla sale una sola vez.
CATEGORIAS_POR_SECTOR: dict[str, list[str]] = {
    "Academia y clínica": ["Academia", "Clínica"],
    "Autónomo y gestoría": ["Autónomo", "Gestoría"],
}


def categorias_de_sector(sector: str) -> list[str]:
    """Categorías de filtro en las que aparece un sector."""
    return list(CATEGORIAS_POR_SECTOR.get(sector, [sector]))


def categorias_plantilla(plantilla: dict) -> list[str]:
    """Categorías de filtro de una plantilla, por su sector."""
    return categorias_de_sector(plantilla["sector"])


def catalogo_contextualizadas(sector: str = "") -> list[dict]:
    """Plantillas sectoriales contextualizadas del registro de tareas.

    Una por tarea estudiada (304 en 24 sectores), generadas desde la
    base general de su patrón. No entran en ``catalogo_plantillas``
    para no inflar «Todos»: se llega a ellas por su sector o
    buscando con las palabras de la tarea.
    """
    from etlmaster.registro_tareas import TAREAS_ESTUDIADAS

    bases = {plantilla["id"]: plantilla for plantilla in _CATALOGO}
    return [
        _contextualizada(tarea, bases[tarea["base_id"]])
        for tarea in TAREAS_ESTUDIADAS
        if not sector or tarea["sector"] == sector
    ]


def catalogo_plantillas() -> list[dict]:
    """Catálogo completo como datos nuevos en cada llamada.

    Son las 64 de siempre (43 General + 21 sectoriales): las
    contextualizadas del registro de tareas van aparte, en
    ``catalogo_contextualizadas``, para no inflar «Todos».

    Returns:
        Lista de plantillas (copia profunda: mutarla no afecta al
        catálogo), en el orden de presentación del asistente.
    """
    return copy.deepcopy(list(_CATALOGO))


def plantilla_por_id(plantilla_id: str) -> dict | None:
    """Una plantilla por su id, o ``None`` si no existe.

    Resuelve también las sectoriales contextualizadas del registro
    de tareas (id ``ctx-…``), para que crear un proyecto desde una
    de ellas funcione igual que desde las 64 del catálogo.
    """
    for plantilla in _CATALOGO:
        if plantilla["id"] == plantilla_id:
            return copy.deepcopy(plantilla)
    from etlmaster.registro_tareas import tarea_por_id

    tarea = tarea_por_id(plantilla_id)
    if tarea is None:
        return None
    base = next(p for p in _CATALOGO if p["id"] == tarea["base_id"])
    return _contextualizada(tarea, base)


def _sin_acentos(texto: str) -> str:
    """Texto en minúsculas y sin acentos, para buscar como se habla."""
    descompuesto = unicodedata.normalize("NFD", str(texto or "").lower())
    return "".join(c for c in descompuesto if unicodedata.category(c) != "Mn")


# Bolsas de búsqueda precalculadas una vez: el catálogo es fijo y
# normalizar sus textos en cada búsqueda era trabajo repetido.
_BOLSAS_BUSQUEDA: tuple[str, ...] | None = None
# Tope de palabras que puntúan: buscar es una frase, no un documento.
# Sin tope, mil palabras repetidas inflaban los puntos y el motivo, y
# un texto enorme hacía la búsqueda lenta sin aportar encaje.
_MAX_PALABRAS_BUSQUEDA = 24


def _bolsas_busqueda() -> tuple[str, ...]:
    """Texto buscable normalizado de cada plantilla, en orden."""
    global _BOLSAS_BUSQUEDA
    if _BOLSAS_BUSQUEDA is None:
        _BOLSAS_BUSQUEDA = tuple(
            _sin_acentos(
                " ".join(
                    [
                        plantilla["nombre"],
                        plantilla["sector"],
                        *plantilla["tipos_negocio"],
                        *plantilla["palabras_clave"],
                        plantilla.get("tarea_llano") or "",
                        plantilla["para_quien"],
                        plantilla["necesitas"],
                        plantilla["obtienes"],
                        plantilla["descripcion"],
                    ]
                )
            )
            for plantilla in _CATALOGO
        )
    return _BOLSAS_BUSQUEDA


def buscar_plantillas(texto: str = "", sector: str = "", ritmo: str = "") -> list[dict]:
    """Plantillas ordenadas como en «¿Qué quieres resolver?».

    Mismo criterio que la interfaz: sector y ritmo suman, y cada
    palabra de más de dos letras que aparece en nombre, sector, tipos
    de negocio, palabras clave, tarea en llano o textos de la tarjeta
    suma. Sin criterio, el orden del catálogo. Puntúan como mucho las
    primeras 24 palabras distintas: repetir una palabra no suma más
    y un texto desbocado no hace la búsqueda lenta.

    Returns:
        Lista de ``{"plantilla": dict, "puntos": int, "motivo": str}``
        ordenada de más a menos encaje (empates: orden del catálogo).
    """
    palabras: list[str] = []
    for palabra in _sin_acentos(str(texto or "")[:2000]).split():
        if len(palabra) > 2 and palabra not in palabras:
            palabras.append(palabra[:64])
            if len(palabras) >= _MAX_PALABRAS_BUSQUEDA:
                break
    bolsas = _bolsas_busqueda()
    puntuadas = []
    for orden, plantilla in enumerate(_CATALOGO):
        puntos = 0
        motivos = []
        if sector and plantilla["sector"] == sector:
            puntos += 4
            motivos.append(f"es de tu tipo de negocio ({sector})")
        if ritmo and plantilla["ritmo"] == ritmo:
            puntos += 2
            motivos.append(f"está pensada para hacerlo {ritmo}")
        aciertos = [w for w in palabras if w in bolsas[orden]]
        if aciertos:
            puntos += len(aciertos) * 3
            motivos.append("encaja con lo que buscas: " + ", ".join(aciertos))
        puntuadas.append(
            {
                "plantilla": copy.deepcopy(plantilla),
                "puntos": puntos,
                "motivo": " y ".join(motivos),
                "_orden": orden,
                # El nombre exacto manda sobre sector y ritmo: quien
                # escribe el nombre entero quiere esa plantilla.
                "_exacto": bool(texto)
                and _sin_acentos(plantilla["nombre"]) == _sin_acentos(str(texto).strip()),
            }
        )
    puntuadas.sort(key=lambda x: (not x["_exacto"], -x["puntos"], x["_orden"]))
    for puntuada in puntuadas:
        del puntuada["_orden"]
        del puntuada["_exacto"]
    return puntuadas
