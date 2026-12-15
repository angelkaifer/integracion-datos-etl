"""Sugerencias de siguiente paso y columna deducida desde ejemplos.

La asistencia propone; nunca ejecuta nada por su cuenta. Una sugerencia solo
se convierte en nodo cuando la persona usuaria pulsa su botón.
"""

import re
import unicodedata
from collections import Counter
from datetime import date, datetime

from .tipos import Tabla, Valor, convertir, es_vacio

_IDENTIFICADORES = {
    "id",
    "codigo",
    "código",
    "clave",
    "key",
    "identificador",
    "dni",
    "nif",
    "nie",
    "referencia",
    "id_pedido",
}
_ACCIONES_UNION = {
    "unir_tablas",
    "apilar",
    "buscar_en_otra",
    "mapear",
    "filas_sin_pareja",
    "generar_esperadas",
}
_SEPARADORES = (" - ", ", ", " · ", "/", "_", "-", " ", "")


def _plural(cantidad: int, singular: str, plural: str) -> str:
    """Devuelve «1 fila» o «3 filas» según la cantidad."""
    return f"{cantidad} {singular}" if cantidad == 1 else f"{cantidad} {plural}"


def _clave_fila(fila: dict, nombres: list[str]) -> tuple[tuple[str, object], ...]:
    """Clave comparable de una fila, distinguiendo 1, True y «1»."""
    clave: list[tuple[str, object]] = []
    for nombre in nombres:
        valor = fila.get(nombre)
        if isinstance(valor, bool):
            clave.append(("si_no", valor))
        elif isinstance(valor, int | float):
            # 1 y 1.0 son el mismo número: la fila está repetida
            # aunque un valor llegara entero y otro decimal.
            clave.append(("numero", valor))
        elif valor is None:
            clave.append(("vacio", None))
        else:
            clave.append(("texto", valor))
    return tuple(clave)


def _analizar(tabla: Tabla, filas_error: tuple) -> dict:
    """Cuenta errores, vacíos, espacios y duplicados de un resultado."""
    filas = list(tabla.filas) + [error.fila for error in filas_error]
    errores: Counter[str] = Counter()
    vacios: Counter[str] = Counter()
    espacios: Counter[str] = Counter()
    dobles: Counter[str] = Counter()
    ejemplo_error: tuple[str, object] | None = None
    for error in filas_error:
        for columna in error.columnas_malas:
            errores[columna] += 1
            if ejemplo_error is None:
                ejemplo_error = (columna, error.fila.get(columna))
    nombres = tabla.nombres()
    vistas: set[tuple] = set()
    duplicadas = 0
    for fila in filas:
        for columna in tabla.columnas:
            valor = fila.get(columna.nombre)
            if es_vacio(valor):
                vacios[columna.nombre] += 1
            elif isinstance(valor, str) and any(c.isspace() for c in valor):
                # Cualquier espacio Unicode (duro, eme…), no solo el
                # normal y el tabulador: el nodo los limpia igual.
                limpio = valor.strip()
                if valor != limpio:
                    espacios[columna.nombre] += 1
                if re.sub(r"\s+", " ", limpio) != limpio:
                    dobles[columna.nombre] += 1
        # Vacío no coincide con vacío: una fila con alguna celda vacía
        # no se cuenta como repetida de otra.
        if any(es_vacio(fila.get(nombre)) for nombre in nombres):
            continue
        clave = _clave_fila(fila, nombres)
        if clave in vistas:
            duplicadas += 1
        else:
            vistas.add(clave)
    return {
        "errores": errores,
        "vacios": vacios,
        "espacios": espacios,
        "dobles": dobles,
        "duplicadas": duplicadas,
        "ejemplo_error": ejemplo_error,
        "total_error": len(filas_error),
    }


