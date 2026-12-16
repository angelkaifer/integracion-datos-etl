"""Arranque dinámico del Dashboard (F2): perfilado y propuesta.

El dashboard nace con las salidas finales del proyecto ya conectadas:
se perfila la forma de cada columna (temporal, categórica, numérica,
booleana, geográfica, identificador o texto libre), su cardinalidad,
el rango de tiempo, la salud mínima y el volumen, y con eso se
compone la primera pantalla: armazón siempre presente (contexto,
filtro de tiempo con comparación, indicadores, tendencia, desglose,
tabla de detalle y alertas) más piezas propuestas según los datos,
aceptables, quitables o cambiables.

Las piezas del arranque guardan solo su receta en
``opciones.arranque`` (salida, rol y columnas): la cifra se recalcula
al cargar desde la salida final, nunca se guarda la cifra pintada.
Sin datos no se finge: la propuesta dice qué falta y cuál es el
primer paso. Cada pieza lleva su procedencia en
``opciones.procedencia`` para enseñarla a un clic.
"""

import math
import re
import unicodedata
from collections import Counter
from datetime import date, datetime, timedelta
from typing import Any

from .dashboard_contrato import producir_alerta, producir_indicador
from .tipos import convertir, encaja, es_vacio

ROLES_COLUMNA = (
    "temporal",
    "categorica",
    "numerica",
    "booleana",
    "geografica",
    "identificador",
    "texto",
)

_GEO = (
    "provincia",
    "ciudad",
    "municipio",
    "localidad",
    "pais",
    "comunidad",
    "region",
    "territorio",
    "poblacion",
    "barrio",
    "distrito",
    "comarca",
)
_ID = (
    "id",
    "codigo",
    "cod",
    "dni",
    "nif",
    "nie",
    "referencia",
    "ref",
    "numero_pedido",
    "num_pedido",
    "pedido",
    "factura",
    "expediente",
)
_DINERO = (
    "importe",
    "total",
    "precio",
    "venta",
    "ingreso",
    "gasto",
    "coste",
    "costo",
    "facturacion",
    "salario",
    "sueldo",
    "pago",
    "cobro",
    "margen",
    "beneficio",
)
_VOLUMEN = (
    "cantidad",
    "unidades",
    "volumen",
    "kilos",
    "litros",
    "horas",
    "minutos",
    "dias",
    "personas",
    "clientes",
)


def _normalizar(nombre: str) -> str:
    texto = unicodedata.normalize("NFKD", str(nombre).casefold())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", "_", texto).strip("_")


def _contiene(nombre_norm: str, claves: tuple[str, ...]) -> bool:
    partes = set(nombre_norm.split("_"))
    return any(clave in partes or nombre_norm == clave for clave in claves)


def _numero(valor: Any, tipo: str) -> float | None:
    if es_vacio(valor):
        return None
    try:
        convertido = convertir(valor, "numero" if tipo != "porcentaje" else "porcentaje")
    except (ValueError, TypeError):
        return None
    if isinstance(convertido, bool) or not isinstance(convertido, int | float):
        return None
    numero = float(convertido)
    return numero if math.isfinite(numero) else None


def _fecha(valor: Any, tipo: str) -> datetime | None:
    if es_vacio(valor):
        return None
    try:
        convertido = convertir(valor, tipo)
    except (ValueError, TypeError):
        return None
    if isinstance(convertido, datetime):
        return convertido.replace(tzinfo=None)
    if isinstance(convertido, date):
        return datetime(convertido.year, convertido.month, convertido.day)
    if isinstance(convertido, str):
        for formato in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%H:%M:%S", "%H:%M"):
            try:
                base = datetime.strptime(convertido.strip(), formato)
            except ValueError:
                continue
            if formato.startswith("%H"):
                return datetime(2000, 1, 1, base.hour, base.minute, base.second)
            return base
    return None


def _booleano(valor: Any) -> bool | None:
    if es_vacio(valor):
        return None
    try:
        convertido = convertir(valor, "si_no")
    except (ValueError, TypeError):
        return None
    return convertido if isinstance(convertido, bool) else None


def _granularidad(inicio: datetime, fin: datetime, tipo: str) -> str:
    """Cubeta de la tendencia: años por meses, semana por días, día por horas."""
    dias = (fin - inicio).total_seconds() / 86400
    if tipo == "hora" or dias <= 2:
        return "hora"
    if dias <= 31:
        return "dia"
    if dias <= 180:
        return "semana"
    if dias <= 1825:
        return "mes"
    return "ano"


def _granularidad_comparacion(inicio: datetime, fin: datetime, tipo: str) -> str:
    """Periodo que se compara: el último completo contra el anterior."""
    dias = (fin - inicio).total_seconds() / 86400
    if tipo == "hora" or dias <= 2:
        return "dia"
    if dias <= 62:
        return "mes"
    if dias <= 730:
        return "mes"
    return "ano"


def _clave_periodo(momento: datetime, granularidad: str) -> tuple[str, str, datetime]:
    """(clave ordenable, etiqueta llana, inicio del periodo)."""
    if granularidad == "hora":
        inicio = momento.replace(minute=0, second=0, microsecond=0)
        return inicio.strftime("%Y-%m-%dT%H"), inicio.strftime("%d/%m %H:00"), inicio
    if granularidad == "dia":
        inicio = momento.replace(hour=0, minute=0, second=0, microsecond=0)
        return inicio.strftime("%Y-%m-%d"), inicio.strftime("%d/%m/%Y"), inicio
    if granularidad == "semana":
        inicio = (momento - timedelta(days=momento.weekday())).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        return inicio.strftime("%Y-%m-%d"), "Sem. " + inicio.strftime("%d/%m"), inicio
    if granularidad == "mes":
        inicio = momento.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        meses = ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic")
        return inicio.strftime("%Y-%m"), f"{meses[inicio.month - 1]} {inicio.year}", inicio
    inicio = momento.replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0)
    return str(inicio.year), str(inicio.year), inicio


