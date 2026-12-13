"""Banco de construcción de resultados paso a paso.

Grafo de análisis propio, separado del grafo ETL: piezas pequeñas en
llano con puertos tipados (tabla, cifra, gráfico, texto), inspección
intermedia y código R visible por pieza. Nada mágico: cada pieza hace
una cosa, dice cuántas filas entraron, cuántas se usaron y cuántas
quedaron fuera y por qué, y ningún agregado parcial se presenta como
total.

R es el lenguaje del banco (0.10.56, punto 15 del testeo 3): no hay
plantillas de script de R sueltas; cada pieza construible enseña el
código R que la hace y, donde aplica, la persona experta lo ve y lo
toca. Editar marca la pieza como «código tocado», se puede deshacer y
volver al código generado, y el código tocado solo se ejecuta cuando
la persona pulsa ejecutar (nunca al abrir, guardar o insertar un
componente), por el mismo control estricto: entra una tabla
(``datos``) y sale una tabla o resultado (``resultado``), sin
archivos, red ni sistema. La frontera y sus límites viven en
``r_externo`` y se declaran en llano; no es un aislamiento absoluto.

El catálogo es datos (``CATALOGO_PIEZAS``) para que añadir piezas de
profesión sea añadir una entrada y su cálculo, sin tocar el lienzo.
Las piezas baratas se calculan en vivo en el servidor (descriptivos y
frecuencias también sin R); las caras («Comparar grupos»,
«Contingencia» y cualquier pieza con código tocado) solo se ejecutan
cuando la persona pulsa ejecutar, con Rscript externo y R base, sin
paquetes nuevos. Sin R, esas piezas quedan en espera en ámbar con sus
descriptivos ya comprobados y el resto del banco funciona igual.

Enviar al dashboard (0.10.43): solo lo que la persona envía llega a
Informes, una tarjeta por pieza. El criterio de aptitud vive en
``aptitud_dashboard`` y es el mismo para el botón, el servidor y los
tests: resultado presentable y al día (gráfico con puntos, texto con
cifras, tabla resumen o tabla elegida/filtrada con filas, comparación
con resultado). La única excepción es «Comparar grupos» sin R o con
fallo de R: sus medias descriptivas y supuestos ya comprobados sí
pueden ir al dashboard, marcadas sin contraste; un freno de supuestos
(grupo pequeño, grupos constantes o sin elegir) no es un resultado y
no se envía.
"""

import hashlib
import json
import math
import re
import statistics
from typing import Any

from .dominio import CableBanco, PiezaBanco
from .informes import MEDIDAS_INFORME, NOMBRES_MEDIDA, calcular_informe
from .tipos import Columna, Tabla, convertir, error_valores_que_no_encajan, es_vacio

VERSION_PLANTILLAS_R = 2
# Semilla visible por defecto donde hay aleatoriedad (p simulado en
# contingencia y código tocado): la misma semilla y los mismos datos
# dan el mismo resultado; se puede cambiar en la pieza.
SEMILLA_DEFECTO = 20261213
MAX_CODIGO_R_EDITADO = 20_000
# Piezas cuyo código R se puede tocar: entra una tabla y sale una
# tabla o resultado. «Elegir tabla» (origen), «Gráfico» (sale un
# gráfico) y «Texto con huecos» (sale texto) enseñan su código, pero
# no se editan aquí porque su salida no es tabla/cifra.
TIPOS_CODIGO_R_EDITABLE = (
    "filtrar",
    "agrupar_resumir",
    "descriptivos",
    "frecuencias",
    "comparar_grupos",
    "contingencia",
)
METODOS_CONTINGENCIA = ("auto", "chi_cuadrado", "fisher")

# Catálogo de piezas como datos extensibles. «vivo» = resultado barato
# que se recalcula al cambiar parámetros; la pieza cara (comparar
# grupos, modelo R) espera a «Ejecutar hasta aquí» / ejecutar todo.
CATALOGO_PIEZAS: tuple[dict[str, Any], ...] = (
    {
        "id": "elegir_tabla",
        "titulo": "Elegir tabla",
        "descripcion": "una de tus salidas",
        "entradas": [],
        "salidas": [{"puerto": "tabla", "tipo": "tabla"}],
        "vivo": True,
        "resultado_dashboard": "tabla",
        "familia": "Partir de una tabla",
        "codigo_r_editable": False,
    },
    {
        "id": "filtrar",
        "titulo": "Filtrar",
        "descripcion": "quedarte con unas filas",
        "entradas": [{"puerto": "tabla", "tipo": "tabla", "multiple": False}],
        "salidas": [{"puerto": "tabla", "tipo": "tabla"}],
        "vivo": True,
        "resultado_dashboard": "tabla",
        "familia": "Partir de una tabla",
        "codigo_r_editable": True,
    },
    {
        "id": "agrupar_resumir",
        "titulo": "Agrupar y resumir",
        "descripcion": "contar filas, máximo, mediana, media…",
        "entradas": [{"puerto": "tabla", "tipo": "tabla", "multiple": False}],
        "salidas": [
            {"puerto": "tabla", "tipo": "tabla"},
            {"puerto": "cifra", "tipo": "cifra"},
        ],
        "vivo": True,
        "resultado_dashboard": "tabla",
        "familia": "Resumir",
        "codigo_r_editable": True,
    },
    {
        "id": "descriptivos",
        "titulo": "Descriptivos",
        "descripcion": "media, mediana, dispersión…",
        "entradas": [{"puerto": "tabla", "tipo": "tabla", "multiple": False}],
        "salidas": [
            {"puerto": "tabla", "tipo": "tabla"},
            {"puerto": "cifra", "tipo": "cifra"},
        ],
        "vivo": True,
        "resultado_dashboard": "tabla",
        "familia": "Descriptivos",
        "codigo_r_editable": True,
    },
    {
        "id": "frecuencias",
        "titulo": "Frecuencias y proporciones",
        "descripcion": "cuántas veces sale cada valor",
        "entradas": [{"puerto": "tabla", "tipo": "tabla", "multiple": False}],
        "salidas": [
            {"puerto": "tabla", "tipo": "tabla"},
            {"puerto": "cifra", "tipo": "cifra"},
        ],
        "vivo": True,
        "resultado_dashboard": "tabla",
        "familia": "Descriptivos",
        "codigo_r_editable": True,
    },
    {
        "id": "comparar_grupos",
        "titulo": "Comparar grupos",
        "descripcion": "con supuestos comprobados",
        "entradas": [{"puerto": "tabla", "tipo": "tabla", "multiple": False}],
        "salidas": [
            {"puerto": "tabla", "tipo": "tabla"},
            {"puerto": "cifra", "tipo": "cifra"},
        ],
        "vivo": False,
        "resultado_dashboard": "comparacion",
        "familia": "Comparación de grupos",
        "codigo_r_editable": True,
    },
    {
        "id": "contingencia",
        "titulo": "Tabla de contingencia",
        "descripcion": "cruzar dos columnas y contrastar",
        "entradas": [{"puerto": "tabla", "tipo": "tabla", "multiple": False}],
        "salidas": [
            {"puerto": "tabla", "tipo": "tabla"},
            {"puerto": "cifra", "tipo": "cifra"},
        ],
        "vivo": False,
        "resultado_dashboard": "tabla",
        "familia": "Tablas de contingencia",
        "codigo_r_editable": True,
    },
    {
        "id": "grafico",
        "titulo": "Gráfico",
        "descripcion": "barras, línea, dispersión",
        "entradas": [{"puerto": "tabla", "tipo": "tabla", "multiple": False}],
        "salidas": [{"puerto": "grafico", "tipo": "grafico"}],
        "vivo": True,
        "resultado_dashboard": "grafico",
        "familia": "Presentar",
        "codigo_r_editable": False,
    },
    {
        "id": "texto_huecos",
        "titulo": "Texto con huecos",
        "descripcion": "«subió un {x} %»",
        "entradas": [{"puerto": "cifra", "tipo": "cifra", "multiple": True}],
        "salidas": [{"puerto": "texto", "tipo": "texto"}],
        "vivo": True,
        "resultado_dashboard": "texto",
        "familia": "Presentar",
        "codigo_r_editable": False,
    },
)

_POR_ID = {pieza["id"]: pieza for pieza in CATALOGO_PIEZAS}

OPERADORES_FILTRO = (
    "igual",
    "distinto",
    "mayor",
    "mayor_igual",
    "menor",
    "menor_igual",
    "contiene",
    "vacio",
    "no_vacio",
)
# Todas las medidas que antes calculaba el formulario de informes
# debajo del banco (0.10.54, punto 12): ahora son esta pieza, con el
# mismo cálculo (``informes.calcular_informe``) para que la cifra de
# la pieza y la de un informe guardado de antes coincidan. Las
# medidas viejas de la pieza («total», «cuenta») siguen valiendo en
# piezas ya guardadas y se traducen a «sumar» y «contar».
MEDIDAS_AGRUPAR = MEDIDAS_INFORME
MEDIDAS_AGRUPAR_VIEJAS = {"total": "sumar", "cuenta": "contar"}
TIPOS_GRAFICO = ("barras", "linea", "dispersion")


def pieza_catalogo(tipo: str) -> dict[str, Any] | None:
    """Entrada del catálogo de un tipo de pieza, o ``None``.

    Args:
        tipo: identificador del tipo de pieza.

    Returns:
        La entrada del catálogo (copia superficial) o ``None``.
    """
    entrada = _POR_ID.get(tipo)
    return dict(entrada) if entrada else None


def semilla_de(pieza: PiezaBanco) -> int:
    """Semilla visible de la pieza (aleatoriedad reproducible).

    Args:
        pieza: pieza del banco.

    Returns:
        Entero entre 0 y 2**31-1; la de por defecto si no hay una
        válida guardada. La configuración avisa si lo guardado no vale.
    """
    valor = pieza.parametros.get("semilla")
    if isinstance(valor, bool):
        return SEMILLA_DEFECTO
    if isinstance(valor, int) and 0 <= valor <= 2**31 - 1:
        return valor
    if isinstance(valor, str) and valor.strip().isdigit():
        numero = int(valor.strip())
        if 0 <= numero <= 2**31 - 1:
            return numero
    return SEMILLA_DEFECTO


def codigo_r_editado_de(pieza: PiezaBanco) -> str:
    """Código R tocado guardado en la pieza, o ``""`` si no hay."""
    valor = pieza.parametros.get("codigo_r_editado")
    return valor if isinstance(valor, str) else ""


def es_codigo_tocado(pieza: PiezaBanco, nombre_salida: str = "") -> bool:
    """True si la persona tocó el código R de esta pieza.

    Tocado es que hay código guardado y no coincide con el generado
    ahora desde su configuración: volver al generado (o guardar el
    mismo texto) deja de estar tocado sin perder nada.
    """
    editado = codigo_r_editado_de(pieza)
    if not editado.strip():
        return False
    if pieza.tipo not in TIPOS_CODIGO_R_EDITABLE:
        return False
    return editado.strip() != codigo_r_generado(pieza, nombre_salida).strip()


def es_vivo(pieza: PiezaBanco) -> bool:
    """True si la pieza se recalcula en vivo al cambiar su configuración.

    Una pieza con código tocado nunca es viva: su código solo se
    ejecuta cuando la persona pulsa ejecutar, aunque venga de un
    componente o archivo importado.
    """
    entrada = _POR_ID.get(pieza.tipo) or {}
    return bool(entrada.get("vivo")) and not es_codigo_tocado(pieza)


class ErrorPiezaBanco(ValueError):
    """Fallo de una pieza, aislado a esa pieza, con texto llano.

    Puede llevar datos parciales ya comprobados (en «Comparar grupos»,
    la tabla descriptiva y los supuestos) para enseñarlos en el panel
    «Datos que pasan aquí» junto al aviso, sin presentar ninguna cifra
    inferencial que no se haya calculado.
    """

    def __init__(self, mensaje: str, datos: dict | None = None) -> None:
        """Crea el error.

        Args:
            mensaje: qué ha pasado y qué puede hacer la persona, en llano.
            datos: resultado parcial comprobado, si lo hay.
        """
        super().__init__(mensaje)
        self.datos = datos


def _entradas_de(pieza: PiezaBanco, cables: list[CableBanco]) -> list[CableBanco]:
    return [cable for cable in cables if cable.destino_id == pieza.id]


