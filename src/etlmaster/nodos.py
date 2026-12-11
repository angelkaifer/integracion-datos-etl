"""Catálogo de acciones del lienzo y ejecución de cada acción.

Semántica de partición: la salida correcta lleva las filas buenas y la de
error las filas con valores que no encajan con los tipos de las columnas de
salida (con las columnas malas marcadas), más los fallos propios de la acción.
Los descartes avisados van en ``descartadas`` con su aviso en lenguaje llano.
"""

import ast
import copy
import math
import re
import unicodedata
from collections.abc import Callable
from decimal import Decimal

from .asistencia import aplicar_deduccion, deducir_desde_ejemplos
from .tipos import TIPOS, Columna, Tabla, Valor, convertir, encaja, es_vacio, nombre_visible_tipo

GRUPOS = ("Limpieza", "Uniones", "Operaciones")


class FilaError:
    """Fila que va a la salida de error, con sus columnas malas y el motivo."""

    def __init__(self, fila: dict, columnas_malas: tuple[str, ...], motivo: str) -> None:
        """Crea la fila de error.

        Args:
            fila: la fila tal cual, nombre→valor (se guarda una copia).
            columnas_malas: columnas con el valor que no encaja.
            motivo: explicación en lenguaje llano.

        Raises:
            TypeError: si la fila no es un diccionario.
            ValueError: si el motivo está vacío.
        """
        if not isinstance(fila, dict):
            raise TypeError("La fila de error debe ser un diccionario nombre→valor.")
        if not isinstance(motivo, str) or not motivo.strip():
            raise ValueError("La fila de error necesita un motivo.")
        self._fila = dict(fila)
        self._columnas_malas = tuple(columnas_malas)
        self._motivo = motivo

    @property
    def fila(self) -> dict:
        """La fila (copia: mutarla no afecta a la fila de error)."""
        return dict(self._fila)

    @property
    def columnas_malas(self) -> tuple[str, ...]:
        """Columnas con el valor que no encaja."""
        return self._columnas_malas

    @property
    def motivo(self) -> str:
        """Explicación en lenguaje llano."""
        return self._motivo

    def __eq__(self, otro: object) -> bool:
        return (
            isinstance(otro, FilaError)
            and self._fila == otro._fila
            and self._columnas_malas == otro._columnas_malas
            and self._motivo == otro._motivo
        )

    def __repr__(self) -> str:
        return f"FilaError(fila={self._fila!r}, columnas_malas={self._columnas_malas!r})"


class ResultadoAccion:
    """Resultado de ejecutar una acción o un nodo."""

    def __init__(
        self,
        tabla: Tabla,
        filas_error: tuple[FilaError, ...] = (),
        avisos: tuple[str, ...] = (),
        descartadas: int = 0,
    ) -> None:
        """Crea el resultado.

        Args:
            tabla: tabla de la salida correcta (filas buenas).
            filas_error: filas de la salida de error.
            avisos: avisos en lenguaje llano.
            descartadas: filas descartadas a propósito (duplicadas, vacías…).

        Raises:
            TypeError: si la tabla no es una ``Tabla``.
            ValueError: si las descartadas son negativas.
        """
        if not isinstance(tabla, Tabla):
            raise TypeError("El resultado necesita una Tabla.")
        if isinstance(descartadas, bool) or not isinstance(descartadas, int):
            raise TypeError("«descartadas» debe ser un número entero.")
        if descartadas < 0:
            raise ValueError("«descartadas» no puede ser negativo.")
        self._tabla = tabla
        self._filas_error = tuple(filas_error)
        self._avisos = tuple(avisos)
        self._descartadas = descartadas

    @property
    def tabla(self) -> Tabla:
        """Tabla de la salida correcta."""
        return self._tabla

    @property
    def filas_error(self) -> tuple[FilaError, ...]:
        """Filas de la salida de error."""
        return self._filas_error

    @property
    def avisos(self) -> tuple[str, ...]:
        """Avisos en lenguaje llano."""
        return self._avisos

    @property
    def descartadas(self) -> int:
        """Filas descartadas a propósito."""
        return self._descartadas

    @property
    def columnas(self) -> tuple[Columna, ...]:
        """Columnas de la tabla resultante."""
        return self._tabla.columnas

    def __repr__(self) -> str:
        return (
            f"ResultadoAccion(filas={len(self._tabla.filas)}, "
            f"filas_error={len(self._filas_error)}, descartadas={self._descartadas})"
        )


def _parametro(
    clave: str,
    etiqueta: str,
    tipo: str,
    *,
    opciones: list[str] | None = None,
    por_defecto: object = None,
    ayuda: str | None = None,
    tipos_columna: list[str] | None = None,
) -> dict:
    """Esquema de un parámetro para el formulario de la interfaz."""
    parametro: dict = {"clave": clave, "etiqueta": etiqueta, "tipo": tipo}
    if opciones is not None:
        parametro["opciones"] = opciones
    if por_defecto is not None:
        parametro["por_defecto"] = por_defecto
    if ayuda is not None:
        parametro["ayuda"] = ayuda
    if tipos_columna is not None:
        parametro["tipos_columna"] = tipos_columna
    return parametro


def _accion(
    id_: str,
    grupo: str,
    nombre: str,
    descripcion: str,
    ejemplo: str,
    icono: str,
    num_entradas: int,
    parametros: list[dict],
) -> dict:
    """Entrada del catálogo de acciones."""
    return {
        "id": id_,
        "grupo": grupo,
        "nombre": nombre,
        "descripcion": descripcion,
        "ejemplo": ejemplo,
        "icono": icono,
        "num_entradas": num_entradas,
        "parametros": parametros,
    }


