"""Entidades del dominio: proyecto, fuente, carga, nodo, conexión, salida e informe.

Dominio puro: sin FastAPI, SQLAlchemy ni formatos de archivo. Las propiedades
validan con ``validaciones.py`` y el constructor asigna ``self.x = x``.
"""

import re
from dataclasses import dataclass, field
from datetime import datetime

from .programacion import Horario
from .tipos import TIPOS, Columna, Tabla
from .validaciones import (
    validar_booleano,
    validar_decimal,
    validar_diccionario,
    validar_en_opciones,
    validar_entero,
    validar_fecha_hora,
    validar_texto,
    validar_texto_opcional,
    validar_tupla,
)

_NOMBRE_SALIDA_DEFECTO = re.compile(r"^Salida \d+$")


def es_nombre_salida_por_defecto(nombre: object) -> bool:
    """Dice si un nombre es el «Salida N» que pone la aplicación sola.

    Args:
        nombre: nombre a comprobar.

    Returns:
        ``True`` si es «Salida» seguido de un número, sin más.
    """
    return isinstance(nombre, str) and bool(_NOMBRE_SALIDA_DEFECTO.match(nombre.strip()))


__all__ = [
    "TIPOS",
    "Carga",
    "Columna",
    "Conexion",
    "CopiaInforme",
    "Ejecucion",
    "Fuente",
    "Informe",
    "Programacion",
    "DestinoCarpeta",
    "FORMATOS_DESTINO_CARPETA",
    "EjecucionProgramada",
    "CableBanco",
    "ComponenteBanco",
    "Nodo",
    "PiezaBanco",
    "Proyecto",
    "ResultadoPiezaBanco",
    "ResultadoPaso",
    "Salida",
    "Tabla",
]

# Formatos de archivo que se pueden subir como fuente (0.9.2); el .gz
# sobre texto se guarda con su extensión compuesta («csv.gz»).
_FORMATOS_TEXTO_GZ = (
    "csv",
    "tsv",
    "txt",
    "dat",
    "json",
    "jsonl",
    "ndjson",
    "xml",
    "yaml",
    "yml",
    "html",
    "htm",
    "bc3",
    "eiac",
    "sepa",
)
TIPOS_ARCHIVO = (
    "csv",
    "tsv",
    "txt",
    "dat",
    "json",
    "jsonl",
    "ndjson",
    "xml",
    "xlsx",
    "xlsm",
    "xls",
    "ods",
    "yaml",
    "yml",
    "html",
    "htm",
    "avro",
    "bc3",
    "eiac",
    "sepa",
    "sqlite",
    "db",
    "sqlite3",
    "zip",
    "parquet",
    "feather",
    "arrow",
    "orc",
    "gz",
    *(f"{formato}.gz" for formato in _FORMATOS_TEXTO_GZ),
)
TIPOS_FUENTE = ("archivo", "base_datos", "api", "url", "sheets", "foto")
# Las filas cuyos valores no encajan en el tipo de su columna no pasan
# a la salida, sin excepción: la salida lleva solo filas buenas y las
# demás se descargan aparte con su motivo o se corrigen en Trabajo.
TIPOS_NODO = ("fuente", "accion", "salida", "repetir")
# «entrada_N» y «salida_caja» son los puertos declarados de una caja
# «Repetir por cada…»: ninguna otra conexión cruza su pared.
SALIDAS_CONEXION = (
    "correcta",
    "error",
    "entrada_0",
    "entrada_1",
    "entrada_2",
    "entrada_3",
    "salida_caja",
)
MEDIDAS_INFORME = (
    "contar",
    "sumar",
    "media",
    "minimo",
    "maximo",
    "distintos",
    "primero",
    "ultimo",
    "mediana",
    "percentil_25",
    "percentil_75",
    "percentil_90",
    "media_ponderada",
    "porcentaje",
    "porcentaje_total",
)
# Todos los formatos que la tarjeta de informe ofrece y que los
# escritores de formatos.py saben escribir de verdad, más el PDF
# (copia para entregar) y base_datos. Si un formato se ofrece en la
# interfaz, tiene que estar aquí o la copia siempre fallaría.
FORMATOS_COPIA = (
    "pdf",
    "csv",
    "xlsx",
    "ods",
    "json",
    "xml",
    "tsv",
    "jsonl",
    "yaml",
    "html",
    "sqlite",
    "avro",
    "parquet",
    "feather",
    "orc",
    "base_datos",
)
# «pieza» (0.10.43): tarjeta enviada desde el banco de construcción.
# Su fuente es una pieza de análisis, no una salida; exactamente una
# de las dos fuentes, nunca ambas ni ninguna.
TIPOS_INFORME = ("informe", "estadistica", "r", "pieza")
ESTADOS_EJECUCION = (
    "ejecutando",
    "completada",
    "completada_con_errores",
    "detenida",
    "error",
)
ESTADOS_RESULTADO_PASO = ("completado", "error", "omitido", "sin_conectar")
# Programación automática (0.10.55): una programación repite la
# ejecución completa del proyecto a su hora del sistema (0.10.62);
# cada vez que
# toca (o se prueba con «Ejecutar ahora») queda una ejecución
# programada con su resultado en llano. «omitida» es honesta: tocaba
# y no se ejecutó (aplicación cerrada, proyecto archivado o ya se
# estaba ejecutando), nunca se finge que sí.
ESTADOS_EJECUCION_PROGRAMADA = (
    "en_curso",
    "terminada",
    "terminada_con_errores",
    "con_error",
    "omitida",
)
ORIGENES_EJECUCION_PROGRAMADA = ("programada", "ahora")
# G2.2 (D1 +carpeta): tras la pasada buena, el resultado de una
# salida se deja en una carpeta declarada como archivo fechado que
# nunca pisa el anterior. Formatos de F5: datos CSV/Excel o HTML
# congelado; personales ocultos por defecto como en F5 e incluirlos
# solo por decisión expresa declarada en la programación. Nunca
# correo (D10).
FORMATOS_DESTINO_CARPETA = ("csv", "xlsx", "html")
# Banco de construcción de resultados (0.10.42): grafo propio, distinto
# del grafo ETL. Las piezas producen tabla, cifra, gráfico o texto por
# puertos tipados; el catálogo completo vive como datos en banco.py.
TIPOS_PIEZA_BANCO = (
    "elegir_tabla",
    "filtrar",
    "agrupar_resumir",
    "descriptivos",
    "frecuencias",
    "palabras_repetidas",
    "curva_roc",
    "comparar_grupos",
    "contingencia",
    "correlacion",
    "regresion",
    "serie_temporal",
    "mi_codigo_r",
    "grafico_investigacion",
    "grafico",
    "texto_huecos",
    # Fase 2: piezas, variantes y comodines declarados.
    "mixtos",
    "mediacion",
    "clustering",
    "arbol_decision",
    "pca",
    "mide_bien",
    "supervivencia",
    "control_proceso",
    "benford",
    "muestra_auditoria",
    "meta_analisis",
    "red_relaciones",
    "variante_anova",
    "variante_pareadas",
    "variante_una_muestra",
    "variante_tost",
    "variante_ancova",
    "variante_manova",
    "variante_logistica",
    "variante_poisson",
    "variante_moderacion",
    "variante_random_forest",
    "variante_icc",
    "variante_bland_altman",
    "variante_binomial",
    "variante_ab",
    "variante_mcnemar",
    "variante_intervalo_proporcion",
    "variante_arima",
    "variante_potencia",
    "comodin_factorial",
    "comodin_bayes",
    "comodin_mapa",
)
TIPOS_PUERTO_BANCO = ("tabla", "cifra", "grafico", "texto")
ESTADOS_PIEZA_BANCO = ("sin_configurar", "al_dia", "desactualizada", "error")


