"""Horarios de la programación automática, en lenguaje llano.

Dominio puro: qué significa «cada día a las 07:30», «cada lunes a las
09:00» o «el día 1 de cada mes a las 08:00», y cuándo toca la próxima
vez. La hora es la del sistema operativo del equipo donde corre
ETLMaster (0.10.62, punto 21 del testeo 4: «que no sea Hora Madrid,
que sea hora sistema»), detectada en el servidor y declarada en la
pestaña «6 · Programar» con su nombre, por ejemplo «Hora del sistema
(Europe/Madrid)». Los instantes se guardan y se devuelven en UTC
consciente de zona, como el resto de la aplicación; el cambio de hora
de primavera y otoño de la zona del sistema se respeta: la ejecución
cae a la hora de pared elegida en esa zona, no a una hora UTC fija
que se movería.

Compatibilidad: las programaciones guardadas antes guardaban solo la
hora de pared (frecuencia, hora, minuto, día), sin zona; desde
0.10.62 esa hora de pared se interpreta en la hora del sistema. En
un equipo cuya zona del sistema sea Europe/Madrid no cambia nada;
en otro equipo, la próxima vez se recalcula en su hora del sistema
al crear, editar, activar o tras tocar, y el historial pasado
conserva sus instantes UTC, solo se enseña en hora del sistema.

Decisiones declaradas a la persona en la interfaz:

- Mensual con día 29, 30 o 31: en los meses más cortos se ejecuta el
  último día del mes, a la misma hora.
- Si la hora elegida no existe el día del cambio de primavera (entre
  las 02:00 y las 03:00 en las zonas que saltan así), se ejecuta
  justo después del salto, a las 03:00 y pico en hora del sistema;
  si se repite en otoño, a la primera de las dos veces.

Las demás fechas de negocio de la aplicación (tipos, informes)
siguen en Europe/Madrid: este módulo solo gobierna Programar.
"""

import calendar
import os
import sys
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta, tzinfo
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from etlmaster.validaciones import validar_en_opciones, validar_entero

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

# Windows nombra las zonas a su manera en el registro; equivalencias
# IANA de las más comunes para poder enseñar el nombre y respetar el
# cambio de hora con zoneinfo. «Romance Standard Time» es la zona de
# España peninsular (mismas reglas que Europe/Madrid).
_ZONAS_WINDOWS = {
    "Romance Standard Time": "Europe/Madrid",
    "W. Europe Standard Time": "Europe/Berlin",
    "Central Europe Standard Time": "Europe/Warsaw",
    "Central European Standard Time": "Europe/Budapest",
    "GMT Standard Time": "Europe/London",
    "Greenwich Standard Time": "Atlantic/Reykjavik",
    "E. Europe Standard Time": "Europe/Chisinau",
    "FLE Standard Time": "Europe/Kyiv",
    "GTB Standard Time": "Europe/Bucharest",
    "Turkey Standard Time": "Europe/Istanbul",
    "Russian Standard Time": "Europe/Moscow",
    "UTC": "Etc/UTC",
    "Eastern Standard Time": "America/New_York",
    "Central Standard Time": "America/Chicago",
    "Mountain Standard Time": "America/Denver",
    "Pacific Standard Time": "America/Los_Angeles",
    "SA Eastern Standard Time": "America/Sao_Paulo",
    "Argentina Standard Time": "America/Argentina/Buenos_Aires",
    "Central Standard Time (Mexico)": "America/Mexico_City",
    "Tokyo Standard Time": "Asia/Tokyo",
    "China Standard Time": "Asia/Shanghai",
    "India Standard Time": "Asia/Kolkata",
    "AUS Eastern Standard Time": "Australia/Sydney",
    "New Zealand Standard Time": "Pacific/Auckland",
}


def _zona_por_nombre(nombre: str | None) -> ZoneInfo | None:
    """ZoneInfo por nombre IANA, o None si ese nombre no vale."""
    if not nombre:
        return None
    try:
        return ZoneInfo(nombre.strip().lstrip(":"))
    except (ZoneInfoNotFoundError, ValueError):
        return None


def _zona_windows() -> ZoneInfo | None:
    """Zona del sistema en Windows desde el registro, si se puede."""
    try:
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE,
            r"SYSTEM\CurrentControlSet\Control\TimeZoneInformation",
        ) as clave:
            nombre, _ = winreg.QueryValueEx(clave, "TimeZoneKeyName")
    except (ImportError, OSError):
        return None
    return _zona_por_nombre(_ZONAS_WINDOWS.get(str(nombre).strip()))


def _zona_localtime() -> ZoneInfo | None:
    """Zona del sistema en Linux/macOS desde /etc/localtime y afines."""
    try:
        destino = Path("/etc/localtime").resolve()
    except OSError:
        destino = None
    if destino is not None:
        partes = destino.parts
        if "zoneinfo" in partes:
            nombre = "/".join(partes[partes.index("zoneinfo") + 1 :])
            zona = _zona_por_nombre(nombre)
            if zona is not None:
                return zona
    try:
        nombre = Path("/etc/timezone").read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return _zona_por_nombre(nombre)


