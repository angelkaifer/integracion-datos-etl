"""Horarios de la programación automática, en lenguaje llano (0.10.55).

Dominio puro: qué significa «cada día a las 07:30», «cada lunes a las
09:00» o «el día 1 de cada mes a las 08:00», y cuándo toca la próxima
vez. La hora es siempre la de negocio, Europe/Madrid, declarada en la
pestaña «6 · Programar»; los instantes se guardan y se devuelven en
UTC consciente de zona, como el resto de la aplicación. El cambio de
hora de primavera y otoño se respeta: la ejecución cae a la hora de
pared elegida en Madrid, no a una hora UTC fija que se movería.

Decisiones declaradas a la persona en la interfaz:

- Mensual con día 29, 30 o 31: en los meses más cortos se ejecuta el
  último día del mes, a la misma hora.
- Si la hora elegida no existe el día del cambio de primavera (entre
  las 02:00 y las 03:00), se ejecuta justo después del salto, a las
  03:00 y pico en hora de Madrid; si se repite en otoño, a la primera
  de las dos veces.
"""

import calendar
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from etlmaster.validaciones import validar_en_opciones, validar_entero

ZONA_NEGOCIO = ZoneInfo("Europe/Madrid")
FRECUENCIAS = ("diaria", "semanal", "mensual")
NOMBRES_DIA_SEMANA = (
    "lunes",
    "martes",
    "miércoles",
    "jueves",
    "viernes",
    "sábado",
    "domingo",
)


@dataclass(frozen=True)
class Horario:
    """Cuándo se repite una ejecución programada.

    Args:
        frecuencia: diaria, semanal o mensual.
        hora: hora de pared en Europe/Madrid, de 0 a 23.
        minuto: minuto, de 0 a 59.
        dia_semana: solo en semanal; 0 es lunes y 6 es domingo.
        dia_mes: solo en mensual; de 1 a 31, con recorte al último
            día en los meses más cortos.
    """

    frecuencia: str
    hora: int
    minuto: int
    dia_semana: int | None = None
    dia_mes: int | None = None

    def __post_init__(self) -> None:
        """Valida el horario con mensajes en llano.

        Raises:
            TypeError: si algún valor no es del tipo esperado.
            ValueError: si la frecuencia no existe, la hora no cabe en
                un día o falta el día que pide la frecuencia.
        """
        object.__setattr__(
            self, "frecuencia", validar_en_opciones(self.frecuencia, "frecuencia", FRECUENCIAS)
        )
        object.__setattr__(self, "hora", validar_entero(self.hora, "hora", minimo=0, maximo=23))
        object.__setattr__(
            self, "minuto", validar_entero(self.minuto, "minuto", minimo=0, maximo=59)
        )
        if self.frecuencia == "semanal":
            if self.dia_semana is None:
                raise ValueError("Elige el día de la semana para la programación semanal.")
            object.__setattr__(
                self,
                "dia_semana",
                validar_entero(self.dia_semana, "día de la semana", minimo=0, maximo=6),
            )
            object.__setattr__(self, "dia_mes", None)
        elif self.frecuencia == "mensual":
            if self.dia_mes is None:
                raise ValueError("Elige el día del mes para la programación mensual.")
            object.__setattr__(
                self, "dia_mes", validar_entero(self.dia_mes, "día del mes", minimo=1, maximo=31)
            )
            object.__setattr__(self, "dia_semana", None)
        else:
            object.__setattr__(self, "dia_semana", None)
            object.__setattr__(self, "dia_mes", None)

    @property
    def hora_texto(self) -> str:
        """La hora como «07:30», para enseñarla tal cual se eligió."""
        return f"{self.hora:02d}:{self.minuto:02d}"

    def descripcion(self) -> str:
        """El horario en una frase llana, con la zona declarada.

        Returns:
            Frase como «Cada lunes a las 09:00 (hora de Madrid)».
        """
        if self.frecuencia == "diaria":
            cuando = "Cada día"
        elif self.frecuencia == "semanal":
            cuando = f"Cada {NOMBRES_DIA_SEMANA[self.dia_semana]}"
        else:
            cuando = f"El día {self.dia_mes} de cada mes"
            if self.dia_mes > 28:
                cuando += " (en los meses más cortos, el último día)"
        return f"{cuando} a las {self.hora_texto} (hora de Madrid)"