def validar_grafo(piezas: list[PiezaBanco], cables: list[CableBanco]) -> list[str]:
    """Valida el grafo del banco y devuelve el orden de ejecución.

    Comprueba ids únicos, cables entre piezas existentes, puertos que
    existen en el catálogo y tipos que encajan, una sola entrada donde
    el puerto no admite varias, y que no haya ciclos. Una pieza sin
    configurar o sin conectar no es un error del grafo: es su estado.

    Args:
        piezas: piezas del banco.
        cables: cables entre piezas.

    Returns:
        Ids de pieza en orden topológico (entradas antes que salidas).

    Raises:
        ValueError: en llano si el grafo no encaja; no se guarda nada.
    """
    ids = [pieza.id for pieza in piezas]
    if len(set(ids)) != len(ids):
        raise ValueError("Hay dos piezas con el mismo identificador. No se ha guardado nada.")
    por_id = {pieza.id: pieza for pieza in piezas}
    ids_cable = [cable.id for cable in cables]
    if len(set(ids_cable)) != len(ids_cable):
        raise ValueError("Hay dos cables con el mismo identificador. No se ha guardado nada.")
    vistos: set[tuple[str, str, str]] = set()
    for cable in cables:
        origen = por_id.get(cable.origen_id)
        destino = por_id.get(cable.destino_id)
        if origen is None or destino is None:
            raise ValueError(
                "Un cable apunta a una pieza que ya no está en el banco. No se ha guardado nada."
            )
        salida = next(
            (
                puerto
                for puerto in _POR_ID[origen.tipo]["salidas"]
                if puerto["puerto"] == cable.puerto_origen
            ),
            None,
        )
        entrada = next(
            (
                puerto
                for puerto in _POR_ID[destino.tipo]["entradas"]
                if puerto["puerto"] == cable.puerto_destino
            ),
            None,
        )
        if salida is None:
            raise ValueError(
                f"«{origen.nombre}» no produce {cable.puerto_origen}, así que "
                "ese cable no puede salir de ahí. No se ha guardado nada."
            )
        if entrada is None:
            raise ValueError(
                f"«{destino.nombre}» no recibe {cable.puerto_destino}, así que "
                "ese cable no puede llegar ahí. No se ha guardado nada."
            )
        if salida["tipo"] != entrada["tipo"]:
            raise ValueError(
                f"Ese cable lleva {salida['tipo']} y «{destino.nombre}» espera "
                f"{entrada['tipo']}: no encajan. No se ha guardado nada."
            )
        clave = (cable.origen_id, cable.destino_id, cable.puerto_destino)
        if clave in vistos:
            raise ValueError("Ese cable ya existe entre las dos piezas. No se ha guardado nada.")
        vistos.add(clave)
    for pieza in piezas:
        for puerto in _POR_ID[pieza.tipo]["entradas"]:
            if puerto.get("multiple"):
                continue
            cuantos = sum(
                1
                for cable in cables
                if cable.destino_id == pieza.id and cable.puerto_destino == puerto["puerto"]
            )
            if cuantos > 1:
                raise ValueError(
                    f"«{pieza.nombre}» recibe una sola tabla y tiene {cuantos} "
                    "cables de entrada. Quita los que sobren; no se ha guardado nada."
                )
    # Orden topológico (Kahn) estable por el orden de las piezas.
    grado = {pieza.id: 0 for pieza in piezas}
    salientes: dict[str, list[str]] = {pieza.id: [] for pieza in piezas}
    for cable in cables:
        grado[cable.destino_id] += 1
        salientes[cable.origen_id].append(cable.destino_id)
    cola = [pieza.id for pieza in piezas if grado[pieza.id] == 0]
    orden: list[str] = []
    while cola:
        actual = cola.pop(0)
        orden.append(actual)
        for siguiente in salientes[actual]:
            grado[siguiente] -= 1
            if grado[siguiente] == 0:
                cola.append(siguiente)
    if len(orden) != len(piezas):
        raise ValueError(
            "Las piezas forman un círculo: una pieza no puede alimentarse de "
            "sí misma a través de otras. Quita un cable del círculo; no se "
            "ha guardado nada."
        )
    return orden


def ancestros(pieza_id: str, cables: list[CableBanco]) -> set[str]:
    """Pieza y todo lo que la alimenta, para «Ejecutar hasta aquí».

    Args:
        pieza_id: pieza destino.
        cables: cables del banco.

    Returns:
        Conjunto de ids que hay que ejecutar para llegar a la pieza.
    """
    vistos = {pieza_id}
    pendientes = [pieza_id]
    while pendientes:
        actual = pendientes.pop()
        for cable in cables:
            if cable.destino_id == actual and cable.origen_id not in vistos:
                vistos.add(cable.origen_id)
                pendientes.append(cable.origen_id)
    return vistos


def campos_agrupar(pieza: PiezaBanco) -> list[str]:
    """Columnas de agrupación de una pieza «Agrupar y resumir».

    Acepta la forma nueva (``agrupar_campos``, uno o más campos como
    en el antiguo formulario de informes) y la vieja de piezas ya
    guardadas (``agrupar``, una sola columna).
    """
    campos = pieza.parametros.get("agrupar_campos")
    if isinstance(campos, list):
        limpios = [str(campo).strip() for campo in campos if str(campo).strip()]
        if limpios:
            return limpios
    unico = pieza.parametros.get("agrupar")
    return [unico.strip()] if isinstance(unico, str) and unico.strip() else []


def medida_agrupar(pieza: PiezaBanco) -> str:
    """Medida de «Agrupar y resumir», traduciendo las viejas."""
    medida = str(pieza.parametros.get("medida") or "media").strip()
    return MEDIDAS_AGRUPAR_VIEJAS.get(medida, medida)


def configuracion_faltante(pieza: PiezaBanco, cables: list[CableBanco]) -> str | None:
    """Qué le falta a una pieza para poder calcularse, en llano.

    Args:
        pieza: pieza a revisar.
        cables: cables del banco.

    Returns:
        Motivo en llano si está sin configurar, o ``None`` si está lista.
    """
    parametros = pieza.parametros
    entradas = _entradas_de(pieza, cables)

    def texto(clave: str) -> str:
        valor = parametros.get(clave)
        return valor.strip() if isinstance(valor, str) else ""

    if pieza.tipo == "elegir_tabla":
        if not texto("salida_id"):
            return "Elige una de tus salidas para empezar."
        return None
    if pieza.tipo == "texto_huecos":
        if not entradas:
            return "Conecta una pieza que dé una cifra (agrupar o comparar grupos)."
        if not texto("plantilla"):
            return "Escribe el texto con huecos, por ejemplo «subió un {x} %»."
        huecos = parametros.get("huecos")
        if not isinstance(huecos, list) or not huecos:
            return "Di qué cifra va en cada hueco del texto."
        return None
    if not entradas:
        return "Conecta una tabla de entrada con un cable."
    semilla = parametros.get("semilla")
    if semilla not in (None, "") and str(semilla).strip() != str(semilla_de(pieza)):
        return (
            "La semilla debe ser un número entero entre 0 y 2147483647: "
            "es la que hace reproducible lo aleatorio."
        )
    if es_codigo_tocado(pieza):
        # El código tocado manda: recibe «datos» y produce
        # «resultado»; no necesita las columnas de la configuración.
        if len(codigo_r_editado_de(pieza)) > MAX_CODIGO_R_EDITADO:
            return (
                f"El código R tocado pasa de {MAX_CODIGO_R_EDITADO:,} "
                "caracteres. Acórtalo o vuelve al código generado."
            )
        return None
    if pieza.tipo == "filtrar":
        if not texto("columna"):
            return "Elige la columna por la que filtrar."
        operador = texto("operador") or "igual"
        if operador not in OPERADORES_FILTRO:
            return "Elige cómo comparar: igual, mayor, contiene…"
        if operador not in ("vacio", "no_vacio") and not texto("valor"):
            return "Escribe el valor con el que comparar."
    elif pieza.tipo == "agrupar_resumir":
        if not campos_agrupar(pieza):
            return "Elige al menos una columna por la que agrupar."
        medida = medida_agrupar(pieza)
        if medida not in MEDIDAS_AGRUPAR:
            return "Elige qué calcular: contar filas, sumar, media, mínimo, máximo, mediana…"
        if medida != "contar" and not texto("campo_medida"):
            return "Elige la columna que quieres medir."
        if medida in ("porcentaje", "media_ponderada") and not texto("campo_base"):
            return "Elige la otra columna: la de referencia del porcentaje o la que hace de peso."
    elif pieza.tipo == "descriptivos":
        if not texto("columna_valor"):
            return "Elige la columna numérica que quieres describir."
    elif pieza.tipo == "frecuencias":
        if not texto("columna"):
            return "Elige la columna de la que contar valores."
    elif pieza.tipo == "comparar_grupos":
        if not texto("columna_grupo"):
            return "Elige la columna que separa los grupos."
        if not texto("columna_valor"):
            return "Elige la columna numérica que quieres comparar."
    elif pieza.tipo == "contingencia":
        if not texto("columna_filas"):
            return "Elige la columna que va en las filas del cruce."
        if not texto("columna_columnas"):
            return "Elige la columna que va en las columnas del cruce."
        if texto("columna_filas") == texto("columna_columnas"):
            return "Elige dos columnas distintas para cruzarlas."
        if (texto("metodo") or "auto") not in METODOS_CONTINGENCIA:
            return "Elige el contraste: automático, chi-cuadrado o Fisher."
    elif pieza.tipo == "grafico":
        if (texto("tipo_grafico") or "barras") not in TIPOS_GRAFICO:
            return "Elige el tipo de gráfico: barras, línea o dispersión."
        if not texto("columna_x"):
            return "Elige qué va en el eje horizontal."
        if not texto("columna_y"):
            return "Elige la columna numérica del eje vertical."
    return None


def aptitud_dashboard(
    pieza: PiezaBanco,
    codigo_estado: str,
    resultado: dict | None,
    motivo: str = "",
) -> dict[str, Any]:
    """Si el resultado de una pieza puede enviarse al dashboard, y por qué.

    Criterio (0.10.43), el mismo para el botón, el servidor y los tests:

    - Apto: pieza al día con resultado presentable. Gráfico con al
      menos un punto; texto con huecos ya rellenos; agrupar y resumir
      con al menos un grupo; comparar grupos con contraste calculado;
      elegir tabla o filtrar con una tabla al día con filas (la tabla
      tal cual también es un resultado que la persona construyó).
    - Excepción: comparar grupos en error solo por falta de R o fallo
      de R (``sin_contraste_r``) es apto con sus medias descriptivas y
      supuestos, marcado sin contraste. Un freno de supuestos (grupo
      con menos de 2 filas, grupos constantes o sin elegir) no es un
      resultado y no se envía.
    - No apto: sin configurar, desactualizada sin ejecutar, en error,
      gráfico sin puntos, tabla sin filas o texto vacío. El motivo va
      en llano para enseñarlo junto al botón deshabilitado.

    Args:
        pieza: pieza cuyo resultado se valora.
        codigo_estado: estado vigente (sin_configurar, al_dia,
            desactualizada o error).
        resultado: resultado vigente de la pieza, si lo hay; en
            comparar sin R, el parcial descriptivo ya comprobado.
        motivo: motivo del estado, en llano, si lo hay.

    Returns:
        Dict ``{apto, clase, motivo, sin_contraste_r}``: clase es cómo
        se presenta la tarjeta (grafico, texto, tabla o comparacion).
    """
    clase = str(_POR_ID[pieza.tipo].get("resultado_dashboard") or "tabla")
    resultado = resultado or {}

    def no_apto(texto: str) -> dict[str, Any]:
        return {
            "apto": False,
            "clase": clase,
            "motivo": texto,
            "sin_contraste_r": False,
        }

    def apto(sin_contraste_r: bool = False) -> dict[str, Any]:
        return {
            "apto": True,
            "clase": clase,
            "motivo": "",
            "sin_contraste_r": sin_contraste_r,
        }

    if pieza.tipo == "comparar_grupos":
        cifra = resultado.get("cifra") if isinstance(resultado.get("cifra"), dict) else {}
        tabla = resultado.get("tabla") if isinstance(resultado.get("tabla"), dict) else {}
        con_resultado = cifra.get("diferencia") is not None and bool(tabla.get("filas"))
        if codigo_estado == "al_dia" and con_resultado:
            return apto()
        if codigo_estado == "error" and con_resultado and resultado.get("sin_contraste_r"):
            return apto(sin_contraste_r=True)
    if pieza.tipo == "contingencia":
        tabla = resultado.get("tabla") if isinstance(resultado.get("tabla"), dict) else {}
        if codigo_estado == "error" and tabla.get("filas") and resultado.get("sin_contraste_r"):
            return apto(sin_contraste_r=True)
    if codigo_estado == "sin_configurar":
        return no_apto(
            "Todavía no se puede enviar al dashboard: "
            + (motivo or "termina de configurar esta pieza.")
        )
    if codigo_estado == "desactualizada":
        return no_apto(
            "Todavía no se puede enviar al dashboard: la pieza está "
            "desactualizada. Ejecútala («Ejecutar hasta aquí») y envía "
            "el resultado nuevo, no uno viejo."
        )
    if codigo_estado == "error":
        return no_apto(
            "Todavía no se puede enviar al dashboard: la pieza tiene un "
            "error. " + (motivo or "Revisa el aviso de esta pieza.")
        )
    # Al día: falta que el resultado sea presentable, no un vacío.
    if pieza.tipo == "grafico":
        grafico = resultado.get("grafico") if isinstance(resultado.get("grafico"), dict) else {}
        if not grafico.get("puntos"):
            return no_apto(
                "Este gráfico no tiene puntos que dibujar, así que no "
                "aporta nada en el dashboard. Revisa las columnas o la "
                "tabla que le llega."
            )
        return apto()
    if pieza.tipo == "texto_huecos":
        if not str(resultado.get("texto") or "").strip():
            return no_apto(
                "Este texto está vacío: escribe el texto y sus huecos antes de enviarlo."
            )
        return apto()
    tabla = resultado.get("tabla") if isinstance(resultado.get("tabla"), dict) else {}
    if not tabla.get("filas"):
        if pieza.tipo == "agrupar_resumir":
            return no_apto(
                "Este resumen no tiene ningún grupo con datos, así que "
                "no aporta nada en el dashboard. Revisa la tabla que le llega."
            )
        return no_apto(
            "Esta tabla no tiene filas, así que no aporta nada en el "
            "dashboard. Revisa la salida o el filtro antes de enviarla."
        )
    return apto()