def zona_sistema() -> tzinfo:
    """Zona horaria del sistema operativo donde corre ETLMaster.

    Sin dependencias nuevas: variable TZ si nombra una zona IANA, el
    registro en Windows, /etc/localtime (o /etc/timezone) en
    Linux/macOS y, como último recurso, la zona que el propio
    Python detecta con ``astimezone().tzinfo``. Se detecta en cada
    llamada, así un cambio de zona del equipo se recoge sin
    reiniciar la aplicación.

    Returns:
        La zona del sistema; ZoneInfo siempre que se conoce su
        nombre IANA, para que el cambio de hora se respete.
    """
    zona = _zona_por_nombre(os.environ.get("TZ"))
    if zona is not None:
        return zona
    if sys.platform == "win32":
        zona = _zona_windows()
        if zona is not None:
            return zona
    else:
        zona = _zona_localtime()
        if zona is not None:
            return zona
    return datetime.now().astimezone().tzinfo or UTC


def nombre_zona(zona: tzinfo) -> str:
    """Nombre enseñable de una zona: IANA si lo tiene, si no su sigla."""
    clave = getattr(zona, "key", None)
    if clave:
        return str(clave)
    return datetime.now(zona).tzname() or ""


def etiqueta_hora_sistema(zona: tzinfo | None = None) -> str:
    """Etiqueta en llano, como «hora del sistema (Europe/Madrid)».

    Args:
        zona: zona a etiquetar; por defecto, la del sistema.

    Returns:
        La etiqueta en minúscula, lista para meter en una frase o
        capitalizar como título de campo.
    """
    zona = zona if zona is not None else zona_sistema()
    nombre = nombre_zona(zona)
    return f"hora del sistema ({nombre})" if nombre else "hora del sistema"


@dataclass(frozen=True)
class Horario:
    """Cuándo se repite una ejecución programada.

    Args:
        frecuencia: diaria, semanal o mensual.
        hora: hora de pared en la zona del sistema, de 0 a 23.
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

    def descripcion(self, zona: tzinfo | None = None) -> str:
        """El horario en una frase llana, con la zona declarada.

        Args:
            zona: zona del sistema a declarar; por defecto se
                detecta la del equipo donde corre ETLMaster.

        Returns:
            Frase como «Cada lunes a las 09:00, hora del sistema
            (Europe/Madrid)» según la zona del equipo.
        """
        if self.frecuencia == "diaria":
            cuando = "Cada día"
        elif self.frecuencia == "semanal":
            cuando = f"Cada {NOMBRES_DIA_SEMANA[self.dia_semana]}"
        else:
            cuando = f"El día {self.dia_mes} de cada mes"
            if self.dia_mes > 28:
                cuando += " (en los meses más cortos, el último día)"
        return f"{cuando} a las {self.hora_texto}, {etiqueta_hora_sistema(zona)}"


def _instante_en(fecha: date, horario: Horario, zona: tzinfo) -> datetime:
    """Instante UTC de la hora de pared elegida en una fecha local.

    Args:
        fecha: día en la zona del sistema.
        horario: hora y minuto de pared.
        zona: zona del sistema.

    Returns:
        Datetime en UTC. Si la hora no existe por el salto de
        primavera, es el primer instante tras el salto con esos
        minutos; si se repite en otoño, la primera de las dos.
    """
    pared = datetime.combine(fecha, time(horario.hora, horario.minuto))
    # fold=0 da la primera aparición en otoño; en primavera, zoneinfo
    # aplica el desplazamiento anterior al salto, lo que al volver a
    # la zona cae justo después del salto (03:xx), como se declara.
    return pared.replace(tzinfo=zona, fold=0).astimezone(UTC)


def _fechas_candidatas(horario: Horario, desde_local: date) -> list[date]:
    """Fechas locales donde puede caer la próxima ejecución.

    Args:
        horario: frecuencia y día elegidos.
        desde_local: fecha de hoy en la zona del sistema según el
            instante de partida.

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


def proxima_ejecucion(horario: Horario, desde: datetime, zona: tzinfo | None = None) -> datetime:
    """Primera ejecución estrictamente posterior a un instante.

    Args:
        horario: horario elegido por la persona, en hora de pared
            de la zona del sistema.
        desde: instante de partida, consciente de zona (si viniera sin
            zona, se entiende UTC, como en el resto de la aplicación).
        zona: zona del sistema; por defecto se detecta la del
            equipo donde corre ETLMaster.

    Returns:
        Instante en UTC de la próxima ejecución.
    """
    zona = zona if zona is not None else zona_sistema()
    if desde.tzinfo is None:
        desde = desde.replace(tzinfo=UTC)
    desde_utc = desde.astimezone(UTC)
    desde_local = desde_utc.astimezone(zona).date()
    for fecha in _fechas_candidatas(horario, desde_local):
        instante = _instante_en(fecha, horario, zona)
        if instante > desde_utc:
            return instante
    # Inalcanzable: las candidatas cubren siempre una vuelta entera.
    raise ValueError("No se ha podido calcular la próxima ejecución.")


def texto_instante(instante: datetime, zona: tzinfo | None = None) -> str:
    """Fecha y hora en llano en hora del sistema, para historial y avisos.

    Args:
        instante: instante consciente de zona.
        zona: zona del sistema; por defecto se detecta la del
            equipo donde corre ETLMaster.

    Returns:
        Texto como «lunes 15/12/2026 a las 09:00, hora del sistema
        (Europe/Madrid)» según la zona del equipo.
    """
    zona = zona if zona is not None else zona_sistema()
    if instante.tzinfo is None:
        instante = instante.replace(tzinfo=UTC)
    local = instante.astimezone(zona)
    dia = NOMBRES_DIA_SEMANA[local.weekday()]
    return (
        f"{dia} {local.day:02d}/{local.month:02d}/{local.year} "
        f"a las {local.hour:02d}:{local.minute:02d}, {etiqueta_hora_sistema(zona)}"
    )
