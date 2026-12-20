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
from copy import deepcopy
from functools import lru_cache
from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from .dashboard_contrato import formatear_valor_indicador, producir_alerta, producir_indicador
from .dashboard_geo import emparejar_geo
from .dashboard_limites import (
    FILAS_PROMETIDAS,
    PUNTOS_MUESTRA_GRAFICO,
    indices_muestra_repartida,
)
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
    "eur",
    "euro",
    "euros",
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
# Nombres que prometen medida sin ambigüedad: con valores de
# texto no numéricos la columna está rota, no es una dimensión.
_DINERO_FUERTE = (
    "importe",
    "total",
    "precio",
    "ingreso",
    "gasto",
    "coste",
    "costo",
    "facturacion",
    "salario",
    "sueldo",
    "margen",
    "beneficio",
)
_VOLUMEN_FUERTE = ("cantidad", "unidades", "volumen", "kilos", "litros", "horas", "minutos")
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
# Nombre que promete dimensión de reparto: «categoria» con Cat01…
# Cat25 (una fila por categoría) es la dimensión de alta
# cardinalidad del bloque 1 —top 10 con «otros»—, no un
# identificador que contar aunque cada valor aparezca una vez y
# tenga forma de código (re-QA final2 F2, puntos 7 y 14).
_DIMENSION_NOMBRES = (
    "categoria",
    "producto",
    "articulo",
    "canal",
    "tipo",
    "grupo",
    "familia",
    "marca",
    "almacen",
    "tienda",
    "sucursal",
    "departamento",
    "seccion",
    "estado",
    "prioridad",
    "segmento",
    "linea",
    "clase",
)


# Nombre que promete fecha: «fecha», «fecha_compra», «momento». Si
# sus valores no son fechas, la columna está rota y se declara como
# temporal rota, no como texto sano (QA final F2: verde con la fecha
# y el importe rotos).
_TEMPORAL_NOMBRES = ("fecha", "momento", "timestamp", "dia", "hora", "instante")
# Nombre que promete texto libre: notas/comentarios no son una
# categoría aunque cada nota sea corta y única (F2-12); solo si el
# valor corto se repite mucho puede ser etiqueta de reparto.
_TEXTO_LIBRE_NOMBRES = (
    "nota",
    "notas",
    "comentario",
    "comentarios",
    "observacion",
    "observaciones",
    "descripcion",
    "detalle_texto",
    "texto_libre",
    "incidencia_texto",
    "motivo_texto",
)
# Centinelas clásicos de «sin dato» en sistemas de origen: -999 en
# una medida de importes normales no es una devolución, es un hueco
# disfrazado. Se avisa y se incluye tal cual; nunca se excluye en
# silencio ni se marca todo negativo como imposible (F2-5/F2-16).
_CENTINELAS = {-99999.0, -9999.0, -999.0, 999.0, 9999.0, 99999.0}


def _miles(n: int | float) -> str:
    """Entero con separador de miles español: 100.000, no 100000."""
    return f"{int(n):,}".replace(",", ".")


def _plural(n: int, singular: str, plural: str) -> str:
    return f"{_miles(n)} {singular if n == 1 else plural}"


def _fecha_llana(valor: Any) -> str:
    """Fecha en llano dd/mm/aaaa desde ISO; si no se entiende, tal cual."""
    texto = str(valor or "")[:10]
    partes = texto.split("-")
    if len(partes) == 3 and all(parte.isdigit() for parte in partes):
        return f"{partes[2]}/{partes[1]}/{partes[0]}"
    return texto


def _momento_madrid(valor: Any) -> str:
    """Instante ISO en hora de Europe/Madrid, en llano.

    Lo guardado viaja en UTC; enseñar la hora UTC como si fuera la
    de casa engaña una o dos horas (QA final F2). Sin zona en el
    texto se entiende UTC, que es como se guarda.
    """
    try:
        momento = datetime.fromisoformat(str(valor).replace("Z", "+00:00"))
    except ValueError:
        return _fecha_llana(valor)
    if momento.tzinfo is None:
        momento = momento.replace(tzinfo=UTC)
    local = momento.astimezone(ZoneInfo("Europe/Madrid"))
    return local.strftime("%d/%m/%Y a las %H:%M") + " (hora de Madrid)"


def _instante(valor: Any) -> datetime | None:
    try:
        momento = datetime.fromisoformat(str(valor).replace("Z", "+00:00"))
    except (ValueError, TypeError):
        return None
    if momento.tzinfo is None:
        momento = momento.replace(tzinfo=UTC)
    return momento


# F4 G1 (D4 propuesta): quién trae = vía de llegada en llano, sin
# inventar persona; la cuenta en servidor se decide en F7.
_VIA_FUENTE = {
    "archivo": "la trajiste tú, a mano, desde un archivo",
    "base_datos": "desde una tabla de tu base de datos",
    "api": "desde una API",
    "url": "desde una dirección web",
    "sheets": "desde una hoja de Sheets",
    "foto": "foto fija de una salida, no se actualiza",
}


def _cadencia_llana(dias: Any) -> str:
    """Cadencia declarada en llano: día/semana/mes (30 días)/N días."""
    if dias == 1:
        return "cada día"
    if dias == 7:
        return "cada semana"
    if dias == 30:
        return "cada mes (30 días)"
    return f"cada {dias} días"


def _fuentes_de(salida: dict | None, perfil: dict) -> list[dict]:
    fuentes = perfil.get("fuentes_alimentadoras")
    if not isinstance(fuentes, list):
        fuentes = (salida or {}).get("fuentes_alimentadoras")
    # Lista blanca (matriz G2 P9): el id técnico de la fuente no
    # viaja en el payload aunque un productor lo añada.
    return [
        {clave: valor for clave, valor in f.items() if clave != "id"}
        for f in fuentes or [] if isinstance(f, dict)
    ]


def _resumen_llegada(
    perfil: dict, salida: dict | None = None, ahora: datetime | None = None
) -> dict:
    """Verdad de llegada: manda la alimentadora más antigua.

    Sin cargar manda sobre cualquier fecha: el panel es tan fresco
    como su dato más viejo, y el que no ha llegado no tiene fecha.
    El resumen no esconde a las demás (corrección QA 0.11.133):
    cada alimentadora se juzga también por separado —llegó tras la
    ejecución y es dato nuevo, llegó idéntica, o su fecha es
    futura— porque mirar solo la más antigua escondía la recarga
    de la reciente, prometía cambio con la idéntica y tapaba la
    fecha futura tras una vieja.
    """
    fuentes = _fuentes_de(salida, perfil)
    sin_cargar = [f for f in fuentes if not f.get("llegada_en")]
    con_fecha = [f for f in fuentes if _instante(f.get("llegada_en"))]
    antigua = min(con_fecha, key=lambda f: _instante(f["llegada_en"])) if con_fecha else None
    estado = perfil.get("estado_datos") or {}
    ahora = ahora or datetime.now(UTC)
    if ahora.tzinfo is None:
        ahora = ahora.replace(tzinfo=UTC)
    ejecutado = _instante(estado.get("ejecutado_en"))

    def _nombres(lista: list[dict]) -> list[str]:
        return [str(f.get("nombre") or "Fuente") for f in lista]

    # F4 G3 (D1 A): tarde = cadencia declarada y pasó sin carga
    # nueva (ahora > llegada + cadencia; en el límite exacto aún
    # no). Sin cadencia, foto, sin cargar o llegada futura nunca
    # son «tarde»: cada uno ya dice su verdad en G1/G2. Espejo en
    # dashboard.js (fuentesTarde) para que el aviso nazca con el
    # tiempo sin recargar.
    for fuente in fuentes:
        cadencia = fuente.get("cadencia_dias")
        llegada = _instante(fuente.get("llegada_en"))
        esperada = (
            llegada + timedelta(days=cadencia)
            if llegada and isinstance(cadencia, int)
            and not isinstance(cadencia, bool)
            and 1 <= cadencia <= 365
            and fuente.get("origen") != "foto"
            else None
        )
        fuente["esperada_en"] = esperada.isoformat() if esperada else None
        fuente["tarde"] = bool(
            esperada and llegada <= ahora and ahora > esperada)
    tarde = [f for f in fuentes if f.get("tarde")]
    futuras = [f for f in con_fecha if _instante(f["llegada_en"]) > ahora]
    tras_ejecutar = [
        f for f in con_fecha
        if ejecutado and _instante(f["llegada_en"]) > ejecutado
        and _instante(f["llegada_en"]) <= ahora
    ]
    nuevas = [f for f in tras_ejecutar if not f.get("recarga_identica")]
    identicas = [f for f in tras_ejecutar if f.get("recarga_identica")]
    # Solo idéntica: lo único posterior a la ejecución es una
    # recarga con los mismos datos. La app real lo certifica en el
    # estado comparando componentes (un paso editado a la vez no
    # se esconde); sin esa marca se deriva de las alimentadoras.
    if "solo_recarga_identica" in estado:
        solo_identica = bool(estado.get("solo_recarga_identica")) and bool(identicas)
    else:
        solo_identica = bool(identicas) and not nuevas and not futuras
    return {
        "fuentes": fuentes,
        "sin_cargar": _nombres(sin_cargar),
        "llegada_en": antigua.get("llegada_en") if antigua and not sin_cargar else None,
        "fuente_mas_antigua": antigua.get("nombre") if antigua else None,
        "es_foto": bool(antigua and antigua.get("origen") == "foto"),
        "futuras": _nombres(futuras),
        # F4 G3: alimentadoras que llegan tarde según su cadencia
        # declarada, y la salida de este reloj (para editar la
        # cadencia desde el panel C sin id técnico de fuente).
        "tarde": _nombres(tarde),
        "salida_id": perfil.get("salida_id") or (salida or {}).get("id"),
        "nuevas_sin_ejecutar": _nombres(nuevas),
        "identicas_sin_ejecutar": _nombres(identicas),
        "solo_recarga_identica": solo_identica,
        "ejecutado_en": estado.get("ejecutado_en"),
        # F4 G2: el panel C declara la retención vigente y, por
        # fuente, si su última carga llegó tras esta ejecución.
        "retencion_cargas": int(
            perfil.get("retencion_cargas")
            or (salida or {}).get("retencion_cargas") or 0),
        "estado_codigo": estado.get("codigo"),
        "estado_etiqueta": estado.get("etiqueta"),
        "salida": perfil.get("nombre"),
    }


def _hace(segundos: float) -> str:
    if segundos < 90:
        return "ahora mismo"
    if segundos < 3600:
        return f"hace {_plural(round(segundos / 60), 'minuto', 'minutos')}"
    if segundos < 86400:
        return f"hace {_plural(round(segundos / 3600), 'hora', 'horas')}"
    return f"hace {_plural(round(segundos / 86400), 'día', 'días')}"


# Caché de cálculo por perfil (D9): perfilar una salida de 20.000
# filas y calcular sus 12 piezas no debe reparsear fechas ni números
# por pieza. La caché vive fuera del perfil (el perfil viaja en JSON
# a la pantalla) y guarda una referencia al perfil para no reutilizar
# nunca el id de un perfil ya liberado; solo se conservan los dos
# últimos perfiles, los de la pantalla que se está pintando.
_CACHE_PERFIL: dict[int, tuple[dict, dict]] = {}

# Partes de fecha que no son una medida aunque vengan como entero:
# sumar años (60.750) o meses no dice nada; son dimensión temporal.
_PARTES_FECHA = ("ano", "anio", "year", "ejercicio", "mes", "month", "trimestre", "semana")


def _cache_de(perfil: dict) -> dict:
    entrada = _CACHE_PERFIL.get(id(perfil))
    if entrada is not None and entrada[0] is perfil:
        return entrada[1]
    return {}


def _guardar_cache(perfil: dict, cache: dict) -> None:
    _CACHE_PERFIL[id(perfil)] = (perfil, cache)
    while len(_CACHE_PERFIL) > 2:
        _CACHE_PERFIL.pop(next(iter(_CACHE_PERFIL)))


def cache_de_perfil(perfil: dict) -> dict:
    """Caché de parseo del perfil (valores/fechas/números), para que
    el servicio la conserve junto al perfil cacheado por huella."""
    return _cache_de(perfil)


def reutilizar_perfil(perfil: dict, salida: dict,
                      cache: dict | None = None) -> dict:
    """Copia del perfil cacheado con lo volátil de hoy refrescado.

    F8 G1 corrección (caché honesta por huella): la forma de las
    columnas solo depende de las filas guardadas, pero el nombre
    visible, el estado/frescura, las fuentes alimentadoras y la
    retención pueden cambiar sin que cambie la huella; se refrescan
    desde la salida de esta petición para no congelar el reloj. La
    copia evita mutar el perfil que otra petición está pintando, y
    la caché de parseo se re-registra para la copia.
    """
    nuevo = deepcopy(perfil)
    nuevo["salida_id"] = salida.get("id")
    nuevo["nombre"] = salida.get("nombre") or "Salida"
    total = int(salida.get("num_filas") or len(salida.get("filas") or []))
    nuevo["num_filas"] = total
    nuevo["filas_entrada"] = int(salida.get("filas_entrada") or total)
    nuevo["descartadas"] = int(salida.get("descartadas") or 0)
    nuevo["filas_guardadas"] = len(salida.get("filas") or [])
    nuevo["completo"] = bool(salida.get("completo", True))
    nuevo["muestra_limite"] = bool(salida.get("_muestra_cargada"))
    nuevo["estado_datos"] = salida.get("estado_datos") or {}
    nuevo["fuentes_alimentadoras"] = [
        {clave: valor for clave, valor in f.items() if clave != "id"}
        for f in salida.get("fuentes_alimentadoras") or []
        if isinstance(f, dict)
    ]
    nuevo["retencion_cargas"] = int(salida.get("retencion_cargas") or 0)
    _guardar_cache(nuevo, cache if cache is not None else _cache_de(perfil))
    return nuevo


def _es_nombre_id(norm: str) -> bool:
    """Nombre de identificador: cliente_id, id_pedido, codigo_cliente.

    No basta que el nombre contenga «factura» o «pedido»:
    «importe_factura» es dinero; «numero_factura» es un código.
    """
    partes = norm.split("_")
    if norm in ("dni", "nif", "nie", "id", "codigo", "cod", "ref", "referencia"):
        return True
    if partes[-1] in ("id", "codigo", "cod", "ref", "referencia"):
        return True
    if partes[0] in ("id", "cod", "codigo", "ref"):
        return True
    return (
        len(partes) >= 2
        and partes[0] in ("numero", "num", "n")
        and partes[1]
        in (
            "pedido",
            "factura",
            "expediente",
            "cliente",
            "albaran",
            "socio",
            "empleado",
        )
    )


def _normalizar(nombre: str) -> str:
    texto = unicodedata.normalize("NFKD", str(nombre).casefold())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", "_", texto).strip("_")


def _contiene(nombre_norm: str, claves: tuple[str, ...]) -> bool:
    partes = set(nombre_norm.split("_"))
    return any(clave in partes or nombre_norm == clave for clave in claves)


# Columnas que no se suman aunque vengan como número: una nota o
# una puntuación se promedia, un porcentaje se promedia en % y un
# año es una parte de fecha (QA última vuelta F2, D5). Sumarlas
# («Total de nota 100», «Total de anio_fabricacion 40.426») es una
# cifra falsa aunque la suma cuadre.
_NOTA_NOMBRES = ("nota", "puntuacion", "valoracion", "rating", "score", "calificacion")
_PORCENTAJE_NOMBRES = ("pct", "porcentaje", "tasa", "ratio", "proporcion")
# Una media ya calculada por fila tampoco se suma (D4 QA ciega
# 0.11.105): «precio_medio_eur» sumaba 2.004 € en vez de
# promediar 41,75 €. Igual coste/ticket/edad media, precio
# unitario y promedio: se promedian por fila y se declara.
_MEDIA_NOMBRES = ("medio", "media", "promedio", "unitario", "unitaria",
                  "avg", "average")
# Booleanas donde el sí es lo malo: «% devuelto» al 90 % no es verde.
_BOOLEANA_MALA = (
    "devuelto",
    "devolucion",
    "error",
    "fallo",
    "incidencia",
    "rechazado",
    "cancelado",
    "impagado",
    "moroso",
    "reclamacion",
    "queja",
    "roto",
    "averia",
    "siniestro",
    "fraude",
    "vencido",
    "caducado",
    "bloqueado",
)


def _es_parte_fecha(norm: str) -> bool:
    return bool(set(norm.split("_")) & set(_PARTES_FECHA))


def _es_nota(norm: str) -> bool:
    return bool(set(norm.split("_")) & set(_NOTA_NOMBRES))


def _es_porcentaje_nombre(norm: str) -> bool:
    return bool(set(norm.split("_")) & set(_PORCENTAJE_NOMBRES))


def _es_media_nombre(norm: str) -> bool:
    return bool(set(norm.split("_")) & set(_MEDIA_NOMBRES))


def _agregacion_columna(norm: str, tipo: str, rol: str) -> str:
    """Cómo se agrega una columna sin mentir: suma, media o año."""
    if rol != "numerica":
        return "anio" if _es_parte_fecha(norm) and tipo in ("entero", "numero") else "ninguna"
    if tipo == "porcentaje" or _es_porcentaje_nombre(norm):
        return "porcentaje"
    if _es_nota(norm) or _es_media_nombre(norm):
        return "media"
    return "suma"


def _direccion_booleana(norm: str) -> str:
    return "menor_mejor" if set(norm.split("_")) & set(_BOOLEANA_MALA) else "mayor_mejor"


def _nombre_llano(nombre: str) -> str:
    """Nombre de columna en lenguaje de negocio, sin guiones bajos.

    «pct_descuento» se lee «% de descuento», «anio_fabricacion»
    «año de fabricación» e «id_venta» «venta»: el título de una
    pieza no enseña el nombre crudo de la columna (F2-19).
    """
    norm = _normalizar(nombre)
    partes = [parte for parte in norm.split("_") if parte]
    if len(partes) > 1 and partes[0] in ("id", "cod", "codigo"):
        partes = partes[1:]
    if len(partes) > 1 and partes[-1] in ("id", "cod", "codigo"):
        partes = partes[:-1]
    # «importe_eur» se lee «importe»: la moneda ya va en la cifra.
    if len(partes) > 1 and partes[-1] in ("eur", "euro", "euros"):
        partes = partes[:-1]
    acentos = {
        "anio": "año",
        "ano": "año",
        "fabricacion": "fabricación",
        "puntuacion": "puntuación",
        "valoracion": "valoración",
        "calificacion": "calificación",
        "proporcion": "proporción",
        "devolucion": "devolución",
        "reclamacion": "reclamación",
        "telefono": "teléfono",
        "direccion": "dirección",
        "poblacion": "población",
        "region": "región",
        "categoria": "categoría",
        "cliente": "cliente",
        "numero": "número",
        "codigo": "código",
    }
    if partes and partes[0] == "pct":
        resto = " ".join(acentos.get(parte, parte) for parte in partes[1:])
        return f"% de {resto}" if resto else "%"
    if partes and partes[-1] == "pct":
        resto = " ".join(acentos.get(parte, parte) for parte in partes[:-1])
        return f"{resto} (%)" if resto else "%"
    if partes and partes[0] in ("anio", "ano"):
        resto = " ".join(acentos.get(parte, parte) for parte in partes[1:])
        return f"año de {resto}" if resto else "año"
    return " ".join(acentos.get(parte, parte) for parte in partes) or str(nombre)


def _numero(valor: Any, tipo: str) -> float | None:
    if es_vacio(valor):
        return None
    # Vía rápida (D9): el número ya guardado como número no pasa por
    # la conversión de texto; con 20.000 filas es el camino caliente.
    if isinstance(valor, int | float) and not isinstance(valor, bool):
        numero = float(valor)
        return numero if math.isfinite(numero) else None
    if isinstance(valor, str) and tipo != "porcentaje":
        # Vía rápida texto simple (100k): «1234.56», «1234,56» y
        # enteros sin pasar por la conversión completa; miles con
        # punto, moneda y demás formatos siguen por convertir.
        texto = valor.strip()
        cuerpo = texto[1:] if texto[:1] in "+-" else texto
        if cuerpo.isdigit():
            return float(texto)
        if cuerpo.count(".") + cuerpo.count(",") == 1:
            entero, _, decimales = cuerpo.replace(",", ".").partition(".")
            if entero.isdigit() and decimales.isdigit():
                return float(texto.replace(",", "."))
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
    # Vía rápida (D9): la fecha guardada en ISO se lee sin strptime,
    # que era el coste dominante con 20.000 filas (tres intentos de
    # formato por valor y por pieza).
    if isinstance(valor, datetime):
        return valor.replace(tzinfo=None)
    if isinstance(valor, date):
        return datetime(valor.year, valor.month, valor.day)
    if isinstance(valor, str):
        texto = valor.strip()
        if (
            len(texto) == 10
            and texto[4] == "-"
            and texto[7] == "-"
            and texto[:4].isdigit()
            and texto[5:7].isdigit()
            and texto[8:].isdigit()
        ):
            try:
                return datetime(int(texto[:4]), int(texto[5:7]), int(texto[8:]))
            except ValueError:
                return None
        if len(texto) >= 19 and texto[4] == "-" and texto[7] == "-" and texto[10] in "T ":
            try:
                return datetime.fromisoformat(texto.replace("Z", "+00:00")).replace(tzinfo=None)
            except ValueError:
                pass
    try:
        convertido = convertir(valor, tipo)
    except (ValueError, TypeError):
        return None
    if isinstance(convertido, datetime):
        return convertido.replace(tzinfo=None)
    if isinstance(convertido, date):
        return datetime(convertido.year, convertido.month, convertido.day)
    if isinstance(convertido, str):
        for formato in (
            "%Y-%m-%dT%H:%M:%S",
            "%Y-%m-%d %H:%M:%S",
            "%Y-%m-%d",
            "%d/%m/%Y %H:%M",
            "%d/%m/%Y",
            "%H:%M:%S",
            "%H:%M",
        ):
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
    if isinstance(valor, bool):
        return valor
    if isinstance(valor, str):
        texto = valor.strip().lower()
        if texto in ("si", "sí", "true", "1", "yes"):
            return True
        if texto in ("no", "false", "0"):
            return False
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
    # Una semana o un mes de datos se compara por semanas: por meses
    # sería un solo periodo y no habría anterior con el que comparar
    # (definición: semana por días; la comparación, semana a semana).
    if dias <= 45:
        return "semana"
    if dias <= 730:
        return "mes"
    return "ano"


@lru_cache(maxsize=8192)
def _clave_periodo(momento: datetime, granularidad: str) -> tuple[str, str, datetime]:
    """(clave ordenable, etiqueta llana, inicio del periodo)."""
    # Sin strftime: se llama por fila al perfilar 100k y era el
    # cuello de botella del arranque (QA entera F2-17).
    if granularidad == "hora":
        inicio = momento.replace(minute=0, second=0, microsecond=0)
        return (
            f"{inicio.year:04d}-{inicio.month:02d}-{inicio.day:02d}T{inicio.hour:02d}",
            f"{inicio.day:02d}/{inicio.month:02d} {inicio.hour:02d}:00",
            inicio,
        )
    if granularidad == "dia":
        inicio = momento.replace(hour=0, minute=0, second=0, microsecond=0)
        return (
            f"{inicio.year:04d}-{inicio.month:02d}-{inicio.day:02d}",
            f"{inicio.day:02d}/{inicio.month:02d}/{inicio.year:04d}",
            inicio,
        )
    if granularidad == "semana":
        inicio = (momento - timedelta(days=momento.weekday())).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        return (
            f"{inicio.year:04d}-{inicio.month:02d}-{inicio.day:02d}",
            f"semana del {inicio.day:02d}/{inicio.month:02d}",
            inicio,
        )
    if granularidad == "mes":
        inicio = momento.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        meses = ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic")
        return (
            f"{inicio.year:04d}-{inicio.month:02d}",
            f"{meses[inicio.month - 1]} {inicio.year}",
            inicio,
        )
    inicio = momento.replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0)
    return str(inicio.year), str(inicio.year), inicio


def _siguiente_periodo(inicio: datetime, granularidad: str) -> datetime:
    """Inicio de la cubeta siguiente (para rellenar huecos, D4)."""
    if granularidad == "hora":
        return inicio + timedelta(hours=1)
    if granularidad == "dia":
        return inicio + timedelta(days=1)
    if granularidad == "semana":
        return inicio + timedelta(days=7)
    if granularidad == "mes":
        return inicio.replace(
            year=inicio.year + (inicio.month == 12),
            month=1 if inicio.month == 12 else inicio.month + 1,
        )
    return inicio.replace(year=inicio.year + 1)


def _periodo_anterior(inicio: datetime, granularidad: str) -> datetime:
    """Inicio de la cubeta anterior de calendario (aunque esté vacía)."""
    if granularidad == "hora":
        return inicio - timedelta(hours=1)
    if granularidad == "dia":
        return inicio - timedelta(days=1)
    if granularidad == "semana":
        return inicio - timedelta(days=7)
    if granularidad == "mes":
        return inicio.replace(
            year=inicio.year - (inicio.month == 1),
            month=12 if inicio.month == 1 else inicio.month - 1,
        )
    return inicio.replace(year=inicio.year - 1)


_MESES_LLANOS = (
    "enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
    "agosto", "septiembre", "octubre", "noviembre", "diciembre",
)


def etiqueta_periodo_llana(clave: str, granularidad: str) -> str:
    """Periodo nombrado en llano: «marzo de 2026», «semana del 09/03/2026».

    Una clave que no encaja con su granularidad (otra granularidad
    o inventada) se rechaza en llano, nunca con error interno en
    inglés (corrección QA final2 0.11.147 P16).
    """
    partes = str(clave).split("-")
    try:
        if granularidad == "mes":
            ano, mes = partes[:2]
            if len(partes) < 2 or not 1 <= int(mes) <= 12 \
                    or not ano.isdigit():
                raise ValueError(clave)
            return f"{_MESES_LLANOS[int(mes) - 1]} de {ano}"
        if granularidad == "semana":
            ano, mes, dia = partes[:3]
            if len(partes) < 3:
                raise ValueError(clave)
            datetime(int(ano), int(mes), int(dia))
            return f"semana del {dia}/{mes}/{ano}"
        if granularidad == "dia":
            ano, mes, dia = partes[:3]
            if len(partes) < 3:
                raise ValueError(clave)
            datetime(int(ano), int(mes), int(dia))
            return f"{dia}/{mes}/{ano}"
    except (ValueError, IndexError):
        raise ValueError(
            "Ese periodo no está entre los periodos que ofrecen "
            "los datos de este panel: elige uno de los periodos "
            "ofrecidos o todo el periodo.") from None
    return clave


def _inicio_de_clave_periodo(clave: str, granularidad: str) -> datetime | None:
    """Inicio de calendario de una clave de periodo, o None si no encaja."""
    try:
        if granularidad == "mes":
            ano, mes = clave.split("-")[:2]
            return datetime(int(ano), int(mes), 1)
        if granularidad in ("semana", "dia"):
            ano, mes, dia = clave.split("-")[:3]
            return datetime(int(ano), int(mes), int(dia))
        if granularidad == "ano":
            return datetime(int(clave), 1, 1)
    except (ValueError, IndexError):
        return None
    return None


def periodo_cerrado_para_foto(perfil: dict, ahora: datetime) -> dict:
    """Periodo de comparación ya cerrado que toca fotografiar (F4 G5).

    Se apoya en la granularidad de comparación existente del perfil
    (semana lunes–domingo, mes de calendario, año), sin calendario
    paralelo. Candidato: el periodo más reciente presente en los
    datos cuyo cierre ya pasó según ``ahora`` (fecha de negocio,
    Europe/Madrid, sin zona). Sin periodo fiable no se inventa:
    sin columna de tiempo, con un solo periodo, sin ejecutar o con
    granularidad diaria/horaria se devuelve el motivo en llano.

    Returns:
        Dict {clave, granularidad, etiqueta, inicio, fin} del periodo
        cerrado, o {motivo} en llano si no hay foto automática.
    """
    rango = perfil.get("rango_tiempo") or {}
    granularidad = rango.get("granularidad_comparacion")
    if not perfil.get("temporal") or not granularidad:
        if perfil.get("temporal_rota"):
            return {"motivo": (
                "La columna de tiempo de esta salida está rota, así que "
                "no hay periodo de comparación fiable y no se guarda "
                "foto automática al cerrar el periodo. La foto manual "
                "de hoy sigue disponible.")}
        return {"motivo": (
            "Esta salida no tiene columna de tiempo, así que no hay "
            "periodo de comparación que cerrar y no se guarda foto "
            "automática. La foto manual de hoy sigue disponible.")}
    estado = perfil.get("estado_datos") or {}
    if estado.get("codigo") == "sin_ejecutar" or not estado.get("ejecutado_en"):
        return {"motivo": (
            "La salida aún no se ha ejecutado: sin cifras ejecutadas "
            "no se guarda foto automática al cerrar el periodo. "
            "Ejecuta la transformación y la comprobación se hará "
            "entonces; la foto manual de hoy sigue disponible.")}
    periodos = perfil.get("periodos") or []
    if len(periodos) < 2:
        return {"motivo": (
            "Solo hay un periodo en los datos: sin periodo anterior "
            "con el que comparar no se guarda foto automática al "
            "cerrar el periodo. La foto manual de hoy sigue "
            "disponible.")}
    if granularidad not in ("semana", "mes", "ano"):
        return {"motivo": (
            "El periodo de comparación de estos datos es diario, así "
            "que no se guarda foto automática al cerrar el periodo "
            "(la automática es de semana, mes o año). La foto manual "
            "de hoy sigue disponible.")}
    ahora_sin_zona = ahora.replace(tzinfo=None) if ahora.tzinfo else ahora
    for periodo in reversed(periodos):
        clave = str(periodo.get("valor") or "")
        inicio = _inicio_de_clave_periodo(clave, granularidad)
        if inicio is None:
            continue
        fin = _siguiente_periodo(inicio, granularidad)
        if fin <= ahora_sin_zona:
            return {
                "clave": clave,
                "granularidad": granularidad,
                "etiqueta": etiqueta_periodo_llana(clave, granularidad),
                "inicio": inicio.isoformat(),
                "fin": fin.isoformat(),
            }
    return {"motivo": (
        "El periodo de comparación más reciente aún no ha cerrado: "
        "la foto automática se guardará cuando cierre y se abra el "
        "Dashboard, se ejecute o se actualice. La foto manual de "
        "hoy sigue disponible.")}


def _imposible_rapido(valor: Any, tipo: str) -> bool | None:
    """Imposible seguro sin clasificar; None = hay que preguntar a encaja."""
    if tipo in ("numero", "porcentaje"):
        if isinstance(valor, int | float) and not isinstance(valor, bool):
            return not math.isfinite(float(valor))
    elif tipo == "entero":
        if isinstance(valor, int) and not isinstance(valor, bool):
            return False
        if isinstance(valor, float):
            return not valor.is_integer()
    elif tipo == "si_no":
        if isinstance(valor, bool):
            return False
    elif tipo in ("fecha", "fecha_hora", "hora"):
        if isinstance(valor, date | datetime):
            return False
        if isinstance(valor, str) and _fecha(valor, tipo) is not None:
            return False
    return None


def _extremos_columna(norm: str, tipo: str, valores: list[float]) -> dict[str, Any]:
    """Valores extremos/imposibles de negocio, sin excluir ninguno.

    Imposible seguro por significado (porcentaje fuera de 0-100,
    nota fuera de 0-10, edad fuera de 0-130) y extremo estadístico
    aislado (centinela o muy lejos del resto). Un negativo normal
    —devolución, ajuste, temperatura— dentro de la distribución no
    se marca: la regla es por significado y aislamiento, no signo.
    """
    if not valores:
        return {"cuantos": 0, "ejemplos": [], "imposibles": 0,
                "valores": [], "valores_imposibles": []}
    imposibles: list[float] = []
    partes = set(norm.split("_"))
    for valor in valores:
        if tipo == "porcentaje" or partes & set(_PORCENTAJE_NOMBRES):
            # Fracción 0-1 también es porcentaje válido; 150 no.
            if valor < 0 or valor > 100:
                imposibles.append(valor)
        elif partes & set(_NOTA_NOMBRES):
            if valor < 0 or valor > 10:
                imposibles.append(valor)
        elif "edad" in partes and (valor < 0 or valor > 130):
            imposibles.append(valor)
    extremos = list(imposibles)
    if len(valores) >= 8:
        ordenados = sorted(valores)

        def cuantil(q: float) -> float:
            pos = q * (len(ordenados) - 1)
            bajo = int(pos)
            alto = min(bajo + 1, len(ordenados) - 1)
            return ordenados[bajo] + (ordenados[alto] - ordenados[bajo]) * (pos - bajo)

        q1, mediana, q3 = cuantil(0.25), cuantil(0.5), cuantil(0.75)
        iqr = q3 - q1
        tipico = max(abs(mediana), iqr, 1.0)
        for valor in valores:
            if valor in extremos:
                continue
            lejos = valor < q1 - 3 * iqr or valor > q3 + 3 * iqr
            # Con IQR 0 (todo 100 y un -999) lejos ya es verdad;
            # se exige además distancia grande frente a lo típico
            # para no marcar la cola normal de una distribución.
            if (lejos or valor in _CENTINELAS) and abs(valor - mediana) >= 5 * tipico:
                extremos.append(valor)
    ejemplos = sorted(set(extremos), key=abs, reverse=True)[:3]
    return {
        "cuantos": len(extremos),
        "ejemplos": ejemplos,
        "imposibles": len(imposibles),
        # Valores extremos concretos: el aviso de cada pieza se
        # acota a si están en el subconjunto que esa pieza mira
        # (QA entera F2-5/F2-16), no a toda la columna siempre.
        "valores": sorted(set(extremos)),
        "valores_imposibles": sorted(set(imposibles)),
    }


def _texto_extremos(perfil_columna: dict) -> str | None:
    extremos = perfil_columna.get("extremos") or {}
    cuantos = int(extremos.get("cuantos") or 0)
    if not cuantos:
        return None
    ejemplos = ", ".join(
        f"{valor:,.0f}".replace(",", ".").replace("-", "−")
        if float(valor).is_integer()
        else f"{valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        for valor in extremos.get("ejemplos") or []
    )
    clase = "imposible" if extremos.get("imposibles") else "extremo"
    return (
        f"{_plural(cuantos, 'valor', 'valores')} {clase}"
        f"{'s' if cuantos != 1 else ''} en «{_nombre_llano(perfil_columna['nombre'])}»"
        + (f" ({ejemplos})" if ejemplos else "")
        + ": incluido tal cual."
    )


def _texto_extremos_en(perfil_columna: dict, valores_presentes) -> str | None:
    """Aviso de extremo solo si está en el subconjunto mirado.

    Antes cada pieza repetía el aviso de toda la columna: el
    −999 de mayo salía en el indicador de diciembre, en el
    % pagado y con filtros que lo excluían (QA entera F2-5/8/16).
    """
    extremos = perfil_columna.get("extremos") or {}
    buscados = set(extremos.get("valores") or extremos.get("ejemplos") or [])
    if not buscados:
        return None
    presentes = [v for v in valores_presentes if v is not None and v in buscados]
    if not presentes:
        return None
    imposibles = set(extremos.get("valores_imposibles") or [])
    clase = "imposible" if any(v in imposibles for v in presentes) else "extremo"
    ejemplos = ", ".join(
        f"{valor:,.0f}".replace(",", ".").replace("-", "−")
        if float(valor).is_integer()
        else f"{valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        for valor in sorted(set(presentes), key=abs, reverse=True)[:3]
    )
    cuantos = len(presentes)
    return (
        f"{_plural(cuantos, 'valor', 'valores')} {clase}"
        f"{'s' if cuantos != 1 else ''} en «{_nombre_llano(perfil_columna['nombre'])}»"
        f" ({ejemplos}): incluido tal cual."
    )


def _categorias_comparables(
    perfiles: list[dict[str, Any]],
    dimensiones: list[str],
    cache: dict[str, Any],
) -> list[dict[str, Any]]:
    """Columnas que la ventana Comparar puede ofrecer (G4 F3).

    Comparar «otra categoría» no puede limitarse a la dimensión
    principal compuesta (QA Grupo 4 F3 0.11.123, parciales
    8/9/10: con `cliente` principal, Sevilla frente a Cádiz no
    era alcanzable). Toda columna categórica, geográfica o
    booleana utilizable con 2–20 valores —el mismo límite que
    el filtro de categoría— viaja en el perfil con sus valores
    para que la ventana ofrezca columna y valor; la principal
    primero, para que el defecto de hoy no se mueva. El cubo
    vacío se nombra «sin <columna>», como en el desglose. Es
    dato de la salida de hoy, no configuración: no se guarda
    en la definición.
    """
    orden = {nombre: indice for indice, nombre in enumerate(dimensiones)}
    comparables: list[dict[str, Any]] = []
    for perfil in perfiles:
        if perfil["rol"] not in ("categorica", "geografica", "booleana"):
            continue
        if perfil.get("es_parte_fecha"):
            continue
        if not perfil.get("utilizable", perfil["sana"]):
            continue
        nombre = perfil["nombre"]
        valores_col = cache.get("valores", {}).get(nombre) or []
        valores = sorted({
            str(v) for v in valores_col if not es_vacio(v)
        })
        if any(es_vacio(v) for v in valores_col):
            valores.append(f"sin {_nombre_llano(nombre)}")
        if not 2 <= len(valores) <= 20:
            continue
        comparables.append({
            "columna": nombre,
            "titulo": _nombre_llano(nombre).capitalize(),
            "valores": valores,
        })
    comparables.sort(
        key=lambda c: (orden.get(c["columna"], len(orden)),))
    return comparables


