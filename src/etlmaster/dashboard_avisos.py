"""Reglas, episodios, resumen, silencio y registro (F6 G1-G6).

Una regla de aviso es lo que la persona crea («avísame si el ticket
medio baja de 30 € durante 3 días seguidos»). Este módulo es puro:
valida la regla en el borde, genera su frase en lenguaje de negocio
desde la regla validada (nunca texto libre que pueda mentir), propone
un umbral desde el histórico con cuentas comprobables y dice, con los
datos de hoy, si saltaría o no, sin crear episodio. El Grupo 2
añade aquí la evaluación pura sin ruido (episodio único, histéresis
D4 y empeoramiento declarado); el servicio orquesta momentos
perezosos D3, frescura y persistencia. Sin imports de transporte ni de
persistencia: el servicio orquesta salida, perfil y repositorio.

Decisiones que manda este grupo: D1 solo fijo, recorte congelado al
crear (salida + receta de cifra + filtros/cruce + ventana declarados
en la frase; mirar el panel de otra forma no cambia lo vigilado;
híbrida/dinámico descartado por Angel) y D2 cuatro familias
(umbral absoluto con persistencia, variación frente al periodo
anterior equivalente, fuente que deja de actualizar solo con
cadencia declarada y entidad/ausencia: «un cliente importante deja
de comprar», con importancia declarada por la persona juzgada en la
última ventana con actividad y ausencia de periodos cerrados). Las
demás condiciones de valor (compuestas, fórmula libre, anomalía,
banda, previsión…) quedan pendientes declaradas en el plan y se
rechazan en llano declarándolo.
"""

import math
from copy import deepcopy
from typing import Any

from etlmaster.dashboard_paneles import validar_receta
from etlmaster.validaciones import (
    validar_decimal,
    validar_en_opciones,
    validar_entero,
    validar_texto,
)

VERSION_REGLA = 1
# D10 propuesta fijada en matriz G1: memoria y vigilancia acotadas y
# declaradas; al llegar al límite se dice en llano y no se guarda a
# medias.
MAX_REGLAS_ACTIVAS_PROYECTO = 50
# D10 fijada en matriz G6: episodios resueltos, eventos del
# registro y resumenes se conservan 13 meses (patron fotos F4) y
# se purgan al listar/evaluar; lo abierto no se purga nunca. El
# historico ensena como mucho esta cuenta de resueltos, eventos y
# resumenes (los mas recientes) y lo declara con la cuenta total;
# lo abierto va siempre entero, sin corte silencioso (G6-10).
RETENCION_HISTORICO_MESES = 13
MAX_HISTORICO_MOSTRADO = 500
# D5 propuesta fijada en matriz G1: sin 8 ventanas cerradas no hay
# histórico para proponer y se dice por qué, sin inventar umbral.
MIN_VENTANAS_PROPUESTA = 8
PERSISTENCIA_MINIMA = 1
PERSISTENCIA_MAXIMA = 31

ROLES_ALERTABLES = (
    "indicador_medida",
    "indicador_media",
    "indicador_maximo",
    "indicador_registros",
    "indicador_booleana",
    "indicador_distintos",
)
GRANULARIDADES_VENTANA = ("dia", "semana", "mes", "ano", "total")
COMPARADORES = ("menor", "menor_igual", "mayor", "mayor_igual")
TIPOS_CONDICION = ("umbral", "variacion", "fuente", "ausencia")
URGENCIAS = ("urgente", "menor")
ESTADOS = ("activa", "pausada")

# Marcador que viaja en el payload en lugar del valor personal del
# recorte (D9): la regla guarda el recorte necesario para calcular
# en su app, pero el valor no sale en frase, respuesta ni registro.
VALOR_PERSONAL_OCULTO = "(dato personal oculto)"

_CLAVES_REGLA = {
    "version", "panel_id", "pieza_id", "salida_id", "titulo_cifra",
    "receta", "recorte", "ventana", "condicion", "urgencia",
    "urgencia_elegida", "estado", "silencio",
}
_CLAVES_CONDICION = {
    "tipo", "comparador", "umbral", "unidad", "persistencia", "fuentes",
    "columna_entidad", "entidad_valor", "umbral_importancia",
    "periodos_ausencia",
}
_CLAVES_FILTRO = {"columna", "valores", "excluir", "desde", "hasta"}
_CLAVES_CRUCE = {"columna", "valor", "valores", "excluir", "pieza_id",
                 "etiqueta"}


def _error(texto: str) -> ValueError:
    return ValueError(texto)


def _id_opcional(valor: Any, campo: str) -> str | None:
    if valor is None:
        return None
    texto = validar_texto(valor, campo, maximo=200)
    if any(ord(caracter) < 32 for caracter in texto):
        raise _error(f"«{campo}» no se reconoce.")
    return texto


def _validar_filtro(filtro: Any) -> dict[str, Any]:
    """Un filtro del recorte congelado, como lo recorta el panel."""
    if not isinstance(filtro, dict) or set(filtro) - _CLAVES_FILTRO:
        raise _error("Un filtro del recorte del aviso no se entiende.")
    columna = validar_texto(filtro.get("columna"), "columna del recorte",
                            maximo=200)
    tiene_valores = filtro.get("valores") is not None
    tiene_rango = filtro.get("desde") is not None or filtro.get("hasta") is not None
    if tiene_valores == tiene_rango:
        raise _error(
            f"El recorte por «{columna}» tiene que decir qué valores "
            "entran o entre qué cifras, una de las dos cosas.")
    if tiene_valores:
        valores = filtro["valores"]
        if not isinstance(valores, list) or not 1 <= len(valores) <= 200:
            raise _error(
                f"El recorte por «{columna}» admite de 1 a 200 valores.")
        limpios: list[Any] = []
        for valor in valores:
            if isinstance(valor, bool) or not isinstance(valor, str | int | float):
                raise _error(
                    f"Un valor del recorte por «{columna}» no se entiende.")
            if isinstance(valor, float) and not math.isfinite(valor):
                raise _error(
                    f"Un valor del recorte por «{columna}» no es una cifra usable.")
            if isinstance(valor, str) and (not valor or len(valor) > 500):
                raise _error(
                    f"Un valor del recorte por «{columna}» no se entiende.")
            if valor not in limpios:
                limpios.append(valor)
        limpio: dict[str, Any] = {"columna": columna, "valores": limpios}
        if filtro.get("excluir"):
            if not isinstance(filtro["excluir"], bool):
                raise _error("«El resto» del recorte tiene que ser sí o no.")
            limpio["excluir"] = True
        return limpio
    desde = filtro.get("desde")
    hasta = filtro.get("hasta")
    limpio = {"columna": columna}
    if desde is not None:
        limpio["desde"] = validar_decimal(desde, f"desde de «{columna}»")
    if hasta is not None:
        limpio["hasta"] = validar_decimal(hasta, f"hasta de «{columna}»")
    if "desde" in limpio and "hasta" in limpio and limpio["desde"] > limpio["hasta"]:
        raise _error(
            f"El recorte por «{columna}» va de {limpio['desde']} a "
            f"{limpio['hasta']}: el desde no puede ser mayor que el hasta.")
    return limpio


def _validar_cruce(cruce: Any) -> dict[str, Any] | None:
    """El cruce pulsado en el panel, congelado como recorte (D1).

    Llega con la forma de la interacción del panel (columna y
    valor/valores, «el resto» si excluye, pieza de origen si la
    hay) y queda guardado como cruce, declarado en la frase y
    calculado como un filtro más; no se pierde ni se disfraza de
    filtro de barra (matriz G1-1). La etiqueta de pantalla no se
    guarda: la frase sale de columna y valores, sin texto libre
    que pueda filtrar un dato personal.
    """
    if cruce is None:
        return None
    if not isinstance(cruce, dict) or set(cruce) - _CLAVES_CRUCE:
        raise _error(
            "El cruce del recorte no se entiende: tiene que decir la "
            "columna pulsada y el valor o valores elegidos (por "
            "ejemplo, cruce con columna «provincia» y valor "
            "«Sevilla»), o quitar el cruce y dejar solo filtros.")
    valores = cruce.get("valores")
    if valores is None and cruce.get("valor") is not None:
        valores = [cruce["valor"]]
    if valores is None:
        raise _error(
            "El cruce del recorte tiene que decir qué valor se pulsó "
            "en su columna, o quitar el cruce y dejar solo filtros.")
    limpio = _validar_filtro({
        "columna": cruce.get("columna"),
        "valores": valores,
        **({"excluir": cruce["excluir"]} if "excluir" in cruce else {}),
    })
    if cruce.get("pieza_id") is not None:
        limpio["pieza_id"] = _id_opcional(
            cruce.get("pieza_id"), "pieza del cruce")
    return limpio


def filtros_efectivos_recorte(regla: dict[str, Any]) -> list[dict[str, Any]]:
    """Filtros que de verdad recortan la cifra: barra + cruce fijo."""
    recorte = regla.get("recorte") or {}
    filtros = [deepcopy(f) for f in recorte.get("filtros") or []]
    cruce = recorte.get("cruce")
    if cruce:
        filtros.append({
            "columna": cruce["columna"],
            "valores": deepcopy(cruce["valores"]),
            **({"excluir": True} if cruce.get("excluir") else {}),
        })
    return filtros


