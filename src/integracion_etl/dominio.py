"""Dominio puro: proyectos de integración genéricos.

Sin imports de FastAPI, SQLAlchemy ni ninguna infraestructura. Un
proyecto define una o varias tablas destino configuradas por el usuario
(campos con tipo, clave de unión y regla de fusión); el motor trabaja
sobre registros genéricos (diccionarios) validados por la propia tabla.
La validación vive en `validaciones.py` y en los métodos de
`TablaDestino`; las clases no saben nada de ficheros ni de bases de datos.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from . import validaciones as v

TIPOS_CAMPO = ("texto", "numero", "fecha", "booleano")
FORMATOS_TEXTO = (None, "email", "dni")
REGLAS_FUSION = ("rellenar_huecos", "ultimo_manda")


@dataclass(frozen=True)
class Campo:
    """Un campo de una tabla destino, definido por el usuario.

    `tipo` es texto, numero, fecha o booleano. `formato` solo tiene
    sentido para texto: "email" exige formato de email y "dni" exige
    un DNI español con letra de control. `minimo` solo tiene sentido
    para numero: el valor debe ser mayor que ese mínimo (por ejemplo,
    un importe mayor que 0).
    """

    nombre: str
    tipo: str = "texto"
    obligatorio: bool = False
    formato: str | None = None
    minimo: str | None = None

    def __post_init__(self) -> None:
        nombre = v.validar_nombre_campo(self.nombre, "nombre de campo")
        object.__setattr__(self, "nombre", nombre)
        if self.tipo not in TIPOS_CAMPO:
            raise ValueError(
                f"tipo de campo: se esperaba uno de {TIPOS_CAMPO}, recibido {self.tipo!r}"
            )
        if self.formato not in FORMATOS_TEXTO:
            raise ValueError(
                f"formato: se esperaba uno de {FORMATOS_TEXTO}, recibido {self.formato!r}"
            )
        if self.formato is not None and self.tipo != "texto":
            raise ValueError("formato: solo tiene sentido para campos de tipo texto")
        if self.minimo is not None:
            if self.tipo != "numero":
                raise ValueError("minimo: solo tiene sentido para campos de tipo numero")
            v.validar_decimal(self.minimo, "minimo")


@dataclass
class TablaDestino:
    """Una tabla destino configurada por el usuario.

    `clave` son los campos por los que se unen y deduplican los
    registros (uno o varios). `regla_fusion` decide qué pasa cuando
    llega un registro con la misma clave que uno guardado:
    "rellenar_huecos" (el primer registro manda, solo se rellenan
    huecos; si un dato guardado contradice al nuevo, es un conflicto)
    o "ultimo_manda" (los datos nuevos no vacíos sobrescriben).
    """

    nombre: str
    campos: list[Campo]
    clave: list[str]
    regla_fusion: str = "rellenar_huecos"
    id: int | None = None

    def __post_init__(self) -> None:
        self.nombre = v.validar_nombre_campo(self.nombre, "nombre de tabla")
        if not self.campos:
            raise ValueError("tabla destino: necesita al menos un campo")
        nombres = [c.nombre for c in self.campos]
        if len(set(nombres)) != len(nombres):
            raise ValueError("tabla destino: hay campos con el nombre repetido")
        if not self.clave:
            raise ValueError("tabla destino: la clave necesita al menos un campo")
        for campo_clave in self.clave:
            if campo_clave not in nombres:
                raise ValueError(
                    f"clave: el campo {campo_clave!r} no existe en la tabla {self.nombre!r}"
                )
        if self.regla_fusion not in REGLAS_FUSION:
            raise ValueError(
                f"regla_fusion: se esperaba una de {REGLAS_FUSION}, recibido {self.regla_fusion!r}"
            )

    def campo(self, nombre: str) -> Campo:
        """Campo por nombre (falla si no existe)."""
        for campo in self.campos:
            if campo.nombre == nombre:
                return campo
        raise ValueError(f"tabla {self.nombre!r}: no existe el campo {nombre!r}")

    def validar_registro(self, bruto: dict) -> dict:
        """Normaliza y valida un registro bruto según los campos.

        Devuelve un diccionario con un valor por campo (None si el
        campo no venía o venía vacío). Las claves que no son campos de
        la tabla se ignoran. Lanza ValueError/TypeError con el campo y
        el valor esperado cuando algo no cumple.
        """
        registro: dict = {}
        for campo in self.campos:
            valor = bruto.get(campo.nombre)
            if valor is None or (isinstance(valor, str) and not valor.strip()):
                if campo.obligatorio:
                    raise ValueError(f"{campo.nombre}: es obligatorio y no venía en la fila")
                registro[campo.nombre] = None
                continue
            registro[campo.nombre] = self._validar_valor(campo, valor)
        return registro

    def _validar_valor(self, campo: Campo, valor: object) -> object:
        if campo.tipo == "texto":
            if campo.formato == "email":
                return v.validar_email(valor, campo.nombre)
            if campo.formato == "dni":
                return v.validar_dni(valor, campo.nombre)
            return v.validar_texto(valor, campo.nombre)
        if campo.tipo == "numero":
            numero = v.validar_decimal(valor, campo.nombre)
            if campo.minimo is not None and numero <= v.validar_decimal(campo.minimo, "minimo"):
                raise ValueError(
                    f"{campo.nombre}: debe ser mayor que {campo.minimo}, recibido {numero}"
                )
            return numero
        if campo.tipo == "fecha":
            return v.validar_fecha(valor, campo.nombre)
        return v.validar_booleano(valor, campo.nombre)

    def clave_de(self, registro: dict) -> tuple:
        """Tupla con los valores de la clave (falla si falta alguno)."""
        valores = []
        for nombre in self.clave:
            valor = registro.get(nombre)
            if valor is None:
                raise ValueError(f"clave: falta el campo {nombre!r}, necesario para unir registros")
            valores.append(valor)
        return tuple(valores)

    def fusionar(self, existente: dict, nuevo: dict) -> tuple[dict, bool, str | None]:
        """Fusiona un registro nuevo con uno guardado con la misma clave.

        Devuelve (registro_resultado, cambió, motivo_conflicto). Con
        "rellenar_huecos", un dato guardado que contradice al nuevo es
        un conflicto y no se fusiona nada. Con "ultimo_manda", los
        datos nuevos no vacíos sobrescriben y nunca hay conflicto por
        valores distintos. Los campos de la clave nunca cambian.
        """
        resultado = dict(existente)
        cambio = False
        for campo in self.campos:
            nombre = campo.nombre
            if nombre in self.clave:
                continue
            valor_nuevo = nuevo.get(nombre)
            if valor_nuevo is None:
                continue
            valor_viejo = existente.get(nombre)
            if valor_viejo is None:
                resultado[nombre] = valor_nuevo
                cambio = True
            elif valor_viejo != valor_nuevo:
                if self.regla_fusion == "rellenar_huecos":
                    return (
                        existente,
                        False,
                        (
                            f"el campo {nombre!r} ya vale {valor_viejo!r} "
                            f"y el registro nuevo trae {valor_nuevo!r}"
                        ),
                    )
                resultado[nombre] = valor_nuevo
                cambio = True
        return resultado, cambio, None


@dataclass
class Proyecto:
    """Un proyecto de integración: tablas destino, fuentes e informes."""

    nombre: str
    descripcion: str = ""
    tablas: list[TablaDestino] = field(default_factory=list)
    id: int | None = None

    def __post_init__(self) -> None:
        self.nombre = v.validar_texto(self.nombre, "nombre del proyecto")
        nombres = [t.nombre for t in self.tablas]
        if len(set(nombres)) != len(nombres):
            raise ValueError("proyecto: hay tablas con el nombre repetido")

    def tabla(self, tabla_id: int) -> TablaDestino:
        """Tabla destino por id (falla si no existe en el proyecto)."""
        for tabla in self.tablas:
            if tabla.id == tabla_id:
                return tabla
        raise ValueError(f"proyecto {self.nombre!r}: no existe la tabla con id {tabla_id}")

    def tabla_por_nombre(self, nombre: str) -> TablaDestino:
        """Tabla destino por nombre (falla si no existe en el proyecto)."""
        for tabla in self.tablas:
            if tabla.nombre == nombre:
                return tabla
        raise ValueError(f"proyecto {self.nombre!r}: no existe la tabla {nombre!r}")


@dataclass
class RutaFuente:
    """Una ruta de una fuente: a qué tabla van sus filas y con qué mapeo.

    `mapeo` es columna de origen -> campo destino. Las columnas que no
    están en el mapeo se ignoran. Si `filtro_columna` y `filtro_valor`
    están puestos, solo pasan las filas cuya columna vale eso (así un
    mismo archivo puede alimentar dos tablas: por ejemplo, la API
    simulada trae clientes y pedidos distinguidos por "tipo").
    """

    tabla_id: int
    mapeo: dict[str, str]
    filtro_columna: str | None = None
    filtro_valor: str | None = None
    id: int | None = None

    def __post_init__(self) -> None:
        if not self.mapeo:
            raise ValueError("ruta de fuente: el mapeo no puede estar vacío")
        destinos = list(self.mapeo.values())
        if len(set(destinos)) != len(destinos):
            raise ValueError("ruta de fuente: dos columnas apuntan al mismo campo destino")
        if (self.filtro_columna is None) != (self.filtro_valor is None):
            raise ValueError("ruta de fuente: el filtro necesita columna y valor, o ninguno")


@dataclass
class Fuente:
    """Un archivo subido (o la API simulada del ejemplo) con sus rutas."""

    proyecto_id: int
    nombre: str
    formato: str  # csv, json, excel, api
    nombre_archivo: str
    rutas: list[RutaFuente] = field(default_factory=list)
    id: int | None = None

    def __post_init__(self) -> None:
        if self.formato not in ("csv", "json", "excel", "api"):
            raise ValueError(
                f"formato de fuente: se esperaba csv, json, excel o api, recibido {self.formato!r}"
            )
        self.nombre = v.validar_texto(self.nombre, "nombre de la fuente")


@dataclass
class InformeGuardado:
    """Un informe definido por el usuario y guardado para re-ejecutarlo."""

    proyecto_id: int
    nombre: str
    tabla_id: int
    agrupar_por: list[str] = field(default_factory=list)
    medida: str = "recuento"
    campo_medida: str | None = None
    filtros: list[dict] = field(default_factory=list)
    id: int | None = None

    def __post_init__(self) -> None:
        self.nombre = v.validar_texto(self.nombre, "nombre del informe")
        if self.medida not in ("recuento", "suma", "media", "min", "max"):
            raise ValueError(
                f"medida: se esperaba recuento, suma, media, min o max, recibido {self.medida!r}"
            )
        if self.medida == "recuento" and self.campo_medida is not None:
            raise ValueError("medida recuento: no necesita campo de medida")
        if self.medida != "recuento" and not self.campo_medida:
            raise ValueError(f"medida {self.medida}: necesita un campo numérico para medir")
        if len(self.agrupar_por) > 2:
            raise ValueError("informe: se puede agrupar por un máximo de dos campos")


@dataclass
class Conflicto:
    """Registro rechazado por contradecir a uno ya existente."""

    tipo: str
    detalle: str
    proyecto_id: int | None = None
    ejecucion_id: int | None = None
    id: int | None = None


@dataclass
class ErrorImportacion:
    """Fila de origen que no pudo normalizarse ni validarse."""

    fuente: str
    fila: str
    motivo: str
    proyecto_id: int | None = None
    ejecucion_id: int | None = None
    id: int | None = None


@dataclass
class Ejecucion:
    """Auditoría de una sincronización: contadores y duración."""

    fuente: str
    proyecto_id: int | None = None
    iniciada: datetime = field(default_factory=lambda: datetime.now())
    terminada: datetime | None = None
    leidos: int = 0
    insertados: int = 0
    actualizados: int = 0
    duplicados: int = 0
    errores: int = 0
    conflictos: int = 0
    columnas_ignoradas: list[str] = field(default_factory=list)
    id: int | None = None

    def cerrar(self) -> None:
        """Marca el fin de la ejecución."""
        self.terminada = datetime.now()

    @property
    def duracion_segundos(self) -> float | None:
        """Duración en segundos, o None si aún no ha terminado."""
        if self.terminada is None:
            return None
        return (self.terminada - self.iniciada).total_seconds()

    def como_diccionario(self) -> dict:
        """Resumen legible de la ejecución, listo para JSON."""
        return {
            "id": self.id,
            "fuente": self.fuente,
            "proyecto_id": self.proyecto_id,
            "iniciada": self.iniciada.isoformat(),
            "terminada": None if self.terminada is None else self.terminada.isoformat(),
            "leidos": self.leidos,
            "insertados": self.insertados,
            "actualizados": self.actualizados,
            "duplicados": self.duplicados,
            "errores": self.errores,
            "conflictos": self.conflictos,
            "columnas_ignoradas": list(self.columnas_ignoradas),
        }
