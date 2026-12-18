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
# producto, no una persona. «nombre»/«apellidos» cuentan a secas,
# con dueño persona (cliente_nombre, nombre_cliente…) o con solo
# conectores y calificadores de persona: la cabecera natural
# «Nombre y Apellidos» o «nombre completo» es exactamente el caso
# D2 y no debe escaparse (QA final 0.11.146 P8), mientras que
# «nombre_completo_producto» o «nombre de la empresa» no caen
# porque alguna parte es de negocio.
_DUENOS_PERSONA = (
    "cliente", "persona", "empleado", "trabajador", "usuario",
    "contacto", "titular", "paciente", "alumno", "socio",
    "proveedor_contacto", "responsable",
)
_NOMBRES_DE_PERSONA = ("nombre", "nombres", "apellidos", "apellido")
_ACOMPANANTES_NOMBRE_PERSONA = frozenset({
    "y", "e", "de", "del", "la", "el", "los", "las",
    "completo", "completa", "completos", "completas",
    "entero", "entera", "primer", "primero", "primera",
    "segundo", "segunda", "propio", "propia", "pila",
})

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
    ``cliente_nombre`` sí. La cabecera natural «Nombre y
    Apellidos» y «nombre completo» también caen.
    ``importe`` o ``canal`` nunca.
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
        if all(parte in _NOMBRES_DE_PERSONA
               or parte in _ACOMPANANTES_NOMBRE_PERSONA
               for parte in partes):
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


def sin_rutas(valor: Any) -> Any:
    """Quita solo las rutas del equipo; la URL queda como texto.

    Para el contenido que la persona veía (corrección QA final2
    0.11.157 P11, matriz G6): un valor de los datos con forma de
    URL es dato inerte y viaja como texto escapado en cada
    formato, nunca como enlace; perderlo sustituyéndolo por
    «[enlace omitido…]» rompía la vista exacta. Dónde vive el
    dato en el equipo sí se sigue omitiendo, también aquí.
    """
    if isinstance(valor, dict):
        return {clave: sin_rutas(item)
                for clave, item in valor.items()}
    if isinstance(valor, list | tuple):
        return [sin_rutas(item) for item in valor]
    if isinstance(valor, str):
        return _PATRON_RUTA.sub("[ruta del equipo omitida]", valor)
    return valor


# Contenido de la foto que la persona veía: ahí una URL es dato
# inerte (P11). Todo lo demás —proyecto, panel, alcance,
# salidas/procedencia/fuentes, avisos, personales, límites y la
# procedencia/declaración de cada pieza— sigue sin URLs ni rutas,
# como el registro y la declaración de datos.
_CONTENIDO_FOTO = frozenset({
    ("piezas", "titulo"), ("piezas", "datos"),
    ("piezas", "cifra"), ("piezas", "aviso_en_su_hueco"),
    ("detalle", "titulo"), ("detalle", "columnas"),
    ("detalle", "filas"),
    ("contexto", "que_se_mira"), ("contexto", "periodo"),
    ("contexto", "recorte_declarado"),
    ("contexto", "interaccion"),
    ("comparacion_foto", "recorte_foto"),
    ("comparacion_foto", "recorte_vivo"),
    ("comparacion_foto", "filas"),
})


def foto_sin_enlaces_ni_rutas(foto: dict) -> dict:
    """Foto cerrada: contenido inerte, resto sin enlaces ni rutas.

    Se aplica después de ocultar personales: un valor personal
    dentro de una URL del contenido ya va tapado con la marca
    antes de conservar el resto como texto. Las claves de dict
    del contenido (nombres de columna en filas) también son
    dato y solo pierden rutas; fuera del contenido, claves y
    valores pierden URLs y rutas como hasta ahora.
    """
    def _cerrar(item: Any, ruta: tuple = ()) -> Any:
        # Ruta sin índices: («piezas», 0, «datos») casa con
        # («piezas», «datos») y todo lo que cuelga de ahí es
        # contenido.
        sin_indices = tuple(
            parte for parte in ruta if not isinstance(parte, int))
        if any(sin_indices[:2] == contenido
               for contenido in _CONTENIDO_FOTO):
            return sin_rutas(item)
        if isinstance(item, dict):
            return {
                (sin_enlaces_ni_rutas(clave)
                 if isinstance(clave, str) else clave):
                _cerrar(dato, ruta + (clave,))
                for clave, dato in item.items()
            }
        if isinstance(item, list | tuple):
            return [_cerrar(dato, ruta + (indice,))
                    for indice, dato in enumerate(item)]
        return sin_enlaces_ni_rutas(item)

    return _cerrar(foto)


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


