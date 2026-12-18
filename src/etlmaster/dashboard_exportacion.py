"""Foto de exportación del Dashboard (F5 Grupo 1).

La verdad congelada que consumirán PDF/PNG/HTML/CSV (G2-G5): una
sola foto compuesta en servidor desde el estado que se está viendo.
Este módulo guarda solo la pieza pura y declarada de personales
(propuesta D2 de la matriz G1): qué nombres de columna se tratan
como personales por defecto. La marca persistente por columna es
F7; aquí la detección es una red por nombre, declarada en la propia
foto, y un nombre raro no detectado es riesgo residual declarado,
no escondido. Sin formatos, sin ventana y sin enlaces: compartir
es archivo local y nadie se conecta.
"""
import re
import unicodedata
from typing import Any

# Nombres conocidos declarados (D2): se casa por partes del nombre
# normalizado (sin acentos ni mayúsculas), así ``cliente_email`` y
# ``email_cliente`` caen igual. Es dato declarado, no constante
# escondida: la foto lista las columnas ocultadas y este criterio.
NOMBRES_PERSONALES_CONOCIDOS = (
    "dni", "nie", "pasaporte", "documento_identidad",
    "correo", "email", "e_mail", "mail",
    "telefono", "movil", "celular", "whatsapp",
    "iban", "tarjeta", "cuenta_bancaria",
    "nombre", "apellidos", "apellido",
    "direccion", "domicilio", "calle",
    "nacimiento", "fecha_nacimiento",
    "seguridad_social", "nuss",
)

# Partes que por sí solas no hacen personal a una columna cuando van
# acompañadas de otra cosa de negocio: «nombre_producto» es el
# producto, no una persona. Solo «nombre»/«apellidos» a secas o con
# dueño persona (cliente_nombre, nombre_cliente…) cuentan.
_DUENOS_PERSONA = (
    "cliente", "persona", "empleado", "trabajador", "usuario",
    "contacto", "titular", "paciente", "alumno", "socio",
    "proveedor_contacto", "responsable",
)
_NOMBRES_DE_PERSONA = ("nombre", "apellidos", "apellido")

TEXTO_PERSONAL_OCULTO = "••• (dato personal oculto)"

_PATRON_URL = re.compile(r"https?://\S+|www\.\S+", re.IGNORECASE)
# Rutas del equipo en textos libres (procedencia manual, títulos):
# la foto es documento para entregar, no lleva dónde vive el dato.
_PATRON_RUTA = re.compile(
    r"(?:[A-Za-z]:\\[^\s\"']+|/(?:home|Users|tmp|var|etc|opt)/[^\s\"']+)")


def _normalizar(nombre: Any) -> str:
    texto = unicodedata.normalize("NFKD", str(nombre or ""))
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", "_", texto.casefold()).strip("_")


def es_columna_personal(nombre: Any) -> bool:
    """¿El nombre casa con los personales conocidos declarados?

    Casa por partes: ``cliente_email``, ``email_cliente`` y
    ``telefono_movil`` caen; ``nombre_producto`` no (es negocio) y
    ``cliente_nombre`` sí. ``importe`` o ``canal`` nunca.
    """
    normalizado = _normalizar(nombre)
    if not normalizado:
        return False
    partes = normalizado.split("_")
    for conocido in NOMBRES_PERSONALES_CONOCIDOS:
        if conocido in _NOMBRES_DE_PERSONA:
            continue
        if "_" in conocido:
            if conocido in normalizado:
                return True
        elif conocido in partes:
            return True
    if any(parte in _NOMBRES_DE_PERSONA for parte in partes):
        if len(partes) == 1:
            return True
        if any(dueno in normalizado for dueno in _DUENOS_PERSONA):
            return True
    return False


def columnas_personales(nombres: Any) -> list[str]:
    """Columnas personales de una lista de nombres, en su orden."""
    vistas: list[str] = []
    for nombre in nombres or []:
        if isinstance(nombre, str) and es_columna_personal(nombre) \
                and nombre not in vistas:
            vistas.append(nombre)
    return vistas


def sin_enlaces_ni_rutas(valor: Any) -> Any:
    """Quita URLs y rutas del equipo de cualquier texto de la foto.

    La foto no contiene enlaces del programa ni referencias que
    exijan conectarse (matriz G1 punto 17) ni rutas del equipo
    (punto 14): si un texto libre los trae, se sustituyen por su
    declaración en llano, nunca viajan tal cual.
    """
    if isinstance(valor, dict):
        return {clave: sin_enlaces_ni_rutas(item)
                for clave, item in valor.items()}
    if isinstance(valor, list | tuple):
        return [sin_enlaces_ni_rutas(item) for item in valor]
    if isinstance(valor, str):
        texto = _PATRON_URL.sub(
            "[enlace omitido: la foto es un archivo local]", valor)
        return _PATRON_RUTA.sub("[ruta del equipo omitida]", texto)
    return valor