def sugerir_siguiente(
    tabla: Tabla,
    filas_error: tuple = (),
    *,
    accion: str | None = None,
    tipo_nodo: str = "accion",
    es_hoja: bool = False,
) -> list[dict]:
    """Propone hasta cuatro siguientes pasos según los datos vistos.

    Args:
        tabla: tabla de la salida correcta del nodo visto.
        filas_error: filas apartadas en su salida de error.
        accion: acción del nodo visto, si es un nodo de acción.
        tipo_nodo: ``fuente``, ``accion`` o ``salida``.
        es_hoja: si el nodo no alimenta todavía a ningún otro.

    Returns:
        Lista de sugerencias ``{accion, nombre, motivo, parametros,
        salida}``. ``salida`` dice desde qué salida del nodo visto se
        conecta el nodo nuevo: las correcciones de errores salen de la
        salida de error, para trabajar esas filas aparte sin perder la
        rama buena; el resto, de la correcta.
    """
    if tipo_nodo == "salida" or not tabla.columnas:
        return []
    analisis = _analizar(tabla, filas_error)
    sugerencias: list[dict] = []

    def anadir(accion_id: str, nombre: str, motivo: str, parametros: dict, salida="correcta"):
        if all(s["accion"] != accion_id for s in sugerencias):
            sugerencias.append(
                {
                    "accion": accion_id,
                    "nombre": nombre,
                    "motivo": motivo,
                    "parametros": parametros,
                    "salida": salida,
                }
            )

    if analisis["total_error"]:
        columna, valor = analisis["ejemplo_error"] or ("", "")
        anadir(
            "quitar_filas_con_errores",
            "Quitar las filas con errores",
            f"Hay {_plural(analisis['total_error'], 'fila', 'filas')} con un valor "
            f"que no encaja con su tipo (por ejemplo, «{valor}» en «{columna}»). "
            "Se apartan desde la salida de error; la rama buena no se toca.",
            {},
            "error",
        )
        if accion != "ver_filas_con_errores":
            anadir(
                "ver_filas_con_errores",
                "Ver filas con errores",
                "Recoge las "
                f"{_plural(analisis['total_error'], 'fila apartada', 'filas apartadas')} "
                "tal cual, con su motivo en una columna final, para "
                "mirarlas o conectarlas a una Salida y exportarlas. "
                "Es tu elección explícita: si nadie las recoge, todo "
                "sigue como hasta ahora.",
                {},
                "error",
            )
        if columna:
            tipo = tabla.columna(columna).tipo if tabla.columna(columna) else "texto"
            anadir(
                "cambiar_tipo",
                f"Cambiar el tipo de «{columna}»",
                f"Si la detección se equivocó con «{columna}» (ahora «{tipo}»), "
                "cámbiale el tipo a Texto: las filas apartadas por esa "
                "columna vuelven con las buenas.",
                {"columna": columna, "tipo_nuevo": "texto"},
            )
    # La columna con más casos, no la primera: 99 vacíos ganan a 1.
    for columna, cantidad in sorted(analisis["vacios"].items(), key=lambda par: -par[1]):
        anadir(
            "rellenar_vacios",
            "Rellenar vacíos",
            f"La columna «{columna}» tiene {_plural(cantidad, 'celda vacía', 'celdas vacías')}.",
            {"columna": columna, "modo": "valor_fijo", "valor": ""},
        )
        anadir(
            "quitar_filas_con_celdas_vacias",
            "Quitar filas incompletas",
            f"Si esas filas no sirven sin «{columna}», quita las que lo tengan vacío.",
            {"columnas": [columna]},
        )
        break
    # Un solo paso «Limpiar espacios» para extremos y dobles: si hay de
    # los dos, el modo «ambos» los limpia en el mismo nodo.
    con_extremos = sorted(analisis["espacios"].items(), key=lambda par: -par[1])
    con_dobles = sorted(analisis["dobles"].items(), key=lambda par: -par[1])
    if con_extremos or con_dobles:
        columnas_espacios = []
        for columna, _cantidad in con_extremos[:1] + con_dobles[:1]:
            if columna not in columnas_espacios:
                columnas_espacios.append(columna)
        modo_espacios = (
            "ambos" if con_extremos and con_dobles else "extremos" if con_extremos else "dobles"
        )
        anadir(
            "recortar_espacios",
            "Limpiar espacios",
            "Hay valores con espacios "
            + {
                "extremos": "al principio o al final",
                "dobles": "dobles entre palabras",
                "ambos": "al principio o al final y dobles entre palabras",
            }[modo_espacios]
            + f" (por ejemplo en «{columnas_espacios[0]}»).",
            {"columnas": columnas_espacios, "modo": modo_espacios},
        )
    if analisis["duplicadas"]:
        anadir(
            "quitar_duplicados",
            "Quitar repetidos",
            f"Hay {_plural(analisis['duplicadas'], 'fila repetida', 'filas repetidas')}.",
            {"columnas": tabla.nombres()},
        )
    if accion in _ACCIONES_UNION:
        anadir(
            "agrupar_resumir",
            "Agrupar y resumir",
            "Resumir los datos unidos por grupos, por ejemplo por canal.",
            {"agrupar": [], "medidas": [{"campo": None, "medida": "contar", "nombre": ""}]},
        )
    nombres = {nombre.strip().casefold() for nombre in tabla.nombres()}
    hay_identificador = bool(nombres & _IDENTIFICADORES) or any(
        nombre == "uuid"
        or nombre.startswith(("id_", "identificador", "referencia"))
        or nombre.endswith("_id")
        for nombre in nombres
    )
    if not hay_identificador:
        anadir(
            "numerar_filas",
            "Numerar filas",
            "La tabla no tiene ninguna columna que parezca un identificador: "
            "añade un «id» para distinguir cada fila.",
            {"modo": "id", "nombre": "id"},
        )
    if es_hoja:
        anadir(
            "salida",
            "＋ Salida",
            "Terminar aquí con una salida para exportar el resultado.",
            {},
        )
    return sugerencias[:4]