def _validar_ausencia(condicion: dict[str, Any],
                      receta: dict[str, Any] | None) -> dict[str, Any]:
    """Cuarta familia D2: entidad que deja de tener actividad.

    Importante lo define la persona con un umbral sobre la cifra de
    la receta por ventana; sin entidad concreta ese umbral es
    obligatorio, porque «importante» sin cifra sería la app
    decidiendo por ella y spam asegurado.
    """
    if any(condicion.get(clave) is not None
           for clave in ("comparador", "umbral", "unidad", "persistencia",
                         "fuentes")):
        raise _error(
            "El aviso de entidad que deja de tener actividad no lleva "
            "comparación ni cifra de bajada o subida: lleva columna de "
            "entidad, "
            "importancia y periodos de ausencia.")
    columna = validar_texto(
        condicion.get("columna_entidad"), "columna de entidad", maximo=200)
    entidad = condicion.get("entidad_valor")
    if entidad is not None and (
            isinstance(entidad, bool)
            or not isinstance(entidad, str | int | float)
            or (isinstance(entidad, str) and (not entidad.strip() or len(entidad) > 500))
            or (isinstance(entidad, float) and not math.isfinite(entidad))):
        raise _error("La entidad concreta del aviso no se entiende.")
    if isinstance(entidad, str):
        entidad = entidad.strip()
    importancia_cruda = condicion.get("umbral_importancia")
    importancia = None
    if importancia_cruda is not None:
        try:
            importancia = validar_decimal(
                importancia_cruda, "importancia del aviso")
        except (TypeError, ValueError):
            raise _error(
                "Pon la cifra de importancia: tiene que ser una "
                "cifra, por ejemplo 100 o 100,50. Sin esa cifra no "
                "se puede guardar el aviso.") from None
        if importancia <= 0:
            raise _error(
                "La importancia tiene que ser mayor que cero: es la "
                "cifra por periodo a partir de la que una entidad "
                "cuenta como importante.")
    if entidad is None and importancia is None:
        raise _error(
            "«Importante» lo defines tú con una cifra: pon a partir de "
            "qué cifra por periodo una entidad cuenta como importante, "
            "o elige una entidad concreta.")
    periodos_crudo = condicion.get("periodos_ausencia", 1)
    try:
        periodos = validar_entero(
            periodos_crudo, "periodos de ausencia",
            minimo=PERSISTENCIA_MINIMA, maximo=PERSISTENCIA_MAXIMA)
    except (TypeError, ValueError):
        raise _error(
            "«Durante cuántos periodos sin actividad» tiene que ser un "
            f"número entero de {PERSISTENCIA_MINIMA} a "
            f"{PERSISTENCIA_MAXIMA}: escribe por ejemplo 1 o 2.") from None
    rol = (receta or {}).get("rol")
    agregacion = (receta or {}).get("agregacion")
    if rol == "indicador_registros":
        agregacion = agregacion or "conteo"
    if rol not in ("indicador_medida", "indicador_registros") \
            or agregacion not in ("suma", "conteo"):
        raise _error(
            "La actividad de una entidad se mide sumando una medida o "
            "contando filas: elige una de esas dos cifras para el aviso "
            "de ausencia.")
    return {
        "tipo": "ausencia",
        "columna_entidad": columna,
        "entidad_valor": entidad,
        "umbral_importancia": importancia,
        "periodos_ausencia": periodos,
    }


def _validar_condicion(condicion: Any, formato: str | None,
                       receta: dict[str, Any] | None = None) -> dict[str, Any]:
    if not isinstance(condicion, dict) or set(condicion) - _CLAVES_CONDICION:
        raise _error("La condición del aviso no se entiende.")
    tipo = condicion.get("tipo")
    if tipo not in TIPOS_CONDICION:
        # D2: lo que no es v1 se declara, no se guarda a medias.
        raise _error(
            "Ese tipo de aviso todavía no existe: de momento se puede "
            "avisar si una cifra baja o sube de una cantidad, si varía "
            "frente al periodo anterior, si la fuente deja de "
            "actualizar o si una entidad importante deja de tener "
            "actividad. Combinar varias cifras, escribir una fórmula "
            "o demás condiciones pendientes aún no se puede; no se ha "
            "guardado nada.")
    if tipo == "fuente":
        if any(condicion.get(clave) is not None
               for clave in ("comparador", "umbral", "unidad", "persistencia")):
            raise _error(
                "El aviso de fuente que deja de actualizar no lleva "
                "cifra: vigila la cadencia declarada de la fuente.")
        fuentes = condicion.get("fuentes") or []
        if not isinstance(fuentes, list) or len(fuentes) > 20 or any(
                not isinstance(nombre, str) or not nombre.strip()
                or len(nombre) > 200 for nombre in fuentes):
            raise _error("Las fuentes del aviso no se entienden.")
        return {"tipo": "fuente", "fuentes": [n.strip() for n in fuentes]}
    if tipo == "ausencia":
        return _validar_ausencia(condicion, receta)
    comparador = validar_en_opciones(
        condicion.get("comparador"), "comparador del aviso", COMPARADORES)
    persistencia = condicion.get("persistencia", 1)
    try:
        persistencia = validar_entero(
            persistencia, "persistencia del aviso",
            minimo=PERSISTENCIA_MINIMA, maximo=PERSISTENCIA_MAXIMA)
    except (TypeError, ValueError):
        raise _error(
            "«Durante cuántos seguidos» tiene que ser un número entero "
            f"de {PERSISTENCIA_MINIMA} a {PERSISTENCIA_MAXIMA}: "
            "escribe por ejemplo 1 o 2.") from None
    umbral_crudo = condicion.get("umbral")
    try:
        umbral = validar_decimal(umbral_crudo, "cifra del aviso")
    except (TypeError, ValueError):
        raise _error(
            "Pon la cifra a partir de la que quieres que avise: "
            "tiene que ser una cifra, por ejemplo 100 o 100,50. "
            "Sin esa cifra no hay aviso que guardar.") from None
    if umbral <= 0:
        raise _error(
            "La cifra del aviso tiene que ser mayor que cero: con "
            f"{formatear_cifra(umbral, formato or 'numero')} no se "
            "puede vigilar una bajada ni una subida que importe. Pon "
            "la cifra a partir de la que quieres que avise.")
    if tipo == "umbral":
        if condicion.get("unidad") not in (None, "cifra"):
            raise _error(
                "Esa cifra va en la cantidad misma, no en "
                "porcentaje: para porcentaje usa la variación frente "
                "al periodo anterior.")
        if formato == "porcentaje" and umbral > 100:
            raise _error(
                "La cifra vigilada es un porcentaje entre 0 y 100: "
                f"una cifra de {formatear_cifra(umbral, 'porcentaje')} "
                "nunca se cruzaría. Pon una cifra entre 0 y 100.")
        return {
            "tipo": "umbral", "comparador": comparador,
            "umbral": umbral, "unidad": "cifra",
            "persistencia": persistencia,
        }
    unidad = condicion.get("unidad", "porcentaje")
    if unidad not in ("porcentaje", "cifra"):
        raise _error(
            "La variación se puede pedir en porcentaje o en cifra: "
            "elige una de las dos.")
    if (unidad == "porcentaje" and comparador in ("menor", "menor_igual")
            and umbral > 100):
        raise _error(
            "Una cifra no puede bajar más de un 100 % frente al "
            f"periodo anterior: {formatear_cifra(umbral, 'porcentaje')} "
            "no tiene sentido. Pon una bajada de hasta el 100 %.")
    return {
        "tipo": "variacion", "comparador": comparador,
        "umbral": umbral, "unidad": unidad,
        "persistencia": persistencia,
    }


def _validar_hora_silencio(valor: Any, campo: str) -> str:
    texto = valor.strip() if isinstance(valor, str) else ""
    partes = texto.split(":")
    if len(partes) != 2 or not all(
            len(parte) == 2 and parte.isdigit() for parte in partes):
        raise _error(
            f"La hora de {campo} del silencio tiene que ser una hora "
            "como 22:00: escríbela con dos cifras, dos puntos y "
            "dos cifras.")
    hora, minuto = int(partes[0]), int(partes[1])
    if hora > 23 or minuto > 59:
        raise _error(
            f"La hora de {campo} del silencio tiene que ser una hora "
            "del día como 22:00, entre 00:00 y 23:59.")
    return f"{hora:02d}:{minuto:02d}"


def validar_silencio(valor: Any) -> dict[str, Any] | None:
    """Horas de silencio elegidas en el editor (muestra A, D8).

    ``None`` es «sin silencio» elegido o regla anterior al editor:
    no se inventa una preferencia que la persona no marcó. En G5
    la preferencia es del proyecto (editor y centro, misma
    verdad) y ordena el chip sin esconder el centro (D8 A).
    """
    if valor is None:
        return None
    if not isinstance(valor, dict) or set(valor) - {"desde", "hasta"}:
        raise _error(
            "El silencio tiene que decir desde qué hora hasta qué "
            "hora, o quitarse con «sin silencio».")
    desde = _validar_hora_silencio(valor.get("desde"), "inicio")
    hasta = _validar_hora_silencio(valor.get("hasta"), "fin")
    if desde == hasta:
        raise _error(
            "El silencio no puede empezar y terminar a la misma "
            f"hora ({desde}): elige dos horas distintas o marca "
            "«sin silencio».")
    return {"desde": desde, "hasta": hasta}


def texto_silencio(silencio: dict[str, Any] | None) -> str:
    """El silencio en llano, con su «salvo urgente» (G3-10/G5-6/8)."""
    if not silencio:
        return ("Sin silencio: lo menor agrupado y lo urgente se "
                "verán al entrar a cualquier hora.")
    return (
        f"Silencio de {silencio['desde']} a {silencio['hasta']} "
        "(hora de España): en esas horas lo menor no subirá al "
        "aviso de la barra ni se anunciará al entrar, salvo lo "
        "urgente, que se verá siempre. El centro de avisos enseña "
        "todo al abrirlo: silenciar no es esconder.")


# Silencio de la muestra A: propuesta por defecto del proyecto
# hasta que la persona elige otro o «sin silencio» (G5-8). No se
# aplica a una regla suelta: ordena el chip del proyecto entero.
SILENCIO_DEFECTO = {"desde": "22:00", "hasta": "08:00"}


def _minutos_hora(texto: str) -> int:
    hora, minuto = texto.split(":")
    return int(hora) * 60 + int(minuto)


def en_silencio(silencio: dict[str, Any] | None, hora_madrid: str) -> bool:
    """Si una hora de Madrid (HH:MM) cae en el silencio (G5-6/9).

    El tramo puede cruzar medianoche (22:00-08:00). El inicio
    entra y el fin no: a las 08:00 en punto el silencio ya ha
    terminado y lo menor acumulado llega agrupado (G5-7). Sin
    silencio elegido nunca hay silencio.
    """
    if not silencio:
        return False
    desde = _minutos_hora(silencio["desde"])
    hasta = _minutos_hora(silencio["hasta"])
    ahora = _minutos_hora(hora_madrid)
    if desde < hasta:
        return desde <= ahora < hasta
    return ahora >= desde or ahora < hasta


