"""Horarios de la programación automática, en lenguaje llano.

Dominio puro: qué significa «cada día a las 07:30», «de lunes a
viernes a las 07:30 y a las 14:00» (G2.1: laborables y varias horas
el mismo día en una sola programación), «cada lunes a las 09:00» o
«el día 1 de cada mes a las 08:00», y cuándo toca la próxima vez.
Cada hora elegida es una vez distinta, con su próxima y su historial;
la misma hora repetida cuenta una sola vez, para no traer dos veces
lo mismo a la misma hora prevista. Laborables es de lunes a viernes:
sábado y domingo no toca, sin festivos (no se conocen los de cada
empresa; quien los necesite pausa o edita). La hora es la del
sistema operativo del equipo donde corre ETLMaster (0.10.62, punto
21 del testeo 4: «que no sea Hora Madrid,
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
import re
import sys
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta, tzinfo
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from etlmaster.validaciones import validar_en_opciones, validar_entero

FRECUENCIAS = ("diaria", "laborables", "semanal", "mensual")
# Tope declarado de horas el mismo día en una programación (G2.1):
# cada media hora cabría; más ya no es un horario de empresa legible.
MAX_HORAS_DIA = 48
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
    limpio = nombre.strip().lstrip(":")
    if "zoneinfo/" in limpio:
        limpio = limpio.split("zoneinfo/", 1)[1]
    try:
        return ZoneInfo(limpio)
    except (ZoneInfoNotFoundError, ValueError):
        return None


class _ZonaPosix(tzinfo):
    """Zona desde una regla POSIX de ``TZ`` (``CET-1CEST,M3.5.0,M10.5.0/3``).

    En contenedores y servidores es habitual fijar ``TZ`` con la
    regla POSIX en vez del nombre IANA; ignorarla dejaba Programar
    en la zona de /etc/localtime, no en la declarada. El signo del
    desplazamiento POSIX va al revés que el UTC (``CET-1`` es UTC+1).
    """

    def __init__(
        self,
        nombre_std: str,
        desplazamiento_std: timedelta,
        nombre_dst: str | None = None,
        desplazamiento_dst: timedelta | None = None,
        inicio: tuple | None = None,
        fin: tuple | None = None,
    ) -> None:
        self._nombre_std = nombre_std
        self._std = desplazamiento_std
        self._nombre_dst = nombre_dst
        self._dst = desplazamiento_dst
        self._inicio = inicio
        self._fin = fin

    @property
    def key(self) -> str:
        if self._nombre_dst:
            return f"{self._nombre_std}/{self._nombre_dst} (regla TZ)"
        return f"{self._nombre_std} (regla TZ)"

    def _transicion(self, anio: int, regla: tuple) -> datetime:
        """Instante de pared en que cambia la hora ese año."""
        tipo, datos, hora = regla
        if tipo == "mes":
            mes, semana, dia_semana = datos
            primero = date(anio, mes, 1)
            # Día de semana POSIX: 0 domingo; Python: lunes 0.
            objetivo = (dia_semana + 6) % 7
            dia = 1 + (objetivo - primero.weekday()) % 7 + (semana - 1) * 7
            if dia > calendar.monthrange(anio, mes)[1]:
                dia -= 7
            fecha = date(anio, mes, dia)
        elif tipo == "julian_sin_bisiesto":
            fecha = date(anio, 1, 1) + timedelta(days=datos - 1)
            if calendar.isleap(anio) and datos > 59:
                fecha += timedelta(days=1)
        else:  # julian con bisiesto, desde 0
            fecha = date(anio, 1, 1) + timedelta(days=datos)
        return datetime(fecha.year, fecha.month, fecha.day) + hora

    def _es_verano_utc(self, instante_utc: datetime) -> bool:
        """True si en ese instante UTC rige el horario de verano.

        Las transiciones POSIX se declaran en hora de pared anterior
        al cambio: la de primavera en hora estándar y la de otoño en
        hora de verano. Pasadas a UTC, el estado es el del último
        cambio, en cualquier hemisferio.
        """
        if self._dst is None or self._inicio is None or self._fin is None:
            return False
        cambios: list[tuple[datetime, bool]] = []
        for anio in (instante_utc.year - 1, instante_utc.year, instante_utc.year + 1):
            cambios.append((self._transicion(anio, self._inicio) - self._std, True))
            cambios.append((self._transicion(anio, self._fin) - self._dst, False))
        verano = False
        for cuando, es_inicio in sorted(cambios):
            if cuando <= instante_utc:
                verano = es_inicio
        return verano

    def _es_verano(self, momento: datetime) -> bool:
        return self.utcoffset(momento) == self._dst and self._dst is not None

    def utcoffset(self, momento: datetime | None) -> timedelta:
        if momento is None or self._dst is None:
            return self._std
        pared = momento.replace(tzinfo=None)
        # Candidatos: la pared leída en estándar y en verano. En el
        # hueco de primavera (02:30 no existe) ninguno vale y manda
        # fold como zoneinfo: fold=0 estándar, con lo que al pasar a
        # UTC y volver cae 03:30; en la repetida de otoño valen los
        # dos y fold=0 es la primera (verano).
        vale_std = not self._es_verano_utc(pared - self._std)
        vale_dst = self._es_verano_utc(pared - self._dst)
        if vale_std and vale_dst:
            return self._std if momento.fold else self._dst
        if not vale_std and not vale_dst:
            return self._dst if momento.fold else self._std
        return self._dst if vale_dst else self._std

    def dst(self, momento: datetime | None) -> timedelta:
        if momento is None or self._dst is None:
            return timedelta(0)
        return self.utcoffset(momento) - self._std

    def tzname(self, momento: datetime | None) -> str:
        if momento is not None and self._es_verano(momento) and self._nombre_dst:
            return self._nombre_dst
        return self._nombre_std

    def fromutc(self, momento: datetime) -> datetime:
        if momento.tzinfo is not self:
            raise ValueError("fromutc() necesita un datetime en esta zona")
        instante_utc = momento.replace(tzinfo=None)
        desplazamiento = self._dst if self._es_verano_utc(instante_utc) else self._std
        assert desplazamiento is not None
        pared = instante_utc + desplazamiento
        resultado = pared.replace(tzinfo=self)
        # Segunda vuelta de la hora repetida de otoño: fold=1.
        if desplazamiento == self._std and self.utcoffset(resultado) != desplazamiento:
            resultado = resultado.replace(fold=1)
        return resultado


def _desplazamiento_posix(texto: str) -> timedelta | None:
    """Desplazamiento POSIX «-1», «5», «-05:30» como offset UTC real."""
    coincidencia = re.fullmatch(r"([+-]?)(\d{1,2})(?::(\d{1,2}))?(?::(\d{1,2}))?", texto)
    if not coincidencia:
        return None
    signo, horas, minutos, segundos = coincidencia.groups()
    if int(horas) > 24 or int(minutos or 0) > 59 or int(segundos or 0) > 59:
        return None
    total = timedelta(hours=int(horas), minutes=int(minutos or 0), seconds=int(segundos or 0))
    # En POSIX el signo va al revés: «CET-1» suma una hora a UTC.
    return total if signo == "-" else -total


def _regla_posix(texto: str) -> tuple | None:
    """Regla de cambio «M3.5.0/2», «J96» o «95» con su hora."""
    regla, _, hora_texto = texto.partition("/")
    hora = timedelta(hours=2)
    if hora_texto:
        desplazamiento = _desplazamiento_posix(hora_texto)
        if desplazamiento is None:
            return None
        hora = -desplazamiento  # aquí es hora de pared, no offset
    coincidencia = re.fullmatch(r"M(\d{1,2})\.(\d)\.(\d)", regla)
    if coincidencia:
        mes, semana, dia = (int(parte) for parte in coincidencia.groups())
        if not (1 <= mes <= 12 and 1 <= semana <= 5 and 0 <= dia <= 6):
            return None
        return ("mes", (mes, semana, dia), hora)
    coincidencia = re.fullmatch(r"J(\d{1,3})", regla)
    if coincidencia and 1 <= int(coincidencia.group(1)) <= 365:
        return ("julian_sin_bisiesto", int(coincidencia.group(1)), hora)
    if regla.isdigit() and int(regla) <= 365:
        return ("julian", int(regla), hora)
    return None


def _zona_posix(texto: str | None) -> _ZonaPosix | None:
    """Zona desde ``TZ`` en formato POSIX, o None si no lo es."""
    if not texto:
        return None
    limpio = texto.strip().lstrip(":")
    patron = re.compile(
        r"^(<[^>]+>|[A-Za-z]{3,})([+-]?\d{1,2}(?::\d{1,2}){0,2})"
        r"(?:(<[^>]+>|[A-Za-z]{3,})([+-]?\d{1,2}(?::\d{1,2}){0,2})?"
        r"(?:,([^,]+),([^,]+))?)?$"
    )
    coincidencia = patron.match(limpio)
    if not coincidencia:
        return None
    nombre_std, offset_std, nombre_dst, offset_dst, inicio, fin = coincidencia.groups()
    desplazamiento_std = _desplazamiento_posix(offset_std)
    if desplazamiento_std is None:
        return None
    nombre_std = nombre_std.strip("<>")
    if not nombre_dst:
        return _ZonaPosix(nombre_std, desplazamiento_std)
    desplazamiento_dst = (
        _desplazamiento_posix(offset_dst) if offset_dst else desplazamiento_std + timedelta(hours=1)
    )
    if desplazamiento_dst is None:
        return None
    if inicio and fin:
        regla_inicio, regla_fin = _regla_posix(inicio), _regla_posix(fin)
        if regla_inicio is None or regla_fin is None:
            return None
    else:
        # Sin reglas, la POSIX manda las de EE. UU. por defecto.
        regla_inicio = _regla_posix("M3.2.0/2")
        regla_fin = _regla_posix("M11.1.0/2")
    return _ZonaPosix(
        nombre_std,
        desplazamiento_std,
        nombre_dst.strip("<>"),
        desplazamiento_dst,
        regla_inicio,
        regla_fin,
    )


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
    zona_posix = _zona_posix(os.environ.get("TZ"))
    if zona_posix is not None:
        return zona_posix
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
        frecuencia: diaria, laborables (de lunes a viernes), semanal
            o mensual.
        hora: primera hora de pared en la zona del sistema, de 0 a 23.
            Se conserva como campo propio por compatibilidad con lo
            guardado antes de G2.1, que solo tenía una hora.
        minuto: minuto de la primera hora, de 0 a 59.
        dia_semana: solo en semanal; 0 es lunes y 6 es domingo.
        dia_mes: solo en mensual; de 1 a 31, con recorte al último
            día en los meses más cortos.
        horas: todas las horas del día como pares (hora, minuto);
            si viene vacío vale solo (hora, minuto), como antes.
            Se ordenan y la repetida cuenta una sola vez; la primera
            manda en ``hora``/``minuto``.
    """

    frecuencia: str
    hora: int
    minuto: int
    dia_semana: int | None = None
    dia_mes: int | None = None
    horas: tuple[tuple[int, int], ...] = ()

    def __post_init__(self) -> None:
        """Valida el horario con mensajes en llano.

        Raises:
            TypeError: si algún valor no es del tipo esperado.
            ValueError: si la frecuencia no existe, una hora no cabe
                en un día, hay más horas de las declaradas o falta
                el día que pide la frecuencia.
        """
        object.__setattr__(
            self, "frecuencia", validar_en_opciones(self.frecuencia, "frecuencia", FRECUENCIAS)
        )
        object.__setattr__(self, "hora", validar_entero(self.hora, "hora", minimo=0, maximo=23))
        object.__setattr__(
            self, "minuto", validar_entero(self.minuto, "minuto", minimo=0, maximo=59)
        )
        crudas = self.horas or ((self.hora, self.minuto),)
        if isinstance(crudas, (str, bytes)) or not hasattr(crudas, "__iter__"):
            raise TypeError(
                "«horas» debe ser una lista de horas (hora, minuto); "
                f"se ha recibido {type(crudas).__name__}."
            )
        pares = []
        for par in crudas:
            try:
                hora_par, minuto_par = par
            except (TypeError, ValueError):
                raise ValueError(
                    "Cada hora debe venir como hora y minuto, por ejemplo 07:30."
                ) from None
            pares.append((
                validar_entero(hora_par, "hora", minimo=0, maximo=23),
                validar_entero(minuto_par, "minuto", minimo=0, maximo=59),
            ))
        if not pares:
            raise ValueError("Elige al menos una hora para la programación.")
        # Ordenadas y sin repetir: la misma hora prevista no trae
        # dos veces lo mismo (G2.1 matriz 2).
        unicas = tuple(sorted(set(pares)))
        if len(unicas) > MAX_HORAS_DIA:
            raise ValueError(
                f"Como mucho {MAX_HORAS_DIA} horas el mismo día en una "
                "programación; quita alguna o crea otra programación."
            )
        object.__setattr__(self, "horas", unicas)
        object.__setattr__(self, "hora", unicas[0][0])
        object.__setattr__(self, "minuto", unicas[0][1])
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
        """La primera hora como «07:30», tal cual se eligió."""
        return f"{self.hora:02d}:{self.minuto:02d}"

    @property
    def horas_texto(self) -> list[str]:
        """Todas las horas del día como «07:30», en orden."""
        return [f"{hora:02d}:{minuto:02d}" for hora, minuto in self.horas]

    def descripcion(self, zona: tzinfo | None = None) -> str:
        """El horario en una frase llana, con la zona declarada.

        Args:
            zona: zona del sistema a declarar; por defecto se
                detecta la del equipo donde corre ETLMaster.

        Returns:
            Frase como «De lunes a viernes a las 07:30 y a las
            14:00, hora del sistema (Europe/Madrid)» según la zona
            del equipo.
        """
        if self.frecuencia == "diaria":
            cuando = "Cada día"
        elif self.frecuencia == "laborables":
            cuando = "De lunes a viernes"
        elif self.frecuencia == "semanal":
            cuando = f"Cada {NOMBRES_DIA_SEMANA[self.dia_semana]}"
        else:
            cuando = f"El día {self.dia_mes} de cada mes"
            if self.dia_mes > 28:
                cuando += " (en los meses más cortos, el último día)"
        textos = self.horas_texto
        if len(textos) == 1:
            a_las = f"a las {textos[0]}"
        else:
            a_las = ", ".join(f"a las {texto}" for texto in textos[:-1])
            a_las += f" y a las {textos[-1]}"
        return f"{cuando} {a_las}, {etiqueta_hora_sistema(zona)}"


def _instante_en(fecha: date, hora: int, minuto: int, zona: tzinfo) -> datetime:
    """Instante UTC de una hora de pared elegida en una fecha local.

    Args:
        fecha: día en la zona del sistema.
        hora: hora de pared elegida.
        minuto: minuto elegido.
        zona: zona del sistema.

    Returns:
        Datetime en UTC. Si la hora no existe por el salto de
        primavera, es el primer instante tras el salto con esos
        minutos; si se repite en otoño, la primera de las dos.
    """
    pared = datetime.combine(fecha, time(hora, minuto))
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
    if horario.frecuencia == "laborables":
        # De lunes a viernes: una semana larga cubre el fin de
        # semana entero y el cambio de hora caiga donde caiga.
        return [
            fecha
            for dias in range(10)
            if (fecha := desde_local + timedelta(days=dias)).weekday() < 5
        ]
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

    Con varias horas el mismo día, la próxima es la primera de esas
    horas que aún no ha pasado; tras la última, la primera del día
    siguiente que toque (en laborables, el lunes tras el viernes).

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
        for hora, minuto in horario.horas:
            instante = _instante_en(fecha, hora, minuto, zona)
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