def perfilar_salida(salida: dict[str, Any]) -> dict[str, Any]:
    """Perfila una salida final: forma de columnas, no valores sueltos.

    Args:
        salida: dict con id, nombre, columnas [{nombre, tipo}], filas
            guardadas, num_filas exacto, completo, estado_datos.

    Returns:
        Perfil con rol y cardinalidad por columna, rango y
        granularidad del tiempo, medida principal, dimensión que más
        explica, segunda dimensión, salud mínima y volumen.
    """
    columnas = salida.get("columnas") or []
    filas = salida.get("filas") or []
    total = int(salida.get("num_filas") or len(filas))
    perfiles: list[dict[str, Any]] = []
    for columna in columnas:
        nombre = str(columna["nombre"])
        tipo = str(columna["tipo"])
        norm = _normalizar(nombre)
        valores = [fila.get(nombre) for fila in filas]
        presentes = [v for v in valores if not es_vacio(v)]
        vacios = len(valores) - len(presentes)
        distintos = len({repr(v) for v in presentes})
        imposibles = sum(1 for v in presentes if not encaja(v, tipo)) if tipo != "texto" else 0
        rol = _rol_columna(norm, tipo, distintos, len(presentes), presentes)
        perfil: dict[str, Any] = {
            "nombre": nombre,
            "tipo": tipo,
            "rol": rol,
            "cardinalidad": distintos,
            "vacios": vacios,
            "pct_vacios": round(100 * vacios / len(valores), 1) if valores else 0.0,
            "imposibles": imposibles,
            # Salud mínima: no se propone sobre columnas rotas.
            "sana": bool(presentes) and vacios <= len(valores) / 2 and imposibles == 0,
            "es_dinero": _contiene(norm, _DINERO),
            "es_volumen": _contiene(norm, _VOLUMEN),
        }
        if rol == "temporal":
            fechas = [f for f in (_fecha(v, tipo) for v in presentes) if f]
            if fechas:
                perfil["desde"] = min(fechas).isoformat()
                perfil["hasta"] = max(fechas).isoformat()
                perfil["granularidad"] = _granularidad(min(fechas), max(fechas), tipo)
                perfil["granularidad_comparacion"] = _granularidad_comparacion(
                    min(fechas), max(fechas), tipo
                )
        if rol == "numerica":
            numeros = [n for n in (_numero(v, tipo) for v in presentes) if n is not None]
            if numeros:
                perfil["minimo"] = min(numeros)
                perfil["maximo"] = max(numeros)
                perfil["suma"] = sum(numeros)
        if rol == "booleana":
            booleanos = [b for b in (_booleano(v) for v in presentes) if b is not None]
            if booleanos:
                perfil["pct_si"] = round(100 * sum(booleanos) / len(booleanos), 1)
        perfiles.append(perfil)
    medida = _medida_principal(perfiles)
    dimensiones = _dimensiones_que_explican(perfiles, filas, medida)
    temporal = next((p for p in perfiles if p["rol"] == "temporal" and p["sana"]), None)
    return {
        "salida_id": salida.get("id"),
        "nombre": salida.get("nombre") or "Salida",
        "columnas": perfiles,
        "num_filas": total,
        "filas_guardadas": len(filas),
        "completo": bool(salida.get("completo", True)),
        "estado_datos": salida.get("estado_datos") or {},
        "temporal": temporal["nombre"] if temporal else None,
        "rango_tiempo": (
            {
                "desde": temporal.get("desde"),
                "hasta": temporal.get("hasta"),
                "granularidad": temporal.get("granularidad"),
                "granularidad_comparacion": temporal.get("granularidad_comparacion"),
            }
            if temporal
            else None
        ),
        "medida_principal": medida,
        "dimension_explica": dimensiones[0] if dimensiones else None,
        "segunda_dimension": dimensiones[1] if len(dimensiones) > 1 else None,
        "dimensiones": dimensiones,
        "volumen": "pocas" if total <= 50 else "muchas",
    }


def _rol_columna(norm: str, tipo: str, distintos: int, presentes: int, valores: list[Any]) -> str:
    if tipo in ("fecha", "fecha_hora", "hora"):
        return "temporal"
    if tipo == "si_no":
        return "booleana"
    if tipo in ("email", "url"):
        return "identificador"
    es_id = _contiene(norm, _ID) or norm.endswith("_id")
    if tipo in ("entero", "numero", "porcentaje", "duracion"):
        # Un entero único por fila con nombre de código es un
        # identificador (contar distintos), no una medida que sumar.
        if es_id and presentes and distintos >= max(2, presentes * 0.9):
            return "identificador"
        return "numerica"
    # texto
    if es_id and presentes and distintos >= max(2, presentes * 0.8):
        return "identificador"
    textos_id = [str(v) for v in valores if isinstance(v, str)]
    if (
        textos_id
        and sum(1 for v in textos_id if re.fullmatch(r"[A-Za-z]{2,}[-_]?\d+", v.strip()))
        >= len(textos_id) * 0.8
    ):
        # «TEC-100», «PED-42»: códigos, se cuentan distintos.
        return "identificador"
    if _contiene(norm, _GEO) and 2 <= distintos <= 200:
        return "geografica"
    textos = [str(v) for v in valores if isinstance(v, str)]
    largo_medio = sum(len(v) for v in textos) / len(textos) if textos else 0
    if (
        2 <= distintos <= 20
        and presentes
        and largo_medio <= 40
        and (distintos <= presentes * 0.5 or distintos <= 6)
        and not (distintos == presentes and largo_medio > 25)
    ):
        return "categorica"
    if distintos == 1:
        return "categorica"
    return "texto"