def validar_regla(valor: Any) -> dict[str, Any]:
    """Valida y normaliza una regla de aviso en el borde.

    Args:
        valor: regla tal cual llega de la interfaz o de la base.

    Returns:
        Regla normalizada con su recorte entero declarado (D1).

    Raises:
        ValueError: en lenguaje llano si algo no encaja; no se
            guarda nada a medias.
    """
    if not isinstance(valor, dict):
        raise _error("La regla de aviso tiene que venir como un aviso con su cifra y su condición.")
    sobran = set(valor) - _CLAVES_REGLA
    if sobran:
        raise _error(
            "La regla de aviso trae datos que no se entienden: "
            + ", ".join(sorted(sobran)) + ".")
    version = valor.get("version", VERSION_REGLA)
    if type(version) is not int or version != VERSION_REGLA:
        raise _error(
            "Esta regla de aviso viene de una versión que esta copia "
            "no sabe vigilar.")
    salida_id = validar_texto(valor.get("salida_id"), "salida del aviso",
                              maximo=200)
    condicion_cruda = valor.get("condicion")
    tipo = condicion_cruda.get("tipo") if isinstance(condicion_cruda, dict) else None
    receta_cruda = valor.get("receta")
    receta: dict[str, Any] | None = None
    formato: str | None = None
    if tipo == "fuente":
        if receta_cruda:
            raise _error(
                "El aviso de fuente vigila la llegada de los datos, "
                "no una cifra: no lleva receta de indicador.")
    else:
        if not isinstance(receta_cruda, dict) or not receta_cruda:
            raise _error(
                "El aviso tiene que decir qué cifra vigila: elige un "
                "indicador de la salida.")
        receta = validar_receta(receta_cruda)
        if receta["rol"] not in ROLES_ALERTABLES:
            raise _error(
                "Esa pieza todavía no puede vigilarse con un aviso: "
                "de momento se vigilan indicadores (una cifra). "
                "Elige un indicador de la salida.")
        if receta.get("salida_id") and receta["salida_id"] != salida_id:
            raise _error(
                "La cifra del aviso es de otra salida distinta de la "
                "declarada: el recorte tiene que ser de una sola salida.")
        receta["salida_id"] = salida_id
        rol = receta["rol"]
        if rol in ("indicador_medida", "indicador_media", "indicador_maximo") \
                and not receta.get("medida"):
            raise _error("El aviso tiene que decir qué medida vigila.")
        if rol in ("indicador_booleana", "indicador_distintos") \
                and not receta.get("columna"):
            raise _error("El aviso tiene que decir qué columna vigila.")
        formato = receta.get("formato")
        if rol == "indicador_booleana":
            formato = "porcentaje"
    recorte_crudo = valor.get("recorte") or {}
    if not isinstance(recorte_crudo, dict) \
            or set(recorte_crudo) - {"filtros", "cruce"}:
        raise _error(
            "El recorte del aviso no se entiende: puede llevar "
            "filtros (columna y valores o rango) y el cruce pulsado "
            "en el panel (columna y valor elegido), nada más.")
    filtros_crudos = recorte_crudo.get("filtros") or []
    if not isinstance(filtros_crudos, list) or len(filtros_crudos) > 12:
        raise _error("El recorte del aviso admite hasta 12 filtros.")
    filtros = [_validar_filtro(filtro) for filtro in filtros_crudos]
    cruce = _validar_cruce(recorte_crudo.get("cruce"))
    columnas_filtro = [filtro["columna"] for filtro in filtros]
    if len(set(columnas_filtro)) != len(columnas_filtro):
        raise _error("El recorte del aviso repite una columna: deja un filtro por columna.")
    if tipo == "fuente" and (filtros or cruce):
        raise _error(
            "El aviso de fuente vigila la llegada de los datos de la "
            "salida entera, sin recorte de filas.")
    ventana_cruda = valor.get("ventana") or {}
    if not isinstance(ventana_cruda, dict) or set(ventana_cruda) - {"granularidad"}:
        raise _error("No se entiende cada cuánto se mira el aviso.")
    granularidad = ventana_cruda.get("granularidad", "total")
    if granularidad not in GRANULARIDADES_VENTANA:
        raise _error(
            "Cada cuánto se mira el aviso tiene que ser cada día, "
            "cada semana, cada mes, cada año o la cifra total.")
    condicion = _validar_condicion(condicion_cruda, formato, receta)
    if tipo == "fuente":
        granularidad = "total"
    if tipo == "ausencia" and granularidad == "total":
        raise _error(
            "La ausencia se cuenta por periodos: elige cada día, cada "
            "semana, cada mes o cada año; sobre la cifra total no hay "
            "periodos sin actividad que contar.")
    if tipo == "ausencia" and condicion.get("entidad_valor") is not None \
            and condicion["columna_entidad"] in (
                columnas_filtro + ([cruce["columna"]] if cruce else [])):
        raise _error(
            "El recorte repite la columna de la entidad concreta: la "
            "entidad ya dice a quién se vigila; quita ese filtro del "
            "recorte.")
    if tipo == "variacion" and granularidad == "total":
        raise _error(
            "La variación frente al periodo anterior se mira por "
            "periodos: elige cada día, cada semana, cada mes o cada "
            "año.")
    if condicion.get("persistencia", 1) > 1 and granularidad == "total":
        raise _error(
            "«Durante varios seguidos» se mira por periodos: elige "
            "cada día, cada semana, cada mes o cada año; sobre la "
            "cifra "
            "total no hay seguidos que contar.")
    urgencia_cruda = valor.get("urgencia")
    urgencia_elegida = urgencia_cruda is not None
    if urgencia_cruda is None:
        # Propuesta por defecto declarada (matriz G1-11): menor,
        # salvo que la persona lo marque urgente; nunca se deduce
        # en silencio de la cifra.
        urgencia = "menor"
    else:
        urgencia = validar_en_opciones(
            urgencia_cruda, "urgencia del aviso", URGENCIAS)
    estado = valor.get("estado", "activa")
    estado = validar_en_opciones(estado, "estado del aviso", ESTADOS)
    titulo = valor.get("titulo_cifra")
    if titulo is not None:
        titulo = validar_texto(titulo, "nombre de la cifra", maximo=200)
    return {
        "version": VERSION_REGLA,
        "panel_id": _id_opcional(valor.get("panel_id"), "panel de origen"),
        "pieza_id": _id_opcional(valor.get("pieza_id"), "pieza de origen"),
        "salida_id": salida_id,
        "titulo_cifra": titulo,
        "receta": receta,
        # Sin cruce no viaja la clave: las reglas guardadas antes
        # se leen tal cual; con cruce queda guardado como cruce.
        "recorte": {"filtros": filtros,
                    **({"cruce": cruce} if cruce else {})},
        "ventana": {"granularidad": granularidad},
        "condicion": condicion,
        "urgencia": urgencia,
        "urgencia_elegida": bool(
            valor.get("urgencia_elegida", urgencia_elegida)),
        "estado": estado,
        "silencio": validar_silencio(valor.get("silencio")),
    }


def _clave_valor_recorte(valor: Any) -> tuple[str, str]:
    return (type(valor).__name__, repr(valor))


def _recorte_canonico(regla: dict[str, Any]) -> list[dict[str, Any]]:
    """Recorte efectivo canónico para comparar duplicadas (G1-13).

    La misma vigilancia llegada como filtro o como cruce, o con los
    valores en otro orden, es la misma regla: el núcleo compara el
    recorte que de verdad recorta, no su forma de llegada. Misma
    columna por dos vías se fusiona por su efecto (incluir ∩
    incluir, excluir ∪ excluir, incluir − excluir); un rango junto
    a valores se queda como filtro aparte ordenado.
    """
    por_columna: dict[str, dict[str, Any]] = {}
    rangos: list[dict[str, Any]] = []
    for filtro in filtros_efectivos_recorte(regla):
        columna = str(filtro["columna"])
        if filtro.get("valores") is None:
            rangos.append({
                "columna": columna,
                **({"desde": filtro["desde"]} if "desde" in filtro else {}),
                **({"hasta": filtro["hasta"]} if "hasta" in filtro else {}),
            })
            continue
        valores = list(filtro["valores"])
        actual = por_columna.get(columna)
        if actual is None:
            por_columna[columna] = {
                "valores": valores, "excluir": bool(filtro.get("excluir"))}
            continue
        if actual["excluir"] == bool(filtro.get("excluir")):
            if actual["excluir"]:
                for valor in valores:
                    if valor not in actual["valores"]:
                        actual["valores"].append(valor)
            else:
                actual["valores"] = [
                    v for v in actual["valores"] if v in valores]
        elif actual["excluir"]:
            # Incluir menos lo excluido antes.
            por_columna[columna] = {
                "valores": [v for v in valores
                            if v not in actual["valores"]],
                "excluir": False}
        else:
            actual["valores"] = [
                v for v in actual["valores"] if v not in valores]
    canonico: list[dict[str, Any]] = []
    for columna in sorted(por_columna):
        entrada = por_columna[columna]
        canonico.append({
            "columna": columna,
            "valores": sorted(entrada["valores"], key=_clave_valor_recorte),
            **({"excluir": True} if entrada["excluir"] else {}),
        })
    canonico.extend(sorted(
        rangos,
        key=lambda r: (r["columna"], r.get("desde") is None,
                       r.get("desde") or 0, r.get("hasta") is None,
                       r.get("hasta") or 0)))
    return canonico