def huella_pieza(
    pieza: PiezaBanco,
    huellas_entrada: list[str],
    huella_origen: str = "",
) -> str:
    """Huella de vigencia: plantilla, parámetros y entradas.

    Cambiar un parámetro, un cable de entrada o el resultado guardado
    de la salida de origen cambia la huella y marca la pieza (y lo que
    cuelga de ella) desactualizada. Moverla o renombrarla no.

    Args:
        pieza: pieza cuya huella se calcula.
        huellas_entrada: huellas de las piezas que la alimentan, en
            orden de cable.
        huella_origen: huella del resultado guardado de la salida
            elegida (solo «Elegir tabla»).

    Returns:
        Huella hexadecimal.
    """
    texto = json.dumps(
        [
            pieza.tipo,
            VERSION_PLANTILLAS_R,
            pieza.parametros,
            huellas_entrada,
            huella_origen,
        ],
        sort_keys=True,
        ensure_ascii=False,
        default=str,
    )
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def formatear_numero_es(valor: Any) -> str:
    """Número en formato español: miles con punto y decimales con coma.

    Args:
        valor: número a enseñar.

    Returns:
        Texto con como máximo dos decimales, sin ceros de relleno.
    """
    if isinstance(valor, bool) or not isinstance(valor, int | float):
        return str(valor)
    numero = float(valor)
    if not math.isfinite(numero):
        return str(valor)
    texto = f"{numero:,.2f}"
    texto = texto.replace(",", "\x00").replace(".", ",").replace("\x00", ".")
    if "," in texto:
        texto = texto.rstrip("0").rstrip(",")
    return texto


def _normalizar(numero: float) -> int | float:
    redondeado = round(float(numero), 10)
    return int(redondeado) if redondeado == int(redondeado) else redondeado


def _tabla_a_dict(tabla: Tabla) -> dict[str, Any]:
    return {
        "columnas": [
            {"nombre": columna.nombre, "tipo": columna.tipo} for columna in tabla.columnas
        ],
        "filas": tabla.filas,
    }


def tabla_de_resultado(datos: dict | None) -> Tabla | None:
    """Tabla que produce un resultado guardado o vivo, si produce tabla.

    Args:
        datos: resultado de una pieza.

    Returns:
        La tabla, o ``None`` si la pieza produce otra cosa.
    """
    if not datos or not isinstance(datos.get("tabla"), dict):
        return None
    tabla = datos["tabla"]
    columnas = tuple(
        Columna(columna["nombre"], columna["tipo"]) for columna in tabla.get("columnas", [])
    )
    return Tabla(columnas, list(tabla.get("filas", [])))


def _resultado_base(tipo: str, resumen: str) -> dict[str, Any]:
    return {
        "tipo": tipo,
        "tabla": None,
        "cifra": None,
        "grafico": None,
        "texto": None,
        "avisos": [],
        "supuestos": [],
        "filas_entrada": 0,
        "filas_salida": 0,
        "filas_usadas": 0,
        "ausentes": 0,
        "resumen": resumen,
        "error": None,
        "codigo_tocado": False,
        "espera_r": False,
        "sin_contraste_r": False,
        "semilla": None,
    }


def _columna_o_error(tabla: Tabla, nombre: str, pieza: PiezaBanco) -> Columna:
    columna = tabla.columna(nombre)
    if columna is None:
        disponibles = ", ".join(f"«{c.nombre}»" for c in tabla.columnas) or "ninguna"
        raise ErrorPiezaBanco(
            f"La columna «{nombre}» ya no está en la tabla que llega a "
            f"«{pieza.nombre}» (llegan: {disponibles}). Elige otra columna "
            "en esta pieza; el resto del banco sigue igual."
        )
    return columna


def _numeros_de(tabla: Tabla, columna: Columna) -> tuple[list[tuple[dict, float]], int]:
    """Valores numéricos de una columna, con ausentes contados.

    Un valor no vacío que no es número bloquea el cálculo sin cifra:
    ningún agregado obvia valores presentando un total parcial.
    """
    pares: list[tuple[dict, float]] = []
    ausentes = 0
    malos: list[Any] = []
    for fila in tabla.filas:
        valor = fila.get(columna.nombre)
        if es_vacio(valor):
            ausentes += 1
            continue
        try:
            convertido = convertir(valor, "numero")
        except ValueError:
            malos.append(valor)
            continue
        pares.append((fila, float(convertido)))  # type: ignore[arg-type]
    if malos:
        raise ErrorPiezaBanco(str(error_valores_que_no_encajan(columna.nombre, malos, "numero")))
    return pares, ausentes


def etiqueta_grupo(valor: Any) -> str:
    if es_vacio(valor):
        return "sin valor"
    if isinstance(valor, bool):
        return "sí" if valor else "no"
    return str(valor)


def _clave_orden_grupo(etiqueta: str) -> tuple[int, float, str]:
    if etiqueta == "sin valor":
        return (2, 0.0, "")
    try:
        return (0, float(etiqueta.replace(",", ".")), "")
    except ValueError:
        return (1, 0.0, etiqueta.casefold())


def _entrada_tabla(entradas: list[dict], pieza: PiezaBanco) -> Tabla:
    for entrada in entradas:
        if entrada["cable"].puerto_destino == "tabla":
            tabla = tabla_de_resultado(entrada.get("resultado"))
            if tabla is not None:
                return tabla
    raise ErrorPiezaBanco(
        f"A «{pieza.nombre}» todavía no le llega una tabla calculada. "
        "Revisa la pieza anterior: puede estar sin configurar o desactualizada."
    )


def _ejecutar_elegir(pieza: PiezaBanco, contexto: dict) -> dict:
    tabla = contexto.get("tabla_salida")
    nombre_salida = contexto.get("nombre_salida") or pieza.nombre
    if tabla is None:
        raise ErrorPiezaBanco(
            f"La salida «{nombre_salida}» todavía no tiene resultado guardado: "
            "pulsa «▶ Ejecutar transformación» en «3 · Trabajo» y vuelve aquí. "
            "El banco trabaja sobre salidas ya ejecutadas, nunca sobre una muestra."
        )
    resultado = _resultado_base("tabla", f"{len(tabla.filas)} filas · {nombre_salida}")
    resultado["tabla"] = _tabla_a_dict(tabla)
    resultado["filas_entrada"] = len(tabla.filas)
    resultado["filas_salida"] = len(tabla.filas)
    resultado["filas_usadas"] = len(tabla.filas)
    if contexto.get("salida_desactualizada"):
        resultado["avisos"].append(
            "La salida tiene cambios sin ejecutar en «3 · Trabajo»: esto es "
            "su último resultado guardado, con su fecha, no el nuevo."
        )
    return resultado


def _ejecutar_filtrar(pieza: PiezaBanco, entradas: list[dict]) -> dict:
    tabla = _entrada_tabla(entradas, pieza)
    parametros = pieza.parametros
    columna = _columna_o_error(tabla, str(parametros.get("columna") or ""), pieza)
    operador = str(parametros.get("operador") or "igual")
    valor_texto = str(parametros.get("valor") or "")
    esperado: Any = None
    if operador not in ("vacio", "no_vacio", "contiene"):
        try:
            esperado = convertir(valor_texto, columna.tipo)
        except ValueError:
            raise ErrorPiezaBanco(
                f"El valor «{valor_texto}» no encaja en la columna "
                f"«{columna.nombre}». Escribe un valor de esa columna o "
                "cambia la comparación."
            ) from None
    quedan: list[dict] = []
    fuera = 0
    ausentes = 0
    for fila in tabla.filas:
        valor = fila.get(columna.nombre)
        if operador == "vacio":
            cumple = es_vacio(valor)
        elif operador == "no_vacio":
            cumple = not es_vacio(valor)
        elif es_vacio(valor):
            ausentes += 1
            continue
        elif operador == "contiene":
            cumple = valor_texto.casefold() in str(valor).casefold()
        else:
            try:
                actual = convertir(valor, columna.tipo)
            except ValueError:
                actual = valor
            if operador == "igual":
                cumple = actual == esperado or str(actual).casefold() == str(esperado).casefold()
            elif operador == "distinto":
                cumple = not (
                    actual == esperado or str(actual).casefold() == str(esperado).casefold()
                )
            elif operador == "mayor":
                cumple = actual > esperado
            elif operador == "mayor_igual":
                cumple = actual >= esperado
            elif operador == "menor":
                cumple = actual < esperado
            else:  # menor_igual
                cumple = actual <= esperado
        if cumple:
            quedan.append(fila)
        else:
            fuera += 1
    resultado = _resultado_base("tabla", f"quedan {len(quedan)} de {len(tabla.filas)} filas")
    resultado["tabla"] = _tabla_a_dict(Tabla(tabla.columnas, quedan))
    resultado["filas_entrada"] = len(tabla.filas)
    resultado["filas_salida"] = len(quedan)
    resultado["filas_usadas"] = len(quedan)
    resultado["ausentes"] = ausentes
    # Reconciliación: entraron = quedan + fuera por la condición + ausentes.
    if ausentes:
        resultado["avisos"].append(
            f"De {len(tabla.filas)} filas quedan {len(quedan)}: {fuera} no "
            f"cumplen la condición y {ausentes} tienen «{columna.nombre}» "
            "vacío, así que no se pueden comparar y quedan fuera."
        )
    elif fuera:
        resultado["avisos"].append(
            f"De {len(tabla.filas)} filas quedan {len(quedan)}: {fuera} no cumplen la condición."
        )
    return resultado