_CATALOGO: tuple[dict, ...] = (
    # --- Limpieza ---
    _accion(
        "recortar_espacios",
        "Limpieza",
        "Recortar espacios",
        "Quita los espacios de los extremos de los textos.",
        "« Lucía Fernández » pasa a «Lucía Fernández».",
        "✂",
        1,
        [
            _parametro(
                "columna",
                "Columna",
                "columna",
                por_defecto="todas",
                ayuda="Elige «todas» para recortar todas las columnas.",
            )
        ],
    ),
    _accion(
        "mayusculas",
        "Limpieza",
        "Pasar a mayúsculas",
        "Pasa los textos de una columna a mayúsculas.",
        "«web» pasa a «WEB».",
        "AA",
        1,
        [_parametro("columna", "Columna", "columna", tipos_columna=["texto", "email", "url"])],
    ),
    _accion(
        "minusculas",
        "Limpieza",
        "Pasar a minúsculas",
        "Pasa los textos de una columna a minúsculas.",
        "«JUAN@EJEMPLO.COM» pasa a «juan@ejemplo.com».",
        "aa",
        1,
        [_parametro("columna", "Columna", "columna", tipos_columna=["texto", "email", "url"])],
    ),
    _accion(
        "quitar_duplicados",
        "Limpieza",
        "Quitar repetidos",
        "Deja una sola fila de cada grupo de filas repetidas.",
        "La misma compra repetida dos veces queda una sola vez.",
        "⧉",
        1,
        [
            _parametro(
                "columnas",
                "Columnas que definen el duplicado",
                "columnas",
                ayuda="Vacío: se comparan todas las columnas.",
            )
        ],
    ),
    _accion(
        "quitar_filas_vacias",
        "Limpieza",
        "Quitar filas vacías",
        "Quita las filas que no tienen ningún dato.",
        "La fila «,,,,,,» desaparece.",
        "∅",
        1,
        [],
    ),
    _accion(
        "quitar_filas_con_celdas_vacias",
        "Limpieza",
        "Quitar filas con celdas vacías",
        "Quita las filas que tienen alguna celda vacía en las columnas "
        "elegidas. Una celda está vacía si no tiene valor o solo tiene "
        "espacios. A diferencia de «Quitar filas vacías», basta con que "
        "falle una celda, aunque el resto de la fila tenga datos.",
        "La fila de Ana, sin teléfono, desaparece; la de Lucía, completa, se queda.",
        "⌫",
        1,
        [
            _parametro(
                "columnas",
                "Columnas a comprobar",
                "columnas",
                ayuda="Vacío: se comprueban todas las columnas.",
            )
        ],
    ),
    _accion(
        "quitar_filas_con_errores",
        "Limpieza",
        "Quitar filas con errores",
        "Descarta las filas con valores que no encajan con el tipo de su "
        "columna, en vez de mandarlas a la salida de error.",
        "La fila con el importe «NO ES UN NÚMERO» se descarta y se cuenta.",
        "⚠",
        1,
        [],
    ),
    _accion(
        "cambiar_tipo",
        "Limpieza",
        "Cambiar el tipo",
        "Convierte los valores de una columna a otro tipo. Las filas que no "
        "se puedan convertir van a la salida de error.",
        "«05/02/2026» pasa a la fecha «2026-02-05».",
        "⇄",
        1,
        [
            _parametro("columna", "Columna", "columna"),
            _parametro(
                "tipo_nuevo", "Tipo nuevo", "seleccion", opciones=list(TIPOS), por_defecto="texto"
            ),
        ],
    ),
    _accion(
        "rellenar_vacios",
        "Limpieza",
        "Rellenar vacíos",
        "Rellena las celdas vacías de una columna con un valor fijo o con el "
        "valor anterior o siguiente.",
        "El teléfono vacío se rellena con «sin teléfono».",
        "✎",
        1,
        [
            _parametro("columna", "Columna", "columna"),
            _parametro(
                "modo",
                "Cómo rellenar",
                "seleccion",
                opciones=["valor_fijo", "anterior", "siguiente"],
                por_defecto="valor_fijo",
            ),
            _parametro(
                "valor",
                "Valor fijo",
                "texto",
                por_defecto="",
                ayuda="Solo si rellenas con un valor fijo.",
            ),
        ],
    ),
    _accion(
        "quitar_espacios_dobles",
        "Limpieza",
        "Quitar espacios dobles",
        "Deja un solo espacio entre palabras en una columna.",
        "«Ana  Torres» pasa a «Ana Torres».",
        "␣",
        1,
        [_parametro("columna", "Columna", "columna", tipos_columna=["texto", "email", "url"])],
    ),
    _accion(
        "quitar_acentos",
        "Limpieza",
        "Quitar acentos",
        "Quita acentos y diéresis de una columna. La ñ se conserva.",
        "«José» pasa a «Jose» y «niño» se queda «niño».",
        "á",
        1,
        [_parametro("columna", "Columna", "columna", tipos_columna=["texto", "email", "url"])],
    ),
    _accion(
        "buscar_reemplazar",
        "Limpieza",
        "Buscar y reemplazar",
        "Cambia cada aparición de un texto por otro en una columna.",
        "Buscar «S.A.» y poner «SL»: «Acme S.A.» pasa a «Acme SL».",
        "⌕",
        1,
        [
            _parametro("columna", "Columna", "columna", tipos_columna=["texto", "email", "url"]),
            _parametro("buscar", "Buscar", "texto"),
            _parametro("reemplazo", "Reemplazar por", "texto", por_defecto=""),
        ],
    ),
    _accion(
        "eliminar_filas",
        "Limpieza",
        "Eliminar filas",
        "Quita las filas que digas por su número, contando desde 1 en el orden actual.",
        "Eliminar «2, 3» quita la segunda y la tercera fila.",
        "✕",
        1,
        [
            _parametro(
                "filas",
                "Filas a eliminar",
                "texto",
                ayuda="Números de fila separados por comas, por ejemplo: 2, 3.",
            )
        ],
    ),
    _accion(
        "filtrar",
        "Limpieza",
        "Filtrar filas",
        "Se queda solo con las filas que cumplen una condición.",
        "Quedarse solo con las filas de «canal» igual a «web».",
        "⏷",
        1,
        [
            _parametro("columna", "Columna", "columna"),
            _parametro(
                "operador",
                "Condición",
                "seleccion",
                opciones=[
                    {"valor": "igual", "etiqueta": "es igual a"},
                    {"valor": "distinto", "etiqueta": "es distinto de"},
                    {"valor": "contiene", "etiqueta": "contiene"},
                    {"valor": "no_contiene", "etiqueta": "no contiene"},
                    {"valor": "empieza", "etiqueta": "empieza por"},
                    {"valor": "termina", "etiqueta": "termina en"},
                    {"valor": "mayor", "etiqueta": "es mayor que"},
                    {"valor": "menor", "etiqueta": "es menor que"},
                    {"valor": "mayor_igual", "etiqueta": "es mayor o igual que"},
                    {"valor": "menor_igual", "etiqueta": "es menor o igual que"},
                    {"valor": "vacio", "etiqueta": "está vacío"},
                    {"valor": "no_vacio", "etiqueta": "no está vacío"},
                ],
                por_defecto="igual",
            ),
            _parametro(
                "valor",
                "Valor",
                "texto",
                por_defecto="",
                ayuda="No hace falta si la condición es «está vacío» o «no está vacío».",
            ),
        ],
    ),
    # --- Uniones ---
    _accion(
        "unir_tablas",
        "Uniones",
        "Unir dos tablas",
        "Junta dos tablas por una clave común: a cada fila de la principal le "
        "añade los datos de la secundaria que coincidan.",
        "Pedidos con el nombre del cliente, uniendo por el correo.",
        "⇋",
        2,
        [
            _parametro("clave_principal", "Clave en la tabla principal", "columna"),
            _parametro("clave_secundaria", "Clave en la otra tabla", "columna"),
            _parametro(
                "modo",
                "Qué filas se quedan",
                "seleccion",
                opciones=["izquierda", "interior"],
                por_defecto="izquierda",
                ayuda="Izquierda: todas las de la principal. Interior: "
                "solo las que coinciden en las dos.",
            ),
        ],
    ),
    _accion(
        "apilar",
        "Uniones",
        "Apilar dos tablas",
        "Pone las filas de una tabla debajo de las de la otra, uniendo las columnas de las dos.",
        "Las ventas de enero y las de febrero en una sola tabla.",
        "☰",
        2,
        [],
    ),
    _accion(
        "buscar_en_otra",
        "Uniones",
        "Buscar en otra tabla",
        "Busca cada fila en otra tabla por una clave y trae las columnas que "
        "elijas de la primera fila que coincida.",
        "Traer el teléfono del cliente a cada pedido.",
        "⌕",
        2,
        [
            _parametro("clave_principal", "Clave en la tabla principal", "columna"),
            _parametro("clave_secundaria", "Clave en la otra tabla", "columna"),
            _parametro("columnas_a_traer", "Columnas a traer", "columnas"),
        ],
    ),
    # --- Operaciones ---
    _accion(
        "mapear",
        "Operaciones",
        "Mapear a otra tabla",
        "Vuelca las filas de la tabla viajera en el esquema de la tabla receptora, campo a campo.",
        "Pedidos nuevos con los campos de la tabla de pedidos de siempre.",
        "→",
        2,
        [
            _parametro(
                "asignaciones",
                "Asignaciones campo a campo",
                "asignaciones",
                ayuda="Por cada campo receptor: un campo viajero, un valor fijo o vacío.",
            )
        ],
    ),
    _accion(
        "seleccionar_renombrar",
        "Operaciones",
        "Seleccionar y renombrar columnas",
        "Elige qué columnas se quedan, en qué orden y con qué nombre.",
        "nombre|edad|correo pasa a Años|Email|Nombre.",
        "☑",
        1,
        [_parametro("columnas", "Columnas que se quedan", "seleccion_columnas")],
    ),
    _accion(
        "calculadora",
        "Operaciones",
        "Calculadora",
        "Crea una columna nueva calculada con otras columnas entre corchetes.",
        "«[importe] * 1.21» crea el importe con IVA.",
        "ƒx",
        1,
        [
            _parametro(
                "nombre_nueva", "Nombre de la columna nueva", "texto", por_defecto="resultado"
            ),
            _parametro(
                "expresion",
                "Expresión",
                "texto",
                ayuda="Columnas entre corchetes: [importe] * 1.21. "
                "Admite + - * / % ** y paréntesis.",
            ),
        ],
    ),
    _accion(
        "agrupar_resumir",
        "Operaciones",
        "Agrupar y resumir",
        "Agrupa las filas por una o varias columnas y resume cada grupo "
        "contando, sumando, con la media, el mínimo, el máximo o los "
        "valores distintos.",
        "Total de importe por canal de venta.",
        "Σ",
        1,
        [
            _parametro("agrupar", "Agrupar por", "columnas"),
            _parametro(
                "medidas",
                "Medidas",
                "asignaciones",
                ayuda="Cada medida: campo, qué se calcula y nombre de la columna resultante.",
            ),
        ],
    ),
    _accion(
        "ordenar",
        "Operaciones",
        "Ordenar",
        "Ordena las filas por una columna; los vacíos van siempre al final.",
        "Ventas de la más reciente a la más antigua.",
        "⇅",
        1,
        [
            _parametro("columna", "Columna", "columna"),
            _parametro(
                "direccion",
                "Dirección",
                "seleccion",
                opciones=["ascendente", "descendente"],
                por_defecto="ascendente",
            ),
        ],
    ),
    _accion(
        "duplicar_tabla",
        "Operaciones",
        "Duplicar tabla",
        "Copia la tabla tal cual para seguir por una rama independiente.",
        "Una rama para exportar y otra para seguir limpiando.",
        "⧉",
        1,
        [],
    ),
    _accion(
        "anadir_id",
        "Operaciones",
        "Añadir Id",
        "Añade una columna de identificador 1, 2, 3… como primera columna.",
        "Cada fila con su número único empezando en 1.",
        "#",
        1,
        [_parametro("nombre", "Nombre de la columna", "texto", por_defecto="id")],
    ),
    _accion(
        "anadir_numero_fila",
        "Operaciones",
        "Añadir número de fila",
        "Añade el número de fila 1, 2, 3… como última columna.",
        "Para saber en qué posición venía cada fila.",
        "№",
        1,
        [_parametro("nombre", "Nombre de la columna", "texto", por_defecto="nº de fila")],
    ),
    _accion(
        "tomar_muestra",
        "Operaciones",
        "Tomar una muestra",
        "Se queda con las primeras filas, para probar con pocos datos.",
        "Las primeras 100 filas de un archivo grande.",
        "◐",
        1,
        [_parametro("cantidad", "Cuántas filas", "numero", por_defecto=100)],
    ),
    _accion(
        "extraer_anno",
        "Operaciones",
        "Quedarse con el año",
        "De una fecha saca solo el año y lo deja en la misma columna.",
        "«2026-01-05» pasa a 2026.",
        "🗓",
        1,
        [_parametro("columna", "Columna", "columna", tipos_columna=["fecha", "fecha_hora"])],
    ),
    _accion(
        "extraer_mes",
        "Operaciones",
        "Quedarse con el mes",
        "De una fecha saca solo el mes (1 a 12) y lo deja en la misma columna.",
        "«2026-01-05» pasa a 1.",
        "🗓",
        1,
        [_parametro("columna", "Columna", "columna", tipos_columna=["fecha", "fecha_hora"])],
    ),
    _accion(
        "extraer_dia",
        "Operaciones",
        "Quedarse con el día",
        "De una fecha saca solo el día (1 a 31) y lo deja en la misma columna.",
        "«2026-01-05» pasa a 5.",
        "🗓",
        1,
        [_parametro("columna", "Columna", "columna", tipos_columna=["fecha", "fecha_hora"])],
    ),
    _accion(
        "redondear",
        "Operaciones",
        "Redondear",
        "Redondea los números de una columna a tantos decimales como digas.",
        "«25.418» con 2 decimales pasa a 25.42.",
        "≈",
        1,
        [
            _parametro("columna", "Columna", "columna", tipos_columna=["entero", "numero"]),
            _parametro("decimales", "Decimales", "numero", por_defecto=2),
        ],
    ),
    _accion(
        "absoluto",
        "Operaciones",
        "Valor absoluto",
        "Quita el signo a los números de una columna.",
        "«-5» pasa a 5.",
        "|x|",
        1,
        [_parametro("columna", "Columna", "columna", tipos_columna=["entero", "numero"])],
    ),
    _accion(
        "invertir",
        "Operaciones",
        "Invertir sí/no",
        "Cambia sí por no y no por sí en una columna.",
        "«sí» pasa a «no».",
        "⇄",
        1,
        [_parametro("columna", "Columna", "columna", tipos_columna=["si_no"])],
    ),
    _accion(
        "dividir_columna",
        "Operaciones",
        "Dividir una columna en dos",
        "Parte una columna por un separador en dos columnas nuevas. La columna original se queda.",
        "«Ana Torres» por un espacio se parte en «Ana» y «Torres».",
        "A|B",
        1,
        [
            _parametro("columna", "Columna", "columna", tipos_columna=["texto", "email", "url"]),
            _parametro("separador", "Separador", "texto", por_defecto=" "),
            _parametro("nueva_columna_1", "Primera columna nueva", "texto", por_defecto="parte_1"),
            _parametro("nueva_columna_2", "Segunda columna nueva", "texto", por_defecto="parte_2"),
        ],
    ),
    _accion(
        "unir_columnas",
        "Operaciones",
        "Unir dos columnas",
        "Junta dos columnas en una nueva, con un separador entre medias. Las originales se quedan.",
        "«Ana» + « » + «Torres» crea «nombre completo».",
        "A+B",
        1,
        [
            _parametro("columnas", "Columnas a unir (dos)", "columnas"),
            _parametro("separador", "Separador", "texto", por_defecto=" "),
            _parametro("nueva_columna", "Columna nueva", "texto", por_defecto="unidas"),
        ],
    ),
    _accion(
        "columna_por_ejemplos",
        "Operaciones",
        "Columna por ejemplos",
        "Crea una columna nueva a partir de 2 o 3 ejemplos de cómo la quieres: "
        "la app deduce la transformación y la aplica a todas las filas. "
        "Si no puede deducirla con seguridad, lo dice y no inventa nada.",
        "Escribes «LUCÍA FERNÁNDEZ» para la primera fila y deduce poner «nombre» en mayúsculas.",
        "✎",
        1,
        [
            _parametro("nueva_columna", "Nombre de la columna nueva", "texto", por_defecto="nueva"),
            _parametro(
                "ejemplos",
                "Ejemplos",
                "ejemplos",
                ayuda="Qué quieres ver en las primeras filas.",
            ),
        ],
    ),
)