def _medida_principal(perfiles: list[dict[str, Any]]) -> str | None:
    candidatas = [p for p in perfiles if p["rol"] == "numerica" and p["sana"]]
    if not candidatas:
        return None

    def clave(p: dict[str, Any]) -> tuple:
        return (
            0 if p["es_dinero"] else 1 if p["es_volumen"] else 2,
            1 if p["tipo"] == "porcentaje" else 0,
            p["pct_vacios"],
        )

    return min(candidatas, key=clave)["nombre"]


def _dimensiones_que_explican(
    perfiles: list[dict[str, Any]], filas: list[dict], medida: str | None
) -> list[str]:
    """Dimensiones ordenadas por cuánto reparten desigual la medida."""
    tipo_medida = next((p["tipo"] for p in perfiles if p["nombre"] == medida), "numero")
    hay_dimension = any(p["rol"] in ("categorica", "geografica") and p["sana"] for p in perfiles)
    puntuadas: list[tuple[float, str]] = []
    for perfil in perfiles:
        if perfil["rol"] not in ("categorica", "geografica", "booleana"):
            continue
        if perfil["rol"] == "booleana" and hay_dimension:
            continue
        if not perfil["sana"] or not 2 <= perfil["cardinalidad"] <= 50:
            continue
        reparto: Counter = Counter()
        for fila in filas:
            valor = fila.get(perfil["nombre"])
            if es_vacio(valor):
                continue
            peso = _numero(fila.get(medida), tipo_medida) if medida else None
            reparto[str(valor)] += abs(peso) if peso is not None else 1.0
        if len(reparto) < 2 or sum(reparto.values()) <= 0:
            continue
        cuotas = [v / sum(reparto.values()) for v in reparto.values()]
        # Desigualdad: 1 - entropía normalizada; reparte más desigual,
        # más explica. Empate: menos categorías, se lee mejor.
        entropia = -sum(c * math.log(c) for c in cuotas if c > 0)
        desigualdad = 1 - entropia / math.log(len(cuotas)) if len(cuotas) > 1 else 0.0
        puntuadas.append((-(desigualdad + 0.01 / len(cuotas)), perfil["nombre"]))
    return [nombre for _, nombre in sorted(puntuadas)]


# ---------------------------------------------------------------------------
# Cálculo de piezas desde la receta (la cifra nace al cargar)
# ---------------------------------------------------------------------------


def _filas_periodo(salida: dict, perfil: dict, seleccion: Any) -> tuple[list[dict], list[dict]]:
    """Filas del periodo elegido y del anterior, según el filtro."""
    filas = salida.get("filas") or []
    temporal = perfil.get("temporal")
    if not temporal or not seleccion or seleccion == "todo":
        return filas, []
    tipo = next(p["tipo"] for p in perfil["columnas"] if p["nombre"] == temporal)
    granularidad = (perfil.get("rango_tiempo") or {}).get("granularidad_comparacion") or "mes"
    periodos: dict[str, list[dict]] = {}
    for fila in filas:
        momento = _fecha(fila.get(temporal), tipo)
        if momento is None:
            continue
        clave, _, _ = _clave_periodo(momento, granularidad)
        periodos.setdefault(clave, []).append(fila)
    claves = sorted(periodos)
    if seleccion == "ultimo" and claves:
        actual = periodos[claves[-1]]
        anterior = periodos[claves[-2]] if len(claves) > 1 else []
        return actual, anterior
    if seleccion in periodos:
        indice = claves.index(seleccion)
        return periodos[seleccion], periodos[claves[indice - 1]] if indice else []
    return filas, []


def _suma(filas: list[dict], columna: str | None, tipo: str = "numero") -> float:
    if not columna:
        return float(len(filas))
    return sum(n for n in (_numero(f.get(columna), tipo) for f in filas) if n is not None)


def _procedencia(salida: dict, perfil: dict, calculo: str) -> str:
    estado = perfil.get("estado_datos") or {}
    frescura = estado.get("etiqueta") or "sin ejecutar"
    ejecutado = estado.get("ejecutado_en")
    rango = perfil.get("rango_tiempo") or {}
    periodo = ""
    if rango.get("desde"):
        periodo = f" Periodo de los datos: {rango['desde'][:10]} a {str(rango.get('hasta'))[:10]}."
    return (
        f"Sale de la salida «{perfil['nombre']}» ({perfil['num_filas']} filas). "
        f"Cálculo: {calculo}.{periodo} Datos: {frescura}"
        + (f", ejecutados el {str(ejecutado)[:10]}." if ejecutado else ".")
    )


def _datos_grafico(
    tipo_grafico: str,
    columna_x: str,
    columna_y: str,
    puntos: list[dict],
    filas_exactas: list[dict],
    tipo_x: str = "texto",
) -> dict[str, Any]:
    return {
        "avisos": [],
        "supuestos": [],
        "resumen": None,
        "cuentas": None,
        "cifra": None,
        "tipo_grafico": tipo_grafico,
        "columna_x": columna_x,
        "columna_y": columna_y,
        "columna_grupo": None,
        "extras": {},
        "tabla_exacta": {
            "columnas": [
                {"nombre": columna_x, "tipo": tipo_x},
                {"nombre": columna_y, "tipo": "numero"},
            ],
            "filas": filas_exactas,
        },
        "puntos": puntos,
    }