def _ejecutar_agrupar(pieza: PiezaBanco, entradas: list[dict]) -> dict:
    """Agrupa y calcula una medida, como el antiguo informe de debajo.

    Mismo cálculo que un informe guardado (``calcular_informe``):
    contar filas, sumar, media, mínimo, máximo, distintos, primero,
    último, mediana, percentiles, media ponderada y porcentajes,
    agrupando por uno o más campos. La tabla que pasa aquí lleva
    además la columna «filas» con las filas usadas en cada grupo, y
    los conteos reconcilian: entraron = usadas + ausentes.
    """
    tabla = _entrada_tabla(entradas, pieza)
    parametros = pieza.parametros
    campos = campos_agrupar(pieza)
    for campo in campos:
        _columna_o_error(tabla, campo, pieza)
    medida = medida_agrupar(pieza)
    campo_medida = str(parametros.get("campo_medida") or "").strip() or None
    campo_base = str(parametros.get("campo_base") or "").strip() or None
    if medida != "contar":
        _columna_o_error(tabla, campo_medida or "", pieza)
    if medida in ("porcentaje", "media_ponderada"):
        _columna_o_error(tabla, campo_base or "", pieza)
    try:
        tabla_resultado, avisos_calculo, total = calcular_informe(
            tabla,
            tuple(campos),
            medida,
            None if medida == "contar" else campo_medida,
            campo_base if medida in ("porcentaje", "media_ponderada") else None,
        )
    except ValueError as error:
        raise ErrorPiezaBanco(str(error)) from None

    def usada(fila: dict) -> bool:
        if medida == "contar":
            return True
        if campo_medida is None or es_vacio(fila.get(campo_medida)):
            return False
        if medida in ("porcentaje", "media_ponderada"):
            return campo_base is not None and not es_vacio(fila.get(campo_base))
        return True

    usadas_por_grupo: dict[tuple, int] = {}
    usadas = 0
    for fila in tabla.filas:
        if not usada(fila):
            continue
        usadas += 1
        clave = tuple(fila.get(campo) for campo in campos)
        usadas_por_grupo[clave] = usadas_por_grupo.get(clave, 0) + 1
    ausentes = len(tabla.filas) - usadas
    nombres = [columna.nombre for columna in tabla_resultado.columnas]
    nombre_filas = "filas" if "filas" not in nombres else "filas del grupo"
    filas_salida = []
    for fila in tabla_resultado.filas:
        clave = tuple(fila.get(campo) for campo in campos)
        filas_salida.append({**fila, nombre_filas: usadas_por_grupo.get(clave, 0)})
    columnas = tabla_resultado.columnas + (Columna(nombre_filas, "entero"),)
    nombre_medida = nombres[-1] if nombres else medida
    resumen = (
        f"{NOMBRES_MEDIDA.get(medida, medida).lower()} por " + ", ".join(campos)
        if medida == "contar"
        else f"{nombre_medida} por " + ", ".join(campos)
    )
    resultado = _resultado_base("tabla", resumen)
    resultado["tabla"] = _tabla_a_dict(Tabla(columnas, filas_salida))
    valores = [
        fila.get(nombre_medida)
        for fila in filas_salida
        if isinstance(fila.get(nombre_medida), int | float)
        and not isinstance(fila.get(nombre_medida), bool)
    ]
    resultado["cifra"] = {
        "resultado": _normalizar(valores[0]) if len(valores) == 1 else None,
        "total_general": total,
        "suma_resultados": (
            _normalizar(math.fsum(float(valor) for valor in valores))
            if valores and medida in ("contar", "sumar")
            else None
        ),
        "grupos": len(filas_salida),
        "filas_usadas": usadas,
    }
    avisos = list(avisos_calculo)
    if ausentes:
        que_falta = (
            f"«{campo_medida}» o «{campo_base}» vacío"
            if medida in ("porcentaje", "media_ponderada")
            else f"«{campo_medida}» vacío"
        )
        avisos.append(
            f"Se han usado {usadas} de {len(tabla.filas)} filas: "
            f"{ausentes} {'tiene' if ausentes == 1 else 'tienen'} "
            f"{que_falta} y no {'entra' if ausentes == 1 else 'entran'} "
            "en el cálculo. La columna "
            f"«{nombre_filas}» cuenta solo las usadas en cada grupo."
        )
    sin_valor = [
        campo for campo in campos if any(es_vacio(fila.get(campo)) for fila in tabla.filas)
    ]
    if sin_valor:
        avisos.append(
            "Hay filas sin valor en "
            + ", ".join(f"«{campo}»" for campo in sin_valor)
            + ": forman su propio grupo con ese hueco vacío, no se han tirado."
        )
    resultado["avisos"] = avisos
    resultado["filas_entrada"] = len(tabla.filas)
    resultado["filas_salida"] = len(filas_salida)
    resultado["filas_usadas"] = usadas
    resultado["ausentes"] = ausentes
    return resultado


def _resumen_grupo(valores: list[float]) -> dict[str, Any]:
    return {
        "filas": len(valores),
        "media": _normalizar(statistics.fmean(valores)) if valores else None,
        "mediana": _normalizar(statistics.median(valores)) if valores else None,
        "desviacion": (_normalizar(statistics.stdev(valores)) if len(valores) > 1 else None),
    }


def _ejecutar_comparar(pieza: PiezaBanco, entradas: list[dict], contexto: dict) -> dict:
    tabla = _entrada_tabla(entradas, pieza)
    parametros = pieza.parametros
    columna_grupo = _columna_o_error(tabla, str(parametros.get("columna_grupo") or ""), pieza)
    columna_valor = _columna_o_error(tabla, str(parametros.get("columna_valor") or ""), pieza)
    pares, ausentes_valor = _numeros_de(tabla, columna_valor)
    por_grupo: dict[str, list[float]] = {}
    ausentes_grupo = 0
    for fila, numero in pares:
        if es_vacio(fila.get(columna_grupo.nombre)):
            ausentes_grupo += 1
            continue
        por_grupo.setdefault(etiqueta_grupo(fila.get(columna_grupo.nombre)), []).append(numero)
    ausentes = ausentes_valor + ausentes_grupo
    usadas = sum(len(valores) for valores in por_grupo.values())
    grupo_a = str(parametros.get("grupo_a") or "").strip()
    grupo_b = str(parametros.get("grupo_b") or "").strip()
    disponibles = sorted(por_grupo, key=_clave_orden_grupo)
    if not grupo_a and not grupo_b and len(disponibles) == 2:
        grupo_a, grupo_b = disponibles
    supuestos: list[str] = [
        f"Filas que llegan: {len(tabla.filas)}; usadas en la comparación: "
        f"{usadas}; fuera por valor vacío: {ausentes} "
        f"({ausentes_valor} sin «{columna_valor.nombre}» y {ausentes_grupo} "
        f"sin grupo en «{columna_grupo.nombre}»).",
        "Esto compara estos dos grupos en estas filas: no prueba que el "
        "grupo cause la diferencia ni vale para otros periodos o tablas.",
    ]
    columnas = (
        Columna(columna_grupo.nombre, "texto"),
        Columna(f"media de {columna_valor.nombre}", "numero"),
        Columna(f"mediana de {columna_valor.nombre}", "numero"),
        Columna("desviación", "numero"),
        Columna("filas", "entero"),
    )

    def parcial(
        avisos: list[str], cifra: dict | None = None, sin_contraste_r: bool = False
    ) -> dict:
        filas = []
        for etiqueta in (grupo_a, grupo_b):
            if etiqueta in por_grupo:
                resumen = _resumen_grupo(por_grupo[etiqueta])
                filas.append(
                    {
                        columna_grupo.nombre: etiqueta,
                        f"media de {columna_valor.nombre}": resumen["media"],
                        f"mediana de {columna_valor.nombre}": resumen["mediana"],
                        "desviación": resumen["desviacion"],
                        "filas": resumen["filas"],
                    }
                )
        resultado = _resultado_base("cifra", f"comparar {grupo_a or '?'} y {grupo_b or '?'}")
        resultado["tabla"] = _tabla_a_dict(Tabla(columnas, filas))
        resultado["cifra"] = cifra
        resultado["avisos"] = avisos
        resultado["supuestos"] = supuestos
        resultado["filas_entrada"] = len(tabla.filas)
        resultado["filas_salida"] = len(filas)
        resultado["filas_usadas"] = usadas
        resultado["ausentes"] = ausentes
        # Solo el fallo de R (ausente o roto) deja un resultado
        # descriptivo enviable al dashboard, marcado sin contraste.
        # Un freno de supuestos no lleva esta marca: no es un resultado.
        resultado["sin_contraste_r"] = sin_contraste_r
        resultado["espera_r"] = sin_contraste_r
        return resultado

    if not grupo_a or not grupo_b or grupo_a == grupo_b:
        lista = ", ".join(f"«{grupo}»" for grupo in disponibles) or "ninguno con datos"
        raise ErrorPiezaBanco(
            "Elige los dos grupos que quieres comparar (con datos hay: "
            f"{lista}). Sin dos grupos no hay comparación que hacer.",
            datos=parcial([]),
        )
    for grupo in (grupo_a, grupo_b):
        if grupo not in por_grupo:
            lista = ", ".join(f"«{g}»" for g in disponibles) or "ninguno con datos"
            raise ErrorPiezaBanco(
                f"El grupo «{grupo}» no tiene filas con «{columna_valor.nombre}» "
                f"en la tabla que llega (grupos con datos: {lista}).",
                datos=parcial([]),
            )
    valores_a, valores_b = por_grupo[grupo_a], por_grupo[grupo_b]
    resumen_a, resumen_b = _resumen_grupo(valores_a), _resumen_grupo(valores_b)
    diferencia = _normalizar(float(resumen_b["media"]) - float(resumen_a["media"]))
    diferencia_porcentual = (
        _normalizar(100.0 * float(diferencia) / float(resumen_a["media"]))
        if resumen_a["media"]
        else None
    )
    # Tamaño del efecto descriptivo (también sin R): d de Cohen con
    # desviación combinada y g de Hedges con su corrección de muestra
    # pequeña. El contraste con R sigue siendo lo que da intervalo y p.
    n_a, n_b = len(valores_a), len(valores_b)
    efecto_d = None
    efecto_g = None
    if n_a > 1 and n_b > 1:
        varianza_combinada = (
            (n_a - 1) * float(resumen_a["desviacion"] or 0) ** 2
            + (n_b - 1) * float(resumen_b["desviacion"] or 0) ** 2
        ) / (n_a + n_b - 2)
        if varianza_combinada > 0:
            efecto_d = float(diferencia) / math.sqrt(varianza_combinada)
            correccion = 1 - 3 / (4 * (n_a + n_b) - 9) if (n_a + n_b) > 2 else 1.0
            efecto_g = efecto_d * correccion
    cifra_base = {
        "diferencia": diferencia,
        "diferencia_porcentual": diferencia_porcentual,
        "diferencia_medianas": _normalizar(
            float(resumen_b["mediana"]) - float(resumen_a["mediana"])
        ),
        "tamano_efecto_d": _normalizar(efecto_d) if efecto_d is not None else None,
        "tamano_efecto_g": _normalizar(efecto_g) if efecto_g is not None else None,
        f"media_{grupo_a}": resumen_a["media"],
        f"media_{grupo_b}": resumen_b["media"],
        f"filas_{grupo_a}": resumen_a["filas"],
        f"filas_{grupo_b}": resumen_b["filas"],
        "filas_usadas": usadas,
    }
    avisos: list[str] = []
    menor, mayor = sorted((len(valores_a), len(valores_b)))
    if menor and mayor >= 2 * menor:
        avisos.append(
            f"Revisa: grupos desiguales («{grupo_a}» tiene {len(valores_a)} "
            f"filas usadas y «{grupo_b}» {len(valores_b)}). La comparación "
            "sigue siendo válida con la prueba de Welch, pero el grupo "
            "pequeño manda en la precisión."
        )
    if menor < 10:
        avisos.append(
            f"Ojo: el grupo más pequeño solo tiene {menor} filas usadas. "
            "Con tan pocas, cualquier diferencia puede ser azar: no saques "
            "conclusiones firmes."
        )
    if diferencia_porcentual is None:
        avisos.append(
            f"La media de «{grupo_a}» es cero, así que la diferencia en "
            "porcentaje no se puede calcular; mira la diferencia absoluta."
        )
    supuestos.append(
        f"«{grupo_a}»: {resumen_a['filas']} filas, media "
        f"{formatear_numero_es(resumen_a['media'])}, mediana "
        f"{formatear_numero_es(resumen_a['mediana'])}. «{grupo_b}»: "
        f"{resumen_b['filas']} filas, media "
        f"{formatear_numero_es(resumen_b['media'])}, mediana "
        f"{formatear_numero_es(resumen_b['mediana'])}. Diferencia de medias "
        f"(«{grupo_b}» menos «{grupo_a}»): {formatear_numero_es(diferencia)}."
    )
    if efecto_d is not None:
        magnitud = abs(efecto_d)
        lectura = (
            "pequeña"
            if magnitud < 0.2
            else "entre pequeña y mediana"
            if magnitud < 0.5
            else "entre mediana y grande"
            if magnitud < 0.8
            else "grande"
        )
        supuestos.append(
            f"Tamaño del efecto: d = {formatear_numero_es(_normalizar(efecto_d))} "
            f"(g de Hedges = {formatear_numero_es(_normalizar(efecto_g))}), "
            f"una diferencia {lectura} comparada con la dispersión de los "
            "grupos. Es una regla orientativa: cuánto importa depende del "
            "tema y de la diferencia en unidades reales, no solo de d."
        )
    supuestos.append(
        "El contraste principal es Welch (no exige que los grupos se "
        "dispersen igual); Mann-Whitney acompaña sin suponer forma de "
        "campana y Shapiro-Wilk avisa si esa forma no encaja."
    )
    if menor < 2:
        raise ErrorPiezaBanco(
            "No se puede contrastar: un grupo tiene menos de 2 filas usadas "
            f"(«{grupo_a}»: {len(valores_a)}, «{grupo_b}»: {len(valores_b)}). "
            "Se enseñan las medias descriptivas, sin ninguna conclusión.",
            datos=parcial(avisos, cifra_base),
        )
    if (resumen_a["desviacion"] or 0) == 0 and (resumen_b["desviacion"] or 0) == 0:
        raise ErrorPiezaBanco(
            "No se puede contrastar: en los dos grupos todos los valores son "
            "iguales, así que no hay variación que comparar. Se enseñan las "
            "medias descriptivas, sin ninguna conclusión.",
            datos=parcial(avisos, cifra_base),
        )
    motor_r = contexto.get("motor_r")
    comparar_r = getattr(motor_r, "comparar_grupos", None)
    if comparar_r is None:
        raise ErrorPiezaBanco(
            "Sin contraste: falta R (R no encontrado en este equipo); "
            "las medias ya están y el resto funciona perfecto sin R.",
            datos=parcial(avisos, cifra_base, sin_contraste_r=True),
        )
    try:
        contraste = comparar_r(tabla, columna_grupo.nombre, columna_valor.nombre, grupo_a, grupo_b)
    except ValueError as error:
        mensaje = str(error)
        if "Se enseñan" not in mensaje:
            mensaje += (
                " Se enseñan las medias y los supuestos ya comprobados; "
                "el resto del banco sigue igual."
            )
        raise ErrorPiezaBanco(
            mensaje, datos=parcial(avisos, cifra_base, sin_contraste_r=True)
        ) from None
    cifra = dict(cifra_base)
    for clave in (
        "intervalo_min",
        "intervalo_max",
        "p_valor",
        "p_valor_mann_whitney",
        "shapiro_a",
        "shapiro_b",
    ):
        if contraste.get(clave) is not None:
            cifra[clave] = _normalizar(float(contraste[clave]))
    if cifra.get("p_valor") is not None:
        supuestos.append(
            "El valor p ("
            + formatear_numero_es(cifra["p_valor"])
            + ") dice cuánto encajaría una diferencia así si en realidad no "
            "hubiera diferencia entre grupos; no es un veredicto de «real» "
            "o «azar» y no mide cuánto importa la diferencia."
        )
    if cifra.get("intervalo_min") is not None and cifra.get("intervalo_max") is not None:
        supuestos.append(
            "Intervalo de confianza del 95 % para la diferencia de medias: "
            f"de {formatear_numero_es(cifra['intervalo_min'])} a "
            f"{formatear_numero_es(cifra['intervalo_max'])}. Si el intervalo "
            "incluye el cero, los datos también encajan con que no haya diferencia."
        )
    for grupo, clave in ((grupo_a, "shapiro_a"), (grupo_b, "shapiro_b")):
        valor_p = cifra.get(clave)
        if valor_p is not None and float(valor_p) < 0.05:
            avisos.append(
                f"La forma de «{grupo}» no parece de campana (Shapiro-Wilk "
                f"p = {formatear_numero_es(valor_p)}): mira también las "
                "medianas y la prueba de Mann-Whitney antes de concluir."
            )
    resultado = parcial(avisos, cifra)
    resultado["resumen"] = (
        f"diferencia {formatear_numero_es(diferencia)} "
        f"({grupo_b} − {grupo_a}) · {usadas} filas usadas"
    )
    return resultado