class Proyecto:
    """Proyecto de trabajo con sus fuentes, lienzo, salidas e informes."""

    def __init__(
        self,
        id: str,
        nombre: str,
        creado_en: datetime,
        descripcion: str = "",
        archivado: bool = False,
        eliminado_en: datetime | None = None,
    ) -> None:
        """Crea el proyecto.

        Args:
            id: identificador único.
            nombre: nombre visible, no vacío.
            creado_en: marca de tiempo UTC con zona horaria.
            descripcion: descripción breve opcional de una línea.
            archivado: si está archivado (fuera de la lista principal).
            eliminado_en: cuándo pasó a la papelera; ``None`` si está vivo.

        Raises:
            TypeError: si algún valor no es del tipo esperado.
            ValueError: si el nombre está vacío o la fecha no lleva zona.
        """
        self.id = id
        self.nombre = nombre
        self.creado_en = creado_en
        self.descripcion = descripcion
        self.archivado = archivado
        self.eliminado_en = eliminado_en

    @property
    def id(self) -> str:
        """Identificador único."""
        return self._id

    @id.setter
    def id(self, valor: str) -> None:
        self._id = validar_texto(valor, "id")

    @property
    def nombre(self) -> str:
        """Nombre visible."""
        return self._nombre

    @nombre.setter
    def nombre(self, valor: str) -> None:
        self._nombre = validar_texto(valor, "nombre del proyecto")

    @property
    def creado_en(self) -> datetime:
        """Cuándo se creó (UTC)."""
        return self._creado_en

    @creado_en.setter
    def creado_en(self, valor: datetime) -> None:
        self._creado_en = validar_fecha_hora(valor, "creado_en")

    @property
    def descripcion(self) -> str:
        """Descripción breve opcional."""
        return self._descripcion

    @descripcion.setter
    def descripcion(self, valor: str) -> None:
        if not isinstance(valor, str):
            raise TypeError("descripcion debe ser texto")
        self._descripcion = " ".join(valor.split())[:300]

    @property
    def archivado(self) -> bool:
        """Si el proyecto está archivado."""
        return self._archivado

    @archivado.setter
    def archivado(self, valor: bool) -> None:
        self._archivado = validar_booleano(valor, "archivado")

    @property
    def eliminado_en(self) -> datetime | None:
        """Cuándo pasó a la papelera, o ``None`` si está vivo."""
        return self._eliminado_en

    @eliminado_en.setter
    def eliminado_en(self, valor: datetime | None) -> None:
        self._eliminado_en = None if valor is None else validar_fecha_hora(valor, "eliminado_en")

    def __eq__(self, otro: object) -> bool:
        return isinstance(otro, Proyecto) and self._id == otro._id

    def __hash__(self) -> int:
        return hash(self._id)

    def __repr__(self) -> str:
        return f"Proyecto(id={self._id!r}, nombre={self._nombre!r})"


class Fuente:
    """Datos traídos tal cual: origen, identidad, huella y columnas.

    El origen puede ser un archivo subido, una tabla de base de datos, una
    API web, la dirección web de un archivo, una hoja de Google Sheets
    o una foto congelada de una salida (inmutable).
    La identidad es la clave de duplicados de ese origen (misma conexión y
    tabla, misma dirección, misma hoja y pestaña) y el detalle guarda solo
    datos no secretos de la conexión: nunca contraseñas ni claves.
    """

    def __init__(
        self,
        id: str,
        proyecto_id: str,
        nombre: str,
        tipo_archivo: str,
        huella_sha256: str,
        columnas: tuple[Columna, ...],
        creado_en: datetime,
        origen: str = "archivo",
        identidad: str = "",
        detalle: dict | None = None,
    ) -> None:
        """Crea la fuente.

        Args:
            id: identificador único.
            proyecto_id: proyecto al que pertenece.
            nombre: nombre del archivo.
            tipo_archivo: extensión del archivo subido (ver ``TIPOS_ARCHIVO``).
            huella_sha256: huella del contenido, para detectar duplicados.
            columnas: columnas con su tipo detectado (solo avisa).
            creado_en: marca de tiempo UTC con zona horaria.
            origen: ``archivo``, ``base_datos``, ``api``, ``url``,
                ``sheets`` o ``foto``.
            identidad: clave de duplicados del origen; vacía en archivos,
                que se comparan por nombre y huella.
            detalle: datos no secretos de la conexión (tipo de base de
                datos, servidor, tabla, dirección, hoja y pestaña).

        Raises:
            TypeError: si algún valor no es del tipo esperado.
            ValueError: si el tipo de archivo no se admite o falta un texto.
        """
        self.id = id
        self.proyecto_id = proyecto_id
        self.nombre = nombre
        self.tipo_archivo = tipo_archivo
        self.huella_sha256 = huella_sha256
        self.columnas = columnas
        self.creado_en = creado_en
        self.origen = origen
        self.identidad = identidad
        self.detalle = detalle if detalle is not None else {}

    @property
    def id(self) -> str:
        """Identificador único."""
        return self._id

    @id.setter
    def id(self, valor: str) -> None:
        self._id = validar_texto(valor, "id")

    @property
    def proyecto_id(self) -> str:
        """Proyecto al que pertenece."""
        return self._proyecto_id

    @proyecto_id.setter
    def proyecto_id(self, valor: str) -> None:
        self._proyecto_id = validar_texto(valor, "proyecto_id")

    @property
    def nombre(self) -> str:
        """Nombre del archivo."""
        return self._nombre

    @nombre.setter
    def nombre(self, valor: str) -> None:
        self._nombre = validar_texto(valor, "nombre de la fuente")

    @property
    def tipo_archivo(self) -> str:
        """Tipo de archivo: extensión admitida (ver ``TIPOS_ARCHIVO``)."""
        return self._tipo_archivo

    @tipo_archivo.setter
    def tipo_archivo(self, valor: str) -> None:
        self._tipo_archivo = validar_en_opciones(
            valor, "tipo de archivo", (*TIPOS_ARCHIVO, *TIPOS_FUENTE[1:])
        )

    @property
    def huella_sha256(self) -> str:
        """Huella del contenido."""
        return self._huella_sha256

    @huella_sha256.setter
    def huella_sha256(self, valor: str) -> None:
        self._huella_sha256 = validar_texto(valor, "huella_sha256")

    @property
    def columnas(self) -> tuple[Columna, ...]:
        """Columnas con su tipo detectado."""
        return self._columnas

    @columnas.setter
    def columnas(self, valor: tuple[Columna, ...]) -> None:
        self._columnas = validar_tupla(valor, "columnas", tipo_elemento=Columna)

    @property
    def creado_en(self) -> datetime:
        """Cuándo se trajo (UTC)."""
        return self._creado_en

    @creado_en.setter
    def creado_en(self, valor: datetime) -> None:
        self._creado_en = validar_fecha_hora(valor, "creado_en")

    @property
    def descripcion(self) -> str:
        """Descripción breve opcional."""
        return self._descripcion

    @descripcion.setter
    def descripcion(self, valor: str) -> None:
        if not isinstance(valor, str):
            raise TypeError("descripcion debe ser texto")
        self._descripcion = " ".join(valor.split())[:300]

    @property
    def archivado(self) -> bool:
        """Si el proyecto está archivado."""
        return self._archivado

    @archivado.setter
    def archivado(self, valor: bool) -> None:
        self._archivado = validar_booleano(valor, "archivado")

    @property
    def eliminado_en(self) -> datetime | None:
        """Cuándo pasó a la papelera, o ``None`` si está vivo."""
        return self._eliminado_en

    @eliminado_en.setter
    def eliminado_en(self, valor: datetime | None) -> None:
        self._eliminado_en = None if valor is None else validar_fecha_hora(valor, "eliminado_en")

    @property
    def origen(self) -> str:
        """Origen: archivo, base_datos, api, url, sheets o foto."""
        return self._origen

    @origen.setter
    def origen(self, valor: str) -> None:
        self._origen = validar_en_opciones(valor, "origen de la fuente", TIPOS_FUENTE)

    @property
    def identidad(self) -> str:
        """Clave de duplicados del origen (sin secretos)."""
        return self._identidad

    @identidad.setter
    def identidad(self, valor: str) -> None:
        if not isinstance(valor, str):
            raise TypeError(f"identidad: se esperaba un texto, recibido {type(valor).__name__}")
        self._identidad = valor

    @property
    def detalle(self) -> dict:
        """Datos no secretos de la conexión, como copia."""
        return dict(self._detalle)

    @detalle.setter
    def detalle(self, valor: dict) -> None:
        self._detalle = dict(validar_diccionario(valor, "detalle de la fuente"))

    def __eq__(self, otro: object) -> bool:
        return isinstance(otro, Fuente) and self._id == otro._id

    def __hash__(self) -> int:
        return hash(self._id)

    def __repr__(self) -> str:
        return f"Fuente(id={self._id!r}, nombre={self._nombre!r})"


