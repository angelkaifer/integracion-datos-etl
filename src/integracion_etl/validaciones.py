"""Validación centralizada.

Toda la validación de tipos y formatos vive aquí, una sola vez. Las
propiedades del dominio y los adaptadores de fuentes delegan en estas
funciones, que devuelven el valor ya normalizado o lanzan TypeError /
ValueError con el campo y el valor esperado.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

_LETRAS_DNI = "TRWAGMYFPDXBNJZSQVHLCKE"
_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
_DNI_RE = re.compile(r"^(\d{8})([A-Za-z])$")
CANALES = ("web", "tienda", "telefono", "marketplace")


def _is_str(valor: object, campo: str) -> str:
    """Devuelve el valor como texto no vacío o lanza TypeError/ValueError."""
    if not isinstance(valor, str):
        raise TypeError(f"{campo}: se esperaba texto, recibido {type(valor).__name__}")
    texto = valor.strip()
    if not texto:
        raise ValueError(f"{campo}: no puede estar vacío")
    return texto


def validar_texto(valor: object, campo: str) -> str:
    """Texto no vacío con espacios internos colapsados a uno."""
    return " ".join(_is_str(valor, campo).split())


def validar_email(valor: object, campo: str = "email") -> str:
    """Email normalizado a minúsculas y con formato válido."""
    email = _is_str(valor, campo).lower()
    if not _EMAIL_RE.match(email):
        raise ValueError(f"{campo}: formato de email no válido: {valor!r}")
    return email


def validar_dni(valor: object, campo: str = "dni") -> str:
    """DNI español normalizado (8 dígitos + letra de control correcta)."""
    texto = _is_str(valor, campo).upper().replace("-", "").replace(" ", "")
    coincidencia = _DNI_RE.match(texto)
    if not coincidencia:
        raise ValueError(f"{campo}: se esperaba 8 dígitos y una letra: {valor!r}")
    numero, letra = coincidencia.groups()
    if _LETRAS_DNI[int(numero) % 23] != letra:
        raise ValueError(f"{campo}: letra de control incorrecta: {valor!r}")
    return texto


def validar_opcional_texto(valor: object, campo: str) -> str | None:
    """Texto opcional: None o cadena vacía se convierten en None."""
    if valor is None:
        return None
    if isinstance(valor, str) and not valor.strip():
        return None
    return validar_texto(valor, campo)


def validar_opcional_dni(valor: object, campo: str = "dni") -> str | None:
    """DNI opcional: None o cadena vacía se convierten en None."""
    if valor is None:
        return None
    if isinstance(valor, str) and not valor.strip():
        return None
    return validar_dni(valor, campo)


def validar_decimal(valor: object, campo: str) -> Decimal:
    """Decimal a partir de texto, entero o float; admite coma decimal."""
    if isinstance(valor, bool):
        raise TypeError(f"{campo}: se esperaba un número, recibido bool")
    if isinstance(valor, Decimal):
        numero = valor
    elif isinstance(valor, (int, float)):
        numero = Decimal(str(valor))
    elif isinstance(valor, str):
        try:
            numero = Decimal(valor.strip().replace(",", "."))
        except InvalidOperation:
            raise ValueError(f"{campo}: no es un número válido: {valor!r}") from None
    else:
        raise TypeError(f"{campo}: se esperaba un número, recibido {type(valor).__name__}")
    if not numero.is_finite():
        raise ValueError(f"{campo}: el número debe ser finito")
    return numero


def validar_importe(valor: object, campo: str = "importe") -> Decimal:
    """Importe mayor que cero, redondeado a céntimos."""
    numero = validar_decimal(valor, campo)
    if numero <= 0:
        raise ValueError(f"{campo}: debe ser mayor que 0, recibido {numero}")
    return numero.quantize(Decimal("0.01"))


def validar_fecha(valor: object, campo: str = "fecha") -> date:
    """Fecha a partir de date, datetime o texto ISO (AAAA-MM-DD) o D/M/AAAA."""
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    texto = _is_str(valor, campo)
    try:
        return date.fromisoformat(texto)
    except ValueError:
        pass
    for formato in ("%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(texto, formato).date()
        except ValueError:
            continue
    raise ValueError(f"{campo}: se esperaba una fecha AAAA-MM-DD o DD/MM/AAAA: {valor!r}") from None


def validar_opcional_fecha(valor: object, campo: str = "fecha") -> date | None:
    """Fecha opcional: None o cadena vacía se convierten en None."""
    if valor is None:
        return None
    if isinstance(valor, str) and not valor.strip():
        return None
    return validar_fecha(valor, campo)


def validar_opcional_decimal(valor: object, campo: str) -> Decimal | None:
    """Decimal opcional: None o cadena vacía se convierten en None."""
    if valor is None:
        return None
    if isinstance(valor, str) and not valor.strip():
        return None
    return validar_decimal(valor, campo)


def validar_booleano(valor: object, campo: str = "valor") -> bool:
    """Booleano a partir de bool, número 0/1 o texto sí/no/true/false."""
    if isinstance(valor, bool):
        return valor
    if isinstance(valor, (int, float)) and not isinstance(valor, bool):
        if valor in (0, 1):
            return valor == 1
        raise ValueError(f"{campo}: se esperaba sí/no, 0/1 o true/false: {valor!r}")
    if isinstance(valor, str):
        texto = valor.strip().lower()
        if texto in ("sí", "si", "true", "verdadero", "1"):
            return True
        if texto in ("no", "false", "falso", "0"):
            return False
    raise TypeError(f"{campo}: se esperaba un booleano, recibido {valor!r}")


def validar_opcional_booleano(valor: object, campo: str = "valor") -> bool | None:
    """Booleano opcional: None o cadena vacía se convierten en None."""
    if valor is None:
        return None
    if isinstance(valor, str) and not valor.strip():
        return None
    return validar_booleano(valor, campo)


def validar_nombre_campo(valor: object, campo: str = "nombre") -> str:
    """Nombre de campo o tabla: minúsculas, letras, dígitos y guion bajo.

    Empieza por letra. Es el nombre que tendrá la columna en la base de
    datos, así que no admite espacios ni tildes ni caracteres especiales.
    """
    texto = _is_str(valor, campo).lower()
    if not re.match(r"^[a-z][a-z0-9_]{0,63}$", texto):
        raise ValueError(
            f"{campo}: se esperaba un nombre en minúsculas (letras, dígitos "
            f"y guion bajo, empezando por letra): {valor!r}"
        )
    return texto


def validar_canal(valor: object, campo: str = "canal") -> str:
    """Canal de venta de la lista cerrada."""
    texto = _is_str(valor, campo).lower()
    if texto not in CANALES:
        raise ValueError(f"{campo}: se esperaba uno de {CANALES}, recibido {valor!r}")
    return texto


def validar_entero(valor: object, campo: str) -> int:
    """Entero (bool no cuenta como entero)."""
    if isinstance(valor, bool) or not isinstance(valor, int):
        raise TypeError(f"{campo}: se esperaba un entero, recibido {type(valor).__name__}")
    return valor