def _cuantil_tipo7(valores: list[float], probabilidad: float) -> float:
    """Cuantil como el de R por defecto (tipo 7), para que coincida."""
    ordenados = sorted(valores)
    if len(ordenados) == 1:
        return ordenados[0]
    posicion = (len(ordenados) - 1) * probabilidad
    bajo = math.floor(posicion)
    alto = math.ceil(posicion)
    if bajo == alto:
        return ordenados[int(posicion)]
    return ordenados[bajo] + (ordenados[alto] - ordenados[bajo]) * (posicion - bajo)


def _ejecutar_descriptivos(pieza: PiezaBanco, entradas: list[dict]) -> dict:
    """Descriptivos de una columna numérica, en total o por grupo.

    Sin R también: media, mediana, dispersión, cuartiles, atípicos
    contados (nunca quitados) y asimetría, con ausentes reconciliados
    por grupo. Describe estas filas; no prueba causas.
    """
    tabla = _entrada_tabla(entradas, pieza)
    parametros = pieza.parametros
    columna_valor = _columna_o_error(tabla, str(parametros.get("columna_valor") or ""), pieza)
    nombre_grupo = str(parametros.get("columna_grupo") or "").strip()
    columna_grupo = _columna_o_error(tabla, nombre_grupo, pieza) if nombre_grupo else None
    # Valores malos bloquean sin cifra, como en el resto del banco.
    _numeros_de(tabla, columna_valor)
    por_grupo: dict[str, list[float]] = {}
    ausentes_por_grupo: dict[str, int] = {}
    ausentes = 0
    for fila in tabla.filas:
        etiqueta = (
            etiqueta_grupo(fila.get(columna_grupo.nombre)) if columna_grupo else "todas las filas"
        )
        valor = fila.get(columna_valor.nombre)
        if es_vacio(valor):
            ausentes += 1
            ausentes_por_grupo[etiqueta] = ausentes_por_grupo.get(etiqueta, 0) + 1
            por_grupo.setdefault(etiqueta, [])
            continue
        por_grupo.setdefault(etiqueta, []).append(float(convertir(valor, "numero")))  # type: ignore[arg-type]
    usadas = sum(len(valores) for valores in por_grupo.values())
    if not usadas:
        raise ErrorPiezaBanco(
            f"«{columna_valor.nombre}» no tiene ningún valor numérico en la "
            "tabla que llega, así que no hay descriptivos que calcular. "
            "Revisa la pieza anterior o elige otra columna."
        )
    etiquetas = sorted(por_grupo, key=_clave_orden_grupo)
    filas: list[dict] = []
    avisos: list[str] = []
    for etiqueta in etiquetas:
        valores = por_grupo[etiqueta]
        if not valores:
            filas.append(
                {
                    "grupo": etiqueta,
                    "filas usadas": 0,
                    "ausentes": ausentes_por_grupo.get(etiqueta, 0),
                    "media": None,
                    "mediana": None,
                    "desviación": None,
                    "mínimo": None,
                    "cuartil 1": None,
                    "cuartil 3": None,
                    "máximo": None,
                    "rango intercuartílico": None,
                    "atípicos": 0,
                    "asimetría": None,
                }
            )
            avisos.append(
                f"El grupo «{etiqueta}» no tiene valores de "
                f"«{columna_valor.nombre}»: sale en la tabla con sus "
                "ausentes contados y sin cifras inventadas."
            )
            continue
        media = statistics.fmean(valores)
        desviacion = statistics.stdev(valores) if len(valores) > 1 else None
        q1 = _cuantil_tipo7(valores, 0.25)
        q3 = _cuantil_tipo7(valores, 0.75)
        rango_iqr = q3 - q1
        atipicos = sum(1 for v in valores if v < q1 - 1.5 * rango_iqr or v > q3 + 1.5 * rango_iqr)
        asimetria = None
        if len(valores) >= 3 and desviacion:
            momento = math.fsum((v - media) ** 3 for v in valores) / len(valores)
            asimetria = momento / (statistics.pstdev(valores) ** 3)
        filas.append(
            {
                "grupo": etiqueta,
                "filas usadas": len(valores),
                "ausentes": ausentes_por_grupo.get(etiqueta, 0),
                "media": _normalizar(media),
                "mediana": _normalizar(statistics.median(valores)),
                "desviación": _normalizar(desviacion) if desviacion is not None else None,
                "mínimo": _normalizar(min(valores)),
                "cuartil 1": _normalizar(q1),
                "cuartil 3": _normalizar(q3),
                "máximo": _normalizar(max(valores)),
                "rango intercuartílico": _normalizar(rango_iqr),
                "atípicos": atipicos,
                "asimetría": _normalizar(asimetria) if asimetria is not None else None,
            }
        )
        if atipicos:
            avisos.append(
                f"En «{etiqueta}» hay {atipicos} "
                f"{'valor atípico' if atipicos == 1 else 'valores atípicos'} "
                "(fuera de 1,5 veces el rango intercuartílico): se cuentan, "
                "no se quitan; la media los nota más que la mediana."
            )
        if asimetria is not None and abs(asimetria) > 1:
            avisos.append(
                f"«{etiqueta}» está muy torcido hacia "
                f"{'los valores altos' if asimetria > 0 else 'los valores bajos'} "
                f"(asimetría {formatear_numero_es(_normalizar(asimetria))}): "
                "la mediana describe mejor el centro que la media."
            )
        if len(valores) < 10:
            avisos.append(
                f"Ojo: «{etiqueta}» solo tiene {len(valores)} "
                f"{'fila usada' if len(valores) == 1 else 'filas usadas'}; "
                "sus descriptivos describen esas filas y poco más."
            )
    if ausentes:
        avisos.insert(
            0,
            f"Se han usado {usadas} de {len(tabla.filas)} filas: {ausentes} "
            f"{'tiene' if ausentes == 1 else 'tienen'} «{columna_valor.nombre}» "
            "vacío y "
            f"{'queda fuera, contada' if ausentes == 1 else 'quedan fuera, contadas'} "
            "en la columna «ausentes» de su grupo.",
        )
    columnas = (
        Columna("grupo", "texto"),
        Columna("filas usadas", "entero"),
        Columna("ausentes", "entero"),
        Columna("media", "numero"),
        Columna("mediana", "numero"),
        Columna("desviación", "numero"),
        Columna("mínimo", "numero"),
        Columna("cuartil 1", "numero"),
        Columna("cuartil 3", "numero"),
        Columna("máximo", "numero"),
        Columna("rango intercuartílico", "numero"),
        Columna("atípicos", "entero"),
        Columna("asimetría", "numero"),
    )
    resultado = _resultado_base(
        "tabla",
        f"descriptivos de {columna_valor.nombre}"
        + (f" por {columna_grupo.nombre}" if columna_grupo else "")
        + f" · {usadas} filas usadas",
    )
    resultado["tabla"] = _tabla_a_dict(Tabla(columnas, filas))
    primera = filas[0] if len(filas) == 1 else {}
    resultado["cifra"] = {
        "media": primera.get("media"),
        "mediana": primera.get("mediana"),
        "desviacion": primera.get("desviación"),
        "grupos": len(filas),
        "filas_usadas": usadas,
    }
    resultado["avisos"] = avisos
    resultado["supuestos"] = [
        f"Filas que llegan: {len(tabla.filas)}; usadas: {usadas}; fuera "
        f"por «{columna_valor.nombre}» vacío: {ausentes}.",
        "Esto describe estas filas: no prueba causas ni vale para otros "
        "periodos. La media se mueve con los extremos; la mediana, menos.",
    ]
    resultado["filas_entrada"] = len(tabla.filas)
    resultado["filas_salida"] = len(filas)
    resultado["filas_usadas"] = usadas
    resultado["ausentes"] = ausentes
    return resultado


def _ejecutar_frecuencias(pieza: PiezaBanco, entradas: list[dict]) -> dict:
    """Frecuencias y proporciones de una columna, sin R también.

    El porcentaje principal reparte solo las filas con valor (el
    denominador se dice); el porcentaje del total incluye los
    ausentes, que salen como fila «sin valor» contada, nunca tirada.
    """
    tabla = _entrada_tabla(entradas, pieza)
    columna = _columna_o_error(tabla, str(pieza.parametros.get("columna") or ""), pieza)
    conteos: dict[str, int] = {}
    ausentes = 0
    for fila in tabla.filas:
        valor = fila.get(columna.nombre)
        if es_vacio(valor):
            ausentes += 1
            continue
        etiqueta = etiqueta_grupo(valor)
        conteos[etiqueta] = conteos.get(etiqueta, 0) + 1
    usadas = sum(conteos.values())
    if not usadas:
        raise ErrorPiezaBanco(
            f"«{columna.nombre}» está vacía en todas las filas que llegan, "
            "así que no hay frecuencias que contar. Revisa la pieza "
            "anterior o elige otra columna."
        )
    ordenadas = sorted(conteos.items(), key=lambda par: (-par[1], _clave_orden_grupo(par[0])))
    filas: list[dict] = []
    acumulado = 0.0
    for etiqueta, cuenta in ordenadas:
        porcentaje = 100.0 * cuenta / usadas
        acumulado += porcentaje
        filas.append(
            {
                columna.nombre: etiqueta,
                "filas": cuenta,
                "porcentaje": _normalizar(porcentaje),
                "porcentaje del total": _normalizar(100.0 * cuenta / len(tabla.filas)),
                "porcentaje acumulado": _normalizar(acumulado),
            }
        )
    if ausentes:
        filas.append(
            {
                columna.nombre: "sin valor",
                "filas": ausentes,
                "porcentaje": None,
                "porcentaje del total": _normalizar(100.0 * ausentes / len(tabla.filas)),
                "porcentaje acumulado": None,
            }
        )
    avisos: list[str] = []
    if ausentes:
        avisos.append(
            f"De {len(tabla.filas)} filas, {ausentes} "
            f"{'tiene' if ausentes == 1 else 'tienen'} "
            f"«{columna.nombre}» vacío: salen como «sin valor» y el "
            "«porcentaje» reparte solo las filas con valor; el "
            "«porcentaje del total» las incluye."
        )
    if len(conteos) > 20:
        avisos.append(
            f"Hay {len(conteos)} valores distintos: la tabla es larga y "
            "cada porcentaje es pequeño. Agrupar antes puede ayudar a leerla."
        )
    if len(conteos) == 1:
        avisos.append(
            f"«{columna.nombre}» solo tiene un valor con datos "
            f"(«{ordenadas[0][0]}»): no hay nada que repartir."
        )
    columnas = (
        Columna(columna.nombre, "texto"),
        Columna("filas", "entero"),
        Columna("porcentaje", "numero"),
        Columna("porcentaje del total", "numero"),
        Columna("porcentaje acumulado", "numero"),
    )
    resultado = _resultado_base(
        "tabla", f"frecuencias de {columna.nombre} · {len(conteos)} valores"
    )
    resultado["tabla"] = _tabla_a_dict(Tabla(columnas, filas))
    resultado["cifra"] = {
        "categorias": len(conteos),
        "filas_usadas": usadas,
        "porcentaje_mayor": filas[0]["porcentaje"] if filas else None,
    }
    resultado["avisos"] = avisos
    resultado["supuestos"] = [
        f"Filas que llegan: {len(tabla.filas)}; con valor: {usadas}; "
        f"sin valor: {ausentes}. «Porcentaje» reparte las {usadas} con "
        "valor; «porcentaje del total» reparte todas las que llegan.",
        "Esto cuenta estas filas: no prueba causas ni vale para otros periodos.",
    ]
    resultado["filas_entrada"] = len(tabla.filas)
    resultado["filas_salida"] = len(filas)
    resultado["filas_usadas"] = usadas
    resultado["ausentes"] = ausentes
    return resultado


