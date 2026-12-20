"""Paneles del Dashboard (F1): composición guardada del lienzo.

Un panel es la composición que la persona hace en la pestaña
Dashboard: qué piezas se ven, dónde y con qué tamaño, en una rejilla
de 12 columnas sin solapes (Panel guiado, propuesta A). Los puntos
fuertes de las otras propuestas entran como modos de vista del mismo
panel, no como pantallas aparte: ``historia`` (C, lectura en
capítulos para leer/exportar), ``mando`` (D, alertas y semáforos
primero con densidad alta para pantalla permanente) y ``taller``
(B, inspector de la pieza elegida siempre a la vista mientras se
edita). El modo cambia cómo se lee, nunca los datos.

La definición guardada es un valor compuesto por naturaleza (como los
parámetros de un nodo) y vive como JSON validado aquí, en el borde:
claves de más, tipos raros, solapes o piezas fuera de la rejilla se
corrigen de forma determinista o se rechazan en lenguaje llano, nunca
se guardan rotos. Las piezas pueden venir de un informe/tarjeta ya
enviado al dashboard (``informe_id``: la cifra la sigue calculando el
productor, aquí solo se guarda la composición) o ser piezas propias
del lienzo (texto, indicador, alerta o filtro con sus datos en el
contrato F0). Copiar un panel a otro proyecto no copia cifras de
informes ajenos: esas piezas quedan como texto que lo dice.
"""

import copy
import math
import re
import uuid
from typing import Any

from .dashboard_contrato import (
    TIPOS_PIEZA,
    pieza_aviso,
    producir_alerta,
    producir_filtro,
    producir_indicador,
    validar_lote,
    validar_pieza,
)

VERSION_PANEL = 1
COLUMNAS_REJILLA = 12
MAX_PIEZAS_PANEL = 60
MAX_PANELES_PROYECTO = 20
MAX_VERSIONES_PANEL = 30
MODOS_VISTA = ("panel", "historia", "mando", "taller")
ZOOMS = (0.5, 0.75, 1.0, 1.25, 1.5)


# Plantillas de panel: composición de partida en minutos, no datos.
# Cada una declara su modo y las piezas propias que trae; las piezas
# de informes se añaden desde el catálogo emergente.
# Piezas de ejemplo de las plantillas: estructura real del contrato
# con cifras de ejemplo declaradas, para sustituir por las propias.
def _grafico_ejemplo(titulo: str, posicion: dict[str, int]) -> dict[str, Any]:
    return {
        "tipo": "grafico",
        "titulo": titulo,
        "posicion": posicion,
        "datos": {
            "avisos": [],
            "supuestos": [],
            "resumen": None,
            "cuentas": None,
            "cifra": None,
            "tipo_grafico": "linea",
            "columna_x": "Periodo",
            "columna_y": "Valor",
            "columna_grupo": None,
            "extras": {},
            "tabla_exacta": None,
            "puntos": [
                {"x": "Ejemplo 1", "y": 10, "serie": None, "extras": {}},
                {"x": "Ejemplo 2", "y": 25, "serie": None, "extras": {}},
            ],
        },
    }


def _tabla_ejemplo(titulo: str, posicion: dict[str, int]) -> dict[str, Any]:
    return {
        "tipo": "tabla",
        "titulo": titulo,
        "posicion": posicion,
        "datos": {
            "avisos": [],
            "supuestos": [],
            "resumen": None,
            "cuentas": None,
            "cifra": None,
            "columnas": [
                {"nombre": "Concepto", "tipo": "texto"},
                {"nombre": "Valor", "tipo": "numero"},
            ],
            "filas": [{"Concepto": "Ejemplo", "Valor": 0}],
        },
    }


def _indicador_ejemplo(titulo: str, posicion: dict[str, int]) -> dict[str, Any]:
    return {
        "tipo": "indicador",
        "titulo": titulo,
        "posicion": posicion,
        "datos": {
            "valor": 0,
            "valor_anterior": 0,
            "formato": "numero",
            "etiqueta": "Ejemplo: edítala en «Modificar»",
        },
    }


PLANTILLAS_PANEL: dict[str, dict[str, Any]] = {
    "resumen": {
        "nombre": "Resumen para enseñar",
        "descripcion": "Cifras con comparación, tendencia y detalle en una pantalla.",
        "modo_vista": "panel",
        # Una pantalla en viewport típico: conclusión, tres cifras,
        # tendencia y detalle, sin scroll al nacer.
        "piezas": [
            {
                "tipo": "texto",
                "titulo": "Qué mirar primero",
                "posicion": {"x": 0, "y": 0, "ancho": 12, "alto": 2},
                "datos": {
                    "texto": "Escribe aquí la conclusión: qué ha pasado y qué "
                    "hay que mirar. Las cifras de abajo son de ejemplo."
                },
            },
            _indicador_ejemplo("Cifra importante 1", {"x": 0, "y": 2, "ancho": 4, "alto": 2}),
            _indicador_ejemplo("Cifra importante 2", {"x": 4, "y": 2, "ancho": 4, "alto": 2}),
            _indicador_ejemplo("Cifra importante 3", {"x": 8, "y": 2, "ancho": 4, "alto": 2}),
            _grafico_ejemplo("Tendencia", {"x": 0, "y": 4, "ancho": 8, "alto": 3}),
            _tabla_ejemplo("Detalle", {"x": 8, "y": 4, "ancho": 4, "alto": 3}),
        ],
    },
    "historia": {
        "nombre": "Historia para leer y compartir",
        "descripcion": "Capítulos qué pasó, por qué, qué mirar y el detalle.",
        "modo_vista": "historia",
        "piezas": [
            {
                "tipo": "texto",
                "titulo": "1 · Qué pasó",
                "posicion": {"x": 0, "y": 0, "ancho": 12, "alto": 2},
                "datos": {"texto": "La conclusión en una frase, antes que las cifras."},
            },
            {
                "tipo": "texto",
                "titulo": "2 · Por qué",
                "posicion": {"x": 0, "y": 2, "ancho": 12, "alto": 2},
                "datos": {"texto": "Qué tira del resultado y qué lo frena."},
            },
            {
                "tipo": "texto",
                "titulo": "3 · Qué mirar",
                "posicion": {"x": 0, "y": 4, "ancho": 12, "alto": 2},
                "datos": {"texto": "Lo que pide acción esta semana."},
            },
            {
                "tipo": "texto",
                "titulo": "4 · El detalle",
                "posicion": {"x": 0, "y": 6, "ancho": 12, "alto": 2},
                "datos": {"texto": "La tabla donde se comprueba que las cifras cuadran."},
            },
            _tabla_ejemplo("Detalle", {"x": 0, "y": 8, "ancho": 12, "alto": 3}),
        ],
    },
    "mando": {
        "nombre": "Centro de mando",
        "descripcion": "Alertas y semáforos primero, para pantalla permanente.",
        "modo_vista": "mando",
        "piezas": [
            {
                "tipo": "alerta",
                "titulo": "Estado general",
                "posicion": {"x": 0, "y": 0, "ancho": 12, "alto": 2},
                "datos": {
                    "nivel": "verde",
                    "mensaje": "Sin alertas: añade las tuyas desde el catálogo.",
                    "detalle": "El semáforo avisa con icono, palabra y color.",
                },
            },
            {
                "tipo": "alerta",
                "titulo": "Que me avise (ejemplo)",
                "posicion": {"x": 0, "y": 2, "ancho": 6, "alto": 2},
                "datos": {
                    "nivel": "ambar",
                    "mensaje": "Ejemplo ámbar: algo pide mirar pronto.",
                    "detalle": "Sustitúyela por tu aviso en «Modificar».",
                },
            },
            {
                "tipo": "alerta",
                "titulo": "Que me avise ya (ejemplo)",
                "posicion": {"x": 6, "y": 2, "ancho": 6, "alto": 2},
                "datos": {
                    "nivel": "rojo",
                    "mensaje": "Ejemplo rojo: algo pide acción ya.",
                    "detalle": "Sustitúyela por tu aviso en «Modificar».",
                },
            },
            _indicador_ejemplo("Cifra importante 1", {"x": 0, "y": 4, "ancho": 4, "alto": 2}),
            _indicador_ejemplo("Cifra importante 2", {"x": 4, "y": 4, "ancho": 4, "alto": 2}),
            _indicador_ejemplo("Cifra importante 3", {"x": 8, "y": 4, "ancho": 4, "alto": 2}),
        ],
    },
    "en_blanco": {
        "nombre": "En blanco",
        "descripcion": "Lienzo vacío, libertad total de composición.",
        "modo_vista": "panel",
        "piezas": [],
    },
}