class Carga:
    """Una carga de una fuente: el archivo original, con su historial."""

    def __init__(
        self,
        id: str,
        fuente_id: str,
        fecha: datetime,
        num_filas: int,
        aviso_total: int,
    ) -> None:
        """Crea la carga.

        Args:
            id: identificador único.
            fuente_id: fuente cargada.
            fecha: cuándo se cargó (UTC).
            num_filas: filas cargadas tal cual.
            aviso_total: valores que no encajan con el tipo detectado.

        Raises:
            TypeError: si algún valor no es del tipo esperado.
            ValueError: si un conteo es negativo o la fecha no lleva zona.
        """
        self.id = id
        self.fuente_id = fuente_id
        self.fecha = fecha
        self.num_filas = num_filas
        self.aviso_total = aviso_total

    @property
    def id(self) -> str:
        """Identificador único."""
        return self._id

    @id.setter
    def id(self, valor: str) -> None:
        self._id = validar_texto(valor, "id")

    @property
    def fuente_id(self) -> str:
        """Fuente cargada."""
        return self._fuente_id

    @fuente_id.setter
    def fuente_id(self, valor: str) -> None:
        self._fuente_id = validar_texto(valor, "fuente_id")

    @property
    def fecha(self) -> datetime:
        """Cuándo se cargó (UTC)."""
        return self._fecha

    @fecha.setter
    def fecha(self, valor: datetime) -> None:
        self._fecha = validar_fecha_hora(valor, "fecha")

    @property
    def num_filas(self) -> int:
        """Filas cargadas tal cual."""
        return self._num_filas

    @num_filas.setter
    def num_filas(self, valor: int) -> None:
        self._num_filas = validar_entero(valor, "num_filas", minimo=0)

    @property
    def aviso_total(self) -> int:
        """Valores que no encajan con el tipo detectado."""
        return self._aviso_total

    @aviso_total.setter
    def aviso_total(self, valor: int) -> None:
        self._aviso_total = validar_entero(valor, "aviso_total", minimo=0)

    def __eq__(self, otro: object) -> bool:
        return isinstance(otro, Carga) and self._id == otro._id

    def __hash__(self) -> int:
        return hash(self._id)

    def __repr__(self) -> str:
        return f"Carga(id={self._id!r}, fuente_id={self._fuente_id!r})"


class Nodo:
    """Nodo del lienzo: fuente, acción o salida, con su posición."""

    def __init__(
        self,
        id: str,
        proyecto_id: str,
        tipo: str,
        accion: str | None,
        fuente_id: str | None,
        nombre: str,
        parametros: dict,
        x: float,
        y: float,
        padre_id: str | None = None,
        nombre_propio: bool | None = None,
    ) -> None:
        """Crea el nodo.

        Args:
            id: identificador único.
            proyecto_id: proyecto al que pertenece.
            tipo: ``fuente``, ``accion``, ``salida`` o ``repetir``.
            padre_id: caja «Repetir por cada…» que lo contiene, si vive
                dentro de una; None en el lienzo principal.
            accion: id de la acción del catálogo si es de acción; si no, None.
            fuente_id: fuente que representa si es de fuente; si no, None.
            nombre: nombre visible, no vacío.
            parametros: parámetros de la acción (se guarda una copia).
            x: posición horizontal en el lienzo.
            y: posición vertical en el lienzo.
            nombre_propio: ``True`` si la persona puso el nombre (en una
                salida se respeta tal cual); ``False`` si es el «Salida N»
                por defecto y la salida se presenta con el nombre de su
                origen. ``None`` (datos antiguos) se deduce del nombre:
                «Salida N» es por defecto y cualquier otro, propio.

        Raises:
            TypeError: si algún valor no es del tipo esperado.
            ValueError: si el tipo no existe o falta un texto obligatorio.
        """
        self.id = id
        self.proyecto_id = proyecto_id
        self.tipo = tipo
        self.accion = accion
        self.fuente_id = fuente_id
        self.nombre = nombre
        self.parametros = parametros
        self.x = x
        self.y = y
        self.padre_id = padre_id
        self.nombre_propio = (
            not es_nombre_salida_por_defecto(nombre) if nombre_propio is None else nombre_propio
        )

    @property
    def id(self) -> str:
        """Identificador único."""
        return self._id

    @id.setter
    def id(self, valor: str) -> None:
        self._id = validar_texto(valor, "id")

    @property
    def proyecto_id(self) -> str:
        """Proyecto al que pertenece."""
        return self._proyecto_id

    @proyecto_id.setter
    def proyecto_id(self, valor: str) -> None:
        self._proyecto_id = validar_texto(valor, "proyecto_id")

    @property
    def tipo(self) -> str:
        """Tipo de nodo: fuente, accion o salida."""
        return self._tipo

    @tipo.setter
    def tipo(self, valor: str) -> None:
        self._tipo = validar_en_opciones(valor, "tipo de nodo", TIPOS_NODO)

    @property
    def accion(self) -> str | None:
        """Acción del catálogo, si es nodo de acción."""
        return self._accion

    @accion.setter
    def accion(self, valor: str | None) -> None:
        self._accion = validar_texto_opcional(valor, "accion")

    @property
    def fuente_id(self) -> str | None:
        """Fuente que representa, si es nodo de fuente."""
        return self._fuente_id

    @fuente_id.setter
    def fuente_id(self, valor: str | None) -> None:
        self._fuente_id = validar_texto_opcional(valor, "fuente_id")

    @property
    def nombre(self) -> str:
        """Nombre visible."""
        return self._nombre

    @nombre.setter
    def nombre(self, valor: str) -> None:
        self._nombre = validar_texto(valor, "nombre del nodo")

    @property
    def parametros(self) -> dict:
        """Parámetros de la acción (copia: mutarla no afecta al nodo)."""
        return dict(self._parametros)

    @parametros.setter
    def parametros(self, valor: dict) -> None:
        self._parametros = validar_diccionario(valor, "parametros")

    @property
    def x(self) -> float:
        """Posición horizontal en el lienzo."""
        return self._x

    @x.setter
    def x(self, valor: float) -> None:
        self._x = validar_decimal(valor, "x")

    @property
    def y(self) -> float:
        """Posición vertical en el lienzo."""
        return self._y

    @y.setter
    def y(self, valor: float) -> None:
        self._y = validar_decimal(valor, "y")

    @property
    def padre_id(self) -> str | None:
        """Caja que lo contiene, si vive dentro de una repetición."""
        return self._padre_id

    @padre_id.setter
    def padre_id(self, valor: str | None) -> None:
        self._padre_id = validar_texto_opcional(valor, "padre_id")

    @property
    def nombre_propio(self) -> bool:
        """Si la persona puso el nombre o es el de por defecto."""
        return self._nombre_propio

    @nombre_propio.setter
    def nombre_propio(self, valor: bool) -> None:
        self._nombre_propio = validar_booleano(valor, "nombre_propio")

    def __eq__(self, otro: object) -> bool:
        return isinstance(otro, Nodo) and self._id == otro._id

    def __hash__(self) -> int:
        return hash(self._id)

    def __repr__(self) -> str:
        return f"Nodo(id={self._id!r}, tipo={self._tipo!r}, nombre={self._nombre!r})"