def _tapar_variantes(
    texto: str, agujas_norm: list[str],
    patrones: tuple[re.Pattern, ...] = (),
) -> str:
    """Sustituye por la marca todo tramo que case sin caja/acentos.

    Una sola pasada sobre el original: los tramos de todas las
    agujas se recogen, se quedan los más largos sin solapar y se
    sustituyen; la marca puesta nunca se vuelve a buscar. Los
    patrones de identificador (teléfono/DNI con separadores)
    aportan sus tramos a la misma pasada.
    """
    normalizado, mapa = _normalizar_con_mapa(texto)
    tramos: list[tuple[int, int]] = []
    if patrones and len(texto) >= 8 \
            and any(caracter.isdigit() for caracter in texto):
        for patron in patrones:
            for coincidencia in patron.finditer(texto):
                tramos.append(coincidencia.span())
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


# Separadores con los que un identificador se escribe en texto
# libre: «612 345 678», «612-345-678», «612.345.678»,
# «12.345.678-Z». Es el mismo valor personal que el compacto
# sembrado y no debe escaparse (QA final 0.11.146 P8).
_SEPARADORES_IDENTIFICADOR = r"[\s.\-/()]*"
_TELEFONO_ES = re.compile(r"[6789]\d{8}")


def _patrones_identificador(
    valores: set[str],
) -> tuple[tuple[re.Pattern, ...], set[str]]:
    """Patrones con separadores para valores tipo identificador.

    Solo valores con forma de identificador (teléfono, DNI/NIE,
    IBAN, tarjeta, pasaporte: compacto alfanumérico de 8 o más
    con dígitos de sobra) se buscan con separadores opcionales
    entre caracteres, y también al revés si el sembrado ya los
    trae. El teléfono español de 9 cifras admite prefijo
    +34/0034/34 delante. Los bordes exigen que no sea parte de
    una cifra o código más largo: un número distinto o el mismo
    dentro de otro más largo no se tapa. Devuelve los patrones
    y qué valores quedan cubiertos por ellos (esos no se buscan
    además como subtexto exacto, que taparía media cifra ajena).
    Nombres y correos no entran aquí: se buscan como siempre.
    """
    patrones: list[re.Pattern] = []
    cubiertos: set[str] = set()
    nucleos: set[str] = set()
    for valor in valores:
        nucleo = re.sub(
            r"[\s.\-/()+]", "", _normalizar_con_mapa(valor)[0])
        if len(nucleo) < 8 or not nucleo.isalnum() \
                or sum(c.isdigit() for c in nucleo) < 6:
            continue
        cubiertos.add(valor)
        # Sembrado con prefijo de país: el nacional también tapa.
        nacional = nucleo
        if re.fullmatch(r"(?:0034|34)[6789]\d{8}", nucleo):
            nacional = nucleo[-9:]
        nucleos.add(nacional)
    for nucleo in sorted(nucleos, key=len, reverse=True):
        cuerpo = _SEPARADORES_IDENTIFICADOR.join(
            re.escape(caracter) for caracter in nucleo)
        if _TELEFONO_ES.fullmatch(nucleo):
            cuerpo = (r"(?:(?:\+|00)?34"
                      + _SEPARADORES_IDENTIFICADOR + r")?" + cuerpo)
        patrones.append(re.compile(
            r"(?<![0-9A-Za-z])" + cuerpo + r"(?![0-9A-Za-z])",
            re.IGNORECASE))
    return tuple(patrones), cubiertos


def _es_nombre_estructural(ruta: tuple) -> bool:
    """¿La clave «nombre» en esta ruta es esquema de la foto?

    ``proyecto.nombre`` y ``panel.nombre`` en raíz, el ``nombre``
    de cada descriptor de ``columnas``/``columnas_vacias`` y el de
    cada alimentadora de ``fuentes`` son estructura del documento,
    no dato de una fila: una columna personal llamada exactamente
    «Nombre» no debe desnudar la foto perdiéndolos (QA final2
    0.11.147 P8). Su valor sí se tapa si coincide con un valor
    personal sembrado, como cualquier texto de la foto.
    """
    if ruta in (("proyecto",), ("panel",)):
        return True
    return len(ruta) >= 2 and isinstance(ruta[-1], int) \
        and ruta[-2] in ("columnas", "columnas_vacias", "fuentes")