_CLAVES_DEFINICION = {"version", "modo_vista", "zoom", "filtros", "piezas", "arranque"}
_CLAVES_PIEZA = {
    "id",
    "tipo",
    "titulo",
    "posicion",
    "bloqueada",
    "informe_id",
    "datos",
    "opciones",
}
_ID_SEGURO = re.compile(r"^[A-Za-z0-9_-]{1,80}$")


def _error(mensaje: str) -> ValueError:
    return ValueError(mensaje)


def _entero(valor: Any, campo: str, minimo: int, maximo: int) -> int:
    if isinstance(valor, bool) or not isinstance(valor, int):
        raise _error(f"La posición de la pieza necesita un número entero en «{campo}».")
    return max(minimo, min(maximo, valor))


def _posicion(valor: Any) -> dict[str, int]:
    if not isinstance(valor, dict) or set(valor) - {"x", "y", "ancho", "alto"}:
        raise _error("Cada pieza necesita su posición en la rejilla (x, y, ancho, alto).")
    ancho = _entero(valor.get("ancho", 6), "ancho", 2, COLUMNAS_REJILLA)
    return {
        "x": _entero(valor.get("x", 0), "x", 0, COLUMNAS_REJILLA - ancho),
        "y": _entero(valor.get("y", 0), "y", 0, 200),
        "ancho": ancho,
        "alto": _entero(valor.get("alto", 4), "alto", 2, 24),
    }


def _solapan(a: dict[str, int], b: dict[str, int]) -> bool:
    return (
        a["x"] < b["x"] + b["ancho"]
        and b["x"] < a["x"] + a["ancho"]
        and a["y"] < b["y"] + b["alto"]
        and b["y"] < a["y"] + a["alto"]
    )