def calcular_pieza_arranque(
    pieza: dict, salida: dict, perfil: dict, seleccion_periodo: Any = None
) -> dict[str, Any]:
    """Datos reales de una pieza del arranque desde su receta.

    Si la salida no tiene filas guardadas completas, no se presenta un
    agregado de la muestra como total: la pieza lo dice en su hueco.
    """
    receta = (pieza.get("opciones") or {}).get("arranque") or {}
    rol = receta.get("rol")
    filas, anteriores = _filas_periodo(salida, perfil, seleccion_periodo)
    medida = receta.get("medida") or perfil.get("medida_principal")
    tipo_medida = next((p["tipo"] for p in perfil["columnas"] if p["nombre"] == medida), "numero")
    formato = "porcentaje" if tipo_medida == "porcentaje" else "numero"
    decimales = 0 if tipo_medida == "entero" and rol != "media" else 2
    if rol in (
        "indicador_medida",
        "indicador_registros",
        "indicador_media",
        "indicador_booleana",
        "indicador_distintos",
    ):
        if rol == "indicador_registros":
            # Con muestra guardada el conteo exacto es el de la
            # salida, no el de las filas guardadas.
            valor = (
                float(perfil["num_filas"])
                if not perfil.get("completo", True)
                else float(len(filas))
            )
            anterior = float(len(anteriores))
            etiqueta, fmt, dec = f"filas de «{perfil['nombre']}»", "numero", 0
        elif rol == "indicador_media":
            valor = _suma(filas, medida, tipo_medida) / len(filas) if filas else 0.0
            anterior = (
                _suma(anteriores, medida, tipo_medida) / len(anteriores) if anteriores else valor
            )
            etiqueta, fmt, dec = f"media de {medida} por fila", formato, 2
        elif rol == "indicador_booleana":
            columna = receta.get("columna")
            booleanos = [b for b in (_booleano(f.get(columna)) for f in filas) if b is not None]
            antes = [b for b in (_booleano(f.get(columna)) for f in anteriores) if b is not None]
            valor = 100 * sum(booleanos) / len(booleanos) if booleanos else 0.0
            anterior = 100 * sum(antes) / len(antes) if antes else valor
            etiqueta, fmt, dec = f"filas con «{columna}» en sí", "porcentaje", 1
        elif rol == "indicador_distintos":
            columna = receta.get("columna")
            valor = float(
                len({repr(f.get(columna)) for f in filas if not es_vacio(f.get(columna))})
            )
            anterior = (
                float(
                    len({repr(f.get(columna)) for f in anteriores if not es_vacio(f.get(columna))})
                )
                or valor
            )
            etiqueta, fmt, dec = f"valores distintos de {columna}", "numero", 0
        else:
            valor = _suma(filas, medida, tipo_medida)
            anterior = _suma(anteriores, medida, tipo_medida) if anteriores else valor
            etiqueta = f"suma de {medida}" if medida else "filas"
            fmt, dec = formato, decimales
        hay_comparacion = bool(anteriores)
        producida = producir_indicador(
            pieza["id"],
            pieza["titulo"],
            valor,
            formato=fmt,
            decimales=dec,
            etiqueta=etiqueta,
            valor_anterior=anterior,
            etiqueta_comparacion="vs. periodo anterior" if hay_comparacion else None,
            ocultar_comparacion=not hay_comparacion,
            posicion=pieza["posicion"],
            opciones=pieza.get("opciones") or {},
        )
        if not hay_comparacion:
            producida["datos"]["etiqueta"] = (
                etiqueta + " · sin periodo anterior con el que comparar en los datos"
            )
        return producida["datos"]
    if rol == "tendencia":
        temporal = perfil["temporal"]
        tipo_temporal = next(p["tipo"] for p in perfil["columnas"] if p["nombre"] == temporal)
        granularidad = (perfil.get("rango_tiempo") or {}).get("granularidad") or "mes"
        grupos: dict[str, tuple[str, float]] = {}
        for fila in salida.get("filas") or []:
            momento = _fecha(fila.get(temporal), tipo_temporal)
            if momento is None:
                continue
            clave, etiqueta_p, _ = _clave_periodo(momento, granularidad)
            peso = _numero(fila.get(medida), tipo_medida) if medida else None
            _, acumulado = grupos.get(clave, (etiqueta_p, 0.0))
            grupos[clave] = (etiqueta_p, acumulado + (peso if peso is not None else 1.0))
        ordenados = [grupos[clave] for clave in sorted(grupos)][-36:]
        nombre_y = f"Suma de {medida}" if medida else "Filas"
        return _datos_grafico(
            "linea",
            temporal,
            nombre_y,
            [
                {"x": etiqueta_p, "y": valor, "serie": None, "extras": {}}
                for etiqueta_p, valor in ordenados
            ],
            [{temporal: etiqueta_p, nombre_y: valor} for etiqueta_p, valor in ordenados],
        )
    if rol in ("desglose", "segunda_dimension", "geo", "booleana_grafico"):
        columna = receta.get("columna")
        reparto: Counter = Counter()
        for fila in filas:
            valor = fila.get(columna)
            if es_vacio(valor):
                continue
            peso = _numero(fila.get(medida), tipo_medida) if medida else None
            reparto[str(valor)] += peso if peso is not None else 1.0
        ordenado = reparto.most_common()
        cardinalidad = len(ordenado)
        if cardinalidad > 20:
            resto = sum(v for _, v in ordenado[10:])
            ordenado = ordenado[:10] + [("Otros", resto)]
        tipo_grafico = (
            "anillo"
            if 2 <= cardinalidad <= 6
            and all(v >= 0 for _, v in ordenado)
            and sum(v for _, v in ordenado) > 0
            else "barras"
        )
        nombre_y = f"Suma de {medida}" if medida else "Filas"
        return _datos_grafico(
            tipo_grafico,
            str(columna),
            nombre_y,
            [{"x": nombre, "y": valor, "serie": None, "extras": {}} for nombre, valor in ordenado],
            [{str(columna): nombre, nombre_y: valor} for nombre, valor in ordenado],
        )
    if rol == "dispersion":
        otra = receta.get("columna")
        tipo_otra = next((p["tipo"] for p in perfil["columnas"] if p["nombre"] == otra), "numero")
        puntos = []
        for fila in filas[:200]:
            x = _numero(fila.get(otra), tipo_otra)
            y = _numero(fila.get(medida), tipo_medida)
            if x is not None and y is not None:
                puntos.append({"x": x, "y": y, "serie": None, "extras": {}})
        return _datos_grafico(
            "dispersion",
            str(otra),
            str(medida),
            puntos,
            [{str(otra): p["x"], str(medida): p["y"]} for p in puntos],
            tipo_x="numero",
        )
    if rol == "detalle":
        columnas = [{"nombre": p["nombre"], "tipo": p["tipo"]} for p in perfil["columnas"]]
        limite = 50
        filas_detalle = []
        for fila in filas[:limite]:
            limpia = {}
            for columna in columnas:
                valor = fila.get(columna["nombre"])
                # La tabla del contrato exige celdas que encajen en su
                # tipo: lo que no encaja se enseña como texto solo si
                # la columna es de texto; si no, hueco declarado.
                if valor is not None and columna["tipo"] == "texto" and not isinstance(valor, str):
                    valor = str(valor)
                elif (
                    valor is not None
                    and columna["tipo"] != "texto"
                    and not encaja(valor, columna["tipo"])
                ):
                    valor = None
                limpia[columna["nombre"]] = valor
            filas_detalle.append(limpia)
        return {
            "avisos": [],
            "supuestos": [],
            "resumen": None,
            "cuentas": None,
            "cifra": None,
            "columnas": columnas,
            "filas": filas_detalle,
        }
    if rol == "alertas":
        avisos = _avisos_salud(salida, perfil)
        if avisos:
            nivel, mensaje, detalle = avisos[0]
        else:
            nivel, mensaje, detalle = (
                "verde",
                "Sin alertas en estos datos",
                "La medida y la dimensión principal están completas y la salida está al día.",
            )
        return producir_alerta(
            pieza["id"],
            pieza["titulo"],
            nivel,
            mensaje,
            detalle=detalle,
            posicion=pieza["posicion"],
            opciones=pieza.get("opciones") or {},
        )["datos"]
    if rol == "contexto":
        return {
            "avisos": [],
            "supuestos": [],
            "resumen": None,
            "cuentas": None,
            "cifra": None,
            "texto": _texto_contexto(salida, perfil),
            "aviso": False,
            "motivo": None,
            "nivel": None,
        }
    return {
        "avisos": [],
        "supuestos": [],
        "resumen": None,
        "cuentas": None,
        "cifra": None,
        "texto": "Esta pieza del arranque ya no sabe de qué salida sale. "
        "Quítala o compone el panel de nuevo desde «Calcular».",
        "aviso": True,
        "motivo": "sin_salida",
        "nivel": "ambar",
    }