# Subgrupo de cada acción dentro de su grupo, para las columnas del panel
# superior (rediseño fase 5). Solo presentación: no cambia qué hace cada
# acción ni su posición en el catálogo.
_SUBGRUPOS: dict[str, str] = {
    # Limpieza
    "filtrar": "Filas",
    "quitar_duplicados": "Filas",
    "quitar_filas_vacias": "Filas",
    "quitar_filas_con_celdas_vacias": "Filas",
    "quitar_filas_con_errores": "Filas",
    "eliminar_filas": "Filas",
    "cambiar_tipo": "Valores",
    "rellenar_vacios": "Valores",
    "recortar_espacios": "Texto",
    "quitar_espacios_dobles": "Texto",
    "mayusculas": "Texto",
    "minusculas": "Texto",
    "quitar_acentos": "Texto",
    "buscar_reemplazar": "Texto",
    # Uniones
    "unir_tablas": "Tablas",
    "buscar_en_otra": "Tablas",
    "apilar": "Tablas",
    # Operaciones
    "calculadora": "Crear columnas",
    "columna_por_ejemplos": "Crear columnas",
    "extraer_anno": "Crear columnas",
    "extraer_mes": "Crear columnas",
    "extraer_dia": "Crear columnas",
    "redondear": "Crear columnas",
    "absoluto": "Crear columnas",
    "invertir": "Crear columnas",
    "dividir_columna": "Crear columnas",
    "unir_columnas": "Crear columnas",
    "anadir_id": "Crear columnas",
    "anadir_numero_fila": "Crear columnas",
    "seleccionar_renombrar": "Dar forma",
    "mapear": "Dar forma",
    "ordenar": "Dar forma",
    "duplicar_tabla": "Dar forma",
    "tomar_muestra": "Dar forma",
    "agrupar_resumir": "Resumir",
}

# Palabras con las que la gente busca cada acción sin saber su nombre
# (rediseño fase 5): lenguaje de tarea, de Excel y nombres antiguos. El
# buscador del panel superior las usa y dice con cuál ha coincidido.
_SINONIMOS: dict[str, tuple[str, ...]] = {
    "recortar_espacios": ("espacios", "limpiar espacios", "trim"),
    "mayusculas": ("capitalizar", "mayusculas", "titulo"),
    "minusculas": ("capitalizar", "minusculas"),
    "quitar_duplicados": ("duplicados", "repetidos", "unicos"),
    "quitar_filas_vacias": ("filas vacias", "en blanco"),
    "quitar_filas_con_celdas_vacias": ("incompletas", "celdas vacias", "huecos"),
    "quitar_filas_con_errores": ("errores", "apartar errores", "no encajan"),
    "cambiar_tipo": ("convertir", "pasar a numero", "pasar a fecha", "tipo"),
    "rellenar_vacios": ("rellenar huecos", "vacios", "completar"),
    "quitar_espacios_dobles": ("espacios dobles", "limpiar espacios"),
    "quitar_acentos": ("tildes", "acentos", "diacriticos"),
    "buscar_reemplazar": ("sustituir", "reemplazar", "cambiar texto"),
    "eliminar_filas": ("borrar filas", "quitar filas por numero"),
    "filtrar": ("quedarme con", "condicion", "solo las que", "filtro"),
    "unir_tablas": ("cruzar", "join", "relacionar", "unir"),
    "apilar": ("juntar meses", "juntar", "una debajo de otra", "unir"),
    "buscar_en_otra": ("buscarv", "vlookup", "traer", "buscar", "unir"),
    "mapear": ("encajar", "adaptar esquema", "viajera", "receptora"),
    "seleccionar_renombrar": ("renombrar", "elegir columnas", "quitar columnas", "reordenar"),
    "calculadora": ("iva", "calcular", "formula", "porcentaje", "sumar columnas"),
    "agrupar_resumir": ("total por", "sumar por", "resumen", "agrupar", "media por"),
    "ordenar": ("clasificar", "de mayor a menor", "de menor a mayor", "orden"),
    "duplicar_tabla": ("copiar tabla", "rama", "duplicar"),
    "anadir_id": ("identificador", "clave", "id"),
    "anadir_numero_fila": ("numerar", "numero de fila"),
    "tomar_muestra": ("muestra", "probar con pocos", "primeras filas"),
    "extraer_anno": ("año", "fecha", "trimestre"),
    "extraer_mes": ("mes", "fecha", "trimestre"),
    "extraer_dia": ("dia", "fecha"),
    "redondear": ("decimales", "redondeo"),
    "absoluto": ("signo", "positivo"),
    "invertir": ("si no", "invertir", "contrario"),
    "dividir_columna": ("separar", "partir", "dividir"),
    "unir_columnas": ("juntar columnas", "concatenar", "pegar columnas"),
    "columna_por_ejemplos": ("ejemplos", "deducir"),
}

for _accion_catalogo in _CATALOGO:
    _accion_catalogo["subgrupo"] = _SUBGRUPOS.get(_accion_catalogo["id"], "")
    _accion_catalogo["sinonimos"] = list(_SINONIMOS.get(_accion_catalogo["id"], ()))

_POR_ID = {accion["id"]: accion for accion in _CATALOGO}


def catalogo_menu() -> list[dict]:
    """Catálogo agrupado para el menú lateral, en orden de grupos.

    Returns:
        Lista de ``{"grupo": nombre, "acciones": [acción, ...]}`` con los
        grupos Limpieza, Uniones y Operaciones (copias: mutarlas no afecta
        al catálogo).
    """
    return [
        {
            "grupo": grupo,
            "acciones": [copy.deepcopy(accion) for accion in _CATALOGO if accion["grupo"] == grupo],
        }
        for grupo in GRUPOS
    ]


def accion_por_id(id_: str) -> dict:
    """Acción del catálogo por su id.

    Args:
        id_: identificador de la acción.

    Returns:
        Copia del diccionario de la acción.

    Raises:
        ValueError: si la acción no existe, en lenguaje llano.
    """
    accion = _POR_ID.get(id_)
    if accion is None:
        raise ValueError(f"La acción «{id_}» no existe en el menú.")
    return copy.deepcopy(accion)


def existe_accion(id_: object) -> bool:
    """Dice si un id es una acción del catálogo.

    Args:
        id_: identificador a comprobar.

    Returns:
        ``True`` si la acción existe.
    """
    return isinstance(id_, str) and id_ in _POR_ID


# --- Ayudas comunes de ejecución ---


def _columna_existente(tabla: Tabla, nombre: object, papel: str = "columna") -> Columna:
    """Columna pedida en los parámetros, o error llano si no está."""
    if not isinstance(nombre, str) or not nombre.strip():
        raise ValueError(f"Elige la {papel} en los parámetros del nodo.")
    columna = tabla.columna(nombre)
    if columna is None:
        disponibles = ", ".join(f"«{n}»" for n in tabla.nombres()) or "ninguna"
        raise ValueError(
            f"La {papel} «{nombre}» no existe en la tabla. Columnas disponibles: {disponibles}."
        )
    return columna


def _lista_columnas(tabla: Tabla, nombres: object, papel: str) -> list[str]:
    """Lista de nombres de columna validados contra la tabla."""
    if nombres is None:
        return []
    if not isinstance(nombres, list | tuple):
        raise ValueError(f"«{papel}» debe ser una lista de columnas.")
    resultado: list[str] = []
    for nombre in nombres:
        _columna_existente(tabla, nombre, papel)
        if nombre not in resultado:
            resultado.append(nombre)  # type: ignore[arg-type]
    return resultado


def _columnas_malas(tabla: Tabla, fila: dict) -> tuple[str, ...]:
    """Columnas cuyo valor no encaja con el tipo de la columna."""
    return tuple(
        columna.nombre
        for columna in tabla.columnas
        if not encaja(fila.get(columna.nombre), columna.tipo)
    )


def _motivo_tipo(tabla: Tabla, malas: tuple[str, ...]) -> str:
    """Motivo llano para una fila con valores que no encajan."""
    partes = []
    for nombre in malas:
        columna = tabla.columna(nombre)
        tipo = columna.tipo if columna else "texto"
        partes.append(f"«{nombre}» debería ser {nombre_visible_tipo(tipo)}")
    return "Hay valores que no encajan: " + ", ".join(partes) + "."


