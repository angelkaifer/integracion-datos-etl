"""Calendarios de dominio como datos editables (híbrido por fases).

Primera fase del híbrido aprobado: el mecanismo genérico. Todo
calendario es una tabla visible con procedencia (nombre, ámbito,
vigencia, fuente, versión); las estructuras de dominio de este módulo
son datos declarados, no reglas escondidas: dicen cómo se rellena cada
día y la persona los ajusta con sus festivos, tramos y turnos.

Contenido precargado con fechas reales no hay: ningún festivo «de la
casa» se presenta como vigente. El tarifario P1–P6 es una estructura
ilustrativa, etiquetada como no normativa en cada fila que genera;
publicar contenido real exige fuente citada y fecha de consulta, y
llegará como tablas versionadas, no como constantes nuevas aquí.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class EstructuraCalendario:
    """Estructura de calendario de dominio, como dato editable.

    Args:
        clave: identificador interno estable.
        nombre: nombre en lenguaje llano.
        descripcion: qué rellena y para quién.
        ilustrativa: si su contenido es un ejemplo no normativo que la
            persona debe sustituir por el de su sitio.
    """

    clave: str
    nombre: str
    descripcion: str
    ilustrativa: bool = False

    def __post_init__(self) -> None:
        for campo in ("clave", "nombre", "descripcion"):
            valor = getattr(self, campo)
            if not isinstance(valor, str) or not valor.strip():
                raise ValueError(f"La estructura de calendario necesita «{campo}».")


ESTRUCTURAS: tuple[EstructuraCalendario, ...] = (
    EstructuraCalendario(
        "laboral",
        "Laboral con festivos",
        "Cada día marcado laborable o no según los días de semana que "
        "declares, con tus festivos y cierres por tramo encima.",
    ),
    EstructuraCalendario(
        "turnos",
        "Turnos que se repiten",
        "Un patrón de turnos que se repite (mañana, tarde, noche, "
        "descanso…) desde la fecha de inicio, con minutos "
        "planificados por día para el tiempo de planta (OEE).",
    ),
    EstructuraCalendario(
        "tarifario",
        "Periodos tarifarios P1–P6 (ejemplo ilustrativo)",
        "Una fila por hora con su periodo P1–P6 según temporada, hora "
        "y si el día es laborable o festivo. Es una estructura de "
        "ejemplo, no la tabla oficial de ninguna tarifa: sustitúyela "
        "por la de tu contrato antes de facturar con ella.",
        ilustrativa=True,
    ),
    EstructuraCalendario(
        "escolar",
        "Escolar por trimestres",
        "Cada día con su trimestre (septiembre–diciembre, "
        "enero–marzo, abril–junio, verano) y tus días no lectivos "
        "como festivos o tramos.",
        ilustrativa=True,
    ),
    EstructuraCalendario(
        "ejercicio",
        "Ejercicio que no empieza en enero",
        "Cada día con su ejercicio y su trimestre de ejercicio según "
        "el día en que empieza tu ejercicio (por ejemplo 1 de julio). "
        "Las equivalencias entre códigos de un ejercicio y otro se "
        "cruzan después con «Añadir filas a otra tabla» o «Buscar en otra "
        "tabla», como datos tuyos.",
    ),
)

# Tarifario ilustrativo como tabla de datos: temporada por mes y
# periodo por temporada, franja y día laborable o festivo. No es la
# tabla oficial de ninguna tarifa ni zona; cada fila generada lo dice.
TEMPORADA_POR_MES: dict[int, str] = {
    1: "alta",
    2: "alta",
    3: "media",
    4: "baja",
    5: "baja",
    6: "media",
    7: "alta",
    8: "baja",
    9: "media",
    10: "media",
    11: "baja",
    12: "alta",
}

FRANJA_POR_HORA: dict[int, str] = {
    **{hora: "valle" for hora in range(0, 8)},
    8: "llano",
    **{hora: "punta" for hora in range(9, 15)},
    **{hora: "llano" for hora in range(15, 18)},
    **{hora: "punta" for hora in range(18, 22)},
    22: "llano",
    23: "llano",
}

PERIODO_TARIFARIO: dict[tuple[str, str], str] = {
    ("alta", "punta"): "P1",
    ("alta", "llano"): "P2",
    ("alta", "valle"): "P3",
    ("media", "punta"): "P2",
    ("media", "llano"): "P3",
    ("media", "valle"): "P4",
    ("baja", "punta"): "P3",
    ("baja", "llano"): "P4",
    ("baja", "valle"): "P5",
}
PERIODO_FESTIVO = "P6"

TRIMESTRE_ESCOLAR_POR_MES: dict[int, str] = {
    9: "primer trimestre",
    10: "primer trimestre",
    11: "primer trimestre",
    12: "primer trimestre",
    1: "segundo trimestre",
    2: "segundo trimestre",
    3: "segundo trimestre",
    4: "tercer trimestre",
    5: "tercer trimestre",
    6: "tercer trimestre",
    7: "verano",
    8: "verano",
}

DIAS_SEMANA = (
    "lunes",
    "martes",
    "miércoles",
    "jueves",
    "viernes",
    "sábado",
    "domingo",
)


def estructura_por_clave(clave: str) -> EstructuraCalendario:
    """Estructura de calendario por su clave.

    Args:
        clave: identificador interno de la estructura.

    Returns:
        La estructura declarada en el catálogo.

    Raises:
        ValueError: si la clave no está en el catálogo, en llano.
    """
    for estructura in ESTRUCTURAS:
        if estructura.clave == clave:
            return estructura
    nombres = ", ".join(estructura.nombre for estructura in ESTRUCTURAS)
    raise ValueError(f"Ese tipo de calendario no existe: elige entre {nombres}.")


def catalogo_calendarios() -> list[dict]:
    """Catálogo de estructuras como datos, para interfaz y documentos."""
    return [
        {
            "clave": estructura.clave,
            "nombre": estructura.nombre,
            "descripcion": estructura.descripcion,
            "ilustrativa": estructura.ilustrativa,
        }
        for estructura in ESTRUCTURAS
    ]