class Conexion:
    """Conexión entre nodos: qué salida del origen entra por qué puerto."""

    def __init__(
        self,
        id: str,
        proyecto_id: str,
        origen_id: str,
        destino_id: str,
        salida: str,
        puerto: int,
    ) -> None:
        """Crea la conexión.

        Args:
            id: identificador único.
            proyecto_id: proyecto al que pertenece.
            origen_id: nodo del que sale.
            destino_id: nodo al que llega.
            salida: ``correcta`` (filas buenas) o ``error`` (filas con errores).
            puerto: entrada del destino: 0 principal, 1 secundaria y siguientes
                al apilar varias tablas (hasta 11).

        Raises:
            TypeError: si algún valor no es del tipo esperado.
            ValueError: si la salida no existe o el puerto sale de 0 a 11.
        """
        self.id = id
        self.proyecto_id = proyecto_id
        self.origen_id = origen_id
        self.destino_id = destino_id
        self.salida = salida
        self.puerto = puerto

    @property
    def id(self) -> str:
        """Identificador único."""
        return self._id

    @id.setter
    def id(self, valor: str) -> None:
        self._id = validar_texto(valor, "id")

    @property
    def proyecto_id(self) -> str:
        """Proyecto al que pertenece."""
        return self._proyecto_id

    @proyecto_id.setter
    def proyecto_id(self, valor: str) -> None:
        self._proyecto_id = validar_texto(valor, "proyecto_id")

    @property
    def origen_id(self) -> str:
        """Nodo del que sale."""
        return self._origen_id

    @origen_id.setter
    def origen_id(self, valor: str) -> None:
        self._origen_id = validar_texto(valor, "origen_id")

    @property
    def destino_id(self) -> str:
        """Nodo al que llega."""
        return self._destino_id

    @destino_id.setter
    def destino_id(self, valor: str) -> None:
        self._destino_id = validar_texto(valor, "destino_id")

    @property
    def salida(self) -> str:
        """Salida conectada: correcta o error."""
        return self._salida

    @salida.setter
    def salida(self, valor: str) -> None:
        self._salida = validar_en_opciones(valor, "salida de la conexión", SALIDAS_CONEXION)

    @property
    def puerto(self) -> int:
        """Entrada del destino: 0 principal, 1 secundaria, hasta 11 apilando."""
        return self._puerto

    @puerto.setter
    def puerto(self, valor: int) -> None:
        self._puerto = validar_entero(valor, "puerto", minimo=0, maximo=11)

    def __eq__(self, otro: object) -> bool:
        return isinstance(otro, Conexion) and self._id == otro._id

    def __hash__(self) -> int:
        return hash(self._id)

    def __repr__(self) -> str:
        return (
            f"Conexion(id={self._id!r}, origen_id={self._origen_id!r}, "
            f"destino_id={self._destino_id!r}, salida={self._salida!r})"
        )


class Salida:
    """Salida guardada: nombre y esquema resultante de un nodo salida.

    La salida lleva solo filas buenas: las que traen algún valor que no
    encaja en el tipo de su columna no pasan, sin opción de incluirlas.
    """

    def __init__(
        self,
        id: str,
        proyecto_id: str,
        nodo_id: str,
        nombre: str,
        esquema: tuple[Columna, ...],
        nombre_propio: bool | None = None,
    ) -> None:
        """Crea la salida.

        Args:
            id: identificador único.
            proyecto_id: proyecto al que pertenece.
            nodo_id: nodo salida del que nace.
            nombre: nombre guardado del nodo salida, no vacío.
            esquema: columnas resultantes (puede estar vacío hasta ejecutar).
            nombre_propio: ``True`` si la persona renombró la salida y ese
                nombre manda en todas partes; ``False`` si sigue el
                «Salida N» por defecto y se presenta con el nombre de su
                origen. ``None`` (datos antiguos) se deduce del nombre.

        Raises:
            TypeError: si algún valor no es del tipo esperado.
            ValueError: si falta un texto obligatorio.
        """
        self.id = id
        self.proyecto_id = proyecto_id
        self.nodo_id = nodo_id
        self.nombre = nombre
        self.esquema = esquema
        self.nombre_propio = (
            not es_nombre_salida_por_defecto(nombre) if nombre_propio is None else nombre_propio
        )

    @property
    def id(self) -> str:
        """Identificador único."""
        return self._id

    @id.setter
    def id(self, valor: str) -> None:
        self._id = validar_texto(valor, "id")

    @property
    def proyecto_id(self) -> str:
        """Proyecto al que pertenece."""
        return self._proyecto_id

    @proyecto_id.setter
    def proyecto_id(self, valor: str) -> None:
        self._proyecto_id = validar_texto(valor, "proyecto_id")

    @property
    def nodo_id(self) -> str:
        """Nodo salida del que nace."""
        return self._nodo_id

    @nodo_id.setter
    def nodo_id(self, valor: str) -> None:
        self._nodo_id = validar_texto(valor, "nodo_id")

    @property
    def nombre(self) -> str:
        """Nombre visible."""
        return self._nombre

    @nombre.setter
    def nombre(self, valor: str) -> None:
        self._nombre = validar_texto(valor, "nombre de la salida")

    @property
    def esquema(self) -> tuple[Columna, ...]:
        """Columnas resultantes."""
        return self._esquema

    @esquema.setter
    def esquema(self, valor: tuple[Columna, ...]) -> None:
        self._esquema = validar_tupla(valor, "esquema", tipo_elemento=Columna)

    @property
    def nombre_propio(self) -> bool:
        """Si la persona puso el nombre o es el de por defecto."""
        return self._nombre_propio

    @nombre_propio.setter
    def nombre_propio(self, valor: bool) -> None:
        self._nombre_propio = validar_booleano(valor, "nombre_propio")

    def __eq__(self, otro: object) -> bool:
        return isinstance(otro, Salida) and self._id == otro._id

    def __hash__(self) -> int:
        return hash(self._id)

    def __repr__(self) -> str:
        return f"Salida(id={self._id!r}, nombre={self._nombre!r})"