def nucleo_regla(regla: dict[str, Any]) -> dict[str, Any]:
    """Lo que hace a dos reglas la misma: cifra, recorte y condición.

    Panel, pieza, título, urgencia y estado no distinguen: crear la
    misma vigilancia dos veces es duplicada aunque nazca de otra
    pieza (matriz G1-13), ni aunque el recorte llegue como cruce en
    vez de filtro o con los valores en otro orden.
    """
    receta = deepcopy(regla.get("receta") or {})
    receta.pop("comparacion", None)
    receta.pop("titulo_manual", None)
    condicion = deepcopy(regla.get("condicion") or {})
    if condicion.get("fuentes"):
        condicion["fuentes"] = sorted(condicion["fuentes"])
    return {
        "salida_id": regla.get("salida_id"),
        "receta": receta,
        "recorte": _recorte_canonico(regla),
        "ventana": deepcopy(regla.get("ventana") or {"granularidad": "total"}),
        "condicion": condicion,
    }


def formatear_cifra(valor: float, formato: str) -> str:
    """Cifra en llano español con su formato: «29,50 €», «20 %»."""
    numero = float(valor)
    if numero == int(numero) and abs(numero) < 1e15:
        texto = f"{int(numero):,}".replace(",", ".")
    else:
        texto = f"{numero:,.2f}"
        texto = texto.replace(",", "X").replace(".", ",").replace("X", ".")
        texto = texto.rstrip("0").rstrip(",")
    if formato == "moneda":
        return f"{texto} €"
    if formato == "porcentaje":
        return f"{texto} %"
    return texto


def _nombre_llano_columna(nombre: str) -> str:
    from etlmaster.dashboard_arranque import nombre_llano_columna

    return nombre_llano_columna(nombre)


def nombre_cifra(regla: dict[str, Any]) -> str:
    """Cómo se nombra la cifra vigilada en la frase, con artículo."""
    titulo = regla.get("titulo_cifra")
    if titulo:
        return str(titulo)
    receta = regla.get("receta") or {}
    rol = receta.get("rol")
    if rol == "indicador_registros":
        return "el número de filas"
    if rol == "indicador_booleana":
        return (f"el porcentaje de filas con "
                f"{_nombre_llano_columna(str(receta.get('columna')))} en sí")
    if rol == "indicador_distintos":
        return (f"el número de valores distintos de "
                f"{_nombre_llano_columna(str(receta.get('columna')))}")
    medida = _nombre_llano_columna(str(receta.get("medida") or "cifra"))
    agregacion = receta.get("agregacion") or {
        "indicador_media": "media", "indicador_maximo": "maximo",
    }.get(str(rol), "suma")
    return {
        "suma": f"la suma de {medida}",
        "media": f"la media de {medida}",
        "porcentaje": f"la media de {medida}",
        "conteo": f"las filas con valor de {medida}",
        "maximo": f"el mayor {medida}",
        "minimo": f"el menor {medida}",
    }.get(str(agregacion), f"la suma de {medida}")


def formato_cifra(regla: dict[str, Any]) -> str:
    receta = regla.get("receta") or {}
    if receta.get("rol") == "indicador_booleana":
        return "porcentaje"
    if receta.get("agregacion") == "conteo" \
            or receta.get("rol") in ("indicador_registros", "indicador_distintos"):
        return "numero"
    return str(receta.get("formato") or "numero")


_SUSTANTIVO_PERSONAL = {
    "cliente": "un cliente",
    "persona": "una persona",
    "empleado": "un empleado",
    "trabajador": "un trabajador",
    "paciente": "un paciente",
    "alumno": "un alumno",
    "socio": "un socio",
    "proveedor": "un proveedor",
    "contacto": "un contacto",
}


def _sustantivo_personal(columna: str) -> str:
    primera = columna.replace("-", "_").split("_")[0].lower()
    return _SUSTANTIVO_PERSONAL.get(primera, "un valor")


def texto_recorte(regla: dict[str, Any], personales: set[str]) -> str:
    """El recorte declarado en llano, sin valores personales (D9)."""
    partes: list[str] = []
    for filtro in (regla.get("recorte") or {}).get("filtros") or []:
        columna = str(filtro["columna"])
        if columna in personales:
            # «El resto» también en personal: la frase no puede
            # decir el recorte contrario al guardado (matriz G1-2).
            if filtro.get("excluir"):
                partes.append(
                    f"sin {columna} = {_sustantivo_personal(columna)} "
                    f"{VALOR_PERSONAL_OCULTO} (el resto)")
            else:
                partes.append(
                    f"con {columna} = {_sustantivo_personal(columna)} "
                    f"{VALOR_PERSONAL_OCULTO}")
        elif filtro.get("valores") is not None:
            valores = ", ".join(str(v) for v in filtro["valores"])
            if filtro.get("excluir"):
                partes.append(f"sin {columna} = {valores} (el resto)")
            elif len(filtro["valores"]) == 1:
                partes.append(f"con {columna} = {valores}")
            else:
                partes.append(f"con {columna} en {valores}")
        else:
            desde, hasta = filtro.get("desde"), filtro.get("hasta")
            if desde is not None and hasta is not None:
                partes.append(
                    f"con {columna} de {formatear_cifra(desde, 'numero')} "
                    f"a {formatear_cifra(hasta, 'numero')}")
            elif desde is not None:
                partes.append(
                    f"con {columna} desde {formatear_cifra(desde, 'numero')}")
            else:
                partes.append(
                    f"con {columna} hasta {formatear_cifra(hasta, 'numero')}")
    cruce = (regla.get("recorte") or {}).get("cruce")
    if cruce:
        columna = str(cruce["columna"])
        if columna in personales:
            if cruce.get("excluir"):
                partes.append(
                    f"con el cruce sin {columna} = "
                    f"{_sustantivo_personal(columna)} "
                    f"{VALOR_PERSONAL_OCULTO} (el resto)")
            else:
                partes.append(
                    f"con el cruce {columna} = "
                    f"{_sustantivo_personal(columna)} {VALOR_PERSONAL_OCULTO}")
        else:
            valores = ", ".join(str(v) for v in cruce["valores"])
            if cruce.get("excluir"):
                partes.append(
                    f"con el cruce sin {columna} = {valores} (el resto)")
            elif len(cruce["valores"]) == 1:
                partes.append(f"con el cruce {columna} = {valores}")
            else:
                partes.append(f"con el cruce {columna} en {valores}")
    return ", ".join(partes)


_VENTANA_TEXTO = {
    "dia": "cada día",
    "semana": "cada semana",
    "mes": "cada mes",
    "ano": "cada año",
    "total": "en total",
}
_VENTANA_SINGULAR = {
    "dia": "día", "semana": "semana", "mes": "mes", "ano": "año",
}
_VENTANA_PLURAL = {
    "dia": "días", "semana": "semanas", "mes": "meses", "ano": "años",
}
# Concordancia: «en una semana», no «en un semana» (matriz G1-19).
# Toda frase que anteponga artículo a la ventana sale de aquí.
_VENTANA_INDEFINIDO = {
    "dia": "un día", "semana": "una semana", "mes": "un mes",
    "ano": "un año",
}
# Concordancia: «2 semanas seguidas», no «seguidos».
_VENTANA_SEGUIDOS = {
    "dia": "seguidos", "semana": "seguidas", "mes": "seguidos",
    "ano": "seguidos",
}
_VENTANA_CERRADOS = {
    "dia": "cerrados", "semana": "cerradas", "mes": "cerrados",
    "ano": "cerrados",
}
_VENTANA_SEGUIDO = {
    "dia": "seguido", "semana": "seguida", "mes": "seguido",
    "ano": "seguido",
}
_VENTANA_CERRADO = {
    "dia": "cerrado", "semana": "cerrada", "mes": "cerrado",
    "ano": "cerrado",
}


def _texto_ventanas_seguidas(cantidad: int, granularidad: str) -> str:
    """«1 día seguido» / «1 semana seguida» / «3 días seguidos».

    Una sola concordancia para toda la redacción de persistencia
    (frase y previas): con 1 nunca sale el plural (matriz G1-10).
    """
    if cantidad == 1:
        return (f"1 {_VENTANA_SINGULAR[granularidad]} "
                f"{_VENTANA_SEGUIDO[granularidad]}")
    return (f"{cantidad} {_VENTANA_PLURAL[granularidad]} "
            f"{_VENTANA_SEGUIDOS[granularidad]}")


def _texto_ventanas_cerradas(cantidad: int, granularidad: str) -> str:
    """«1 semana cerrada» / «2 semanas cerradas» / «2 meses cerrados»."""
    if cantidad == 1:
        return (f"1 {_VENTANA_SINGULAR[granularidad]} "
                f"{_VENTANA_CERRADO[granularidad]}")
    return (f"{cantidad} {_VENTANA_PLURAL[granularidad]} "
            f"{_VENTANA_CERRADOS[granularidad]}")
# «el último día» / «la última semana»: sin decir «ventana» en lo
# visible (matriz G3-3, ninguna jerga).
_ULTIMO_PERIODO = {
    "dia": "el último día", "semana": "la última semana",
    "mes": "el último mes", "ano": "el último año",
    "total": "el último periodo",
}
_ULTIMOS_PERIODOS = {
    "dia": "los últimos", "semana": "las últimas",
    "mes": "los últimos", "ano": "los últimos",
    "total": "los últimos",
}
_PERIODO_ANTERIOR = {
    "dia": "frente al día anterior",
    "semana": "frente a la semana anterior",
    "mes": "frente al mes anterior",
    "ano": "frente al año anterior",
}