def _ejecutar_contingencia(pieza: PiezaBanco, entradas: list[dict], contexto: dict) -> dict:
    """Cruce de dos columnas: conteos, supuestos y contraste con R.

    La tabla de conteos, los esperados, el estadístico chi-cuadrado y
    la V de Cramér se calculan aquí (descriptivos, también sin R); el
    valor p lo da R (chi-cuadrado o Fisher, con p simulado y semilla
    visible cuando los esperados son pequeños). Sin R queda en espera
    en ámbar, enviable sin valor p inventado.
    """
    tabla = _entrada_tabla(entradas, pieza)
    parametros = pieza.parametros
    columna_filas = _columna_o_error(tabla, str(parametros.get("columna_filas") or ""), pieza)
    columna_columnas = _columna_o_error(tabla, str(parametros.get("columna_columnas") or ""), pieza)
    metodo = str(parametros.get("metodo") or "auto")
    semilla = semilla_de(pieza)
    conteos: dict[tuple[str, str], int] = {}
    ausentes_filas = 0
    ausentes_columnas = 0
    ausentes_ambas = 0
    for fila in tabla.filas:
        valor_fila = fila.get(columna_filas.nombre)
        valor_columna = fila.get(columna_columnas.nombre)
        if es_vacio(valor_fila) and es_vacio(valor_columna):
            ausentes_ambas += 1
            continue
        if es_vacio(valor_fila):
            ausentes_filas += 1
            continue
        if es_vacio(valor_columna):
            ausentes_columnas += 1
            continue
        clave = (etiqueta_grupo(valor_fila), etiqueta_grupo(valor_columna))
        conteos[clave] = conteos.get(clave, 0) + 1
    ausentes = ausentes_filas + ausentes_columnas + ausentes_ambas
    usadas = sum(conteos.values())
    categorias_fila = sorted({clave[0] for clave in conteos}, key=_clave_orden_grupo)
    categorias_columna = sorted({clave[1] for clave in conteos}, key=_clave_orden_grupo)
    supuestos: list[str] = [
        f"Filas que llegan: {len(tabla.filas)}; usadas en el cruce: "
        f"{usadas}; fuera por valor vacío: {ausentes} "
        f"({ausentes_filas} sin «{columna_filas.nombre}», "
        f"{ausentes_columnas} sin «{columna_columnas.nombre}» y "
        f"{ausentes_ambas} sin ninguna de las dos).",
        "Cada fila debe ser una observación independiente: si la misma "
        "persona o pedido sale repetido, el contraste exagera la certeza.",
        "Esto cruza estas filas: una asociación no prueba que una "
        "columna cause la otra ni vale para otros periodos.",
    ]

    def tabla_matriz() -> dict:
        nombres_usados = {columna_filas.nombre}
        nombres_columna: dict[str, str] = {}
        for categoria in categorias_columna:
            nombre = categoria
            while nombre in nombres_usados:
                nombre = f"{nombre} (columna)"
            nombres_usados.add(nombre)
            nombres_columna[categoria] = nombre
        nombre_total = "total"
        while nombre_total in nombres_usados:
            nombre_total = f"{nombre_total} (suma)"
        filas_matriz: list[dict] = []
        for categoria_fila in categorias_fila:
            fila_matriz: dict[str, Any] = {columna_filas.nombre: categoria_fila}
            total_fila = 0
            for categoria_columna in categorias_columna:
                cuenta = conteos.get((categoria_fila, categoria_columna), 0)
                fila_matriz[nombres_columna[categoria_columna]] = cuenta
                total_fila += cuenta
            fila_matriz[nombre_total] = total_fila
            filas_matriz.append(fila_matriz)
        fila_total: dict[str, Any] = {columna_filas.nombre: nombre_total}
        for categoria_columna in categorias_columna:
            fila_total[nombres_columna[categoria_columna]] = sum(
                conteos.get((cf, categoria_columna), 0) for cf in categorias_fila
            )
        fila_total[nombre_total] = usadas
        filas_matriz.append(fila_total)
        columnas_matriz = (
            (Columna(columna_filas.nombre, "texto"),)
            + tuple(Columna(nombres_columna[c], "entero") for c in categorias_columna)
            + (Columna(nombre_total, "entero"),)
        )
        return _tabla_a_dict(Tabla(columnas_matriz, filas_matriz))

    def parcial(avisos: list[str], cifra: dict | None, sin_contraste_r: bool = False) -> dict:
        resultado = _resultado_base(
            "tabla",
            f"cruce {columna_filas.nombre} × {columna_columnas.nombre} · {usadas} filas usadas",
        )
        resultado["tabla"] = tabla_matriz() if categorias_fila and categorias_columna else None
        resultado["cifra"] = cifra
        resultado["avisos"] = avisos
        resultado["supuestos"] = supuestos
        resultado["filas_entrada"] = len(tabla.filas)
        resultado["filas_salida"] = len(categorias_fila) + 1 if categorias_fila else 0
        resultado["filas_usadas"] = usadas
        resultado["ausentes"] = ausentes
        resultado["sin_contraste_r"] = sin_contraste_r
        resultado["espera_r"] = sin_contraste_r
        resultado["semilla"] = semilla
        return resultado

    if len(categorias_fila) < 2 or len(categorias_columna) < 2:
        raise ErrorPiezaBanco(
            "No hay cruce que contrastar: hacen falta al menos dos valores "
            f"con datos en cada columna (en «{columna_filas.nombre}» hay "
            f"{len(categorias_fila)} y en «{columna_columnas.nombre}» "
            f"{len(categorias_columna)}). Se enseñan los conteos, sin conclusión.",
            datos=parcial([], {"filas_usadas": usadas}),
        )
    totales_fila = {
        cf: sum(conteos.get((cf, cc), 0) for cc in categorias_columna) for cf in categorias_fila
    }
    totales_columna = {
        cc: sum(conteos.get((cf, cc), 0) for cf in categorias_fila) for cc in categorias_columna
    }
    esperados = {
        (cf, cc): totales_fila[cf] * totales_columna[cc] / usadas
        for cf in categorias_fila
        for cc in categorias_columna
    }
    esperado_minimo = min(esperados.values())
    celdas_pequenas = sum(1 for esperado in esperados.values() if esperado < 5)
    chi_cuadrado = math.fsum(
        (conteos.get(clave, 0) - esperado) ** 2 / esperado for clave, esperado in esperados.items()
    )
    grados = (len(categorias_fila) - 1) * (len(categorias_columna) - 1)
    cramer_v = math.sqrt(
        chi_cuadrado / (usadas * min(len(categorias_fila) - 1, len(categorias_columna) - 1))
    )
    es_2x2 = len(categorias_fila) == 2 and len(categorias_columna) == 2
    if metodo == "auto":
        metodo_efectivo = "fisher" if es_2x2 and esperado_minimo < 5 else "chi_cuadrado"
    else:
        metodo_efectivo = metodo
    simular = (metodo_efectivo == "chi_cuadrado" and esperado_minimo < 5) or (
        metodo_efectivo == "fisher" and not es_2x2
    )
    avisos: list[str] = []
    if celdas_pequenas:
        avisos.append(
            f"Revisa: {celdas_pequenas} de {len(esperados)} celdas esperarían "
            f"menos de 5 filas si no hubiera asociación (la menor, "
            f"{formatear_numero_es(_normalizar(esperado_minimo))}). Por eso "
            + (
                "se usa Fisher, que no depende de esa aproximación."
                if metodo_efectivo == "fisher" and not simular
                else f"el valor p se simula con semilla {semilla} "
                f"(misma semilla y mismos datos, mismo p)."
            )
        )
    if usadas < 20:
        avisos.append(
            f"Ojo: el cruce solo usa {usadas} filas; cualquier asociación "
            "puede ser azar: no saques conclusiones firmes."
        )
    supuestos.append(
        f"Esperado mínimo si no hubiera asociación: "
        f"{formatear_numero_es(_normalizar(esperado_minimo))}; celdas con "
        f"esperado menor que 5: {celdas_pequenas} de {len(esperados)}. "
        f"Chi-cuadrado (sin corrección de Yates): "
        f"{formatear_numero_es(_normalizar(chi_cuadrado))} con {grados} "
        f"{'grado' if grados == 1 else 'grados'} de libertad. "
        f"V de Cramér: {formatear_numero_es(_normalizar(cramer_v))} "
        "(0 = sin asociación en estas filas, 1 = asociación total; "
        "cuánto importa depende del tema, no solo del número)."
    )
    if simular:
        supuestos.append(
            f"El valor p se simula en R con semilla {semilla}: repetir con "
            "la misma semilla y los mismos datos da el mismo p."
        )
    cifra_base: dict[str, Any] = {
        "chi_cuadrado": _normalizar(chi_cuadrado),
        "grados_libertad": grados,
        "cramer_v": _normalizar(cramer_v),
        "esperado_minimo": _normalizar(esperado_minimo),
        "celdas_esperado_menor_5": celdas_pequenas,
        "filas_usadas": usadas,
        "semilla": semilla,
    }
    motor_r = contexto.get("motor_r")
    contingencia_r = getattr(motor_r, "contingencia", None)
    if contingencia_r is None:
        raise ErrorPiezaBanco(
            "Sin contraste: falta R (R no encontrado en este equipo); "
            "los conteos ya están y el resto funciona perfecto sin R.",
            datos=parcial(avisos, cifra_base, sin_contraste_r=True),
        )
    try:
        contraste = contingencia_r(
            tabla,
            columna_filas.nombre,
            columna_columnas.nombre,
            metodo_efectivo,
            simular,
            semilla,
        )
    except ValueError as error:
        mensaje = str(error)
        if "Se enseñan" not in mensaje:
            mensaje += (
                " Se enseñan los conteos y los supuestos ya comprobados; "
                "el resto del banco sigue igual."
            )
        raise ErrorPiezaBanco(
            mensaje, datos=parcial(avisos, cifra_base, sin_contraste_r=True)
        ) from None
    cifra = dict(cifra_base)
    if contraste.get("p_valor") is not None:
        cifra["p_valor"] = _normalizar(float(contraste["p_valor"]))
        nombre_metodo = "Fisher" if metodo_efectivo == "fisher" else "chi-cuadrado"
        supuestos.append(
            f"Contraste {nombre_metodo}"
            + (" con p simulado" if simular else "")
            + f": valor p = {formatear_numero_es(cifra['p_valor'])}. Dice "
            "cuánto encajaría un cruce así si en realidad no hubiera "
            "asociación; no es un veredicto de «real» o «azar» y no mide "
            "cuánto importa la asociación (para eso mira los conteos, los "
            "porcentajes y la V de Cramér)."
        )
    return parcial(avisos, cifra)