def resolver_solapes(piezas: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Aparta piezas hacia abajo hasta que ninguna se solape.

    El imán suave de la rejilla es cosa del lienzo; aquí se garantiza
    el invariante guardado: sin solapes y sin piezas perdidas fuera
    de la pantalla, moviendo solo en vertical y en orden de lectura.

    Args:
        piezas: piezas ya validadas con su posición.

    Returns:
        Las mismas piezas con posiciones sin solape.
    """
    colocadas: list[dict[str, int]] = []
    # Las bloqueadas se colocan primero y no se mueven: la libre se aparta.
    # Dos bloqueadas solapadas no se resuelven moviendo una en silencio:
    # eso rompería el bloqueo; se rechaza en lenguaje llano.
    for pieza in sorted(
        piezas,
        key=lambda p: (not p.get("bloqueada"), p["posicion"]["y"], p["posicion"]["x"], p["id"]),
    ):
        posicion = pieza["posicion"]
        if pieza.get("bloqueada") and any(_solapan(posicion, otra) for otra in colocadas):
            raise _error(
                f"La pieza bloqueada «{pieza['titulo']}» se solapa con otra "
                "bloqueada: el servidor no mueve piezas bloqueadas. "
                "Desbloquea una y colócala en un hueco libre."
            )
        while any(_solapan(posicion, otra) for otra in colocadas):
            posicion = {**posicion, "y": posicion["y"] + 1}
        pieza["posicion"] = posicion
        colocadas.append(posicion)
    return piezas


_ROLES_RECETA = {
    "indicador_medida", "indicador_registros", "indicador_media",
    "indicador_maximo", "indicador_booleana", "indicador_distintos",
    "indicador_anio", "tendencia", "desglose", "segunda_dimension",
    "geo", "booleana_grafico", "barras_apiladas", "mapa_calor", "mapa_puntos",
    "dispersion", "detalle", "alertas", "contexto", "grafico_manual",
    "filtro_periodo", "filtro_categoria", "filtro_rango",
}
_CLAVES_RECETA = {
    "rol", "salida_id", "medida", "columna", "columna2", "subtipo",
    "agregacion", "formato", "comparacion", "titulo_manual",
}


def validar_receta(receta: Any) -> dict[str, Any]:
    """Receta de una pieza de la salida, validada en el borde (grupo 5).

    Medida, agregación, formato, comparación y título automático o
    manual viajan en la receta; un valor que el productor no sabe
    calcular se rechaza en llano en vez de guardarse roto.
    """
    if not isinstance(receta, dict):
        raise _error("La receta de una pieza de la salida no se entiende.")
    sobran = set(receta) - _CLAVES_RECETA
    if sobran:
        raise _error(
            "La receta de la pieza trae datos que no se entienden: "
            + ", ".join(sorted(sobran)) + ".")
    if receta.get("rol") not in _ROLES_RECETA:
        raise _error("La receta de la pieza no dice qué calcula.")
    limpia: dict[str, Any] = {"rol": receta["rol"]}
    for campo in ("salida_id", "medida", "columna", "columna2", "subtipo"):
        valor = receta.get(campo)
        if valor is None:
            continue
        if not isinstance(valor, str) or not valor.strip() or len(valor) > 200:
            raise _error(f"La receta de la pieza trae un «{campo}» que no se entiende.")
        limpia[campo] = valor
    if receta.get("agregacion") is not None:
        if receta["agregacion"] not in (
                "suma", "media", "porcentaje", "conteo", "maximo", "minimo"):
            raise _error(
                "La agregación de la pieza tiene que ser suma, media, "
                "conteo, mayor o menor.")
        limpia["agregacion"] = receta["agregacion"]
    if receta.get("formato") is not None:
        if receta["formato"] not in ("numero", "moneda", "porcentaje"):
            raise _error("El formato de la pieza tiene que ser número, moneda o porcentaje.")
        limpia["formato"] = receta["formato"]
    if receta.get("titulo_manual") is not None:
        if not isinstance(receta["titulo_manual"], bool):
            raise _error("«Título manual» tiene que ser sí o no.")
        limpia["titulo_manual"] = receta["titulo_manual"]
    comparacion = receta.get("comparacion")
    if comparacion is not None:
        if not isinstance(comparacion, dict) or set(comparacion) - {"modo", "objetivo"}:
            raise _error("La comparación de la pieza no se entiende.")
        modo = comparacion.get("modo")
        if modo not in ("periodo_anterior", "objetivo", "ninguna"):
            raise _error(
                "La comparación tiene que ser periodo anterior, objetivo o ninguna.")
        objetivo = comparacion.get("objetivo")
        if modo == "objetivo":
            if (isinstance(objetivo, bool)
                    or not isinstance(objetivo, (int, float))
                    or not math.isfinite(float(objetivo))):
                raise _error("Pon la cifra del objetivo para comparar contra él.")
            limpia["comparacion"] = {"modo": modo, "objetivo": float(objetivo)}
        else:
            limpia["comparacion"] = {"modo": modo}
    return limpia


def _conservar_seleccion_caducada(datos: dict[str, Any]) -> dict[str, Any]:
    """Selección de filtro fuera de las opciones: caducada, no rota.

    Un periodo (o categoría) guardado que ya no está entre las
    opciones es una elección caducada, no una pieza mal formada:
    se añade su opción marcada «(caducado)», se conserva la
    selección y la receta, y el aviso declara que se enseña todo.
    Degradarlo a aviso perdía el filtro y su receta al re-guardar.
    """
    if datos.get("tipo_filtro") not in ("periodo", "categoria"):
        return datos
    opciones = datos.get("opciones")
    if not isinstance(opciones, list) or not opciones:
        return datos
    valores = [
        opcion.get("valor") for opcion in opciones if isinstance(opcion, dict)
    ]
    seleccion = datos.get("seleccion")
    elegidos = seleccion if isinstance(seleccion, list) else [seleccion]
    faltan = [
        valor
        for valor in elegidos
        if valor is not None and valor not in valores
    ]
    if not faltan:
        return datos
    from .dashboard_arranque import etiqueta_periodo_caducado

    datos = copy.deepcopy(datos)
    for valor in faltan:
        etiqueta = (
            etiqueta_periodo_caducado(valor)
            if datos["tipo_filtro"] == "periodo"
            else f"{valor} (caducado)"
        )
        datos["opciones"].append({"valor": valor, "etiqueta": etiqueta})
    aviso = (
        "La selección guardada («"
        + "», «".join(str(valor) for valor in faltan)
        + "») ya no existe entre las opciones: se enseña todo, "
        "sin comparación. Elige otra opción para volver a filtrar."
    )
    avisos = [a for a in (datos.get("avisos") or []) if "ya no existe" not in str(a)]
    datos["avisos"] = [*avisos, aviso]
    return datos


def _pieza(valor: Any, indice: int, ids_conocidos: set[str] | None = None) -> dict[str, Any]:
    if not isinstance(valor, dict):
        raise _error("Cada pieza del panel tiene que ser una tarjeta con título y posición.")
    sobran = set(valor) - _CLAVES_PIEZA
    if sobran:
        raise _error(f"La pieza trae datos que el panel no entiende: {', '.join(sorted(sobran))}.")
    tipo = valor.get("tipo")
    if tipo not in TIPOS_PIEZA:
        # Tipo inventado por API: aviso en su hueco, no panel
        # entero rechazado (QA entera F2, «Además»). El catálogo
        # sigue cerrado: no se pinta como si existiera.
        titulo_aviso = valor.get("titulo")
        if not isinstance(titulo_aviso, str) or not titulo_aviso.strip():
            titulo_aviso = "Pieza no reconocida"
        id_aviso = valor.get("id")
        if not isinstance(id_aviso, str) or not _ID_SEGURO.match(id_aviso):
            id_aviso = f"pieza-{indice + 1}"
        try:
            posicion_aviso = _posicion(valor.get("posicion"))
        except Exception:
            posicion_aviso = {"x": 0, "y": 0, "ancho": 4, "alto": 2}
        aviso = pieza_aviso(
            id_aviso,
            titulo_aviso.strip()[:200],
            f"El tipo de pieza «{tipo}» no existe en el catálogo "
            "cerrado (indicador, gráfico, tabla, texto, alerta o "
            "filtro): esta pieza no se pinta como si funcionara. "
            "Quítala o cámbiala por una del catálogo; el resto del "
            "panel sigue igual.",
            motivo="tipo_no_reconocido",
            nivel="rojo",
            posicion=posicion_aviso,
        )
        return {
            "id": aviso["id"],
            "tipo": aviso["tipo"],
            "titulo": aviso["titulo"],
            "posicion": aviso["posicion"],
            "bloqueada": False,
            "informe_id": None,
            "datos": aviso["datos"],
            "opciones": {},
        }
    titulo = valor.get("titulo")
    if not isinstance(titulo, str) or not titulo.strip() or len(titulo) > 200:
        raise _error("Cada pieza necesita un título de hasta 200 caracteres.")
    id_pieza = valor.get("id") or f"pieza-{indice + 1}"
    if not isinstance(id_pieza, str) or not _ID_SEGURO.match(id_pieza):
        raise _error("El identificador de una pieza no es válido.")
    informe_id = valor.get("informe_id")
    # La referencia al informe se guarda tal cual: es el id de su
    # tarjeta y sanearlo rompería el enlace. Solo se exige que sea
    # texto razonable, sin caracteres de control; el id de la pieza
    # sí va saneado porque se usa en la rejilla y en atributos.
    if informe_id is not None and (
        not isinstance(informe_id, str)
        or not informe_id
        or len(informe_id) > 200
        or any(ord(caracter) < 32 for caracter in informe_id)
    ):
        raise _error("La pieza apunta a un informe que no se reconoce.")
    if informe_id is not None and tipo == "filtro":
        raise _error("Un filtro no puede enlazar un resultado.")
    if informe_id is not None and valor.get("datos"):
        raise _error("Una pieza de resultado no guarda datos propios: los trae su resultado.")
    # Pieza del arranque (F2): guarda solo su receta en
    # opciones.arranque; la cifra se recalcula al cargar desde la
    # salida final y nunca se guarda pintada. Los datos que mande el
    # lienzo (la foto que estaba viendo) se descartan aquí.
    receta_arranque = (
        (valor.get("opciones") or {}).get("arranque")
        if isinstance(valor.get("opciones"), dict)
        else None
    )
    # El filtro de periodo sí guarda sus opciones y selección: no es
    # una cifra, es la elección de la persona.
    es_arranque = (
        isinstance(receta_arranque, dict) and bool(receta_arranque.get("rol")) and tipo != "filtro"
    )
    bloqueada = valor.get("bloqueada", False)
    if not isinstance(bloqueada, bool):
        raise _error("«Bloqueada» tiene que ser sí o no.")
    datos = valor.get("datos") or {}
    opciones = valor.get("opciones") or {}
    if not isinstance(datos, dict) or not isinstance(opciones, dict):
        raise _error("Los datos de una pieza tienen que venir como objeto.")
    pieza = {
        "id": id_pieza,
        "tipo": tipo,
        "titulo": titulo.strip(),
        "posicion": _posicion(valor.get("posicion")),
        "bloqueada": bloqueada,
        "informe_id": informe_id,
        "datos": copy.deepcopy(datos),
        "opciones": copy.deepcopy(opciones),
    }
    if isinstance(receta_arranque, dict) and receta_arranque.get("rol"):
        pieza["opciones"]["arranque"] = validar_receta(receta_arranque)
    if informe_id is None and es_arranque:
        pieza["datos"] = {}
    elif informe_id is None:
        # «El resto» reaplicado desde un aviso (F6 G4): excluir las
        # nombradas es estado de interacción del filtro de categoría,
        # no un dato del contrato F0. Se aparta antes de validar y
        # se devuelve después solo si es sí; dejarlo dentro degradaba
        # el filtro a aviso mal formada, perdía su receta y el panel
        # prometía un recorte que los datos no tenían (QA G4 P3).
        excluir_filtro = None
        if tipo == "filtro" and "excluir" in datos:
            excluir_filtro = datos["excluir"]
            if not isinstance(excluir_filtro, bool):
                raise _error(
                    "«El resto» del filtro tiene que ser sí o no.")
            datos = {clave: valor for clave, valor in datos.items()
                     if clave != "excluir"}
        # Pieza propia del lienzo: el catálogo manda datos simples y
        # los productores F0 los completan al contrato exacto; si ni
        # así encaja, entra como aviso en su hueco, nunca rota.
        datos = _completar_datos(
            tipo, id_pieza, pieza["titulo"], datos, pieza["posicion"], opciones
        )
        if tipo == "filtro":
            datos = _conservar_seleccion_caducada(datos)
        contrato = {
            "version": 1,
            "id": id_pieza,
            "tipo": tipo,
            "titulo": pieza["titulo"],
            "posicion": pieza["posicion"],
            "datos": datos,
            "opciones": opciones,
        }
        if tipo == "filtro" and ids_conocidos is not None:
            # El filtro declara a qué piezas del panel afecta: se
            # valida contra los ids del panel, no contra un lote de
            # una sola pieza (eso lo degradaba a aviso perdiendo tipo,
            # opciones y selección). Si promete recalcular piezas que
            # no están, aviso en su hueco, como manda el contrato.
            try:
                validada = validar_pieza(contrato)
            except Exception:
                validada = validar_lote([contrato])[0]
            else:
                faltan = [
                    afectada
                    for afectada in validada["datos"]["afectadas"]
                    if afectada not in ids_conocidos
                ]
                if faltan:
                    validada = pieza_aviso(
                        validada["id"],
                        validada["titulo"],
                        "Este filtro dice recalcular piezas que no están en el "
                        f"dashboard ({', '.join(faltan)}), así que no se enseña "
                        "como si funcionara. Revisa a qué piezas afecta; el "
                        "resto sigue igual.",
                        motivo="afectada_inexistente",
                        nivel="rojo",
                        posicion=validada["posicion"],
                        opciones=validada["opciones"],
                    )
        else:
            validada = validar_lote([contrato])[0]
        pieza["tipo"] = validada["tipo"]
        pieza["datos"] = validada["datos"]
        pieza["opciones"] = validada["opciones"]
        if excluir_filtro and pieza["tipo"] == "filtro":
            pieza["datos"] = {**pieza["datos"], "excluir": True}
    return pieza


def _completar_datos(
    tipo: str,
    id_pieza: str,
    titulo: str,
    datos: dict[str, Any],
    posicion: dict[str, int],
    opciones: dict[str, Any],
) -> dict[str, Any]:
    """Completa datos simples del catálogo al contrato F0 exacto."""
    if "avisos" in datos and not (
            tipo == "filtro"
            and datos.get("tipo_filtro") == "rango"
            and not isinstance(datos.get("limites"), dict)):
        return datos
    try:
        if tipo == "texto":
            return {
                "avisos": [],
                "supuestos": [],
                "resumen": None,
                "cuentas": None,
                "cifra": None,
                "texto": str(datos.get("texto") or ""),
                "aviso": False,
                "motivo": None,
                "nivel": None,
            }
        if tipo == "alerta":
            return producir_alerta(
                id_pieza,
                titulo,
                str(datos.get("nivel") or "ambar"),
                str(datos.get("mensaje") or ""),
                detalle=datos.get("detalle"),
                valor=datos.get("valor"),
                umbral=datos.get("umbral"),
                posicion=posicion,
                opciones=opciones,
            )["datos"]
        if tipo == "indicador":
            return producir_indicador(
                id_pieza,
                titulo,
                datos.get("valor", 0),
                valor_anterior=datos.get("valor_anterior", 0),
                formato=str(datos.get("formato") or "numero"),
                # La moneda solo vale con formato moneda: si el
                # diálogo la manda de más, se ignora en vez de
                # destruir el indicador convirtiéndolo en aviso.
                moneda=(
                    datos.get("moneda")
                    if str(datos.get("formato") or "numero") == "moneda"
                    else None
                ),
                decimales=datos.get("decimales"),
                etiqueta=datos.get("etiqueta"),
                posicion=posicion,
                opciones=opciones,
            )["datos"]
        if tipo == "filtro":
            # Filtro de rango recién creado al reaplicar el recorte
            # de un aviso (F6 G4): nace con su selección y sin
            # límites conocidos; se completan desde la selección
            # para que recorte de verdad en vez de degradarse a
            # aviso mal formada sin recortar nada (QA G4 P3 vecino).
            limites = datos.get("limites")
            if not isinstance(limites, dict):
                limites = {}
            seleccion = datos.get("seleccion")
            desde = (seleccion.get("desde")
                     if isinstance(seleccion, dict) else None)
            hasta = (seleccion.get("hasta")
                     if isinstance(seleccion, dict) else None)
            minimo = datos.get("minimo", limites.get("minimo", desde))
            maximo = datos.get("maximo", limites.get("maximo", hasta))
            if minimo is None:
                minimo = maximo
            if maximo is None:
                maximo = minimo
            return producir_filtro(
                id_pieza,
                titulo,
                str(datos.get("tipo_filtro") or "periodo"),
                datos.get("opciones") or [],
                seleccion=seleccion,
                minimo=minimo,
                maximo=maximo,
                paso=datos.get("paso", limites.get("paso")),
                afectadas=datos.get("afectadas") or [],
                posicion=posicion,
                opciones=opciones,
            )["datos"]
    except (ValueError, TypeError):
        return datos
    return datos


def validar_definicion(valor: Any) -> dict[str, Any]:
    """Valida y normaliza la definición guardada de un panel.

    Args:
        valor: definición tal cual llega de la interfaz o de la BD.

    Returns:
        Definición normalizada {version, modo_vista, zoom, filtros,
        piezas} sin solapes y dentro de la rejilla de 12 columnas.

    Raises:
        ValueError: en lenguaje llano si algo no encaja.
    """
    if valor is None:
        valor = {}
    if not isinstance(valor, dict):
        raise _error("El panel tiene que guardarse como una composición con sus piezas.")
    sobran = set(valor) - _CLAVES_DEFINICION
    if sobran:
        raise _error(f"El panel trae datos que no se entienden: {', '.join(sorted(sobran))}.")
    if (
        type(valor.get("version", VERSION_PANEL)) is not int
        or valor.get("version", VERSION_PANEL) != VERSION_PANEL
    ):
        raise _error("Este panel viene de una versión que esta copia no sabe pintar.")
    modo = valor.get("modo_vista", "panel")
    if modo not in MODOS_VISTA:
        raise _error("El modo de vista tiene que ser panel, historia, mando o taller.")
    zoom = valor.get("zoom", 1.0)
    if isinstance(zoom, bool) or not isinstance(zoom, (int, float)) or float(zoom) not in ZOOMS:
        raise _error("El zoom del lienzo tiene que ser 50, 75, 100, 125 o 150 por ciento.")
    filtros = valor.get("filtros") or []
    if not isinstance(filtros, list) or len(filtros) > 12:
        raise _error("La barra de filtros admite hasta 12 filtros arriba.")
    piezas_crudas = valor.get("piezas") or []
    if not isinstance(piezas_crudas, list):
        raise _error("Las piezas del panel tienen que venir en una lista.")
    if len(piezas_crudas) > MAX_PIEZAS_PANEL:
        raise _error(
            f"Un panel resumen admite hasta {MAX_PIEZAS_PANEL} piezas en una pantalla; "
            "quita una o parte el panel en otro panel nuevo. "
            "El detalle vive fuera, en su tabla. El porqué está "
            "en «Qué promete ETLMaster», en Ajustes y ayuda."
        )
    ids_crudos = {
        pieza["id"] if isinstance(pieza.get("id"), str) and pieza["id"] else f"pieza-{indice + 1}"
        for indice, pieza in enumerate(piezas_crudas)
        if isinstance(pieza, dict)
    }
    piezas = [_pieza(pieza, indice, ids_crudos) for indice, pieza in enumerate(piezas_crudas)]
    ids = [pieza["id"] for pieza in piezas]
    if len(set(ids)) != len(ids):
        raise _error("Dos piezas del panel comparten identificador; duplica la pieza en su lugar.")
    # Los filtros de arriba son piezas filtro del contrato F0; sus
    # afectadas se contrastan con las piezas del panel.
    filtros_validados = []
    for indice, filtro in enumerate(filtros):
        crudo = filtro if isinstance(filtro, dict) else {}
        # Un filtro ya degradado a aviso (afectada inexistente) se
        # conserva como aviso al re-guardar: forzarlo otra vez a
        # filtro lo degradaría a «mal formada» perdiendo el motivo.
        tipo_filtro = "texto" if (crudo.get("datos") or {}).get("aviso") else "filtro"
        pieza_filtro = _pieza(
            {**crudo, "tipo": tipo_filtro},
            indice,
            set(ids),
        )
        filtros_validados.append(pieza_filtro)
    ids_filtro = [filtro["id"] for filtro in filtros_validados]
    if len(set(ids_filtro)) != len(ids_filtro) or set(ids_filtro) & set(ids):
        raise _error("Dos filtros comparten identificador en el panel.")
    definicion = {
        "version": VERSION_PANEL,
        "modo_vista": modo,
        "zoom": float(zoom),
        "filtros": filtros_validados,
        "piezas": resolver_solapes(piezas),
    }
    arranque = valor.get("arranque")
    if arranque is not None:
        definicion["arranque"] = _arranque(arranque)
    return definicion


def _arranque(valor: Any) -> dict[str, Any]:
    """Estado del arranque guardado con el panel (F2).

    Solo memoria de la persona: de qué salida nació, si ya hizo la
    primera visita guiada y qué propuestas quitó. Ninguna cifra.
    """
    if not isinstance(valor, dict) or set(valor) - {
        "salida_id",
        "primera_visita_hecha",
        "descartadas",
        "interaccion",
    }:
        raise _error("El estado del arranque del panel no se entiende.")
    salida_id = valor.get("salida_id")
    if salida_id is not None and (
        not isinstance(salida_id, str)
        or not salida_id
        or len(salida_id) > 200
        or any(ord(c) < 32 for c in salida_id)
    ):
        raise _error("El arranque apunta a una salida que no se reconoce.")
    hecha = valor.get("primera_visita_hecha", False)
    if not isinstance(hecha, bool):
        raise _error("«Primera visita hecha» tiene que ser sí o no.")
    descartadas = valor.get("descartadas") or []
    if (
        not isinstance(descartadas, list)
        or len(descartadas) > 50
        or any(not isinstance(clave, str) or not clave or len(clave) > 120 for clave in descartadas)
    ):
        raise _error("Las propuestas quitadas del arranque no se entienden.")
    resultado = {
        "salida_id": salida_id,
        "primera_visita_hecha": hecha,
        "descartadas": list(dict.fromkeys(descartadas)),
    }
    interaccion = _interaccion(valor.get("interaccion"))
    if interaccion is not None:
        resultado["interaccion"] = interaccion
    return resultado


def _texto_interaccion(valor: Any, campo: str, maximo: int = 200) -> str:
    if (
        not isinstance(valor, str)
        or not valor
        or len(valor) > maximo
        or any(ord(c) < 32 for c in valor)
    ):
        raise _error(f"La interacción del panel no se entiende: {campo}.")
    return valor


def _interaccion(valor: Any) -> dict[str, Any] | None:
    """Estado de interacción F3 guardado con el panel.

    Cruce (pulsar una barra/tramo/punto filtra el resto) y modo de
    comparación (periodo, objetivo u otra categoría). Solo estado de
    la persona: ninguna cifra pintada se guarda.
    """
    if valor is None:
        return None
    if not isinstance(valor, dict) or set(valor) - {
            "cruce", "comparacion", "periodo_exacto", "aviso_recorte",
            "salida_limite", "salida_limite_origen"}:
        raise _error("La interacción del panel no se entiende.")
    resultado: dict[str, Any] = {}
    salida_limite = valor.get("salida_limite")
    if salida_limite is not None:
        # Salida D4 al superar el límite de filas (F8 G3): elección
        # de la persona, deshacible cambiando a otra o quitándola;
        # ninguna cifra se guarda, solo qué salida eligió.
        if salida_limite not in ("agregar", "muestra", "seguir"):
            raise _error(
                "La salida al superar el límite tiene que ser "
                "agregar antes de pintar, muestra declarada o "
                "seguir asumiendo la espera.")
        resultado["salida_limite"] = salida_limite
        origen = valor.get("salida_limite_origen")
        if origen is not None:
            # De dónde nació la elección (corrección 4 G3 p.15): la
            # de la banda de límite caduca al volver dentro; la del
            # aviso de espera larga G2 sigue dentro con deshacer.
            if origen not in ("limite", "espera"):
                raise _error(
                    "El origen de la salida al superar el límite "
                    "tiene que ser el aviso de límite o el de espera.")
            resultado["salida_limite_origen"] = origen
    cruce = valor.get("cruce")
    if cruce is not None:
        if not isinstance(cruce, dict) or set(cruce) - {
            "columna", "valor", "valores", "etiqueta", "pieza_id",
            "excluir",
        }:
            raise _error("El filtro al pulsar no se entiende.")
        # «Otros» del top 10 (QA Grupo 2 F3 punto 6): filtra el
        # resto agrupado excluyendo las nombradas; guardar las
        # restantes sería una lista sin cota en la definición.
        if "excluir" in cruce and not isinstance(cruce["excluir"], bool):
            raise _error("El filtro al pulsar no se entiende.")
        valor_cruce = cruce.get("valor")
        if isinstance(valor_cruce, bool) or not isinstance(
            valor_cruce, str | int | float
        ):
            raise _error("El filtro al pulsar no se entiende.")
        valores_cruce = cruce.get("valores") or [valor_cruce]
        if (
            not isinstance(valores_cruce, list)
            or not valores_cruce
            or len(valores_cruce) > 200
            or any(
                isinstance(v, bool) or not isinstance(v, str | int | float)
                for v in valores_cruce
            )
        ):
            raise _error("El filtro al pulsar no se entiende.")
        resultado["cruce"] = {
            "columna": _texto_interaccion(cruce.get("columna"), "columna"),
            "valor": valor_cruce,
            "valores": valores_cruce,
            # Etiqueta numérica (dispersión, unidades = 3) se
            # declara como texto, no se rechaza (QA Grupo 2 F3
            # punto 4): el lienzo ya la manda texto, y una
            # definición guardada con número no envenena.
            "etiqueta": (
                _texto_interaccion(str(cruce["etiqueta"]), "etiqueta")
                if isinstance(cruce.get("etiqueta"), int | float)
                and not isinstance(cruce.get("etiqueta"), bool)
                else _texto_interaccion(cruce.get("etiqueta"), "etiqueta")
                if cruce.get("etiqueta") is not None else str(valor_cruce)
            ),
            "pieza_id": (
                _texto_interaccion(cruce.get("pieza_id"), "pieza")
                if cruce.get("pieza_id") is not None else None
            ),
            **({"excluir": True} if cruce.get("excluir") else {}),
        }
    periodo_exacto = valor.get("periodo_exacto")
    if periodo_exacto is not None:
        # Periodo concreto reaplicado desde un aviso (F6 G4): rango
        # de fechas declarado [desde, hasta) sobre la columna
        # temporal, para que la cifra vista cuadre con la tarjeta
        # aunque el filtro de periodo del panel mire por semanas.
        if not isinstance(periodo_exacto, dict) or set(
                periodo_exacto) - {"columna", "desde", "hasta",
                                   "etiqueta"}:
            raise _error("El periodo concreto del panel no se entiende.")
        desde = _texto_interaccion(periodo_exacto.get("desde"), "desde")
        hasta = _texto_interaccion(periodo_exacto.get("hasta"), "hasta")
        patron = r"\d{4}-\d{2}-\d{2}"
        if not re.fullmatch(patron, desde) or not re.fullmatch(
                patron, hasta) or desde >= hasta:
            raise _error(
                "El periodo concreto tiene que ir de una fecha a "
                "otra posterior, como 2026-12-13 a 2026-12-14.")
        resultado["periodo_exacto"] = {
            "columna": _texto_interaccion(
                periodo_exacto.get("columna"), "columna"),
            "desde": desde, "hasta": hasta,
            "etiqueta": _texto_interaccion(
                periodo_exacto.get("etiqueta"), "etiqueta")
            if periodo_exacto.get("etiqueta") is not None else desde,
        }
    aviso_recorte = valor.get("aviso_recorte")
    if aviso_recorte is not None:
        # Recorte personal de un aviso reaplicado (F6 G4 P17): la
        # definición solo lleva la referencia al episodio; el valor
        # personal nunca viaja ni se guarda, lo resuelve el
        # servidor contra la regla guardada al recalcular.
        if not isinstance(aviso_recorte, dict) or set(
                aviso_recorte) - {"episodio_id"}:
            raise _error("El recorte del aviso no se entiende.")
        resultado["aviso_recorte"] = {
            "episodio_id": _texto_interaccion(
                aviso_recorte.get("episodio_id"), "aviso"),
        }
    comparacion = valor.get("comparacion")
    if comparacion is not None:
        if not isinstance(comparacion, dict) or set(comparacion) - {
            "modo", "objetivo", "columna", "valor", "elegida",
        }:
            raise _error("La comparación del panel no se entiende.")
        modo = comparacion.get("modo")
        if modo == "objetivo":
            objetivo = comparacion.get("objetivo")
            if objetivo is None:
                # Modo elegido sin cifra todavía: no es comparación
                # puesta y no envenena el guardado (QA entera T4).
                pass
            elif isinstance(objetivo, bool) or not isinstance(objetivo, int | float):
                raise _error("El objetivo de comparación tiene que ser una cifra.")
            else:
                resultado["comparacion"] = {"modo": "objetivo", "objetivo": objetivo}
        elif modo == "categoria":
            valor_comp = comparacion.get("valor")
            # Elegida opcional (G4 F3): el lado de la cifra cuando
            # se elige en la ventana (Sevilla frente a Cádiz);
            # ausente, resto o elegidas del filtro como siempre.
            # Es configuración de la persona, ninguna cifra.
            elegida_comp = comparacion.get("elegida")
            if valor_comp is None or not comparacion.get("columna"):
                pass
            elif isinstance(valor_comp, bool) or not isinstance(
                valor_comp, str | int | float
            ) or (
                elegida_comp is not None
                and (isinstance(elegida_comp, bool) or not isinstance(
                    elegida_comp, str | int | float))
            ):
                raise _error("La categoría de comparación no se entiende.")
            else:
                resultado["comparacion"] = {
                    "modo": "categoria",
                    "columna": _texto_interaccion(
                        comparacion.get("columna"), "columna"),
                    "valor": valor_comp,
                    **({"elegida": elegida_comp}
                       if elegida_comp is not None else {}),
                }
        elif modo != "periodo":
            raise _error("La comparación del panel no se entiende.")
    return resultado or None


def definicion_desde_plantilla(clave: str) -> dict[str, Any]:
    """Composición de partida de una plantilla de panel.

    Args:
        clave: clave de ``PLANTILLAS_PANEL``.

    Returns:
        Definición validada lista para guardar.

    Raises:
        ValueError: si la plantilla no existe.
    """
    plantilla = PLANTILLAS_PANEL.get(clave)
    if plantilla is None:
        raise _error(
            "Esa plantilla de panel no existe; elige resumen, historia, mando o en blanco."
        )
    piezas = []
    for indice, pieza in enumerate(plantilla["piezas"]):
        piezas.append({**copy.deepcopy(pieza), "id": f"plantilla-{clave}-{indice + 1}"})
    return validar_definicion(
        {"version": VERSION_PANEL, "modo_vista": plantilla["modo_vista"], "piezas": piezas}
    )


def definicion_por_defecto(informes: list[dict[str, Any]]) -> dict[str, Any]:
    """Primer panel sin guardar: lo enviado, en pirámide de lectura.

    Densidad baja inicial: la primera pieza ancha y el resto a media
    pantalla, para que el primer vistazo se lea como un informe
    terminado y no como una herramienta de diseño.

    Args:
        informes: tarjetas ya enviadas al dashboard (id y nombre).

    Returns:
        Definición validada, todavía sin persistir.
    """
    piezas = []
    ids_usados: set[str] = set()
    y = 0
    for indice, informe in enumerate(informes[:MAX_PIEZAS_PANEL]):
        ancho = 12 if indice == 0 else 6
        x = 0 if indice == 0 or indice % 2 == 1 else 6
        if indice > 0 and indice % 2 == 1:
            y += 4
        if indice == 1:
            y = 4
        # Id de pieza saneado y único: dos informes cuyos ids solo se
        # diferencien en caracteres raros no pueden compartir pieza.
        base_id = "informe-" + re.sub(r"[^A-Za-z0-9_-]", "-", str(informe["id"]))[:70]
        id_pieza = base_id
        sufijo = 2
        while id_pieza in ids_usados:
            id_pieza = f"{base_id[:76]}-{sufijo}"
            sufijo += 1
        ids_usados.add(id_pieza)
        piezas.append(
            {
                "id": id_pieza,
                "tipo": "tabla",
                "titulo": str(informe.get("nombre") or "Resultado enviado"),
                "posicion": {"x": x, "y": y, "ancho": ancho, "alto": 4},
                "informe_id": str(informe["id"]),
            }
        )
    return validar_definicion({"version": VERSION_PANEL, "modo_vista": "panel", "piezas": piezas})


def duplicar_pieza(definicion: dict[str, Any], pieza_id: str) -> dict[str, Any]:
    """Duplica una pieza debajo de la original, con id nuevo.

    Args:
        definicion: definición validada del panel.
        pieza_id: pieza a duplicar.

    Returns:
        Definición nueva validada, sin solapes.

    Raises:
        ValueError: si la pieza no está o el panel está lleno.
    """
    nueva = copy.deepcopy(definicion)
    original = next((p for p in nueva["piezas"] if p["id"] == pieza_id), None)
    if original is None:
        raise _error("Esa pieza ya no está en el panel.")
    if len(nueva["piezas"]) >= MAX_PIEZAS_PANEL:
        raise _error(
            f"El panel ya tiene {MAX_PIEZAS_PANEL} piezas, el máximo "
            "de una pantalla: quita una o parte el panel en otro "
            "panel nuevo antes de duplicar. El porqué está en "
            "«Qué promete ETLMaster», en Ajustes y ayuda.")
    copia = copy.deepcopy(original)
    copia["id"] = f"{original['id'][:64]}-copia-{uuid.uuid4().hex[:8]}"[:80]
    copia["titulo"] = f"{original['titulo']} (copia)"[:200]
    copia["bloqueada"] = False
    # La copia nace en el primer hueco libre (debajo de la original si
    # cabe, si no donde quepa) sin empujar a las demás: duplicar no
    # puede descolocar el mapa que la persona ya compuso.
    copia["posicion"] = _hueco_libre(nueva["piezas"], original["posicion"])
    nueva["piezas"].append(copia)
    return validar_definicion(nueva)


def _hueco_libre(piezas: list[dict[str, Any]], preferida: dict[str, int]) -> dict[str, int]:
    ancho, alto = preferida["ancho"], preferida["alto"]
    candidatas = [
        {**preferida, "y": preferida["y"] + alto},
        {**preferida, "x": min(preferida["x"] + ancho, COLUMNAS_REJILLA - ancho)},
    ]
    fondo = max((p["posicion"]["y"] + p["posicion"]["alto"] for p in piezas), default=0)
    for y in range(fondo + alto + 1):
        for x in range(COLUMNAS_REJILLA - ancho + 1):
            candidatas.append({"x": x, "y": y, "ancho": ancho, "alto": alto})
    for candidata in candidatas:
        if not any(_solapan(candidata, p["posicion"]) for p in piezas):
            return candidata
    return {"x": 0, "y": fondo, "ancho": ancho, "alto": alto}


def compactar_definicion(definicion: dict[str, Any]) -> dict[str, Any]:
    """Sube las piezas libres hasta cerrar los huecos verticales.

    Al quitar una pieza, lo que la duplicación o el borrado empujó
    hacia abajo vuelve a su sitio en vez de dejar un vacío en mitad
    del mapa. Las bloqueadas no se mueven y actúan de suelo.
    """
    nueva = copy.deepcopy(definicion)
    colocadas: list[dict[str, int]] = []
    for pieza in sorted(
        nueva["piezas"],
        key=lambda p: (not p.get("bloqueada"), p["posicion"]["y"], p["posicion"]["x"], p["id"]),
    ):
        posicion = dict(pieza["posicion"])
        if not pieza.get("bloqueada"):
            while posicion["y"] > 0 and not any(
                _solapan({**posicion, "y": posicion["y"] - 1}, otra) for otra in colocadas
            ):
                posicion["y"] -= 1
        pieza["posicion"] = posicion
        colocadas.append(posicion)
    return validar_definicion(nueva)


_TITULOS_GENERICOS = {
    "indicador": "Cifra importante",
    "grafico": "Cómo va en el tiempo",
    "tabla": "Detalle",
    "texto": "Conclusión",
    "alerta": "Que me avise",
    "filtro": "Filtro",
}


def definicion_para_otro_proyecto(definicion: dict[str, Any]) -> dict[str, Any]:
    """Copia de la composición para otro proyecto, sin contenido ajeno.

    Solo viaja la composición (posiciones, tamaños, modo, zoom y el
    esqueleto de los filtros): ningún título, cifra, conclusión,
    opción ni selección del origen. Los títulos se sustituyen por
    genéricos por tipo —un título puede llevar la cifra o el cliente
    dentro— y los filtros quedan sin opciones ni selección, para
    rellenarlos con los datos del destino.

    Args:
        definicion: definición validada del panel origen.

    Returns:
        Definición validada lista para guardar en el destino.
    """
    nueva = copy.deepcopy(definicion)
    # Ni la salida de origen ni la memoria del arranque viajan.
    nueva.pop("arranque", None)
    for indice, pieza in enumerate(nueva["piezas"]):
        # Ni el id viaja: un id podría llevar un dato dentro.
        pieza["id"] = f"pieza-{indice + 1}"
        tipo_original = pieza["tipo"]
        pieza["titulo"] = f"{_TITULOS_GENERICOS.get(tipo_original, 'Pieza')} {indice + 1}"
        pieza["tipo"] = "texto"
        pieza["datos"] = {
            "texto": "Pieza copiada de otro proyecto sin su contenido: "
            "enlázala aquí con «Añadir una pieza» o escribe su "
            "contenido para este proyecto."
        }
        pieza["opciones"] = {}
        pieza["informe_id"] = None
        pieza["bloqueada"] = False
    filtros = []
    for indice, filtro in enumerate(nueva.get("filtros") or []):
        datos = filtro.get("datos") or {}
        tipo_filtro = datos.get("tipo_filtro")
        if tipo_filtro not in ("periodo", "categoria", "rango"):
            tipo_filtro = "periodo"
        # Esqueleto sin datos del origen: se conserva el tipo de
        # filtro, pero opciones, límites y selección nacen genéricos
        # o vacíos para rellenarlos con los datos del destino.
        if tipo_filtro == "periodo":
            datos_nuevos: dict[str, Any] = {
                "tipo_filtro": "periodo",
                "opciones": [
                    {"valor": "30d", "etiqueta": "Últimos 30 días"},
                    {"valor": "mes", "etiqueta": "Este mes"},
                    {"valor": "trimestre", "etiqueta": "Este trimestre"},
                ],
                "seleccion": None,
                "afectadas": [],
            }
        elif tipo_filtro == "rango":
            datos_nuevos = {
                "tipo_filtro": "rango",
                "opciones": [],
                "seleccion": None,
                "minimo": 0,
                "maximo": 100,
                "paso": None,
                "afectadas": [],
            }
        else:
            datos_nuevos = {
                "tipo_filtro": "categoria",
                "opciones": [{"valor": "sin-opciones", "etiqueta": "Sin opciones todavía"}],
                "seleccion": None,
                "afectadas": [],
            }
        filtros.append(
            {
                "id": f"filtro-{indice + 1}",
                "tipo": "filtro",
                "titulo": f"Filtro {indice + 1}",
                "posicion": filtro["posicion"],
                "bloqueada": False,
                "informe_id": None,
                "datos": datos_nuevos,
                "opciones": {},
            }
        )
    nueva["filtros"] = filtros
    return validar_definicion(nueva)