def _normalizar_con_mapa(texto: str) -> tuple[str, list[int]]:
    """Texto sin caja ni acentos y mapa a posiciones del original.

    Cada carácter normalizado recuerda de qué posición del texto
    original salió, para tapar el tramo original exacto aunque la
    variante cambie caja o acentos (corrección QA 0.11.145 P8:
    «MARIA GARCIA» y «maria garcía» son el mismo valor personal
    que «María García» y no deben escaparse en título o texto).
    """
    caracteres: list[str] = []
    mapa: list[int] = []
    for indice, caracter in enumerate(texto):
        for pieza in unicodedata.normalize(
                "NFKD", caracter.casefold()):
            if unicodedata.combining(pieza):
                continue
            caracteres.append(pieza)
            mapa.append(indice)
    return "".join(caracteres), mapa


def _tapar_variantes(texto: str, agujas_norm: list[str]) -> str:
    """Sustituye por la marca todo tramo que case sin caja/acentos.

    Una sola pasada sobre el original: los tramos de todas las
    agujas se recogen, se quedan los más largos sin solapar y se
    sustituyen; la marca puesta nunca se vuelve a buscar.
    """
    normalizado, mapa = _normalizar_con_mapa(texto)
    tramos: list[tuple[int, int]] = []
    for aguja in agujas_norm:
        inicio = normalizado.find(aguja)
        while inicio != -1:
            fin_norm = inicio + len(aguja)
            fin = mapa[fin_norm - 1] + 1
            # Acentos combinantes tras el último carácter también
            # son parte del tramo tapado, no quedan sueltos.
            while fin < len(texto) \
                    and unicodedata.combining(texto[fin]):
                fin += 1
            tramos.append((mapa[inicio], fin))
            inicio = normalizado.find(aguja, fin_norm)
    if not tramos:
        return texto
    tramos.sort(key=lambda tramo: (tramo[0], -(tramo[1] - tramo[0])))
    elegidos: list[tuple[int, int]] = []
    for tramo in tramos:
        if elegidos and tramo[0] < elegidos[-1][1]:
            continue
        elegidos.append(tramo)
    partes: list[str] = []
    cursor = 0
    for inicio, fin in elegidos:
        partes.append(texto[cursor:inicio])
        partes.append(TEXTO_PERSONAL_OCULTO)
        cursor = fin
    partes.append(texto[cursor:])
    return "".join(partes)


def ocultar_valores_personales(
    valor: Any, columnas: list[str], valores: set[str]
) -> Any:
    """Oculta personales en la foto entera, no solo en el detalle.

    - Una clave que es columna personal desaparece (su nombre se
      declara en la lista de ocultadas, sus valores no viajan);
      casa sin caja ni acentos, como los valores.
    - Un texto que contiene un valor personal sembrado (etiqueta de
      gráfico, recorte declarado, título) lo sustituye por la marca
      de oculto: la cifra agregada queda, la persona no. La
      búsqueda es insensible a caja y acentos: la variante de un
      título tecleado a mano no se escapa (QA 0.11.145 P8).
    Valores de menos de 3 caracteres no se buscan como subtexto
    (taparían media foto); su columna igualmente desaparece.
    """
    if not columnas:
        return valor
    columnas_norm = {_normalizar(columna) for columna in columnas}
    agujas_norm = sorted(
        {_normalizar_con_mapa(v)[0] for v in valores
         if len(v) >= 3 and len(_normalizar_con_mapa(v)[0]) >= 3},
        key=len, reverse=True)

    def _ocultar(item: Any) -> Any:
        if isinstance(item, dict):
            salida = {}
            for clave, dato in item.items():
                if isinstance(clave, str) \
                        and _normalizar(clave) in columnas_norm:
                    continue
                if clave in ("columnas", "columnas_vacias") \
                        and isinstance(dato, list):
                    # La lista de columnas del detalle/tabla tampoco
                    # enseña la personal: se declara en ocultadas.
                    dato = [
                        columna for columna in dato
                        if not (isinstance(columna, dict)
                                and _normalizar(columna.get("nombre"))
                                in columnas_norm)
                    ]
                clave_salida = (
                    _tapar_variantes(clave, agujas_norm)
                    if isinstance(clave, str) and agujas_norm else clave)
                salida[clave_salida] = _ocultar(dato)
            return salida
        if isinstance(item, list | tuple):
            return [_ocultar(dato) for dato in item]
        if isinstance(item, str) and agujas_norm:
            return _tapar_variantes(item, agujas_norm)
        return item

    return _ocultar(valor)