def _avisos_salud(salida: dict, perfil: dict) -> list[tuple[str, str, str]]:
    avisos: list[tuple[str, str, str]] = []
    estado = (perfil.get("estado_datos") or {}).get("codigo")
    if estado and estado != "actual":
        avisos.append(
            (
                "ambar",
                "Estos datos no están al día",
                "Es el resultado anterior: ejecuta la transformación en "
                "«3 · Trabajo» para decidir con cifras de hoy.",
            )
        )
    if not perfil.get("completo", True):
        avisos.append(
            (
                "ambar",
                "Volumen grande: solo se guarda una muestra",
                f"La salida tiene {perfil['num_filas']} filas y guardadas "
                f"{perfil['filas_guardadas']}: los agregados del arranque no "
                "se presentan como totales.",
            )
        )
    for columna in perfil["columnas"]:
        if (
            columna["nombre"] in (perfil.get("medida_principal"), perfil.get("dimension_explica"))
            and columna["vacios"]
        ):
            avisos.append(
                (
                    "ambar",
                    f"«{columna['nombre']}» tiene {columna['vacios']} huecos",
                    "Las cifras suman solo las filas con valor; los huecos no cuentan como cero.",
                )
            )
        if columna["imposibles"]:
            avisos.append(
                (
                    "rojo",
                    f"«{columna['nombre']}» trae {columna['imposibles']} valores imposibles",
                    "No encajan en su tipo y quedan fuera de las cifras; "
                    "corrige en el lienzo de Trabajo.",
                )
            )
    return avisos


def _texto_contexto(salida: dict, perfil: dict) -> str:
    rango = perfil.get("rango_tiempo") or {}
    periodo = ""
    if rango.get("desde"):
        periodo = f" · {str(rango['desde'])[:10]} a {str(rango.get('hasta'))[:10]}"
    estado = (perfil.get("estado_datos") or {}).get("etiqueta") or "sin ejecutar"
    return f"{perfil['nombre']} · {perfil['num_filas']} filas{periodo} · {estado}"