class Informe:
    """Elemento del dashboard: sobre una salida o sobre una pieza del banco.

    Cuatro tipos conviven en el dashboard y todos son dinámicos en la
    aplicación y se congelan al exportar una copia:

    - ``informe``: agrupa por uno o más campos de una salida y calcula
      una medida (contar, sumar, media, porcentaje de otra columna o
      del total…).
    - ``estadistica``: resumen estadístico en Python de una columna
      numérica de una salida (media, mediana, desviación, cuartiles,
      atípicos).
    - ``r``: análisis con R en tiempo de ejecución sobre una salida
      (mediana por grupo y atípicos). Es un elemento añadido, nunca
      imprescindible: el dashboard funciona perfecto sin R.
    - ``pieza`` (0.10.43): tarjeta enviada desde el banco de
      construcción, vinculada a su pieza de análisis. Solo llega al
      dashboard lo que la persona envía, una tarjeta por pieza.

    Exactamente una fuente: ``salida_id`` en los tres primeros tipos y
    ``pieza_id`` en ``pieza``, nunca ambas ni ninguna. Si la pieza se
    borra del banco, la tarjeta conserva su ``pieza_id`` y queda
    marcada sin origen con el nombre guardado en parámetros: nada
    desaparece en silencio.
    """

    def __init__(
        self,
        id: str,
        proyecto_id: str,
        salida_id: str | None,
        nombre: str,
        agrupar: tuple[str, ...],
        medida: str,
        campo_medida: str | None,
        creado_en: datetime,
        tipo: str = "informe",
        parametros: dict | None = None,
        pieza_id: str | None = None,
    ) -> None:
        """Crea el elemento del dashboard.

        Args:
            id: identificador único.
            proyecto_id: proyecto al que pertenece.
            salida_id: salida que resume; ``None`` en una tarjeta de
                pieza del banco.
            pieza_id: pieza del banco que alimenta la tarjeta; solo en
                el tipo ``pieza``.
            nombre: nombre visible, no vacío.
            agrupar: campos de agrupación; uno o más en ``informe``, el
                campo de grupo en ``r`` y ninguno en ``estadistica``.
            medida: una de las medidas en ``informe``; ``resumen``
                en ``estadistica`` y ``analisis_r`` en ``r``.
            campo_medida: campo medido; obligatorio salvo al contar filas,
                donde debe venir vacío.
            creado_en: marca de tiempo UTC con zona horaria.
            tipo: ``informe``, ``estadistica``, ``r`` o ``pieza``.
            parametros: parámetros extra del elemento (se guarda una
                copia); en «porcentaje» lleva ``campo_base``, la
                columna denominador.

        Raises:
            TypeError: si algún valor no es del tipo esperado.
            ValueError: si el tipo no existe, la agrupación no encaja con
                el tipo, la medida no existe o el campo de medida no
                encaja con la medida.
        """
        self.id = id
        self.proyecto_id = proyecto_id
        self.salida_id = salida_id
        self.pieza_id = pieza_id
        self.nombre = nombre
        self.tipo = tipo
        self.agrupar = agrupar
        self.medida = medida
        self.campo_medida = campo_medida
        self.creado_en = creado_en
        self.parametros = parametros if parametros is not None else {}
        # Exactamente una fuente: salida o pieza, según el tipo.
        if bool(self._salida_id) == bool(self._pieza_id):
            raise ValueError(
                "Un elemento del dashboard tiene exactamente una fuente: "
                "una salida o una pieza del banco de construcción."
            )
        if self._tipo == "pieza" and not self._pieza_id:
            raise ValueError("Una tarjeta del banco necesita la pieza de la que viene.")
        if self._tipo != "pieza" and self._pieza_id:
            raise ValueError(
                "Solo una tarjeta del banco viene de una pieza; el resto viene de una salida."
            )
        if self._tipo == "informe":
            if self._medida != "contar" and self._campo_medida is None:
                raise ValueError("Elige el campo que quieres medir en el informe.")
            if self._medida == "contar" and self._campo_medida is not None:
                raise ValueError("Si la medida es «contar», no hace falta campo de medida.")
        elif self._tipo == "pieza":
            if self._campo_medida is not None:
                raise ValueError(
                    "Una tarjeta del banco no mide un campo: enseña el "
                    "resultado de su pieza tal cual se construyó."
                )
        elif self._campo_medida is None:
            raise ValueError("Elige la columna numérica que quieres resumir.")

    @property
    def id(self) -> str:
        """Identificador único."""
        return self._id

    @id.setter
    def id(self, valor: str) -> None:
        self._id = validar_texto(valor, "id")

    @property
    def proyecto_id(self) -> str:
        """Proyecto al que pertenece."""
        return self._proyecto_id

    @proyecto_id.setter
    def proyecto_id(self, valor: str) -> None:
        self._proyecto_id = validar_texto(valor, "proyecto_id")

    @property
    def salida_id(self) -> str | None:
        """Salida que resume; ``None`` en una tarjeta de pieza."""
        return self._salida_id

    @salida_id.setter
    def salida_id(self, valor: str | None) -> None:
        self._salida_id = validar_texto_opcional(valor, "salida_id")

    @property
    def pieza_id(self) -> str | None:
        """Pieza del banco que alimenta la tarjeta, si es de pieza."""
        return self._pieza_id

    @pieza_id.setter
    def pieza_id(self, valor: str | None) -> None:
        self._pieza_id = validar_texto_opcional(valor, "pieza_id")

    @property
    def nombre(self) -> str:
        """Nombre visible."""
        return self._nombre

    @nombre.setter
    def nombre(self, valor: str) -> None:
        self._nombre = validar_texto(valor, "nombre del informe")

    @property
    def tipo(self) -> str:
        """Tipo de elemento: informe, estadistica, r o pieza."""
        return self._tipo

    @tipo.setter
    def tipo(self, valor: str) -> None:
        self._tipo = validar_en_opciones(valor, "tipo de informe", TIPOS_INFORME)

    @property
    def agrupar(self) -> tuple[str, ...]:
        """Campos por los que agrupa, según el tipo de elemento."""
        return self._agrupar

    @agrupar.setter
    def agrupar(self, valor: tuple[str, ...]) -> None:
        minimo = 0 if self._tipo in ("estadistica", "pieza") else 1
        campos = validar_tupla(valor, "agrupar", tipo_elemento=str, minimo=minimo)
        limpios = tuple(validar_texto(campo, "campo de agrupación") for campo in campos)
        if len(set(limpios)) != len(limpios):
            raise ValueError("Los campos de agrupación no se pueden repetir.")
        if self._tipo == "estadistica" and limpios:
            raise ValueError("El resumen estadístico no agrupa: resume la columna entera.")
        if self._tipo == "pieza" and limpios:
            raise ValueError(
                "Una tarjeta del banco no agrupa: la agrupación, si la hay, ya la hizo su pieza."
            )
        if self._tipo == "r" and len(limpios) != 1:
            raise ValueError("El análisis con R agrupa por un solo campo.")
        self._agrupar = limpios

    @property
    def medida(self) -> str:
        """Medida del informe, o «resumen»/«analisis_r»/«pieza» según el tipo."""
        return self._medida

    @medida.setter
    def medida(self, valor: str) -> None:
        esperada = {"estadistica": "resumen", "r": "analisis_r", "pieza": "pieza"}.get(self._tipo)
        if esperada is not None:
            if valor != esperada:
                raise ValueError(f"La medida de un elemento «{self._tipo}» debe ser «{esperada}».")
            self._medida = valor
        else:
            self._medida = validar_en_opciones(valor, "medida", MEDIDAS_INFORME)

    @property
    def campo_medida(self) -> str | None:
        """Campo medido, salvo al contar filas."""
        return self._campo_medida

    @campo_medida.setter
    def campo_medida(self, valor: str | None) -> None:
        self._campo_medida = validar_texto_opcional(valor, "campo_medida")

    @property
    def creado_en(self) -> datetime:
        """Cuándo se creó (UTC)."""
        return self._creado_en

    @creado_en.setter
    def creado_en(self, valor: datetime) -> None:
        self._creado_en = validar_fecha_hora(valor, "creado_en")

    @property
    def descripcion(self) -> str:
        """Descripción breve opcional."""
        return self._descripcion

    @descripcion.setter
    def descripcion(self, valor: str) -> None:
        if not isinstance(valor, str):
            raise TypeError("descripcion debe ser texto")
        self._descripcion = " ".join(valor.split())[:300]

    @property
    def archivado(self) -> bool:
        """Si el proyecto está archivado."""
        return self._archivado

    @archivado.setter
    def archivado(self, valor: bool) -> None:
        self._archivado = validar_booleano(valor, "archivado")

    @property
    def eliminado_en(self) -> datetime | None:
        """Cuándo pasó a la papelera, o ``None`` si está vivo."""
        return self._eliminado_en

    @eliminado_en.setter
    def eliminado_en(self, valor: datetime | None) -> None:
        self._eliminado_en = None if valor is None else validar_fecha_hora(valor, "eliminado_en")

    @property
    def parametros(self) -> dict:
        """Parámetros extra del elemento (copia: mutarla no afecta)."""
        return dict(self._parametros)

    @parametros.setter
    def parametros(self, valor: dict) -> None:
        self._parametros = validar_diccionario(valor, "parametros del informe")

    def __eq__(self, otro: object) -> bool:
        return isinstance(otro, Informe) and self._id == otro._id

    def __hash__(self) -> int:
        return hash(self._id)

    def __repr__(self) -> str:
        return f"Informe(id={self._id!r}, nombre={self._nombre!r})"


class CopiaInforme:
    """Copia congelada de un informe al exportarla, con fecha y destino."""

    def __init__(
        self,
        id: str,
        informe_id: str | None,
        fecha: datetime,
        destino: str,
        formato: str,
        proyecto_id: str | None = None,
        informe_nombre: str | None = None,
    ) -> None:
        """Crea la copia.

        Args:
            id: identificador único.
            informe_id: informe copiado; ``None`` si el informe ya se
                eliminó y la copia queda conservada como registro.
            fecha: cuándo se exportó (UTC).
            destino: dónde fue, en lenguaje llano («archivo CSV» o
                «base de datos SQLite · tabla «ventas»»).
            formato: uno de los seis formatos de archivo o
                ``base_datos``.
            proyecto_id: proyecto al que pertenece el registro, para
                conservarlo aunque el informe se elimine.
            informe_nombre: nombre del informe al exportar, para seguir
                sabiendo de qué era la copia tras eliminarlo.

        Raises:
            TypeError: si algún valor no es del tipo esperado.
            ValueError: si el formato no se admite o falta un texto.
        """
        self.id = id
        self.informe_id = informe_id
        self.fecha = fecha
        self.destino = destino
        self.formato = formato
        self.proyecto_id = proyecto_id
        self.informe_nombre = informe_nombre

    @property
    def id(self) -> str:
        """Identificador único."""
        return self._id

    @id.setter
    def id(self, valor: str) -> None:
        self._id = validar_texto(valor, "id")

    @property
    def informe_id(self) -> str | None:
        """Informe copiado, o None si ya se eliminó."""
        return self._informe_id

    @informe_id.setter
    def informe_id(self, valor: str | None) -> None:
        self._informe_id = validar_texto_opcional(valor, "informe_id")

    @property
    def proyecto_id(self) -> str | None:
        """Proyecto del registro conservado."""
        return self._proyecto_id

    @proyecto_id.setter
    def proyecto_id(self, valor: str | None) -> None:
        self._proyecto_id = validar_texto_opcional(valor, "proyecto_id")

    @property
    def informe_nombre(self) -> str | None:
        """Nombre del informe al exportar la copia."""
        return self._informe_nombre

    @informe_nombre.setter
    def informe_nombre(self, valor: str | None) -> None:
        self._informe_nombre = validar_texto_opcional(valor, "informe_nombre")

    @property
    def fecha(self) -> datetime:
        """Cuándo se exportó (UTC)."""
        return self._fecha

    @fecha.setter
    def fecha(self, valor: datetime) -> None:
        self._fecha = validar_fecha_hora(valor, "fecha")

    @property
    def destino(self) -> str:
        """Dónde fue la copia."""
        return self._destino

    @destino.setter
    def destino(self, valor: str) -> None:
        self._destino = validar_texto(valor, "destino")

    @property
    def formato(self) -> str:
        """Formato de archivo o ``base_datos``."""
        return self._formato

    @formato.setter
    def formato(self, valor: str) -> None:
        self._formato = validar_en_opciones(valor, "formato", FORMATOS_COPIA)

    def __eq__(self, otro: object) -> bool:
        return isinstance(otro, CopiaInforme) and self._id == otro._id

    def __hash__(self) -> int:
        return hash(self._id)

    def __repr__(self) -> str:
        return f"CopiaInforme(id={self._id!r}, informe_id={self._informe_id!r})"