def frase_regla(
    regla: dict[str, Any],
    personales: set[str] | None = None,
    nombre_salida: str | None = None,
) -> str:
    """La frase llana generada desde la regla validada (matriz G1-2).

    Nombra cifra, recorte, comparador con su borde exacto, umbral
    con su formato y persistencia si la hay; ninguna parte puede
    decir algo que la regla no diga.
    """
    personales = personales or set()
    condicion = regla["condicion"]
    if condicion["tipo"] == "fuente":
        fuentes = condicion.get("fuentes") or []
        if len(fuentes) == 1:
            sujeto = f"la fuente «{fuentes[0]}»"
        elif fuentes:
            sujeto = "alguna de las fuentes " + ", ".join(
                f"«{nombre}»" for nombre in fuentes)
        else:
            sujeto = "la fuente"
        de_salida = f" de «{nombre_salida}»" if nombre_salida else ""
        return (
            f"Avísame si {sujeto}{de_salida} deja de actualizar "
            "según su cadencia declarada.")
    if condicion["tipo"] == "ausencia":
        columna = str(condicion["columna_entidad"])
        granularidad_a = regla["ventana"]["granularidad"]
        periodos = int(condicion["periodos_ausencia"])
        recorte_a = texto_recorte(regla, personales)
        coletilla = f", {recorte_a}," if recorte_a else ""
        cuando = (
            f"durante {_texto_ventanas_seguidas(periodos, granularidad_a)}"
            if periodos > 1 else f"durante 1 {_VENTANA_SINGULAR[granularidad_a]}")
        if condicion.get("entidad_valor") is not None:
            if columna in personales:
                sujeto = (f"{_sustantivo_personal(columna)} "
                          f"{VALOR_PERSONAL_OCULTO}")
            else:
                sujeto = f"{_nombre_llano_columna(columna)} = {condicion['entidad_valor']}"
            importancia = ""
            if condicion.get("umbral_importancia") is not None:
                importancia = (
                    f" (importante: {nombre_cifra(regla)} de "
                    f"{formatear_cifra(condicion['umbral_importancia'], formato_cifra(regla))} "
                    f"o más en {_VENTANA_INDEFINIDO[granularidad_a]})")
            return (f"Avísame si {sujeto}{importancia}{coletilla} deja de "
                    f"tener actividad {cuando}.")
        if columna in personales:
            # Matriz G1-24: la frase dice «un cliente (dato
            # personal oculto)» tal cual, sin nombrar a nadie.
            return (
                f"Avísame si {_sustantivo_personal(columna)} "
                f"{VALOR_PERSONAL_OCULTO} cuenta como importante "
                f"({nombre_cifra(regla)} de "
                f"{formatear_cifra(condicion['umbral_importancia'], formato_cifra(regla))} "
                f"o más en {_VENTANA_INDEFINIDO[granularidad_a]})"
                f"{coletilla} y deja de tener actividad {cuando}.")
        return (
            f"Avísame si una entidad importante de "
            f"{_nombre_llano_columna(columna)} ({nombre_cifra(regla)} de "
            f"{formatear_cifra(condicion['umbral_importancia'], formato_cifra(regla))} "
            f"o más en {_VENTANA_INDEFINIDO[granularidad_a]}){coletilla} "
            f"deja de tener actividad {cuando}.")
    cifra = nombre_cifra(regla)
    recorte = texto_recorte(regla, personales)
    if recorte:
        cifra = f"{cifra}, {recorte},"
    granularidad = regla["ventana"]["granularidad"]
    persistencia = int(condicion.get("persistencia") or 1)
    if condicion["tipo"] == "umbral":
        umbral = formatear_cifra(condicion["umbral"], formato_cifra(regla))
        verbo = {
            "menor": f"baja de {umbral}",
            "menor_igual": f"llega a {umbral} o menos",
            "mayor": f"sube de {umbral}",
            "mayor_igual": f"llega a {umbral} o más",
        }[condicion["comparador"]]
        if persistencia > 1:
            cuando = (f"durante "
                      f"{_texto_ventanas_seguidas(persistencia, granularidad)}")
        else:
            cuando = _VENTANA_TEXTO[granularidad]
        return f"Avísame si {cifra} {verbo} {cuando}."
    # Variación frente al periodo anterior equivalente.
    if condicion["unidad"] == "porcentaje":
        magnitud = formatear_cifra(condicion["umbral"], "porcentaje")
        cantidad = f"un {magnitud}"
    else:
        cantidad = formatear_cifra(condicion["umbral"], formato_cifra(regla))
    direccion = "baja" if condicion["comparador"].startswith("menor") else "sube"
    if condicion["comparador"] in ("menor", "mayor"):
        verbo = f"{direccion} más de {cantidad}"
    else:
        verbo = f"{direccion} {cantidad} o más"
    frase = (
        f"Avísame si {cifra} {verbo} {_PERIODO_ANTERIOR[granularidad]}")
    if persistencia > 1:
        frase += (f", durante "
                  f"{_texto_ventanas_seguidas(persistencia, granularidad)}")
    return frase + "."


def cumple_umbral(valor: float, comparador: str, umbral: float) -> bool:
    """El borde exacto (matriz G1-6): «baja de 30» no salta con 30."""
    if comparador == "menor":
        return valor < umbral
    if comparador == "menor_igual":
        return valor <= umbral
    if comparador == "mayor":
        return valor > umbral
    return valor >= umbral


def _percentil_ordenado(ordenados: list[float], porcentaje: int) -> float:
    """Percentil por rango más cercano: el de las cuentas de S10.

    Con 20 valores, el 25 es el 5.º, el 75 el 15.º y el 10 el 2.º:
    índice ``ceil(p/100 · n)``, comprobable a mano.
    """
    indice = max(1, math.ceil(porcentaje / 100 * len(ordenados)))
    return ordenados[indice - 1]


def propuesta_desde_serie(
    valores_cerrados: list[float],
    direccion: str,
    formato: str,
    persistencia: int = 1,
    granularidad: str = "dia",
) -> dict[str, Any]:
    """Propuesta de umbral desde el histórico, con cuentas (D5 A).

    Rango normal = percentiles 25–75 en llano; umbral propuesto en
    el percentil 10 si se avisa de bajada o el 90 si de subida,
    redondeado al formato de la cifra; cuenta retrospectiva honesta
    de cuántas veces habría saltado en las ventanas miradas, con la
    persistencia pedida. Sin serie suficiente no se propone nada y
    se dice por qué (matriz G1-8). Nunca se guarda sola (G1-9).
    """
    valores = [float(v) for v in valores_cerrados if v is not None]
    if direccion not in ("baja", "sube"):
        raise _error("La propuesta tiene que decir si avisa de bajada o de subida.")
    if len(valores) < MIN_VENTANAS_PROPUESTA:
        return {
            "hay_propuesta": False,
            "ventanas_cerradas": len(valores),
            "minimo_ventanas": MIN_VENTANAS_PROPUESTA,
            "motivo": (
                "No hay histórico suficiente para proponer una "
                f"cifra: hacen falta al menos "
                f"{MIN_VENTANAS_PROPUESTA} "
                f"{_VENTANA_PLURAL.get(granularidad, 'periodos')} ya "
                f"{_VENTANA_CERRADOS.get(granularidad, 'cerrados')} "
                f"con cifra y hay {len(valores)}. Pon tú la cifra a "
                "partir de la que quieres que avise."),
        }
    ordenados = sorted(valores)
    normal_desde = _percentil_ordenado(ordenados, 25)
    normal_hasta = _percentil_ordenado(ordenados, 75)
    percentil = 10 if direccion == "baja" else 90
    crudo = _percentil_ordenado(ordenados, percentil)
    decimales = 1 if formato == "porcentaje" else 2
    umbral = round(crudo, decimales)
    if umbral <= 0:
        return {
            "hay_propuesta": False,
            "ventanas_cerradas": len(valores),
            "minimo_ventanas": MIN_VENTANAS_PROPUESTA,
            "motivo": (
                "El histórico no da una cifra usable mayor que cero "
                "para proponer: pon tú la cifra a partir de la que "
                "quieres que avise."),
        }
    comparador = "menor" if direccion == "baja" else "mayor"
    saltos = 0
    racha = 0
    for valor in valores:
        if cumple_umbral(valor, comparador, umbral):
            racha += 1
            if racha == max(1, persistencia):
                saltos += 1
        else:
            racha = 0
    verbo = "baja de" if direccion == "baja" else "sube de"
    return {
        "hay_propuesta": True,
        "direccion": direccion,
        "umbral_propuesto": umbral,
        "comparador": comparador,
        "rango_normal": {"desde": normal_desde, "hasta": normal_hasta},
        "ventanas_cerradas": len(valores),
        "veces_habria_saltado": saltos,
        "persistencia": max(1, persistencia),
        "explicacion": (
            f"Lo normal es {formatear_cifra(normal_desde, formato)}–"
            f"{formatear_cifra(normal_hasta, formato)}; avisar si "
            f"{verbo} {formatear_cifra(umbral, formato)} habría "
            f"saltado {saltos} "
            f"{'vez' if saltos == 1 else 'veces'} en "
            f"{_ULTIMOS_PERIODOS.get(granularidad, 'los últimos')} "
            f"{len(valores)} "
            f"{_VENTANA_PLURAL.get(granularidad, 'periodos')} ya "
            f"{_VENTANA_CERRADOS.get(granularidad, 'cerrados')}."),
    }