# ---------------------------------------------------------------------------
# Propuesta: armazón + piezas según los datos
# ---------------------------------------------------------------------------


def _pieza(
    id_: str, tipo: str, titulo: str, posicion: dict, receta: dict, procedencia: str
) -> dict[str, Any]:
    return {
        "id": id_,
        "tipo": tipo,
        "titulo": titulo,
        "posicion": posicion,
        "bloqueada": False,
        "informe_id": None,
        "datos": {},
        "opciones": {"arranque": receta, "procedencia": procedencia},
    }


def componer_arranque(salida: dict) -> dict[str, Any]:
    """Primera pantalla compuesta desde una salida final, o el vacío.

    Returns:
        Dict {hay_datos, motivo, perfil, contexto, definicion,
        propuestas}: la definición es el armazón en una pantalla
        (indicadores, tendencia o desglose principal, desglose,
        detalle y alertas) y las propuestas son piezas extra
        aceptables, quitables o cambiables.
    """
    perfil = perfilar_salida(salida)
    filas = salida.get("filas") or []
    if not filas or not perfil["columnas"]:
        return {
            "hay_datos": False,
            "motivo": (
                "Todavía no hay una salida final con filas que mirar. "
                "Primer paso: termina un flujo en una Salida y pulsa "
                "«▶ Ejecutar transformación» en «3 · Trabajo»; al volver "
                "aquí la pantalla nace compuesta con tus datos."
            ),
            "perfil": perfil,
            "contexto": None,
            "definicion": None,
            "propuestas": [],
        }
    if not perfil["completo"]:
        # Muestra guardada: conteo exacto y aviso, nunca agregados
        # de la muestra como si fueran el total.
        piezas = [
            _pieza(
                "arranque-registros",
                "indicador",
                "Filas en la salida",
                {"x": 0, "y": 0, "ancho": 4, "alto": 2},
                {"rol": "indicador_registros", "salida_id": perfil["salida_id"]},
                _procedencia(salida, perfil, "conteo exacto de filas de la salida"),
            ),
            _pieza(
                "arranque-alertas",
                "alerta",
                "Que me avise",
                {"x": 4, "y": 0, "ancho": 8, "alto": 2},
                {"rol": "alertas", "salida_id": perfil["salida_id"]},
                _procedencia(salida, perfil, "salud mínima de la salida"),
            ),
            _pieza(
                "arranque-detalle",
                "tabla",
                "Detalle (muestra guardada)",
                {"x": 0, "y": 2, "ancho": 12, "alto": 3},
                {"rol": "detalle", "salida_id": perfil["salida_id"]},
                _procedencia(salida, perfil, "muestra guardada, no el total de filas"),
            ),
        ]
        return _resultado(salida, perfil, piezas, [])
    medida = perfil["medida_principal"]
    dimension = perfil["dimension_explica"]
    temporal = perfil["temporal"]
    piezas: list[dict[str, Any]] = []
    # Fila de indicadores con comparación.
    if medida:
        piezas.append(
            _pieza(
                "arranque-medida",
                "indicador",
                f"Total de {medida}",
                {"x": 0, "y": 0, "ancho": 4, "alto": 2},
                {"rol": "indicador_medida", "salida_id": perfil["salida_id"], "medida": medida},
                _procedencia(salida, perfil, f"suma de «{medida}» de las filas del periodo"),
            )
        )
    piezas.append(
        _pieza(
            "arranque-registros",
            "indicador",
            "Registros",
            {"x": 4 if medida else 0, "y": 0, "ancho": 4, "alto": 2},
            {"rol": "indicador_registros", "salida_id": perfil["salida_id"]},
            _procedencia(salida, perfil, "conteo de filas del periodo"),
        )
    )
    tercera = _tercer_indicador(salida, perfil, medida)
    if tercera:
        tercera["posicion"] = {"x": 8 if medida else 4, "y": 0, "ancho": 4, "alto": 2}
        piezas.append(tercera)
    # Tendencia principal; sin columna temporal, el desglose la sustituye.
    if temporal:
        piezas.append(
            _pieza(
                "arranque-tendencia",
                "grafico",
                f"Cómo va {medida or 'el volumen'} en el tiempo",
                {"x": 0, "y": 2, "ancho": 8, "alto": 3},
                {"rol": "tendencia", "salida_id": perfil["salida_id"], "medida": medida},
                _procedencia(
                    salida,
                    perfil,
                    f"suma de «{medida}» por periodo" if medida else "filas por periodo",
                ),
            )
        )
        if dimension:
            piezas.append(
                _pieza(
                    "arranque-desglose",
                    "grafico",
                    f"Reparto por {dimension}",
                    {"x": 8, "y": 2, "ancho": 4, "alto": 3},
                    {
                        "rol": "desglose",
                        "salida_id": perfil["salida_id"],
                        "medida": medida,
                        "columna": dimension,
                    },
                    _procedencia(
                        salida,
                        perfil,
                        f"suma de «{medida}» agrupada por «{dimension}»"
                        if medida
                        else f"filas agrupadas por «{dimension}»",
                    ),
                )
            )
    elif dimension:
        piezas.append(
            _pieza(
                "arranque-desglose",
                "grafico",
                f"Reparto por {dimension}",
                {"x": 0, "y": 2, "ancho": 8, "alto": 3},
                {
                    "rol": "desglose",
                    "salida_id": perfil["salida_id"],
                    "medida": medida,
                    "columna": dimension,
                },
                _procedencia(
                    salida,
                    perfil,
                    "sin columna temporal, el desglose principal sustituye a la tendencia",
                ),
            )
        )
        segunda = perfil["segunda_dimension"]
        if segunda:
            piezas.append(
                _pieza(
                    "arranque-segunda",
                    "grafico",
                    f"Reparto por {segunda}",
                    {"x": 8, "y": 2, "ancho": 4, "alto": 3},
                    {
                        "rol": "segunda_dimension",
                        "salida_id": perfil["salida_id"],
                        "medida": medida,
                        "columna": segunda,
                    },
                    _procedencia(
                        salida,
                        perfil,
                        f"suma de «{medida}» agrupada por «{segunda}»"
                        if medida
                        else f"filas agrupadas por «{segunda}»",
                    ),
                )
            )
    # Detalle y alertas cierran la pantalla.
    piezas.append(
        _pieza(
            "arranque-detalle",
            "tabla",
            "Detalle para comprobar",
            {"x": 0, "y": 5, "ancho": 8, "alto": 2},
            {"rol": "detalle", "salida_id": perfil["salida_id"]},
            _procedencia(salida, perfil, "filas de la salida tal cual, para cuadrar las cifras"),
        )
    )
    piezas.append(
        _pieza(
            "arranque-alertas",
            "alerta",
            "Que me avise",
            {"x": 8, "y": 5, "ancho": 4, "alto": 2},
            {"rol": "alertas", "salida_id": perfil["salida_id"]},
            _procedencia(salida, perfil, "salud mínima y frescura de la salida"),
        )
    )
    propuestas = _propuestas(salida, perfil, {p["id"] for p in piezas})
    return _resultado(salida, perfil, piezas, propuestas)