@dataclass(frozen=True)
class Ejecucion:
    """Una ejecución completa pedida expresamente sobre un proyecto.

    Args:
        id: identificador único.
        proyecto_id: proyecto ejecutado.
        estado: ejecutando, completada, completada_con_errores, detenida
            o error.
        iniciada_en: cuándo empezó (UTC consciente de zona).
        terminada_en: cuándo terminó; ``None`` mientras ejecuta.
        duracion_ms: duración total en milisegundos.
        resumen: conteos y texto llano del resultado.
        registro: una entrada por paso con entraron, salieron, errores,
            estado y tiempo, en orden de ejecución.
    """

    id: str
    proyecto_id: str
    estado: str
    iniciada_en: datetime
    terminada_en: datetime | None = None
    duracion_ms: int = 0
    resumen: dict = field(default_factory=dict)
    registro: tuple[dict, ...] = ()

    def __post_init__(self) -> None:
        """Valida la ejecución y copia sus valores compuestos.

        Raises:
            TypeError: si algún valor no es del tipo esperado.
            ValueError: si el estado no existe o un conteo es negativo.
        """
        object.__setattr__(self, "id", validar_texto(self.id, "id"))
        object.__setattr__(self, "proyecto_id", validar_texto(self.proyecto_id, "proyecto_id"))
        object.__setattr__(
            self,
            "estado",
            validar_en_opciones(self.estado, "estado de ejecución", ESTADOS_EJECUCION),
        )
        object.__setattr__(self, "iniciada_en", validar_fecha_hora(self.iniciada_en, "iniciada_en"))
        if self.terminada_en is not None:
            object.__setattr__(
                self, "terminada_en", validar_fecha_hora(self.terminada_en, "terminada_en")
            )
        object.__setattr__(
            self, "duracion_ms", validar_entero(self.duracion_ms, "duracion_ms", minimo=0)
        )
        object.__setattr__(self, "resumen", validar_diccionario(self.resumen, "resumen"))
        registro = validar_tupla(self.registro, "registro", tipo_elemento=dict)
        object.__setattr__(self, "registro", tuple(dict(entrada) for entrada in registro))


@dataclass(frozen=True)
class ResultadoPaso:
    """Resultado guardado de un paso tras una ejecución completa.

    La huella identifica exactamente qué se ejecutó: acción y versión,
    parámetros, huellas de las entradas y carga vigente de cada origen.
    Si la huella actual coincide, el resultado está vigente; si no, es el
    último resultado y debe enseñarse como antiguo, nunca como actual.

    Args:
        id: identificador único.
        proyecto_id: proyecto dueño.
        ejecucion_id: ejecución que lo produjo.
        nodo_id: nodo del lienzo.
        salida_id: salida guardada si el nodo es una salida.
        huella: huella encadenada de vigencia.
        componentes: piezas de la huella para explicar el motivo de un
            cambio en lenguaje llano.
        estado: completado, error, omitido o sin_conectar.
        columnas: esquema resultante.
        filas: filas buenas guardadas (todas si ``completo``; muestra si no).
        filas_error: filas apartadas guardadas, cada una con ``fila``,
            ``columnas_malas`` y ``motivo``.
        filas_entrada: filas que entraron en el paso.
        filas_salida: filas buenas exactas, aunque solo se guarde muestra.
        total_filas_error: filas de error exactas del propio paso.
        errores_previos: filas apartadas antes que no llegaron al paso.
        descartadas: filas descartadas a propósito.
        avisos: avisos en lenguaje llano.
        completo: si las filas guardadas son el resultado entero.
        bytes_guardados: tamaño serializado de las filas guardadas.
        duracion_ms: tiempo del paso en milisegundos.
        creado_en: cuándo se produjo (UTC consciente de zona).
        reutilizado: si se reutilizó un resultado vigente ya guardado.
    """

    id: str
    proyecto_id: str
    ejecucion_id: str
    nodo_id: str
    huella: str
    componentes: dict
    estado: str
    columnas: tuple[Columna, ...]
    creado_en: datetime
    salida_id: str | None = None
    filas: tuple[dict, ...] = ()
    filas_error: tuple[dict, ...] = ()
    filas_entrada: int = 0
    filas_salida: int = 0
    total_filas_error: int = 0
    errores_previos: int = 0
    descartadas: int = 0
    avisos: tuple[str, ...] = ()
    completo: bool = True
    bytes_guardados: int = 0
    duracion_ms: int = 0
    reutilizado: bool = False

    def __post_init__(self) -> None:
        """Valida el resultado y copia sus valores compuestos.

        Raises:
            TypeError: si algún valor no es del tipo esperado.
            ValueError: si el estado no existe o un conteo es negativo.
        """
        for campo in ("id", "proyecto_id", "ejecucion_id", "nodo_id", "huella"):
            object.__setattr__(self, campo, validar_texto(getattr(self, campo), campo))
        object.__setattr__(self, "salida_id", validar_texto_opcional(self.salida_id, "salida_id"))
        object.__setattr__(
            self, "componentes", validar_diccionario(self.componentes, "componentes de la huella")
        )
        object.__setattr__(
            self,
            "estado",
            validar_en_opciones(self.estado, "estado del resultado", ESTADOS_RESULTADO_PASO),
        )
        object.__setattr__(
            self, "columnas", validar_tupla(self.columnas, "columnas", tipo_elemento=Columna)
        )
        object.__setattr__(self, "creado_en", validar_fecha_hora(self.creado_en, "creado_en"))
        filas = validar_tupla(self.filas, "filas", tipo_elemento=dict)
        object.__setattr__(self, "filas", tuple(dict(fila) for fila in filas))
        errores = validar_tupla(self.filas_error, "filas_error", tipo_elemento=dict)
        object.__setattr__(self, "filas_error", tuple(dict(fila) for fila in errores))
        for campo in (
            "filas_entrada",
            "filas_salida",
            "total_filas_error",
            "errores_previos",
            "descartadas",
            "bytes_guardados",
            "duracion_ms",
        ):
            object.__setattr__(self, campo, validar_entero(getattr(self, campo), campo, minimo=0))
        avisos = validar_tupla(self.avisos, "avisos", tipo_elemento=str)
        object.__setattr__(self, "avisos", avisos)
        object.__setattr__(self, "completo", validar_booleano(self.completo, "completo"))
        object.__setattr__(self, "reutilizado", validar_booleano(self.reutilizado, "reutilizado"))