def vista_previa_desde_serie(
    regla: dict[str, Any],
    ventanas: list[dict[str, Any]],
    cifra_total: float | None,
) -> dict[str, Any]:
    """«Con los datos de hoy: saltaría / no saltaría» (matriz G1-10).

    Solo lee la serie ya calculada con el productor del panel: no
    crea episodio, no marca nada como visto y no evalúa en fondo.
    ``saltaria`` es ``None`` cuando con los datos de hoy no se puede
    decir, y el motivo lo declara en llano.
    """
    condicion = regla["condicion"]
    granularidad = regla["ventana"]["granularidad"]
    formato = formato_cifra(regla)
    if condicion["tipo"] == "umbral" and granularidad == "total":
        if cifra_total is None:
            return {
                "saltaria": None, "cifra_actual": None,
                "periodo": "cifra total",
                "declaracion": (
                    "Con los datos de hoy no se puede decir: la cifra "
                    "total no tiene valores con ese recorte; no es un cero."),
            }
        saltaria = cumple_umbral(
            cifra_total, condicion["comparador"], condicion["umbral"])
        return {
            "saltaria": saltaria, "cifra_actual": cifra_total,
            "periodo": "cifra total",
            "declaracion": (
                f"Con los datos de hoy: "
                f"{'saltaría' if saltaria else 'no saltaría'} "
                f"(la cifra total vale "
                f"{formatear_cifra(cifra_total, formato)})."),
        }
    con_valor = [v for v in ventanas if v.get("valor") is not None]
    if condicion["tipo"] == "umbral":
        persistencia = int(condicion.get("persistencia") or 1)
        ultimas = ventanas[-persistencia:] if ventanas else []
        if len(ultimas) < persistencia or any(
                v.get("valor") is None for v in ultimas):
            return {
                "saltaria": False,
                "cifra_actual": con_valor[-1]["valor"] if con_valor else None,
                "periodo": con_valor[-1]["etiqueta"] if con_valor else None,
                "declaracion": (
                    "Con los datos de hoy: no saltaría todavía; aún no "
                    f"hay {_texto_ventanas_seguidas(persistencia, granularidad)} "
                    "con cifra para contar la racha."),
            }
        saltaria = all(
            cumple_umbral(v["valor"], condicion["comparador"],
                          condicion["umbral"])
            for v in ultimas)
        ultima = ultimas[-1]
        en_curso = "" if ultima.get("cerrada") else (
            f" {_ULTIMO_PERIODO[granularidad].capitalize()} "
            f"({ultima['etiqueta']}) aún va en curso.")
        racha = ""
        if persistencia > 1:
            racha = (
                f" Racha mirada: {ultimas[0]['etiqueta']} a "
                f"{ultima['etiqueta']}.")
        return {
            "saltaria": saltaria, "cifra_actual": ultima["valor"],
            "periodo": ultima["etiqueta"],
            "ventana_en_curso": not bool(ultima.get("cerrada")),
            "declaracion": (
                f"Con los datos de hoy: "
                f"{'saltaría' if saltaria else 'no saltaría'} "
                f"({_ULTIMO_PERIODO[granularidad]}, "
                f"{ultima['etiqueta']}, vale "
                f"{formatear_cifra(ultima['valor'], formato)})."
                f"{racha}{en_curso}"),
        }
    if condicion["tipo"] == "variacion":
        # La persistencia cuenta variaciones seguidas, no solo la
        # última: «durante 2 meses seguidos» exige que las 2 últimas
        # variaciones cerradas cumplan, cada una frente a su periodo
        # anterior (matriz G1-10). La ventana en curso no completa
        # la racha; con persistencia 1 y sin 2 cerradas se mira la
        # pareja con la en curso, declarándolo, como hasta ahora.
        persistencia = int(condicion.get("persistencia") or 1)
        # Las ventanas cerradas se miran contiguas y con sus
        # huecos: una ventana sin cifra rompe la racha, no se
        # salta en silencio contando como seguidos los periodos
        # separados por el hueco ni comparando con un periodo más
        # viejo llamándolo «el anterior» (matriz G1-10).
        cerradas = [v for v in ventanas if v.get("cerrada")]
        if persistencia > 1:
            tramo = cerradas[-(persistencia + 1):]
            huecos = [v for v in tramo if v.get("valor") is None]
            if len(tramo) < persistencia + 1 or huecos:
                if huecos:
                    etiquetas = ", ".join(
                        str(v["etiqueta"]) for v in huecos)
                    motivo = (
                        f"{etiquetas} no tiene cifra con ese recorte "
                        "y rompe la racha: los periodos separados por "
                        "ese hueco no son seguidos.")
                else:
                    motivo = (
                        f"aún no hay "
                        f"{_texto_ventanas_cerradas(persistencia, granularidad)} "
                        f"{_VENTANA_SEGUIDOS[granularidad]} "
                        "con variación que contar para la racha pedida.")
                return {
                    "saltaria": False,
                    "cifra_actual": (
                        con_valor[-1]["valor"] if con_valor else None),
                    "periodo": (
                        con_valor[-1]["etiqueta"] if con_valor else None),
                    "declaracion": (
                        "Con los datos de hoy: no saltaría todavía; "
                        + motivo),
                }
        elif len(cerradas) >= 2:
            tramo = cerradas[-2:]
        else:
            # Sin 2 cerradas, la pareja contigua con la ventana en
            # curso, declarándolo, como hasta ahora.
            tramo = ventanas[-2:]
        if len(tramo) < 2:
            return {
                "saltaria": None,
                "cifra_actual": con_valor[-1]["valor"] if con_valor else None,
                "periodo": con_valor[-1]["etiqueta"] if con_valor else None,
                "declaracion": (
                    "Con los datos de hoy no se puede decir: aún no hay "
                    "dos periodos con cifra para comparar con el "
                    "periodo anterior."),
            }
        huecos = [v for v in tramo if v.get("valor") is None]
        if huecos:
            etiquetas = ", ".join(str(v["etiqueta"]) for v in huecos)
            return {
                "saltaria": None,
                "cifra_actual": tramo[-1].get("valor"),
                "cifra_anterior": tramo[0].get("valor"),
                "periodo": tramo[-1]["etiqueta"],
                "periodo_anterior": tramo[0]["etiqueta"],
                "ventana_en_curso": not bool(tramo[-1].get("cerrada")),
                "declaracion": (
                    "Con los datos de hoy no se puede decir: "
                    f"{etiquetas} no tiene cifra con ese recorte, así "
                    "que no hay variación que calcular frente al "
                    "periodo anterior; no se salta el hueco comparando "
                    "con un periodo más viejo."),
            }
        direccion_pedida = (
            "baja" if condicion["comparador"].startswith("menor") else "sube")

        def _variacion_cumple(anterior, actual):
            """(cumple|None si no calculable, texto de la variación)."""
            if condicion["unidad"] == "porcentaje":
                if anterior["valor"] == 0:
                    return None, ""
                variacion = (100 * (actual["valor"] - anterior["valor"])
                             / anterior["valor"])
                magnitud = abs(variacion)
                direccion_real = (
                    "baja" if variacion < 0
                    else "sube" if variacion > 0 else "igual")
                texto = (
                    f"{formatear_cifra(abs(variacion), 'porcentaje')} "
                    f"{'menos' if variacion < 0 else 'más'} que "
                    f"{anterior['etiqueta']}")
            else:
                diferencia = actual["valor"] - anterior["valor"]
                magnitud = abs(diferencia)
                direccion_real = (
                    "baja" if diferencia < 0
                    else "sube" if diferencia > 0 else "igual")
                texto = (
                    f"{formatear_cifra(abs(diferencia), formato)} "
                    f"{'menos' if diferencia < 0 else 'más'} que "
                    f"{anterior['etiqueta']}")
            if direccion_real != direccion_pedida:
                return False, texto
            if condicion["comparador"] in ("menor", "mayor"):
                return magnitud > condicion["umbral"], texto
            return magnitud >= condicion["umbral"], texto

        resultados = [
            _variacion_cumple(tramo[i], tramo[i + 1])
            for i in range(len(tramo) - 1)]
        anterior, actual = tramo[-2], tramo[-1]
        texto_variacion = resultados[-1][1]
        if any(resultado is False for resultado, _ in resultados):
            saltaria: bool | None = False
        elif any(resultado is None for resultado, _ in resultados):
            # Alguna variación de la racha no se puede calcular
            # (periodo anterior a cero en porcentaje): no es un
            # «no pasa» ni un «saltaría» fingido.
            cero = next(
                tramo[i] for i, (resultado, _) in enumerate(resultados)
                if resultado is None)
            return {
                "saltaria": None, "cifra_actual": actual["valor"],
                "cifra_anterior": anterior["valor"],
                "periodo": actual["etiqueta"],
                "periodo_anterior": anterior["etiqueta"],
                "ventana_en_curso": not bool(actual.get("cerrada")),
                "declaracion": (
                    "Con los datos de hoy no se puede decir en "
                    f"porcentaje: el periodo anterior "
                    f"({cero['etiqueta']}) valía cero y no hay "
                    "variación que calcular."),
            }
        else:
            saltaria = True
        en_curso = "" if actual.get("cerrada") else (
            f" {_ULTIMO_PERIODO[granularidad].capitalize()} "
            f"({actual['etiqueta']}) aún va en curso: la comparación "
            "es con el periodo anterior entero y se declara así.")
        racha = ""
        if persistencia > 1:
            racha = (
                f" Racha mirada: {tramo[1]['etiqueta']} a "
                f"{actual['etiqueta']}, "
                f"{_texto_ventanas_seguidas(persistencia, granularidad)}.")
        return {
            "saltaria": saltaria, "cifra_actual": actual["valor"],
            "cifra_anterior": anterior["valor"],
            "periodo": actual["etiqueta"],
            "periodo_anterior": anterior["etiqueta"],
            "ventana_en_curso": not bool(actual.get("cerrada")),
            "declaracion": (
                f"Con los datos de hoy: "
                f"{'saltaría' if saltaria else 'no saltaría'} "
                f"({actual['etiqueta']} vale "
                f"{formatear_cifra(actual['valor'], formato)}, "
                f"{texto_variacion}).{racha}{en_curso}"),
        }
    raise _error("La vista previa de fuente la compone el servicio con la llegada real.")


def entidades_ausentes(
    serie_entidades: dict[str, list[float | None]],
    periodos_ausencia: int,
    umbral_importancia: float | None,
    activas_en_curso: set[str] | None = None,
) -> list[dict[str, Any]]:
    """Entidades ausentes hoy según la serie por ventana cerrada.

    ``serie_entidades`` alinea cada entidad con las ventanas
    cerradas miradas (``None`` = sin actividad en esa ventana). Una
    entidad salta si lleva los últimos ``periodos_ausencia`` sin
    actividad y su última ventana con actividad antes de la racha
    alcanzó la importancia (o no hay umbral, entidad concreta).
    Entidad que nunca constó no salta, y la que volvió en la
    ventana en curso sigue activa hoy: no salta aunque lleve los
    periodos cerrados sin actividad (matriz G1-22).
    """
    activas = activas_en_curso or set()
    ausentes: list[dict[str, Any]] = []
    for entidad, valores in serie_entidades.items():
        if entidad in activas:
            continue
        if len(valores) <= periodos_ausencia:
            continue
        racha = valores[-periodos_ausencia:]
        if any(valor is not None for valor in racha):
            continue
        previas = [v for v in valores[:-periodos_ausencia] if v is not None]
        if not previas:
            continue
        ultima = previas[-1]
        if umbral_importancia is not None and ultima < umbral_importancia:
            continue
        ausentes.append({
            "entidad": entidad,
            "ultima_actividad_valor": ultima,
            "periodos_sin_actividad": periodos_ausencia,
        })
    return ausentes