def _instante_en(fecha: date, horario: Horario) -> datetime:
    """Instante UTC de la hora de pared elegida en una fecha de Madrid.

    Args:
        fecha: día en Europe/Madrid.
        horario: hora y minuto de pared.

    Returns:
        Datetime en UTC. Si la hora no existe por el salto de
        primavera, es el primer instante tras el salto con esos
        minutos; si se repite en otoño, la primera de las dos.
    """
    pared = datetime.combine(fecha, time(horario.hora, horario.minuto))
    # fold=0 da la primera aparición en otoño; en primavera, zoneinfo
    # aplica el desplazamiento anterior al salto, lo que al volver a
    # Madrid cae justo después del salto (03:xx), como se declara.
    return pared.replace(tzinfo=ZONA_NEGOCIO, fold=0).astimezone(UTC)


def _fechas_candidatas(horario: Horario, desde_local: date) -> list[date]:
    """Fechas de Madrid donde puede caer la próxima ejecución.

    Args:
        horario: frecuencia y día elegidos.
        desde_local: fecha de hoy en Madrid según el instante de partida.

    Returns:
        Fechas en orden, suficientes para encontrar siempre una futura.
    """
    if horario.frecuencia == "diaria":
        return [desde_local + timedelta(days=dias) for dias in range(3)]
    if horario.frecuencia == "semanal":
        avance = (horario.dia_semana - desde_local.weekday()) % 7
        primera = desde_local + timedelta(days=avance)
        return [primera, primera + timedelta(days=7)]
    fechas = []
    anio, mes = desde_local.year, desde_local.month
    for _ in range(3):
        ultimo = calendar.monthrange(anio, mes)[1]
        fechas.append(date(anio, mes, min(horario.dia_mes, ultimo)))
        mes += 1
        if mes == 13:
            anio, mes = anio + 1, 1
    return fechas


def proxima_ejecucion(horario: Horario, desde: datetime) -> datetime:
    """Primera ejecución estrictamente posterior a un instante.

    Args:
        horario: horario elegido por la persona.
        desde: instante de partida, consciente de zona (si viniera sin
            zona, se entiende UTC, como en el resto de la aplicación).

    Returns:
        Instante en UTC de la próxima ejecución.
    """
    if desde.tzinfo is None:
        desde = desde.replace(tzinfo=UTC)
    desde_utc = desde.astimezone(UTC)
    desde_local = desde_utc.astimezone(ZONA_NEGOCIO).date()
    for fecha in _fechas_candidatas(horario, desde_local):
        instante = _instante_en(fecha, horario)
        if instante > desde_utc:
            return instante
    # Inalcanzable: las candidatas cubren siempre una vuelta entera.
    raise ValueError("No se ha podido calcular la próxima ejecución.")


def texto_instante_madrid(instante: datetime) -> str:
    """Fecha y hora en llano en Europe/Madrid, para historial y avisos.

    Args:
        instante: instante consciente de zona.

    Returns:
        Texto como «lunes 15/12/2026 a las 09:00 (hora de Madrid)».
    """
    if instante.tzinfo is None:
        instante = instante.replace(tzinfo=UTC)
    local = instante.astimezone(ZONA_NEGOCIO)
    dia = NOMBRES_DIA_SEMANA[local.weekday()]
    return (
        f"{dia} {local.day:02d}/{local.month:02d}/{local.year} "
        f"a las {local.hour:02d}:{local.minute:02d} (hora de Madrid)"
    )