def _ejecutar_codigo_editado(pieza: PiezaBanco, entradas: list[dict], contexto: dict) -> dict:
    """Ejecuta el código R tocado de una pieza, aislado a esa pieza.

    Entra una tabla (``datos``) y sale una tabla o resultado
    (``resultado``) por el control estricto de ``r_externo``. Sin R
    queda en espera en ámbar; un error de R se dice en llano y no
    tumba el resto del banco. Las cuentas dicen la verdad: entraron y
    salieron se saben; qué filas usó el código tocado no se sabe y no
    se inventa.
    """
    tabla = _entrada_tabla(entradas, pieza)
    semilla = semilla_de(pieza)
    codigo = codigo_r_editado_de(pieza)
    motor_r = contexto.get("motor_r")
    ejecutar = getattr(motor_r, "ejecutar_codigo_banco", None)
    if ejecutar is None:
        parcial = _resultado_base("tabla", f"código tocado · {pieza.nombre}")
        parcial["codigo_tocado"] = True
        parcial["espera_r"] = True
        parcial["sin_contraste_r"] = True
        parcial["semilla"] = semilla
        parcial["filas_entrada"] = len(tabla.filas)
        parcial["filas_usadas"] = None
        parcial["ausentes"] = None
        parcial["avisos"] = [
            "Esta pieza lleva código R tocado por ti y sin R no se puede "
            "ejecutar. Puedes volver al código generado o instalar R "
            "desde Ajustes y ayuda; el resto funciona perfecto sin R."
        ]
        raise ErrorPiezaBanco(
            "En espera: falta R para ejecutar el código tocado de esta "
            "pieza; el resto funciona perfecto sin R.",
            datos=parcial,
        )
    try:
        salida = ejecutar(tabla, codigo, semilla)
    except ValueError as error:
        parcial = _resultado_base("tabla", f"código tocado · {pieza.nombre}")
        parcial["codigo_tocado"] = True
        parcial["espera_r"] = "R no encontrado" in str(error)
        parcial["sin_contraste_r"] = parcial["espera_r"]
        parcial["semilla"] = semilla
        parcial["filas_entrada"] = len(tabla.filas)
        parcial["filas_usadas"] = None
        parcial["ausentes"] = None
        parcial["avisos"] = [
            "El fallo queda en esta pieza: revisa tu código R, deshaz el "
            "cambio o vuelve al código generado. El resto del banco sigue igual."
        ]
        raise ErrorPiezaBanco(str(error), datos=parcial) from None
    resultado = _resultado_base(
        "tabla", f"código tocado · {len(salida.get('tabla', {}).get('filas') or [])} filas"
    )
    resultado["tabla"] = salida.get("tabla")
    resultado["cifra"] = salida.get("cifra")
    resultado["codigo_tocado"] = True
    resultado["semilla"] = semilla
    resultado["filas_entrada"] = len(tabla.filas)
    resultado["filas_salida"] = len((salida.get("tabla") or {}).get("filas") or [])
    resultado["filas_usadas"] = None
    resultado["ausentes"] = None
    resultado["avisos"] = [
        f"Código tocado por ti, ejecutado con semilla {semilla}: entraron "
        f"{len(tabla.filas)} filas y salieron {resultado['filas_salida']}. "
        "Qué filas usó tu código por dentro no se sabe desde fuera y no "
        "se inventa; míralo en tu código si necesitas esa cuenta."
    ]
    resultado["supuestos"] = [
        "Resultado de código R tocado: la pieza está marcada como tal y "
        "«volver al código generado» siempre está disponible."
    ]
    return resultado


def _ejecutar_grafico(pieza: PiezaBanco, entradas: list[dict]) -> dict:
    tabla = _entrada_tabla(entradas, pieza)
    parametros = pieza.parametros
    tipo_grafico = str(parametros.get("tipo_grafico") or "barras")
    columna_x = _columna_o_error(tabla, str(parametros.get("columna_x") or ""), pieza)
    columna_y = _columna_o_error(tabla, str(parametros.get("columna_y") or ""), pieza)
    pares_y, ausentes_y = _numeros_de(tabla, columna_y)
    puntos: list[dict[str, Any]] = []
    ausentes_x = 0
    malos_x: list[Any] = []
    for fila, numero_y in pares_y:
        valor_x = fila.get(columna_x.nombre)
        if es_vacio(valor_x):
            ausentes_x += 1
            continue
        if tipo_grafico == "dispersion":
            try:
                numero_x = float(convertir(valor_x, "numero"))  # type: ignore[arg-type]
            except ValueError:
                malos_x.append(valor_x)
                continue
            puntos.append({"x": _normalizar(numero_x), "y": _normalizar(numero_y)})
        else:
            puntos.append({"x": etiqueta_grupo(valor_x), "y": _normalizar(numero_y)})
    if malos_x:
        raise ErrorPiezaBanco(
            str(error_valores_que_no_encajan(columna_x.nombre, malos_x, "numero"))
        )
    ausentes = ausentes_y + ausentes_x
    filas_exactas = [
        {columna_x.nombre: punto["x"], columna_y.nombre: punto["y"]} for punto in puntos
    ]
    columnas = (
        Columna(columna_x.nombre, "numero" if tipo_grafico == "dispersion" else "texto"),
        Columna(columna_y.nombre, "numero"),
    )
    resultado = _resultado_base("grafico", f"gráfico de {tipo_grafico} · {len(puntos)} puntos")
    resultado["tabla"] = _tabla_a_dict(Tabla(columnas, filas_exactas))
    resultado["grafico"] = {
        "tipo": tipo_grafico,
        "columna_x": columna_x.nombre,
        "columna_y": columna_y.nombre,
        "puntos": puntos,
    }
    resultado["filas_entrada"] = len(tabla.filas)
    resultado["filas_salida"] = len(puntos)
    resultado["filas_usadas"] = len(puntos)
    resultado["ausentes"] = ausentes
    if ausentes:
        resultado["avisos"].append(
            f"El gráfico dibuja {len(puntos)} de {len(tabla.filas)} filas: "
            f"{ausentes} quedan fuera por valor vacío "
            f"({ausentes_y} sin «{columna_y.nombre}» y {ausentes_x} sin "
            f"«{columna_x.nombre}»). La tabla exacta de al lado lleva solo "
            "los puntos dibujados."
        )
    if not puntos:
        resultado["avisos"].append(
            "No hay puntos que dibujar con estas columnas; revisa la tabla que llega a esta pieza."
        )
    return resultado


_PATRON_HUECO = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")


def _ejecutar_texto(pieza: PiezaBanco, entradas: list[dict]) -> dict:
    parametros = pieza.parametros
    plantilla = str(parametros.get("plantilla") or "")
    huecos = parametros.get("huecos") or []
    cifras: dict[str, dict] = {}
    for entrada in entradas:
        resultado = entrada.get("resultado") or {}
        if isinstance(resultado.get("cifra"), dict):
            cifras[entrada["origen_id"]] = resultado["cifra"]
    valores: dict[str, str] = {}
    for hueco in huecos:
        if not isinstance(hueco, dict):
            continue
        nombre = str(hueco.get("nombre") or "").strip()
        campo = str(hueco.get("campo") or "").strip()
        origen_id = str(hueco.get("origen_id") or "")
        if not nombre or not campo:
            continue
        cifra = cifras.get(origen_id)
        if cifra is None or cifra.get(campo) is None:
            raise ErrorPiezaBanco(
                f"El hueco {{{nombre}}} espera la cifra «{campo}» de la pieza "
                "conectada y todavía no está calculada o no se puede calcular "
                "con estos datos. Revisa esa pieza; el texto no se rellena "
                "con un número inventado."
            )
        valores[nombre] = formatear_numero_es(cifra[campo])
    faltan = [nombre for nombre in _PATRON_HUECO.findall(plantilla) if nombre not in valores]
    if faltan:
        lista = ", ".join("{" + nombre + "}" for nombre in faltan)
        raise ErrorPiezaBanco(
            f"En el texto quedan huecos sin cifra asignada: {lista}. Di qué cifra va en cada hueco."
        )
    texto = _PATRON_HUECO.sub(lambda coincidencia: valores[coincidencia.group(1)], plantilla)
    resultado = _resultado_base("texto", texto[:80])
    resultado["texto"] = texto
    resultado["filas_entrada"] = len(entradas)
    resultado["filas_salida"] = 1
    resultado["filas_usadas"] = len(valores)
    return resultado


def ejecutar_pieza(pieza: PiezaBanco, entradas: list[dict], contexto: dict | None = None) -> dict:
    """Calcula una pieza en el servidor desde sus entradas ya calculadas.

    Args:
        pieza: pieza a calcular (configurada).
        entradas: lista de ``{cable, origen_id, resultado}`` por cable
            de entrada, con el resultado vigente de la pieza origen.
        contexto: para «Elegir tabla», ``tabla_salida`` y
            ``nombre_salida``; para «Comparar grupos», ``motor_r``.

    Returns:
        Resultado serializable con tabla/cifra/gráfico/texto, avisos y
        conteos reconciliados (entraron, usadas, ausentes, salieron).

    Raises:
        ErrorPiezaBanco: si la pieza no se puede calcular, en llano y
            aislado a esta pieza.
    """
    contexto = contexto or {}
    if es_codigo_tocado(pieza):
        return _ejecutar_codigo_editado(pieza, entradas, contexto)
    if pieza.tipo == "elegir_tabla":
        return _ejecutar_elegir(pieza, contexto)
    if pieza.tipo == "filtrar":
        return _ejecutar_filtrar(pieza, entradas)
    if pieza.tipo == "agrupar_resumir":
        return _ejecutar_agrupar(pieza, entradas)
    if pieza.tipo == "descriptivos":
        return _ejecutar_descriptivos(pieza, entradas)
    if pieza.tipo == "frecuencias":
        return _ejecutar_frecuencias(pieza, entradas)
    if pieza.tipo == "comparar_grupos":
        return _ejecutar_comparar(pieza, entradas, contexto)
    if pieza.tipo == "contingencia":
        return _ejecutar_contingencia(pieza, entradas, contexto)
    if pieza.tipo == "grafico":
        return _ejecutar_grafico(pieza, entradas)
    return _ejecutar_texto(pieza, entradas)


def _r_texto(valor: Any) -> str:
    """Texto como literal de R entre comillas dobles, escapado."""
    return json.dumps(str(valor), ensure_ascii=False)


def codigo_r_pieza(pieza: PiezaBanco, nombre_salida: str = "") -> str:
    """Código R vigente de una pieza: el tocado si lo hay, si no el generado.

    Args:
        pieza: pieza cuyo código se enseña.
        nombre_salida: nombre visible de la salida elegida, si aplica.

    Returns:
        El código que manda en la pieza ahora mismo.
    """
    if es_codigo_tocado(pieza, nombre_salida):
        return codigo_r_editado_de(pieza)
    return codigo_r_generado(pieza, nombre_salida)