def vista_previa_ausencia(
    regla: dict[str, Any],
    serie_entidades: dict[str, list[float | None]],
    etiquetas_cerradas: list[str],
    personal: bool,
    activas_en_curso: set[str] | None = None,
) -> dict[str, Any]:
    """Previa de ausencia con conteo y sin nombres personales (D9)."""
    condicion = regla["condicion"]
    periodos = int(condicion["periodos_ausencia"])
    granularidad = regla["ventana"]["granularidad"]
    activas = activas_en_curso or set()
    if condicion.get("entidad_valor") is not None:
        clave = str(condicion["entidad_valor"])
        if clave in activas:
            # Volvió en la ventana en curso: sigue activa hoy,
            # conste o no en las cerradas miradas.
            return {
                "saltaria": False, "entidades_ausentes": 0,
                "nombres": [], "activa_en_curso": True,
                "periodo": etiquetas_cerradas[-1] if etiquetas_cerradas else None,
                "declaracion": (
                    "Con los datos de hoy: no saltaría (la entidad "
                    "vigilada tiene actividad en el periodo en curso: "
                    "sigue activa)."),
            }
        if clave not in serie_entidades or all(
                v is None for v in serie_entidades[clave]):
            return {
                "saltaria": None, "entidades_ausentes": 0,
                "nombres": [],
                "periodo": etiquetas_cerradas[-1] if etiquetas_cerradas else None,
                "declaracion": (
                    "Con los datos de hoy no se puede decir: esa entidad "
                    "no consta con actividad en los periodos mirados; "
                    "no es un «no pasa»."),
            }
        serie = {clave: serie_entidades[clave]}
    else:
        serie = serie_entidades
    ausentes = entidades_ausentes(
        serie, periodos, condicion.get("umbral_importancia"), activas)
    saltaria = bool(ausentes)
    nombres = (
        [] if personal else [str(a["entidad"]) for a in ausentes])
    detalle = ""
    if ausentes and not personal:
        detalle = " (" + ", ".join(nombres) + ")"
    elif ausentes:
        detalle = f" {VALOR_PERSONAL_OCULTO}"
    # Frase acabada y honesta: «importante» solo si la persona
    # declaró umbral de importancia; la entidad concreta sin ese
    # umbral no se llama importante (matriz G1-22).
    tramo = _texto_ventanas_cerradas(periodos, granularidad)
    if condicion.get("entidad_valor") is not None:
        cuenta = (
            f"la entidad vigilada lleva {tramo} sin actividad"
            if ausentes else
            f"la entidad vigilada no lleva {tramo} sin actividad")
    elif condicion.get("umbral_importancia") is not None:
        cuenta = (
            f"1 entidad importante lleva {tramo} sin actividad"
            if len(ausentes) == 1 else
            f"{len(ausentes)} entidades importantes llevan {tramo} "
            "sin actividad")
    else:
        cuenta = (
            f"1 entidad lleva {tramo} sin actividad"
            if len(ausentes) == 1 else
            f"{len(ausentes)} entidades llevan {tramo} sin actividad")
    return {
        "saltaria": saltaria,
        "entidades_ausentes": len(ausentes),
        "nombres": nombres,
        "periodo": etiquetas_cerradas[-1] if etiquetas_cerradas else None,
        "declaracion": (
            f"Con los datos de hoy: "
            f"{'saltaría' if saltaria else 'no saltaría'} "
            f"({cuenta}{detalle})."),
    }


def propuesta_importancia_desde_serie(
    serie_entidades: dict[str, list[float | None]],
    periodos_ausencia: int,
    formato: str,
) -> dict[str, Any]:
    """Propuesta de importancia: el cuarto con más actividad (G1-23).

    Umbral propuesto = percentil 75 de las cifras entidad-ventana
    cerradas; retrospectiva = cuántas entidades habrían saltado en
    algún punto del tramo mirado con esa importancia y esa ausencia.
    Sin 8 cifras entidad-ventana no se propone nada.
    """
    valores = [v for serie in serie_entidades.values() for v in serie
               if v is not None]
    if len(valores) < MIN_VENTANAS_PROPUESTA:
        return {
            "hay_propuesta": False,
            "cifras_entidad_ventana": len(valores),
            "minimo": MIN_VENTANAS_PROPUESTA,
            "motivo": (
                "No hay histórico suficiente para proponer qué cuenta "
                f"como importante: hacen falta al menos "
                f"{MIN_VENTANAS_PROPUESTA} cifras de entidad por "
                f"periodo ya cerrado y hay {len(valores)}. Pon tú la "
                "cifra de importancia."),
        }
    ordenados = sorted(valores)
    normal_desde = _percentil_ordenado(ordenados, 25)
    normal_hasta = _percentil_ordenado(ordenados, 75)
    umbral = round(normal_hasta, 1 if formato == "porcentaje" else 2)
    if umbral <= 0:
        return {
            "hay_propuesta": False,
            "cifras_entidad_ventana": len(valores),
            "minimo": MIN_VENTANAS_PROPUESTA,
            "motivo": (
                "El histórico no da una importancia usable mayor que "
                "cero: pon tú la cifra de importancia."),
        }
    # Retrospectiva: en cada ventana cerrada, entidades que en ese
    # punto completaban la ausencia tras importancia; cada entidad
    # cuenta una vez aunque siga ausente después.
    habrian: set[str] = set()
    total_ventanas = max((len(s) for s in serie_entidades.values()), default=0)
    for corte in range(periodos_ausencia + 1, total_ventanas + 1):
        parcial = {e: s[:corte] for e, s in serie_entidades.items()}
        for ausente in entidades_ausentes(parcial, periodos_ausencia, umbral):
            habrian.add(str(ausente["entidad"]))
    return {
        "hay_propuesta": True,
        "umbral_importancia_propuesto": umbral,
        "rango_normal": {"desde": normal_desde, "hasta": normal_hasta},
        "cifras_entidad_ventana": len(valores),
        "entidades_habrian_saltado": len(habrian),
        "explicacion": (
            f"Lo normal por entidad y periodo es "
            f"{formatear_cifra(normal_desde, formato)}–"
            f"{formatear_cifra(normal_hasta, formato)}; contar como "
            f"importante desde {formatear_cifra(umbral, formato)} (el "
            f"cuarto con más actividad) habría avisado de "
            f"{len(habrian)} "
            f"{'entidad' if len(habrian) == 1 else 'entidades'} "
            "en el tramo mirado."),
    }


# -- Evaluación sin ruido (F6 G2, D3/D4) -----------------------------
# Un episodio por problema: se abre al cumplirse la condición con su
# persistencia, se actualiza mientras sigue y se resuelve solo al
# salir de la zona por el margen de histéresis declarado (2 % del
# umbral), para que oscilar por céntimos no abra y cierre en cadena.
HISTERESIS = 0.02
# Empeoramiento declarado para reavisar tras visto/posponer (D4):
# la cifra se aleja del umbral un 10 % o más de este.
EMPEORAMIENTO = 0.10
# Cobertura mínima del periodo en curso para declarar variación
# frente al tramo equivalente (criterio caída fuerte F2): con menos
# de medio periodo no se declara caída ni subida.
COBERTURA_MINIMA_VARIACION = 0.5


def limite_resolucion(comparador: str, umbral: float) -> float:
    """Cifra a la que hay que volver para resolver (histéresis D4).

    «Baja de 30 €» se resuelve al volver a 30,60 € o más; «sube de
    100» al bajar a 98 o menos. El margen se declara en el episodio.
    """
    if comparador.startswith("menor"):
        return umbral * (1 + HISTERESIS)
    return umbral * (1 - HISTERESIS)


def resuelve_umbral(valor: float, comparador: str, umbral: float) -> bool:
    """True si la cifra salió de la zona por el margen declarado."""
    limite = limite_resolucion(comparador, umbral)
    if comparador.startswith("menor"):
        return valor >= limite
    return valor <= limite


def empeorado_umbral(valor: float, comparador: str, umbral: float) -> bool:
    """True si la cifra se alejó del umbral un 10 % o más (D4)."""
    if umbral == 0:
        return False
    if comparador.startswith("menor"):
        return valor <= umbral * (1 - EMPEORAMIENTO)
    return valor >= umbral * (1 + EMPEORAMIENTO)


def _racha_final(cumplen: list[bool]) -> int:
    racha = 0
    for cumple in reversed(cumplen):
        if not cumple:
            break
        racha += 1
    return racha