def particionar(
    tabla: Tabla,
    *,
    errores_previos: tuple[FilaError, ...] = (),
    avisos: tuple[str, ...] = (),
    descartadas: int = 0,
) -> ResultadoAccion:
    """Reparte las filas entre salida correcta y salida de error por tipo.

    Args:
        tabla: tabla candidata con todas las filas.
        errores_previos: fallos propios de la acción, ya apartados.
        avisos: avisos de la acción.
        descartadas: filas descartadas a propósito por la acción.

    Returns:
        Resultado con las filas buenas en la tabla y las malas en
        ``filas_error`` con sus columnas malas marcadas.
    """
    buenas: list[dict] = []
    errores: list[FilaError] = list(errores_previos)
    for fila in tabla.filas:
        malas = _columnas_malas(tabla, fila)
        if malas:
            errores.append(FilaError(fila, malas, _motivo_tipo(tabla, malas)))
        else:
            buenas.append(fila)
    avisos_finales = list(avisos)
    por_tipo = len(errores) - len(errores_previos)
    if por_tipo:
        avisos_finales.append(
            f"{por_tipo} fila ha ido a la salida de error porque hay "
            "valores que no encajan con el tipo de su columna."
            if por_tipo == 1
            else f"{por_tipo} filas han ido a la salida de error porque hay "
            "valores que no encajan con el tipo de su columna."
        )
    return ResultadoAccion(
        tabla.con_filas(buenas), tuple(errores), tuple(avisos_finales), descartadas
    )


def _clave_valor(valor: Valor) -> tuple[str, object]:
    """Clave comparable que distingue 1 de True y de «1»."""
    if isinstance(valor, bool):
        return ("si_no", valor)
    if isinstance(valor, int | float):
        return ("numero", Decimal(str(valor)))
    if valor is None:
        return ("vacio", None)
    return ("texto", valor)


def _clave_union(valor: Valor) -> tuple[str, object] | None:
    """Clave de unión: vacío no coincide con nada; 123 y «123» sí coinciden."""
    if es_vacio(valor):
        return None
    if isinstance(valor, bool):
        return ("si_no", valor)
    if isinstance(valor, int | float):
        return ("numero", Decimal(str(valor)))
    texto = str(valor).strip()
    try:
        numero = convertir(texto, "numero")
    except ValueError:
        return ("texto", texto)
    return ("numero", Decimal(str(numero)))


def _nombre_libre(nombre: str, usados: set[str]) -> str:
    """Nombre sin colisión: añade « (2)», « (3)»… si hace falta."""
    if nombre not in usados:
        return nombre
    contador = 2
    while f"{nombre} ({contador})" in usados:
        contador += 1
    return f"{nombre} ({contador})"


# --- Limpieza ---