def codigo_r_generado(pieza: PiezaBanco, nombre_salida: str = "") -> str:
    """Código R generado desde la configuración de la pieza.

    R es el lenguaje del banco: este código es el de la pieza, para
    verlo, tocarlo (donde aplica) y seguir en RStudio. Contrato de
    las piezas editables: entra una tabla en ``datos`` y sale
    ``resultado`` (un data.frame, un vector numérico con nombres o
    ``list(tabla = ..., cifra = ...)``), sin archivos, red ni sistema.

    Args:
        pieza: pieza cuyo código se genera.
        nombre_salida: nombre visible de la salida elegida, si aplica.

    Returns:
        Guion R comentado en llano.
    """
    parametros = pieza.parametros
    editable = pieza.tipo in TIPOS_CODIGO_R_EDITABLE
    cabecera = (
        f"# ETLMaster · banco de construcción · código generado v{VERSION_PLANTILLAS_R}\n"
        f"# Pieza: {pieza.nombre} ({_POR_ID[pieza.tipo]['titulo']})\n"
        "# R base, sin paquetes nuevos. R es el lenguaje del banco: "
        "este código es el de la pieza.\n"
        + (
            "# Puedes tocarlo: entra una tabla en «datos» y debe salir "
            "«resultado»\n# (data.frame, vector numérico con nombres o "
            "list(tabla = ..., cifra = ...)).\n"
            "# Sin archivos, red ni sistema; solo se ejecuta cuando pulsas ejecutar.\n"
            f"set.seed({semilla_de(pieza)})  # semilla visible: lo aleatorio se repite igual\n"
            if editable
            else "# «datos» es la tabla que llega a la pieza.\n"
        )
    )
    if pieza.tipo == "elegir_tabla":
        nombre = nombre_salida or "tu salida"
        cuerpo = (
            f"# Tabla de partida: la salida «{nombre}» ya ejecutada.\n"
            "# Exporta esa salida a CSV y cárgala así:\n"
            f"datos <- read.csv({_r_texto(nombre + '.csv')}, stringsAsFactors = FALSE)\n"
            "resultado <- datos\n"
        )
    elif pieza.tipo == "filtrar":
        columna = str(parametros.get("columna") or "columna")
        operador = str(parametros.get("operador") or "igual")
        valor = str(parametros.get("valor") or "")
        simbolo = {
            "igual": "==",
            "distinto": "!=",
            "mayor": ">",
            "mayor_igual": ">=",
            "menor": "<",
            "menor_igual": "<=",
        }.get(operador)
        referencia = f"datos[[{_r_texto(columna)}]]"
        if operador == "vacio":
            condicion = f'is.na({referencia}) | {referencia} == ""'
        elif operador == "no_vacio":
            condicion = f'!is.na({referencia}) & {referencia} != ""'
        elif operador == "contiene":
            condicion = f"grepl({_r_texto(valor)}, {referencia}, fixed = TRUE, ignore.case = TRUE)"
        else:
            condicion = f"datos[[{_r_texto(columna)}]] {simbolo} {_r_texto(valor)}"
        cuerpo = (
            f"quedan <- {condicion}\n"
            "quedan[is.na(quedan)] <- FALSE  # los vacíos quedan fuera y se cuentan\n"
            "resultado <- datos[quedan, , drop = FALSE]\n"
        )
    elif pieza.tipo == "agrupar_resumir":
        campos = campos_agrupar(pieza) or ["grupo"]
        medida = medida_agrupar(pieza)
        campo = str(parametros.get("campo_medida") or "valor")
        base = str(parametros.get("campo_base") or "base")
        grupo_r = (
            "list(" + ", ".join(f"datos[[{_r_texto(campo_grupo)}]]" for campo_grupo in campos) + ")"
        )
        if medida == "contar":
            cuerpo = f"# Contar filas por grupo.\nresultado <- as.data.frame(table({grupo_r}))\n"
        elif medida in ("porcentaje", "porcentaje_total", "media_ponderada"):
            if medida == "porcentaje":
                calculo = (
                    f"100 * sum(datos[[{_r_texto(campo)}]], na.rm = TRUE) / "
                    f"sum(datos[[{_r_texto(base)}]], na.rm = TRUE)"
                )
            elif medida == "porcentaje_total":
                calculo = (
                    f"100 * sum(datos[[{_r_texto(campo)}]], na.rm = TRUE) / "
                    f"sum(datos[[{_r_texto(campo)}]], na.rm = TRUE)  "
                    "# denominador: total de toda la tabla"
                )
            else:
                calculo = (
                    f"weighted.mean(datos[[{_r_texto(campo)}]], "
                    f"datos[[{_r_texto(base)}]], na.rm = TRUE)"
                )
            cuerpo = (
                f"# {NOMBRES_MEDIDA.get(medida, medida)} por grupo; los "
                "vacíos quedan fuera y se cuentan en la pieza.\n"
                "# Grupo a grupo con split(): el cálculo de cada grupo es\n"
                f"# {calculo}\n"
                "por_grupo <- split(datos, " + grupo_r + ")\n"
                "resultado <- data.frame(grupo = names(por_grupo),\n"
                "  valor = sapply(por_grupo, function(datos) " + calculo + "),\n"
                "  stringsAsFactors = FALSE)\n"
            )
        else:
            funcion = {
                "sumar": "sum",
                "media": "mean",
                "mediana": "median",
                "minimo": "min",
                "maximo": "max",
                "distintos": "function(x) length(unique(x[!is.na(x)]))",
                "primero": "function(x) x[!is.na(x)][1]",
                "ultimo": "function(x) tail(x[!is.na(x)], 1)",
                "percentil_25": "function(x) quantile(x, 0.25, na.rm = TRUE)",
                "percentil_75": "function(x) quantile(x, 0.75, na.rm = TRUE)",
                "percentil_90": "function(x) quantile(x, 0.90, na.rm = TRUE)",
            }.get(medida, "mean")
            cuerpo = (
                f"# {NOMBRES_MEDIDA.get(medida, medida)} por grupo; los "
                "vacíos quedan fuera y se cuentan en la pieza.\n"
                f"resultado <- aggregate(datos[[{_r_texto(campo)}]],\n"
                f"  by = {grupo_r},\n"
                f"  FUN = function(x) ({funcion})(x, na.rm = TRUE))\n"
            )
    elif pieza.tipo == "comparar_grupos":
        grupo = str(parametros.get("columna_grupo") or "grupo")
        valor = str(parametros.get("columna_valor") or "valor")
        grupo_a = str(parametros.get("grupo_a") or "grupo A")
        grupo_b = str(parametros.get("grupo_b") or "grupo B")
        cuerpo = (
            f"a <- datos[[{_r_texto(valor)}]][datos[[{_r_texto(grupo)}]] == {_r_texto(grupo_a)}]\n"
            f"b <- datos[[{_r_texto(valor)}]][datos[[{_r_texto(grupo)}]] == {_r_texto(grupo_b)}]\n"
            "a <- a[!is.na(a)]; b <- b[!is.na(b)]  # ausentes fuera, contados\n"
            "# Supuestos: tamaños, medias, medianas y forma de cada grupo.\n"
            "c(filas_a = length(a), filas_b = length(b),\n"
            "  media_a = mean(a), media_b = mean(b),\n"
            "  mediana_a = median(a), mediana_b = median(b))\n"
            "shapiro.test(a); shapiro.test(b)  # ¿forma de campana?\n"
            "# Contraste principal (Welch, no exige varianzas iguales) y\n"
            "# alternativa sin suponer campana. El valor p no es un veredicto.\n"
            "contraste <- t.test(b, a, var.equal = FALSE)\n"
            "mann <- wilcox.test(b, a)\n"
            "# Tamaño del efecto: d de Cohen y g de Hedges.\n"
            "combinada <- sqrt(((length(a) - 1) * var(a) +\n"
            "  (length(b) - 1) * var(b)) / (length(a) + length(b) - 2))\n"
            "efecto_d <- (mean(b) - mean(a)) / combinada\n"
            "resultado <- list(\n"
            f"  tabla = data.frame(grupo = c({_r_texto(grupo_a)}, {_r_texto(grupo_b)}),\n"
            "    media = c(mean(a), mean(b)), mediana = c(median(a), median(b)),\n"
            "    desviacion = c(sd(a), sd(b)), filas = c(length(a), length(b))),\n"
            "  cifra = c(diferencia = mean(b) - mean(a),\n"
            "    p_valor = contraste$p.value,\n"
            "    p_valor_mann_whitney = mann$p.value,\n"
            "    tamano_efecto_d = efecto_d))\n"
        )
    elif pieza.tipo == "descriptivos":
        valor = str(parametros.get("columna_valor") or "valor")
        grupo = str(parametros.get("columna_grupo") or "").strip()
        if grupo:
            cuerpo = (
                f"valores <- datos[[{_r_texto(valor)}]]\n"
                f"grupos <- datos[[{_r_texto(grupo)}]]\n"
                'grupos[is.na(grupos) | grupos == ""] <- "sin valor"\n'
            )
        else:
            cuerpo = (
                f"valores <- datos[[{_r_texto(valor)}]]\n"
                'grupos <- rep("todas las filas", length(valores))\n'
            )
        cuerpo += (
            "# Descriptivos por grupo; los ausentes se cuentan, no se tiran\n"
            "# en silencio, y los atípicos se cuentan, no se quitan.\n"
            "describir <- function(x) {\n"
            "  ausentes <- sum(is.na(x)); x <- x[!is.na(x)]\n"
            "  if (!length(x)) return(data.frame(filas_usadas = 0,\n"
            "    ausentes = ausentes, media = NA, mediana = NA,\n"
            "    desviacion = NA, minimo = NA, cuartil_1 = NA,\n"
            "    cuartil_3 = NA, maximo = NA, rango_intercuartilico = NA,\n"
            "    atipicos = 0))\n"
            "  q <- quantile(x, probs = c(0.25, 0.75), names = FALSE)\n"
            "  iqr <- q[2] - q[1]\n"
            "  data.frame(filas_usadas = length(x), ausentes = ausentes,\n"
            "    media = mean(x), mediana = median(x), desviacion = sd(x),\n"
            "    minimo = min(x), cuartil_1 = q[1], cuartil_3 = q[2],\n"
            "    maximo = max(x), rango_intercuartilico = iqr,\n"
            "    atipicos = sum(x < q[1] - 1.5 * iqr | x > q[2] + 1.5 * iqr))\n"
            "}\n"
            "resultado <- do.call(rbind, lapply(split(valores, grupos), describir))\n"
            "resultado <- cbind(grupo = rownames(resultado), resultado)\n"
            "rownames(resultado) <- NULL\n"
        )
    elif pieza.tipo == "frecuencias":
        columna = str(parametros.get("columna") or "columna")
        cuerpo = (
            f"valores <- datos[[{_r_texto(columna)}]]\n"
            'ausentes <- sum(is.na(valores) | valores == "")\n'
            'con_valor <- valores[!is.na(valores) & valores != ""]\n'
            "# «porcentaje» reparte solo las filas con valor; el del total\n"
            "# incluye los ausentes, que salen contados como «sin valor».\n"
            "conteos <- sort(table(con_valor), decreasing = TRUE)\n"
            "resultado <- data.frame(valor = names(conteos),\n"
            "  filas = as.integer(conteos),\n"
            "  porcentaje = 100 * as.numeric(conteos) / length(con_valor),\n"
            "  porcentaje_del_total = 100 * as.numeric(conteos) / length(valores),\n"
            "  porcentaje_acumulado = cumsum(100 * as.numeric(conteos) / length(con_valor)),\n"
            "  stringsAsFactors = FALSE)\n"
        )
    elif pieza.tipo == "contingencia":
        filas_c = str(parametros.get("columna_filas") or "filas")
        columnas_c = str(parametros.get("columna_columnas") or "columnas")
        metodo = str(parametros.get("metodo") or "auto")
        cuerpo = (
            f"en_filas <- datos[[{_r_texto(filas_c)}]]\n"
            f"en_columnas <- datos[[{_r_texto(columnas_c)}]]\n"
            'completas <- !is.na(en_filas) & en_filas != "" &\n'
            '  !is.na(en_columnas) & en_columnas != ""  # ausentes fuera, contados\n'
            "cruce <- table(en_filas[completas], en_columnas[completas])\n"
            "# Supuestos: cada fila una observación independiente; esperados\n"
            "# si no hubiera asociación (la regla de 5 avisa, no decide sola).\n"
            "esperados <- outer(rowSums(cruce), colSums(cruce)) / sum(cruce)\n"
            "min(esperados); sum(esperados < 5)\n"
            f"# Método elegido en la pieza: {metodo}. Automático: Fisher en\n"
            "# 2x2 con esperado pequeño; si no, chi-cuadrado (p simulado\n"
            "# con la semilla de arriba si algún esperado es menor que 5).\n"
            "es_2x2 <- nrow(cruce) == 2 && ncol(cruce) == 2\n"
            + (
                'metodo <- if (es_2x2 && min(esperados) < 5) "fisher" else "chi"\n'
                if metodo == "auto"
                else f'metodo <- "{"fisher" if metodo == "fisher" else "chi"}"\n'
            )
            + 'simular <- (metodo == "chi" && min(esperados) < 5) ||\n'
            '  (metodo == "fisher" && !es_2x2)\n'
            'contraste <- if (metodo == "fisher") {\n'
            "  fisher.test(cruce, simulate.p.value = simular, B = 10000)\n"
            "} else {\n"
            "  chisq.test(cruce, correct = FALSE,\n"
            "             simulate.p.value = simular, B = 10000)\n"
            "}\n"
            "chi <- sum((cruce - esperados)^2 / esperados)\n"
            "cramer_v <- sqrt(chi / (sum(cruce) *\n"
            "  min(nrow(cruce) - 1, ncol(cruce) - 1)))\n"
            "# El valor p no es un veredicto: mira conteos y V de Cramér.\n"
            "resultado <- list(\n"
            "  tabla = cbind(categoria = rownames(cruce),\n"
            "                as.data.frame.matrix(cruce)),\n"
            "  cifra = c(p_valor = contraste$p.value, chi_cuadrado = chi,\n"
            "            cramer_v = cramer_v,\n"
            "            esperado_minimo = min(esperados)))\n"
        )
    elif pieza.tipo == "grafico":
        tipo_grafico = str(parametros.get("tipo_grafico") or "barras")
        columna_x = str(parametros.get("columna_x") or "x")
        columna_y = str(parametros.get("columna_y") or "y")
        if tipo_grafico == "barras":
            cuerpo = (
                f"barplot(datos[[{_r_texto(columna_y)}]],\n"
                f"  names.arg = datos[[{_r_texto(columna_x)}]],\n"
                f"  xlab = {_r_texto(columna_x)}, ylab = {_r_texto(columna_y)})\n"
            )
        elif tipo_grafico == "linea":
            cuerpo = (
                f'plot(datos[[{_r_texto(columna_y)}]], type = "l",\n'
                f"  xlab = {_r_texto(columna_x)}, ylab = {_r_texto(columna_y)})\n"
            )
        else:
            cuerpo = (
                f"plot(datos[[{_r_texto(columna_x)}]], datos[[{_r_texto(columna_y)}]],\n"
                f"  xlab = {_r_texto(columna_x)}, ylab = {_r_texto(columna_y)})\n"
            )
    else:  # texto_huecos
        plantilla = str(parametros.get("plantilla") or "subió un {x} %")
        huecos = parametros.get("huecos") or []
        nombres = [
            str(hueco.get("nombre"))
            for hueco in huecos
            if isinstance(hueco, dict) and hueco.get("nombre")
        ] or _PATRON_HUECO.findall(plantilla)
        formato = _PATRON_HUECO.sub("%s", plantilla)
        argumentos = ", ".join(f"cifra_{nombre}" for nombre in nombres) or "cifra_x"
        cuerpo = (
            "# Cada cifra viene de la pieza conectada a su hueco.\n"
            f"texto <- sprintf({_r_texto(formato)}, {argumentos})\n"
            "texto\n"
        )
    return cabecera + cuerpo