def correcciones_error(tabla: Tabla, filas_error: tuple = ()) -> list[dict]:
    """Acciones directas para corregir las filas con errores en un clic.

    Args:
        tabla: tabla del nodo visto (para conocer sus columnas y tipos).
        filas_error: filas apartadas en la salida de error.

    Returns:
        Lista vacía sin errores; si los hay, «Quitar las filas con
        errores» desde la salida de error y un «Cambiar el tipo de
        «columna»» por columna mala desde la correcta, que rescata las
        apartadas por esa columna y las deja con las buenas.
    """
    if not filas_error:
        return []
    por_columna: Counter[str] = Counter()
    for error in filas_error:
        for columna in error.columnas_malas:
            por_columna[columna] += 1
    correcciones = [
        {
            "accion": "quitar_filas_con_errores",
            "nombre": "Quitar las filas con errores",
            "motivo": f"Afecta a {_plural(len(filas_error), 'fila', 'filas')} "
            "de la salida de error; la rama buena queda como está.",
            "parametros": {},
            "salida": "error",
            "filas_afectadas": len(filas_error),
        }
    ]
    for columna, cantidad in por_columna.items():
        correcciones.append(
            {
                "accion": "cambiar_tipo",
                "nombre": f"Cambiar el tipo de «{columna}»",
                "motivo": f"Recupera {_plural(cantidad, 'fila', 'filas')} con "
                f"valores que no encajan en «{columna}» y las deja con "
                "las buenas.",
                "parametros": {"columna": columna, "tipo_nuevo": "texto"},
                "salida": "correcta",
                "filas_afectadas": cantidad,
            }
        )
    return correcciones


# --- Columna por ejemplos -------------------------------------------------


def _texto(valor: object) -> str | None:
    """Valor como texto visible, o None si está vacío."""
    if es_vacio(valor):
        return None
    if isinstance(valor, bool):
        return "sí" if valor else "no"
    if isinstance(valor, float) and valor.is_integer():
        return str(int(valor))
    return str(valor)