def perfilar_salida(salida: dict[str, Any]) -> dict[str, Any]:
    """Perfila una salida final: forma de columnas, no valores sueltos.

    Args:
        salida: dict con id, nombre, columnas [{nombre, tipo}], filas
            guardadas, num_filas exacto, completo, estado_datos.

    Returns:
        Perfil con rol y cardinalidad por columna, rango y
        granularidad del tiempo, medida principal, dimensión que más
        explica, segunda dimensión, salud mínima y volumen. Una
        columna temporal rota se declara en ``temporal_rota``: no se
        propone sobre ella, pero tampoco se cuenta como inexistente.
    """
    columnas = salida.get("columnas") or []
    filas = salida.get("filas") or []
    total = int(salida.get("num_filas") or len(filas))
    perfiles: list[dict[str, Any]] = []
    # Parseado una sola vez por columna (D9): calcular las piezas
    # reutiliza fechas, números y booleanos desde la caché del perfil.
    cache: dict[str, Any] = {"valores": {}, "fechas": {}, "numeros": {}, "booleanos": {}}
    for columna in columnas:
        nombre = str(columna["nombre"])
        tipo = str(columna["tipo"])
        norm = _normalizar(nombre)
        valores = [fila.get(nombre) for fila in filas]
        cache["valores"][nombre] = valores
        presentes = [v for v in valores if not es_vacio(v)]
        vacios = len(valores) - len(presentes)
        distintos = len(
            {v if isinstance(v, str | int | float | bool) else repr(v) for v in presentes}
        )
        imposibles = 0
        if tipo in ("fecha", "fecha_hora", "hora"):
            # Fechas parseadas una sola vez y reutilizadas abajo:
            # antes se parseaban para imposibles y otra vez para
            # el rango, 200k parseos con 100k filas (F2-17).
            memo_fecha: dict[Any, Any] = {}
            fechas_col: list[Any] = []
            for v in valores:
                clave_memo = v if isinstance(v, str | int | float | bool | date) else repr(v)
                if clave_memo not in memo_fecha:
                    memo_fecha[clave_memo] = _fecha(v, tipo)
                fechas_col.append(memo_fecha[clave_memo])
            cache["fechas"][nombre] = fechas_col
            imposibles = sum(
                1 for v, f in zip(valores, fechas_col, strict=True)
                if not es_vacio(v) and f is None
            )
        elif tipo != "texto":
            # Por valores distintos ponderados, no por fila.
            conteo: Counter = Counter()
            for v in presentes:
                conteo[v if isinstance(v, str | int | float | bool) else repr(v)] += 1
            ejemplo_por_clave = {}
            for v in presentes:
                ejemplo_por_clave.setdefault(
                    v if isinstance(v, str | int | float | bool) else repr(v), v)
            for clave_conteo, cuantos in conteo.items():
                v = ejemplo_por_clave[clave_conteo]
                rapido = _imposible_rapido(v, tipo)
                if rapido is None:
                    rapido = not encaja(v, tipo)
                imposibles += cuantos if rapido else 0
        rol = _rol_columna(norm, tipo, distintos, len(presentes), presentes,
                           total=len(valores))
        if tipo == "texto" and presentes:
            # El nombre promete y el tipo no: «fecha» con
            # «no-es-fecha0» e «importe» con «tampoco0» no son texto
            # sano ni un identificador que contar; son la columna
            # temporal y la medida rotas, y la alerta lo dice en
            # rojo en vez de dar verde (QA final F2, defecto 3).
            partes_nombre = set(norm.split("_"))
            if partes_nombre & set(_TEMPORAL_NOMBRES):
                buenas = sum(1 for v in presentes if _fecha(v, "fecha_hora"))
                rol = "temporal"
                imposibles = len(presentes) - buenas
            elif _contiene(norm, _DINERO_FUERTE) or _contiene(norm, _VOLUMEN_FUERTE):
                # Nombre fuerte de medida («importe», «cantidad»):
                # si los valores no son números, está rota. Nombre
                # débil («venta» = tienda/web, «clientes» = nombres)
                # puede ser dimensión y no se fuerza a medida.
                buenas = sum(1 for v in presentes if _numero(v, "numero") is not None)
                rol = "numerica"
                imposibles = len(presentes) - buenas
        # Utilizable != sana (D10 re-QA 0.11.102): utilizable es
        # «se puede calcular sobre las filas que llegaron» y decide
        # medida/temporal/propuestas; sana es salud completa y cae
        # si la columna trae filas descartadas atribuidas, aunque
        # las que llegaron estén limpias (fecha/importe con 26/80
        # descartadas figuraban sanas).
        utilizable = bool(presentes) and (
            rol == "texto"
            or (
                vacios * 2 < len(valores)
                if rol in ("categorica", "geografica")
                else vacios * 2 <= len(valores)
            )
        ) and imposibles == 0
        descartadas_columna = int(
            (salida.get("columnas_con_descartes") or {}).get(nombre) or 0)
        perfil: dict[str, Any] = {
            "nombre": nombre,
            "tipo": tipo,
            "rol": rol,
            "cardinalidad": distintos,
            "vacios": vacios,
            "pct_vacios": round(100 * vacios / len(valores), 1) if valores else 0.0,
            "imposibles": imposibles,
            # Salud mínima: no se propone sobre columnas rotas.
            # Una dimensión exactamente mitad vacía ya no es sana
            # (última vuelta F2, F2-11): no manda como desglose.
            # La medida al 50 % sí se propone con su alerta de
            # huecos: sin ella no habría «Sin datos» que declarar
            # cuando el último periodo viene vacío.
            # Texto libre opcional vacío no es columna rota: va a
            # detalle y no manda ninguna pieza (F2-8/F2-12).
            "utilizable": utilizable,
            "sana": utilizable and not descartadas_columna,
            "descartadas": descartadas_columna,
            "extremos": {"cuantos": 0, "ejemplos": [], "imposibles": 0,
                         "valores": [], "valores_imposibles": []},
            # Dinero/volumen solo si es medida numérica: id_venta
            # es un identificador que se cuenta, no dinero que se
            # suma, aunque el nombre contenga «venta» (F2-10).
            "es_dinero": rol == "numerica" and _contiene(norm, _DINERO),
            "es_volumen": rol == "numerica" and _contiene(norm, _VOLUMEN),
            # Medida que se puede sumar (D3): un porcentaje se
            # promedia, no se suma; id y año ya no son numéricas.
            # Medida de verdad solo si además es sana: la rota
            # (80 % huecos) no se marca medida ni se suma
            # (re-QA entera F2-16).
            "es_medida": utilizable and rol == "numerica"
            and _agregacion_columna(norm, tipo, rol) == "suma",
            "agregacion": _agregacion_columna(norm, tipo, rol),
            "es_parte_fecha": _es_parte_fecha(norm),
            "coordenada": None,
            "direccion": _direccion_booleana(norm) if rol == "booleana" else None,
            "nombre_llano": _nombre_llano(nombre),
            "escala_porcentaje": 1,
        }
        if rol == "temporal":
            fechas = cache["fechas"].get(nombre) or [_fecha(v, tipo) for v in valores]
            cache["fechas"][nombre] = fechas
            buenas = [f for f in fechas if f]
            if buenas:
                desde, hasta = min(buenas), max(buenas)
                perfil["desde"] = desde.isoformat()
                perfil["hasta"] = hasta.isoformat()
                # Cubeta no más fina que el ritmo de los datos:
                # fechas mensuales en 5 meses van por meses, no
                # por semanas con huecos inventados entre medias.
                granularidad = _granularidad(desde, hasta, tipo)
                distintas = sorted(set(buenas))
                ritmo = None
                # También con solo 2 fechas (QA 0.11.66, F2-3): dos
                # fotos mensuales a 31 días no son grano diario con
                # 30 huecos y 2 puntos; el intervalo manda.
                if len(distintas) >= 2 and tipo != "hora":
                    intervalos = sorted(
                        (b - a).total_seconds() / 86400
                        for a, b in zip(distintas, distintas[1:], strict=False)
                    )
                    mediana = intervalos[len(intervalos) // 2]
                    ritmo = (
                        "mes"
                        if mediana >= 25
                        else "semana"
                        if mediana >= 6
                        else "dia"
                        if mediana >= 1
                        else "hora"
                    )
                    orden = ["hora", "dia", "semana", "mes", "ano"]
                    if orden.index(ritmo) > orden.index(granularidad):
                        granularidad = ritmo
                    # Datos por horas (QA entera 0.11.101, F2-5/14):
                    # 10 días a 3 filas por hora no son 10 puntos
                    # diarios; la canónica dice día por horas y el
                    # ritmo horario manda si las cubetas caben
                    # (≤31 días). Más rango: por día, y el patrón
                    # horario vive en el mapa de calor propuesto.
                    if ritmo == "hora" and (hasta - desde).days <= 31:
                        granularidad = "hora"
                perfil["granularidad"] = granularidad
                granularidad_comparacion = _granularidad_comparacion(desde, hasta, tipo)
                if ritmo is not None:
                    orden = ["hora", "dia", "semana", "mes", "ano"]
                    # La comparación tampoco es más fina que el ritmo:
                    # fotos mensuales se comparan mes a mes, no semana
                    # a semana contra una semana vacía inventada.
                    if orden.index(ritmo) > orden.index(granularidad_comparacion):
                        granularidad_comparacion = ritmo
                # Foto periódica cerrada (QA 0.11.66, F2-7/F2-13):
                # una sola fecha distinta por periodo al ritmo de
                # los datos (el 15 de cada mes) es la foto del mes:
                # se compara a ese ritmo —también con 60 meses, no
                # por año— y no es un periodo incompleto que tape
                # una caída real.
                foto_periodica = False
                if ritmo in ("mes", "ano"):
                    fechas_ritmo: dict[str, set] = {}
                    for momento in buenas:
                        clave_r = _clave_periodo(momento, ritmo)[0]
                        fechas_ritmo.setdefault(clave_r, set()).add(momento.date())
                    # Mismo día del mes (o del año): un último periodo
                    # que empieza el día 1 tras fotos del 28 es un
                    # periodo parcial de verdad, no la foto.
                    dias = {
                        (f.month, f.day) if ritmo == "ano" else f.day
                        for fechas in fechas_ritmo.values()
                        for f in fechas
                    }
                    foto_periodica = bool(
                        len(fechas_ritmo) >= 2
                        and len(dias) == 1
                        and all(len(fechas) <= 1 for fechas in fechas_ritmo.values())
                    )
                    if foto_periodica:
                        granularidad_comparacion = ritmo
                # Con ritmo horario y rango corto se compara día
                # contra día (equivalente si el día va incompleto),
                # no semana contra una semana recortada por el
                # inicio de los datos.
                if ritmo == "hora" and (hasta - desde).days <= 31:
                    granularidad_comparacion = "dia"
                perfil["granularidad_comparacion"] = granularidad_comparacion
                perfil["foto_periodica"] = foto_periodica
                # Cubetas de la tendencia (semana por días, día por
                # horas): la tendencia existe si hay dos puntos,
                # aunque la comparación sea de un solo periodo.
                perfil["puntos_tendencia"] = len(
                    {_clave_periodo(f, perfil["granularidad"])[0] for f in buenas}
                )
        if rol == "numerica" or perfil["agregacion"] == "anio":
            numeros = [_numero(v, tipo) for v in valores]
            cache["numeros"][nombre] = numeros
            buenos = [n for n in numeros if n is not None]
            perfil["negativos"] = sum(1 for n in buenos if n < 0)
            if buenos:
                perfil["minimo"] = min(buenos)
                perfil["maximo"] = max(buenos)
                if (
                    perfil["agregacion"] == "porcentaje"
                    and tipo != "porcentaje"
                    and min(buenos) >= 0
                    and max(buenos) <= 1
                ):
                    # pct_descuento 0,15 es el 15 %: fracción, no
                    # 0,15 %. En tipo porcentaje ya van los puntos.
                    perfil["escala_porcentaje"] = 100
                # Coordenada candidata (parcial QA grupo 6): nombre
                # latitud/longitud y valores dentro del rango real;
                # solo manda si el par completo existe (abajo), para
                # no robar una «longitud» de pieza sin su latitud.
                partes_coord = set(norm.split("_"))
                if partes_coord & {"latitud", "lat"} and -90 <= min(buenos) and max(buenos) <= 90:
                    perfil["coordenada"] = "latitud"
                elif partes_coord & {"longitud", "lon", "lng", "long"} and -180 <= min(buenos) and max(buenos) <= 180:
                    perfil["coordenada"] = "longitud"
                if perfil["es_medida"]:
                    perfil["suma"] = sum(buenos)
                perfil["extremos"] = _extremos_columna(norm, tipo, buenos)
        if rol == "booleana":
            booleanos = [_booleano(v) for v in valores]
            cache["booleanos"][nombre] = booleanos
            buenos_b = [b for b in booleanos if b is not None]
            if buenos_b:
                perfil["pct_si"] = round(100 * sum(buenos_b) / len(buenos_b), 1)
        perfiles.append(perfil)
    # Par latitud/longitud sano: es geografía, no medida que se
    # suma ni dispersión contra importe (parcial QA grupo 6).
    _coords = {p["coordenada"] for p in perfiles if p.get("coordenada") and p.get("utilizable", p["sana"])}
    if {"latitud", "longitud"} <= _coords:
        for _p in perfiles:
            if _p.get("coordenada"):
                _p["es_medida"] = False
                _p["es_dinero"] = False
                _p["es_volumen"] = False
                _p["agregacion"] = "media"  # una coordenada no se suma
                _p["coordenada_par"] = True
                _p.pop("suma", None)
    # Filas duplicadas exactas (salud F2-16): cuentan en todas las
    # cifras; se cuentan aquí una vez, O(n), para avisar sin
    # excluir ninguna.
    nombres_columnas = [str(c["nombre"]) for c in columnas]
    columnas_valores = [cache["valores"].get(n) or [None] * len(filas)
                        for n in nombres_columnas]
    try:
        claves_fila = Counter(zip(*columnas_valores, strict=True)) if filas else Counter()
    except TypeError:
        claves_fila = Counter(
            tuple(repr(v) if isinstance(v, list | dict) else v for v in fila_t)
            for fila_t in zip(*columnas_valores, strict=True)
        )
    duplicadas = sum(cuantas - 1 for cuantas in claves_fila.values() if cuantas > 1)
    medida = _medida_principal(perfiles)
    dimensiones = _dimensiones_que_explican(perfiles, filas, medida, cache)
    temporal = next((p for p in perfiles if p["rol"] == "temporal" and p.get("utilizable", p["sana"])), None)
    # Temporal presente pero enferma (D6): se declara rota con su
    # motivo; sin filtro ni tendencia, pero nunca «sin columna».
    temporal_rota = None
    if temporal is None:
        rota = next((p for p in perfiles if p["rol"] == "temporal"), None)
        if rota is not None:
            temporal_rota = {
                "nombre": rota["nombre"],
                "pct_vacios": rota["pct_vacios"],
                "imposibles": rota["imposibles"],
            }
    periodos: list[dict[str, str]] = []
    if temporal:
        vistos: dict[str, str] = {}
        for momento in set(cache["fechas"].get(temporal["nombre"]) or []):
            if momento is None:
                continue
            clave, etiqueta_p, _ = _clave_periodo(
                momento, temporal.get("granularidad_comparacion") or "mes"
            )
            vistos.setdefault(clave, etiqueta_p)
        periodos = [{"valor": clave, "etiqueta": vistos[clave]} for clave in sorted(vistos)]
    # Sin medida sumable manda la media de dinero (precio medio)
    # antes que un porcentaje: el indicador principal sigue
    # siendo la cifra de negocio y el % entra de tercero (D4).
    candidatas_media = [
        p for p in perfiles
        if p["rol"] == "numerica" and p["agregacion"] in ("media", "porcentaje")
        and p.get("utilizable", p["sana"]) and not p.get("coordenada_par")
    ]
    medida_media = next(
        (p["nombre"] for p in candidatas_media if p.get("es_dinero")),
        candidatas_media[0]["nombre"] if candidatas_media else None,
    )
    perfil_salida = {
        "salida_id": salida.get("id"),
        "nombre": salida.get("nombre") or "Salida",
        "columnas": perfiles,
        "num_filas": total,
        "filas_entrada": int(salida.get("filas_entrada") or total),
        "descartadas": int(salida.get("descartadas") or 0),
        "filas_guardadas": len(filas),
        "completo": bool(salida.get("completo", True)),
        # Muestra cargada por límite G3 (salida entera guardada,
        # solo viaja la muestra): panel completo con cifras de
        # muestra declaradas, no el armazón reducido de la muestra
        # guardada del almacén.
        "muestra_limite": bool(salida.get("_muestra_cargada")),
        "estado_datos": salida.get("estado_datos") or {},
        "fuentes_alimentadoras": [
            {clave: valor for clave, valor in f.items() if clave != "id"}
            for f in salida.get("fuentes_alimentadoras") or []
            if isinstance(f, dict)
        ],
        # F4 G2: retención de cargas vigente, para declararla en el
        # panel de fuentes (0 = se conservan todas).
        "retencion_cargas": int(salida.get("retencion_cargas") or 0),
        "temporal": temporal["nombre"] if temporal else None,
        "temporal_rota": temporal_rota,
        "periodos": periodos,
        "rango_tiempo": (
            {
                "desde": temporal.get("desde"),
                "hasta": temporal.get("hasta"),
                "granularidad": temporal.get("granularidad"),
                "granularidad_comparacion": temporal.get("granularidad_comparacion"),
                "puntos_tendencia": temporal.get("puntos_tendencia") or 0,
                "foto_periodica": bool(temporal.get("foto_periodica")),
                "tipo_temporal": temporal.get("tipo"),
            }
            if temporal
            else None
        ),
        "medida_principal": medida,
        "medida_media": medida_media,
        "dimension_explica": dimensiones[0] if dimensiones else None,
        "segunda_dimension": dimensiones[1] if len(dimensiones) > 1 else None,
        "dimensiones": dimensiones,
        "categorias_comparables": _categorias_comparables(
            perfiles, dimensiones, cache),
        "volumen": "pocas" if total <= 50 else "muchas",
        "duplicadas": duplicadas,
    }
    _guardar_cache(perfil_salida, cache)
    return perfil_salida


def _texto_temporal_rota(perfil: dict) -> str | None:
    """«columna temporal «fecha» rota (60 % vacía)» o None si no hay."""
    rota = perfil.get("temporal_rota")
    if not rota:
        return None
    motivos = []
    if rota.get("pct_vacios"):
        motivos.append(f"{rota['pct_vacios']:.0f} % vacía")
    if rota.get("imposibles"):
        motivos.append(f"{rota['imposibles']} valores imposibles")
    detalle = f" ({', '.join(motivos)})" if motivos else ""
    return f"columna temporal «{rota['nombre']}» rota{detalle}"


def _rol_columna(norm: str, tipo: str, distintos: int, presentes: int,
                 valores: list[Any], total: int = 0) -> str:
    if tipo in ("fecha", "fecha_hora", "hora"):
        return "temporal"
    if tipo == "si_no":
        return "booleana"
    if tipo in ("email", "url"):
        return "identificador"
    es_id = _es_nombre_id(norm)
    if tipo in ("entero", "numero", "porcentaje", "duracion"):
        # Un identificador no es una medida aunque se repita (D3):
        # cliente_id 1-5 repetido se cuenta distinto, no se suma
        # («Total de cliente_id» 90 no dice nada).
        if es_id:
            return "identificador"
        # Año, mes o trimestre son dimensión temporal, no medida:
        # sumar años no dice nada (D3).
        if _es_parte_fecha(norm):
            return "categorica"
        return "numerica"
    # texto: con nombre de código es identificador aunque se repita.
    if es_id:
        return "identificador"
    # Conteos ponderados por valor distinto: regex y largos no se
    # calculan por fila con 100k filas (QA entera F2-17).
    conteo_textos: Counter = Counter(
        str(v) for v in valores if isinstance(v, str))
    n_textos = sum(conteo_textos.values())
    textos_id = conteo_textos
    if (
        textos_id
        and presentes
        and norm
        in (
            "cliente",
            "socio",
            "empleado",
            "proveedor",
            "paciente",
            "alumno",
        )
    ):
        # «cliente» con códigos C00–C29 es un identificador que se
        # cuenta distinto, no una dimensión de reparto; «cliente»
        # con nombres que se repiten sí es dimensión.
        codigos_persona = sum(
            c for v, c in textos_id.items()
            if re.fullmatch(r"[A-Za-z]{1,3}[-_]?\d+", v.strip())
        )
        if codigos_persona >= n_textos * 0.8:
            return "identificador"
    es_dimension_nombrada = bool(set(norm.split("_")) & set(_DIMENSION_NOMBRES))
    if textos_id and presentes and not es_dimension_nombrada:
        codigos = sum(c for v, c in textos_id.items()
                      if re.fullmatch(r"[A-Za-z]{2,}[-_]?\d+", v.strip()))
        con_separador = sum(c for v, c in textos_id.items()
                            if re.fullmatch(r"[A-Za-z]{2,}[-_]\d+", v.strip()))
        # «TEC-100», «PED-42»: códigos, se cuentan distintos. Pero un
        # texto corto que se repite (30 valores en 60 filas, «cat0»…)
        # es una dimensión de alta cardinalidad —top 10 con «otros»
        # manda la definición para más de 20—, no un identificador:
        # solo es código si casi no se repite o lleva separador.
        # Y si el nombre promete dimensión («categoria» Cat01…Cat25
        # sin repetir), manda el nombre: es el desglose top 10.
        if codigos >= n_textos * 0.8 and (
            distintos > presentes * 0.6 or con_separador >= n_textos * 0.8
        ):
            return "identificador"
    if n_textos and presentes and set(norm.split("_")) & set(_TEXTO_LIBRE_NOMBRES):
        # «notas» casi vacía (89 % huecos, QA entera F2-12) es
        # texto de detalle aunque el único valor sea corto: no
        # reparte nada y no es una categórica no sana.
        if total and presentes * 2 < total:
            return "texto"
        largo = sum(len(v) * c for v, c in conteo_textos.items()) / n_textos
        palabras = sum(len(v.split()) * c for v, c in conteo_textos.items()) / n_textos
        # Nota corta que se repite mucho («ok», «pendiente») sí
        # puede repartir; nota única o frase va a detalle.
        if not (distintos <= presentes * 0.34 and largo <= 25 and palabras <= 3):
            return "texto"
    if _contiene(norm, _GEO) and 2 <= distintos <= 200:
        return "geografica"
    largo_medio = (sum(len(v) * c for v, c in conteo_textos.items()) / n_textos
                   if n_textos else 0)
    if (
        2 <= distintos <= 20
        and presentes
        # Categoría larga que se repite (re-QA final4, D3): el
        # nombre entero no la convierte en nota libre; si cada
        # valor vuelve en varias filas es dimensión de reparto
        # aunque pase de 40 caracteres. La nota libre no se repite.
        and (largo_medio <= 40 or distintos <= presentes * 0.5 or es_dimension_nombrada)
        and (distintos <= presentes * 0.5 or distintos <= 6 or es_dimension_nombrada)
        and not (distintos == presentes and largo_medio > 25)
    ):
        return "categorica"
    palabras_medias = (sum(len(v.split()) * c for v, c in conteo_textos.items())
                       / n_textos if n_textos else 0)
    if (
        distintos > 20
        and presentes
        # Ídem en alta cardinalidad: 25 productos con nombre de
        # 70 caracteres repetidos son top 10, no texto sin
        # desglose ni propuesta (re-QA final4, D3).
        and (largo_medio <= 40 or distintos <= presentes * 0.6 or es_dimension_nombrada)
        and (
            distintos <= presentes * 0.6
            or es_dimension_nombrada
            # Valor corto tipo palabra, aunque no se repita: etiqueta
            # de reparto, no nota libre (la nota es frase larga).
            or (largo_medio <= 25 and palabras_medias <= 3)
        )
    ):
        # Más de 20 valores (producto con 25 en 50 filas, o
        # categoria con 25 en 25): dimensión de alta cardinalidad,
        # top 10 con «otros» o tabla; no un identificador que
        # contar ni texto libre sin desglose.
        return "categorica"
    if distintos == 1:
        # Un solo valor no convierte una nota libre en categoría
        # útil (última vuelta F2, F2-10): la frase larga repetida
        # es texto de detalle; el valor corto («activo», «España»)
        # sí es categoría, aunque no reparta nada.
        if largo_medio > 40 or palabras_medias > 4:
            return "texto"
        return "categorica"
    return "texto"


def _medida_principal(perfiles: list[dict[str, Any]]) -> str | None:
    # Solo medidas sumables (D3): porcentaje, id y año nunca mandan
    # como «Total de …»; el porcentaje entra como media.
    candidatas = [p for p in perfiles if p.get("es_medida") and p.get("utilizable", p["sana"])]
    if not candidatas:
        return None

    def clave(p: dict[str, Any]) -> tuple:
        return (
            0 if p["es_dinero"] else 1 if p["es_volumen"] else 2,
            p["pct_vacios"],
        )

    return min(candidatas, key=clave)["nombre"]


def _dimensiones_que_explican(
    perfiles: list[dict[str, Any]],
    filas: list[dict],
    medida: str | None,
    cache: dict | None = None,
) -> list[str]:
    """Dimensiones ordenadas por cuánto explican la medida.

    La que más explica es la que más varianza de la medida separa
    entre sus categorías (eta² ajustado por nº de categorías, para
    que una ciudad con 30 valores no gane por trocear). Antes
    mandaba la desigualdad del reparto y un canal de 3 valores
    parecidos ganaba a categoria/ciudad (QA entera 0.11.101,
    F2-6/15): repartir parecido no explica nada. Sin medida o sin
    varianza se vuelve al reparto desigual de filas/medida.
    """
    tipo_medida = next((p["tipo"] for p in perfiles if p["nombre"] == medida), "numero")
    pesos = (cache or {}).get("numeros", {}).get(medida) if medida else None
    hay_dimension = any(p["rol"] in ("categorica", "geografica") and p.get("utilizable", p["sana"]) for p in perfiles)
    puntuadas: list[tuple[float, int, str]] = []
    for perfil in perfiles:
        if perfil["rol"] not in ("categorica", "geografica", "booleana"):
            continue
        if perfil.get("es_parte_fecha"):
            continue
        if perfil["rol"] == "booleana" and hay_dimension:
            continue
        if not perfil.get("utilizable", perfil["sana"]) or not 2 <= perfil["cardinalidad"] <= 200:
            continue
        reparto: Counter = Counter()
        grupos: dict[str, list[float]] = {}
        valores_dim = (cache or {}).get("valores", {}).get(perfil["nombre"])
        for indice, fila in enumerate(filas):
            valor = valores_dim[indice] if valores_dim is not None else fila.get(perfil["nombre"])
            if es_vacio(valor):
                continue
            if pesos is not None:
                peso = pesos[indice]
            else:
                peso = _numero(fila.get(medida), tipo_medida) if medida else None
            # Con medida, el hueco no suma: ni 1 ni cero disfrazado
            # de fila; sin medida, cada fila cuenta 1.
            reparto[str(valor)] += abs(peso) if peso is not None else (0.0 if medida else 1.0)
            if medida and peso is not None:
                grupo = grupos.setdefault(str(valor), [0, 0.0, 0.0])
                grupo[0] += 1
                grupo[1] += peso
                grupo[2] += peso * peso
        if len(reparto) < 2 or sum(reparto.values()) <= 0:
            continue
        cuotas = [v / sum(reparto.values()) for v in reparto.values()]
        # Desigualdad: 1 - entropía normalizada (respaldo sin
        # varianza que explicar).
        entropia = -sum(c * math.log(c) for c in cuotas if c > 0)
        desigualdad = 1 - entropia / math.log(len(cuotas)) if len(cuotas) > 1 else 0.0
        # Eta² ajustado: parte de la varianza de la medida que
        # separa esta dimensión. Ajuste tipo R² ajustado: trocear
        # en muchas categorías no regala explicación.
        explicada = None
        if medida and len(grupos) >= 2:
            n = sum(g[0] for g in grupos.values())
            if n > len(grupos) + 1:
                media_total = sum(g[1] for g in grupos.values()) / n
                entre = sum(g[0] * (g[1] / g[0] - media_total) ** 2 for g in grupos.values())
                total_ss = sum(g[2] for g in grupos.values()) - n * media_total ** 2
                if total_ss > 0:
                    eta2 = entre / total_ss
                    explicada = 1 - (1 - eta2) * (n - 1) / (n - len(grupos))
        # Más de 20 categorías se lee peor como desglose principal:
        # queda para la propuesta top 10 con «otros».
        penalizacion = 0.1 if len(cuotas) > 20 else 0.0
        puntos = (explicada if explicada is not None else desigualdad)
        puntuadas.append((-(puntos - penalizacion), len(cuotas), perfil["nombre"]))
    return [nombre for _, _, nombre in sorted(puntuadas)]


# ---------------------------------------------------------------------------
# Cálculo de piezas desde la receta (la cifra nace al cargar)
# ---------------------------------------------------------------------------


def _filas_periodo(
    salida: dict, perfil: dict, seleccion: Any
) -> tuple[list[dict], list[dict], str | None, list[int], list[int]]:
    """Filas del periodo elegido y del anterior, según el filtro.

    El tercer valor declara por qué no hay comparación cuando no la
    hay (sin temporal, temporal rota, todo el periodo o un solo
    periodo): la comparación honesta no inventa un anterior. Los
    índices alinean con la caché de valores parseados del perfil
    (D9): ninguna pieza reparsea las 20.000 fechas.
    """
    filas = salida.get("filas") or []
    todos = list(range(len(filas)))
    temporal = perfil.get("temporal")
    if not temporal:
        rota = _texto_temporal_rota(perfil)
        if rota:
            return (
                filas,
                [],
                f"{rota}: sin filtro de periodo ni comparación fiable",
                todos,
                [],
            )
        return (
            filas,
            [],
            "sin columna temporal: no hay periodo anterior con el que comparar",
            todos,
            [],
        )
    if not seleccion or seleccion == "todo":
        return filas, [], "todo el periodo elegido: sin comparación con un anterior", todos, []
    cache = _cache_de(perfil)
    clave_cache = ("periodo", seleccion)
    if clave_cache in cache:
        return cache[clave_cache]
    tipo = next(p["tipo"] for p in perfil["columnas"] if p["nombre"] == temporal)
    granularidad = (perfil.get("rango_tiempo") or {}).get("granularidad_comparacion") or "mes"
    fechas = cache.get("fechas", {}).get(temporal)
    periodos: dict[str, list[int]] = {}
    inicios: dict[str, datetime] = {}
    for indice, fila in enumerate(filas):
        momento = fechas[indice] if fechas is not None else _fecha(fila.get(temporal), tipo)
        if momento is None:
            continue
        clave, _, inicio_p = _clave_periodo(momento, granularidad)
        periodos.setdefault(clave, []).append(indice)
        inicios.setdefault(clave, inicio_p)
    claves = sorted(periodos)

    # Extremos reales de los datos: un periodo recortado por el
    # inicio o por el final no se compara contra uno completo.
    momentos = [
        fechas[i] if fechas is not None else _fecha(filas[i].get(temporal), tipo)
        for i in range(len(filas))
    ]
    buenos_momentos = [m for m in momentos if m is not None]
    desde_datos = min(buenos_momentos) if buenos_momentos else None
    hasta_datos = max(buenos_momentos) if buenos_momentos else None
    foto = bool((perfil.get("rango_tiempo") or {}).get("foto_periodica"))

    def anterior_de_calendario(clave: str) -> tuple[list[int], str | None]:
        """El anterior es el de calendario, no el último con filas.

        Julio contra mayo llamándolo «periodo anterior» y saltándose
        junio vacío engaña (QA 0.11.66, F2-13): si junio no tiene
        filas se dice con su nombre y no se inventa comparación.

        Periodo incompleto equivalente (QA entera 0.11.101,
        F2-1/3/4/8): si el periodo que se mira aún no ha terminado
        en los datos, el anterior se recorta al mismo tramo
        transcurrido (1-16 dic contra 1-16 nov; lunes contra lunes),
        nunca contra el periodo completo: ese recorte no es una
        caída del 73 %. Si el anterior está recortado por el inicio
        de los datos, no hay tramo equivalente y se declara sin
        comparación fiable en vez de inventarla.
        """
        inicio = inicios[clave]
        inicio_anterior = _periodo_anterior(inicio, granularidad)
        clave_anterior, etiqueta_anterior, _ = _clave_periodo(inicio_anterior, granularidad)
        if clave_anterior not in periodos:
            if claves and clave_anterior < claves[0]:
                return [], "es el primer periodo de los datos: sin anterior con el que comparar"
            return [], (
                f"el periodo anterior ({etiqueta_anterior}) no tiene filas: "
                "sin comparación, no se salta al anterior con datos"
            )
        if foto or hasta_datos is None or desde_datos is None:
            return periodos[clave_anterior], None
        es_ultimo = clave == claves[-1]
        fin = _siguiente_periodo(inicio, granularidad)
        incompleto = es_ultimo and hasta_datos < fin and not (
            granularidad != "dia"
            and hasta_datos.date() >= (fin - timedelta(days=1)).date()
        ) and not (granularidad == "dia" and tipo == "fecha") and not (
            # Día con horas y su última hora presente (00-23):
            # el día está cubierto aunque el último dato sea de
            # las 23:15 y no de las 23:59 (D1 re-QA 0.11.106).
            granularidad == "dia" and hasta_datos.hour == 23
            and hasta_datos.date() == inicio.date()
        )
        if incompleto:
            if desde_datos > inicio_anterior:
                return [], (
                    "el periodo anterior está recortado por el inicio "
                    "de los datos: sin comparación equivalente fiable"
                )
            if hasta_datos.time() != datetime.min.time():
                corte = inicio_anterior + (hasta_datos - inicio)
                equivalentes = [
                    i for i in periodos[clave_anterior]
                    if momentos[i] is not None and momentos[i] <= corte
                ]
            else:
                dias = (hasta_datos.date() - inicio.date()).days + 1
                corte = inicio_anterior + timedelta(days=dias)
                equivalentes = [
                    i for i in periodos[clave_anterior]
                    if momentos[i] is not None and momentos[i] < corte
                ]
            if not equivalentes:
                return [], (
                    f"el tramo equivalente del periodo anterior "
                    f"({etiqueta_anterior}) no tiene filas: sin "
                    "comparación, no se compara contra el periodo "
                    "completo"
                )
            return equivalentes, None
        if clave_anterior == claves[0] and desde_datos > inicio_anterior:
            # El anterior es el primer periodo y empieza a medias:
            # compararlo entero contra el actual completo inventa
            # una subida (espejo de la falsa caída).
            if granularidad == "dia" and desde_datos.date() == inicio_anterior.date():
                return periodos[clave_anterior], None
            return [], (
                "el periodo anterior está recortado por el inicio "
                "de los datos: sin comparación equivalente fiable"
            )
        return periodos[clave_anterior], None

    def resultado(indices: list[int], anteriores: list[int], motivo: str | None):
        valor = (
            [filas[i] for i in indices],
            [filas[i] for i in anteriores],
            motivo,
            indices,
            anteriores,
        )
        cache[clave_cache] = valor
        return valor

    if seleccion == "ultimo" and claves:
        if len(claves) > 1:
            anteriores, motivo = anterior_de_calendario(claves[-1])
            return resultado(periodos[claves[-1]], anteriores, motivo)
        # En llano según el grano (D21′ re-QA 0.11.104): un día
        # por horas no es «un periodo», es un día sin día anterior.
        nombres_grano = {
            "dia": ("un día", "día anterior"),
            "semana": ("una semana", "semana anterior"),
            "mes": ("un mes", "mes anterior"),
            "ano": ("un año", "año anterior"),
            "hora": ("una hora", "hora anterior"),
        }
        grano = (perfil.get("rango_tiempo") or {}).get(
            "granularidad_comparacion") or "mes"
        unico, anterior_llano = nombres_grano.get(
            grano, ("un periodo", "periodo anterior"))
        return resultado(
            periodos[claves[-1]],
            [],
            f"solo hay {unico} de datos: aún no hay {anterior_llano} "
            "con el que comparar",
        )
    if seleccion in periodos:
        anteriores, motivo = anterior_de_calendario(seleccion)
        return resultado(periodos[seleccion], anteriores, motivo)
    # Selección guardada que ya no existe en los datos (caducada):
    # se enseña todo, pero declarado; caer en silencio a «todo»
    # fingiría que ese era el periodo elegido.
    return (
        filas,
        [],
        f"el periodo elegido («{seleccion}») ya no existe en los datos: "
        "se enseña todo el periodo, sin comparación",
        todos,
        [],
    )


_MESES_CORTOS = (
    "ene",
    "feb",
    "mar",
    "abr",
    "may",
    "jun",
    "jul",
    "ago",
    "sep",
    "oct",
    "nov",
    "dic",
)


def etiqueta_periodo_caducado(valor: Any) -> str:
    """Etiqueta llana de un periodo guardado que ya no existe."""
    texto = str(valor)
    partes = texto.split("-")
    if len(partes) == 2 and partes[0].isdigit() and partes[1].isdigit():
        mes = int(partes[1])
        if 1 <= mes <= 12:
            return f"{_MESES_CORTOS[mes - 1]} {partes[0]} (caducado)"
    return f"{texto} (caducado)"


def refrescar_filtro_periodo(filtro: dict, perfil: dict) -> dict:
    """Opciones del filtro de periodo contra los datos de hoy.

    La selección guardada se conserva siempre (es la elección de la
    persona y su receta no se pierde): si el periodo ya no existe en
    los datos, su opción se marca «(caducado)» en el propio select y
    el aviso declara que se enseña todo, sin comparación. Las
    opciones vivas se regeneran desde el perfil, así un periodo
    nuevo aparece y uno desaparecido no finge seguir ahí.
    """
    datos = filtro.get("datos")
    if not isinstance(datos, dict) or datos.get("tipo_filtro") != "periodo":
        return filtro
    if not perfil.get("temporal"):
        return filtro
    seleccion = datos.get("seleccion")
    periodos = perfil.get("periodos") or []
    opciones = [
        {"valor": "ultimo", "etiqueta": "Último (frente al anterior)"},
        {"valor": "todo", "etiqueta": "Todo (sin comparación)"},
        *[{"valor": p["valor"], "etiqueta": p["etiqueta"]} for p in periodos],
    ]
    caducado = (
        isinstance(seleccion, str)
        and seleccion not in ("ultimo", "todo", "")
        and seleccion not in {p["valor"] for p in periodos}
    )
    avisos = [aviso for aviso in (datos.get("avisos") or []) if "ya no existe" not in str(aviso)]
    if caducado:
        opciones.append({"valor": seleccion, "etiqueta": etiqueta_periodo_caducado(seleccion)})
        avisos.append(
            f"El periodo elegido («{seleccion}») ya no existe en los "
            "datos: se enseña todo el periodo, sin comparación. "
            "Elige otro periodo para volver a filtrar."
        )
    datos["opciones"] = opciones
    datos["avisos"] = avisos
    # Paneles guardados antes de 0.11.99: la selección inicial se
    # reconstruye (pocas nace en «Todo») para no anunciar como
    # heredado lo que era el arranque (T4).
    if not datos.get("seleccion_inicial"):
        datos["seleccion_inicial"] = (
            "todo" if perfil.get("volumen") == "pocas" else "ultimo"
        )
    return filtro


def _suma(filas: list[dict], columna: str | None, tipo: str = "numero") -> float:
    if not columna:
        return float(len(filas))
    return sum(n for n in (_numero(f.get(columna), tipo) for f in filas) if n is not None)


def _procedencia(
    salida: dict, perfil: dict, calculo: str, ahora: datetime | None = None
) -> str:
    estado = perfil.get("estado_datos") or {}
    frescura = estado.get("etiqueta") or "sin ejecutar"
    ejecutado = estado.get("ejecutado_en")
    ahora = ahora or datetime.now(UTC)
    resumen = _resumen_llegada(perfil, salida, ahora=ahora)
    if resumen["tarde"]:
        # Corrección 6 F8 G4 p.6: con fuente tarde la procedencia
        # no dice «al día» (la etiqueta de estado no sabe de
        # cadencia); misma verdad que cabecera, chip y aviso en
        # la pieza, con la última hora buena por fuente abajo.
        frescura = ("ejecutado, pero con fuente tarde según su "
                    "cadencia declarada: las cifras son de la "
                    "última llegada")
    elif resumen["solo_recarga_identica"]:
        # Solo recarga idéntica: la etiqueta de vigencia dice
        # cambios por la huella de la carga, pero las cifras son
        # las de esos mismos datos y no se promete cambio.
        frescura = "ejecutado y al día en cifras"
    if ahora.tzinfo is None:
        ahora = ahora.replace(tzinfo=UTC)
    rango = perfil.get("rango_tiempo") or {}
    periodo = ""
    if rango.get("desde"):
        periodo = (
            f" Periodo de los datos: {_fecha_llana(rango['desde'])}"
            f" a {_fecha_llana(rango.get('hasta'))}."
        )
    filas_txt = _plural(int(perfil["num_filas"]), "fila", "filas")
    texto = (
        f"Sale de la salida «{perfil['nombre']}» ({filas_txt}). "
        f"Cálculo: {calculo}.{periodo} Datos: {frescura}"
        + (f", ejecutados el {_momento_madrid(ejecutado)}." if ejecutado
           else ("." if "sin ejecutar todavía" in frescura.casefold()
                 else ", sin ejecutar todavía."))
    )
    # F4 G1: llegada ≠ ejecución. Cada alimentadora dice quién/de
    # dónde (vía, D4) y cuándo llegó, en hora de Madrid declarada
    # (D5); el reloj es de esta salida y no promete por piezas de
    # otro origen (D6).
    fuentes = resumen["fuentes"]
    if fuentes:
        partes = []
        for fuente in fuentes:
            nombre = str(fuente.get("nombre") or "Fuente")
            via = _VIA_FUENTE.get(str(fuente.get("origen") or ""), "desde su origen")
            llegada = fuente.get("llegada_en")
            if not llegada:
                parte = f"«{nombre}» ({via}) aún sin cargar"
                if fuente.get("cadencia_dias"):
                    parte += (
                        "; esperas datos nuevos "
                        f"{_cadencia_llana(fuente['cadencia_dias'])}")
                partes.append(parte)
                continue
            parte = f"«{nombre}» ({via}) llegó el {_momento_madrid(llegada)}"
            if fuente.get("origen") == "foto":
                parte += "; es una foto fija de esa fecha, no un dato que se actualiza"
            if fuente.get("recarga_identica"):
                parte += ("; la última recarga era idéntica a la anterior, "
                          "así que los datos no han cambiado")
            instante = _instante(llegada)
            if instante and instante > ahora:
                # Corrección QA 0.11.133 p12: la fecha absoluta no
                # basta; una llegada futura se declara como tal
                # también en procedencia, aunque otra vieja mande
                # el resumen de cabecera.
                parte += ("; esa llegada tiene fecha futura: "
                          "revisa el reloj del equipo")
            if fuente.get("tarde"):
                # F4 G3: la procedencia de la cifra dice también
                # que la fuente llega tarde según su cadencia
                # declarada, con la última hora buena (la llegada).
                parte += (
                    "; llega tarde: esperabas datos nuevos "
                    f"{_cadencia_llana(fuente.get('cadencia_dias'))} "
                    "y esa fue la última vez")
            elif fuente.get("cadencia_dias"):
                parte += (
                    "; esperas datos nuevos "
                    f"{_cadencia_llana(fuente['cadencia_dias'])}")
            partes.append(parte)
        texto += (
            f" Fuentes que alimentan la salida «{perfil['nombre']}»: "
            + "; ".join(partes) + "."
            " Este reloj es de esa salida; las piezas de banco, manuales"
            " o de informe conservan su procedencia propia."
        )
    return texto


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


def _sin_datos_indicador(etiqueta: str, motivo: str) -> dict[str, Any]:
    """Indicador sin valores en el periodo (D2): no es un cero.

    Valor nulo, «Sin datos» en pantalla y comparación declarada sin
    inventar: un periodo entero vacío no es una caída del 100 %.
    """
    return {
        "avisos": [motivo],
        "supuestos": [],
        "resumen": motivo,
        "cuentas": None,
        "cifra": None,
        "sin_datos": True,
        "valor": None,
        "valor_formateado": "Sin datos",
        "etiqueta": etiqueta,
        "formato": "numero",
        "moneda": None,
        "decimales": 0,
        "comparacion": {
            "valor_anterior": None,
            "etiqueta": motivo,
            "variacion_absoluta": None,
            "variacion_porcentual": None,
            "variacion_formateada": None,
        },
        "semaforo": None,
    }


# ---------------------------------------------------------------------------
# Interacción (F3, Bloque 5): filtrar, pulsar para filtrar, comparar
# ---------------------------------------------------------------------------


def _pasa_filtros(fila: dict, filtros_extra: list[dict] | None, perfil: dict) -> bool:
    """¿La fila pasa los filtros de categoría/rango/cruce puestos?

    El cubo «sin <columna>» del desglose también se puede pulsar:
    casa con las filas vacías de esa columna, no con un texto real.
    """
    for filtro in filtros_extra or []:
        columna = filtro.get("columna")
        if not columna:
            continue
        valor = fila.get(columna)
        if filtro.get("periodo_desde"):
            # Periodo exacto del aviso (F6 G4): fechas reales de la
            # fila en [desde, hasta), sea cual sea su formato.
            tipo = next(
                (c["tipo"] for c in perfil["columnas"]
                 if c["nombre"] == columna), "fecha")
            momento = _fecha(valor, tipo)
            if momento is None:
                return False
            dia = momento.date().isoformat()
            if dia < filtro["periodo_desde"] or \
                    dia >= filtro["periodo_hasta"]:
                return False
            continue
        valores = filtro.get("valores")
        if valores is not None:
            textos = {str(v) for v in valores}
            # Nombre efectivo: el cubo vacío se llama «sin
            # <columna en llano>» en el desglose, como lo pulsa
            # la persona; el nombre crudo también casa.
            nombre = (
                str(valor) if not es_vacio(valor) else None
            )
            if filtro.get("excluir"):
                # «Otros» del top 10: pasa todo menos las
                # nombradas excluidas (QA Grupo 2 F3 punto 6).
                if nombre is not None and nombre in textos:
                    return False
                if nombre is None and (
                    f"sin {_nombre_llano(columna)}" in textos
                    or f"sin {columna}" in textos
                ):
                    return False
            elif nombre is None:
                if (
                    f"sin {_nombre_llano(columna)}" not in textos
                    and f"sin {columna}" not in textos
                ):
                    return False
            elif nombre not in textos:
                return False
        if filtro.get("desde") is not None or filtro.get("hasta") is not None:
            tipo = next(
                (c["tipo"] for c in perfil["columnas"] if c["nombre"] == columna),
                "numero",
            )
            numero = _numero(valor, tipo)
            if numero is None:
                return False
            if filtro.get("desde") is not None and numero < float(filtro["desde"]):
                return False
            if filtro.get("hasta") is not None and numero > float(filtro["hasta"]):
                return False
    return True


def interaccion_de_definicion(definicion: dict) -> dict[str, Any]:
    """Estado de interacción (F3) leído de la definición del panel.

    Periodo, categoría y rango viven en la barra de filtros; el cruce
    (pulsar una barra/tramo/punto) y el modo de comparación viven en
    ``arranque.interaccion``. Solo estado de la persona, ninguna cifra.
    """
    seleccion_periodo = None
    filtros_extra: list[dict] = []
    for filtro in definicion.get("filtros") or []:
        receta = (filtro.get("opciones") or {}).get("arranque") or {}
        rol = receta.get("rol")
        seleccion = (filtro.get("datos") or {}).get("seleccion")
        if rol == "filtro_periodo":
            seleccion_periodo = seleccion
        elif rol == "filtro_categoria" and seleccion:
            filtros_extra.append(
                {
                    "columna": receta.get("columna"),
                    "valores": list(seleccion),
                    "origen": "categoria",
                    # «El resto» reaplicado desde un aviso (G4):
                    # excluir las nombradas, como el cruce Otros.
                    **({"excluir": True}
                       if (filtro.get("datos") or {}).get("excluir")
                       else {}),
                }
            )
        elif rol == "filtro_rango" and isinstance(seleccion, dict):
            filtros_extra.append(
                {
                    "columna": receta.get("columna"),
                    "desde": seleccion.get("desde"),
                    "hasta": seleccion.get("hasta"),
                    "origen": "rango",
                }
            )
    estado = (definicion.get("arranque") or {}).get("interaccion") or {}
    cruce = estado.get("cruce") if isinstance(estado, dict) else None
    if (
        isinstance(cruce, dict)
        and cruce.get("columna")
        and (cruce.get("valor") is not None or cruce.get("valores"))
    ):
        filtros_extra.append(
            {
                "columna": cruce["columna"],
                "valores": list(cruce.get("valores") or [cruce["valor"]]),
                "origen": "cruce",
                "pieza_origen": cruce.get("pieza_id"),
                **({"excluir": True} if cruce.get("excluir") else {}),
            }
        )
    else:
        cruce = None
    periodo_exacto = (
        estado.get("periodo_exacto") if isinstance(estado, dict) else None)
    if isinstance(periodo_exacto, dict) and periodo_exacto.get(
            "columna") and periodo_exacto.get("desde") \
            and periodo_exacto.get("hasta"):
        filtros_extra.append({
            "columna": periodo_exacto["columna"],
            "periodo_desde": periodo_exacto["desde"],
            "periodo_hasta": periodo_exacto["hasta"],
            "origen": "periodo_exacto",
        })
    else:
        periodo_exacto = None
    comparacion = estado.get("comparacion") if isinstance(estado, dict) else None
    if not isinstance(comparacion, dict) or comparacion.get("modo") not in (
        "objetivo",
        "categoria",
    ):
        comparacion = None
    aviso_recorte = (
        estado.get("aviso_recorte") if isinstance(estado, dict) else None)
    salida_limite = (
        estado.get("salida_limite") if isinstance(estado, dict) else None)
    if salida_limite not in ("agregar", "muestra", "seguir"):
        salida_limite = None
    salida_limite_origen = (
        estado.get("salida_limite_origen")
        if isinstance(estado, dict) else None)
    if salida_limite_origen not in ("limite", "espera"):
        salida_limite_origen = None
    return {
        "salida_limite": salida_limite,
        "salida_limite_origen": salida_limite_origen,
        "seleccion_periodo": seleccion_periodo,
        "filtros_extra": filtros_extra,
        "cruce": cruce,
        "comparacion": comparacion,
        "periodo_exacto": periodo_exacto,
        # Solo la referencia: el recorte personal lo resuelve el
        # servidor contra la regla guardada (F6 G4 P17), el valor
        # personal no vive en la definición.
        "aviso_recorte_episodio_id": (
            aviso_recorte.get("episodio_id")
            if isinstance(aviso_recorte, dict) else None),
    }


def filtros_para_pieza(interaccion: dict, pieza: dict) -> list[dict]:
    """Filtros que de verdad recortan esta pieza.

    Pulsar una barra filtra el RESTO: la pieza pulsada sigue enseñando
    todo su reparto (con lo pulsado marcado en la barra de cruce).
    El filtro de categoría de la barra sí recorta también el
    desglose de esa columna: todas las piezas miran el mismo
    subconjunto y el reparto cuadra con el Total (QA entera F2-6;
    antes ignoraba el filtro sin decirlo y descuadraba).
    """
    receta = (pieza.get("opciones") or {}).get("arranque") or {}
    salida = []
    for filtro in interaccion.get("filtros_extra") or []:
        if (
            filtro.get("origen") == "cruce"
            and filtro.get("pieza_origen") == pieza.get("id")
            # Solo se excluye si la pieza sigue desglosando por
            # la columna del cruce (parcial 6 QA Grupo 5 F3):
            # si la origen cambió de columna (provincia ->
            # canal con cruce provincia = Sevilla), el cruce
            # le aplica como a las demás y sus cifras cuadran
            # con el resto (520/260), no con el total. Sin
            # columna de desglose (tendencia) se excluye como
            # siempre: no hay descasado que declarar.
            and (not receta.get("columna")
                 or receta.get("columna") == filtro.get("columna"))
            and receta.get("rol") != "geo"
            and receta.get("subtipo") != "mapa"
        ):
            continue
        salida.append(filtro)
    return salida


def _texto_busqueda(valor: Any) -> str:
    """Texto comparable para el buscador del detalle: sin acentos ni
    mayúsculas, y la cifra también en formato español («1.234,56»)
    para encontrarla como se lee en pantalla."""
    if es_vacio(valor):
        return ""
    textos = [str(valor)]
    if isinstance(valor, int | float) and not isinstance(valor, bool):
        textos.append(f"{float(valor):,.2f}".replace(",", "X").replace(".", ",").replace("X", "."))
        textos.append(str(valor).replace(".", ","))
    unido = " ".join(textos).casefold()
    return "".join(c for c in unicodedata.normalize("NFKD", unido) if not unicodedata.combining(c))


def _clave_orden_detalle(valor: Any, tipo: str) -> tuple[int, Any]:
    """Clave de ordenación por tipo: cifra como cifra, fecha como
    fecha, sí/no como sí/no y texto sin acentos. El hueco va
    siempre al final, suba o baje el orden."""
    if es_vacio(valor):
        return (1, "")
    if tipo in ("entero", "numero", "porcentaje", "duracion", "horas_decimales", "minutos"):
        numero = _numero(valor, tipo)
        return (0, numero) if numero is not None else (1, "")
    if tipo in ("fecha", "fecha_hora", "hora"):
        momento = _fecha(valor, tipo)
        return (0, momento) if momento is not None else (1, "")
    if tipo == "si_no":
        booleano = _booleano(valor)
        return (0, 1 if booleano else 0) if booleano is not None else (1, "")
    return (0, _texto_busqueda(valor))


def _orden_defecto_detalle(
    indices: list[int], salida: dict, perfil: dict
) -> tuple[list[int], dict | None]:
    """Orden de nacimiento del detalle: por su fecha, no por llegada.

    La rota abría 26, 27, 27, 26 porque la última semana llegaba
    así en la salida (D7′ re-QA 0.11.104). Con columna temporal
    utilizable se ordena ascendente y estable (misma fecha, orden
    de llegada; huecos al final); sin temporal se respeta la
    llegada, que es el único orden que los datos traen.
    """
    temporal = perfil.get("temporal")
    if not temporal or not indices:
        return indices, None
    fechas = _cache_de(perfil).get("fechas", {}).get(temporal)
    tipo = next(
        (p["tipo"] for p in perfil["columnas"] if p["nombre"] == temporal),
        "fecha",
    )
    todas = salida.get("filas") or []

    def clave(indice: int) -> tuple[bool, datetime]:
        momento = (
            fechas[indice] if fechas is not None
            else _fecha(todas[indice].get(temporal), tipo)
        )
        return (momento is None, momento or datetime.min)

    return sorted(indices, key=clave), {
        "columna": temporal, "direccion": "asc", "defecto": True,
    }


def _columnas_vacias_detalle(
    indices: list[int], salida: dict, perfil: dict
) -> list[dict]:
    """Columnas sin ningún valor en las filas que se miran (D15′).

    «vacio» 40/40 se enseñaba sin declarar. Se declara con su
    cuenta sobre el universo mirado (periodo y filtros), nunca
    afirmando de la salida entera si el filtro la dejó vacía.
    """
    if not indices:
        return []
    todas = salida.get("filas") or []
    valores_cache = _cache_de(perfil).get("valores", {})
    vacias = []
    for columna in perfil["columnas"]:
        nombre = columna["nombre"]
        valores = valores_cache.get(nombre)
        if valores is not None:
            vacia = all(es_vacio(valores[i]) for i in indices)
        else:
            vacia = all(es_vacio(todas[i].get(nombre)) for i in indices)
        if vacia:
            vacias.append({"nombre": nombre, "filas": len(indices)})
    return vacias


def _columnas_semantica_detalle(perfil: dict, vacias: list[dict]) -> dict:
    nombres_vacias = {vacia["nombre"] for vacia in vacias}
    return {
        c["nombre"]: {
            "agregacion": c.get("agregacion"),
            "rol": c.get("rol"),
            "es_dinero": bool(c.get("es_dinero")),
            "es_medida": bool(c.get("es_medida")),
            "escala_porcentaje": c.get("escala_porcentaje") or 1,
            "nombre_llano": c.get("nombre_llano") or _nombre_llano(c["nombre"]),
            "vacia_en_detalle": c["nombre"] in nombres_vacias,
        }
        for c in perfil["columnas"]
    }


def detalle_registros(
    pieza: dict,
    salida: dict,
    perfil: dict,
    seleccion_periodo: Any = None,
    filtros_extra: list[dict] | None = None,
    limite: int = 200,
    buscar: str | None = None,
    orden_columna: str | None = None,
    orden_direccion: str | None = None,
    comparacion: dict | None = None,
) -> dict[str, Any]:
    """Registros detrás de una cifra (F3: bajar al detalle).

    Mismo periodo y mismos filtros que la cifra pulsada, para que la
    suma del detalle cuadre con el indicador: se devuelve el total de
    filas y la suma de la medida de la pieza sobre TODAS las filas
    filtradas, enseñando como mucho ``limite`` registros.

    El buscador y el orden de la tabla de detalle (QA 0.11.67,
    F2-7) también viven aquí, en el productor: buscan y ordenan
    sobre todas las filas que pasan periodo y filtros, no sobre
    la muestra que cabe en pantalla, y el total devuelto es el de
    las coincidencias enteras.
    """
    filas, _ant, _motivo, indices, _ia = _filas_periodo(salida, perfil, seleccion_periodo)
    todas = salida.get("filas") or []
    indices_periodo_det = list(indices)
    if filtros_extra:
        indices = [i for i in indices if _pasa_filtros(todas[i], filtros_extra, perfil)]
        filas = [todas[i] for i in indices]
    if comparacion:
        # Bajar al detalle de una cifra comparada con otra
        # categoría: las filas son las del resto o la elegida,
        # como el indicador y la pieza detalle, o la suma del
        # diálogo contradice la cifra pulsada (G4 F3).
        base_det = indices_periodo_det
        if comparacion.get("columna"):
            resto_det = [
                f for f in (filtros_extra or [])
                if f.get("columna") != comparacion["columna"]]
            base_det = [
                i for i in indices_periodo_det
                if not resto_det
                or _pasa_filtros(todas[i], resto_det, perfil)]
        indices, _actual_det = _recorte_otra_categoria(
            indices, salida, perfil, filtros_extra, comparacion,
            indices_base=base_det)
        filas = [todas[i] for i in indices]
    total_sin_buscar = len(filas)
    buscado = (buscar or "").strip()
    if buscado:
        aguja = _texto_busqueda(buscado)
        nombres = [c["nombre"] for c in perfil["columnas"]]
        # F8 G1 corrección: el texto comparable se memoiza por valor
        # distinto dentro de la llamada (provincia/cliente/fecha se
        # repiten miles de veces); normalizar por celda y fila era
        # parte del cuello del detalle con 100.000 filas. Misma
        # coincidencia, mismo total: solo no se repite el cálculo.
        memo_texto: dict[tuple[str, Any], str] = {}

        def texto_celda(valor: Any) -> str:
            if isinstance(valor, str | int | float | bool) or valor is None:
                clave_memo = (type(valor).__name__, valor)
                texto = memo_texto.get(clave_memo)
                if texto is None:
                    texto = _texto_busqueda(valor)
                    memo_texto[clave_memo] = texto
                return texto
            return _texto_busqueda(valor)

        valores_cache = _cache_de(perfil).get("valores", {})
        columnas_busqueda = [
            (nombre, valores_cache.get(nombre)) for nombre in nombres
        ]
        indices = [
            i
            for i in indices
            if any(
                aguja in texto_celda(
                    valores[i] if valores is not None
                    else todas[i].get(nombre))
                for nombre, valores in columnas_busqueda
            )
        ]
        filas = [todas[i] for i in indices]
    orden = None
    if orden_columna:
        columna_orden = next((c for c in perfil["columnas"] if c["nombre"] == orden_columna), None)
        if columna_orden is None:
            raise ValueError(f"No hay una columna «{orden_columna}» que ordenar.")
        descendente = orden_direccion == "desc"
        # Huecos siempre al final: se ordena primero por «hay valor»
        # y el sentido solo manda dentro de los valores. F8 G1
        # corrección: la clave se calcula una sola vez por fila
        # (desde la caché parseada del perfil cuando existe) y el
        # conjunto de con-valor se crea una vez: recrearlo por fila
        # era cuadrático y el detalle tardaba ~12 s con 100.000.
        cache_orden = _cache_de(perfil)
        tipo_orden = columna_orden["tipo"]
        if tipo_orden in ("entero", "numero", "porcentaje", "duracion",
                          "horas_decimales", "minutos"):
            parseados = cache_orden.get("numeros", {}).get(orden_columna)
        elif tipo_orden in ("fecha", "fecha_hora", "hora"):
            parseados = cache_orden.get("fechas", {}).get(orden_columna)
        elif tipo_orden == "si_no":
            parseados = cache_orden.get("booleanos", {}).get(orden_columna)
        else:
            parseados = None
        claves: dict[int, Any] = {}
        con_valor = []
        for i in indices:
            if parseados is not None:
                valor_parseado = parseados[i]
                if valor_parseado is None:
                    continue
                claves[i] = (
                    (1 if valor_parseado else 0)
                    if tipo_orden == "si_no" else valor_parseado
                )
            else:
                hay, clave = _clave_orden_detalle(
                    todas[i].get(orden_columna), tipo_orden)
                if hay:
                    continue
                claves[i] = clave
            con_valor.append(i)
        conjunto_con_valor = set(con_valor)
        sin_valor = [i for i in indices if i not in conjunto_con_valor]
        con_valor.sort(key=claves.__getitem__, reverse=descendente)
        indices = con_valor + sin_valor
        filas = [todas[i] for i in indices]
        orden = {
            "columna": orden_columna,
            "direccion": "desc" if descendente else "asc",
        }
    else:
        # Sin orden pedido manda la fecha (D7′): la rota no abre
        # desordenada por orden de llegada.
        indices, orden = _orden_defecto_detalle(indices, salida, perfil)
        filas = [todas[i] for i in indices]
    columnas_vacias = _columnas_vacias_detalle(indices, salida, perfil)
    receta = (pieza.get("opciones") or {}).get("arranque") or {}
    medida = receta.get("medida") or perfil.get("medida_principal") or perfil.get("medida_media")
    tipo_medida = next((c["tipo"] for c in perfil["columnas"] if c["nombre"] == medida), "numero")
    numeros_cache = (
        _cache_de(perfil).get("numeros", {}).get(medida) if medida else None
    )
    if numeros_cache is not None:
        numeros = [numeros_cache[i] for i in indices
                   if numeros_cache[i] is not None]
    else:
        numeros = (
            [n for n in (_numero(f.get(medida), tipo_medida) for f in filas)
             if n is not None]
            if medida
            else []
        )
    columnas = [{"nombre": c["nombre"], "tipo": c["tipo"]} for c in perfil["columnas"]]
    registros = []
    for fila in filas[:limite]:
        limpia = {}
        for columna in columnas:
            valor = fila.get(columna["nombre"])
            if valor is not None and columna["tipo"] == "texto" and not isinstance(valor, str):
                valor = str(valor)
            elif (
                valor is not None
                and columna["tipo"] != "texto"
                and not encaja(valor, columna["tipo"])
            ):
                valor = None
            elif valor is not None and columna["tipo"] in (
                "entero",
                "numero",
                "porcentaje",
                "duracion",
                "horas_decimales",
                "minutos",
            ):
                numero_celda = _numero(valor, columna["tipo"])
                if numero_celda is not None:
                    valor = int(numero_celda) if columna["tipo"] == "entero" else numero_celda
            limpia[columna["nombre"]] = valor
        registros.append(limpia)
    agregacion = _agregacion_efectiva(perfil, medida, receta)
    escala = float(_perfil_columna(perfil, medida).get("escala_porcentaje") or 1)
    valor_medida = _valor_agregado(
        sum(numeros), bool(numeros), len(numeros),
        max(numeros) if numeros else None,
        min(numeros) if numeros else None, agregacion, escala)
    cache_detalle = _cache_de(perfil)
    sumas_busqueda: dict[str, float] = {}
    for columna_perfil in perfil["columnas"]:
        # Solo medidas sanas: la rota no se suma (F2-16).
        if not columna_perfil.get("es_medida"):
            continue
        numeros_col = cache_detalle.get("numeros", {}).get(columna_perfil["nombre"])
        if numeros_col is not None:
            valores_col = [numeros_col[i] for i in indices if numeros_col[i] is not None]
        else:
            valores_col = [
                n
                for n in (
                    _numero(f.get(columna_perfil["nombre"]), columna_perfil["tipo"]) for f in filas
                )
                if n is not None
            ]
        if valores_col:
            sumas_busqueda[columna_perfil["nombre"]] = sum(valores_col)
    return {
        "pieza_id": pieza.get("id"),
        "titulo": pieza.get("titulo"),
        "columnas": columnas,
        "filas": registros,
        "total_filas": len(filas),
        "total_sin_buscar": total_sin_buscar,
        "buscado": buscado or None,
        "orden": orden,
        "sumas": sumas_busqueda,
        "mostradas": len(registros),
        "medida": medida,
        "medida_llana": _nombre_llano(medida) if medida else None,
        "agregacion": agregacion,
        "formato": _formato_efectivo(perfil, medida, receta, agregacion),
        "valor_medida": valor_medida,
        "suma_medida": valor_medida,
        "filas_con_valor": len(numeros),
        "completo": bool(perfil.get("completo", True)),
        "columnas_vacias": columnas_vacias,
        "columnas_semantica": _columnas_semantica_detalle(
            perfil, columnas_vacias),
    }


def _perfil_columna(perfil: dict, nombre: str | None) -> dict:
    return next((c for c in perfil["columnas"] if c["nombre"] == nombre), {})


def _agregacion_de(perfil: dict, medida: str | None, receta: dict | None = None) -> str:
    if receta and receta.get("agregacion"):
        return str(receta["agregacion"])
    return str(_perfil_columna(perfil, medida).get("agregacion") or "suma")


# Grupo 5 (edición y procedencia): la receta guarda también cómo se
# agrega, cómo se presenta y contra qué se compara, y si el título
# es automático o puesto por la persona. Sin estos campos, una
# pieza guardada antes sigue calculando igual que hasta ahora.
AGREGACIONES_RECETA = ("suma", "media", "porcentaje", "conteo", "maximo", "minimo")
FORMATOS_RECETA = ("numero", "moneda", "porcentaje")
MODOS_COMPARACION_RECETA = ("periodo_anterior", "objetivo", "ninguna")
_ROLES_CON_AGREGACION = (
    "indicador_medida", "indicador_media", "indicador_maximo",
    "tendencia", "desglose", "segunda_dimension", "geo",
    "booleana_grafico", "barras_apiladas", "mapa_calor",
)
_ETIQUETA_AGREGACION = {
    "suma": "Suma", "media": "Media", "porcentaje": "Media",
    "conteo": "Filas con valor de", "maximo": "Mayor", "minimo": "Menor",
}


def _rol_efectivo(receta: dict) -> str | None:
    rol = receta.get("rol")
    if rol == "grafico_manual":
        return {
            "linea": "tendencia", "barras": "desglose",
            "anillo": "desglose", "mapa": "geo",
            "dispersion": "dispersion",
            "barras_apiladas": "barras_apiladas",
            "mapa_calor": "mapa_calor",
        }.get(str(receta.get("subtipo")), "desglose")
    return rol


def _agregacion_efectiva(perfil: dict, medida: str | None, receta: dict) -> str:
    """Agregación que de verdad se calcula, sin mentir con la columna.

    Una nota o un porcentaje nunca se suma aunque la receta lo pida
    (se promedia y la procedencia lo declara); el rol heredado
    media/máximo manda si la receta aún no trae agregación.
    """
    pedida = receta.get("agregacion")
    if pedida not in AGREGACIONES_RECETA:
        pedida = None
    rol = _rol_efectivo(receta)
    if pedida is None:
        if rol == "indicador_media":
            pedida = "media"
        elif rol == "indicador_maximo":
            pedida = "maximo"
        else:
            pedida = _agregacion_de(perfil, medida, None)
    de_columna = _perfil_columna(perfil, medida).get("agregacion")
    if pedida == "suma" and de_columna in ("media", "porcentaje"):
        return str(de_columna)
    if pedida == "porcentaje" and de_columna != "porcentaje":
        return "media"
    return str(pedida)


def _formato_efectivo(perfil: dict, medida: str | None, receta: dict,
                      agregacion: str) -> str:
    """Formato de presentación coherente con la cifra calculada."""
    perfil_medida = _perfil_columna(perfil, medida)
    if agregacion == "conteo":
        return "numero"
    if agregacion == "porcentaje" or perfil_medida.get("tipo") == "porcentaje":
        return "porcentaje"
    pedido = receta.get("formato")
    if pedido in ("numero", "moneda"):
        return str(pedido)
    # «porcentaje» solo viste una cifra que ya es porcentaje; una
    # suma de dinero con % detrás mentiría, así que cae al de la
    # columna y la procedencia declara el formato usado.
    return "moneda" if perfil_medida.get("es_dinero") else "numero"


def _valor_agregado(acumulado: float, hay: bool, cuantos: int,
                    maximo: float | None, minimo: float | None,
                    agregacion: str, escala: float) -> float | None:
    """Valor de un grupo ya acumulado según la agregación de la receta."""
    if not hay:
        return None
    if agregacion in ("media", "porcentaje"):
        return escala * acumulado / cuantos if cuantos else None
    if agregacion == "conteo":
        return float(cuantos)
    if agregacion == "maximo":
        return escala * maximo if maximo is not None else None
    if agregacion == "minimo":
        return escala * minimo if minimo is not None else None
    return acumulado


def _nombre_agregado(medida: str | None, agregacion: str) -> str:
    if not medida:
        return "Filas"
    return f"{_ETIQUETA_AGREGACION.get(agregacion, 'Suma')} de {_nombre_llano(medida)}" \
        if agregacion != "conteo" else f"Filas con {_nombre_llano(medida)}"


def _titulo_pregunta_medida(medida: str | None, agregacion: str) -> str:
    """Título-pregunta del indicador (F2-20): la pieza responde
    una pregunta en llano, no etiqueta un cálculo."""
    if not medida:
        return "¿Cuántas filas?"
    llano = _nombre_llano(medida)
    if agregacion == "suma":
        return f"¿Cuánto {llano} en total?"
    if agregacion in ("media", "porcentaje"):
        return f"¿Media de {llano}?"
    if agregacion == "maximo":
        return f"¿Mayor {llano}?"
    if agregacion == "minimo":
        return f"¿Menor {llano}?"
    if agregacion == "conteo":
        return f"¿Cuántas filas con {llano}?"
    return f"¿Cuánto {llano}?"


def _titulo_pregunta_reparto(columna: str, cardinalidad: int = 0,
                             geografica: bool = False) -> str:
    if geografica:
        # Un solo nombre: la pieza nace mirando comunidades y
        # propuesta, guía y pieza dicen lo mismo (F2-9/F2-18).
        return "¿Dónde pasa? Mapa por comunidades"
    if cardinalidad > 20:
        return f"¿Top 10 de {_nombre_llano(columna)} y otros?"
    return f"¿Cómo se reparte por {_nombre_llano(columna)}?"


def _titulo_en_muestra(titulo: str) -> str:
    """Título veraz con muestra guardada (G3 p.6): ninguna cifra de
    la muestra se titula como total; el título guardado no se toca,
    solo el visible de esta mirada."""
    if " en total?" in titulo:
        return titulo.replace(" en total?", " en la muestra?")
    if titulo == "¿Cuántas filas?":
        return "¿Cuántas filas en la muestra?"
    if titulo.startswith("¿Parte del todo por "):
        return titulo.replace("¿Parte del todo por ",
                              "¿Parte de la muestra por ", 1)
    if titulo == "¿Qué filas lo forman?":
        return "¿Qué filas de la muestra lo forman?"
    if titulo.endswith("?"):
        return titulo[:-1] + " en la muestra?"
    return titulo + " (en la muestra)"


def _declaracion_muestra_corta(perfil: dict) -> str | None:
    """Declaración visible de la muestra D4 (G3 p.6): tamaño de la
    muestra y filas reales, para que ninguna cifra de la muestra se
    lea como total dentro de su pieza."""
    if perfil.get("limite_modo") != "muestra":
        return None
    reales = int(perfil.get("limite_total_real")
                 or perfil.get("num_filas") or 0)
    return (
        f"Cifras de la muestra declarada de "
        f"{_miles(int(perfil.get('filas_guardadas') or 0))} filas "
        f"de {_miles(reales)} reales: no es el total.")


def titulo_automatico_pieza(pieza: dict, perfil: dict) -> str | None:
    titulo = _titulo_automatico_base(pieza, perfil)
    if titulo and perfil.get("limite_modo") == "muestra":
        return _titulo_en_muestra(titulo)
    return titulo


def _titulo_automatico_base(pieza: dict, perfil: dict) -> str | None:
    """Título que dice lo que la pieza calcula hoy (grupo 5, T2).

    Solo para piezas de la salida: una manual o del banco lleva el
    título de su productor y aquí no se inventa ninguno.
    """
    receta = (pieza.get("opciones") or {}).get("arranque") or {}
    rol = _rol_efectivo(receta)
    if not rol:
        return None
    medida = receta.get("medida") or perfil.get("medida_principal") \
        or perfil.get("medida_media")
    columna = receta.get("columna")
    agregacion = _agregacion_efectiva(perfil, medida, receta)
    if rol in ("indicador_medida", "indicador_media", "indicador_maximo"):
        return _titulo_pregunta_medida(medida, agregacion)
    if rol == "indicador_registros":
        return "¿Cuántas filas?"
    if rol == "indicador_booleana" and columna:
        return f"¿% {_nombre_llano(columna)}?"
    if rol == "indicador_distintos" and columna:
        return f"¿Valores distintos de {_nombre_llano(columna)}?"
    if rol == "indicador_anio":
        nombre = columna or medida
        return f"¿{_nombre_llano(nombre).capitalize()} más reciente?" if nombre else None
    if rol == "tendencia":
        return ("¿Cómo va " + (_nombre_llano(medida) if medida else "el volumen")
                + " en el tiempo?")
    if rol in ("desglose", "segunda_dimension", "booleana_grafico") and columna:
        if receta.get("subtipo") == "anillo":
            return f"¿Parte del todo por {_nombre_llano(columna)}?"
        cardinalidad = next(
            (c["cardinalidad"] for c in perfil["columnas"]
             if c["nombre"] == columna), 0)
        return _titulo_pregunta_reparto(columna, cardinalidad)
    if rol == "geo" and columna:
        return _titulo_pregunta_reparto(columna, geografica=True)
    if rol == "barras_apiladas" and columna and receta.get("columna2"):
        return (f"¿Cómo se compone {_nombre_llano(columna)} por "
                f"{_nombre_llano(receta['columna2'])}?")
    if rol == "mapa_calor" and columna and receta.get("columna2"):
        return (f"¿Cómo cruzan {_nombre_llano(columna)} y "
                f"{_nombre_llano(receta['columna2'])}?")
    if rol == "mapa_puntos":
        return "¿Dónde pasa? Mapa de puntos"
    if rol == "dispersion" and medida and columna:
        return f"¿{_nombre_llano(medida).capitalize()} frente a {_nombre_llano(columna)}?"
    if rol == "detalle":
        return "¿Qué filas lo forman?"
    if rol == "alertas":
        return "¿Algo que avisar?"
    return None


def _es_cubo_sin(columna: str, valor: Any) -> bool:
    """¿El valor es el cubo vacío «sin <columna>» del desglose?"""
    return str(valor) in (
        f"sin {_nombre_llano(columna)}", f"sin {columna}")


def _lado_actual_comparacion(
    comparacion: dict,
    filtros_extra: list[dict] | None,
) -> tuple[str, list[Any]]:
    """De quién es la cifra con «otra categoría» (G4 F3).

    Devuelve (tipo, valores): «elegida» si la comparación trae
    elegida guardada en la ventana (Sevilla frente a Cádiz en
    un gesto, sin depender del filtro principal); si no,
    «elegidas» de filtro/cruce de esa columna sin la de
    comparación (regla de siempre, definiciones guardadas
    incluidas); «misma» si la elegida ya es la de comparación
    (aviso en llano, sin delta cero fingido); «resto» si nadie
    ha elegido lado. Un cruce «Otros» que excluye no elige
    lado: excluye, no nombra la cifra.
    """
    columna_comp = str(comparacion["columna"])
    valor_comp = comparacion["valor"]
    elegida = comparacion.get("elegida")
    if elegida is not None:
        # "" es resto elegido a propósito en la ventana: gana a
        # las elegidas de filtro/cruce, no es un valor vacío.
        if elegida == "":
            return "resto", []
        if str(elegida) == str(valor_comp):
            return "misma", [elegida]
        return "elegida", [elegida]
    elegidas: list[Any] = []
    for filtro_comp in filtros_extra or []:
        if (
            filtro_comp.get("columna") == columna_comp
            and filtro_comp.get("valores")
            and not filtro_comp.get("excluir")
        ):
            elegidas = list(filtro_comp["valores"])
    if elegidas:
        propias = [v for v in elegidas if str(v) != str(valor_comp)]
        if not propias:
            return "misma", elegidas
        return "elegidas", propias
    return "resto", []


def _recorte_otra_categoria(
    indices: list[int],
    salida: dict,
    perfil: dict,
    filtros_extra: list[dict] | None,
    comparacion: dict | None,
    indices_base: list[int] | None = None,
) -> tuple[list[int], str | None]:
    """Universo de la cifra con «otra categoría» (D3 re-QA 0.11.103).

    Misma regla que el indicador: con elegida guardada o
    categorías elegidas, la cifra es de ese lado; sin elegida,
    del resto. Devuelve (índices recortados, de quién es la
    cifra) o (índices, None) si no hay recorte que aplicar.
    Con elegida guardada manda la comparación: ``indices_base``
    es el periodo sin los filtros de la propia columna, para
    que un filtro/cruce de esa columna no recorte un lado sí y
    el otro no (el chip sigue declarado en la barra).
    """
    if (
        not comparacion
        or comparacion.get("modo") != "categoria"
        or not comparacion.get("columna")
        or comparacion.get("valor") is None
    ):
        return indices, None
    columna_comp = str(comparacion["columna"])
    valor_comp = comparacion["valor"]
    tipo, propias = _lado_actual_comparacion(comparacion, filtros_extra)
    todas = salida.get("filas") or []
    if tipo == "misma":
        # La cifra sigue siendo de la elegida (Sevilla), aunque
        # no haya comparación que hacer contra ella misma: el
        # detalle cuadra con el indicador y lo declara.
        if comparacion.get("elegida") is not None and indices_base is not None:
            indices = [
                i for i in indices_base
                if _pasa_filtros(
                    todas[i],
                    [{"columna": columna_comp, "valores": [valor_comp]}],
                    perfil,
                )
            ]
        return indices, f"{_nombre_llano(columna_comp)} = {valor_comp}"
    if tipo in ("elegida", "elegidas"):
        base = indices_base if (
            tipo == "elegida" and indices_base is not None) else indices
        recortados = [
            i
            for i in base
            if _pasa_filtros(
                todas[i],
                [{"columna": columna_comp, "valores": propias}],
                perfil,
            )
        ]
        actual = (
            f"{_nombre_llano(columna_comp)} = {propias[0]}"
            if len(propias) == 1
            else f"{_nombre_llano(columna_comp)} en "
            + ", ".join(str(v) for v in propias)
        )
        return recortados, actual
    # Resto: todo lo que no es el valor de comparación; si ese
    # valor es el cubo «sin <columna>», las vacías son el lado
    # comparado y quedan fuera del resto, no dentro.
    cubo_sin = _es_cubo_sin(columna_comp, valor_comp)
    # Resto elegido a propósito («»): manda la comparación
    # sobre filtro/cruce de su columna, como la elegida.
    base_resto = indices_base if (
        comparacion.get("elegida") == ""
        and indices_base is not None) else indices
    recortados = [
        i
        for i in base_resto
        if (
            not es_vacio(todas[i].get(columna_comp))
            if cubo_sin
            else es_vacio(todas[i].get(columna_comp))
            or str(todas[i].get(columna_comp)) != str(valor_comp)
        )
    ]
    return recortados, (
        f"resto de {_nombre_llano(columna_comp)} "
        f"(todo lo que no es {valor_comp})"
    )


def _nota_alcance_comparacion(comparacion: dict | None) -> str | None:
    """Alcance visible de la pieza que no recorta (punto 11 G4).

    Con «otra categoría» puesta, indicadores y detalle miran
    el resto o la elegida; el resto de piezas sigue en su
    universo (total con los filtros puestos, todo el rango en
    la tendencia, salud en alertas) y lo dice en su texto
    visible, no solo en la procedencia: ninguna pieza enseña
    el total sin decirlo mientras el indicador dice «resto».
    """
    if (
        not comparacion
        or comparacion.get("modo") != "categoria"
        or not comparacion.get("columna")
        or comparacion.get("valor") is None
    ):
        return None
    return (
        "Sigue en el total: la comparación con otra categoría "
        "recorta los indicadores y el detalle, no esta pieza."
    )


_NOTA_ALCANCE_CORTA = (
    "Sigue en el total, sin recortar por la comparación.")


def _procedencia_receta(pieza: dict, salida: dict, perfil: dict,
                        seleccion_periodo: Any = None,
                        filtros_extra: list[dict] | None = None,
                        comparacion: dict | None = None) -> str:
    """Procedencia regenerada de la receta vigente (grupo 5, F2-20).

    Antes el texto nacía al componer y quedaba obsoleto al cambiar
    medida o agregación en Modificar: ahora cada recálculo lo dice
    con la receta y los filtros de hoy.
    """
    receta = (pieza.get("opciones") or {}).get("arranque") or {}
    rol = _rol_efectivo(receta)
    medida = receta.get("medida") or perfil.get("medida_principal") \
        or perfil.get("medida_media")
    columna = receta.get("columna")
    agregacion = _agregacion_efectiva(perfil, medida, receta)
    formato = _formato_efectivo(perfil, medida, receta, agregacion)
    verbo = {
        "suma": "suma", "media": "media", "porcentaje": "media",
        "conteo": "conteo de filas con valor", "maximo": "mayor valor",
        "minimo": "menor valor",
    }.get(agregacion, "suma")
    if rol == "indicador_registros":
        calculo = "conteo de filas del periodo"
    elif rol == "indicador_booleana" and columna:
        calculo = f"porcentaje de filas con «{columna}» en sí"
    elif rol == "indicador_distintos" and columna:
        calculo = f"conteo de valores distintos de «{columna}»"
    elif rol == "indicador_anio":
        calculo = f"«{columna or medida}» más reciente (un año no se suma)"
    elif rol == "detalle":
        calculo = "filas de la salida tal cual, para cuadrar las cifras"
        if perfil.get("temporal"):
            calculo += (
                f", ordenadas por «{perfil['temporal']}» de menor a mayor"
            )
    elif rol == "alertas":
        calculo = "salud mínima y frescura de la salida"
    elif rol == "mapa_puntos" and columna and receta.get("columna2"):
        calculo = (f"un punto por fila en su sitio: «{columna}» "
                   f"(longitud) y «{receta['columna2']}» (latitud)")
    elif rol == "dispersion" and medida and columna:
        calculo = f"un punto por fila: «{columna}» frente a «{medida}»"
    elif medida:
        calculo = f"{verbo} de «{medida}»"
        if rol == "tendencia":
            calculo += " por periodo"
        elif columna:
            calculo += f" agrupada por «{columna}»"
            if receta.get("columna2"):
                calculo += f" y «{receta['columna2']}»"
        if rol in _ROLES_CON_AGREGACION:
            calculo += f", en formato {formato}"
            pedida = receta.get("agregacion")
            if pedida == "suma" and agregacion in ("media", "porcentaje"):
                calculo += " (no se suma: es nota o porcentaje, se promedia)"
    else:
        calculo = "conteo de filas"
        if columna:
            calculo += f" agrupadas por «{columna}»"
    if rol and rol.startswith("indicador"):
        comp = receta.get("comparacion") or {}
        modo = comp.get("modo") if isinstance(comp, dict) else None
        if modo == "ninguna":
            calculo += "; sin comparación, elegido en «Modificar»"
        elif modo == "objetivo":
            objetivo_txt = comp.get("objetivo")
            objetivo_llano = (
                f"{float(objetivo_txt):,.2f}".replace(",", "X")
                .replace(".", ",").replace("X", ".")
                if isinstance(objetivo_txt, int | float) else "sin cifra"
            )
            calculo += (f"; frente al objetivo {objetivo_llano} "
                        "puesto en «Modificar»")
        elif modo == "periodo_anterior":
            calculo += "; frente al periodo anterior, elegido en «Modificar»"
    texto = _procedencia(salida, perfil, calculo)
    # Estado vigente en llano, nunca la clave interna («ultimo»)
    # ni un «None» por el lado vacío del rango (QA entera F2-20).
    if perfil.get("temporal"):
        if not seleccion_periodo or seleccion_periodo == "todo":
            texto += " Filtro de periodo: todo el periodo."
        elif seleccion_periodo == "ultimo":
            texto += " Filtro de periodo puesto: último periodo."
        else:
            etiqueta_sel = next(
                (pp["etiqueta"] for pp in perfil.get("periodos") or []
                 if pp["valor"] == seleccion_periodo),
                str(seleccion_periodo),
            )
            texto += f" Filtro de periodo puesto: {etiqueta_sel}."
    def _cifra_llana(valor: Any) -> str:
        numero = float(valor)
        if numero.is_integer():
            return _miles(numero)
        return (f"{numero:,.2f}".replace(",", "X")
                .replace(".", ",").replace("X", "."))
    for filtro in filtros_extra or []:
        columna_f = filtro.get("columna")
        if not columna_f:
            continue
        if filtro.get("valores"):
            texto += (f" Filtro puesto: {_nombre_llano(columna_f)} = "
                      + ", ".join(str(v) for v in filtro["valores"]) + ".")
        elif filtro.get("desde") is not None and filtro.get("hasta") is not None:
            texto += (f" Filtro puesto: {_nombre_llano(columna_f)} entre "
                      f"{_cifra_llana(filtro['desde'])} y "
                      f"{_cifra_llana(filtro['hasta'])}.")
        elif filtro.get("desde") is not None:
            texto += (f" Filtro puesto: {_nombre_llano(columna_f)} desde "
                      f"{_cifra_llana(filtro['desde'])}.")
        elif filtro.get("hasta") is not None:
            texto += (f" Filtro puesto: {_nombre_llano(columna_f)} hasta "
                      f"{_cifra_llana(filtro['hasta'])}.")
    # D5 re-QA 0.11.102: las filas que forman la cifra, no solo
    # las de la salida (282) cuando el periodo mira 22. Mismo
    # universo que calcula la pieza: periodo + filtros extra.
    if rol == "alertas" and _nota_alcance_comparacion(comparacion):
        texto += (
            " La comparación con otra categoría recorta los "
            "indicadores y el detalle; las alertas miran la salud "
            "de la salida con los filtros puestos."
        )
    if rol not in ("alertas", "contexto"):
        _filas_p, _ant, _sin, indices_p, _indices_ant = _filas_periodo(
            salida, perfil, seleccion_periodo)
        todas_p = salida.get("filas") or []
        indices_periodo_p = list(indices_p)
        if filtros_extra:
            indices_p = [
                i for i in indices_p
                if _pasa_filtros(todas_p[i], filtros_extra, perfil)]
        # D3 re-QA 0.11.103: con «otra categoría» la cifra es del
        # resto (20 filas), no del periodo entero (22): la
        # procedencia recorta igual que el indicador y el detalle.
        # Tendencia y desglose enseñan el total y lo dicen también
        # en su texto visible (punto 11 G4 F3).
        if rol and (rol.startswith("indicador") or rol == "detalle"):
            base_p = indices_periodo_p
            if comparacion and comparacion.get("columna"):
                resto_p = [
                    f for f in (filtros_extra or [])
                    if f.get("columna") != comparacion["columna"]]
                base_p = [
                    i for i in indices_periodo_p
                    if not resto_p
                    or _pasa_filtros(todas_p[i], resto_p, perfil)]
            indices_p, actual_comp = _recorte_otra_categoria(
                indices_p, salida, perfil, filtros_extra, comparacion,
                indices_base=base_p)
            if actual_comp:
                texto += (
                    f" Comparación con otra categoría: la cifra es de "
                    f"{actual_comp}, frente a "
                    f"{_nombre_llano(str(comparacion['columna']))} = "
                    f"{comparacion['valor']} (mismo periodo)."
                )
        elif comparacion and comparacion.get("modo") == "categoria":
            texto += (
                " La comparación con otra categoría recorta los "
                "indicadores y el detalle; esta pieza sigue en el "
                + ("total de todo el rango." if rol == "tendencia"
                   else "total del periodo con los filtros puestos.")
            )
        total_salida = int(perfil.get("num_filas") or len(todas_p))
        if rol == "tendencia":
            # La línea recorre todo el rango pero solo con las
            # filas que pasan los filtros puestos (D9 QA ciega
            # 0.11.105): con canal=Web son 120 de 431, no 431.
            filas_linea = (
                sum(1 for fila_l in todas_p
                    if _pasa_filtros(fila_l, filtros_extra, perfil))
                if filtros_extra else len(todas_p)
            )
            texto += (
                f" La línea enseña las {_plural(filas_linea, 'fila', 'filas')} "
                f"de todo el rango"
                + (f" que pasan los filtros puestos, de las "
                   f"{_miles(total_salida)} de la salida"
                   if filtros_extra else "")
                + f"; el resumen mira "
                f"{_plural(len(indices_p), 'fila', 'filas')} del periodo puesto."
            )
        elif len(indices_p) == len(todas_p):
            texto += (
                f" La cifra sale de las {_plural(len(indices_p), 'fila', 'filas')} "
                "de la salida."
            )
        else:
            texto += (
                f" La cifra sale de {_plural(len(indices_p), 'fila', 'filas')} "
                f"de las {_miles(total_salida)} de la salida, con el filtro puesto."
            )
    return texto


def _mini_tendencia_indicador(
    salida: dict,
    perfil: dict,
    medida: str | None,
    agregacion: str,
    escala: float,
    filtros_extra: list[dict] | None,
    cache: dict,
) -> list[dict[str, Any]]:
    """Mini-tendencia E3A del indicador: últimos 12 periodos.

    Misma agregación y mismos filtros que la cifra grande (el
    periodo elegido no recorta la mini-tendencia: es el contexto
    de dónde viene la cifra). Un periodo sin valores es hueco
    (``valor: None``), nunca un cero inventado ni un puente.
    Sin columna temporal o con un solo periodo no hay mini:
    se devuelve vacío y el lienzo no pinta nada.
    """
    temporal = perfil.get("temporal")
    if not temporal:
        return []
    tipo_temporal = next(
        (c["tipo"] for c in perfil["columnas"] if c["nombre"] == temporal),
        "fecha",
    )
    tipo_medida = next(
        (c["tipo"] for c in perfil["columnas"] if c["nombre"] == medida),
        "numero",
    )
    granularidad = (perfil.get("rango_tiempo") or {}).get(
        "granularidad_comparacion"
    ) or "mes"
    fechas = cache.get("fechas", {}).get(temporal)
    numeros = cache.get("numeros", {}).get(medida) if medida else None
    grupos: dict[str, tuple] = {}
    for indice, fila in enumerate(salida.get("filas") or []):
        if filtros_extra and not _pasa_filtros(fila, filtros_extra, perfil):
            continue
        momento = (
            fechas[indice]
            if fechas is not None
            else _fecha(fila.get(temporal), tipo_temporal)
        )
        if momento is None:
            continue
        clave, etiqueta_p, inicio_p = _clave_periodo(momento, granularidad)
        if medida:
            peso = (
                numeros[indice]
                if numeros is not None
                else _numero(fila.get(medida), tipo_medida)
            )
        else:
            peso = 1.0
        _, acumulado, hay, _, cuantos, mayor, menor = grupos.get(
            clave, (etiqueta_p, 0.0, False, inicio_p, 0, None, None)
        )
        grupos[clave] = (
            etiqueta_p,
            acumulado + (peso if peso is not None else 0.0),
            hay or peso is not None,
            inicio_p,
            cuantos + (1 if peso is not None else 0),
            peso if mayor is None else max(mayor, peso)
            if peso is not None else mayor,
            peso if menor is None else min(menor, peso)
            if peso is not None else menor,
        )
    if len(grupos) < 2:
        return []
    ordenados = sorted(grupos.values(), key=lambda grupo: grupo[3])
    # Huecos entre el primero y el último también en la mini:
    # la línea se corta, no puentea (mismo criterio que tendencia).
    completos: list[tuple] = []
    por_inicio = {grupo[3]: grupo for grupo in ordenados}
    cursor, ultimo = ordenados[0][3], ordenados[-1][3]
    for _ in range(400):
        grupo = por_inicio.get(cursor)
        if grupo is None:
            _clave, etiqueta_p, _inicio = _clave_periodo(cursor, granularidad)
            completos.append((etiqueta_p, None))
        else:
            completos.append((
                grupo[0],
                _valor_agregado(
                    grupo[1], grupo[2], grupo[4], grupo[5], grupo[6],
                    agregacion, escala,
                ),
            ))
        if cursor >= ultimo:
            break
        cursor = _siguiente_periodo(cursor, granularidad)
    return [
        {"etiqueta": etiqueta_p, "valor": valor}
        for etiqueta_p, valor in completos[-12:]
    ]


def _calcular_pieza_arranque(
    pieza: dict,
    salida: dict,
    perfil: dict,
    seleccion_periodo: Any = None,
    filtros_extra: list[dict] | None = None,
    comparacion: dict | None = None,
) -> dict[str, Any]:
    """Datos reales de una pieza del arranque desde su receta.

    Si la salida no tiene filas guardadas completas, no se presenta un
    agregado de la muestra como total ni se compara contra la muestra
    (D1); un periodo sin valores se declara sin datos, no como cero
    medido (D2).
    """
    receta = (pieza.get("opciones") or {}).get("arranque") or {}
    rol = receta.get("rol")
    subtipo_forzado = receta.get("subtipo") if rol == "grafico_manual" else None
    if rol == "grafico_manual":
        # Catálogo manual (F2-19): cada subtipo nace de una receta
        # recalculable desde columnas compatibles, nunca de datos
        # de ejemplo. El productor es el mismo del arranque.
        rol = {
            "linea": "tendencia",
            "barras": "desglose",
            "anillo": "desglose",
            "mapa": "geo",
            "dispersion": "dispersion",
            "barras_apiladas": "barras_apiladas",
            "mapa_calor": "mapa_calor",
        }.get(str(subtipo_forzado), "desglose")
    filas, anteriores, sin_comparacion, indices, indices_ant = _filas_periodo(
        salida, perfil, seleccion_periodo
    )
    # Periodo sin filtros: base de la comparación con elegida
    # guardada, donde manda la comparación y no un filtro/cruce
    # de la propia columna comparada (G4 F3).
    indices_periodo = list(indices)
    if filtros_extra:
        # F3: categoría/rango/cruce recortan el periodo Y su anterior
        # con la misma regla, o la comparación mezclaría universos.
        todas = salida.get("filas") or []
        indices = [i for i in indices if _pasa_filtros(todas[i], filtros_extra, perfil)]
        indices_ant = [i for i in indices_ant if _pasa_filtros(todas[i], filtros_extra, perfil)]
        anteriores = [todas[i] for i in indices_ant]
        # «filas» es el universo filtrado, alineado con «indices»:
        # sin esto Filas contaba el periodo entero aunque hubiera
        # filtro de categoría/rango (QA 0.11.67, F2-3) y el desglose
        # leía filas[posicion] de otro universo.
        filas = [todas[i] for i in indices]
    medida = receta.get("medida") or perfil.get("medida_principal") or perfil.get("medida_media")
    tipo_medida = next((p["tipo"] for p in perfil["columnas"] if p["nombre"] == medida), "numero")
    perfil_medida = _perfil_columna(perfil, medida)
    agregacion = _agregacion_efectiva(perfil, medida, receta)
    escala = float(perfil_medida.get("escala_porcentaje") or 1)
    formato = _formato_efectivo(perfil, medida, receta, agregacion)
    decimales = (
        1
        if formato == "porcentaje"
        else 0
        if agregacion == "conteo"
        or (tipo_medida == "entero" and agregacion == "suma")
        else 2
    )
    # Comparación de la pieza (grupo 5): si la receta la fija, manda
    # sobre la comparación global del panel para esta pieza.
    comp_receta = receta.get("comparacion")
    modo_comp_receta = (
        comp_receta.get("modo")
        if isinstance(comp_receta, dict)
        and comp_receta.get("modo") in MODOS_COMPARACION_RECETA
        else None
    )
    if modo_comp_receta:
        comparacion = None
    cache = _cache_de(perfil)
    numeros_medida = cache.get("numeros", {}).get(medida) if medida else None

    def numeros_de(indices_: list[int], filas_: list[dict]) -> list[float]:
        if numeros_medida is not None:
            return [numeros_medida[i] for i in indices_ if numeros_medida[i] is not None]
        return [n for n in (_numero(f.get(medida), tipo_medida) for f in filas_) if n is not None]

    if rol in (
        "indicador_medida",
        "indicador_registros",
        "indicador_media",
        "indicador_maximo",
        "indicador_booleana",
        "indicador_distintos",
        "indicador_anio",
    ):
        # D1: con muestra guardada nunca se compara: el anterior
        # saldría de la muestra y el actual del total exacto.
        muestra = not perfil.get("completo", True)
        # Comparar con otra categoría (QA 0.11.67, F2-3): la cifra
        # grande NUNCA es el total que incluye a la categoría de
        # comparación. Si el filtro de esa columna trae elegidas,
        # la cifra es de las elegidas (sin la de comparación) frente
        # a la otra; si no trae ninguna, la cifra es del RESTO
        # (todo lo que no es esa categoría) frente a ella. Mismo
        # periodo y mismos demás filtros en los dos lados, y la
        # misma regla en TODOS los indicadores: el universo actual
        # se recorta aquí, antes de calcular valor y denominador.
        comp_categoria: dict[str, Any] | None = None
        if (
            comparacion
            and comparacion.get("modo") == "categoria"
            and comparacion.get("columna")
            and comparacion.get("valor") is not None
            and not muestra
        ):
            columna_comp = str(comparacion["columna"])
            valor_comp = comparacion["valor"]
            resto_filtros = [f for f in (filtros_extra or []) if f.get("columna") != columna_comp]
            todas_comp = salida.get("filas") or []
            # Base sin filtros de la propia columna: con elegida
            # guardada en la ventana manda la comparación en los
            # dos lados (G4 F3); sin ella, la regla de siempre.
            base_comp = [
                i for i in indices_periodo
                if not resto_filtros
                or _pasa_filtros(todas_comp[i], resto_filtros, perfil)
            ]
            tipo_lado, _propias = _lado_actual_comparacion(
                comparacion, filtros_extra)
            if tipo_lado == "misma":
                if comparacion.get("elegida") is not None:
                    indices = [
                        i for i in base_comp
                        if _pasa_filtros(
                            todas_comp[i],
                            [{"columna": columna_comp,
                              "valores": [valor_comp]}],
                            perfil,
                        )
                    ]
                    filas = [todas_comp[i] for i in indices]
                comp_categoria = {
                    "columna": columna_comp,
                    "valor": valor_comp,
                    "actual": f"{_nombre_llano(columna_comp)} = {valor_comp}",
                    "sin_comparacion": (
                        f"la categoría elegida ya es «{valor_comp}»: "
                        "elige otra para comparar, sin comparación"
                    ),
                }
            else:
                indices, actual_llano = _recorte_otra_categoria(
                    indices, salida, perfil, filtros_extra,
                    comparacion, indices_base=base_comp)
                filas = [todas_comp[i] for i in indices]
                comp_categoria = {
                    "columna": columna_comp,
                    "valor": valor_comp,
                    "actual": actual_llano,
                    "resto_filtros": resto_filtros,
                }
        denominador: str | None = None
        denominador_corto: str | None = None
        umbrales: tuple[float, float] | None = None
        direccion_semaforo = "mayor_mejor"
        titulo_visible: str | None = None
        sin_datos: str | None = None
        valor: float | None
        anterior: float | None
        if rol == "indicador_registros":
            # Con muestra guardada del almacén el conteo exacto es
            # el de la salida; pero en muestra de límite (G3 p.6)
            # ninguna cifra de la muestra es el total: cuenta las
            # filas de la muestra que se miran.
            if perfil.get("limite_modo") == "muestra":
                valor = float(len(filas))
            else:
                valor = (
                    float(perfil["num_filas"])
                    if muestra and not filtros_extra
                    else float(len(filas))
                )
            anterior = float(len(anteriores)) if anteriores and not muestra else None
            etiqueta, fmt, dec = (
                f"filas de la muestra de «{perfil['nombre']}»"
                if perfil.get("limite_modo") == "muestra"
                else f"filas de «{perfil['nombre']}»"), "numero", 0
            if muestra:
                sin_comparacion = (
                    "solo se guarda una muestra de las filas: sin comparación contra la muestra"
                )
        elif rol in ("indicador_media", "indicador_maximo", "indicador_medida"):
            # Una sola cuenta para suma/media/conteo/mayor/menor: la
            # agregación de la receta manda (grupo 5) y el rol
            # heredado solo pone el defecto. Huecos no son cero.
            if medida:
                presentes = numeros_de(indices, filas)
                antes = numeros_de(indices_ant, anteriores)
                def agregado(numeros: list[float]) -> float | None:
                    return _valor_agregado(
                        sum(numeros), bool(numeros), len(numeros),
                        max(numeros) if numeros else None,
                        min(numeros) if numeros else None,
                        agregacion, escala)
                valor = agregado(presentes)
                anterior = agregado(antes)
                etiqueta = {
                    "suma": f"suma de {_nombre_llano(medida)}",
                    "media": f"media de {_nombre_llano(medida)} por fila",
                    "porcentaje": f"media de {_nombre_llano(medida)} por fila",
                    "conteo": f"filas con valor de {_nombre_llano(medida)}",
                    "maximo": f"mayor {_nombre_llano(medida)} de una fila",
                    "minimo": f"menor {_nombre_llano(medida)} de una fila",
                }.get(agregacion, f"suma de {_nombre_llano(medida)}")
                fmt, dec = formato, decimales
                if agregacion in ("media", "porcentaje") and presentes:
                    denominador = (
                        f"Entre {len(presentes)} de "
                        f"{_plural(len(filas), 'fila', 'filas')} con valor; "
                        "huecos no son cero."
                    )
                    denominador_corto = (
                        f"Entre {len(presentes)} de "
                        f"{_plural(len(filas), 'fila', 'filas')} con valor."
                    )
                if valor is None:
                    sin_datos = (
                        f"sin valores de «{medida}» en el periodo: no es un cero"
                    )
                elif anteriores and anterior is None:
                    sin_comparacion = (
                        f"el periodo anterior no tiene valores de «{medida}»: "
                        "sin comparación"
                    )
            else:
                valor = float(len(filas))
                anterior = float(len(anteriores)) if anteriores else None
                etiqueta, fmt, dec = "filas", "numero", 0
        elif rol == "indicador_booleana":
            columna = receta.get("columna")
            cache_b = cache.get("booleanos", {}).get(columna)

            def booleanos_de(indices_: list[int], filas_: list[dict]) -> list[bool]:
                if cache_b is not None:
                    return [cache_b[i] for i in indices_ if cache_b[i] is not None]
                return [b for b in (_booleano(f.get(columna)) for f in filas_) if b is not None]

            booleanos = booleanos_de(indices, filas)
            antes = booleanos_de(indices_ant, anteriores)
            valor = 100 * sum(booleanos) / len(booleanos) if booleanos else None
            anterior = 100 * sum(antes) / len(antes) if antes else None
            etiqueta, fmt, dec = f"filas con {_nombre_llano(columna)} en sí", "porcentaje", 1
            if booleanos:
                # Proporción con semáforo (bloque 1), con los
                # umbrales declarados en la propia pieza. Si el sí
                # es lo malo (devuelto, error…), menor es mejor:
                # 90 % devuelto nunca es verde (D8).
                direccion_semaforo = str(
                    _perfil_columna(perfil, columna).get("direccion") or "mayor_mejor"
                )
                if direccion_semaforo == "menor_mejor":
                    umbrales = (20.0, 50.0)
                    texto_umbrales = "verde hasta el 20 %, ámbar hasta el 50 %"
                else:
                    umbrales = (80.0, 50.0)
                    texto_umbrales = "verde desde el 80 %, ámbar desde el 50 %"
                denominador = (
                    f"{sum(booleanos)} de {_plural(len(booleanos), 'fila', 'filas')} "
                    f"en sí · {texto_umbrales}."
                )
                denominador_corto = (
                    f"{sum(booleanos)}/{len(booleanos)} en sí · "
                    + ("verde hasta 20 %, ámbar hasta 50 %."
                       if direccion_semaforo == "menor_mejor"
                       else "verde ≥80 %, ámbar ≥50 %.")
                )
            if valor is None:
                sin_datos = f"sin valores de «{columna}» en el periodo: no es un cero"
            elif anteriores and anterior is None:
                sin_comparacion = (
                    f"el periodo anterior no tiene valores de «{columna}»: sin comparación"
                )
        elif rol == "indicador_distintos":
            columna = receta.get("columna")
            valores_col = cache.get("valores", {}).get(columna)

            def distintos_de(indices_: list[int], filas_: list[dict]) -> float:
                if valores_col is not None:
                    return float(
                        len(
                            {
                                valores_col[i]
                                if isinstance(valores_col[i], str | int | float | bool)
                                else repr(valores_col[i])
                                for i in indices_
                                if not es_vacio(valores_col[i])
                            }
                        )
                    )
                return float(
                    len({repr(f.get(columna)) for f in filas_ if not es_vacio(f.get(columna))})
                )

            valor = distintos_de(indices, filas) if filas else None
            anterior = distintos_de(indices_ant, anteriores) if anteriores else None
            etiqueta, fmt, dec = f"valores distintos de {_nombre_llano(columna)}", "numero", 0
            if perfil.get("limite_modo") == "agregar":
                # G3 p.5: al agregar, la columna que no forma grupo
                # (cliente) va vacía en cada grupo y contar sus
                # valores daba 0, contra lo declarado («cuentan
                # grupos»). Cuenta los grupos del recorte mirado;
                # si la columna sí forma grupo (provincia), sus
                # valores distintos reales se conservan.
                if filas and all(es_vacio(f.get(columna)) for f in filas):
                    valor = float(len(filas))
                    etiqueta = (
                        "grupos tras agregar, no valores distintos de "
                        f"{_nombre_llano(columna)}")
                if anteriores and all(
                        es_vacio(f.get(columna)) for f in anteriores):
                    anterior = float(len(anteriores))
            if not filas:
                sin_datos = "sin filas en el periodo: no es un cero"
        elif rol == "indicador_anio":
            columna = receta.get("columna") or medida
            cache_anio = cache.get("numeros", {}).get(columna)
            presentes_anio = (
                [cache_anio[i] for i in indices if cache_anio[i] is not None]
                if cache_anio is not None
                else []
            )
            antes_anio = (
                [cache_anio[i] for i in indices_ant if cache_anio[i] is not None]
                if cache_anio is not None
                else []
            )
            valor = max(presentes_anio) if presentes_anio else None
            anterior = max(antes_anio) if antes_anio else None
            etiqueta, fmt, dec = (f"{_nombre_llano(columna)} más reciente", "numero", 0)
            if valor is None:
                sin_datos = f"sin valores de «{columna}» en el periodo: no es un cero"
        if muestra and rol != "indicador_registros" and modo_comp_receta != "objetivo":
            anterior = None
            if modo_comp_receta != "ninguna":
                sin_comparacion = (
                    "solo se guarda una muestra de las filas: sin comparación contra la muestra"
                )
        if sin_datos is not None or valor is None:
            return _sin_datos_indicador(etiqueta, sin_datos or "sin datos en el periodo")
        etiqueta_comparacion = None
        if modo_comp_receta == "ninguna":
            anterior = None
            sin_comparacion = "sin comparación, elegido en «Modificar»"
            etiqueta_comparacion = sin_comparacion
        elif modo_comp_receta == "objetivo":
            try:
                anterior = float(comp_receta.get("objetivo"))
            except (TypeError, ValueError):
                anterior = None
            if anterior is not None:
                sin_comparacion = None
                etiqueta_comparacion = "frente al objetivo " + formatear_valor_indicador(
                    anterior, fmt, "EUR" if fmt == "moneda" else None, dec
                )
            else:
                sin_comparacion = "objetivo sin cifra en «Modificar»: sin comparación"
        elif comparacion and comparacion.get("modo") == "objetivo" and rol == "indicador_medida":
            # Real contra objetivo en un gesto (Bloque 5): el objetivo
            # lo pone la persona; sin objetivo no se inventa ninguno.
            try:
                anterior = float(comparacion.get("objetivo"))
            except (TypeError, ValueError):
                anterior = None
            if anterior is not None:
                sin_comparacion = None
                etiqueta_comparacion = "frente al objetivo " + formatear_valor_indicador(
                    anterior, fmt, "EUR" if fmt == "moneda" else None, dec
                )
        elif comp_categoria is not None:
            columna_comp = comp_categoria["columna"]
            valor_comp = comp_categoria["valor"]
            if comp_categoria.get("sin_comparacion"):
                anterior = None
                sin_comparacion = comp_categoria["sin_comparacion"]
            else:
                otra = calcular_pieza_arranque(
                    pieza,
                    salida,
                    perfil,
                    seleccion_periodo,
                    filtros_extra=[
                        *comp_categoria["resto_filtros"],
                        {"columna": columna_comp, "valores": [valor_comp]},
                    ],
                    comparacion=None,
                )
                anterior = otra.get("valor")
                if anterior is not None:
                    sin_comparacion = None
                    etiqueta_comparacion = (
                        f"{comp_categoria['actual']} frente a "
                        f"{_nombre_llano(columna_comp)} = {valor_comp} "
                        "(mismo periodo)"
                    )
                else:
                    sin_comparacion = (
                        f"{comp_categoria['actual']} sin comparación: "
                        f"«{_nombre_llano(columna_comp)} = {valor_comp}» "
                        "no tiene valores en el periodo"
                    )
            # La cifra grande dice de quién es, no solo contra quién:
            # sin esto «Total de importe» parecía el total entero.
            nota_actual = f"Cifra de {comp_categoria['actual']}."
            denominador = f"{nota_actual} {denominador}" if denominador else nota_actual
            denominador_corto = (
                f"{nota_actual} {denominador_corto}" if denominador_corto else nota_actual
            )
        hay_comparacion = anterior is not None
        producida = producir_indicador(
            pieza["id"],
            pieza["titulo"],
            valor,
            formato=fmt,
            decimales=dec,
            etiqueta=etiqueta,
            valor_anterior=anterior,
            etiqueta_comparacion=(
                etiqueta_comparacion
                or (
                    "frente al tramo equivalente del periodo anterior"
                    if hay_comparacion
                    and _aviso_periodo_parcial(perfil, seleccion_periodo)
                    else "frente al periodo anterior"
                    if hay_comparacion
                    else (sin_comparacion or "sin periodo anterior con el que comparar")
                )
            ),
            umbral_ambar=umbrales[0] if umbrales else None,
            umbral_rojo=umbrales[1] if umbrales else None,
            direccion_semaforo=direccion_semaforo,
            posicion=pieza["posicion"],
            opciones=pieza.get("opciones") or {},
        )
        parcial = _aviso_periodo_parcial(perfil, seleccion_periodo)
        if parcial:
            # Frase completa y visible (parcial QA grupo 6): semana
            # y año no dependían de que hubiera caída ni de la
            # cobertura para poder leerse; el corto truncado con
            # ellipsis no dejaba verificar la concordancia.
            denominador = f"{denominador} {parcial}" if denominador else parcial
            parcial_corto = _aviso_periodo_parcial_corto(perfil, seleccion_periodo)
            denominador_corto = (
                f"{denominador_corto} {parcial_corto}"
                if denominador_corto and parcial_corto else parcial_corto or denominador_corto
            )
            producida["datos"]["avisos"] = [parcial]
        if anterior is not None and anterior <= 0 and valor != anterior:
            nota_signo = "Sin % de variación: el valor anterior era cero o negativo."
            denominador = f"{denominador} {nota_signo}" if denominador else nota_signo
            denominador_corto = (
                f"{denominador_corto} Sin %: el anterior era cero o negativo."
                if denominador_corto else "Sin %: el anterior era cero o negativo."
            )
        # Extremo acotado: solo indicadores que agregan la medida
        # y solo si el extremo está en el periodo mirado; el
        # % pagado no hereda el aviso de importe (F2-8).
        texto_ext_ind = (
            _texto_extremos_en(perfil_medida, numeros_de(indices, filas))
            if rol in ("indicador_medida", "indicador_media", "indicador_maximo")
            and medida else None
        )
        if texto_ext_ind:
            denominador = f"{texto_ext_ind} {denominador}" if denominador else texto_ext_ind
            extremo_corto = _extremo_corto(texto_ext_ind)
            denominador_corto = (
                f"{extremo_corto} {denominador_corto}"
                if denominador_corto else extremo_corto
            )
            producida["datos"]["avisos"] = [texto_ext_ind, *(producida["datos"].get("avisos") or [])]
        if denominador:
            producida["datos"]["resumen"] = denominador
            if denominador_corto and denominador_corto != denominador:
                producida["datos"].setdefault("extras", {})["resumen_corto"] = (
                    denominador_corto
                )
        if titulo_visible:
            producida["datos"].setdefault("extras", {})["titulo_visible"] = titulo_visible
        if rol == "indicador_anio":
            # Un año no lleva separador de miles: 2026, no 2.026.
            producida["datos"]["valor_formateado"] = str(int(valor))
            if producida["datos"]["comparacion"]["variacion_formateada"]:
                variacion = producida["datos"]["comparacion"]["variacion_absoluta"]
                producida["datos"]["comparacion"]["variacion_formateada"] = (
                    f"{variacion:+.0f} años" if variacion else "0 años"
                )
        if sin_comparacion and "ya no existe" in sin_comparacion:
            producida["datos"]["avisos"] = [sin_comparacion]
        # E3A (Angel 2026-12-17): delta + % + mini-tendencia y
        # palabra mejor/peor además de flecha y color. La
        # dirección viaja en extras (el contrato no cambia) y la
        # mini sale de los mismos filtros que la cifra.
        extras_ind = producida["datos"].setdefault("extras", {})
        extras_ind["direccion_comparacion"] = direccion_semaforo
        if rol in ("indicador_medida", "indicador_registros",
                   "indicador_media", "indicador_maximo"):
            mini = _mini_tendencia_indicador(
                salida, perfil,
                medida if rol != "indicador_registros" else None,
                agregacion if rol != "indicador_registros" else "suma",
                escala, filtros_extra, cache,
            )
            if mini:
                extras_ind["mini_tendencia"] = mini
        return producida["datos"]
    if rol == "tendencia":
        temporal = perfil["temporal"]
        tipo_temporal = next(p["tipo"] for p in perfil["columnas"] if p["nombre"] == temporal)
        granularidad = (perfil.get("rango_tiempo") or {}).get("granularidad") or "mes"
        clave_cache = (
            "tendencia",
            medida,
            agregacion,
            granularidad,
            repr(sorted(repr(f) for f in filtros_extra or [])),
        )
        if clave_cache in cache:
            ordenados = cache[clave_cache]
        else:
            fechas = cache.get("fechas", {}).get(temporal)
            # (etiqueta, suma, hay_valor, inicio): un periodo con
            # filas pero sin valores es hueco (None), no cero
            # medido (D2). Y un periodo sin filas entre dos con
            # filas también es hueco nulo (re-QA final4, D4): la
            # línea no puentea dic→feb fingiendo continuidad.
            grupos: dict[str, tuple] = {}
            for indice, fila in enumerate(salida.get("filas") or []):
                if filtros_extra and not _pasa_filtros(fila, filtros_extra, perfil):
                    continue
                momento = (
                    fechas[indice]
                    if fechas is not None
                    else _fecha(fila.get(temporal), tipo_temporal)
                )
                if momento is None:
                    continue
                clave, etiqueta_p, inicio_p = _clave_periodo(momento, granularidad)
                if medida:
                    peso = (
                        numeros_medida[indice]
                        if numeros_medida is not None
                        else _numero(fila.get(medida), tipo_medida)
                    )
                else:
                    peso = 1.0
                _, acumulado, hay, _, cuantos, mayor, menor = grupos.get(
                    clave, (etiqueta_p, 0.0, False, inicio_p, 0, None, None)
                )
                # Con medida, una fila sin valor no suma nada (nunca 1):
                # el total de la tendencia cuadra con el indicador.
                # Nota/% se promedia por periodo, nunca se suma (D5).
                grupos[clave] = (
                    etiqueta_p,
                    acumulado + (peso if peso is not None else 0.0),
                    hay or peso is not None,
                    inicio_p,
                    cuantos + (1 if peso is not None else 0),
                    peso if mayor is None else max(mayor, peso)
                    if peso is not None else mayor,
                    peso if menor is None else min(menor, peso)
                    if peso is not None else menor,
                )
            ordenados = []
            if grupos:
                inicios = sorted(grupo[3] for grupo in grupos.values())
                agregacion_grupos = agregacion
                cursor, ultimo = inicios[0], inicios[-1]
                # Tope de seguridad: la granularidad ya acota el
                # rango (hora ≤2 días, mes ≤5 años…), pero un dato
                # raro no debe generar miles de cubetas.
                for _ in range(400):
                    clave, etiqueta_p, _ = _clave_periodo(cursor, granularidad)
                    grupo = grupos.get(clave)
                    if grupo and grupo[2]:
                        valor_p = _valor_agregado(
                            grupo[1], grupo[2], grupo[4], grupo[5], grupo[6],
                            agregacion_grupos, escala)
                    else:
                        valor_p = None
                    ordenados.append((etiqueta_p, valor_p))
                    if cursor >= ultimo:
                        break
                    cursor = _siguiente_periodo(cursor, granularidad)
            # Sin recorte silencioso (D7): 60 meses entran y 60
            # puntos salen. Solo el tope de seguridad de cubetas
            # recorta, y entonces el resumen lo declara.
            cache[clave_cache] = ordenados
        nombre_y = _nombre_agregado(medida, agregacion)
        datos = _datos_grafico(
            "linea",
            temporal,
            nombre_y,
            [
                {"x": etiqueta_p, "y": valor, "serie": None, "extras": {}}
                for etiqueta_p, valor in ordenados
            ],
            [{temporal: etiqueta_p, nombre_y: valor} for etiqueta_p, valor in ordenados],
        )
        # D8: la tendencia enseña todo el rango y lo declara en la
        # pieza; el filtro de periodo no la recorta en silencio.
        rango = perfil.get("rango_tiempo") or {}
        # Un solo día por horas se dice en llano (D21′): no hay
        # rango de fechas que recorrer ni anterior que comparar.
        unico_dia_horas = (
            len(perfil.get("periodos") or []) == 1
            and rango.get("granularidad_comparacion") == "dia"
            and granularidad == "hora"
        )
        if rango.get("desde"):
            desde = str(rango["desde"])[:10]
            hasta = str(rango.get("hasta"))[:10]
            recorte = "solo filas que pasan los filtros puestos; " if filtros_extra else ""
            if unico_dia_horas:
                datos["resumen"] = (
                    f"El único día de datos "
                    f"({desde[8:]}/{desde[5:7]}/{desde[:4]}), por horas: "
                    f"{recorte}sin día anterior con el que comparar."
                )
            else:
                datos["resumen"] = (
                    f"Todo el rango ({desde[8:]}/{desde[5:7]}/{desde[:4]} a "
                    f"{hasta[8:]}/{hasta[5:7]}/{hasta[:4]}): {recorte}"
                    "el filtro de periodo no recorta la tendencia."
                )
        else:
            datos["resumen"] = (
                "Todo el rango: "
                + ("solo filas que pasan los filtros puestos; " if filtros_extra else "")
                + "el filtro de periodo no recorta la tendencia."
            )
        datos.setdefault("extras", {})["formato_y"] = formato
        datos["extras"]["puntos"] = len(ordenados)
        # La tendencia mira todo el rango con los filtros puestos:
        # el extremo se anuncia solo si pasa esos filtros.
        if medida and numeros_medida is not None:
            valores_tend = (
                numeros_medida[i]
                for i, fila_t in enumerate(salida.get("filas") or [])
                if not filtros_extra or _pasa_filtros(fila_t, filtros_extra, perfil)
            )
        elif medida:
            valores_tend = (
                _numero(fila_t.get(medida), tipo_medida)
                for fila_t in salida.get("filas") or []
                if not filtros_extra or _pasa_filtros(fila_t, filtros_extra, perfil)
            )
        else:
            valores_tend = ()
        texto_ext_tend = _texto_extremos_en(perfil_medida, valores_tend) if medida else None
        if texto_ext_tend:
            datos["resumen"] = f"{texto_ext_tend} {datos['resumen']}"
            datos["avisos"] = [texto_ext_tend, *(datos.get("avisos") or [])]
        parcial_tend = _aviso_periodo_parcial(perfil, seleccion_periodo)
        if parcial_tend and parcial_tend not in datos["resumen"]:
            # La tendencia pinta su resumen entero (sin ellipsis):
            # ahí la frase de semana/año se lee y se verifica.
            datos["resumen"] += f" {parcial_tend}"
            if parcial_tend not in (datos.get("avisos") or []):
                datos["avisos"] = [*(datos.get("avisos") or []), parcial_tend]
        # Primera cubeta parcial (QA entera 0.11.101, F2-5): la
        # semana del 15/06 con datos desde el 20/06 no es una
        # subida al arrancar; se declara en el resumen.
        primera_parcial = None
        if rango.get("desde") and not rango.get("foto_periodica"):
            try:
                desde_dt = datetime.fromisoformat(str(rango["desde"]))
                _c, etiqueta_primera, inicio_primera = _clave_periodo(
                    desde_dt, granularidad
                )
                if desde_dt.date() > inicio_primera.date():
                    primera_parcial = (
                        f"Primera cubeta parcial ({etiqueta_primera}): "
                        f"los datos empiezan el {desde_dt.strftime('%d/%m/%Y')}."
                    )
            except ValueError:
                primera_parcial = None
        if primera_parcial:
            datos["resumen"] += f" {primera_parcial}"
        corto_tend = [
            _extremo_corto(texto_ext_tend),
            "Primera cubeta parcial." if primera_parcial else None,
            (
                "El único día de datos, por horas"
                + (" con los filtros puestos" if filtros_extra else "")
                + "; sin día anterior."
            ) if unico_dia_horas else (
                "Todo el rango"
                + (" con los filtros puestos" if filtros_extra else "")
                + "; el periodo no la recorta."
            ),
            _aviso_periodo_parcial_corto(perfil, seleccion_periodo),
        ]
        huecos = [etiqueta_p for etiqueta_p, valor in ordenados if valor is None]
        if huecos:
            # Aviso con nombre (D4): qué periodo falta y que la
            # línea se corta ahí, no puentea el hueco.
            nombrados = ", ".join(huecos[:4]) + (
                f" y {len(huecos) - 4} más" if len(huecos) > 4 else ""
            )
            datos["resumen"] += (
                f" Sin filas o sin valores en {nombrados}: hueco en la "
                "línea, no cero ni puente entre periodos."
            )
            datos["avisos"] = [datos["resumen"]]
            datos.setdefault("extras", {})["huecos"] = huecos
            corto_tend.append(f"Hueco en {nombrados}: no es cero.")
        nota_alcance = _nota_alcance_comparacion(comparacion)
        if nota_alcance:
            # Punto 11 G4 F3: la línea sigue en el total de todo
            # el rango mientras el indicador dice resto/elegida;
            # se declara en el resumen visible, no solo en la
            # procedencia.
            datos["resumen"] += f" {nota_alcance}"
            corto_tend.append(_NOTA_ALCANCE_CORTA)
        datos.setdefault("extras", {})["resumen_corto"] = " ".join(
            parte for parte in corto_tend if parte
        )
        return datos
    if rol in ("barras_apiladas", "mapa_calor"):
        columna = receta.get("columna")
        columna2 = receta.get("columna2")
        valores_col = cache.get("valores", {}).get(columna)
        valores_col2 = cache.get("valores", {}).get(columna2)
        celdas: dict[tuple[str, str], tuple] = {}
        for posicion, indice in enumerate(indices):
            v1 = valores_col[indice] if valores_col is not None else filas[posicion].get(columna)
            v2 = valores_col2[indice] if valores_col2 is not None else filas[posicion].get(columna2)
            clave1 = f"sin {_nombre_llano(columna)}" if es_vacio(v1) else str(v1)
            clave2 = f"sin {_nombre_llano(columna2)}" if es_vacio(v2) else str(v2)
            peso = (
                (
                    numeros_medida[indice]
                    if numeros_medida is not None
                    else _numero(filas[posicion].get(medida), tipo_medida)
                )
                if medida
                else 1.0
            )
            acumulado, hay, cuantos, mayor, menor = celdas.get(
                (clave1, clave2), (0.0, False, 0, None, None))
            celdas[(clave1, clave2)] = (
                acumulado + (peso if peso is not None else 0.0),
                hay or peso is not None,
                cuantos + (1 if peso is not None else 0),
                peso if mayor is None else max(mayor, peso)
                if peso is not None else mayor,
                peso if menor is None else min(menor, peso)
                if peso is not None else menor,
            )

        def valor_celda(clave: tuple[str, str]) -> float | None:
            acumulado, hay, cuantos, mayor, menor = celdas[clave]
            return _valor_agregado(acumulado, hay, cuantos, mayor, menor,
                                   agregacion, escala)

        totales_x: dict[str, float] = {}
        totales_serie: dict[str, float] = {}
        for (c1, c2), _v in celdas.items():
            valor = valor_celda((c1, c2)) or 0.0
            totales_x[c1] = totales_x.get(c1, 0.0) + abs(valor)
            totales_serie[c2] = totales_serie.get(c2, 0.0) + abs(valor)
        xs = [c for c, _ in sorted(totales_x.items(), key=lambda kv: -kv[1])[:20]]
        series = [c for c, _ in sorted(totales_serie.items(), key=lambda kv: -kv[1])[:12]]
        recorte = len(totales_x) > len(xs) or len(totales_serie) > len(series)
        nombre_y = _nombre_agregado(medida, agregacion)
        # Corrección 6 F8 G4 p.6: el gráfico enseña 20×12, pero el
        # resumen (mayor/menor y empates) y la tabla exacta miran
        # TODAS las combinaciones reales. Antes concluían sobre lo
        # enseñado: con 20 combinaciones provincia×municipio se
        # enseñaban 12 y el «menor» escondía la provincia entera
        # que quedaba fuera. La tabla completa se acota a 5.000
        # filas con corte declarado y cómo ver el resto.
        orden_x = {c: i for i, (c, _t) in enumerate(
            sorted(totales_x.items(), key=lambda kv: -kv[1]))}
        orden_serie = {c: i for i, (c, _t) in enumerate(
            sorted(totales_serie.items(), key=lambda kv: -kv[1]))}
        todas_celdas = sorted(
            ((c1, c2, valor_celda((c1, c2))) for (c1, c2) in celdas),
            key=lambda celda: (orden_x[celda[0]], orden_serie[celda[1]]))
        con_valor = [celda for celda in todas_celdas
                     if celda[2] is not None]
        total_combinaciones = len(todas_celdas)
        ensenadas = sum(1 for c1 in xs for c2 in series
                        if (c1, c2) in celdas)
        corte_tabla = total_combinaciones > 5000
        filas_tabla = todas_celdas[:5000]

        def _extremo_combinaciones(es_mayor: bool) -> dict | None:
            if not con_valor:
                return None
            valor = (max if es_mayor else min)(
                celda[2] for celda in con_valor)
            return {"valor": valor,
                    "nombres": [[c1, c2] for c1, c2, v in con_valor
                                if v == valor]}

        combinaciones = {
            "total": total_combinaciones,
            "ensenadas": ensenadas,
            "mayor": _extremo_combinaciones(True),
            "menor": _extremo_combinaciones(False),
            "tabla_filas": len(filas_tabla),
            "tabla_corte": corte_tabla,
        }

        def _nota_combinaciones() -> str:
            if not recorte and not corte_tabla:
                return ""
            # Corrección 7 F8 G4 p.6: el parentético dice las
            # cuentas reales de esta configuración (provincia
            # tiene 4 categorías: «las 20 categorías» era falso).
            nota = (
                f" Se enseñan {_miles(ensenadas)} de "
                f"{_miles(total_combinaciones)} combinaciones de "
                f"{_nombre_llano(columna)} × "
                f"{_nombre_llano(columna2)} en el gráfico (las "
                f"{_miles(len(xs))} categorías de "
                f"«{_nombre_llano(columna)}» y {_miles(len(series))} "
                f"series de «{_nombre_llano(columna2)}» que más "
                f"pesan, de {_miles(len(totales_x))} y "
                f"{_miles(len(totales_serie))} en total); el mayor y "
                "el menor del resumen miran las "
                f"{_miles(total_combinaciones)} combinaciones "
                "reales, y ")
            if corte_tabla:
                nota += (
                    "la tabla exacta enseña las primeras 5.000 de "
                    f"{_miles(total_combinaciones)}; el resto se ve "
                    "exportando los datos del detalle filtrado "
                    "desde «Exportar».")
            else:
                nota += (
                    "la tabla exacta trae las "
                    f"{_miles(total_combinaciones)}.")
            return nota
        if rol == "mapa_calor":
            puntos_calor = []
            for c1 in xs:
                for c2 in series:
                    if (c1, c2) in celdas:
                        valor = valor_celda((c1, c2))
                        puntos_calor.append(
                            {
                                "x": c1,
                                "y": c2,
                                "serie": None,
                                "extras": {"valor": valor},
                            }
                        )
            datos_calor = _datos_grafico(
                "mapa_calor",
                str(columna),
                str(columna2),
                puntos_calor,
                [
                    {str(columna): c1, str(columna2): c2, nombre_y: valor}
                    for c1, c2, valor in filas_tabla
                ],
            )
            datos_calor["resumen"] = (
                f"{nombre_y} por {_nombre_llano(columna)} y "
                f"{_nombre_llano(columna2)}: el color es la cifra."
                + _nota_combinaciones()
            )
            datos_calor["tabla_exacta"]["columnas"] = [
                {"nombre": str(columna), "tipo": "texto"},
                {"nombre": str(columna2), "tipo": "texto"},
                {"nombre": nombre_y, "tipo": "numero"},
            ]
            datos_calor.setdefault("extras", {})["formato_y"] = formato
            datos_calor["extras"]["combinaciones"] = combinaciones
            nota_alcance = _nota_alcance_comparacion(comparacion)
            if nota_alcance:
                datos_calor["resumen"] += f" {nota_alcance}"
                datos_calor["extras"]["resumen_corto"] = (
                    _NOTA_ALCANCE_CORTA)
            return datos_calor
        puntos_apiladas = []
        for c1 in xs:
            for c2 in series:
                if (c1, c2) in celdas:
                    puntos_apiladas.append(
                        {
                            "x": c1,
                            "y": valor_celda((c1, c2)),
                            "serie": c2,
                            "extras": {},
                        }
                    )
        datos_apiladas = _datos_grafico(
            "barras_apiladas",
            str(columna),
            nombre_y,
            puntos_apiladas,
            [
                {str(columna): c1, str(columna2): c2,
                 nombre_y: valor}
                for c1, c2, valor in filas_tabla
            ],
        )
        datos_apiladas["resumen"] = (
            f"Composición de {_nombre_llano(columna)} por "
            f"{_nombre_llano(columna2)}."
            + _nota_combinaciones()
        )
        # Corrección 8 F8 G4 p.6: la segunda columna se titula
        # con su columna real (municipio), no «Serie», igual que
        # calor y que el resumen/HTML (provincia · municipio).
        datos_apiladas["tabla_exacta"]["columnas"] = [
            {"nombre": str(columna), "tipo": "texto"},
            {"nombre": str(columna2), "tipo": "texto"},
            {"nombre": nombre_y, "tipo": "numero"},
        ]
        datos_apiladas.setdefault("extras", {})["formato_y"] = formato
        datos_apiladas["extras"]["combinaciones"] = combinaciones
        nota_alcance = _nota_alcance_comparacion(comparacion)
        if nota_alcance:
            datos_apiladas["resumen"] += f" {nota_alcance}"
            datos_apiladas["extras"]["resumen_corto"] = (
                _NOTA_ALCANCE_CORTA)
        return datos_apiladas
    if rol in ("desglose", "segunda_dimension", "geo", "booleana_grafico"):
        columna = receta.get("columna")
        valores_col = cache.get("valores", {}).get(columna)
        # (suma, hay_valor) por categoría: categoría con filas pero
        # sin valores de la medida = hueco, no 0 (D2).
        reparto: dict[str, tuple] = {}
        # Cubo «sin <columna>» (re-QA final3, punto 7): las filas
        # sin valor en la dimensión no se omiten en silencio; su
        # suma entra en el reparto y el total cuadra con el
        # indicador (antes 120/590 quedaban ocultos y el % salía
        # sobre el subtotal).
        etiqueta_sin = f"sin {_nombre_llano(columna)}"
        filas_sin = 0
        for posicion, indice in enumerate(indices):
            valor = valores_col[indice] if valores_col is not None else filas[posicion].get(columna)
            if es_vacio(valor):
                valor = etiqueta_sin
                filas_sin += 1
            if medida:
                peso = (
                    numeros_medida[indice]
                    if numeros_medida is not None
                    else _numero(filas[posicion].get(medida), tipo_medida)
                )
            else:
                peso = 1.0
            acumulado, hay, cuantos, mayor, menor = reparto.get(
                str(valor), (0.0, False, 0, None, None))
            reparto[str(valor)] = (
                acumulado + (peso if peso is not None else 0.0),
                hay or peso is not None,
                cuantos + (1 if peso is not None else 0),
                peso if mayor is None else max(mayor, peso)
                if peso is not None else mayor,
                peso if menor is None else min(menor, peso)
                if peso is not None else menor,
            )

        def valor_categoria(nombre_cat: str) -> float | None:
            acumulado, hay, cuantos, mayor, menor = reparto[nombre_cat]
            return _valor_agregado(acumulado, hay, cuantos, mayor, menor,
                                   agregacion, escala)

        ordenado = sorted(
            ((nombre, valor_categoria(nombre)) for nombre in reparto),
            key=lambda par: (par[1] is None, -(par[1] or 0.0)),
        )
        cardinalidad = len(ordenado)
        # La cardinalidad que manda es la de la columna entera, no
        # la del periodo filtrado: 35 productos son top 10 con
        # «otros» en barras aunque el último mes solo traiga 17, y
        # nunca un anillo de más de 6 (bloques 1 y 4; QA final F2).
        cardinalidad_total = next(
            (p["cardinalidad"] for p in perfil["columnas"] if p["nombre"] == columna),
            cardinalidad,
        )
        top10_otros = cardinalidad_total > 20 or cardinalidad > 20
        # D10 re-QA 0.11.103: categorías de la salida ausentes de
        # lo mirado (Tienda/Teléfono en el último periodo de
        # 100k) se declaran sin datos, no desaparecen. En top 10
        # el resumen ya cuenta los valores en total y en este
        # periodo; aquí se nombran cuando la lista es legible.
        ausentes: list[str] = []
        if not top10_otros and rol != "geo" and valores_col is not None:
            presentes = set(reparto)
            vistos_ausentes: set[str] = set()
            for valor_total in valores_col:
                if es_vacio(valor_total):
                    continue
                nombre_total = str(valor_total)
                if nombre_total not in presentes and nombre_total not in vistos_ausentes:
                    vistos_ausentes.add(nombre_total)
                    ausentes.append(nombre_total)
            ausentes.sort()
        texto_ausentes = None
        if ausentes:
            if len(ausentes) <= 6:
                lista_ausentes = (
                    ", ".join(ausentes[:-1]) + " y " + ausentes[-1]
                    if len(ausentes) > 1
                    else ausentes[0]
                )
                texto_ausentes = (
                    f"{lista_ausentes}: sin datos con el filtro puesto."
                )
            else:
                texto_ausentes = (
                    f"{len(ausentes)} categorías más sin datos "
                    "con el filtro puesto."
                )
        # «Sin valor» no ocupa plaza del top 10 (re-QA final4, D3):
        # se nombran los 10 valores con nombre que más pesan, el
        # cubo sin valor va aparte y «Otros» recoge el resto con
        # nombre. Antes nombraba 9 + sin-valor diciendo «Top 10».
        nombrados = [par for par in ordenado if not (filas_sin and par[0] == etiqueta_sin)]
        cubo_sin = [par for par in ordenado if filas_sin and par[0] == etiqueta_sin]
        hay_otros = top10_otros and len(nombrados) > 10
        if top10_otros:
            principales = sorted(
                nombrados[:10] + cubo_sin,
                key=lambda par: (par[1] is None, -(par[1] or 0.0)),
            )
            resto_nombres = [nombre for nombre, _v in nombrados[10:]]
            resto_grupos = [reparto[n] for n in resto_nombres]
            mayores = [g[3] for g in resto_grupos if g[3] is not None]
            menores = [g[4] for g in resto_grupos if g[4] is not None]
            valor_otros = _valor_agregado(
                sum(g[0] for g in resto_grupos),
                any(g[1] for g in resto_grupos),
                sum(g[2] for g in resto_grupos),
                max(mayores) if mayores else None,
                min(menores) if menores else None,
                agregacion, escala)
            # «Otros» siempre al final (QA 0.11.66, F2-5): es el
            # resto agrupado, no una categoría; primero por ser el
            # mayor rompía la lectura de barras ordenadas.
            ordenado = principales + ([("Otros", valor_otros)] if hay_otros else [])
        con_valor = [v for _, v in ordenado if v is not None]
        if subtipo_forzado == "barras":
            tipo_grafico = "barras"
        elif subtipo_forzado == "anillo" and not (
            2 <= len(ordenado) <= 6
            and all(v is not None and v >= 0 for v in con_valor)
            and len(con_valor) == len(ordenado)
            and sum(con_valor) > 0
        ):
            # Anillo solo 2-6 parte del todo (bloque 4): si el
            # filtro lo rompe, barras y se dice, no tarta engañosa.
            tipo_grafico = "barras"
        elif subtipo_forzado == "anillo":
            tipo_grafico = "anillo"
        elif rol == "geo" or _perfil_columna(perfil, columna).get("rol") == "geografica":
            # Lo geográfico pide mapa (bloque 1): la pieza es de
            # mapa y el lienzo la pinta en barras ordenadas con
            # cifras mientras no haya productor geográfico, sin
            # fingir un mapa que no existe.
            tipo_grafico = "mapa"
        elif (
            agregacion in ("suma", "conteo")
            # Nombres largos en anillo: la leyenda envuelve cada
            # uno en varias líneas y se pisa con el resumen (D3
            # QA ciega 0.11.105); en barras-lista el nombre va
            # entero junto a su barra y su cifra.
            and all(len(nombre) <= 24 for nombre, _v in ordenado)
            and 2 <= cardinalidad_total <= 6
            and 2 <= cardinalidad <= 6
            and len(con_valor) == cardinalidad
            and all(v >= 0 for v in con_valor)
            and sum(con_valor) > 0
        ):
            tipo_grafico = "anillo"
        else:
            tipo_grafico = "barras"
        nombre_y = _nombre_agregado(medida, agregacion)
        datos = _datos_grafico(
            tipo_grafico,
            str(columna),
            nombre_y,
            [{"x": nombre, "y": valor, "serie": None, "extras": {}} for nombre, valor in ordenado],
            [{str(columna): nombre, nombre_y: valor} for nombre, valor in ordenado],
        )
        datos.setdefault("extras", {})["formato_y"] = formato
        if tipo_grafico == "mapa":
            # Mapa real por niveles (decisión Angel): territorios
            # emparejados por código INE/nombre y no reconocidos
            # visibles; el lienzo agrega España→comunidad→
            # provincia→municipio según el nivel de los datos.
            reparto_geo = [
                (nombre, valor, reparto[nombre][2]) for nombre, valor in nombrados
            ]
            datos["extras"]["geo"] = emparejar_geo(
                str(columna), reparto_geo, agregacion)
            no_rec = datos["extras"]["geo"]["no_reconocidos"]
            if no_rec:
                datos.setdefault("avisos", []).append(
                    "Sin sitio en el mapa: "
                    + ", ".join(str(n["nombre"]) for n in no_rec[:5])
                    + " (quedan en la tabla, no se pierden)."
                )
        # El periodo de la cifra se declara en la pieza: nadie debe
        # leer un reparto del último periodo como si fuera de todo.
        if not perfil.get("temporal"):
            periodo_txt = "De toda la salida."
        elif sin_comparacion and "ya no existe" in sin_comparacion:
            # Caducado: se enseña todo; decir además «Del periodo
            # 2099-01-01» se contradice en la misma pieza.
            periodo_txt = "De todo el periodo."
        elif not seleccion_periodo or seleccion_periodo == "todo":
            periodo_txt = "De todo el periodo."
        elif seleccion_periodo == "ultimo":
            periodos_perfil = perfil.get("periodos") or []
            if len(periodos_perfil) == 1:
                # Un solo día/mes de datos se dice en llano (D21′),
                # no «último periodo» como si hubiera anteriores.
                grano = (perfil.get("rango_tiempo") or {}).get(
                    "granularidad_comparacion") or "mes"
                unico = {
                    "dia": "único día", "semana": "única semana",
                    "mes": "único mes", "ano": "único año",
                }.get(grano, "único periodo")
                periodo_txt = (
                    f"Del {unico} de datos "
                    f"({periodos_perfil[0]['etiqueta']})."
                )
            else:
                periodo_txt = "Del último periodo (filtro de periodo)."
        else:
            etiqueta_sel = next(
                (
                    p["etiqueta"]
                    for p in perfil.get("periodos") or []
                    if p["valor"] == seleccion_periodo
                ),
                str(seleccion_periodo),
            )
            periodo_txt = f"Del periodo {etiqueta_sel} (filtro de periodo)."
        if medida and not con_valor and ordenado:
            datos["resumen"] = (
                f"Sin valores de «{medida}» en el periodo elegido: los huecos no son ceros. "
                + periodo_txt
            )
            datos["avisos"] = [datos["resumen"]]
        elif top10_otros:
            # Título y resumen veraces (D3): si en el periodo solo
            # hay 5 valores con nombre, no se dice «Top 10» con 5
            # barras; el lienzo pinta extras.titulo_visible en la pieza.
            cuantos = min(10, len(nombrados))
            datos.setdefault("extras", {}).update({
                "top10_otros": hay_otros,
                "categorias": cardinalidad_total,
                "nombrados": cuantos,
            })
            if hay_otros:
                datos["extras"]["titulo_visible"] = (
                    f"¿Top 10 de {_nombre_llano(columna)}"
                    + (f", «{etiqueta_sin}»" if cubo_sin else "")
                    + " y otros?"
                )
                cabecera = f"Top 10 de {_nombre_llano(columna)} y «Otros»"
            else:
                datos["extras"]["titulo_visible"] = (
                    f"¿Los {cuantos} valores de {_nombre_llano(columna)} en este periodo?"
                    if cuantos != 1
                    else f"¿El único valor de {_nombre_llano(columna)} en este periodo?"
                )
                cabecera = datos["extras"]["titulo_visible"]
            datos["resumen"] = (
                f"{cabecera} "
                f"({cardinalidad_total} valores en total"
                + (
                    f"; en este periodo, {len(nombrados)} con nombre"
                    if len(nombrados) != cardinalidad_total
                    else ""
                )
                + f"). {periodo_txt}"
            )
        else:
            datos["resumen"] = periodo_txt
        if filas_sin:
            valor_sin = valor_categoria(etiqueta_sin) if etiqueta_sin in reparto else None
            datos.setdefault("extras", {})["sin_valor"] = {
                "etiqueta": etiqueta_sin,
                "filas": filas_sin,
                "valor": valor_sin,
            }
            if valor_sin is not None:
                texto_sin = (
                    f"{int(valor_sin):,}".replace(",", ".")
                    if float(valor_sin).is_integer()
                    else f"{valor_sin:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
                )
                datos["resumen"] = (
                    f"{datos.get('resumen') or ''} "
                    f"Incluye «{etiqueta_sin}»: {texto_sin}"
                    + ("" if etiqueta_sin in {n for n, _ in ordenado} else " (en «Otros»)")
                    + "."
                ).strip()
        if cardinalidad == 1 and ordenado:
            unica = ordenado[0][0]
            if cardinalidad_total > 1:
                motivo_unica = (
                    f"Solo queda «{unica}» con el filtro puesto "
                    f"({cardinalidad_total} valores en total): no es "
                    "que solo exista esa categoría."
                )
            elif filas_sin and unica == etiqueta_sin:
                motivo_unica = (
                    f"Todo viene sin {_nombre_llano(columna)}: el "
                    "reparto lo enseña como hueco, no como categoría."
                )
            else:
                motivo_unica = (
                    f"Solo hay un valor de {_nombre_llano(columna)} "
                    f"(«{unica}») en los datos: no hay reparto que comparar."
                )
            datos["resumen"] = f"{datos.get('resumen') or ''} {motivo_unica}".strip()
        if texto_ausentes:
            datos["resumen"] = (
                f"{datos.get('resumen') or ''} {texto_ausentes}"
            ).strip()
            datos.setdefault("extras", {})["categorias_sin_datos"] = ausentes
        texto_ext_des = (
            _texto_extremos_en(perfil_medida, numeros_de(indices, filas))
            if medida and rol != "booleana_grafico" else None
        )
        if texto_ext_des:
            datos["resumen"] = f"{texto_ext_des} {datos.get('resumen') or ''}".strip()
            datos["avisos"] = [texto_ext_des, *(datos.get("avisos") or [])]
        if sin_comparacion and "ya no existe" in sin_comparacion:
            datos["avisos"] = [sin_comparacion]
            # En la pieza, corto y entero; el aviso lleva el texto
            # completo con el periodo caducado nombrado.
            datos["resumen"] = "Periodo elegido caducado: se enseña todo." + (
                f" {datos['resumen']}" if datos.get("resumen") else ""
            )
        # Resumen visible corto (re-QA F2-6/F2-13/Extra): la frase
        # entera sigue en datos.resumen (aria, procedencia, ampliada).
        periodo_corto = (
            "Periodo caducado: se enseña todo."
            if sin_comparacion and "ya no existe" in sin_comparacion
            else periodo_txt.replace(" (filtro de periodo)", "")
        )
        partes_cortas = [_extremo_corto(texto_ext_des)]
        if top10_otros:
            partes_cortas.append(f"{cardinalidad_total} valores en total.")
        if cardinalidad == 1 and ordenado and cardinalidad_total > 1:
            # Nombre largo entero en el resumen visible lo
            # desborda (D3): corto aquí, entero en resumen/aria.
            unica_corta = ordenado[0][0]
            if len(unica_corta) > 38:
                unica_corta = unica_corta[:35].rstrip() + "…"
            partes_cortas.append(f"Solo queda «{unica_corta}» con el filtro.")
        if filas_sin:
            partes_cortas.append(f"Incluye «{etiqueta_sin}».")
        if texto_ausentes:
            # Ausentes con nombres largos: en el resumen visible
            # se cuentan, no se repiten enteros (D3); los nombres
            # van en datos.resumen y extras.categorias_sin_datos.
            if any(len(nombre_a) > 30 for nombre_a in ausentes):
                partes_cortas.append(
                    f"{len(ausentes)} categorías más sin datos "
                    "con el filtro puesto."
                    if len(ausentes) != 1 else
                    "1 categoría más sin datos con el filtro puesto.")
            else:
                partes_cortas.append(texto_ausentes)
        # En el mapa el periodo ya lo dicen contexto y filtro; repetirlo
        # empujaba la última fila de territorios fuera (F2-6).
        if rol != "geo":
            partes_cortas.append(periodo_corto)
        # Corrección 3 G3 p.6: la cifra del mapa sobre la muestra se
        # declara dentro de la pieza, con tamaño y reales; el título
        # «en la muestra» solo no bastaba al leer «Andalucía 5.426 €».
        declaracion_muestra = _declaracion_muestra_corta(perfil)
        if rol == "geo" and declaracion_muestra:
            partes_cortas.append(declaracion_muestra)
        nota_alcance = _nota_alcance_comparacion(comparacion)
        if nota_alcance:
            # Punto 11 G4 F3: el reparto sigue en el total del
            # periodo con los filtros puestos (incluye la
            # categoría comparada) y lo declara en visible.
            datos["resumen"] = (
                f"{datos.get('resumen') or ''} {nota_alcance}").strip()
            partes_cortas.append(_NOTA_ALCANCE_CORTA)
        datos.setdefault("extras", {})["resumen_corto"] = " ".join(
            parte for parte in partes_cortas if parte
        )
        return datos
    if rol == "mapa_puntos":
        col_lon = receta.get("columna")
        col_lat = receta.get("columna2")
        nums_lon = cache.get("numeros", {}).get(col_lon)
        nums_lat = cache.get("numeros", {}).get(col_lat)
        tipo_lon = next((p["tipo"] for p in perfil["columnas"] if p["nombre"] == col_lon), "numero")
        tipo_lat = next((p["tipo"] for p in perfil["columnas"] if p["nombre"] == col_lat), "numero")
        if len(indices) > PUNTOS_MUESTRA_GRAFICO:
            indices_mp = [indices[i] for i in indices_muestra_repartida(
                len(indices), PUNTOS_MUESTRA_GRAFICO)]
        else:
            indices_mp = indices
        puntos_mp = []
        for posicion, indice in enumerate(indices_mp):
            lon = nums_lon[indice] if nums_lon is not None else _numero(filas[posicion].get(col_lon), tipo_lon)
            lat = nums_lat[indice] if nums_lat is not None else _numero(filas[posicion].get(col_lat), tipo_lat)
            if lon is not None and lat is not None and -180 <= lon <= 180 and -90 <= lat <= 90:
                puntos_mp.append({"x": lon, "y": lat, "serie": None, "extras": {}})
        datos_mp = _datos_grafico(
            "mapa_puntos", str(col_lon), str(col_lat), puntos_mp,
            [{str(col_lon): pt["x"], str(col_lat): pt["y"]} for pt in puntos_mp],
            tipo_x="numero",
        )
        datos_mp.setdefault("extras", {})["formato_y"] = "numero"
        if puntos_mp:
            lats = [pt["y"] for pt in puntos_mp]
            lons = [pt["x"] for pt in puntos_mp]
            def _coord(valor: float) -> str:
                return f"{valor:.4f}".replace(".", ",")
            # Sin repetir la conclusión que pinta el lienzo con los
            # mismos rangos: aquí, qué es cada punto y la muestra.
            datos_mp["resumen"] = (
                "Cada punto es una fila en su sitio, por su latitud y "
                "longitud; las coordenadas exactas están en la tabla."
                + (f" Muestra repartida de {len(puntos_mp)} de {_plural(len(indices), 'fila', 'filas')}."
                   if len(indices) > PUNTOS_MUESTRA_GRAFICO else "")
            )
        else:
            datos_mp["resumen"] = "Sin puntos con latitud y longitud válidas en el periodo que miras."
        nota_alcance = _nota_alcance_comparacion(comparacion)
        if nota_alcance:
            datos_mp["resumen"] += f" {nota_alcance}"
            datos_mp["extras"]["resumen_corto"] = _NOTA_ALCANCE_CORTA
        return datos_mp
    if rol == "dispersion":
        otra = receta.get("columna")
        tipo_otra = next((p["tipo"] for p in perfil["columnas"] if p["nombre"] == otra), "numero")
        numeros_otra = cache.get("numeros", {}).get(otra)
        # Muestra representativa repartida por todo el universo,
        # no las primeras filas (F2-9): hasta 1.000 puntos; con
        # 241 filas entran todas y no hay muestra que declarar.
        # Corrección 7 F8 G4 p.5/6/18: lo que se dice de la
        # dispersión (nombre de opción, resumen, tabla,
        # procedencia y HTML) mira las filas reales del recorte,
        # no la muestra enseñada: antes la opción decía 681 €
        # sumando la muestra cuando cruzar daba 1.400 € y las
        # medias de app y HTML salían distintas entre sí y de la
        # real. extras.dispersion lleva esa verdad una sola vez.
        pares_reales: list[tuple[float, float]] = []
        for posicion, indice in enumerate(indices):
            x = (
                numeros_otra[indice]
                if numeros_otra is not None
                else _numero(filas[posicion].get(otra), tipo_otra)
            )
            y = (
                numeros_medida[indice]
                if numeros_medida is not None
                else _numero(filas[posicion].get(medida), tipo_medida)
            )
            if x is not None and y is not None:
                pares_reales.append((float(x), float(y)))
        if len(indices) > PUNTOS_MUESTRA_GRAFICO:
            posiciones_muestra = indices_muestra_repartida(
                len(indices), PUNTOS_MUESTRA_GRAFICO)
            puntos = []
            for posicion in posiciones_muestra:
                indice = indices[posicion]
                x = (
                    numeros_otra[indice]
                    if numeros_otra is not None
                    else _numero(filas[posicion].get(otra), tipo_otra)
                )
                y = (
                    numeros_medida[indice]
                    if numeros_medida is not None
                    else _numero(filas[posicion].get(medida), tipo_medida)
                )
                if x is not None and y is not None:
                    puntos.append({"x": x, "y": y, "serie": None,
                                   "extras": {}})
        else:
            puntos = [{"x": x, "y": y, "serie": None, "extras": {}}
                      for x, y in pares_reales]
        datos_dispersion = _datos_grafico(
            "dispersion",
            str(otra),
            str(medida),
            puntos,
            [{str(otra): p["x"], str(medida): p["y"]} for p in puntos],
            tipo_x="numero",
        )
        datos_dispersion.setdefault("extras", {})["formato_y"] = formato
        if pares_reales:
            # Orden por x estable (como la app): ordenar tuplas
            # (x, y) en el HTML cambiaba las mitades y las medias.
            ordenados = sorted(pares_reales, key=lambda par: par[0])
            mitad = len(ordenados) // 2
            media_baja = media_alta = None
            relacion = None
            if mitad and len(ordenados) >= 4:
                baja = ordenados[:mitad]
                alta = ordenados[mitad:]
                media_baja = sum(par[1] for par in baja) / len(baja)
                media_alta = sum(par[1] for par in alta) / len(alta)
                rango_y = (max(par[1] for par in pares_reales)
                           - min(par[1] for par in pares_reales))
                if (max(par[0] for par in pares_reales)
                        > min(par[0] for par in pares_reales)
                        and rango_y
                        and abs(media_alta - media_baja) > 0.1 * rango_y):
                    relacion = ("mayor" if media_alta > media_baja
                                else "menor")
            # Suma real por cada x enseñado: es la cifra que da
            # cruzar por ese valor, no la de la muestra.
            x_ensenados = {float(p["x"]) for p in puntos}
            por_x: dict[float, list] = {}
            for x, y in pares_reales:
                if x not in x_ensenados:
                    continue
                acumulado = por_x.setdefault(x, [0.0, 0])
                acumulado[0] += y
                acumulado[1] += 1
            datos_dispersion["extras"]["dispersion"] = {
                "filas": len(pares_reales),
                "ensenados": len(puntos),
                "muestra": len(puntos) < len(pares_reales),
                "x_min": min(par[0] for par in pares_reales),
                "x_max": max(par[0] for par in pares_reales),
                "y_min": min(par[1] for par in pares_reales),
                "y_max": max(par[1] for par in pares_reales),
                "media_baja": media_baja,
                "media_alta": media_alta,
                "relacion": relacion,
                "por_x": [
                    {"x": x, "suma": suma, "filas": cuantas}
                    for x, (suma, cuantas) in sorted(por_x.items())],
            }
        hay_muestra = len(puntos) < len(pares_reales)
        datos_dispersion["resumen"] = (
            f"{_plural(len(puntos), 'punto', 'puntos')}, uno por fila con "
            "las dos cifras"
            + (
                f" (muestra repartida de {_miles(len(puntos))} de "
                f"{_plural(len(pares_reales), 'fila', 'filas')} con las "
                "dos cifras; rangos, medias y sumas por valor miran "
                f"las {_plural(len(pares_reales), 'fila', 'filas')} "
                "enteras del recorte, no la muestra)"
                if hay_muestra
                else ""
            )
            + ". "
            + (
                "De toda la salida: sin columna temporal no hay periodo."
                if not perfil.get("temporal")
                else "De todo el periodo."
                if not seleccion_periodo or seleccion_periodo == "todo"
                else "Del periodo elegido en el filtro."
            )
        )
        nota_alcance = _nota_alcance_comparacion(comparacion)
        if nota_alcance:
            datos_dispersion["resumen"] += f" {nota_alcance}"
            datos_dispersion["extras"]["resumen_corto"] = (
                _NOTA_ALCANCE_CORTA)
        return datos_dispersion
    if rol == "detalle":
        # D3 re-QA 0.11.103: con «otra categoría» el detalle mira
        # el mismo universo que la cifra grande (el resto), o su
        # total (2.894 €) contradecía al indicador (3.713 €).
        # Con elegida guardada manda la comparación (G4 F3):
        # base del periodo sin filtros de la columna comparada.
        base_detalle = indices_periodo
        if comparacion and comparacion.get("columna"):
            resto_detalle = [
                f for f in (filtros_extra or [])
                if f.get("columna") != comparacion["columna"]]
            todas_base = salida.get("filas") or []
            base_detalle = [
                i for i in indices_periodo
                if not resto_detalle
                or _pasa_filtros(todas_base[i], resto_detalle, perfil)]
        indices, actual_comp_detalle = _recorte_otra_categoria(
            indices, salida, perfil, filtros_extra, comparacion,
            indices_base=base_detalle)
        # Orden por defecto por fecha (D7′ re-QA 0.11.104): la
        # rota abría 26, 27, 27, 26 por orden de llegada.
        indices, orden_defecto = _orden_defecto_detalle(
            indices, salida, perfil)
        columnas_vacias = _columnas_vacias_detalle(indices, salida, perfil)
        columnas = [{"nombre": p["nombre"], "tipo": p["tipo"]} for p in perfil["columnas"]]
        limite = 100
        filas_detalle = []
        # Las filas que pasan periodo Y filtros (índices), no solo el
        # periodo: el detalle cuadra con la cifra filtrada (F3).
        todas_detalle = salida.get("filas") or []
        for indice_detalle in indices[:limite]:
            fila = todas_detalle[indice_detalle]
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
                elif valor is not None and columna["tipo"] in (
                    "entero",
                    "numero",
                    "porcentaje",
                    "duracion",
                    "horas_decimales",
                    "minutos",
                ):
                    # Cifra guardada como texto («7.5», «0.25») viaja
                    # como número: el lienzo la formatea en español
                    # igual que el indicador, no cruda (F2-12).
                    numero = _numero(valor, columna["tipo"])
                    if numero is not None:
                        valor = int(numero) if columna["tipo"] == "entero" else numero
                limpia[columna["nombre"]] = valor
            filas_detalle.append(limpia)
        total_periodo = len(indices)
        # Total de todo lo filtrado (QA 0.11.66, F2-6), calculado
        # aquí sobre todas las filas que pasan, no sobre las que
        # caben en pantalla: es la pieza de cuadrar las cifras.
        sumas_filtrado: dict[str, float] = {}
        for columna_perfil in perfil["columnas"]:
            if not columna_perfil.get("es_medida"):
                continue
            numeros_col = cache.get("numeros", {}).get(columna_perfil["nombre"])
            if numeros_col is None:
                continue
            valores_col = [numeros_col[i] for i in indices if numeros_col[i] is not None]
            if valores_col:
                sumas_filtrado[columna_perfil["nombre"]] = sum(valores_col)
        mostradas = len(filas_detalle)
        if not perfil.get("completo", True) and not filtros_extra:
            # Solo se guarda una muestra: el total honesto es el de
            # la salida, no el de las filas guardadas.
            total_periodo = max(total_periodo, int(perfil["num_filas"]))
        es_muestra = mostradas < total_periodo
        # La frase debe ser verdad: sin columna temporal no hay
        # periodo que nombrar, y 1 fila no son «1 filas».
        caducado = bool(sin_comparacion and "ya no existe" in sin_comparacion)
        # Con el periodo caducado se enseña todo: la frase dice «de
        # todo el periodo», nunca «del periodo» como si filtrara.
        donde = (
            "de todo el periodo"
            if caducado
            else "del periodo"
            if perfil.get("temporal")
            else "de la salida"
        )
        # Recorte declarado (QA 0.11.67, F2-17): si periodo o
        # filtros dejan fuera filas de la salida, la tabla lo dice
        # con las dos cifras y cómo quitar el recorte; nunca se
        # enseña 1 de 5 en silencio por el último periodo.
        num_salida = int(perfil["num_filas"])
        recortadas = (
            num_salida - total_periodo
            if perfil.get("completo", True) and total_periodo < num_salida
            else 0
        )
        if es_muestra and perfil.get("limite_modo") == "muestra":
            # Corrección 3 G3 p.6/p.14: la página que viaja (100) no
            # es el tamaño de la muestra declarada (1.000); las tres
            # cifras se dicen separadas y ninguna se confunde.
            filas_muestra = int(perfil.get("filas_guardadas") or 0)
            reales = int(perfil.get("limite_total_real") or num_salida)
            resumen = (
                f"Se enseñan {_miles(mostradas)} filas de la muestra "
                f"declarada de {_miles(filas_muestra)} de "
                f"{_miles(reales)} reales: no es el total.")
            if len(indices) != filas_muestra:
                resumen += (
                    f" Con el recorte puesto quedan "
                    f"{_miles(len(indices))} de la muestra.")
        elif es_muestra:
            resumen = f"Muestra de {_miles(mostradas)} de {_miles(total_periodo)} filas" + (
                " de la salida (solo se guarda una muestra): no es el total."
                if not perfil.get("completo", True)
                else f" {donde} ({_miles(num_salida)} en la salida): no es el total."
            )
            if recortadas:
                resumen += (
                    f" Los filtros puestos dejan fuera {_miles(recortadas)} de "
                    f"{_miles(num_salida)} filas de la salida."
                    if not actual_comp_detalle else
                    f" El recorte puesto deja fuera {_miles(recortadas)} de "
                    f"{_miles(num_salida)} filas de la salida."
                )
        elif recortadas and actual_comp_detalle:
            # El recorte es la comparación, no un filtro: quitar
            # filtros no devuelve las filas y decirlo sería mentir.
            resumen = (
                f"{_miles(total_periodo)} de {_miles(num_salida)} filas de la salida en la tabla: "
                f"la comparación puesta deja fuera {_miles(recortadas)}. "
                "Para verlas todas, vuelve a comparar contra el "
                "periodo anterior."
            )
        elif recortadas:
            resumen = (
                f"{_miles(total_periodo)} de {_miles(num_salida)} filas de la salida en la tabla: "
                f"los filtros puestos dejan fuera {_miles(recortadas)}. "
                "Para verlas todas, elige «Todo» en Periodo y quita "
                "los demás filtros."
            )
        elif total_periodo == 1:
            resumen = f"1 fila {donde}, en la tabla."
        elif (
            perfil.get("volumen") == "pocas"
            and perfil.get("temporal")
            and seleccion_periodo in (None, "todo", "")
        ):
            resumen = f"{_miles(total_periodo)} filas {donde}, todas en la tabla."
        else:
            resumen = f"{_miles(total_periodo)} filas {donde}, todas en la tabla."
        if caducado:
            resumen = f"{sin_comparacion.capitalize()}. {resumen}"
        if actual_comp_detalle:
            resumen += (
                f" Filas de {actual_comp_detalle}: la comparación con "
                f"otra categoría recorta el detalle como a los "
                f"indicadores, para que el total cuadre con la cifra."
            )
        for vacia in columnas_vacias:
            # Declarada, no escondida (D15′): la columna viene así
            # en las filas que miras y se enseña tal cual.
            resumen += (
                f" «{_nombre_llano(vacia['nombre'])}» viene vacía en las "
                f"{_miles(vacia['filas'])} filas que miras: se enseña "
                "declarada, no se esconde."
            )
        return {
            "avisos": [resumen] if es_muestra else [],
            "supuestos": [],
            "resumen": resumen,
            "extras": {
                "recorte": {
                    "filas_salida": int(perfil["num_filas"]),
                    "filas_filtradas": total_periodo,
                    "deja_fuera": recortadas,
                },
                "totales_filtrado": {
                    "filas": total_periodo,
                    "sumas": sumas_filtrado,
                    # Con muestra guardada el total real no se conoce:
                    # se declara, no se presenta la muestra como total.
                    "completo": bool(perfil.get("completo", True)),
                },
                "orden_defecto": orden_defecto,
                # Página ≠ muestra ≠ reales (corrección 3 G3 p.6): el
                # lienzo declara con estos números, no con las filas
                # que caben en la página que viaja.
                **({"muestra_limite": {
                    "filas_muestra": int(
                        perfil.get("filas_guardadas") or 0),
                    "filas_reales": int(
                        perfil.get("limite_total_real") or num_salida),
                    "filas_pagina": mostradas,
                    "filas_muestra_miradas": len(indices),
                }} if perfil.get("limite_modo") == "muestra" else {}),
                "columnas_vacias": columnas_vacias,
                "columnas_semantica": _columnas_semantica_detalle(
                    perfil, columnas_vacias),
            },
            "cuentas": {
                "filas_entrada": total_periodo,
                "filas_salida": mostradas,
                "filas_usadas": mostradas,
                "ausentes": total_periodo - mostradas,
            },
            "cifra": None,
            "columnas": columnas,
            "filas": filas_detalle,
        }
    if rol == "alertas":
        avisos = _avisos_salud(salida, perfil, seleccion_periodo, filtros_extra)
        detalle_corto = None
        if avisos:
            nivel, mensaje, detalle = avisos[0]
            # Visible corto, entero en title/ampliada (F2-8): la
            # primera frase basta para decidir; el «Además» entero
            # se queda porque nombra cada aviso restante.
            primera = detalle.split(". ")[0].rstrip(".") + "."
            if primera.startswith("No se propone ninguna pieza sobre ella"):
                primera = "No se propone ninguna pieza sobre ella."
            detalle_corto = primera
            if len(avisos) > 1:
                ademas = " Además: " + "; ".join(
                    otro[1].split(":")[0].lower() for otro in avisos[1:]
                ) + "."
                detalle += ademas
                detalle_corto += ademas
        else:
            # Verde veraz y corto: solo se nombra lo que existe; sin
            # medida no se dice que la medida está completa.
            partes = []
            if perfil.get("medida_principal"):
                partes.append(f"«{_nombre_llano(perfil['medida_principal'])}» completa")
            if perfil.get("dimension_explica"):
                partes.append(f"«{_nombre_llano(perfil['dimension_explica'])}» completa")
            # Corrección 6 F8 G4 p.6: el verde no dice «al día»
            # con fuente tarde; declara la tarde y la última
            # hora buena, como cabecera y procedencia. El nivel
            # no cambia por esto solo (el aviso de tarde ya vive
            # en chip y piezas).
            tardes = [f for f in _resumen_llegada(perfil, salida)["fuentes"]
                      if f.get("tarde")]
            if tardes:
                texto_tarde = "; ".join(
                    f"«{f.get('nombre') or 'Fuente'}» llega tarde: "
                    f"última hora buena el "
                    f"{_momento_madrid(f.get('llegada_en'))}"
                    for f in tardes)
                detalle = (
                    " y ".join(partes) + f"; {texto_tarde}."
                    if partes else f"{texto_tarde.capitalize()}.")
            else:
                detalle = (
                    " y ".join(partes) + "; salida al día."
                    if partes else "La salida está al día."
                )
            nivel, mensaje = "verde", "Sin alertas en estos datos"
        if sin_comparacion and "ya no existe" in sin_comparacion:
            # La alerta no calla el caducado: sin esto el verde
            # parecería decir que el periodo elegido sigue vivo.
            detalle = f"{detalle} Periodo caducado: se enseña todo."
        if _nota_alcance_comparacion(comparacion):
            # Punto 11 G4 F3: las alertas miran la salud de la
            # salida con los filtros puestos; la comparación con
            # otra categoría no las recorta y se dice en visible.
            nota_alertas = (
                "Las alertas miran la salida con los filtros "
                "puestos: la comparación no las recorta.")
            detalle = f"{detalle} {nota_alertas}"
            if detalle_corto:
                detalle_corto = f"{detalle_corto} {nota_alertas}"
        datos_alerta = producir_alerta(
            pieza["id"],
            pieza["titulo"],
            nivel,
            mensaje,
            detalle=detalle,
            posicion=pieza["posicion"],
            opciones=pieza.get("opciones") or {},
        )["datos"]
        if detalle_corto and detalle_corto != detalle:
            datos_alerta.setdefault("extras", {})["detalle_corto"] = detalle_corto
        return datos_alerta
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


def calcular_pieza_arranque(
    pieza: dict,
    salida: dict,
    perfil: dict,
    seleccion_periodo: Any = None,
    filtros_extra: list[dict] | None = None,
    comparacion: dict | None = None,
) -> dict[str, Any]:
    """Datos de la pieza + procedencia y título de la receta vigente.

    Grupo 5: cada recálculo regenera «De dónde sale» y el título
    automático; un título manual se respeta y ningún
    ``titulo_visible`` lo pisa en silencio.
    """
    datos = _calcular_pieza_arranque(
        pieza, salida, perfil, seleccion_periodo,
        filtros_extra=filtros_extra, comparacion=comparacion,
    )
    if not isinstance(datos, dict):
        return datos
    extras = datos.get("extras")
    if not isinstance(extras, dict):
        extras = {}
        datos["extras"] = extras
    extras["procedencia"] = _procedencia_receta(
        pieza, salida, perfil, seleccion_periodo, filtros_extra,
        comparacion)
    dispersion = extras.get("dispersion")
    if dispersion and dispersion.get("muestra"):
        # Corrección 7 F8 G4 p.6: la procedencia no dice «un
        # punto por fila» a secas enseñando una muestra: declara
        # cuántos puntos se enseñan de cuántas filas y que las
        # cifras miran el recorte entero.
        extras["procedencia"] = extras["procedencia"].replace(
            "un punto por fila: ",
            "un punto por fila de la muestra repartida: ", 1)
        extras["procedencia"] += (
            f" Se enseñan {_miles(dispersion['ensenados'])} puntos "
            "de muestra repartida de las "
            f"{_plural(dispersion['filas'], 'fila', 'filas')} con "
            "las dos cifras; rangos, medias y sumas por valor "
            "miran esas filas enteras del recorte, no la muestra.")
    receta = (pieza.get("opciones") or {}).get("arranque") or {}
    automatico = titulo_automatico_pieza(pieza, perfil)
    if automatico:
        extras["titulo_automatico"] = automatico
    if receta.get("titulo_manual"):
        extras.pop("titulo_visible", None)
    elif automatico and not extras.get("titulo_visible"):
        extras["titulo_visible"] = automatico
    elif (perfil.get("limite_modo") == "muestra"
            and extras.get("titulo_visible")):
        # El título visible que trae la pieza (top N) tampoco se
        # titula como total sobre la muestra (G3 p.6).
        extras["titulo_visible"] = _titulo_en_muestra(
            str(extras["titulo_visible"]))
    return datos



def nombre_llano_columna(nombre: str) -> str:
    """Nombre de columna en lenguaje de negocio (público para avisos F6)."""
    return _nombre_llano(nombre)


def agregacion_efectiva_receta(perfil: dict, medida: str | None,
                               receta: dict) -> str:
    """Agregación que de verdad calcula el panel para esta receta."""
    return _agregacion_efectiva(perfil, medida, receta)


def formato_efectivo_receta(perfil: dict, medida: str | None,
                            receta: dict, agregacion: str) -> str:
    """Formato con el que el panel enseña esta cifra."""
    return _formato_efectivo(perfil, medida, receta, agregacion)


def _valor_receta_en_indices(
    salida: dict, perfil: dict, receta: dict, indices: list[int]
) -> float | None:
    """La cifra de la receta sobre esas filas, como el indicador.

    Misma cuenta que ``_calcular_pieza_arranque`` para indicadores
    (suma/media/conteo/mayor/menor, booleana en %, distintos, filas):
    la regla de aviso F6 no recalcula por otro camino o habría dos
    verdades de cifra.
    """
    filas = salida.get("filas") or []
    cache = _cache_de(perfil)
    rol = receta.get("rol")
    if rol == "indicador_registros":
        return float(len(indices))
    if rol == "indicador_booleana":
        columna = receta.get("columna")
        cache_b = cache.get("booleanos", {}).get(columna)
        if cache_b is not None:
            booleanos = [cache_b[i] for i in indices if cache_b[i] is not None]
        else:
            booleanos = [
                b for b in (_booleano(filas[i].get(columna)) for i in indices)
                if b is not None]
        return 100 * sum(booleanos) / len(booleanos) if booleanos else None
    if rol == "indicador_distintos":
        columna = receta.get("columna")
        valores_col = cache.get("valores", {}).get(columna)
        if valores_col is not None:
            valores = [valores_col[i] for i in indices]
        else:
            valores = [filas[i].get(columna) for i in indices]
        return float(len({
            v if isinstance(v, str | int | float | bool) else repr(v)
            for v in valores if not es_vacio(v)}))
    medida = receta.get("medida") or perfil.get("medida_principal") \
        or perfil.get("medida_media")
    if not medida:
        return float(len(indices))
    agregacion = _agregacion_efectiva(perfil, medida, receta)
    escala = float(_perfil_columna(perfil, medida).get("escala_porcentaje") or 1)
    tipo_medida = _perfil_columna(perfil, medida).get("tipo") or "numero"
    numeros_cache = cache.get("numeros", {}).get(medida)
    if numeros_cache is not None:
        numeros = [numeros_cache[i] for i in indices
                   if numeros_cache[i] is not None]
    else:
        numeros = [
            n for n in (_numero(filas[i].get(medida), tipo_medida)
                        for i in indices) if n is not None]
    return _valor_agregado(
        sum(numeros), bool(numeros), len(numeros),
        max(numeros) if numeros else None,
        min(numeros) if numeros else None,
        agregacion, escala)


def _cubetas_ventana(
    salida: dict, perfil: dict, filtros: list[dict] | None,
    granularidad: str, ahora: datetime,
    extender_hasta_ultima_cerrada: bool = False,
) -> tuple[list[dict[str, Any]], list[list[int]], bool]:
    """Cubetas de ventana con sus índices de fila que pasan el recorte.

    Huecos entre la primera y la última ventana con datos se
    rellenan como ventana sin filas: una racha de persistencia o de
    ausencia no salta por encima de un hueco fingiendo seguidos.
    Cerrada = su fin ya pasó en Europe/Madrid según el reloj dado.
    Con ``extender_hasta_ultima_cerrada`` (ausencia F6) la serie
    sigue con ventanas cerradas vacías hasta la última cerrada
    según el reloj: que nadie más tenga actividad tras la última
    de una entidad no esconde su ausencia (matriz G1-22). La serie
    de cifra no se extiende: su previa con datos viejos dice la
    cuenta de la última ventana con cifra, declarando la vejez.
    """
    filas = salida.get("filas") or []
    temporal = perfil.get("temporal")
    indices_recorte = [
        i for i in range(len(filas))
        if _pasa_filtros(filas[i], filtros, perfil)]
    if granularidad == "total" or not temporal:
        return ([{"clave": "total", "etiqueta": "cifra total",
                  "cerrada": True, "num_filas": len(indices_recorte)}],
                [indices_recorte], False)
    cache = _cache_de(perfil)
    tipo = _perfil_columna(perfil, temporal).get("tipo") or "fecha"
    fechas = cache.get("fechas", {}).get(temporal)
    por_clave: dict[str, dict[str, Any]] = {}
    for i in indices_recorte:
        momento = fechas[i] if fechas is not None else _fecha(
            filas[i].get(temporal), tipo)
        if momento is None:
            continue
        clave, etiqueta, inicio = _clave_periodo(momento, granularidad)
        cubeta = por_clave.setdefault(clave, {
            "clave": clave, "etiqueta": etiqueta, "inicio": inicio,
            "indices": []})
        cubeta["indices"].append(i)
    if not por_clave:
        return [], [], False
    claves = sorted(por_clave)
    inicio = por_clave[claves[0]]["inicio"]
    ultimo_inicio = por_clave[claves[-1]]["inicio"]
    ahora_madrid = ahora.astimezone(ZoneInfo("Europe/Madrid")).replace(tzinfo=None)
    if extender_hasta_ultima_cerrada:
        _clave_actual, _etiqueta_actual, inicio_actual = _clave_periodo(
            ahora_madrid, granularidad)
        ultima_cerrada = _periodo_anterior(inicio_actual, granularidad)
        if ultimo_inicio < ultima_cerrada:
            ultimo_inicio = ultima_cerrada
    ventanas: list[dict[str, Any]] = []
    indices_por_ventana: list[list[int]] = []
    acotada = False
    # Serie acotada y declarada (D10): como mucho las últimas 1200
    # ventanas; propuesta y persistencia miran lo reciente. Se
    # empieza en la ventana reciente que toca, no en la primera:
    # recorrer desde el principio truncaba lo reciente en series
    # de más de 5000 ventanas.
    cursor = inicio
    limite_reciente = ultimo_inicio
    for _ in range(1199):
        try:
            limite_reciente = _periodo_anterior(
                limite_reciente, granularidad)
        except (ValueError, OverflowError):
            break
    if cursor < limite_reciente:
        cursor = limite_reciente
        acotada = True
    inicios: list[datetime] = []
    while cursor <= ultimo_inicio:
        inicios.append(cursor)
        cursor = _siguiente_periodo(cursor, granularidad)
    for inicio_cubeta in inicios:
        clave, etiqueta, _ = _clave_periodo(inicio_cubeta, granularidad)
        cubeta = por_clave.get(clave)
        indices = cubeta["indices"] if cubeta else []
        fin = _siguiente_periodo(inicio_cubeta, granularidad)
        ventanas.append({
            "clave": clave, "etiqueta": etiqueta,
            "cerrada": fin <= ahora_madrid,
            "num_filas": len(indices),
        })
        indices_por_ventana.append(indices)
    return ventanas, indices_por_ventana, acotada


def serie_cifra_receta(
    salida: dict, perfil: dict, receta: dict,
    filtros: list[dict] | None, granularidad: str, ahora: datetime,
) -> dict[str, Any]:
    """Serie de la cifra vigilada por ventana, con el productor del panel.

    Para la regla de aviso F6 (propuesta, vista previa y, en G2,
    evaluación): misma receta, mismo recorte fijo y misma cuenta que
    el indicador. Sin temporal o sin filas no se inventa serie: se
    declara el motivo.
    """
    ventanas, indices_por_ventana, acotada = _cubetas_ventana(
        salida, perfil, filtros, granularidad, ahora)
    medida = receta.get("medida") or perfil.get("medida_principal") \
        or perfil.get("medida_media")
    agregacion = _agregacion_efectiva(perfil, medida, receta)
    serie = []
    for ventana, indices in zip(ventanas, indices_por_ventana, strict=True):
        serie.append({
            **ventana,
            "valor": _valor_receta_en_indices(salida, perfil, receta, indices)
            if indices else None,
        })
    filas = salida.get("filas") or []
    indices_total = [
        i for i in range(len(filas)) if _pasa_filtros(filas[i], filtros, perfil)]
    motivo = None
    if granularidad != "total" and not perfil.get("temporal"):
        motivo = _texto_temporal_rota(perfil) or (
            "sin columna temporal: no hay ventanas que mirar")
    elif not serie:
        motivo = "sin filas con ese recorte en ninguna ventana"
    return {
        "ventanas": serie,
        "cifra_total": _valor_receta_en_indices(
            salida, perfil, receta, indices_total) if indices_total else None,
        "agregacion": agregacion,
        "formato": _formato_efectivo(perfil, medida, receta, agregacion),
        "medida": medida,
        "temporal": perfil.get("temporal"),
        "acotada": acotada,
        "motivo_sin_serie": motivo,
    }


def serie_entidades_receta(
    salida: dict, perfil: dict, receta: dict,
    filtros: list[dict] | None, granularidad: str, ahora: datetime,
    columna_entidad: str,
) -> dict[str, Any]:
    """Serie por entidad y ventana cerrada, para ausencia F6.

    Solo ventanas cerradas: la en curso no completa una ausencia.
    Valores alineados con ``etiquetas``; ``None`` = sin actividad.
    Entidades acotadas y declarado si se acota (D10): como mucho
    2000 entidades, las de más actividad reciente primero al acotar
    nunca se hace en silencio.
    """
    ventanas, indices_por_ventana, acotada = _cubetas_ventana(
        salida, perfil, filtros, granularidad, ahora,
        extender_hasta_ultima_cerrada=True)
    filas = salida.get("filas") or []
    cerradas = [(v, idx) for v, idx in zip(ventanas, indices_por_ventana, strict=True)
                if v["cerrada"]]
    # Actividad en la ventana en curso (o futura) dentro del
    # recorte: sigue activa hoy y no cuenta como ausente (G1-22).
    activas_en_curso = sorted({
        str(filas[i].get(columna_entidad))
        for ventana, indices in zip(
            ventanas, indices_por_ventana, strict=True)
        if not ventana["cerrada"]
        for i in indices
        if not es_vacio(filas[i].get(columna_entidad))})
    por_entidad: dict[str, dict[int, list[int]]] = {}
    for posicion, (_ventana, indices) in enumerate(cerradas):
        for i in indices:
            valor = filas[i].get(columna_entidad)
            if es_vacio(valor):
                continue
            por_entidad.setdefault(str(valor), {}).setdefault(
                posicion, []).append(i)
    acotada_entidades = False
    if len(por_entidad) > 2000:
        acotada_entidades = True
        por_entidad = dict(sorted(
            por_entidad.items(),
            key=lambda par: max(par[1]) if par[1] else -1,
            reverse=True)[:2000])
    serie: dict[str, list[float | None]] = {}
    for entidad, por_posicion in por_entidad.items():
        serie[entidad] = [
            _valor_receta_en_indices(salida, perfil, receta, por_posicion[pos])
            if pos in por_posicion else None
            for pos in range(len(cerradas))]
    return {
        "etiquetas": [v["etiqueta"] for v, _idx in cerradas],
        "claves": [v["clave"] for v, _idx in cerradas],
        "serie": serie,
        "activas_en_curso": activas_en_curso,
        "acotada": acotada or acotada_entidades,
        "motivo_sin_serie": (
            None if cerradas else
            "aún no hay ninguna ventana cerrada que mirar"),
    }



def pares_variacion_receta(
    salida: dict, perfil: dict, receta: dict,
    filtros: list[dict] | None, granularidad: str, ahora: datetime,
) -> dict[str, Any]:
    """Pares actual/anterior de la cifra vigilada (F6 G2, matriz G2-8).

    Misma receta, mismo recorte fijo y misma cuenta que el
    indicador. Si la última ventana va en curso, el anterior se
    recorta al tramo equivalente transcurrido en los datos (1-15
    contra 1-15) y se declara la cobertura, como la caída fuerte
    F2: comparar medio mes contra el mes entero no es una caída.
    Si el anterior está recortado por el inicio de los datos no hay
    tramo equivalente fiable y se declara, sin inventarlo.
    """
    ventanas, indices_por_ventana, acotada = _cubetas_ventana(
        salida, perfil, filtros, granularidad, ahora)
    filas = salida.get("filas") or []
    temporal = perfil.get("temporal")
    tipo = (_perfil_columna(perfil, temporal).get("tipo") or "fecha") \
        if temporal else "fecha"
    cache = _cache_de(perfil)
    fechas = cache.get("fechas", {}).get(temporal) if temporal else None

    def momento(indice: int) -> datetime | None:
        if fechas is not None:
            return fechas[indice]
        return _fecha(filas[indice].get(temporal), tipo) if temporal else None

    valores = [
        _valor_receta_en_indices(salida, perfil, receta, indices)
        if indices else None
        for indices in indices_por_ventana
    ]
    momentos_recorte = [
        momento(i) for indices in indices_por_ventana for i in indices]
    momentos_recorte = [m for m in momentos_recorte if m is not None]
    desde_datos = min(momentos_recorte) if momentos_recorte else None
    pares: list[dict[str, Any]] = []
    for posicion in range(1, len(ventanas)):
        actual = ventanas[posicion]
        anterior = ventanas[posicion - 1]
        par: dict[str, Any] = {
            "clave": actual["clave"], "etiqueta": actual["etiqueta"],
            "cerrada": bool(actual["cerrada"]),
            "valor": valores[posicion],
            "clave_anterior": anterior["clave"],
            "etiqueta_anterior": anterior["etiqueta"],
            "valor_anterior": valores[posicion - 1],
            "cobertura": 1.0, "equivalente": False, "motivo": "",
        }
        if valores[posicion] is None or valores[posicion - 1] is None:
            sin = actual if valores[posicion] is None else anterior
            par["motivo"] = (
                f"{sin['etiqueta']} no tiene cifra con ese recorte; "
                "no hay variación que calcular y no se salta el hueco "
                "comparando con un periodo más viejo")
            pares.append(par)
            continue
        if actual["cerrada"] or posicion != len(ventanas) - 1:
            pares.append(par)
            continue
        # Última ventana en curso: tramo equivalente del anterior.
        _clave, _etiqueta, inicio = _clave_periodo(
            _fecha_desde_clave(actual["clave"], granularidad), granularidad)
        inicio_anterior = _periodo_anterior(inicio, granularidad)
        hasta = max(
            (momento(i) for i in indices_por_ventana[posicion]
             if momento(i) is not None), default=None)
        if hasta is None:
            par["motivo"] = (
                f"{actual['etiqueta']} aún no tiene filas con fecha "
                "en el recorte: sin tramo equivalente que comparar")
            par["valor_anterior"] = None
            pares.append(par)
            continue
        total_dias = max(
            1, (_siguiente_periodo(inicio, granularidad) - inicio).days)
        if granularidad == "dia" and tipo == "fecha_hora":
            par["cobertura"] = min(
                1.0, (hasta - inicio).total_seconds() / 86400)
        else:
            par["cobertura"] = min(
                1.0, ((hasta.date() - inicio.date()).days + 1) / total_dias)
        if desde_datos is not None and desde_datos > inicio_anterior \
                and posicion - 1 == 0:
            par["valor_anterior"] = None
            par["motivo"] = (
                f"el periodo anterior ({anterior['etiqueta']}) está "
                "recortado por el inicio de los datos: sin comparación "
                "equivalente fiable")
            pares.append(par)
            continue
        if hasta.time() != datetime.min.time():
            corte = inicio_anterior + (hasta - inicio)
            equivalentes = [
                i for i in indices_por_ventana[posicion - 1]
                if momento(i) is not None and momento(i) <= corte]
        else:
            dias = (hasta.date() - inicio.date()).days + 1
            corte = inicio_anterior + timedelta(days=dias)
            equivalentes = [
                i for i in indices_por_ventana[posicion - 1]
                if momento(i) is not None and momento(i) < corte]
        par["equivalente"] = True
        par["valor_anterior"] = (
            _valor_receta_en_indices(salida, perfil, receta, equivalentes)
            if equivalentes else None)
        if par["valor_anterior"] is None:
            par["motivo"] = (
                f"el tramo equivalente de {anterior['etiqueta']} no "
                "tiene cifra con ese recorte: sin comparación fiable")
        pares.append(par)
    return {"pares": pares, "acotada": acotada,
            "ventanas": ventanas}


def _fecha_desde_clave(clave: str, granularidad: str) -> datetime:
    """Inicio de ventana desde su clave ordenable de cubeta."""
    if granularidad == "mes":
        ano, mes = clave.split("-")[:2]
        return datetime(int(ano), int(mes), 1)
    if granularidad == "ano":
        return datetime(int(clave), 1, 1)
    ano, mes, dia = clave.split("-")[:3]
    return datetime(int(ano), int(mes), int(dia))



def contexto_salud_receta(
    salida: dict, perfil: dict, receta: dict,
    filtros: list[dict] | None,
) -> str | None:
    """Extremos/imposibles de la cifra vigilada dentro del recorte.

    Para el episodio F6 G2 (matriz G2-17): si la cifra incluye
    valores que la salud F2 ya señala, el episodio lo declara en su
    detalle en vez de gritar solo el umbral. La alerta generada
    sigue en su pieza; esto no la duplica como episodio.
    """
    columna_nombre = receta.get("medida") or receta.get("columna")
    if not columna_nombre:
        return None
    columna = _perfil_columna(perfil, columna_nombre)
    extremos = columna.get("extremos") or {}
    buscados = set(extremos.get("valores") or extremos.get("ejemplos") or [])
    if not buscados:
        return None
    filas = salida.get("filas") or []
    cache = _cache_de(perfil)
    numeros = cache.get("numeros", {}).get(columna_nombre)
    presentes = []
    for indice, fila in enumerate(filas):
        if not _pasa_filtros(fila, filtros, perfil):
            continue
        valor = numeros[indice] if numeros is not None else _numero(
            fila.get(columna_nombre), columna.get("tipo") or "numero")
        if valor is not None and valor in buscados:
            presentes.append(valor)
    if not presentes:
        return None
    texto = _texto_extremos_en(columna, presentes)
    if not texto:
        return None
    return (
        "Ojo con la salud de esta cifra: " + texto
        + " La alerta de salud de la pieza lo sigue diciendo en su "
        "sitio; este aviso no la sustituye.")


def _frescura_llana(perfil: dict, ahora: datetime | None = None) -> str:
    """Reloj de cabecera F4 G1: llegada y ejecución, sin mezclar.

    Antes decía «actualizado hace X» desde la hora de ejecución:
    reejecutar hoy un archivo de hace un mes fingía frescura. Ahora
    manda la llegada de la alimentadora más antigua y la ejecución
    se dice como ejecución. ``ahora`` inyectable para sembrar QA.
    Corrección QA 0.11.133: el dato nuevo, la recarga idéntica y la
    fecha futura se miran por alimentadora, no solo en la más
    antigua, y ninguna esconde a las demás en combinación.
    """
    estado = perfil.get("estado_datos") or {}
    ejecutado = estado.get("ejecutado_en")
    ahora = ahora or datetime.now(UTC)
    if ahora.tzinfo is None:
        ahora = ahora.replace(tzinfo=UTC)
    resumen = _resumen_llegada(perfil, ahora=ahora)
    fuentes = resumen["fuentes"]
    por_nombre = {str(f.get("nombre") or "Fuente"): f for f in fuentes}
    partes: list[str] = []
    if fuentes:
        llegada = _instante(resumen["llegada_en"])
        nombre = resumen["fuente_mas_antigua"]
        if resumen["sin_cargar"]:
            nombres = ", ".join(f"«{n}»" for n in resumen["sin_cargar"])
            partes.append(f"{nombres} aún sin cargar")
        elif llegada and llegada <= ahora:
            if resumen["es_foto"]:
                partes.append(
                    f"datos de foto fija de {_hace((ahora - llegada).total_seconds())}"
                    ", no se actualiza")
            else:
                texto = f"datos llegados {_hace((ahora - llegada).total_seconds())}"
                if len(fuentes) > 1 and nombre:
                    texto += f" (lo más antiguo, «{nombre}»)"
                partes.append(texto)
        # Fecha futura de cualquier alimentadora, aunque una vieja
        # mande el resumen: se declara, no se disfraza de «hace -N»
        # ni se esconde tras la más antigua.
        for nombre_futura in resumen["futuras"]:
            fuente = por_nombre.get(nombre_futura) or {}
            partes.append(
                f"la llegada de «{nombre_futura}» tiene fecha futura "
                f"({_momento_madrid(fuente.get('llegada_en'))}): "
                "revisa el reloj del equipo")
        if resumen["nuevas_sin_ejecutar"]:
            detalle = ", ".join(
                f"«{n}» llegó {_hace((ahora - _instante(por_nombre[n]['llegada_en'])).total_seconds())}"
                for n in resumen["nuevas_sin_ejecutar"])
            partes.append(
                "llegó dato nuevo y lo que se ve es de la ejecución "
                f"anterior ({detalle})")
        elif resumen["identicas_sin_ejecutar"]:
            nombres = ", ".join(
                f"«{n}»" for n in resumen["identicas_sin_ejecutar"])
            partes.append(
                f"la última recarga de {nombres} era idéntica a la "
                "anterior, así que los datos no han cambiado")
    momento_ej = _instante(ejecutado)
    if not ejecutado:
        partes.append("sin ejecutar todavía")
    elif momento_ej and momento_ej > ahora:
        partes.append(
            f"la ejecución tiene fecha futura ({_momento_madrid(ejecutado)}): "
            "revisa el reloj del equipo")
    elif momento_ej:
        partes.append(f"ejecutado {_hace((ahora - momento_ej).total_seconds())}")
    else:
        partes.append(str(estado.get("etiqueta") or "sin ejecutar"))
    texto = " · ".join(partes)
    codigo = estado.get("codigo")
    if codigo and codigo not in ("actual", "sin_ejecutar", "cambios_sin_ejecutar"):
        return f"{estado.get('etiqueta') or 'datos no al día'} · {texto}"
    if codigo == "cambios_sin_ejecutar" and (
        not fuentes
        or (resumen["identicas_sin_ejecutar"]
            and not resumen["solo_recarga_identica"]
            and not resumen["nuevas_sin_ejecutar"])
    ):
        # Cambios que el reloj no explica (un paso editado junto a
        # la recarga idéntica) se declaran; si lo único nuevo es
        # idéntico, no se promete un cambio que no existe.
        return f"{estado.get('etiqueta') or 'cambios sin ejecutar'} · {texto}"
    return texto

def _fin_periodo(inicio: datetime, granularidad: str) -> datetime:
    return _siguiente_periodo(inicio, granularidad) - timedelta(days=1)


def _aviso_periodo_parcial(perfil: dict, seleccion: Any) -> str | None:
    """El último periodo aún no ha terminado en los datos (D6).

    Seis meses completos y un día de julio no es una caída del
    96 %: es un periodo incompleto y se dice antes de comparar.
    Solo avisa del periodo que se está mirando (el último), no de
    periodos pasados ya cerrados.
    """
    rango = perfil.get("rango_tiempo") or {}
    if not rango.get("desde") or not rango.get("hasta"):
        return None
    if rango.get("foto_periodica"):
        # Foto mensual/semanal cerrada: el 15 de cada mes es el dato
        # del mes, no un periodo a medias (QA 0.11.66, F2-13).
        return None
    if seleccion is None:
        return None
    if perfil.get("periodos") is not None and len(perfil["periodos"]) <= 1:
        # Sin periodo anterior no hay comparación equivalente que
        # declarar (D21′ re-QA 0.11.104): un solo día por horas
        # decía «solo un periodo» y a la vez «incompleto;
        # comparación equivalente», contradiciéndose.
        return None
    if seleccion != "ultimo":
        # Un periodo concreto que no es el último ya cerró; si es
        # el último, su clave coincide con la del dato más nuevo.
        periodos = perfil.get("periodos") or []
        if not periodos or seleccion != periodos[-1]["valor"]:
            return None
    granularidad = rango.get("granularidad_comparacion") or "mes"
    if granularidad == "hora":
        return None
    try:
        hasta = datetime.fromisoformat(str(rango["hasta"]))
    except ValueError:
        return None
    _clave, etiqueta, inicio = _clave_periodo(hasta, granularidad)
    fin = _fin_periodo(inicio, granularidad)
    if granularidad == "dia":
        # Día con horas: incompleto si aún no llega a su última
        # hora; sin hora en los datos, el día está cerrado.
        if rango.get("tipo_temporal") != "fecha_hora":
            return None
        if hasta.hour == 23:
            # La última hora del día está en los datos (00-23):
            # no se declara incompleto un día cubierto porque
            # el último dato sea de las 23:15 (D1 re-QA 0.11.106).
            return None
        if hasta.time() >= datetime.max.time().replace(microsecond=0):
            return None
        return (
            f"El último periodo ({etiqueta}) está incompleto: los "
            f"datos llegan hasta las {hasta.strftime('%H:%M')} y el "
            "día no ha terminado. Se compara con el mismo tramo "
            "del día anterior, no con el día completo."
        )
    if hasta.date() >= fin.date():
        return None
    # Concordancia (observado QA67): «la semana», no «el semana»;
    # mes, año y día van con «el».
    nombres = {
        "mes": "el mes", "semana": "la semana",
        "ano": "el año", "dia": "el día",
    }
    return (
        f"El último periodo ({etiqueta}) está incompleto: los datos "
        f"llegan hasta el {hasta.strftime('%d/%m/%Y')} y "
        f"{nombres.get(granularidad, 'el periodo')} termina el "
        f"{fin.strftime('%d/%m/%Y')}. Se compara con el tramo "
        "equivalente del periodo anterior, no con el periodo "
        "completo: el recorte no es una caída ni una subida."
    )


def _aviso_periodo_parcial_corto(perfil: dict, seleccion: Any) -> str | None:
    """Versión visible en tarjeta del periodo incompleto: la frase
    entera sigue en avisos, procedencia y vista ampliada; en la
    tarjeta compacta se recortaba (re-QA entera F2-4/F2-5)."""
    if not _aviso_periodo_parcial(perfil, seleccion):
        return None
    rango = perfil.get("rango_tiempo") or {}
    hasta = str(rango.get("hasta") or "")[:10]
    fecha = f"{hasta[8:]}/{hasta[5:7]}/{hasta[:4]}" if len(hasta) == 10 else hasta
    return f"Incompleto hasta {fecha}; comparación equivalente."


def _extremo_corto(texto: str | None) -> str | None:
    if not texto:
        return None
    return texto.replace(": incluido tal cual.", " incluido.")


def _avisos_negocio(
    salida: dict, perfil: dict, seleccion: Any, filtros_extra: list[dict] | None
) -> list[tuple[int, str, str, str]]:
    """Alertas de negocio coherentes con los indicadores (D4/D8).

    Una caída del 90 % o un «% pagado» en rojo no conviven con un
    «Sin alertas» verde: la pieza de alertas y la cabecera dicen
    lo mismo que el semáforo del indicador.
    """
    avisos: list[tuple[int, str, str, str]] = []
    if not perfil.get("temporal") or seleccion == "todo":
        seleccion_efectiva = seleccion
    else:
        seleccion_efectiva = seleccion or "ultimo"
    parcial = _aviso_periodo_parcial(perfil, seleccion_efectiva)
    cobertura = 1.0
    if parcial:
        rango = perfil.get("rango_tiempo") or {}
        try:
            hasta = datetime.fromisoformat(str(rango["hasta"]))
            granularidad = rango.get("granularidad_comparacion") or "mes"
            _c, _e, inicio = _clave_periodo(hasta, granularidad)
            total_dias = (_siguiente_periodo(inicio, granularidad) - inicio).days
            cobertura = ((hasta.date() - inicio.date()).days + 1) / max(1, total_dias)
        except (ValueError, KeyError):
            cobertura = 0.0
        # Alerta solo si el periodo va muy incompleto; a mitad de
        # mes el aviso vive en el indicador sin pintar ámbar toda
        # la cabecera (la variación normal no es alarma).
        if cobertura < 0.34:
            avisos.append((1, "ambar", "Último periodo incompleto", parcial))
    filas, anteriores, sin_comparacion, indices, indices_ant = _filas_periodo(
        salida, perfil, seleccion_efectiva
    )
    todas = salida.get("filas") or []
    if filtros_extra:
        indices = [i for i in indices if _pasa_filtros(todas[i], filtros_extra, perfil)]
        indices_ant = [i for i in indices_ant if _pasa_filtros(todas[i], filtros_extra, perfil)]
        anteriores = [todas[i] for i in indices_ant]
    cache = _cache_de(perfil)
    medida = perfil.get("medida_principal") or perfil.get("medida_media")
    if medida and anteriores and not sin_comparacion:
        perfil_medida = next((c for c in perfil["columnas"] if c["nombre"] == medida), {})
        numeros = cache.get("numeros", {}).get(medida)

        def agregado(idxs: list[int]) -> float | None:
            valores = (
                [numeros[i] for i in idxs if numeros is not None and numeros[i] is not None]
                if numeros is not None
                else []
            )
            if not valores:
                return None
            if perfil_medida.get("agregacion") in ("media", "porcentaje"):
                return sum(valores) / len(valores)
            return sum(valores)

        actual, anterior = agregado(indices), agregado(indices_ant)
        if actual is not None and anterior:
            variacion = 100 * (actual - anterior) / anterior
            llano = _nombre_llano(medida)
            # La variación ya es equivalente si el periodo va
            # incompleto: una caída aquí no es el recorte. Con
            # cobertura muy baja manda el aviso de incompleto
            # (un solo día no declara caída fuerte).
            if variacion <= -50 and (not parcial or cobertura >= 0.5):
                detalle_caida = (
                    f"De {anterior:,.0f} a {actual:,.0f} en el periodo que miras. "
                    "Mira el desglose para ver qué parte tira hacia abajo."
                ).replace(",", ".")
                if parcial:
                    detalle_caida += f" Ojo: {parcial}"
                avisos.append(
                    (
                        1,
                        "rojo",
                        (f"Caída fuerte de {llano}: {variacion:.0f} % "
                        + ("frente al tramo equivalente del periodo anterior"
                           if parcial else "frente al periodo anterior")
                        ).replace("-", "−"),
                        detalle_caida,
                    )
                )
            elif parcial and variacion <= -20:
                detalle_baja = (
                    f"{llano.capitalize()} baja un {abs(variacion):.0f} % "
                    "frente al tramo equivalente del periodo anterior. "
                    + parcial
                )
                if not any(a[2] == "Último periodo incompleto" for a in avisos):
                    avisos.append((1, "ambar", "Último periodo incompleto", detalle_baja))
            elif not parcial and variacion <= -20:
                avisos.append(
                    (
                        2,
                        "ambar",
                        f"{llano.capitalize()} baja un {abs(variacion):.0f} % "
                        "frente al periodo anterior",
                        f"De {anterior:,.0f} a {actual:,.0f} en el periodo que miras.".replace(
                            ",", "."
                        ),
                    )
                )
    for columna in perfil["columnas"]:
        if columna["rol"] != "booleana" or not columna.get("utilizable", columna["sana"]):
            continue
        booleanos_cache = cache.get("booleanos", {}).get(columna["nombre"])
        if booleanos_cache is None:
            continue
        valores = [booleanos_cache[i] for i in indices if booleanos_cache[i] is not None]
        if not valores:
            continue
        pct = 100 * sum(valores) / len(valores)
        llano = _nombre_llano(columna["nombre"])
        if columna.get("direccion") == "menor_mejor":
            nivel = "rojo" if pct > 50 else "ambar" if pct > 20 else None
            umbral = "verde hasta el 20 %, ámbar hasta el 50 %"
        else:
            nivel = "rojo" if pct < 50 else "ambar" if pct < 80 else None
            umbral = "verde desde el 80 %, ámbar desde el 50 %"
        if nivel:
            avisos.append(
                (
                    1 if nivel == "rojo" else 2,
                    nivel,
                    f"% {llano} en {'ámbar' if nivel == 'ambar' else nivel}: "
                    f"{pct:.0f} % en el periodo que miras",
                    f"Semáforo declarado en su indicador: {umbral}.",
                )
            )
        break
    return avisos


def _avisos_salud(
    salida: dict, perfil: dict, seleccion: Any = "ultimo", filtros_extra: list[dict] | None = None
) -> list[tuple[str, str, str]]:
    """Avisos ordenados por lo que impide decidir, no por columna.

    La medida de dinero/volumen rota y la temporal rota encabezan
    la alerta y la cabecera (última vuelta F2, F2-11): antes un
    «pagado» imposible en una columna anterior tapaba que el
    importe estaba roto y no había total en la pantalla.
    """
    # (prioridad, nivel, mensaje, detalle); menor prioridad, antes.
    avisos: list[tuple[int, str, str, str]] = []
    # D9 re-QA 0.11.103: extremo y negativos se cuentan en el
    # universo que se mira (periodo + filtros). Con rango ≥200 el
    # −999 quedaba fuera y la alerta seguía «extremo incluido en
    # todas las cifras». Sin filas guardadas completas no se
    # acota: la salud es de la salida entera declarada.
    indices_mirados: list[int] | None = None
    if perfil.get("completo", True):
        _f, _a, _s, indices_mirados, _ia = _filas_periodo(
            salida, perfil, seleccion)
        todas_miradas = salida.get("filas") or []
        if filtros_extra:
            indices_mirados = [
                i for i in indices_mirados
                if _pasa_filtros(todas_miradas[i], filtros_extra, perfil)]

    memo_mirados: dict[str, list[float] | None] = {}

    def valores_mirados(columna: dict) -> list[float] | None:
        if indices_mirados is None:
            return None
        # F8 G1 corrección: una sola pasada por columna y llamada
        # (negativos y extremos miraban la misma columna dos veces).
        if columna["nombre"] in memo_mirados:
            return memo_mirados[columna["nombre"]]
        cache_num = _cache_de(perfil).get("numeros", {}).get(columna["nombre"])
        if cache_num is not None:
            valores = [
                cache_num[i] for i in indices_mirados
                if cache_num[i] is not None]
        else:
            todas_miradas = salida.get("filas") or []
            valores = [
                n for n in (
                    _numero(todas_miradas[i].get(columna["nombre"]),
                            columna["tipo"])
                    for i in indices_mirados)
                if n is not None]
        memo_mirados[columna["nombre"]] = valores
        return valores

    estado = (perfil.get("estado_datos") or {}).get("codigo")
    # Corrección QA 0.11.133 p8: si lo único posterior a la
    # ejecución es una recarga idéntica, las cifras enseñadas son
    # las de esos mismos datos; el chip no promete un cambio que
    # la procedencia niega. Otro cambio a la vez (paso editado,
    # dato nuevo, fecha futura) mantiene el aviso.
    resumen_reloj = _resumen_llegada(perfil, salida)
    solo_identica = (
        estado == "cambios_sin_ejecutar"
        and resumen_reloj["solo_recarga_identica"])
    if estado and estado != "actual" and not solo_identica:
        avisos.append(
            (
                2,
                "ambar",
                "Estos datos no están al día",
                "Es el resultado anterior: pulsa «▶ Ejecutar "
                "transformación» en este Dashboard para decidir con "
                "cifras de hoy.",
            )
        )
    # Fecha futura (corrección QA 0.11.133 p12): el chip no dice
    # «Sin alertas» mientras la cabecera declara una llegada con
    # fecha futura; la alerta nombra esa fuente.
    for nombre_futura in resumen_reloj["futuras"]:
        avisos.append(
            (
                2,
                "ambar",
                f"La llegada de «{nombre_futura}» tiene fecha futura",
                "Revisa el reloj del equipo: esa fecha de llegada "
                "no puede ser de hoy todavía.",
            )
        )
    if perfil.get("limite_modo") == "agregar":
        # Corrección 3 G3 p.14: con agregar elegido la cabecera y la
        # pieza alertas dicen agregado, no muestra declarada.
        avisos.append(
            (
                2,
                "ambar",
                "Volumen grande: agregado antes de pintar",
                f"La salida tiene {_miles(perfil['num_filas'])} "
                f"filas y se mira agregada en "
                f"{_miles(perfil['filas_guardadas'])} grupos por mes "
                "y categoría: las sumas conservan el total exacto; "
                "el conteo cuenta grupos.",
            )
        )
    elif not perfil.get("completo", True):
        if perfil.get("muestra_limite") \
                or perfil.get("limite_modo") == "muestra":
            # Muestra de espera dentro del límite (G2 p.9): no es
            # volumen grande; se dice espera y dónde deshacerla.
            dentro = int(perfil.get("limite_total_real")
                         or perfil["num_filas"]) <= FILAS_PROMETIDAS
            avisos.append(
                (
                    2,
                    "ambar",
                    ("Muestra declarada por la espera" if dentro
                     else "Volumen grande: muestra declarada"),
                    f"La salida tiene {_miles(perfil['num_filas'])} "
                    f"filas y se miran {_miles(perfil['filas_guardadas'])} "
                    "de muestra repartida: ninguna cifra de la "
                    "muestra es el total; "
                    + ("vuelve a las cifras enteras desde el aviso "
                       "del panel cuando quieras."
                       if dentro else
                       "agregar antes de pintar da el total "
                       "conservado."),
                )
            )
        else:
            avisos.append(
                (
                    2,
                    "ambar",
                    "Volumen grande: solo se guarda una muestra",
                    f"La salida tiene {_miles(perfil['num_filas'])} filas y guardadas "
                    f"{_miles(perfil['filas_guardadas'])}: los agregados del arranque no "
                    "se presentan como totales.",
                )
            )
    descartadas = int(perfil.get("descartadas") or 0)
    if descartadas:
        entrada = int(perfil.get("filas_entrada") or perfil["num_filas"] + descartadas)
        rojo = bool(entrada and descartadas * 4 >= entrada)
        con_descartes = [
            c for c in perfil["columnas"] if c.get("descartadas")]
        detalle_descartes = (
            "Esas filas no están en ninguna cifra de esta pantalla; "
            "revisa en «3 · Trabajo» por qué quedaron fuera."
        )
        if con_descartes:
            # D10: la alerta nombra las columnas que traen los
            # descartes en la primera frase (la visible corta);
            # no figuran sanas en el perfil.
            detalle_descartes = (
                "Columnas con filas descartadas: " + ", ".join(
                    f"«{_nombre_llano(c['nombre'])}» ({_miles(c['descartadas'])})"
                    for c in con_descartes) + ". " + detalle_descartes)
        avisos.append(
            (
                0 if rojo else 2,
                "rojo" if rojo else "ambar",
                f"{_miles(descartadas)} de {_plural(entrada, 'fila', 'filas')} descartadas al ejecutar",
                detalle_descartes,
            )
        )

    def texto_huecos(columna: dict) -> str:
        # Coherente con el desglose (re-QA final4, D7): los huecos
        # de la dimensión SÍ entran en el reparto como «sin X»
        # para que el total cuadre; decir que «las cifras suman
        # solo las filas con valor» lo contradecía en pantalla.
        if columna["nombre"] in (
            perfil.get("dimension_explica"),
            perfil.get("segunda_dimension"),
        ):
            return (
                f"En el reparto entran como «sin {_nombre_llano(columna['nombre'])}» "
                "para que el total cuadre; no se reparten entre las "
                "categorías con valor."
            )
        if columna["nombre"] == perfil.get("temporal"):
            return (
                "Un periodo sin valores se declara sin datos, no "
                "como cero, y la línea no puentea el hueco."
            )
        return (
            "Las cifras suman solo las filas con valor; los huecos "
            "no cuentan como cero y un periodo sin valores se "
            "declara sin datos."
        )

    def es_medida_que_manda(columna: dict) -> bool:
        return columna["rol"] == "numerica" and (
            columna.get("es_dinero") or columna.get("es_volumen")
        )

    for columna in perfil["columnas"]:
        manda = es_medida_que_manda(columna) or columna["rol"] == "temporal"
        if columna["rol"] != "texto" and columna["pct_vacios"] >= 50 and columna["vacios"]:
            # Columna rota por huecos (la mitad exacta ya no es
            # sana, F2-11): se avisa aunque no alimente ninguna
            # pieza; verde con una columna al 50 % vacía sería
            # salud fingida. La frase debe ser verdad: si no
            # alimenta piezas, no se dice que entre en el reparto.
            alimenta = columna["nombre"] in (
                perfil.get("medida_principal"),
                perfil.get("dimension_explica"),
                perfil.get("temporal"),
            )
            if es_medida_que_manda(columna) and not alimenta:
                detalle = (
                    f"Es la medida que debería mandar y con más de la mitad "
                    f"de huecos no se propone el total de «{_nombre_llano(columna['nombre'])}»: "
                    "sumaría solo una parte y parecería el total. "
                    "Corrige en «3 · Trabajo»."
                )
            elif es_medida_que_manda(columna):
                detalle = texto_huecos(columna)
            elif columna["rol"] == "temporal":
                detalle = (
                    "Sin filtro de periodo ni tendencia fiables: el "
                    "desglose sustituye a la tendencia y no se inventa "
                    "comparación. Corrige en «3 · Trabajo»."
                )
            elif alimenta:
                detalle = texto_huecos(columna)
            else:
                detalle = (
                    "No se propone ninguna pieza sobre ella: con la "
                    "mitad o más de huecos no es una columna sana "
                    "para repartir ni para sumar."
                )
            avisos.append(
                (
                    0 if manda else 1 if columna["pct_vacios"] >= 75 else 2,
                    "rojo" if columna["pct_vacios"] >= 75 or manda else "ambar",
                    f"«{_nombre_llano(columna['nombre'])}» está vacía en el "
                    f"{columna['pct_vacios']:.0f} % de las filas",
                    detalle,
                )
            )
        elif columna["rol"] == "temporal" and columna["vacios"]:
            # Fecha con huecos (F2-11): esas filas quedan fuera del
            # filtro de periodo y de la tendencia; callarlo haría
            # que el total del periodo pareciera el de toda la salida.
            avisos.append(
                (
                    1 if columna["pct_vacios"] >= 25 else 2,
                    "ambar",
                    f"«{_nombre_llano(columna['nombre'])}» falta en el {columna['pct_vacios']:.0f} % de las filas",
                    f"{_plural(columna['vacios'], 'fila', 'filas')} sin fecha quedan "
                    "fuera del filtro de periodo y de la tendencia: las cifras "
                    "del periodo no incluyen esas filas.",
                )
            )
        elif (
            columna["nombre"] in (perfil.get("medida_principal"), perfil.get("dimension_explica"))
            and columna["vacios"]
        ):
            avisos.append(
                (
                    2,
                    "ambar",
                    f"«{_nombre_llano(columna['nombre'])}» tiene {_plural(columna['vacios'], 'hueco', 'huecos')}",
                    texto_huecos(columna),
                )
            )
        elif (
            columna["rol"] != "texto"
            and columna["pct_vacios"] >= 20
            and columna["vacios"]
        ):
            # Huecos del 20-25 % no son columna sana aunque se
            # proponga sobre ella (QA entera 0.11.101, F2-16):
            # categoria/importe rotos figuraban sanos en silencio.
            # Una dimensión propuesta (p. ej. el mapa) con un cuarto
            # de huecos no es salud verde: su reparto las enseña
            # como «sin valor» y hay que decirlo.
            avisos.append(
                (
                    2,
                    "ambar",
                    f"«{_nombre_llano(columna['nombre'])}» está vacía en el "
                    f"{columna['pct_vacios']:.0f} % de las filas",
                    texto_huecos(columna)
                    if columna["nombre"]
                    in (perfil.get("dimension_explica"), perfil.get("segunda_dimension"))
                    else "Si se propone su reparto, los huecos entran "
                    f"como «sin {_nombre_llano(columna['nombre'])}» para que el total cuadre."
                    if columna["rol"] in ("geografica", "categorica")
                    else "Las cifras suman solo las filas con valor; "
                    "los huecos no cuentan como cero.",
                )
            )
        # Negativos en dinero/volumen: pueden ser devoluciones,
        # pero no pasan en silencio ni se excluyen (F2-16). Se
        # cuentan en lo mirado: filtrados fuera no entran en las
        # cifras y no se afirma que cuentan (D9).
        if (
            (columna.get("es_dinero") or columna.get("es_volumen"))
            and columna.get("negativos")
        ):
            mirados_neg = valores_mirados(columna)
            negativos_mirados = (
                sum(1 for v in mirados_neg if v < 0)
                if mirados_neg is not None
                else int(columna["negativos"])
            )
            if negativos_mirados:
                avisos.append(
                    (
                        3,
                        "ambar",
                        f"«{_nombre_llano(columna['nombre'])}» trae "
                        f"{_plural(negativos_mirados, 'valor negativo', 'valores negativos')}",
                        "Cuentan tal cual en las cifras que miras (pueden ser "
                        "devoluciones o ajustes); si no esperabas negativos, "
                        "revísalos en «3 · Trabajo».",
                    )
                )
        if columna["imposibles"]:
            if es_medida_que_manda(columna):
                mensaje = (
                    f"«{_nombre_llano(columna['nombre'])}» está roto: "
                    f"{_plural(columna['imposibles'], 'valor imposible', 'valores imposibles')}"
                )
                detalle = (
                    "Es la medida que debería mandar y esos valores no "
                    f"encajan: no hay total de «{_nombre_llano(columna['nombre'])}» en esta "
                    "pantalla y quedan fuera de las cifras; corrige en "
                    "«3 · Trabajo»."
                )
            elif columna["rol"] == "temporal":
                mensaje = (
                    f"«{_nombre_llano(columna['nombre'])}» está rota: "
                    f"{_plural(columna['imposibles'], 'valor imposible', 'valores imposibles')}"
                )
                detalle = (
                    "Sin filtro de periodo ni tendencia fiables: el "
                    "desglose sustituye a la tendencia y no se inventa "
                    "comparación. Corrige en «3 · Trabajo»."
                )
            else:
                mensaje = (
                    f"«{_nombre_llano(columna['nombre'])}» trae "
                    f"{_plural(columna['imposibles'], 'valor imposible', 'valores imposibles')}"
                )
                detalle = (
                    "No encajan en su tipo y quedan fuera de las cifras; "
                    "corrige en el lienzo de Trabajo."
                )
            avisos.append((0 if manda else 1, "rojo", mensaje, detalle))
    for columna in perfil["columnas"]:
        # D9: solo si el extremo está en lo mirado; fuera del
        # filtro no entra en ninguna cifra de la pantalla. F8 G1
        # corrección: sin extremos buscados no se reparsea la
        # columna entera como número (fecha/provincia/cliente
        # costaban 300.000 parseos por recálculo con 100.000
        # filas); el aviso resultante es el mismo: ninguno.
        extremos_col = columna.get("extremos") or {}
        buscados_ext = extremos_col.get("valores") \
            or extremos_col.get("ejemplos")
        if indices_mirados is not None and not buscados_ext:
            continue
        mirados_ext = valores_mirados(columna)
        texto_ext = (
            _texto_extremos_en(columna, mirados_ext)
            if mirados_ext is not None
            else _texto_extremos(columna)
        )
        if texto_ext:
            imposible = bool((columna.get("extremos") or {}).get("imposibles"))
            avisos.append(
                (
                    0 if imposible else 1,
                    "rojo" if imposible else "ambar",
                    texto_ext.split(":")[0],
                    "Incluido tal cual en las cifras que miras para que "
                    "cuadren; corrígelo en «3 · Trabajo» si es error.",
                )
            )
    duplicadas = int(perfil.get("duplicadas") or 0)
    total_filas = int(perfil.get("num_filas") or 0)
    if duplicadas >= 3 and total_filas and duplicadas * 20 >= total_filas:
        # ≥5 % de filas repetidas exactas: por debajo puede ser
        # repetición legítima de un agregado (F2-16).
        avisos.append(
            (
                3,
                "ambar",
                f"{_plural(duplicadas, 'fila repetida exacta', 'filas repetidas exactas')}",
                "Cuentan tal cual en todas las cifras; si no esperabas "
                "repetidas, quita duplicados en «3 · Trabajo».",
            )
        )
    avisos.extend(_avisos_negocio(salida, perfil, seleccion, filtros_extra))
    orden = {"rojo": 0, "ambar": 1, "verde": 2}
    avisos.sort(key=lambda aviso: (aviso[0], orden[aviso[1]]))
    return [(nivel, mensaje, detalle) for _prio, nivel, mensaje, detalle in avisos]


def _periodo_contexto(perfil: dict) -> str:
    """Periodo llano y corto para la cabecera (D5: sin truncar)."""
    rango = perfil.get("rango_tiempo") or {}
    periodo = _plural(int(perfil["num_filas"]), "fila", "filas")
    if rango.get("desde"):
        desde, hasta = str(rango["desde"])[:10], str(rango.get("hasta"))[:10]
        periodo += f" · {desde[8:]}/{desde[5:7]}/{desde[:4]} a {hasta[8:]}/{hasta[5:7]}/{hasta[:4]}"
    elif _texto_temporal_rota(perfil):
        periodo += f" · {_texto_temporal_rota(perfil)}: sin filtro de periodo"
    elif not perfil.get("temporal"):
        periodo += " · sin columna temporal"
    if perfil.get("descartadas"):
        entrada = int(perfil.get("filas_entrada") or perfil["num_filas"] + perfil["descartadas"])
        periodo += f" · {_miles(perfil['descartadas'])} de {_miles(entrada)} descartadas"
    return periodo


def _texto_contexto(salida: dict, perfil: dict) -> str:
    estado = (perfil.get("estado_datos") or {}).get("etiqueta") or "sin ejecutar"
    if _resumen_llegada(perfil, salida)["tarde"]:
        # Corrección 6 F8 G4 p.6: ni la pieza de contexto dice
        # «al día» con fuente tarde.
        estado = "fuente tarde según su cadencia declarada"
    return f"{perfil['nombre']} · {_periodo_contexto(perfil)} · {estado}"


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


def _contexto_reloj(
    salida: dict, perfil: dict, alerta: dict | None, calculo: str
) -> dict:
    """Contexto de cabecera con reloj, con o sin filas que componer."""
    resumen = _resumen_llegada(perfil, salida)
    return {
        "que_se_mira": perfil["nombre"],
        # Sin filas no hay periodo ni columna rota que declarar:
        # solo el conteo, que es la verdad de la salida vacía.
        "periodo": ("0 filas" if not int(perfil.get("num_filas") or 0)
                    else _periodo_contexto(perfil)),
        "frescura": _frescura_llana(perfil),
        "ejecutado_en": (perfil.get("estado_datos") or {}).get("ejecutado_en"),
        # F4 G1: reloj estructurado para que la cabecera avance el
        # «hace X» sin recargar; llegada y ejecución separadas.
        "reloj": resumen,
        "llegada_en": resumen["llegada_en"],
        "fuentes": resumen["fuentes"],
        "alerta": alerta,
        "procedencia": _procedencia(salida, perfil, calculo),
    }


def componer_arranque(salida: dict,
                      perfil: dict | None = None) -> dict[str, Any]:
    """Primera pantalla compuesta desde una salida final, o el vacío.

    Con ``perfil`` ya calculado para estas mismas filas (caché por
    huella del servicio, F8 G1) no se reperfila la salida entera.

    Returns:
        Dict {hay_datos, motivo, perfil, contexto, definicion,
        propuestas}: la definición es el armazón en una pantalla
        (indicadores, tendencia o desglose principal, desglose,
        detalle y alertas) y las propuestas son piezas extra
        aceptables, quitables o cambiables.
    """
    if perfil is None:
        perfil = perfilar_salida(salida)
    filas = salida.get("filas") or []
    if not filas or not perfil["columnas"]:
        # Vacío ya ejecutado (D5 QA ciega 0.11.105): la salida
        # existe, tiene columnas y se ejecutó, pero salió con
        # 0 filas. Decir «termina un flujo y ejecuta» miente
        # sobre lo que falta: no falta ejecutar, faltan filas.
        estado_salida = (salida.get("estado_datos") or {}).get("codigo")
        ejecutada = bool(perfil["columnas"]) and estado_salida in (
            "actual", "cambios_sin_ejecutar", "parcial")
        if ejecutada:
            motivo_vacio = (
                f"«{perfil['nombre']}» ya está ejecutada y ha salido "
                "con 0 filas: no falta ejecutar, es que ninguna fila "
                "ha llegado a la salida. Revisa en «3 · Trabajo» la "
                "fuente y los filtros o pasos que apartan filas; en "
                "cuanto salgan filas y vuelvas a ejecutar, esta "
                "pantalla nace compuesta con tus datos."
            )
        else:
            motivo_vacio = (
                "Todavía no hay una salida final con filas que mirar. "
                "Primer paso: termina un flujo en una Salida y pulsa "
                "«▶ Ejecutar transformación» aquí mismo, en este "
                "Dashboard; la pantalla nace compuesta con tus datos."
            )
        # Corrección QA 0.11.133 p5 (defecto): sin filas que
        # componer el reloj no desaparece. Con alimentadoras, la
        # cabecera dice la llegada y «sin ejecutar todavía» por
        # separado (o la ejecución con 0 filas) y la procedencia
        # nombra cada fuente; sin alimentadoras no hay reloj que
        # enseñar y el contexto sigue nulo. Sin alerta inventada:
        # no hay cifras cuya salud prometer.
        contexto = None
        if _fuentes_de(salida, perfil):
            calculo = (
                "salida ejecutada con 0 filas, sin cifras que enseñar"
                if ejecutada else
                "todavía sin ejecutar, sin cifras que enseñar")
            contexto = _contexto_reloj(salida, perfil, None, calculo)
        return {
            "hay_datos": False,
            "motivo": motivo_vacio,
            "perfil": perfil,
            "contexto": contexto,
            "definicion": None,
            "propuestas": [],
        }
    if not perfil["completo"] and not perfil.get("muestra_limite"):
        # Muestra guardada del almacén: conteo exacto y aviso,
        # nunca agregados de la muestra como si fueran el total.
        # La muestra de límite G3 sí compone el panel entero: sus
        # cifras se declaran de muestra y agregar da el total.
        piezas = [
            _pieza(
                "arranque-registros",
                "indicador",
                "¿Cuántas filas en la salida?",
                {"x": 0, "y": 0, "ancho": 4, "alto": 2},
                {"rol": "indicador_registros", "salida_id": perfil["salida_id"]},
                _procedencia(salida, perfil, "conteo exacto de filas de la salida"),
            ),
            _pieza(
                "arranque-alertas",
                "alerta",
                "¿Algo que avisar?",
                {"x": 4, "y": 0, "ancho": 8, "alto": 2},
                {"rol": "alertas", "salida_id": perfil["salida_id"]},
                _procedencia(salida, perfil, "salud mínima de la salida"),
            ),
            _pieza(
                "arranque-detalle",
                "tabla",
                "¿Qué filas hay? (muestra guardada)",
                {"x": 0, "y": 2, "ancho": 12, "alto": 4},
                {"rol": "detalle", "salida_id": perfil["salida_id"]},
                _procedencia(salida, perfil, "muestra guardada, no el total de filas"),
            ),
        ]
        return _resultado(salida, perfil, piezas, [])
    medida = perfil["medida_principal"]
    # Sin medida sumable, la nota/% manda como media (nunca suma):
    # indicador, tendencia y desglose promedian esa columna.
    medida_efectiva = medida or perfil.get("medida_media")
    agregacion_efectiva = _agregacion_de(perfil, medida_efectiva)
    dimension = perfil["dimension_explica"]
    if not dimension:
        # D6 re-QA 0.11.103: dimensión única (canal «Único» en la
        # constante) no era dimensión y la mitad derecha quedaba
        # vacía sin desglose. Entra como desglose declarado de un
        # solo valor; sin ninguna, la tendencia ocupa todo el ancho.
        unica = next(
            (
                p["nombre"]
                for p in perfil["columnas"]
                if p["rol"] in ("categorica", "geografica", "booleana")
                and p.get("utilizable", p["sana"])
                and p["cardinalidad"] == 1
            ),
            None,
        )
        dimension = unica
    temporal = perfil["temporal"]
    roles_columna = {p["nombre"]: p["rol"] for p in perfil["columnas"]}

    def rol_dimension(columna: str, rol_base: str) -> str:
        # Lo geográfico es mapa desde el armazón (QA 0.11.66,
        # F2-11): ciudad como desglose genérico caía en anillo.
        return "geo" if roles_columna.get(columna) == "geografica" else rol_base

    def titulo_dimension(columna: str) -> str:
        cardinalidad = next(
            (c["cardinalidad"] for c in perfil["columnas"]
             if c["nombre"] == columna), 0)
        return _titulo_pregunta_reparto(
            columna, cardinalidad,
            geografica=roles_columna.get(columna) == "geografica")

    piezas: list[dict[str, Any]] = []
    # Fila de indicadores con comparación.
    if medida_efectiva:
        es_media = agregacion_efectiva in ("media", "porcentaje")
        piezas.append(
            _pieza(
                "arranque-medida",
                "indicador",
                _titulo_pregunta_medida(medida_efectiva, agregacion_efectiva),
                {"x": 0, "y": 0, "ancho": 4, "alto": 2},
                {
                    "rol": "indicador_media" if es_media else "indicador_medida",
                    "salida_id": perfil["salida_id"],
                    "medida": medida_efectiva,
                    "agregacion": agregacion_efectiva,
                },
                _procedencia(
                    salida,
                    perfil,
                    f"media de «{medida_efectiva}» por fila del periodo (no se suma)"
                    if es_media
                    else f"suma de «{medida_efectiva}» de las filas del periodo",
                ),
            )
        )
    piezas.append(
        _pieza(
            "arranque-registros",
            "indicador",
            "¿Cuántas filas?",
            {"x": 4 if medida_efectiva else 0, "y": 0, "ancho": 4, "alto": 2},
            {"rol": "indicador_registros", "salida_id": perfil["salida_id"]},
            _procedencia(salida, perfil, "conteo de filas del periodo"),
        )
    )
    tercera = _tercer_indicador(salida, perfil, medida_efectiva)
    if tercera:
        tercera["posicion"] = {"x": 8 if medida_efectiva else 4, "y": 0, "ancho": 4, "alto": 2}
        piezas.append(tercera)
    # Tendencia principal; sin columna temporal (o con un solo
    # punto, donde la tendencia sería inútil), el desglose la
    # sustituye. Una semana por días y un día por horas tienen
    # tendencia aunque la comparación sea de un solo periodo.
    # Desglose principal top 10 (>20): 12 barras con etiqueta
    # entera no caben en 4×3 sin diminuto (última vuelta F2,
    # F2-7/F2-20). Tendencia y desglose comparten 6×4 y el
    # detalle cede una fila: el armazón sigue en 9 filas.
    cardinalidad_dimension = next(
        (p["cardinalidad"] for p in perfil["columnas"] if p["nombre"] == dimension), 0
    )
    # 7-20 categorías o nombres largos tampoco caben legibles en
    # 4×3 (D1): mismo sitio que el top 10, 6×4, y el detalle cede.
    desglose_top10 = bool(dimension) and cardinalidad_dimension >= 5
    # Sin tendencia, la segunda top 10 también va en el panel:
    # mismo alto útil, detalle cede la fila.
    # Gráficos alto 4 y detalle alto 4: 10 filas que el lienzo
    # compacta a una pantalla; el desglose legible y el detalle
    # con filas no se quitan el alto el uno al otro (D1).
    alto_graficos = 4
    if temporal and (perfil.get("rango_tiempo") or {}).get("puntos_tendencia", 0) >= 2:
        piezas.append(
            _pieza(
                "arranque-tendencia",
                "grafico",
                "¿Cómo va "
                + (_nombre_llano(medida_efectiva) if medida_efectiva else "el volumen")
                + " en el tiempo?",
                {
                    "x": 0,
                    "y": 2,
                    # Sin desglose que la acompañe, todo el ancho:
                    # media pantalla vacía no es armazón (D6).
                    "ancho": 12 if not dimension else 6 if desglose_top10 else 8,
                    "alto": alto_graficos,
                },
                {
                    "rol": "tendencia",
                    "salida_id": perfil["salida_id"],
                    "medida": medida_efectiva,
                    "agregacion": agregacion_efectiva,
                },
                _procedencia(
                    salida,
                    perfil,
                    f"{'media' if agregacion_efectiva in ('media', 'porcentaje') else 'suma'}"
                    f" de «{medida_efectiva}» por periodo"
                    if medida_efectiva
                    else "filas por periodo",
                ),
            )
        )
        if dimension:
            piezas.append(
                _pieza(
                    "arranque-desglose",
                    "grafico",
                    titulo_dimension(dimension),
                    {
                        "x": 6 if desglose_top10 else 8,
                        "y": 2,
                        "ancho": 6 if desglose_top10 else 4,
                        "alto": alto_graficos,
                    },
                    {
                        "rol": rol_dimension(dimension, "desglose"),
                        "salida_id": perfil["salida_id"],
                        "medida": medida_efectiva,
                        "agregacion": agregacion_efectiva,
                        "columna": dimension,
                    },
                    _procedencia(
                        salida,
                        perfil,
                        f"{'media' if agregacion_efectiva in ('media', 'porcentaje') else 'suma'}"
                        f" de «{medida_efectiva}» agrupada por «{dimension}»"
                        if medida_efectiva
                        else f"filas agrupadas por «{dimension}»",
                    ),
                )
            )
    elif dimension:
        # Si la segunda es el top 10 (>20) y el desglose principal
        # es corto, el ancho manda para las 11 barras: principal
        # en 4 y top 10 en 8, legible sin truncar etiquetas.
        cardinalidades = {p["nombre"]: p["cardinalidad"] for p in perfil["columnas"]}
        segunda_top10 = (
            perfil["segunda_dimension"]
            and cardinalidades.get(perfil["segunda_dimension"], 0) > 20
            and cardinalidades.get(dimension, 0) <= 20
        )
        ancho_desglose = (
            4 if segunda_top10
            else 8 if perfil["segunda_dimension"]
            else 12
        )
        piezas.append(
            _pieza(
                "arranque-desglose",
                "grafico",
                titulo_dimension(dimension),
                {"x": 0, "y": 2, "ancho": ancho_desglose, "alto": alto_graficos},
                {
                    "rol": rol_dimension(dimension, "desglose"),
                    "salida_id": perfil["salida_id"],
                    "medida": medida_efectiva,
                    "agregacion": agregacion_efectiva,
                    "columna": dimension,
                },
                _procedencia(
                    salida,
                    perfil,
                    (
                        f"{_texto_temporal_rota(perfil)}: el desglose principal "
                        "sustituye a la tendencia"
                        if _texto_temporal_rota(perfil)
                        else "sin columna temporal, el desglose principal sustituye a la tendencia"
                    ),
                ),
            )
        )
        segunda = perfil["segunda_dimension"]
        if segunda:
            piezas.append(
                _pieza(
                    "arranque-segunda",
                    "grafico",
                    titulo_dimension(segunda),
                    {
                        "x": ancho_desglose,
                        "y": 2,
                        "ancho": 12 - ancho_desglose,
                        "alto": alto_graficos,
                    },
                    {
                        "rol": rol_dimension(segunda, "segunda_dimension"),
                        "salida_id": perfil["salida_id"],
                        "medida": medida_efectiva,
                        "agregacion": agregacion_efectiva,
                        "columna": segunda,
                    },
                    _procedencia(
                        salida,
                        perfil,
                        f"{'media' if agregacion_efectiva in ('media', 'porcentaje') else 'suma'}"
                        f" de «{medida_efectiva}» agrupada por «{segunda}»"
                        if medida_efectiva
                        else f"filas agrupadas por «{segunda}»",
                    ),
                )
            )
    # Detalle y alertas cierran la pantalla, sin hueco si no hubo
    # fila de gráficos que los empuje.
    y_detalle = 2 + alto_graficos if any(pieza["tipo"] == "grafico" for pieza in piezas) else 2
    alto_detalle = 4
    piezas.append(
        _pieza(
            "arranque-detalle",
            "tabla",
            "¿Qué filas lo forman?",
            # Alto 4 (D1): buscador de 44 + cabecera + filas
            # legibles enteras; con desglose top 10 cede a 3
            # para que las 12 barras no queden diminutas.
            {"x": 0, "y": y_detalle, "ancho": 8, "alto": alto_detalle},
            {"rol": "detalle", "salida_id": perfil["salida_id"]},
            _procedencia(salida, perfil, "filas de la salida tal cual, para cuadrar las cifras"),
        )
    )
    piezas.append(
        _pieza(
            "arranque-alertas",
            "alerta",
            "¿Algo que avisar?",
            {"x": 8, "y": y_detalle, "ancho": 4, "alto": alto_detalle},
            {"rol": "alertas", "salida_id": perfil["salida_id"]},
            _procedencia(salida, perfil, "salud mínima y frescura de la salida"),
        )
    )
    propuestas = _propuestas(salida, perfil, piezas)
    return _resultado(salida, perfil, piezas, propuestas)


def _tercer_indicador(salida: dict, perfil: dict, medida: str | None) -> dict | None:
    booleana = next((p for p in perfil["columnas"] if p["rol"] == "booleana" and p.get("utilizable", p["sana"])), None)
    if booleana:
        return _pieza(
            "arranque-proporcion",
            "indicador",
            f"¿% {_nombre_llano(booleana['nombre'])}?",
            {"x": 8, "y": 0, "ancho": 4, "alto": 2},
            {
                "rol": "indicador_booleana",
                "salida_id": perfil["salida_id"],
                "columna": booleana["nombre"],
            },
            _procedencia(salida, perfil, f"porcentaje de filas con «{booleana['nombre']}» en sí"),
        )
    identificador = next(
        (p for p in perfil["columnas"] if p["rol"] == "identificador" and p.get("utilizable", p["sana"])), None
    )
    if identificador:
        return _pieza(
            "arranque-distintos",
            "indicador",
            f"¿Valores distintos de {_nombre_llano(identificador['nombre'])}?",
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
    porcentaje = next(
        (
            p
            for p in perfil["columnas"]
            if p["rol"] == "numerica"
            and p.get("agregacion") in ("media", "porcentaje")
            and p.get("utilizable", p["sana"])
            and p["nombre"] != medida
            # Una coordenada del par latitud/longitud lleva
            # agregación «media» solo para no sumarse: nunca es
            # el tercer indicador («Media de latitud», QA 0.11.95).
            and not p.get("coordenada_par")
        ),
        None,
    )
    if porcentaje:
        # Un porcentaje se promedia, nunca se suma (D3): «Media de
        # descuento» 10 %, no «Total» 100 %.
        return _pieza(
            "arranque-media",
            "indicador",
            f"¿Media de {_nombre_llano(porcentaje['nombre'])}?",
            {"x": 8, "y": 0, "ancho": 4, "alto": 2},
            {
                "rol": "indicador_media",
                "salida_id": perfil["salida_id"],
                "medida": porcentaje["nombre"],
                "agregacion": porcentaje.get("agregacion"),
            },
            _procedencia(
                salida, perfil, f"media de «{porcentaje['nombre']}» por fila (no se suma)"
            ),
        )
    anio = next(
        (p for p in perfil["columnas"] if p.get("agregacion") == "anio" and p.get("utilizable", p["sana"])),
        None,
    )
    if anio:
        return _pieza(
            "arranque-anio",
            "indicador",
            f"¿{_nombre_llano(anio['nombre']).capitalize()} más reciente?",
            {"x": 8, "y": 0, "ancho": 4, "alto": 2},
            {
                "rol": "indicador_anio",
                "salida_id": perfil["salida_id"],
                "columna": anio["nombre"],
                "medida": anio["nombre"],
            },
            _procedencia(
                salida,
                perfil,
                f"{_nombre_llano(anio['nombre'])} mayor de las filas del "
                "periodo: un año no se suma",
            ),
        )
    if medida and _agregacion_de(perfil, medida) == "suma":
        return _pieza(
            "arranque-media",
            "indicador",
            f"¿Media de {_nombre_llano(medida)}?",
            {"x": 8, "y": 0, "ancho": 4, "alto": 2},
            {"rol": "indicador_media", "salida_id": perfil["salida_id"], "medida": medida},
            _procedencia(salida, perfil, f"media de «{medida}» por fila"),
        )
    return None


def _propuestas(salida: dict, perfil: dict, piezas_panel: list[dict]) -> list[dict[str, Any]]:
    """Piezas extra según los datos: aceptar, quitar o cambiar.

    Ninguna propuesta repite una columna que ya se ve en el panel
    ni otra propuesta: aceptar la segunda dimensión y cambiar el
    desglose nunca deja la misma dimensión dos veces.
    """
    medida = perfil["medida_principal"] or perfil.get("medida_media")
    agregacion = _agregacion_de(perfil, medida)
    en_panel = {pieza["id"] for pieza in piezas_panel}
    columna_de_pieza = {
        pieza["id"]: (pieza.get("opciones") or {}).get("arranque", {}).get("columna")
        for pieza in piezas_panel
    }
    columnas_en_panel = {c for c in columna_de_pieza.values() if c}
    perfiles = {p["nombre"]: p for p in perfil["columnas"]}
    propuestas: list[dict[str, Any]] = []
    columnas_propuestas: set[str] = set()

    def reparto(columna: str) -> str:
        return (
            f"{'media' if agregacion in ('media', 'porcentaje') else 'suma'} "
            f"de «{medida}» agrupada por «{columna}»"
            if medida
            else f"filas agrupadas por «{columna}»"
        )

    def titulo_reparto(columna: str) -> str:
        return _titulo_pregunta_reparto(
            columna, perfiles[columna]["cardinalidad"],
            geografica=perfiles[columna]["rol"] == "geografica")

    def posicion_reparto(columna: str) -> dict:
        # Top 10 con etiquetas enteras (D2/D9): ancho y alto de
        # verdad para 10-12 barras horizontales legibles, no 6×3.
        if perfiles[columna]["cardinalidad"] > 20:
            return {"x": 0, "y": 8, "ancho": 8, "alto": 7}
        if perfiles[columna]["rol"] == "geografica":
            return {"x": 0, "y": 8, "ancho": 6, "alto": 4}
        return {"x": 0, "y": 8, "ancho": 6, "alto": 3}

    # D4 re-QA 0.11.103: si el panel ya trae un mapa por
    # comunidades (desglose geo), ninguna propuesta añade otro,
    # aunque sea de otra columna geográfica (municipio frente a
    # provincia): el mapa agregado es el mismo y duplicarlo era
    # el único no cumple de la re-QA.
    geo_ya_en_panel = any(
        (pieza.get("opciones") or {}).get("arranque", {}).get("rol") == "geo"
        for pieza in piezas_panel
    )
    segunda = perfil["segunda_dimension"]
    if (
        segunda
        and segunda not in columnas_en_panel
        and "arranque-segunda" not in en_panel
        and not (geo_ya_en_panel and perfiles[segunda]["rol"] == "geografica")
    ):
        es_geo = perfiles[segunda]["rol"] == "geografica"
        propuestas.append(
            {
                "clave": f"segunda-{_normalizar(segunda)}",
                "titulo": titulo_reparto(segunda),
                "motivo": (
                    "Mapa por comunidades: dónde pasa."
                    if es_geo
                    else "Segunda dimensión que más reparte."
                    + (
                        " Más de 20 valores: top 10 con «otros»."
                        if perfiles[segunda]["cardinalidad"] > 20
                        else ""
                    )
                ),
                "pieza": _pieza(
                    "arranque-segunda",
                    "grafico",
                    titulo_reparto(segunda),
                    posicion_reparto(segunda),
                    {
                        "rol": "geo" if es_geo else "segunda_dimension",
                        "salida_id": perfil["salida_id"],
                        "medida": medida,
                        "agregacion": agregacion,
                        "columna": segunda,
                    },
                    _procedencia(salida, perfil, reparto(segunda)),
                ),
            }
        )
        columnas_propuestas.add(segunda)
    geo = next(
        (p for p in perfil["columnas"] if p["rol"] == "geografica" and p.get("utilizable", p["sana"])),
        None,
    )
    if geo and not geo_ya_en_panel and geo["nombre"] not in columnas_propuestas:
        # Lo geográfico pide mapa solo si no se ve ya: proponer el
        # mapa de la provincia que ya es el desglose duplica la
        # misma cifra con otro nombre (F2-9).
        pieza_actual = next(
            (pid for pid, columna in columna_de_pieza.items() if columna == geo["nombre"]),
            None,
        )
        propuesta_geo: dict[str, Any] = {
            "clave": f"geo-{_normalizar(geo['nombre'])}",
            "titulo": _titulo_pregunta_reparto(geo["nombre"], geografica=True),
            "motivo": "Mapa por comunidades: dónde pasa.",
            "pieza": _pieza(
                pieza_actual or "arranque-geo",
                "grafico",
                _titulo_pregunta_reparto(geo["nombre"], geografica=True),
                {"x": 0, "y": 8, "ancho": 6, "alto": 4},
                {
                    "rol": "geo",
                    "salida_id": perfil["salida_id"],
                    "medida": medida,
                    "agregacion": agregacion,
                    "columna": geo["nombre"],
                },
                _procedencia(salida, perfil, reparto(geo["nombre"])),
            ),
        }
        if pieza_actual:
            propuesta_geo["cambia"] = pieza_actual
        propuestas.append(propuesta_geo)
        columnas_propuestas.add(geo["nombre"])
    # Latitud/longitud: mapa de puntos propuesto (parcial QA
    # grupo 6: antes no aparecía ni propuesta ni pieza).
    lat_col = next((p for p in perfil["columnas"] if p.get("coordenada") == "latitud" and p.get("utilizable", p["sana"])), None)
    lon_col = next((p for p in perfil["columnas"] if p.get("coordenada") == "longitud" and p.get("utilizable", p["sana"])), None)
    if lat_col and lon_col and "arranque-mapa-puntos" not in en_panel:
        propuestas.append({
            "clave": "mapa-puntos",
            "titulo": "¿Dónde pasa? Mapa de puntos",
            "motivo": "Cada fila en su sitio, por su latitud y longitud.",
            "pieza": _pieza(
                "arranque-mapa-puntos", "grafico",
                "¿Dónde pasa? Mapa de puntos",
                {"x": 0, "y": 8, "ancho": 6, "alto": 5},
                {"rol": "mapa_puntos", "salida_id": perfil["salida_id"],
                 "medida": None, "columna": lon_col["nombre"],
                 "columna2": lat_col["nombre"]},
                _procedencia(salida, perfil,
                             f"un punto por fila: «{lon_col['nombre']}» y «{lat_col['nombre']}»"),
            ),
        })
        columnas_propuestas.add(lat_col["nombre"])
        columnas_propuestas.add(lon_col["nombre"])
    # Mapa de calor propuesto con dos dimensiones legibles
    # (parcial QA grupo 6: existía al editar, nunca se proponía).
    dims_calor = [d for d in perfil["dimensiones"]
                  if perfiles[d]["rol"] in ("categorica", "geografica")
                  and perfiles[d].get("utilizable", perfiles[d]["sana"]) and 2 <= perfiles[d]["cardinalidad"] <= 12]
    # Cruzar dos dimensiones ya visibles es la gracia del calor:
    # exigir una fuera del panel hacía que añadir el mapa
    # consumiera también la propuesta de calor (QA entera F2-9).
    if medida and len(dims_calor) >= 2 and "arranque-mapa-calor" not in en_panel:
        fuera_panel = [d for d in dims_calor if d not in columnas_en_panel]
        c1 = fuera_panel[0] if fuera_panel else dims_calor[0]
        c2 = next(d for d in dims_calor if d != c1)
        propuestas.append({
            "clave": f"mapa-calor-{_normalizar(c1)}-{_normalizar(c2)}",
            "titulo": f"¿Cómo cruzan {_nombre_llano(c1)} y {_nombre_llano(c2)}?",
            "motivo": "Dónde se concentra: el color es la cifra.",
            "pieza": _pieza(
                "arranque-mapa-calor", "grafico",
                f"¿Cómo cruzan {_nombre_llano(c1)} y {_nombre_llano(c2)}?",
                {"x": 0, "y": 8, "ancho": 6, "alto": 5},
                {"rol": "mapa_calor", "salida_id": perfil["salida_id"],
                 "medida": medida, "agregacion": agregacion,
                 "columna": c1, "columna2": c2},
                _procedencia(salida, perfil,
                             f"{'media' if agregacion in ('media', 'porcentaje') else 'suma'} de «{medida}» agrupada por «{c1}» y «{c2}»"),
            ),
        })
    # Alta cardinalidad (>20) que no se ve: top 10 con «otros».
    for dimension in perfil["dimensiones"]:
        if (
            perfiles[dimension]["cardinalidad"] > 20
            and dimension not in columnas_en_panel
            and dimension not in columnas_propuestas
        ):
            propuestas.append(
                {
                    "clave": f"top10-{_normalizar(dimension)}",
                    "titulo": f"¿Top 10 de {_nombre_llano(dimension)} y otros?",
                    "motivo": f"{perfiles[dimension]['cardinalidad']} valores en total: "
                    "10 que más pesan y «otros» con todo el periodo; "
                    "si el filtro deja menos, el título dirá cuántos quedan.",
                    "pieza": _pieza(
                        f"arranque-top10-{_normalizar(dimension)}",
                        "grafico",
                        f"¿Top 10 de {_nombre_llano(dimension)} y otros?",
                        posicion_reparto(dimension),
                        {
                            "rol": "desglose",
                            "salida_id": perfil["salida_id"],
                            "medida": medida,
                            "agregacion": agregacion,
                            "columna": dimension,
                        },
                        _procedencia(salida, perfil, reparto(dimension)),
                    ),
                }
            )
            columnas_propuestas.add(dimension)
            break
    booleana = next((p for p in perfil["columnas"] if p["rol"] == "booleana" and p.get("utilizable", p["sana"])), None)
    if booleana and "arranque-proporcion" not in en_panel:
        propuestas.append(
            {
                "clave": f"booleana-{_normalizar(booleana['nombre'])}",
                "titulo": f"¿% {_nombre_llano(booleana['nombre'])}?",
                "motivo": "Proporción sí/no comparada.",
                "pieza": _pieza(
                    "arranque-proporcion",
                    "indicador",
                    f"¿% {_nombre_llano(booleana['nombre'])}?",
                    {"x": 0, "y": 8, "ancho": 4, "alto": 2},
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
    identificador = next(
        (p for p in perfil["columnas"] if p["rol"] == "identificador" and p.get("utilizable", p["sana"])), None
    )
    if identificador and "arranque-distintos" not in en_panel:
        propuestas.append(
            {
                "clave": f"distintos-{_normalizar(identificador['nombre'])}",
                "titulo": f"¿Valores distintos de {_nombre_llano(identificador['nombre'])}?",
                "motivo": "Contar distintos y bajar al detalle.",
                "pieza": _pieza(
                    "arranque-distintos",
                    "indicador",
                    f"¿Valores distintos de {_nombre_llano(identificador['nombre'])}?",
                    {"x": 0, "y": 8, "ancho": 4, "alto": 2},
                    {
                        "rol": "indicador_distintos",
                        "salida_id": perfil["salida_id"],
                        "columna": identificador["nombre"],
                    },
                    _procedencia(
                        salida,
                        perfil,
                        f"conteo de valores distintos de «{identificador['nombre']}»",
                    ),
                ),
            }
        )
    numericas = [
        p["nombre"]
        for p in perfil["columnas"]
        if p.get("es_medida") and p.get("utilizable", p["sana"]) and p["nombre"] != medida
        and p["cardinalidad"] >= 5 and not p.get("coordenada")
    ]
    if medida and _agregacion_de(perfil, medida) == "suma" and numericas:
        otra = numericas[0]
        propuestas.append(
            {
                "clave": f"dispersion-{_normalizar(otra)}",
                "titulo": f"¿{_nombre_llano(medida).capitalize()} frente a {_nombre_llano(otra)}?",
                "motivo": "Relación entre dos cifras.",
                "pieza": _pieza(
                    "arranque-dispersion",
                    "grafico",
                    f"¿{_nombre_llano(medida).capitalize()} frente a {_nombre_llano(otra)}?",
                    {"x": 0, "y": 8, "ancho": 6, "alto": 3},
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
    # Cambiar el desglose por otra dimensión también es una
    # propuesta, nunca por una que ya se ve o ya se propone.
    for dimension in perfil["dimensiones"]:
        if (
            dimension != perfil["dimension_explica"]
            and dimension not in columnas_en_panel
            and dimension not in columnas_propuestas
            # Cambiar el desglose a otro mapa por comunidades
            # cuando ya hay uno es la misma duplicación (D4).
            and not (
                geo_ya_en_panel
                and perfiles[dimension]["rol"] == "geografica"
            )
        ):
            propuestas.append(
                {
                    "clave": f"cambiar-desglose-{_normalizar(dimension)}",
                    "titulo": f"¿Y si se reparte por {_nombre_llano(dimension)}?",
                    "motivo": "Mismo hueco, otra dimensión.",
                    "cambia": "arranque-desglose",
                    "pieza": _pieza(
                        "arranque-desglose",
                        "grafico",
                        titulo_reparto(dimension),
                        {"x": 8, "y": 2, "ancho": 4, "alto": 3},
                        {
                            "rol": "geo"
                            if perfiles[dimension]["rol"] == "geografica"
                            else "desglose",
                            "salida_id": perfil["salida_id"],
                            "medida": medida,
                            "agregacion": agregacion,
                            "columna": dimension,
                        },
                        _procedencia(salida, perfil, reparto(dimension)),
                    ),
                }
            )
            break
    # Nota, porcentaje y año también se proponen aunque ya haya
    # importe (QA 0.11.66, F2-8): antes solo entraba uno en el
    # tercer indicador y el resto no existía como propuesta.
    columnas_vistas = {
        receta.get("medida") or receta.get("columna")
        for receta in (
            (pieza.get("opciones") or {}).get("arranque") or {} for pieza in piezas_panel
        )
    }
    for columna_perfil in perfil["columnas"]:
        nombre_col = columna_perfil["nombre"]
        if not columna_perfil.get("utilizable", columna_perfil.get("sana")) or nombre_col in columnas_vistas:
            continue
        if nombre_col in columnas_propuestas or nombre_col == medida:
            continue
        if columna_perfil.get("agregacion") in ("media", "porcentaje") and (
            columna_perfil["rol"] == "numerica"
        ) and not columna_perfil.get("coordenada_par"):
            propuestas.append(
                {
                    "clave": f"media-{_normalizar(nombre_col)}",
                    "titulo": f"¿Media de {_nombre_llano(nombre_col)}?",
                    "motivo": "Nota o porcentaje: se promedia por fila, nunca se suma.",
                    "pieza": _pieza(
                        f"arranque-media-{_normalizar(nombre_col)}",
                        "indicador",
                        f"¿Media de {_nombre_llano(nombre_col)}?",
                        {"x": 0, "y": 8, "ancho": 4, "alto": 2},
                        {
                            "rol": "indicador_media",
                            "salida_id": perfil["salida_id"],
                            "medida": nombre_col,
                            "agregacion": columna_perfil.get("agregacion"),
                        },
                        _procedencia(
                            salida,
                            perfil,
                            f"media de «{nombre_col}» por fila (no se suma)",
                        ),
                    ),
                }
            )
            columnas_propuestas.add(nombre_col)
        elif columna_perfil.get("agregacion") == "anio":
            propuestas.append(
                {
                    "clave": f"anio-{_normalizar(nombre_col)}",
                    "titulo": f"¿{_nombre_llano(nombre_col).capitalize()} más reciente?",
                    "motivo": "Un año no se suma: se enseña el más reciente.",
                    "pieza": _pieza(
                        f"arranque-anio-{_normalizar(nombre_col)}",
                        "indicador",
                        f"¿{_nombre_llano(nombre_col).capitalize()} más reciente?",
                        {"x": 0, "y": 8, "ancho": 4, "alto": 2},
                        {
                            "rol": "indicador_anio",
                            "salida_id": perfil["salida_id"],
                            "columna": nombre_col,
                            "medida": nombre_col,
                        },
                        _procedencia(
                            salida,
                            perfil,
                            f"{_nombre_llano(nombre_col)} mayor de las filas del "
                            "periodo: un año no se suma",
                        ),
                    ),
                }
            )
            columnas_propuestas.add(nombre_col)
    if not propuestas and medida:
        # El mayor de una fila no se propone sobre una medida con
        # huecos o negativos (F2-16): no representa a la columna.
        perfil_medida_prop = _perfil_columna(perfil, medida)
        puede_maximo = (
            perfil_medida_prop.get("pct_vacios", 0) < 20
            and not perfil_medida_prop.get("negativos")
        )
        # Nota/% como medida principal: el mayor valor comparado.
        if (
            agregacion in ("media", "porcentaje")
            and puede_maximo
            and "arranque-maximo" not in en_panel
        ):
            propuestas.append(
                {
                    "clave": f"maximo-{_normalizar(medida)}",
                    "titulo": f"¿Mayor {_nombre_llano(medida)}?",
                    "motivo": "El valor más alto de una fila, comparado.",
                    "pieza": _pieza(
                        "arranque-maximo",
                        "indicador",
                        f"¿Mayor {_nombre_llano(medida)}?",
                        {"x": 0, "y": 8, "ancho": 4, "alto": 2},
                        {
                            "rol": "indicador_maximo",
                            "salida_id": perfil["salida_id"],
                            "medida": medida,
                            # Mayor es mayor (D1 re-QA 0.11.102): la
                            # agregación heredada de la medida
                            # (suma/media) hacía que «¿Mayor
                            # importe?» enseñara la suma.
                            "agregacion": "maximo",
                        },
                        _procedencia(
                            salida,
                            perfil,
                            f"mayor valor de «{medida}» en una fila del periodo",
                        ),
                    ),
                }
            )
        elif agregacion in ("media", "porcentaje") and not puede_maximo:
            pass
        elif "arranque-media" not in en_panel:
            propuestas.append(
                {
                    "clave": f"media-{_normalizar(medida)}",
                    "titulo": f"¿Media de {_nombre_llano(medida)}?",
                    "motivo": "Por fila, con su comparación.",
                    "pieza": _pieza(
                        "arranque-media",
                        "indicador",
                        f"¿Media de {_nombre_llano(medida)}?",
                        {"x": 0, "y": 8, "ancho": 4, "alto": 2},
                        {
                            "rol": "indicador_media",
                            "salida_id": perfil["salida_id"],
                            "medida": medida,
                            "agregacion": agregacion,
                        },
                        _procedencia(salida, perfil, f"media de «{medida}» por fila"),
                    ),
                }
            )
        elif puede_maximo:
            propuestas.append(
                {
                    "clave": f"maximo-{_normalizar(medida)}",
                    "titulo": f"¿Mayor {_nombre_llano(medida)}?",
                    "motivo": "La fila más grande del periodo, comparada.",
                    "pieza": _pieza(
                        "arranque-maximo",
                        "indicador",
                        f"¿Mayor {_nombre_llano(medida)}?",
                        {"x": 0, "y": 8, "ancho": 4, "alto": 2},
                        {
                            "rol": "indicador_maximo",
                            "salida_id": perfil["salida_id"],
                            "medida": medida,
                            # Mayor es mayor (D1 re-QA 0.11.102): la
                            # agregación heredada de la medida
                            # (suma/media) hacía que «¿Mayor
                            # importe?» enseñara la suma.
                            "agregacion": "maximo",
                        },
                        _procedencia(
                            salida, perfil, f"mayor valor de «{medida}» en una fila del periodo"
                        ),
                    ),
                }
            )
        if False:
            pass
    if perfil.get("temporal"):
        # La propuesta se calcula con todo el periodo y se declara:
        # leerla como del último periodo engañaba (QA final F2).
        # Al añadirla, seguirá el filtro de periodo del panel.
        for propuesta in propuestas:
            propuesta["motivo"] = (
                propuesta["motivo"].rstrip(".") + ". Calculada con todo el periodo; al añadirla "
                "seguirá el filtro de periodo."
            )
    return propuestas


def _resultado(
    salida: dict, perfil: dict, piezas: list[dict], propuestas: list[dict]
) -> dict[str, Any]:
    filtros = []
    # Volumen (bloque 1; QA 0.11.67, F2-17): con pocas filas la
    # tabla es completa, así que el panel nace en «Todo» y no en
    # el último periodo recortando 5 filas a 1 en silencio. La
    # comparación sigue a un gesto: elegir «Último» en Periodo.
    seleccion_inicial = "todo" if perfil.get("volumen") == "pocas" else "ultimo"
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
                    "seleccion": seleccion_inicial,
                    # Para anunciar solo lo cambiado por la persona:
                    # «Todo» de nacimiento en pocas no es heredado.
                    "seleccion_inicial": seleccion_inicial,
                    "opciones": [
                        {"valor": "ultimo", "etiqueta": "Último (frente al anterior)"},
                        {"valor": "todo", "etiqueta": "Todo (sin comparación)"},
                        *[
                            {"valor": periodo["valor"], "etiqueta": periodo["etiqueta"]}
                            for periodo in (perfil.get("periodos") or [])
                        ],
                    ],
                    "afectadas": [p["id"] for p in piezas],
                },
                "opciones": {
                    "arranque": {"rol": "filtro_periodo", "salida_id": perfil["salida_id"]}
                },
            }
        )
    # F3: filtro de categoría (la dimensión que más explica) y de
    # rango (la medida), declarando sus piezas afectadas. Todas
    # miran el mismo subconjunto, también el desglose de esa
    # columna (QA entera F2-6): el reparto cuadra con el Total.
    dimension = perfil.get("dimension_explica")
    if dimension:
        valores_cache = _cache_de(perfil).get("valores", {}).get(dimension)
        if valores_cache is not None:
            valores_dim = list({
                f"sin {dimension}" if es_vacio(v) else str(v)
                for v in valores_cache
            })
        else:
            valores_dim = list({
                f"sin {dimension}" if es_vacio(fila.get(dimension))
                else str(fila.get(dimension))
                for fila in salida.get("filas") or []
            })
        if 2 <= len(valores_dim) <= 20:
            filtros.append(
                {
                    "id": "arranque-categoria",
                    "tipo": "filtro",
                    "titulo": _nombre_llano(dimension).capitalize(),
                    "posicion": {"x": 0, "y": 0, "ancho": 3, "alto": 2},
                    "bloqueada": False,
                    "informe_id": None,
                    "datos": {
                        "avisos": [],
                        "tipo_filtro": "categoria",
                        "seleccion": None,
                        "limites": None,
                        "opciones": [{"valor": v, "etiqueta": v} for v in sorted(valores_dim)],
                        "afectadas": [p["id"] for p in piezas],
                    },
                    "opciones": {
                        "arranque": {
                            "rol": "filtro_categoria",
                            "salida_id": perfil["salida_id"],
                            "columna": dimension,
                        }
                    },
                }
            )
    medida = perfil.get("medida_principal")
    perfil_medida = next((c for c in perfil["columnas"] if c["nombre"] == medida), None)
    if (
        perfil_medida is not None
        and perfil_medida.get("minimo") is not None
        and perfil_medida.get("maximo") is not None
    ):
        # Constante también presente y explicado (QA 0.11.66,
        # F2-15): el filtro no desaparece sin decir por qué.
        constante = perfil_medida["minimo"] == perfil_medida["maximo"]
        filtros.append(
            {
                "id": "arranque-rango",
                "tipo": "filtro",
                "titulo": _nombre_llano(medida).capitalize(),
                "posicion": {"x": 0, "y": 0, "ancho": 3, "alto": 2},
                "bloqueada": False,
                "informe_id": None,
                "datos": {
                    "avisos": [],
                    "tipo_filtro": "rango",
                    "constante": constante,
                    "seleccion": None,
                    "opciones": [],
                    "limites": {
                        "minimo": perfil_medida["minimo"],
                        "maximo": perfil_medida["maximo"],
                        "paso": None,
                    },
                    "afectadas": [p["id"] for p in piezas],
                },
                "opciones": {
                    "arranque": {
                        "rol": "filtro_rango",
                        "salida_id": perfil["salida_id"],
                        "columna": medida,
                    }
                },
            }
        )
    avisos = _avisos_salud(salida, perfil, seleccion_inicial)
    contexto = _contexto_reloj(
        salida, perfil,
        ({"nivel": avisos[0][0], "mensaje": avisos[0][1]}
         if avisos else {"nivel": "verde", "mensaje": "Sin alertas"}),
        "panel compuesto al abrir el Dashboard")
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
