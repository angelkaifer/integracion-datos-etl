"""Foto de exportación del Dashboard (F5 Grupo 1).

La verdad congelada que consumirán PDF/PNG/HTML/CSV (G2-G5): una
sola foto compuesta en servidor desde el estado que se está viendo.
Este módulo guarda solo la pieza pura y declarada de personales
(propuesta D2 de la matriz G1): qué nombres de columna se tratan
como personales por defecto. Desde F7 G1 la marca persistente
confirmada por la persona (por proyecto y nombre de columna
normalizado, D1 A) manda sobre esta detección en los dos sentidos;
sin marca sigue mandando la red por nombre, declarada en la propia
foto, y un nombre raro sin marcar es riesgo residual declarado,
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


# Marca persistente de personales (F7 G1, D1 A): estado y origen
# cerrados, límite declarado por proyecto. La marca es del proyecto
# y del nombre de columna normalizado con la MISMA función que la
# detección (_normalizar): acentos, mayúsculas y separadores casan
# igual en los dos caminos, nunca dos normalizaciones distintas.
ESTADOS_MARCA_PERSONAL = ("personal", "se_puede_ensenar")
ORIGENES_MARCA_PERSONAL = ("propuesta_confirmada", "puesta_a_mano")
LIMITE_MARCAS_PERSONALES_PROYECTO = 200
VERSION_ESQUEMA_MARCA_PERSONAL = 1


def normalizar_nombre_columna(nombre: Any) -> str:
    """Nombre de columna normalizado: sin acentos ni caja, ``_``.

    Es la clave de la marca persistente (D1 A) y la misma que usa
    la detección por nombres conocidos: «Teléfono contacto»,
    ``telefono_contacto`` y ``TELEFONO-CONTACTO`` son la misma
    columna a efectos de marca y de detección.
    """
    return _normalizar(nombre)


def _marca_es_valida(marca: Any) -> bool:
    """¿La marca guardada se entiende entera (G1-16)?

    Estado u origen fuera de los cerrados, versión de esquema no
    entendida, nombre vacío o normalizado que no casa con el
    nombre visible: corrupta. Quien resuelve la trata como
    personal (fallo hacia ocultar) y la declara, nunca la ignora
    destapando en silencio.
    """
    if not isinstance(marca, dict) or marca.get("corrupta"):
        return False
    nombre = marca.get("nombre")
    if not isinstance(nombre, str) or not nombre.strip():
        return False
    normalizado = marca.get("nombre_normalizado")
    if normalizado != _normalizar(nombre) or not normalizado:
        return False
    if marca.get("estado") not in ESTADOS_MARCA_PERSONAL:
        return False
    if marca.get("origen") not in ORIGENES_MARCA_PERSONAL:
        return False
    version = marca.get("version_esquema", VERSION_ESQUEMA_MARCA_PERSONAL)
    if version != VERSION_ESQUEMA_MARCA_PERSONAL:
        return False
    # El servicio entrega la fecha ya en texto ISO o None si la
    # guardada no se entendía; otra forma no se entiende.
    fecha = marca.get("fecha")
    return fecha is None or isinstance(fecha, str)


marca_personal_valida = _marca_es_valida


def resolver_personales(
    nombres: Any, marcas: Any,
) -> list[dict]:
    """Quién manda por columna: marca confirmada o detección.

    Una decisión por nombre normalizado distinto, en el orden en
    que las columnas llegan, con el primer nombre visible visto y
    todas sus variantes visibles en ``variantes`` (P9: cada
    variante se nombra en la declaración). Sin marca manda la
    detección F5; con marca válida manda la
    marca en los dos sentidos (personal tapa el nombre raro,
    se-puede-enseñar destapa el falso positivo); marca corrupta
    o gemelas contradictorias tapan y se declaran (G1-16).
    """
    por_normalizado: dict[str, list[dict]] = {}
    for marca in marcas or []:
        if not isinstance(marca, dict):
            continue
        clave = marca.get("nombre_normalizado")
        if not isinstance(clave, str) or not clave:
            clave = _normalizar(marca.get("nombre"))
        if clave:
            por_normalizado.setdefault(clave, []).append(marca)
    decisiones: list[dict] = []
    por_normalizado_decision: dict[str, dict] = {}
    for nombre in nombres or []:
        if not isinstance(nombre, str) or not nombre.strip():
            continue
        normalizado = _normalizar(nombre)
        if not normalizado:
            continue
        anterior = por_normalizado_decision.get(normalizado)
        if anterior is not None:
            # Variante del mismo nombre normalizado (corrección QA
            # 0.11.182 P9): se tapa o se enseña igual que la
            # primera, pero se nombra también en la declaración;
            # una columna tapada sin nombrar no es declaración fiel.
            if nombre not in anterior["variantes"]:
                anterior["variantes"].append(nombre)
            continue
        detectada = es_columna_personal(nombre)
        candidatas = por_normalizado.get(normalizado) or []
        decision = {
            "columna": nombre,
            "variantes": [nombre],
            "nombre_normalizado": normalizado,
            "detectada": detectada,
            "personal": detectada,
            "mando": "deteccion",
            "estado_marca": None,
            "origen": None,
            "fecha": None,
            "aviso": None,
            "renombrada_desde": None,
        }
        if len(candidatas) == 1 and _marca_es_valida(candidatas[0]):
            marca = candidatas[0]
            decision.update({
                "personal": marca["estado"] == "personal",
                "mando": "marca",
                "estado_marca": marca["estado"],
                "origen": marca["origen"],
                "fecha": marca.get("fecha"),
                "renombrada_desde": marca.get("renombrada_desde"),
            })
        elif candidatas:
            decision.update({
                "personal": True,
                "mando": "marca_corrupta",
                "renombrada_desde": candidatas[0].get(
                    "renombrada_desde"),
                "aviso": (
                    f"La marca guardada de «{nombre}» no se "
                    "entiende: la columna se trata como personal "
                    "y se oculta al exportar y compartir hasta "
                    "que la revises."),
            })
        decisiones.append(decision)
        por_normalizado_decision[normalizado] = decision
    return decisiones


def marcas_sin_columna(nombres: Any, marcas: Any) -> list[dict]:
    """Marcas cuya columna no está entre ``nombres`` (G1-10/11).

    Renombrar en el lienzo o marcar algo que ya no está no
    destapa en silencio: la marca queda declarada sin columna y
    sin efecto sobre ninguna otra; la detección sigue tapando
    los nombres conocidos que sí están. Corrección QA 0.11.182
    P11: si la marca sigue al renombre (hay una seguida con
    ``renombrada_desde``), la original no es «sin columna» — está
    mandando por la seguida y el detalle lo declara — y no se
    lista con un «no tapa ni destapa» contradictorio; si el
    destino del renombre tampoco está aquí, se declara la
    seguida con su aviso fiel. Foto y listado pasan las marcas
    efectivas (reales + seguidas) y dicen la misma verdad.
    """
    presentes = {
        _normalizar(nombre) for nombre in nombres or []
        if isinstance(nombre, str) and _normalizar(nombre)}
    lista = [marca for marca in marcas or []
             if isinstance(marca, dict)]
    seguidas_desde = {
        _normalizar(marca.get("renombrada_desde"))
        for marca in lista if marca.get("renombrada_desde")}
    sueltas: list[dict] = []
    vistas: set[str] = set()
    for marca in lista:
        clave = marca.get("nombre_normalizado")
        if not isinstance(clave, str) or not clave:
            clave = _normalizar(marca.get("nombre"))
        if not clave or clave in presentes or clave in vistas:
            continue
        if clave in seguidas_desde:
            # La seguida manda en su destino (presente: lo declara
            # el detalle; ausente: se declara ella misma abajo).
            continue
        vistas.add(clave)
        renombrada_desde = marca.get("renombrada_desde")
        if renombrada_desde:
            aviso = (
                "Hay una marca de personal que sigue al renombre "
                f"desde «{renombrada_desde}» hasta "
                f"«{marca.get('nombre')}», pero ese destino no "
                "está entre las columnas de aquí: no tapa ni "
                "destapa ninguna otra columna; si la columna "
                "vuelve con ese nombre, la marca volverá a "
                "mandar.")
        else:
            aviso = (
                "Hay una marca de personal sin columna en "
                f"este panel («{marca.get('nombre')}»): no "
                "tapa ni destapa ninguna otra columna; si la "
                "columna se renombró, confirma la marca con "
                "el nombre nuevo.")
        sueltas.append({
            "columna": marca.get("nombre"),
            "nombre_normalizado": clave,
            "estado_marca": marca.get("estado"),
            "origen": marca.get("origen"),
            "fecha": marca.get("fecha"),
            "corrupta": not _marca_es_valida(marca),
            "renombrada_desde": renombrada_desde,
            "aviso": aviso,
        })
    return sueltas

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
    patrones_libres: tuple[re.Pattern, ...] = (),
    exentos: frozenset[str] = frozenset(),
    libre_entero: bool = False,
) -> str:
    """Sustituye por la marca todo tramo que case sin caja/acentos.

    Una sola pasada sobre el original: los tramos de todas las
    agujas se recogen, se quedan los más largos sin solapar y se
    sustituyen; la marca puesta nunca se vuelve a buscar. Los
    patrones de identificador (teléfono/DNI con separadores)
    aportan sus tramos a la misma pasada. Los patrones libres
    (teléfono/correo por forma, corrección QA 0.11.182 P12)
    tapan lo incrustado en texto libre; una celda cuyo valor
    entero es el teléfono no se tapa por forma — es el dato de
    su propia columna — salvo en texto suelto (``libre_entero``:
    título, nombre de archivo, registro), y un valor declarado
    enseñable (``exentos``, compacto sin separadores) no se tapa
    por forma ni incrustado.
    """
    # Corrección 2 F8 G1: sin agujas ni patrones sembrados, la
    # red libre solo puede casar teléfono (dígitos) o correo
    # («@»); un texto sin ninguno sale tal cual sin normalizar,
    # y la normalización con mapa solo hace falta para agujas.
    if not agujas_norm and not patrones and patrones_libres \
            and "@" not in texto \
            and not any(caracter.isdigit() for caracter in texto):
        return texto
    tramos: list[tuple[int, int]] = []
    if patrones and len(texto) >= 8 \
            and any(caracter.isdigit() for caracter in texto):
        for patron in patrones:
            for coincidencia in patron.finditer(texto):
                tramos.append(coincidencia.span())
    if patrones_libres and len(texto) >= 8:
        recortado = texto.strip()
        for patron in patrones_libres:
            for coincidencia in patron.finditer(texto):
                hallado = coincidencia.group(0)
                if not libre_entero and hallado == recortado:
                    continue
                compacto = re.sub(
                    r"[^0-9a-z@.]", "",
                    _normalizar_con_mapa(hallado)[0])
                nacional = compacto
                if re.fullmatch(r"(?:0034|34)[6789]\d{8}",
                                compacto):
                    nacional = compacto[-9:]
                if compacto in exentos or nacional in exentos:
                    continue
                tramos.append(coincidencia.span())
    if agujas_norm:
        normalizado, mapa = _normalizar_con_mapa(texto)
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

# Red genérica de texto libre (matriz G1-12, corrección QA
# 0.11.182 P12): un teléfono español o un correo incrustado en
# una nota se tapa siempre al exportar/compartir sin inclusión,
# aunque la columna del texto no esté marcada ni el valor salga
# de una columna personal sembrada. Solo forma inequívoca:
# teléfono compacto o 3-3-3 con separador, prefijo +34/0034
# opcional, bordes no alfanuméricos para no tapar parte de un
# código más largo; correo con arroba y dominio con punto.
_PATRONES_TEXTO_LIBRE = (
    re.compile(
        r"(?<![0-9A-Za-z])(?:(?:\+34|0034)[\s.\-]?)?"
        r"[6789](?:\d{8}|\d{2}[\s.\-]\d{3}[\s.\-]\d{3})"
        r"(?![0-9A-Za-z])"),
    re.compile(
        r"(?<![\w.+\-])[\w.+\-]+@[\w\-]+(?:\.[\w\-]+)+"
        r"(?![\w\-])"),
)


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
    valor: Any, columnas: list[str], valores: set[str],
    red_libre: bool = False,
    valores_ensenables: Any = (),
    libre_entero: bool = False,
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
    Con ``red_libre`` (G1-12) además se tapa por forma el
    teléfono/correo incrustado en texto libre aunque no haya
    columnas personales ni valor sembrado; los valores de
    columnas marcadas enseñables (``valores_ensenables``) quedan
    exentos de esa red, y si un valor es a la vez personal
    sembrado manda lo personal.
    """
    if not columnas and not red_libre:
        return valor
    columnas_norm = {_normalizar(columna) for columna in columnas}
    patrones, cubiertos = _patrones_identificador(valores)
    agujas_norm = sorted(
        {normalizada for v in valores - cubiertos if len(v) >= 3
         for normalizada in (_normalizar_con_mapa(v)[0],)
         if len(normalizada) >= 3},
        key=len, reverse=True)
    patrones_libres = _PATRONES_TEXTO_LIBRE if red_libre else ()
    exentos: set[str] = set()
    if red_libre:
        personales_compactos = {
            re.sub(r"[^0-9a-z@.]", "",
                   _normalizar_con_mapa(str(v))[0])
            for v in valores}
        for valor_ensenado in valores_ensenables or ():
            if valor_ensenado is None:
                continue
            compacto = re.sub(
                r"[^0-9a-z@.]", "",
                _normalizar_con_mapa(str(valor_ensenado).strip())[0])
            if not compacto or compacto in personales_compactos:
                continue
            exentos.add(compacto)
            if re.fullmatch(r"(?:0034|34)[6789]\d{8}", compacto):
                exentos.add(compacto[-9:])

    # Corrección 2 F8 G1: con 100.000 filas las claves y los
    # textos se repiten miles de veces; norma de clave y tapado
    # se memoizan por valor distinto dentro de esta llamada.
    # Misma salida: la función de tapar es pura para estas
    # agujas/patrones/exentos fijos.
    exentos_fijos = frozenset(exentos)
    normas_clave: dict[str, str] = {}
    tapados: dict[str, str] = {}

    def _tapar(texto: str) -> str:
        resultado = tapados.get(texto)
        if resultado is None:
            resultado = _tapar_variantes(
                texto, agujas_norm, patrones, patrones_libres,
                exentos_fijos, libre_entero)
            tapados[texto] = resultado
        return resultado

    def _norma(clave: Any) -> str:
        if not isinstance(clave, str):
            return _normalizar(clave)
        norma = normas_clave.get(clave)
        if norma is None:
            norma = _normalizar(clave)
            normas_clave[clave] = norma
        return norma

    def _ocultar(item: Any, ruta: tuple = ()) -> Any:
        if isinstance(item, dict):
            salida = {}
            for clave, dato in item.items():
                if isinstance(clave, str) \
                        and _norma(clave) in columnas_norm \
                        and not (_norma(clave) == "nombre"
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
                                and _norma(columna.get("nombre"))
                                in columnas_norm)
                        and not (isinstance(columna, str)
                                 and _norma(columna)
                                 in columnas_norm)
                    ]
                clave_salida = (
                    _tapar(clave)
                    if isinstance(clave, str)
                    and (agujas_norm or patrones
                         or patrones_libres) else clave)
                salida[clave_salida] = _ocultar(dato, ruta + (clave,))
            return salida
        if isinstance(item, list | tuple):
            return [_ocultar(dato, ruta + (indice,))
                    for indice, dato in enumerate(item)]
        if isinstance(item, str) and (agujas_norm or patrones
                                      or patrones_libres):
            return _tapar(item)
        return item

    return _ocultar(valor)


def tapar_valores_personales_en_texto(
    texto: str, columnas: list[str], valores: Any,
    red_libre: bool = False,
    valores_ensenables: Any = (),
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
    Con ``red_libre`` (G1-12) el teléfono/correo por forma se
    tapa también sin columnas personales y aunque sea el texto
    entero: un título o un nombre de archivo no llevan valores,
    salvo los declarados enseñables.
    """
    if not texto or (not columnas and not red_libre):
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
    if not candidatos and not red_libre:
        return texto
    return ocultar_valores_personales(
        texto, columnas, candidatos, red_libre=red_libre,
        valores_ensenables=valores_ensenables, libre_entero=True)