def _recortar_espacios(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    tabla = entradas[0]
    pedida = parametros.get("columna", "todas")
    if pedida in (None, "", "todas"):
        nombres = tabla.nombres()
    else:
        nombres = [_columna_existente(tabla, pedida).nombre]
    filas = []
    for fila in tabla.filas:
        nueva = dict(fila)
        for nombre in nombres:
            valor = nueva.get(nombre)
            if isinstance(valor, str):
                nueva[nombre] = valor.strip()
        filas.append(nueva)
    return particionar(tabla.con_filas(filas))


def _cambiar_caso(parametros: dict, entradas: list[Tabla], *, mayusculas: bool) -> ResultadoAccion:
    tabla = entradas[0]
    columna = _columna_existente(tabla, parametros.get("columna"))
    filas = []
    for fila in tabla.filas:
        nueva = dict(fila)
        valor = nueva.get(columna.nombre)
        if isinstance(valor, str):
            nueva[columna.nombre] = valor.upper() if mayusculas else valor.lower()
        filas.append(nueva)
    return particionar(tabla.con_filas(filas))


def _quitar_duplicados(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    tabla = entradas[0]
    nombres = _lista_columnas(tabla, parametros.get("columnas"), "columnas")
    if not nombres:
        nombres = tabla.nombres()
    vistas: set[tuple] = set()
    filas: list[dict] = []
    descartadas = 0
    for fila in tabla.filas:
        clave = tuple(_clave_valor(fila.get(nombre)) for nombre in nombres)
        if clave in vistas:
            descartadas += 1
        else:
            vistas.add(clave)
            filas.append(fila)
    avisos = (
        (
            f"Se han quitado {descartadas} fila repetida."
            if descartadas == 1
            else f"Se han quitado {descartadas} filas repetidas.",
        )
        if descartadas
        else ()
    )
    return particionar(tabla.con_filas(filas), avisos=avisos, descartadas=descartadas)


def _quitar_filas_vacias(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    tabla = entradas[0]
    nombres = tabla.nombres()
    filas = [
        fila for fila in tabla.filas if any(not es_vacio(fila.get(nombre)) for nombre in nombres)
    ]
    descartadas = len(tabla.filas) - len(filas)
    avisos = (
        (
            f"Se ha quitado {descartadas} fila vacía."
            if descartadas == 1
            else f"Se han quitado {descartadas} filas vacías.",
        )
        if descartadas
        else ()
    )
    return particionar(tabla.con_filas(filas), avisos=avisos, descartadas=descartadas)


def _quitar_filas_con_celdas_vacias(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    """Quita las filas con alguna celda vacía en las columnas comprobadas.

    Args:
        parametros: ``columnas`` con las columnas a comprobar; vacío o
            ausente significa todas las columnas de la tabla.
        entradas: lista con la única tabla de entrada.

    Returns:
        Resultado con las filas completas particionadas por tipo, sin
        filas de error propias y con las eliminadas contadas en
        ``descartadas`` y avisadas en lenguaje llano.

    Raises:
        ValueError: si alguna columna pedida no existe en la tabla.
    """
    tabla = entradas[0]
    nombres = _lista_columnas(tabla, parametros.get("columnas"), "columnas a comprobar")
    if not nombres:
        nombres = tabla.nombres()
    filas = [
        fila for fila in tabla.filas if all(not es_vacio(fila.get(nombre)) for nombre in nombres)
    ]
    descartadas = len(tabla.filas) - len(filas)
    avisos = (
        (
            f"Se ha quitado {descartadas} fila con celdas vacías."
            if descartadas == 1
            else f"Se han quitado {descartadas} filas con celdas vacías.",
        )
        if descartadas
        else ()
    )
    return particionar(tabla.con_filas(filas), avisos=avisos, descartadas=descartadas)


def _quitar_filas_con_errores(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    # Excepción a la partición: las filas malas se descartan y se cuentan.
    tabla = entradas[0]
    filas = [fila for fila in tabla.filas if not _columnas_malas(tabla, fila)]
    descartadas = len(tabla.filas) - len(filas)
    avisos = (
        (
            f"Se han descartado {descartadas} filas con valores que no "
            "encajan con el tipo de su columna.",
        )
        if descartadas
        else ()
    )
    return ResultadoAccion(tabla.con_filas(filas), (), avisos, descartadas)


def _cambiar_tipo(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    tabla = entradas[0]
    columna = _columna_existente(tabla, parametros.get("columna"))
    tipo_nuevo = parametros.get("tipo_nuevo")
    if tipo_nuevo not in TIPOS:
        lista = ", ".join(TIPOS)
        raise ValueError(f"Elige el tipo nuevo entre: {lista}.")
    columnas = tuple(
        Columna(c.nombre, tipo_nuevo if c.nombre == columna.nombre else c.tipo)
        for c in tabla.columnas
    )
    filas: list[dict] = []
    errores: list[FilaError] = []
    for fila in tabla.filas:
        try:
            convertida = dict(fila)
            convertida[columna.nombre] = convertir(fila.get(columna.nombre), tipo_nuevo)
        except ValueError as exc:
            errores.append(FilaError(fila, (columna.nombre,), str(exc)))
        else:
            filas.append(convertida)
    return particionar(Tabla(columnas, filas), errores_previos=tuple(errores))


def _rellenar_vacios(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    tabla = entradas[0]
    columna = _columna_existente(tabla, parametros.get("columna"))
    modo = parametros.get("modo", "valor_fijo")
    if modo not in ("valor_fijo", "anterior", "siguiente"):
        raise ValueError(
            "Elige cómo rellenar los huecos: con un valor fijo, "
            "con el valor anterior o con el siguiente."
        )
    filas = tabla.filas
    if modo == "valor_fijo":
        valor_crudo = parametros.get("valor", "")
        try:
            relleno: Valor = convertir(valor_crudo, columna.tipo)
        except ValueError as exc:
            raise ValueError(
                f"El valor fijo no encaja con la columna «{columna.nombre}»: {exc}"
            ) from exc
        for fila in filas:
            if es_vacio(fila.get(columna.nombre)):
                fila[columna.nombre] = relleno
    elif modo == "anterior":
        ultimo: Valor = None
        for fila in filas:
            if es_vacio(fila.get(columna.nombre)):
                if ultimo is not None:
                    fila[columna.nombre] = ultimo
            else:
                ultimo = fila.get(columna.nombre)
    else:
        siguiente: Valor = None
        for fila in reversed(filas):
            if es_vacio(fila.get(columna.nombre)):
                if siguiente is not None:
                    fila[columna.nombre] = siguiente
            else:
                siguiente = fila.get(columna.nombre)
    return particionar(tabla.con_filas(list(filas)))


# --- Uniones ---


def _indice_secundaria(tabla: Tabla, clave: str) -> dict[tuple[str, object], list[dict]]:
    """Índice de la tabla secundaria por su clave de unión."""
    indice: dict[tuple[str, object], list[dict]] = {}
    for fila in tabla.filas:
        clave_union = _clave_union(fila.get(clave))
        if clave_union is not None:
            indice.setdefault(clave_union, []).append(fila)
    return indice


def _unir_tablas(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    principal, secundaria = entradas
    clave_principal = _columna_existente(
        principal, parametros.get("clave_principal"), "clave principal"
    ).nombre
    clave_secundaria = _columna_existente(
        secundaria, parametros.get("clave_secundaria"), "clave de la otra tabla"
    ).nombre
    modo = parametros.get("modo", "izquierda")
    if modo not in ("izquierda", "interior"):
        raise ValueError(
            "Elige qué filas se quedan: todas las de la primera tabla o solo las que coinciden."
        )
    usados = set(principal.nombres())
    traidas: list[tuple[Columna, str]] = []  # (columna secundaria, nombre salida)
    for columna in secundaria.columnas:
        if columna.nombre == clave_secundaria:
            continue
        nombre_salida = _nombre_libre(columna.nombre, usados)
        usados.add(nombre_salida)
        traidas.append((columna, nombre_salida))
    columnas = principal.columnas + tuple(
        Columna(nombre_salida, columna.tipo) for columna, nombre_salida in traidas
    )
    indice = _indice_secundaria(secundaria, clave_secundaria)
    # Claves repetidas en las dos tablas multiplican filas: se estima el
    # resultado antes de generarlo y se para en llano si explota.
    estimadas = 0
    for fila in principal.filas:
        clave_union = _clave_union(fila.get(clave_principal))
        encontradas = indice.get(clave_union, []) if clave_union else []
        estimadas += len(encontradas) if encontradas else (1 if modo == "izquierda" else 0)
        if estimadas > 2_000_000:
            raise ValueError(
                "Esta unión generaría más de 2.000.000 de filas porque la "
                f"clave «{clave_principal}» se repite mucho en las dos "
                "tablas y cada coincidencia crea una fila. Revisa que la "
                "clave sea la correcta o quita antes las filas repetidas "
                "con «Quitar filas repetidas»."
            )
    filas: list[dict] = []
    coincidencias = 0
    for fila in principal.filas:
        clave_union = _clave_union(fila.get(clave_principal))
        encontradas = indice.get(clave_union, []) if clave_union else []
        if encontradas:
            coincidencias += 1
            for otra in encontradas:
                nueva = dict(fila)
                for columna, nombre_salida in traidas:
                    nueva[nombre_salida] = otra.get(columna.nombre)
                filas.append(nueva)
        elif modo == "izquierda":
            nueva = dict(fila)
            for _, nombre_salida in traidas:
                nueva[nombre_salida] = None
            filas.append(nueva)
    avisos: tuple[str, ...] = ()
    if coincidencias == 0 and principal.filas:
        avisos = (
            f"No hemos encontrado coincidencias entre «{clave_principal}» y "
            f"«{clave_secundaria}». Revisa que los valores sean los mismos en "
            "las dos tablas (espacios al final o ceros delante hacen que no "
            "coincidan).",
        )
    return particionar(Tabla(columnas, filas), avisos=avisos)


def _tipo_apilado(tipo_a: str, tipo_b: str) -> str:
    """Tipo resultante al apilar dos columnas con el mismo nombre."""
    if tipo_a == tipo_b:
        return tipo_a
    if {tipo_a, tipo_b} == {"entero", "numero"}:
        return "numero"
    if tipo_a == "texto":
        return tipo_b
    if tipo_b == "texto":
        return tipo_a
    return "texto"


def _apilar(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    primera, segunda = entradas
    columnas: list[Columna] = []
    for tabla in (primera, segunda):
        for columna in tabla.columnas:
            existente = next((c for c in columnas if c.nombre == columna.nombre), None)
            if existente is None:
                columnas.append(columna)
            else:
                fusionada = Columna(columna.nombre, _tipo_apilado(existente.tipo, columna.tipo))
                columnas[columnas.index(existente)] = fusionada
    filas = list(primera.filas) + list(segunda.filas)
    return particionar(Tabla(tuple(columnas), filas))


def _buscar_en_otra(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    principal, secundaria = entradas
    clave_principal = _columna_existente(
        principal, parametros.get("clave_principal"), "clave principal"
    ).nombre
    clave_secundaria = _columna_existente(
        secundaria, parametros.get("clave_secundaria"), "clave de la otra tabla"
    ).nombre
    a_traer = _lista_columnas(secundaria, parametros.get("columnas_a_traer"), "columnas a traer")
    if not a_traer:
        raise ValueError("Elige al menos una columna a traer de la otra tabla.")
    usados = set(principal.nombres())
    traidas: list[tuple[Columna, str]] = []
    for nombre in a_traer:
        columna = secundaria.columna(nombre)
        assert columna is not None  # ya validada en _lista_columnas
        nombre_salida = _nombre_libre(nombre, usados)
        usados.add(nombre_salida)
        traidas.append((columna, nombre_salida))
    columnas = principal.columnas + tuple(
        Columna(nombre_salida, columna.tipo) for columna, nombre_salida in traidas
    )
    indice = _indice_secundaria(secundaria, clave_secundaria)
    filas: list[dict] = []
    sin_coincidencia = 0
    for fila in principal.filas:
        clave_union = _clave_union(fila.get(clave_principal))
        encontradas = indice.get(clave_union, []) if clave_union else []
        nueva = dict(fila)
        if encontradas:
            otra = encontradas[0]  # buscar trae la primera que coincida
            for columna, nombre_salida in traidas:
                nueva[nombre_salida] = otra.get(columna.nombre)
        else:
            sin_coincidencia += 1
            for _, nombre_salida in traidas:
                nueva[nombre_salida] = None
        filas.append(nueva)
    avisos: tuple[str, ...] = ()
    if sin_coincidencia:
        avisos = (
            (
                f"{sin_coincidencia} fila no ha encontrado coincidencia en la "
                "otra tabla; las columnas traídas quedan vacías."
                if sin_coincidencia == 1
                else f"{sin_coincidencia} filas no han encontrado coincidencia en la "
                "otra tabla; las columnas traídas quedan vacías."
            ),
        )
    return particionar(Tabla(columnas, filas), avisos=avisos)


# --- Operaciones ---


def _mapear(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    viajera, receptora = entradas
    asignaciones = parametros.get("asignaciones") or []
    if not isinstance(asignaciones, list | tuple):
        raise ValueError("Revisa la correspondencia de columnas y vuelve a guardarla.")
    por_receptor: dict[str, dict] = {}
    usados_viajeros: set[str] = set()
    for asignacion in asignaciones:
        if not isinstance(asignacion, dict):
            raise ValueError("Revisa la correspondencia de columnas y vuelve a guardarla.")
        receptor = asignacion.get("campo_receptor")
        if not isinstance(receptor, str) or receptora.columna(receptor) is None:
            raise ValueError(
                f"La columna «{receptor}» ya no está en la tabla que recibe. Elige otra."
            )
        if receptor in por_receptor:
            raise ValueError(f"La columna «{receptor}» está rellena dos veces. Deja una sola.")
        origen = asignacion.get("origen", "vacio")
        if origen not in ("campo", "fijo", "vacio"):
            raise ValueError(
                f"Elige de dónde sale «{receptor}»: de una columna, un valor fijo o vacío."
            )
        if origen == "campo":
            campo_viajero = asignacion.get("valor")
            if not isinstance(campo_viajero, str) or viajera.columna(campo_viajero) is None:
                raise ValueError(
                    f"La columna «{campo_viajero}» ya no está en la tabla que viaja. Elige otra."
                )
            usados_viajeros.add(campo_viajero)
        por_receptor[receptor] = asignacion
    filas: list[dict] = []
    for fila in viajera.filas:
        nueva: dict = {}
        for columna in receptora.columnas:
            asignacion = por_receptor.get(columna.nombre)
            if asignacion is None or asignacion.get("origen", "vacio") == "vacio":
                nueva[columna.nombre] = None
            elif asignacion["origen"] == "campo":
                nueva[columna.nombre] = fila.get(asignacion["valor"])
            else:
                nueva[columna.nombre] = asignacion.get("valor")
        filas.append(nueva)
    perdidos = [n for n in viajera.nombres() if n not in usados_viajeros]
    avisos: tuple[str, ...] = ()
    if perdidos:
        lista = ", ".join(f"«{nombre}»" for nombre in perdidos)
        avisos = (
            f"Estas columnas de la tabla que viaja no se usan y se perderán: {lista}. "
            "Si las necesitas, conéctalas antes de seguir.",
        )
    return particionar(Tabla(receptora.columnas, filas), avisos=avisos)


def _seleccionar_renombrar(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    tabla = entradas[0]
    pedidas = parametros.get("columnas") or []
    if not isinstance(pedidas, list | tuple) or not pedidas:
        raise ValueError("Elige al menos una columna que se quede.")
    columnas: list[Columna] = []
    pares: list[tuple[str, str]] = []
    destinos: set[str] = set()
    for pedida in pedidas:
        if not isinstance(pedida, dict):
            raise ValueError("Cada columna elegida debe decir origen y destino.")
        origen = _columna_existente(tabla, pedida.get("origen"), "columna de origen")
        destino_crudo = pedida.get("destino")
        if not isinstance(destino_crudo, str) or not destino_crudo.strip():
            raise ValueError(f"La columna «{origen.nombre}» necesita un nombre nuevo no vacío.")
        destino = destino_crudo.strip()
        if destino in destinos:
            raise ValueError(f"El nombre nuevo «{destino}» está repetido.")
        destinos.add(destino)
        columnas.append(Columna(destino, origen.tipo))
        pares.append((origen.nombre, destino))
    filas = [{destino: fila.get(origen) for origen, destino in pares} for fila in tabla.filas]
    perdidas = [n for n in tabla.nombres() if n not in {o for o, _ in pares}]
    avisos: tuple[str, ...] = ()
    if perdidas:
        lista = ", ".join(f"«{nombre}»" for nombre in perdidas)
        avisos = (f"Estas columnas no se quedan y se perderán: {lista}.",)
    return particionar(Tabla(tuple(columnas), filas), avisos=avisos)


_COLUMNA_EN_EXPRESION_RE = re.compile(r"\[([^\]]+)\]")
_OPERADORES = (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Mod, ast.Pow)


def _validar_expresion(nodo: ast.AST, variables: set[str]) -> None:
    """Solo números, columnas, + - * / % **, paréntesis y signo."""
    if isinstance(nodo, ast.Expression):
        _validar_expresion(nodo.body, variables)
    elif isinstance(nodo, ast.BinOp) and isinstance(nodo.op, _OPERADORES):
        _validar_expresion(nodo.left, variables)
        _validar_expresion(nodo.right, variables)
    elif isinstance(nodo, ast.UnaryOp) and isinstance(nodo.op, ast.UAdd | ast.USub):
        _validar_expresion(nodo.operand, variables)
    elif (
        isinstance(nodo, ast.Name)
        and nodo.id in variables
        or (
            isinstance(nodo, ast.Constant)
            and isinstance(nodo.value, int | float)
            and not isinstance(nodo.value, bool)
        )
    ):
        return
    else:
        raise ValueError(
            "La expresión solo admite números, columnas entre corchetes, + - * / % ** y paréntesis."
        )


def _resultado_acotado(resultado: int | float) -> int | float:
    """Rechaza resultados que no caben en un número normal.

    Args:
        resultado: valor calculado de una operación.

    Returns:
        El mismo valor si es finito y de magnitud razonable.

    Raises:
        OverflowError: si es infinito o supera 10**308 en valor absoluto.
    """
    if isinstance(resultado, float) and not math.isfinite(resultado):
        raise OverflowError("el resultado es demasiado grande")
    if abs(resultado) > 10**308:
        raise OverflowError("el resultado es demasiado grande")
    return resultado


def _evaluar(nodo: ast.AST, valores: dict[str, int | float]) -> int | float:
    """Evalúa la expresión ya validada con los valores de una fila."""
    if isinstance(nodo, ast.Expression):
        return _evaluar(nodo.body, valores)
    if isinstance(nodo, ast.Constant):
        return nodo.value  # type: ignore[return-value]
    if isinstance(nodo, ast.Name):
        return valores[nodo.id]
    if isinstance(nodo, ast.UnaryOp):
        operando = _evaluar(nodo.operand, valores)
        return operando if isinstance(nodo.op, ast.UAdd) else -operando
    if isinstance(nodo, ast.BinOp):
        izquierda = _evaluar(nodo.left, valores)
        derecha = _evaluar(nodo.right, valores)
        if isinstance(nodo.op, ast.Add):
            return _resultado_acotado(izquierda + derecha)
        if isinstance(nodo.op, ast.Sub):
            return _resultado_acotado(izquierda - derecha)
        if isinstance(nodo.op, ast.Mult):
            return _resultado_acotado(izquierda * derecha)
        if isinstance(nodo.op, ast.Div):
            if derecha == 0:
                raise ZeroDivisionError("división por cero")
            return izquierda / derecha
        if isinstance(nodo.op, ast.Mod):
            if derecha == 0:
                raise ZeroDivisionError("resto de dividir por cero")
            return izquierda % derecha
        if isinstance(nodo.op, ast.Pow):
            if abs(derecha) > 1000:
                raise OverflowError("exponente demasiado grande")
            # Potencias anidadas ((10**1000)**1000) crearían enteros con
            # millones de dígitos y colgarían la aplicación: se estima el
            # tamaño antes de calcular y se rechaza lo que no cabe en un
            # número normal.
            if abs(izquierda) > 1 and derecha > 0:
                digitos = derecha * math.log10(abs(izquierda))
                if digitos > 308:
                    raise OverflowError("el resultado es demasiado grande")
            resultado = izquierda**derecha
            if isinstance(resultado, complex):
                raise ValueError("el resultado no es un número real")
            return _resultado_acotado(resultado)
    raise ValueError("Expresión no admitida.")


def _normalizar_numero(numero: int | float) -> int | float:
    """Entero si el decimal no tiene parte fraccionaria (5.0 → 5)."""
    if isinstance(numero, float) and numero.is_integer():
        return int(numero)
    return numero


def _calculadora(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    tabla = entradas[0]
    nombre_crudo = parametros.get("nombre_nueva") or "resultado"
    if not isinstance(nombre_crudo, str) or not nombre_crudo.strip():
        raise ValueError("Pon un nombre a la columna nueva.")
    nombre_nueva = nombre_crudo.strip()
    if tabla.columna(nombre_nueva) is not None:
        raise ValueError(
            f"Ya hay una columna llamada «{nombre_nueva}». Elige otro nombre "
            "para la columna calculada."
        )
    expresion = parametros.get("expresion")
    if not isinstance(expresion, str) or not expresion.strip():
        raise ValueError(
            "Escribe la expresión, con las columnas entre corchetes: [importe] * 1.21."
        )
    columnas_usadas: list[str] = []
    variables: dict[str, str] = {}

    def _sustituir(coincidencia: re.Match) -> str:
        nombre = coincidencia.group(1).strip()
        _columna_existente(tabla, nombre, "columna de la expresión")
        if nombre not in columnas_usadas:
            columnas_usadas.append(nombre)
            variables[f"col{len(columnas_usadas)}"] = nombre
        variable = next(v for v, n in variables.items() if n == nombre)
        return variable

    texto_python = _COLUMNA_EN_EXPRESION_RE.sub(_sustituir, expresion)
    # Coma decimal española: «[importe] * 1,21» vale igual que 1.21.
    texto_python = re.sub(r"(\d),(\d)", r"\1.\2", texto_python)
    if "[" in texto_python or "]" in texto_python:
        raise ValueError("Revisa los corchetes de la expresión: [columna].")
    try:
        arbol = ast.parse(texto_python, mode="eval")
    except SyntaxError as exc:
        raise ValueError("La expresión no se entiende. Ejemplo: [importe] * 1.21.") from exc
    _validar_expresion(arbol, set(variables))
    columnas = tabla.columnas + (Columna(nombre_nueva, "numero"),)
    filas: list[dict] = []
    errores: list[FilaError] = []
    for fila in tabla.filas:
        nueva = dict(fila)
        valores: dict[str, int | float] = {}
        vacio = False
        fallo: str | None = None
        columna_mala: str | None = None
        for variable, nombre in variables.items():
            valor = fila.get(nombre)
            if es_vacio(valor):
                vacio = True
                break
            try:
                convertido = convertir(valor, "numero")
            except ValueError:
                fallo = f"«{nombre}» vale «{valor}» y no es un número."
                columna_mala = nombre
                break
            assert isinstance(convertido, int | float)
            valores[variable] = convertido
        if fallo is not None:
            nueva[nombre_nueva] = None
            errores.append(FilaError(nueva, (columna_mala or nombre_nueva,), fallo))
            continue
        if vacio:
            # Vacío no es error: el resultado queda vacío.
            nueva[nombre_nueva] = None
            filas.append(nueva)
            continue
        try:
            resultado = _evaluar(arbol, valores)
        except (ZeroDivisionError, OverflowError, ValueError) as exc:
            nueva[nombre_nueva] = None
            errores.append(
                FilaError(
                    nueva,
                    (nombre_nueva,),
                    f"No se ha podido calcular «{nombre_nueva}»: {exc}.",
                )
            )
            continue
        nueva[nombre_nueva] = _normalizar_numero(resultado)
        filas.append(nueva)
    return particionar(Tabla(columnas, filas), errores_previos=tuple(errores))


_MEDIDAS = ("contar", "sumar", "media", "minimo", "maximo", "distintos")
_NOMBRE_MEDIDA = {
    "contar": "filas",
    "sumar": "total de {campo}",
    "media": "media de {campo}",
    "minimo": "mínimo de {campo}",
    "maximo": "máximo de {campo}",
    "distintos": "distintos de {campo}",
}


def _agrupar_resumir(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    # Excepción a la partición: agrega; lo no numérico en una medida numérica
    # se ignora con aviso contado.
    tabla = entradas[0]
    agrupar = _lista_columnas(tabla, parametros.get("agrupar"), "columnas de agrupación")
    medidas_crudas = parametros.get("medidas") or []
    if not isinstance(medidas_crudas, list | tuple) or not medidas_crudas:
        raise ValueError("Elige al menos una medida: contar, sumar, media…")
    medidas: list[dict] = []
    nombres_salida = list(agrupar)
    for cruda in medidas_crudas:
        if not isinstance(cruda, dict):
            raise ValueError("Cada medida debe decir campo, medida y nombre.")
        medida = cruda.get("medida")
        if medida not in _MEDIDAS:
            lista = ", ".join(_MEDIDAS)
            raise ValueError(f"La medida debe ser una de estas: {lista}.")
        campo = cruda.get("campo")
        if campo in (None, ""):
            if medida != "contar":
                raise ValueError(f"Para «{medida}» hay que elegir un campo.")
            campo = None
        else:
            _columna_existente(tabla, campo, "campo de la medida")
        nombre_crudo = cruda.get("nombre")
        if isinstance(nombre_crudo, str) and nombre_crudo.strip():
            nombre = nombre_crudo.strip()
        else:
            nombre = _NOMBRE_MEDIDA[medida].format(campo=campo)
        if nombre in nombres_salida:
            raise ValueError(f"El nombre de columna «{nombre}» está repetido.")
        nombres_salida.append(nombre)
        medidas.append({"campo": campo, "medida": medida, "nombre": nombre})
    grupos: dict[tuple, list[dict]] = {}
    orden: list[tuple] = []
    for fila in tabla.filas:
        clave = tuple(_clave_valor(fila.get(nombre)) for nombre in agrupar)
        if clave not in grupos:
            grupos[clave] = []
            orden.append(clave)
        grupos[clave].append(fila)
    if not agrupar and not orden:
        orden = [()]
        grupos[()] = []
    ignorados: set[tuple[int, str]] = set()
    filas: list[dict] = []
    for clave in orden:
        filas_grupo = grupos[clave]
        nueva: dict = {}
        if filas_grupo:
            for nombre in agrupar:
                nueva[nombre] = filas_grupo[0].get(nombre)
        for medida in medidas:
            valor, ignorados_medida = _calcular_medida(medida, filas_grupo, tabla)
            ignorados |= ignorados_medida
            nueva[medida["nombre"]] = valor
        filas.append(nueva)
    columnas = tuple(
        tabla.columna(nombre) or Columna(nombre, "texto") for nombre in agrupar
    ) + tuple(
        Columna(
            medida["nombre"],
            _tipo_medida(tabla, medida),
        )
        for medida in medidas
    )
    avisos: tuple[str, ...] = ()
    if len(ignorados) == 1:
        avisos = ("Se ha ignorado 1 valor no numérico al resumir.",)
    elif ignorados:
        avisos = (f"Se han ignorado {len(ignorados)} valores no numéricos al resumir.",)
    return ResultadoAccion(Tabla(columnas, filas), (), avisos, 0)


def _tipo_medida(tabla: Tabla, medida: dict) -> str:
    """Tipo de la columna resultante de una medida."""
    if medida["medida"] in ("contar", "distintos"):
        return "entero"
    if medida["medida"] in ("minimo", "maximo") and medida["campo"]:
        columna = tabla.columna(medida["campo"])
        if columna is not None and columna.tipo not in ("entero", "numero"):
            return columna.tipo
    return "numero"


def _calcular_medida(
    medida: dict, filas: list[dict], tabla: Tabla
) -> tuple[Valor, set[tuple[int, str]]]:
    """Valor de una medida en un grupo y qué celdas se ignoraron."""
    campo = medida["campo"]
    tipo_medida = medida["medida"]
    if tipo_medida == "contar":
        if campo is None:
            return len(filas), set()
        return sum(1 for fila in filas if not es_vacio(fila.get(campo))), set()
    celdas = [(fila, fila.get(campo)) for fila in filas if not es_vacio(fila.get(campo))]
    valores = [valor for _, valor in celdas]
    if tipo_medida == "distintos":
        return len({_clave_valor(valor) for valor in valores}), set()
    if tipo_medida in ("minimo", "maximo"):
        if not valores:
            return None, set()
        columna = tabla.columna(campo) if campo else None
        if columna is not None and columna.tipo in ("entero", "numero"):
            # Medida numérica: lo no numérico se ignora y se cuenta.
            numeros: list[int | float] = []
            ignorados: set[tuple[int, str]] = set()
            for fila, valor in celdas:
                try:
                    convertido = convertir(valor, "numero")
                except ValueError:
                    ignorados.add((id(fila), campo or ""))
                else:
                    assert isinstance(convertido, int | float)
                    numeros.append(convertido)
            if not numeros:
                return None, ignorados
            elegido = min(numeros) if tipo_medida == "minimo" else max(numeros)
            return _normalizar_numero(elegido), ignorados
        # Fechas y textos ISO se ordenan bien como texto.
        textos = [str(valor) for valor in valores]
        elegido_texto = min(textos) if tipo_medida == "minimo" else max(textos)
        return valores[textos.index(elegido_texto)], set()
    # sumar y media
    numeros: list[int | float] = []
    ignorados: set[tuple[int, str]] = set()
    for fila, valor in celdas:
        try:
            convertido = convertir(valor, "numero")
        except ValueError:
            ignorados.add((id(fila), campo or ""))
        else:
            assert isinstance(convertido, int | float)
            numeros.append(convertido)
    if not numeros:
        return None, ignorados
    total = sum(numeros)
    if tipo_medida == "sumar":
        return _normalizar_numero(total), ignorados
    return _normalizar_numero(total / len(numeros)), ignorados


def _clave_orden(valor: Valor, tipo: str) -> tuple[int, Decimal, str]:
    """Clave de ordenación comparable según el tipo de la columna."""
    cero = Decimal(0)
    if tipo in ("entero", "numero"):
        try:
            convertido = convertir(valor, "numero")
        except ValueError:
            return (1, cero, str(valor).casefold())
        assert isinstance(convertido, int | float)
        return (0, Decimal(str(convertido)), "")
    if tipo in ("fecha", "fecha_hora", "hora"):
        try:
            convertido_texto = convertir(valor, tipo)
        except ValueError:
            return (1, cero, str(valor).casefold())
        return (0, cero, str(convertido_texto))
    if isinstance(valor, bool):
        return (0, Decimal(int(valor)), "")
    if isinstance(valor, int | float):
        try:
            return (0, Decimal(str(valor)), "")
        except Exception:
            return (1, cero, str(valor).casefold())
    return (1, cero, str(valor).casefold())


def _ordenar(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    tabla = entradas[0]
    columna = _columna_existente(tabla, parametros.get("columna"))
    direccion = parametros.get("direccion", "ascendente")
    if direccion not in ("ascendente", "descendente"):
        raise ValueError("Elige la dirección: «ascendente» o «descendente».")
    con_valor = [f for f in tabla.filas if not es_vacio(f.get(columna.nombre))]
    vacias = [f for f in tabla.filas if es_vacio(f.get(columna.nombre))]
    # Claves heterogéneas (número frente a texto) se comparan por categoría.
    ordenadas = sorted(
        con_valor,
        key=lambda fila: _clave_orden(fila.get(columna.nombre), columna.tipo),
        reverse=direccion == "descendente",
    )
    return particionar(tabla.con_filas(ordenadas + vacias))


def _duplicar_tabla(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    return particionar(entradas[0].con_filas(list(entradas[0].filas)))


def _anadir_columna_numerada(
    parametros: dict,
    entradas: list[Tabla],
    *,
    por_defecto: str,
    primera: bool,
    papel: str,
) -> ResultadoAccion:
    tabla = entradas[0]
    nombre_crudo = parametros.get("nombre") or por_defecto
    if not isinstance(nombre_crudo, str) or not nombre_crudo.strip():
        raise ValueError(f"Pon un nombre a la columna de {papel}.")
    nombre = nombre_crudo.strip()
    if tabla.columna(nombre) is not None:
        raise ValueError(
            f"Ya hay una columna llamada «{nombre}». Elige otro nombre para la columna de {papel}."
        )
    columna_nueva = Columna(nombre, "entero")
    columnas = (columna_nueva,) + tabla.columnas if primera else tabla.columnas + (columna_nueva,)
    filas = []
    for indice, fila in enumerate(tabla.filas, start=1):
        nueva = dict(fila)
        nueva[nombre] = indice
        filas.append(nueva)
    return particionar(Tabla(columnas, filas))


def _tomar_muestra(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    tabla = entradas[0]
    cantidad_cruda = parametros.get("cantidad", 100)
    if isinstance(cantidad_cruda, bool) or not isinstance(cantidad_cruda, int | float | str):
        raise ValueError("La cantidad de la muestra debe ser un número entero.")
    try:
        cantidad = convertir(cantidad_cruda, "entero")
    except ValueError as exc:
        raise ValueError("La cantidad de la muestra debe ser un número entero.") from exc
    assert isinstance(cantidad, int)
    if cantidad < 0:
        raise ValueError("La cantidad de la muestra no puede ser negativa.")
    filas = list(tabla.filas[:cantidad])
    descartadas = len(tabla.filas) - len(filas)
    avisos: tuple[str, ...] = ()
    if descartadas:
        avisos = (
            f"Se han quedado fuera {descartadas} filas; la muestra son las primeras {len(filas)}.",
        )
    return particionar(tabla.con_filas(filas), avisos=avisos, descartadas=descartadas)


def _transformar_columna(parametros, entradas, funcion, *, tipo_resultado=None):
    """Aplica una función valor→valor a una columna y particiona por tipo."""
    tabla = entradas[0]
    columna = _columna_existente(tabla, parametros.get("columna"))
    columnas = tuple(
        Columna(c.nombre, tipo_resultado or c.tipo) if c.nombre == columna.nombre else c
        for c in tabla.columnas
    )
    filas = []
    errores: list[FilaError] = []
    for fila in tabla.filas:
        nueva = dict(fila)
        valor = fila.get(columna.nombre)
        if not es_vacio(valor):
            try:
                nueva[columna.nombre] = funcion(valor)
            except ValueError as exc:
                errores.append(FilaError(fila, (columna.nombre,), str(exc)))
                continue
        filas.append(nueva)
    return particionar(Tabla(columnas, filas), errores_previos=tuple(errores))


def _quitar_espacios_dobles(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    return _transformar_columna(
        parametros,
        entradas,
        lambda v: re.sub(r"\s+", " ", v) if isinstance(v, str) else v,
    )


def _sin_acentos(texto: str) -> str:
    """Quita acentos y diéresis conservando la ñ como letra distinta."""
    protegido = texto.replace("ñ", "\ue000").replace("Ñ", "\ue001")
    descompuesto = unicodedata.normalize("NFD", protegido)
    limpio = "".join(c for c in descompuesto if not unicodedata.combining(c))
    return limpio.replace("\ue000", "ñ").replace("\ue001", "Ñ")


def _quitar_acentos(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    return _transformar_columna(
        parametros,
        entradas,
        lambda v: _sin_acentos(v) if isinstance(v, str) else v,
        tipo_resultado="texto",
    )


def _buscar_reemplazar(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    buscar = parametros.get("buscar")
    if not isinstance(buscar, str) or buscar == "":
        raise ValueError("Escribe el texto que quieres buscar.")
    reemplazo = parametros.get("reemplazo") or ""
    if not isinstance(reemplazo, str):
        raise ValueError("El texto de reemplazo debe ser texto.")
    return _transformar_columna(
        parametros,
        entradas,
        lambda v: v.replace(buscar, reemplazo) if isinstance(v, str) else v,
    )


def _eliminar_filas(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    tabla = entradas[0]
    crudas = parametros.get("filas")
    numeros: list[int] = []
    if isinstance(crudas, str):
        partes = [parte.strip() for parte in crudas.split(",") if parte.strip()]
    elif isinstance(crudas, list | tuple):
        partes = list(crudas)
    else:
        partes = []
    for parte in partes:
        try:
            numero = convertir(parte, "entero")
        except ValueError as exc:
            raise ValueError(
                f"«{parte}» no es un número de fila. Escribe números separados por comas."
            ) from exc
        assert isinstance(numero, int)
        if numero < 1 or numero > len(tabla.filas):
            raise ValueError(
                f"La fila {numero} no existe: la tabla tiene {len(tabla.filas)} filas."
            )
        if numero not in numeros:
            numeros.append(numero)
    if not numeros:
        raise ValueError("Escribe al menos un número de fila para eliminar.")
    quitar = set(numeros)
    filas = [fila for i, fila in enumerate(tabla.filas, 1) if i not in quitar]
    avisos = (f"Se han eliminado {len(numeros)} filas marcadas.",)
    return particionar(tabla.con_filas(filas), avisos=avisos, descartadas=len(numeros))


def _comparable(valor: Valor, tipo: str) -> object:
    """Valor comparable según el tipo de columna, o ValueError llano."""
    if tipo in ("entero", "numero"):
        return convertir(valor, "numero")
    if tipo in ("fecha", "fecha_hora", "hora"):
        return convertir(valor, tipo)
    if tipo == "si_no":
        return convertir(valor, "si_no")
    return str(valor).strip().casefold()


def _filtrar(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    tabla = entradas[0]
    columna = _columna_existente(tabla, parametros.get("columna"))
    operador = parametros.get("operador") or "igual"
    operadores = {
        "igual",
        "distinto",
        "contiene",
        "no_contiene",
        "empieza",
        "termina",
        "mayor",
        "menor",
        "mayor_igual",
        "menor_igual",
        "vacio",
        "no_vacio",
    }
    if operador not in operadores:
        raise ValueError("Elige una condición de filtro válida.")
    valor_crudo = parametros.get("valor")
    if operador not in ("vacio", "no_vacio") and es_vacio(valor_crudo):
        raise ValueError("Escribe el valor con el que comparar, o elige «está vacío».")
    esperado = None
    if operador not in ("vacio", "no_vacio", "contiene", "no_contiene", "empieza", "termina"):
        try:
            esperado = _comparable(valor_crudo, columna.tipo)
        except ValueError as exc:
            raise ValueError(
                f"El valor «{valor_crudo}» no encaja con el tipo «{columna.tipo}» "
                f"de la columna «{columna.nombre}»."
            ) from exc
    filas: list[dict] = []
    errores: list[FilaError] = []
    descartadas = 0
    for fila in tabla.filas:
        valor = fila.get(columna.nombre)
        if operador == "vacio":
            cumple = es_vacio(valor)
        elif operador == "no_vacio":
            cumple = not es_vacio(valor)
        elif es_vacio(valor):
            cumple = False
        elif not encaja(valor, columna.tipo):
            errores.append(
                FilaError(fila, (columna.nombre,), _motivo_tipo(tabla, (columna.nombre,)))
            )
            continue
        elif operador in ("contiene", "no_contiene", "empieza", "termina"):
            texto = str(valor).casefold()
            buscado = str(valor_crudo).strip().casefold()
            cumple = {
                "contiene": buscado in texto,
                "no_contiene": buscado not in texto,
                "empieza": texto.startswith(buscado),
                "termina": texto.endswith(buscado),
            }[operador]
        else:
            actual = _comparable(valor, columna.tipo)
            cumple = {
                "igual": actual == esperado,
                "distinto": actual != esperado,
                "mayor": actual > esperado,  # type: ignore[operator]
                "menor": actual < esperado,  # type: ignore[operator]
                "mayor_igual": actual >= esperado,  # type: ignore[operator]
                "menor_igual": actual <= esperado,  # type: ignore[operator]
            }[operador]
        if cumple:
            filas.append(fila)
        else:
            descartadas += 1
    avisos = (f"El filtro ha dejado fuera {descartadas} filas.",) if descartadas else ()
    return particionar(
        tabla.con_filas(filas),
        errores_previos=tuple(errores),
        avisos=avisos,
        descartadas=descartadas,
    )


def _extraer_parte_fecha(parametros: dict, entradas: list[Tabla], parte: str) -> ResultadoAccion:
    def extraer(valor: Valor) -> int:
        convertido = convertir(valor, "fecha")
        assert isinstance(convertido, str)
        anio, mes, dia = (int(trozo) for trozo in convertido.split("-"))
        return {"anno": anio, "mes": mes, "dia": dia}[parte]

    return _transformar_columna(parametros, entradas, extraer, tipo_resultado="entero")


def _numero_parametro(parametros: dict, clave: str, por_defecto: int) -> int:
    """Entero de un parámetro numérico, con error llano si no encaja."""
    crudo = parametros.get(clave, por_defecto)
    try:
        numero = convertir(crudo, "entero")
    except ValueError as exc:
        raise ValueError(f"«{clave}» debe ser un número entero.") from exc
    assert isinstance(numero, int)
    return numero


def _redondear(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    decimales = _numero_parametro(parametros, "decimales", 2)
    if decimales < 0 or decimales > 10:
        raise ValueError("Los decimales deben estar entre 0 y 10.")

    def redondear(valor: Valor) -> int | float:
        numero = convertir(valor, "numero")
        assert isinstance(numero, int | float)
        return _normalizar_numero(round(numero, decimales))

    return _transformar_columna(parametros, entradas, redondear, tipo_resultado="numero")


def _absoluto(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    def absoluto(valor: Valor) -> int | float:
        numero = convertir(valor, "numero")
        assert isinstance(numero, int | float)
        return _normalizar_numero(abs(numero))

    return _transformar_columna(parametros, entradas, absoluto, tipo_resultado="numero")


def _invertir(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    def invertir(valor: Valor) -> bool:
        convertido = convertir(valor, "si_no")
        assert isinstance(convertido, bool)
        return not convertido

    return _transformar_columna(parametros, entradas, invertir, tipo_resultado="si_no")


def _nombre_nueva_columna(tabla: Tabla, crudo: object, papel: str) -> str:
    """Nombre válido y libre para una columna nueva."""
    if not isinstance(crudo, str) or not crudo.strip():
        raise ValueError(f"Pon un nombre a la {papel}.")
    nombre = crudo.strip()
    if tabla.columna(nombre) is not None:
        raise ValueError(f"Ya hay una columna llamada «{nombre}». Elige otro nombre.")
    return nombre


def _dividir_columna(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    tabla = entradas[0]
    columna = _columna_existente(tabla, parametros.get("columna"))
    separador = parametros.get("separador")
    if separador is None:
        separador = " "
    if not isinstance(separador, str) or separador == "":
        raise ValueError("Escribe el separador por el que partir la columna.")
    primera = _nombre_nueva_columna(
        tabla, parametros.get("nueva_columna_1"), "primera columna nueva"
    )
    segunda = _nombre_nueva_columna(
        tabla, parametros.get("nueva_columna_2"), "segunda columna nueva"
    )
    if primera == segunda:
        raise ValueError("Las dos columnas nuevas deben llamarse distinto.")
    columnas = tabla.columnas + (Columna(primera, "texto"), Columna(segunda, "texto"))
    filas = []
    for fila in tabla.filas:
        nueva = dict(fila)
        valor = fila.get(columna.nombre)
        if es_vacio(valor):
            nueva[primera] = None
            nueva[segunda] = None
        else:
            texto = str(valor)
            if separador in texto:
                parte1, parte2 = texto.split(separador, 1)
            else:
                parte1, parte2 = texto, None
            nueva[primera] = parte1
            nueva[segunda] = parte2
        filas.append(nueva)
    return particionar(Tabla(columnas, filas))


def _unir_columnas(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    tabla = entradas[0]
    nombres = _lista_columnas(tabla, parametros.get("columnas"), "columnas a unir")
    if len(nombres) != 2:
        raise ValueError("Elige exactamente dos columnas para unir.")
    separador = parametros.get("separador")
    if separador is None:
        separador = " "
    if not isinstance(separador, str):
        raise ValueError("El separador debe ser texto.")
    nueva_nombre = _nombre_nueva_columna(tabla, parametros.get("nueva_columna"), "columna nueva")
    columnas = tabla.columnas + (Columna(nueva_nombre, "texto"),)
    filas = []
    for fila in tabla.filas:
        nueva = dict(fila)
        partes = ["" if es_vacio(fila.get(nombre)) else str(fila.get(nombre)) for nombre in nombres]
        nueva[nueva_nombre] = separador.join(partes) if any(partes) else None
        filas.append(nueva)
    return particionar(Tabla(columnas, filas))


def _columna_por_ejemplos(parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    tabla = entradas[0]
    nueva_nombre = _nombre_nueva_columna(tabla, parametros.get("nueva_columna"), "columna nueva")
    ejemplos = parametros.get("ejemplos") or []
    if not isinstance(ejemplos, list | tuple) or not ejemplos:
        raise ValueError("Escribe 2 o 3 ejemplos de cómo quieres la columna nueva.")
    deduccion = deducir_desde_ejemplos(tabla.nombres(), list(tabla.filas), list(ejemplos))
    if deduccion is None:
        raise ValueError(
            "Con esos ejemplos no he podido deducir la transformación: prueba con "
            "otros ejemplos, por ejemplo escribiendo el valor completo de otra columna."
        )
    tipo = "entero" if deduccion["accion"] in ("anno", "mes", "dia") else "texto"
    columnas = tabla.columnas + (Columna(nueva_nombre, tipo),)
    filas = []
    for fila in tabla.filas:
        nueva = dict(fila)
        nueva[nueva_nombre] = aplicar_deduccion(deduccion, fila)
        filas.append(nueva)
    avisos = (f"Columna deducida de los ejemplos: {deduccion['descripcion']}.",)
    return particionar(Tabla(columnas, filas), avisos=avisos)


_EJECUTORES: dict[str, Callable[[dict, list[Tabla]], ResultadoAccion]] = {
    "recortar_espacios": _recortar_espacios,
    "mayusculas": lambda p, e: _cambiar_caso(p, e, mayusculas=True),
    "minusculas": lambda p, e: _cambiar_caso(p, e, mayusculas=False),
    "quitar_duplicados": _quitar_duplicados,
    "quitar_filas_vacias": _quitar_filas_vacias,
    "quitar_filas_con_celdas_vacias": _quitar_filas_con_celdas_vacias,
    "quitar_filas_con_errores": _quitar_filas_con_errores,
    "cambiar_tipo": _cambiar_tipo,
    "rellenar_vacios": _rellenar_vacios,
    "unir_tablas": _unir_tablas,
    "apilar": _apilar,
    "buscar_en_otra": _buscar_en_otra,
    "mapear": _mapear,
    "seleccionar_renombrar": _seleccionar_renombrar,
    "calculadora": _calculadora,
    "agrupar_resumir": _agrupar_resumir,
    "ordenar": _ordenar,
    "duplicar_tabla": _duplicar_tabla,
    "anadir_id": lambda p, e: _anadir_columna_numerada(
        p, e, por_defecto="id", primera=True, papel="identificador"
    ),
    "anadir_numero_fila": lambda p, e: _anadir_columna_numerada(
        p, e, por_defecto="nº de fila", primera=False, papel="número de fila"
    ),
    "tomar_muestra": _tomar_muestra,
    "quitar_espacios_dobles": _quitar_espacios_dobles,
    "quitar_acentos": _quitar_acentos,
    "buscar_reemplazar": _buscar_reemplazar,
    "eliminar_filas": _eliminar_filas,
    "filtrar": _filtrar,
    "extraer_anno": lambda p, e: _extraer_parte_fecha(p, e, "anno"),
    "extraer_mes": lambda p, e: _extraer_parte_fecha(p, e, "mes"),
    "extraer_dia": lambda p, e: _extraer_parte_fecha(p, e, "dia"),
    "redondear": _redondear,
    "absoluto": _absoluto,
    "invertir": _invertir,
    "dividir_columna": _dividir_columna,
    "unir_columnas": _unir_columnas,
    "columna_por_ejemplos": _columna_por_ejemplos,
}


def ejecutar_accion(accion_id: str, parametros: dict, entradas: list[Tabla]) -> ResultadoAccion:
    """Ejecuta una acción del catálogo sobre sus tablas de entrada.

    Args:
        accion_id: id de la acción.
        parametros: parámetros según el esquema del catálogo.
        entradas: tablas de entrada (1 o 2 según la acción; en las de dos,
            la principal primero y la secundaria después).

    Returns:
        Resultado con la tabla buena, las filas de error, los avisos y las
        descartadas. Salvo en uniones, apilar y agrupar, se cumple
        entrada = buenas + error + descartadas.

    Raises:
        ValueError: si la acción no existe, faltan entradas o los parámetros
            no encajan (columna inexistente, nombre repetido…), en lenguaje
            llano.
        TypeError: si los parámetros no son un diccionario o una entrada no
            es una ``Tabla``.
    """
    accion = accion_por_id(accion_id)
    if not isinstance(parametros, dict):
        raise TypeError("Los parámetros deben ser un diccionario.")
    if len(entradas) < accion["num_entradas"]:
        raise ValueError(
            f"La acción «{accion['nombre']}» necesita {accion['num_entradas']} tabla(s) de entrada."
        )
    for entrada in entradas[: accion["num_entradas"]]:
        if not isinstance(entrada, Tabla):
            raise TypeError("Cada entrada debe ser una Tabla.")
    return _EJECUTORES[accion_id](parametros, list(entradas))