def ocultar_valores_personales(
    valor: Any, columnas: list[str], valores: set[str]
) -> Any:
    """Oculta personales en la foto entera, no solo en el detalle.

    - Una clave de dato que es columna personal desaparece (su
      nombre se declara en la lista de ocultadas, sus valores no
      viajan); casa sin caja ni acentos, como los valores. La
      clave «nombre» estructural del esquema (proyecto, panel,
      descriptores de columnas, fuentes) no es dato y se queda,
      aunque una columna personal se llame «Nombre».
    - Un texto que contiene un valor personal sembrado (etiqueta de
      gráfico, recorte declarado, título) lo sustituye por la marca
      de oculto: la cifra agregada queda, la persona no. La
      búsqueda es insensible a caja y acentos: la variante de un
      título tecleado a mano no se escapa (QA 0.11.145 P8). Un
      identificador (teléfono, DNI…) escrito con separadores
      («612 345 678», «12.345.678-Z») es el mismo valor y se tapa
      igual (QA final 0.11.146 P8).
    Valores de menos de 3 caracteres no se buscan como subtexto
    (taparían media foto); su columna igualmente desaparece.
    """
    if not columnas:
        return valor
    columnas_norm = {_normalizar(columna) for columna in columnas}
    patrones, cubiertos = _patrones_identificador(valores)
    agujas_norm = sorted(
        {_normalizar_con_mapa(v)[0] for v in valores - cubiertos
         if len(v) >= 3 and len(_normalizar_con_mapa(v)[0]) >= 3},
        key=len, reverse=True)

    def _ocultar(item: Any, ruta: tuple = ()) -> Any:
        if isinstance(item, dict):
            salida = {}
            for clave, dato in item.items():
                if isinstance(clave, str) \
                        and _normalizar(clave) in columnas_norm \
                        and not (_normalizar(clave) == "nombre"
                                 and _es_nombre_estructural(ruta)):
                    continue
                if clave in ("columnas", "columnas_vacias") \
                        and isinstance(dato, list):
                    # La lista de columnas del detalle/tabla tampoco
                    # enseña la personal: se declara en ocultadas.
                    # Vale para descriptores y para nombres sueltos.
                    dato = [
                        columna for columna in dato
                        if not (isinstance(columna, dict)
                                and _normalizar(columna.get("nombre"))
                                in columnas_norm)
                        and not (isinstance(columna, str)
                                 and _normalizar(columna)
                                 in columnas_norm)
                    ]
                clave_salida = (
                    _tapar_variantes(clave, agujas_norm, patrones)
                    if isinstance(clave, str)
                    and (agujas_norm or patrones) else clave)
                salida[clave_salida] = _ocultar(dato, ruta + (clave,))
            return salida
        if isinstance(item, list | tuple):
            return [_ocultar(dato, ruta + (indice,))
                    for indice, dato in enumerate(item)]
        if isinstance(item, str) and (agujas_norm or patrones):
            return _tapar_variantes(item, agujas_norm, patrones)
        return item

    return _ocultar(valor)


def tapar_valores_personales_en_texto(
    texto: str, columnas: list[str], valores: Any
) -> str:
    """Tapa en un texto suelto los valores personales sembrados.

    Para el título que escribe la persona al exportar (corrección QA
    0.11.152 P4/P14): el título no pasa por la foto, así que sin esto
    un valor personal tecleado en él viajaba en la declaración y en
    el nombre de archivo. Primero se filtran los valores que de
    verdad pueden estar en el texto —subtexto sin caja ni acentos, o
    núcleo identificador sin separadores dentro del texto compacto,
    con la variante nacional del teléfono con prefijo— y solo con
    esos candidatos se aplica la misma red de
    ``ocultar_valores_personales``: tapar un título corto no compila
    un patrón por cada personal distinto de la salida entera.
    ``valores`` puede ser cualquier iterable (se recorre una vez).
    """
    if not columnas or not texto:
        return texto
    texto_norm = _normalizar_con_mapa(texto)[0]
    texto_compacto = re.sub(r"[^0-9a-z]", "", texto_norm)
    candidatos: set[str] = set()
    for valor in valores or []:
        if valor is None:
            continue
        limpio = str(valor).strip()
        if len(limpio) < 3:
            continue
        normalizado = _normalizar_con_mapa(limpio)[0]
        if len(normalizado) >= 3 and normalizado in texto_norm:
            candidatos.add(limpio)
            continue
        nucleo = re.sub(r"[^0-9a-z]", "", normalizado)
        if len(nucleo) < 8:
            continue
        if nucleo in texto_compacto:
            candidatos.add(limpio)
        elif re.fullmatch(r"(?:0034|34)[6789]\d{8}", nucleo) \
                and nucleo[-9:] in texto_compacto:
            # Sembrado con prefijo y tecleado nacional, o al revés
            # lo cubre el núcleo dentro del compacto de arriba.
            candidatos.add(limpio)
    if not candidatos:
        return texto
    return ocultar_valores_personales(texto, columnas, candidatos)