def _sin_acentos(texto: str) -> str:
    """Texto sin acentos ni diéresis, conservando la ñ."""
    # NFC: la ñ descompuesta también es ñ, no una n con acento.
    texto = unicodedata.normalize("NFC", texto)
    protegido = texto.replace("ñ", "\ue000").replace("Ñ", "\ue001")
    descompuesto = unicodedata.normalize("NFD", protegido)
    limpio = "".join(c for c in descompuesto if not unicodedata.combining(c))
    return limpio.replace("\ue000", "ñ").replace("\ue001", "Ñ")


def _fecha_de(valor: object) -> date | None:
    """Fecha de un valor fecha o fecha_hora, si se puede interpretar."""
    if not isinstance(valor, str):
        return None
    for tipo in ("fecha", "fecha_hora"):
        try:
            convertido = convertir(valor, tipo)
        except ValueError:
            continue
        if isinstance(convertido, str):
            try:
                return datetime.fromisoformat(convertido).date()
            except ValueError:
                continue
    return None


def _aplicar_deduccion(deduccion: dict, fila: dict) -> Valor:
    """Aplica una transformación deducida a una fila."""
    accion = deduccion["accion"]
    columnas = deduccion.get("columnas") or []
    if accion == "constante":
        return deduccion.get("valor")
    if accion == "concatenar":
        partes = [_texto(fila.get(c)) or "" for c in columnas]
        return deduccion.get("separador", " ").join(partes)
    valor = fila.get(columnas[0]) if columnas else None
    texto = _texto(valor)
    if texto is None:
        return None
    if accion == "copiar":
        return valor
    if accion == "mayusculas":
        return texto.upper()
    if accion == "minusculas":
        return texto.lower()
    if accion == "recortar":
        return texto.strip()
    if accion == "sin_acentos":
        return _sin_acentos(texto)
    if accion == "primera_palabra":
        palabras = texto.strip().split()
        return palabras[0] if palabras else None
    if accion == "ultima_palabra":
        palabras = texto.strip().split()
        return palabras[-1] if palabras else None
    if accion in ("anno", "mes", "dia"):
        fecha = _fecha_de(valor)
        if fecha is None:
            return None
        return {"anno": fecha.year, "mes": fecha.month, "dia": fecha.day}[accion]
    if accion == "prefijo":
        return f"{deduccion.get('valor', '')}{texto}"
    if accion == "sufijo":
        return f"{texto}{deduccion.get('valor', '')}"
    return None


def _descripcion_deduccion(deduccion: dict) -> str:
    """Explicación llana de la transformación deducida."""
    accion = deduccion["accion"]
    columnas = deduccion.get("columnas") or []
    primera = f"«{columnas[0]}»" if columnas else "la columna"
    textos = {
        "copiar": f"copiar {primera} tal cual",
        "mayusculas": f"poner {primera} en mayúsculas",
        "minusculas": f"poner {primera} en minúsculas",
        "recortar": f"recortar los espacios de {primera}",
        "sin_acentos": f"quitar los acentos de {primera}",
        "primera_palabra": f"quedarse con la primera palabra de {primera}",
        "ultima_palabra": f"quedarse con la última palabra de {primera}",
        "anno": f"sacar el año de {primera}",
        "mes": f"sacar el mes de {primera}",
        "dia": f"sacar el día de {primera}",
        "prefijo": f"poner «{deduccion.get('valor', '')}» delante de {primera}",
        "sufijo": f"poner «{deduccion.get('valor', '')}» detrás de {primera}",
        "constante": f"poner siempre «{deduccion.get('valor', '')}»",
    }
    if accion == "concatenar":
        lista = " + ".join(f"«{c}»" for c in columnas)
        separador = deduccion.get("separador", " ")
        return f"juntar {lista} con «{separador}» entre medias"
    return textos.get(accion, accion)