def evaluar_umbral_serie(
    regla: dict[str, Any],
    ventanas: list[dict[str, Any]],
    cifra_total: float | None,
) -> dict[str, Any]:
    """Veredicto de umbral sobre la serie del panel (matriz G2-1/3/6).

    Devuelve ``pasa`` (condición cumplida con su persistencia),
    ``no_pasa`` o ``no_evaluable`` con motivo, la cifra y el periodo
    mirados, el «desde cuándo» de la racha según los datos y si la
    cifra ya salió por la histéresis (``resuelve``). No crea ni
    resuelve episodios: eso lo hace el servicio con este veredicto.
    """
    condicion = regla["condicion"]
    granularidad = regla["ventana"]["granularidad"]
    formato = formato_cifra(regla)
    comparador = condicion["comparador"]
    umbral = float(condicion["umbral"])
    persistencia = int(condicion.get("persistencia") or 1)
    limite = limite_resolucion(comparador, umbral)
    base = {
        "umbral": umbral,
        "limite_resolucion": limite,
        "histeresis_texto": (
            f"Se resuelve al volver a "
            f"{formatear_cifra(limite, formato)}"
            f"{' o más' if comparador.startswith('menor') else ' o menos'} "
            "(margen del 2 % sobre la cifra pedida, para no abrir "
            "y cerrar por céntimos)."),
    }
    if granularidad == "total":
        if cifra_total is None:
            return {**base, "resultado": "no_evaluable", "cifra": None,
                    "periodo": "cifra total", "periodo_clave": "total",
                    "desde": None, "desde_clave": None, "racha": 0,
                    "resuelve": False, "empeorado": False,
                    "motivo": ("la cifra total no tiene valores con ese "
                               "recorte; no es un cero")}
        pasa = cumple_umbral(cifra_total, comparador, umbral)
        return {**base,
                "resultado": "pasa" if pasa else "no_pasa",
                "cifra": cifra_total, "periodo": "cifra total",
                "periodo_clave": "total",
                "desde": "la cifra total" if pasa else None,
                "desde_clave": "total" if pasa else None,
                "racha": 1 if pasa else 0,
                "resuelve": resuelve_umbral(cifra_total, comparador, umbral),
                "empeorado": empeorado_umbral(cifra_total, comparador, umbral),
                "motivo": ""}
    if not ventanas:
        return {**base, "resultado": "no_evaluable", "cifra": None,
                "periodo": None, "periodo_clave": None, "desde": None,
                "desde_clave": None, "racha": 0, "resuelve": False,
                "empeorado": False,
                "motivo": "sin filas con ese recorte en ningún periodo"}
    ultima = ventanas[-1]
    if ultima.get("valor") is None:
        return {**base, "resultado": "no_evaluable", "cifra": None,
                "periodo": ultima["etiqueta"],
                "periodo_clave": ultima["clave"], "desde": None,
                "desde_clave": None, "racha": 0, "resuelve": False,
                "empeorado": False,
                "motivo": (f"{ultima['etiqueta']} no tiene cifra con ese "
                           "recorte; un hueco no es un cero ni resuelve "
                           "un aviso abierto")}
    cumplen = [
        v.get("valor") is not None
        and cumple_umbral(v["valor"], comparador, umbral)
        for v in ventanas
    ]
    racha = _racha_final(cumplen)
    pasa = racha >= persistencia
    desde = ventanas[-racha] if racha else None
    valor = float(ultima["valor"])
    return {**base,
            "resultado": "pasa" if pasa else "no_pasa",
            "cifra": valor, "periodo": ultima["etiqueta"],
            "periodo_clave": ultima["clave"],
            "ventana_en_curso": not bool(ultima.get("cerrada")),
            "desde": desde["etiqueta"] if desde else None,
            "desde_clave": desde["clave"] if desde else None,
            "racha": racha, "persistencia": persistencia,
            "resuelve": resuelve_umbral(valor, comparador, umbral),
            "empeorado": empeorado_umbral(valor, comparador, umbral),
            "motivo": ""}


def _variacion_par(
    condicion: dict[str, Any], par: dict[str, Any],
) -> dict[str, Any]:
    """Magnitud y dirección de un par actual/anterior equivalente."""
    actual, anterior = par.get("valor"), par.get("valor_anterior")
    if actual is None or anterior is None:
        return {"cumple": None, "magnitud": None, "variacion": None,
                "motivo": par.get("motivo") or "sin cifra comparable"}
    if condicion["unidad"] == "porcentaje":
        if anterior == 0:
            return {"cumple": None, "magnitud": None, "variacion": None,
                    "motivo": (f"el periodo anterior "
                               f"({par['etiqueta_anterior']}) valía cero y "
                               "no hay variación en porcentaje que calcular")}
        variacion = 100 * (actual - anterior) / anterior
    else:
        variacion = actual - anterior
    direccion = "baja" if variacion < 0 else "sube" if variacion > 0 else "igual"
    pedida = "baja" if condicion["comparador"].startswith("menor") else "sube"
    magnitud = abs(variacion)
    if direccion != pedida:
        cumple = False
    elif condicion["comparador"] in ("menor", "mayor"):
        cumple = magnitud > condicion["umbral"]
    else:
        cumple = magnitud >= condicion["umbral"]
    return {"cumple": cumple, "magnitud": magnitud,
            "variacion": variacion, "direccion": direccion, "motivo": ""}


def evaluar_variacion_serie(
    regla: dict[str, Any], pares: list[dict[str, Any]],
) -> dict[str, Any]:
    """Veredicto de variación frente al anterior equivalente (G2-8).

    ``pares`` viene del productor del panel con el tramo equivalente
    ya recortado y su cobertura. Con persistencia mayor que 1 solo
    cuentan variaciones de ventanas cerradas seguidas; con 1, la
    ventana en curso cuenta solo con cobertura de medio periodo o
    más, declarada. Resuelve al salir por la histéresis del 2 %.
    """
    condicion = regla["condicion"]
    formato = formato_cifra(regla)
    umbral = float(condicion["umbral"])
    persistencia = int(condicion.get("persistencia") or 1)
    unidad_texto = "%" if condicion["unidad"] == "porcentaje" else formato
    limite_magnitud = umbral * (1 - HISTERESIS)
    base = {
        "umbral": umbral, "unidad": condicion["unidad"],
        "limite_resolucion": limite_magnitud,
        "histeresis_texto": (
            "Se resuelve cuando la variación deja de pasar de "
            f"{formatear_cifra(limite_magnitud, unidad_texto)} "
            "(margen del 2 % sobre lo pedido, para no abrir y cerrar "
            "por céntimos)."),
    }
    if not pares:
        return {**base, "resultado": "no_evaluable", "cifra": None,
                "cifra_anterior": None, "periodo": None,
                "periodo_clave": None, "desde": None, "desde_clave": None,
                "racha": 0, "resuelve": False, "empeorado": False,
                "cobertura": None,
                "motivo": ("aún no hay dos periodos con cifra para "
                           "comparar con el periodo anterior")}
    if persistencia > 1:
        mirados = [p for p in pares if p.get("cerrada")]
        if len(mirados) < persistencia:
            ultimo = pares[-1]
            return {**base, "resultado": "no_pasa",
                    "cifra": ultimo.get("valor"),
                    "cifra_anterior": ultimo.get("valor_anterior"),
                    "periodo": ultimo["etiqueta"],
                    "periodo_clave": ultimo["clave"], "desde": None,
                    "desde_clave": None, "racha": 0, "resuelve": False,
                    "empeorado": False,
                    "cobertura": ultimo.get("cobertura"),
                    "motivo": (
                        "aún no hay "
                        + _texto_ventanas_cerradas(
                            persistencia,
                            regla["ventana"]["granularidad"])
                        + " con variación que contar para la racha "
                        "pedida; el periodo en curso no la completa")}
        mirados = mirados[-persistencia:]
    else:
        mirados = pares[-1:]
    ultimo = mirados[-1]
    cobertura = ultimo.get("cobertura")
    if not ultimo.get("cerrada") and cobertura is not None \
            and cobertura < COBERTURA_MINIMA_VARIACION:
        return {**base, "resultado": "no_evaluable",
                "cifra": ultimo.get("valor"),
                "cifra_anterior": ultimo.get("valor_anterior"),
                "periodo": ultimo["etiqueta"],
                "periodo_clave": ultimo["clave"],
                "periodo_anterior": ultimo.get("etiqueta_anterior"),
                "desde": None, "desde_clave": None, "racha": 0,
                "resuelve": False, "empeorado": False,
                "cobertura": cobertura,
                "motivo": (f"el periodo en curso ({ultimo['etiqueta']}) "
                           f"lleva una cobertura de "
                           f"{formatear_cifra(cobertura * 100, 'porcentaje')} "
                           "del periodo: con menos de medio periodo no "
                           "se declara variación frente al tramo "
                           "equivalente")}
    resultados = [_variacion_par(condicion, par) for par in mirados]
    if any(r["cumple"] is None for r in resultados):
        motivo = next(r["motivo"] for r in resultados if r["cumple"] is None)
        return {**base, "resultado": "no_evaluable",
                "cifra": ultimo.get("valor"),
                "cifra_anterior": ultimo.get("valor_anterior"),
                "periodo": ultimo["etiqueta"],
                "periodo_clave": ultimo["clave"],
                "periodo_anterior": ultimo.get("etiqueta_anterior"),
                "desde": None, "desde_clave": None, "racha": 0,
                "resuelve": False, "empeorado": False,
                "cobertura": cobertura, "motivo": motivo}
    # Racha real hacia atrás sobre pares cerrados contiguos cuando
    # la persistencia es 1 y el último es cerrado, para el «desde».
    pasa = all(r["cumple"] for r in resultados)
    racha = 0
    desde = None
    if pasa:
        if persistencia > 1 or ultimo.get("cerrada"):
            for par in reversed([p for p in pares if p.get("cerrada")]):
                if _variacion_par(condicion, par)["cumple"]:
                    racha += 1
                    desde = par
                else:
                    break
        else:
            racha, desde = 1, ultimo
    ultimo_r = resultados[-1]
    pedida = "baja" if condicion["comparador"].startswith("menor") else "sube"
    en_direccion = ultimo_r["direccion"] == pedida
    magnitud = ultimo_r["magnitud"] or 0.0
    resuelve = not en_direccion or magnitud <= limite_magnitud
    empeorado = en_direccion and magnitud >= umbral * (1 + EMPEORAMIENTO)
    return {**base,
            "resultado": "pasa" if pasa else "no_pasa",
            "cifra": ultimo.get("valor"),
            "cifra_anterior": ultimo.get("valor_anterior"),
            "periodo": ultimo["etiqueta"],
            "periodo_clave": ultimo["clave"],
            "periodo_anterior": ultimo.get("etiqueta_anterior"),
            "ventana_en_curso": not bool(ultimo.get("cerrada")),
            "cobertura": cobertura,
            "equivalente": bool(ultimo.get("equivalente")),
            "variacion": ultimo_r["variacion"],
            "magnitud": magnitud,
            "desde": desde["etiqueta"] if desde else None,
            "desde_clave": desde["clave"] if desde else None,
            "racha": racha, "persistencia": persistencia,
            "resuelve": resuelve, "empeorado": empeorado, "motivo": ""}