class PiezaBanco:
    """Pieza del banco de construcción de resultados.

    Grafo de análisis propio: una pieza no es un nodo ETL y puede
    producir una tabla, una cifra, un gráfico o un texto según su tipo.
    Los parámetros son datos validados por el catálogo de ``banco.py``;
    aquí solo se guarda una copia, nunca el diccionario recibido.
    """

    def __init__(
        self,
        id: str,
        proyecto_id: str,
        tipo: str,
        nombre: str,
        parametros: dict | None = None,
        x: float = 40.0,
        y: float = 40.0,
    ) -> None:
        """Crea la pieza.

        Args:
            id: identificador único dentro del proyecto.
            proyecto_id: proyecto dueño.
            tipo: tipo cerrado del catálogo de piezas.
            nombre: nombre visible en llano.
            parametros: configuración de la pieza (se guarda una copia).
            x: posición horizontal en el lienzo del banco.
            y: posición vertical en el lienzo del banco.

        Raises:
            TypeError: si algún valor no es del tipo esperado.
            ValueError: si el tipo no existe o falta un texto.
        """
        self.id = id
        self.proyecto_id = proyecto_id
        self.tipo = tipo
        self.nombre = nombre
        self.parametros = parametros if parametros is not None else {}
        self.x = x
        self.y = y

    @property
    def id(self) -> str:
        """Identificador único."""
        return self._id

    @id.setter
    def id(self, valor: str) -> None:
        self._id = validar_texto(valor, "id")

    @property
    def proyecto_id(self) -> str:
        """Proyecto dueño."""
        return self._proyecto_id

    @proyecto_id.setter
    def proyecto_id(self, valor: str) -> None:
        self._proyecto_id = validar_texto(valor, "proyecto_id")

    @property
    def tipo(self) -> str:
        """Tipo cerrado de pieza."""
        return self._tipo

    @tipo.setter
    def tipo(self, valor: str) -> None:
        self._tipo = validar_en_opciones(valor, "tipo de pieza", TIPOS_PIEZA_BANCO)

    @property
    def nombre(self) -> str:
        """Nombre visible."""
        return self._nombre

    @nombre.setter
    def nombre(self, valor: str) -> None:
        self._nombre = validar_texto(valor, "nombre de la pieza", maximo=200)

    @property
    def parametros(self) -> dict:
        """Parámetros de la pieza (copia: mutarla no afecta)."""
        return dict(self._parametros)

    @parametros.setter
    def parametros(self, valor: dict) -> None:
        self._parametros = validar_diccionario(valor, "parametros de la pieza")

    @property
    def x(self) -> float:
        """Posición horizontal."""
        return self._x

    @x.setter
    def x(self, valor: float) -> None:
        self._x = validar_decimal(valor, "x")

    @property
    def y(self) -> float:
        """Posición vertical."""
        return self._y

    @y.setter
    def y(self, valor: float) -> None:
        self._y = validar_decimal(valor, "y")

    def __eq__(self, otro: object) -> bool:
        return isinstance(otro, PiezaBanco) and self._id == otro._id

    def __hash__(self) -> int:
        return hash(self._id)

    def __repr__(self) -> str:
        return f"PiezaBanco(id={self._id!r}, tipo={self._tipo!r}, nombre={self._nombre!r})"


class CableBanco:
    """Cable entre dos piezas del banco, con puertos tipados.

    El puerto de origen y el de destino dicen qué viaja por el cable
    (tabla, cifra, gráfico o texto); conectar tipos que no encajan se
    rechaza al guardar el grafo, en llano.
    """

    def __init__(
        self,
        id: str,
        proyecto_id: str,
        origen_id: str,
        destino_id: str,
        puerto_origen: str = "tabla",
        puerto_destino: str = "tabla",
    ) -> None:
        """Crea el cable.

        Args:
            id: identificador único.
            proyecto_id: proyecto dueño.
            origen_id: pieza de la que sale el cable.
            destino_id: pieza a la que llega.
            puerto_origen: tipo de dato que sale (tabla/cifra/gráfico/texto).
            puerto_destino: tipo de dato que la pieza destino espera.

        Raises:
            TypeError: si algún valor no es del tipo esperado.
            ValueError: si un puerto no existe o el cable se conecta consigo.
        """
        self.id = id
        self.proyecto_id = proyecto_id
        self.origen_id = origen_id
        self.destino_id = destino_id
        self.puerto_origen = puerto_origen
        self.puerto_destino = puerto_destino
        if self._origen_id == self._destino_id:
            raise ValueError("Una pieza no se puede conectar consigo misma.")

    @property
    def id(self) -> str:
        """Identificador único."""
        return self._id

    @id.setter
    def id(self, valor: str) -> None:
        self._id = validar_texto(valor, "id")

    @property
    def proyecto_id(self) -> str:
        """Proyecto dueño."""
        return self._proyecto_id

    @proyecto_id.setter
    def proyecto_id(self, valor: str) -> None:
        self._proyecto_id = validar_texto(valor, "proyecto_id")

    @property
    def origen_id(self) -> str:
        """Pieza de origen."""
        return self._origen_id

    @origen_id.setter
    def origen_id(self, valor: str) -> None:
        self._origen_id = validar_texto(valor, "origen_id")

    @property
    def destino_id(self) -> str:
        """Pieza de destino."""
        return self._destino_id

    @destino_id.setter
    def destino_id(self, valor: str) -> None:
        self._destino_id = validar_texto(valor, "destino_id")

    @property
    def puerto_origen(self) -> str:
        """Tipo de dato que sale de la pieza origen."""
        return self._puerto_origen

    @puerto_origen.setter
    def puerto_origen(self, valor: str) -> None:
        self._puerto_origen = validar_en_opciones(valor, "puerto de origen", TIPOS_PUERTO_BANCO)

    @property
    def puerto_destino(self) -> str:
        """Tipo de dato que espera la pieza destino."""
        return self._puerto_destino

    @puerto_destino.setter
    def puerto_destino(self, valor: str) -> None:
        self._puerto_destino = validar_en_opciones(valor, "puerto de destino", TIPOS_PUERTO_BANCO)

    def __eq__(self, otro: object) -> bool:
        return isinstance(otro, CableBanco) and self._id == otro._id

    def __hash__(self) -> int:
        return hash(self._id)

    def __repr__(self) -> str:
        return (
            f"CableBanco(id={self._id!r}, origen_id={self._origen_id!r}, "
            f"destino_id={self._destino_id!r})"
        )


@dataclass(frozen=True)
class ResultadoPiezaBanco:
    """Último resultado guardado de una pieza del banco.

    La huella encadena tipo y versión de plantilla, parámetros y
    huellas de entrada (incluida la del resultado guardado de la salida
    de origen): si la huella actual coincide, el resultado está al día;
    si no, la pieza está desactualizada y lo guardado nunca se presenta
    como actual.

    Args:
        id: identificador único.
        proyecto_id: proyecto dueño.
        pieza_id: pieza que lo produjo.
        huella: huella encadenada de vigencia.
        estado: ``al_dia`` o ``error`` al guardar.
        datos: resultado serializable (tabla, cifra, gráfico o texto,
            avisos y conteos reconciliados).
        creado_en: cuándo se calculó (UTC consciente de zona).
    """

    id: str
    proyecto_id: str
    pieza_id: str
    huella: str
    estado: str
    datos: dict
    creado_en: datetime

    def __post_init__(self) -> None:
        """Valida el resultado y copia sus datos.

        Raises:
            TypeError: si algún valor no es del tipo esperado.
            ValueError: si el estado no es al_dia/error o falta un texto.
        """
        for campo in ("id", "proyecto_id", "pieza_id", "huella"):
            object.__setattr__(self, campo, validar_texto(getattr(self, campo), campo))
        object.__setattr__(
            self,
            "estado",
            validar_en_opciones(self.estado, "estado del resultado", ("al_dia", "error")),
        )
        object.__setattr__(self, "datos", validar_diccionario(self.datos, "datos del resultado"))
        object.__setattr__(self, "creado_en", validar_fecha_hora(self.creado_en, "creado_en"))


@dataclass(frozen=True)
class ComponenteBanco:
    """Trozo del banco guardado con nombre para reutilizarlo.

    Guarda piezas y cables como datos; si una pieza lleva código R
    tocado por la persona, viaja marcado como tal y solo se ejecuta
    cuando ella pulsa ejecutar, nunca al abrir o insertar:
    al insertarlo en la paleta se copian con ids nuevos y las salidas
    referenciadas se remapean si siguen existiendo en el proyecto.

    Args:
        id: identificador único.
        proyecto_id: proyecto dueño.
        nombre: nombre visible («mi análisis mensual»).
        definicion: dict con ``piezas`` y ``cables`` declarativos.
        creado_en: cuándo se guardó (UTC consciente de zona).
    """

    id: str
    proyecto_id: str
    nombre: str
    definicion: dict
    creado_en: datetime

    def __post_init__(self) -> None:
        """Valida el componente y copia su definición.

        Raises:
            TypeError: si algún valor no es del tipo esperado.
            ValueError: si falta un texto obligatorio.
        """
        for campo in ("id", "proyecto_id"):
            object.__setattr__(self, campo, validar_texto(getattr(self, campo), campo))
        object.__setattr__(
            self, "nombre", validar_texto(self.nombre, "nombre del componente", maximo=200)
        )
        object.__setattr__(
            self, "definicion", validar_diccionario(self.definicion, "definición del componente")
        )
        object.__setattr__(self, "creado_en", validar_fecha_hora(self.creado_en, "creado_en"))