def deducir_desde_ejemplos(
    columnas: list[str], filas: list[dict], ejemplos: list[dict]
) -> dict | None:
    """Deduce la transformación que explican los ejemplos dados.

    Args:
        columnas: nombres de columna de la tabla de entrada.
        filas: filas de entrada (las buenas; los ejemplos señalan filas
            de esta lista, empezando en 1 en la interfaz y en 0 aquí si
            vienen como ``fila``; también se acepta ``indice``).
        ejemplos: lista de ``{"fila": n, "valor": texto}`` con 1 a 3
            ejemplos del valor deseado en esas filas.

    Returns:
        Dict ``{accion, columnas, separador/valor, descripcion}`` con la
        primera transformación que cumple todos los ejemplos, o ``None``
        si ninguna la cumple. La constante es el último recurso y solo
        vale si todos los ejemplos piden el mismo valor.
    """
    if not ejemplos or not filas:
        return None
    normalizados: list[tuple[int, str]] = []
    for ejemplo in ejemplos:
        if not isinstance(ejemplo, dict):
            return None
        indice = ejemplo.get("fila", ejemplo.get("indice"))
        valor = ejemplo.get("valor")
        if isinstance(indice, bool) or not isinstance(indice, int):
            return None
        if indice < 0 or indice >= len(filas):
            return None
        if not isinstance(valor, str) or valor == "":
            return None
        normalizados.append((indice, valor))
    if len({indice for indice, _ in normalizados}) != len(normalizados):
        return None

    candidatas: list[dict] = []
    for columna in columnas:
        for accion in (
            "copiar",
            "mayusculas",
            "minusculas",
            "recortar",
            "sin_acentos",
            "primera_palabra",
            "ultima_palabra",
            "anno",
            "mes",
            "dia",
        ):
            candidatas.append({"accion": accion, "columnas": [columna]})
    for i, primera in enumerate(columnas):
        for segunda in columnas[i + 1 :]:
            for separador in _SEPARADORES:
                candidatas.append(
                    {
                        "accion": "concatenar",
                        "columnas": [primera, segunda],
                        "separador": separador,
                    }
                )
                candidatas.append(
                    {
                        "accion": "concatenar",
                        "columnas": [segunda, primera],
                        "separador": separador,
                    }
                )
    # Prefijo/sufijo: lo que sobra respecto a una columna en cada ejemplo.
    for columna in columnas:
        prefijos: set[str] = set()
        sufijos: set[str] = set()
        for indice, esperado in normalizados:
            texto = _texto(filas[indice].get(columna))
            if texto is None:
                prefijos.clear()
                sufijos.clear()
                break
            if esperado.endswith(texto) and len(esperado) > len(texto):
                prefijos.add(esperado[: -len(texto)])
            if esperado.startswith(texto) and len(esperado) > len(texto):
                sufijos.add(esperado[len(texto) :])
        for prefijo in prefijos:
            candidatas.append({"accion": "prefijo", "columnas": [columna], "valor": prefijo})
        for sufijo in sufijos:
            candidatas.append({"accion": "sufijo", "columnas": [columna], "valor": sufijo})

    for candidata in candidatas:
        if all(
            _texto(_aplicar_deduccion(candidata, filas[indice])) == esperado
            for indice, esperado in normalizados
        ):
            return {**candidata, "descripcion": _descripcion_deduccion(candidata)}
    valores = {valor for _, valor in normalizados}
    if len(valores) == 1 and len(normalizados) >= 2:
        constante = {"accion": "constante", "columnas": [], "valor": valores.pop()}
        return {**constante, "descripcion": _descripcion_deduccion(constante)}
    return None


def aplicar_deduccion(deduccion: dict, fila: dict) -> Valor:
    """Aplica una deducción a una fila (para el nodo y la vista previa).

    Args:
        deduccion: dict devuelto por ``deducir_desde_ejemplos``.
        fila: fila de entrada nombre→valor.

    Returns:
        Valor de la columna nueva en esa fila.
    """
    return _aplicar_deduccion(deduccion, fila)