def _tercer_indicador(salida: dict, perfil: dict, medida: str | None) -> dict | None:
    booleana = next((p for p in perfil["columnas"] if p["rol"] == "booleana" and p["sana"]), None)
    if booleana:
        return _pieza(
            "arranque-proporcion",
            "indicador",
            f"% {booleana['nombre']}",
            {"x": 8, "y": 0, "ancho": 4, "alto": 2},
            {
                "rol": "indicador_booleana",
                "salida_id": perfil["salida_id"],
                "columna": booleana["nombre"],
            },
            _procedencia(salida, perfil, f"porcentaje de filas con «{booleana['nombre']}» en sí"),
        )
    identificador = next(
        (p for p in perfil["columnas"] if p["rol"] == "identificador" and p["sana"]), None
    )
    if identificador:
        return _pieza(
            "arranque-distintos",
            "indicador",
            f"{identificador['nombre']} distintos",
            {"x": 8, "y": 0, "ancho": 4, "alto": 2},
            {
                "rol": "indicador_distintos",
                "salida_id": perfil["salida_id"],
                "columna": identificador["nombre"],
            },
            _procedencia(
                salida, perfil, f"conteo de valores distintos de «{identificador['nombre']}»"
            ),
        )
    if medida:
        return _pieza(
            "arranque-media",
            "indicador",
            f"Media de {medida}",
            {"x": 8, "y": 0, "ancho": 4, "alto": 2},
            {"rol": "indicador_media", "salida_id": perfil["salida_id"], "medida": medida},
            _procedencia(salida, perfil, f"media de «{medida}» por fila"),
        )
    return None