@dataclass(frozen=True)
class DestinoCarpeta:
    """Dónde dejar el resultado tras la pasada buena (G2.2, D1).

    Args:
        carpeta: ruta completa de la carpeta destino, tal cual la
            declaró la persona (en servidor, carpeta del servidor
            contenida en la de su cuenta; la aplicación lo comprueba
            al declarar y otra vez al entregar).
        salida_id: salida del proyecto cuyo resultado se deja.
        formato: csv, xlsx (Excel) o html congelado, como en F5.
        incluir_personales: decisión expresa declarada de incluir
            los datos personales; por defecto van ocultos como en
            F5, porque el archivo puede acabar en una carpeta
            compartida sin que nadie lo mire antes.
    """

    carpeta: str
    salida_id: str
    formato: str = "csv"
    incluir_personales: bool = False

    def __post_init__(self) -> None:
        """Valida el destino con mensajes en llano.

        Raises:
            TypeError: si algún valor no es del tipo esperado.
            ValueError: si falta la carpeta o la salida, la ruta no
                tiene forma de ruta o el formato no es de F5.
        """
        carpeta = validar_texto(
            self.carpeta, "carpeta destino", maximo=1000)
        if "\x00" in carpeta or "\n" in carpeta or "\r" in carpeta:
            raise ValueError(
                "Esa carpeta no tiene forma de ruta. Escribe la ruta "
                "completa de la carpeta destino.")
        object.__setattr__(self, "carpeta", carpeta.strip())
        object.__setattr__(
            self, "salida_id",
            validar_texto(self.salida_id, "salida destino", maximo=200))
        object.__setattr__(
            self, "formato",
            validar_en_opciones(
                self.formato, "formato destino",
                FORMATOS_DESTINO_CARPETA))
        object.__setattr__(
            self, "incluir_personales",
            validar_booleano(
                self.incluir_personales, "incluir personales"))


@dataclass(frozen=True)
class Programacion:
    """Una ejecución automática repetida de un proyecto (0.10.55).

    Args:
        id: identificador único.
        proyecto_id: proyecto que se ejecuta entero, como al pulsar
            «Ejecutar transformación» en Trabajo.
        nombre: nombre en llano que pone la persona.
        horario: frecuencia y hora del sistema (ver ``programacion``).
        activa: si está activa; pausada no se ejecuta ni se omite,
            simplemente espera a que la persona la active.
        creada_en: cuándo se creó (UTC consciente de zona).
        proxima_en: próximo instante en que toca, en UTC; ``None``
            solo mientras está pausada.
        ultima_en: última vez que tocó o se probó, en UTC.
        destino: carpeta donde dejar el resultado tras la pasada
            buena (G2.2); ``None`` si no se declaró, como antes.
        destino_version: qué declaración de destino manda (corrección
            G2.2 0.11.244): sube al declarar, quitar o cambiar la
            carpeta o la salida, para que el aviso de una entrega
            fallida quede atado a la declaración que falló y no
            resucite al redeclarar un destino nuevo.
    """

    id: str
    proyecto_id: str
    nombre: str
    horario: Horario
    creada_en: datetime
    activa: bool = True
    proxima_en: datetime | None = None
    ultima_en: datetime | None = None
    destino: DestinoCarpeta | None = None
    destino_version: int = 0

    def __post_init__(self) -> None:
        """Valida la programación.

        Raises:
            TypeError: si algún valor no es del tipo esperado.
            ValueError: si falta un texto o una fecha no vale.
        """
        for campo in ("id", "proyecto_id"):
            object.__setattr__(self, campo, validar_texto(getattr(self, campo), campo))
        object.__setattr__(
            self, "nombre", validar_texto(self.nombre, "nombre de la programación", maximo=200)
        )
        if not isinstance(self.horario, Horario):
            raise TypeError(
                f"«horario» debe ser un Horario; se ha recibido {type(self.horario).__name__}."
            )
        object.__setattr__(self, "activa", validar_booleano(self.activa, "activa"))
        object.__setattr__(self, "creada_en", validar_fecha_hora(self.creada_en, "creada_en"))
        for campo in ("proxima_en", "ultima_en"):
            valor = getattr(self, campo)
            if valor is not None:
                object.__setattr__(self, campo, validar_fecha_hora(valor, campo))
        if self.destino is not None and not isinstance(
                self.destino, DestinoCarpeta):
            raise TypeError(
                "«destino» debe ser un DestinoCarpeta o nada; se ha "
                f"recibido {type(self.destino).__name__}.")
        object.__setattr__(
            self, "destino_version",
            validar_entero(self.destino_version, "destino_version",
                           minimo=0))


@dataclass(frozen=True)
class EjecucionProgramada:
    """Lo que pasó una vez que tocaba ejecutar (o se probó a mano).

    Args:
        id: identificador único.
        programacion_id: programación a la que pertenece.
        proyecto_id: proyecto ejecutado.
        origen: programada (tocaba por horario) o ahora («Ejecutar
            ahora» para probar, sin mover la próxima por horario).
        prevista_para: instante en que tocaba, en UTC.
        estado: en_curso, terminada, terminada_con_errores, con_error
            u omitida.
        iniciada_en: cuándo empezó de verdad; ``None`` si se omitió.
        terminada_en: cuándo terminó; ``None`` en curso u omitida.
        resumen: resultado en llano, como el de la ejecución manual.
        error: motivo en llano si falló o se omitió; vacío si fue bien.
        destino_archivo: ruta completa del archivo fechado dejado en
            la carpeta destino tras la pasada buena (G2.2); ``None``
            si no había destino, no se entregó o no tocaba entregar.
        destino_error: motivo en llano si la pasada de datos fue
            buena pero el archivo no se pudo dejar en la carpeta;
            las cifras nuevas quedan, la entrega no se finge.
        destino_version: declaración de destino con la que se
            intentó la entrega (corrección G2.2 0.11.244); ``None``
            en el historial anterior, que se lee como hasta ahora.
    """

    id: str
    programacion_id: str
    proyecto_id: str
    origen: str
    prevista_para: datetime
    estado: str
    iniciada_en: datetime | None = None
    terminada_en: datetime | None = None
    resumen: str = ""
    error: str = ""
    destino_archivo: str | None = None
    destino_error: str | None = None
    destino_version: int | None = None

    def __post_init__(self) -> None:
        """Valida la ejecución programada.

        Raises:
            TypeError: si algún valor no es del tipo esperado.
            ValueError: si el estado u origen no existe.
        """
        for campo in ("id", "programacion_id", "proyecto_id"):
            object.__setattr__(self, campo, validar_texto(getattr(self, campo), campo))
        object.__setattr__(
            self,
            "origen",
            validar_en_opciones(self.origen, "origen", ORIGENES_EJECUCION_PROGRAMADA),
        )
        object.__setattr__(
            self,
            "estado",
            validar_en_opciones(
                self.estado, "estado de la ejecución programada", ESTADOS_EJECUCION_PROGRAMADA
            ),
        )
        object.__setattr__(
            self, "prevista_para", validar_fecha_hora(self.prevista_para, "prevista_para")
        )
        for campo in ("iniciada_en", "terminada_en"):
            valor = getattr(self, campo)
            if valor is not None:
                object.__setattr__(self, campo, validar_fecha_hora(valor, campo))
        object.__setattr__(
            self, "resumen", validar_texto(self.resumen, "resumen", permitir_vacio=True)
        )
        object.__setattr__(self, "error", validar_texto(self.error, "error", permitir_vacio=True))
        for campo in ("destino_archivo", "destino_error"):
            valor = getattr(self, campo)
            if valor is not None:
                object.__setattr__(
                    self, campo,
                    validar_texto(valor, campo, maximo=2000))
        if self.destino_version is not None:
            object.__setattr__(
                self, "destino_version",
                validar_entero(self.destino_version, "destino_version",
                               minimo=0))