def _propuestas(salida: dict, perfil: dict, en_panel: set[str]) -> list[dict[str, Any]]:
    """Piezas extra según los datos: aceptar, quitar o cambiar."""
    medida = perfil["medida_principal"]
    propuestas: list[dict[str, Any]] = []
    segunda = perfil["segunda_dimension"]
    if segunda and "arranque-segunda" not in en_panel:
        propuestas.append(
            {
                "clave": f"segunda-{_normalizar(segunda)}",
                "titulo": f"Reparto por {segunda}",
                "motivo": "Segunda dimensión que reparte la medida de forma desigual.",
                "pieza": _pieza(
                    "arranque-segunda",
                    "grafico",
                    f"Reparto por {segunda}",
                    {"x": 0, "y": 7, "ancho": 6, "alto": 3},
                    {
                        "rol": "segunda_dimension",
                        "salida_id": perfil["salida_id"],
                        "medida": medida,
                        "columna": segunda,
                    },
                    _procedencia(
                        salida,
                        perfil,
                        f"suma de «{medida}» agrupada por «{segunda}»"
                        if medida
                        else f"filas agrupadas por «{segunda}»",
                    ),
                ),
            }
        )
    geo = next(
        (
            p
            for p in perfil["columnas"]
            if p["rol"] == "geografica"
            and p["sana"]
            and p["nombre"] not in (perfil["dimension_explica"], segunda)
        ),
        None,
    )
    if geo:
        # Sin productor de mapa todavía: el reparto por territorio en
        # barras ordenadas dice dónde pasa sin inventar un mapa.
        propuestas.append(
            {
                "clave": f"geo-{_normalizar(geo['nombre'])}",
                "titulo": f"Dónde pasa: {geo['nombre']}",
                "motivo": "Columna geográfica; barras ordenadas mientras no "
                "haya productor de mapa.",
                "pieza": _pieza(
                    "arranque-geo",
                    "grafico",
                    f"Dónde pasa: {geo['nombre']}",
                    {"x": 0, "y": 7, "ancho": 6, "alto": 3},
                    {
                        "rol": "geo",
                        "salida_id": perfil["salida_id"],
                        "medida": medida,
                        "columna": geo["nombre"],
                    },
                    _procedencia(
                        salida,
                        perfil,
                        f"suma de «{medida}» agrupada por «{geo['nombre']}»"
                        if medida
                        else f"filas agrupadas por «{geo['nombre']}»",
                    ),
                ),
            }
        )
    booleana = next((p for p in perfil["columnas"] if p["rol"] == "booleana" and p["sana"]), None)
    if booleana and "arranque-proporcion" not in en_panel:
        propuestas.append(
            {
                "clave": f"booleana-{_normalizar(booleana['nombre'])}",
                "titulo": f"% {booleana['nombre']}",
                "motivo": "Proporción sí/no con su comparación.",
                "pieza": _pieza(
                    "arranque-proporcion",
                    "indicador",
                    f"% {booleana['nombre']}",
                    {"x": 0, "y": 7, "ancho": 4, "alto": 2},
                    {
                        "rol": "indicador_booleana",
                        "salida_id": perfil["salida_id"],
                        "columna": booleana["nombre"],
                    },
                    _procedencia(
                        salida, perfil, f"porcentaje de filas con «{booleana['nombre']}» en sí"
                    ),
                ),
            }
        )
    numericas = [
        p["nombre"]
        for p in perfil["columnas"]
        if p["rol"] == "numerica" and p["sana"] and p["nombre"] != medida
    ]
    if medida and numericas:
        otra = numericas[0]
        propuestas.append(
            {
                "clave": f"dispersion-{_normalizar(otra)}",
                "titulo": f"{medida} frente a {otra}",
                "motivo": "Relación entre las dos cifras principales.",
                "pieza": _pieza(
                    "arranque-dispersion",
                    "grafico",
                    f"{medida} frente a {otra}",
                    {"x": 0, "y": 7, "ancho": 6, "alto": 3},
                    {
                        "rol": "dispersion",
                        "salida_id": perfil["salida_id"],
                        "medida": medida,
                        "columna": otra,
                    },
                    _procedencia(salida, perfil, f"cada punto es una fila: «{otra}» y «{medida}»"),
                ),
            }
        )
    # Cambiar el desglose por otra dimensión también es una propuesta.
    for dimension in perfil["dimensiones"]:
        if dimension != perfil["dimension_explica"]:
            propuestas.append(
                {
                    "clave": f"cambiar-desglose-{_normalizar(dimension)}",
                    "titulo": f"Cambiar el desglose a {dimension}",
                    "motivo": "Mismo hueco, otra dimensión que explica.",
                    "cambia": "arranque-desglose",
                    "pieza": _pieza(
                        "arranque-desglose",
                        "grafico",
                        f"Reparto por {dimension}",
                        {"x": 8, "y": 2, "ancho": 4, "alto": 3},
                        {
                            "rol": "desglose",
                            "salida_id": perfil["salida_id"],
                            "medida": medida,
                            "columna": dimension,
                        },
                        _procedencia(
                            salida,
                            perfil,
                            f"suma de «{medida}» agrupada por «{dimension}»"
                            if medida
                            else f"filas agrupadas por «{dimension}»",
                        ),
                    ),
                }
            )
            break
    return propuestas


def _resultado(
    salida: dict, perfil: dict, piezas: list[dict], propuestas: list[dict]
) -> dict[str, Any]:
    filtros = []
    if perfil["temporal"]:
        filtros.append(
            {
                "id": "arranque-periodo",
                "tipo": "filtro",
                "titulo": "Periodo",
                "posicion": {"x": 0, "y": 0, "ancho": 3, "alto": 2},
                "bloqueada": False,
                "informe_id": None,
                "datos": {
                    "tipo_filtro": "periodo",
                    "seleccion": "ultimo",
                    "opciones": [
                        {"valor": "ultimo", "etiqueta": "Último periodo (vs. anterior)"},
                        {"valor": "todo", "etiqueta": "Todo el periodo"},
                    ],
                    "afectadas": [
                        p["id"] for p in piezas if p["opciones"]["arranque"]["rol"] != "tendencia"
                    ],
                },
                "opciones": {
                    "arranque": {"rol": "filtro_periodo", "salida_id": perfil["salida_id"]}
                },
            }
        )
    avisos = _avisos_salud(salida, perfil)
    rango = perfil.get("rango_tiempo") or {}
    periodo = f"{perfil['num_filas']} filas"
    if rango.get("desde"):
        periodo += f" · {str(rango['desde'])[:10]} a {str(rango.get('hasta'))[:10]}"
    contexto = {
        "que_se_mira": perfil["nombre"],
        "periodo": periodo,
        "frescura": (perfil.get("estado_datos") or {}).get("etiqueta") or "Sin ejecutar",
        "ejecutado_en": (perfil.get("estado_datos") or {}).get("ejecutado_en"),
        "alerta": (
            {"nivel": avisos[0][0], "mensaje": avisos[0][1]}
            if avisos
            else {"nivel": "verde", "mensaje": "Sin alertas"}
        ),
        "procedencia": _procedencia(salida, perfil, "armazón compuesto al abrir"),
    }
    return {
        "hay_datos": True,
        "motivo": None,
        "perfil": perfil,
        "contexto": contexto,
        "definicion": {
            "version": 1,
            "modo_vista": "panel",
            "zoom": 1.0,
            "filtros": filtros,
            "piezas": piezas,
            "arranque": {
                "salida_id": perfil["salida_id"],
                "primera_visita_hecha": False,
                "descartadas": [],
            },
        },
        "propuestas": propuestas,
    }
