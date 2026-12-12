"""Llegada desde la web: una API JSON o un archivo de texto por URL.

La llegada es en bruto, igual que con un archivo subido: los valores
llegan tal cual vienen, sin limpiar textos ni corregir valores «malos»
(eso es trabajo del lienzo). Los objetos o listas anidados dentro de una
fila de API se conservan como texto JSON para no perder información.

La clave de una API solo vive en la cabecera de la petición del momento:
nunca se guarda en el proyecto ni aparece en mensajes de error.
"""

import json
import os
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlparse, urlunparse

import httpx

from etlmaster.formatos import leer_archivo

# Espera máxima de una petición web, en segundos.
_ESPERA_SEGUNDOS = 15.0


def validar_direccion(direccion: str) -> str:
    """Normaliza una dirección web y comprueba que se puede pedir.

    Args:
        direccion: dirección tal cual la escribió la persona usuaria.

    Returns:
        La dirección normalizada (esquema y anfitrión en minúsculas, sin
        el fragmento «#…», que nunca se envía al servidor).

    Raises:
        ValueError: en lenguaje llano si está vacía, no es http/https,
            no lleva servidor o lleva usuario y contraseña dentro.
    """
    texto = (direccion or "").strip()
    if not texto:
        raise ValueError("Falta la dirección web.")
    if any(caracter.isspace() for caracter in texto):
        raise ValueError("Esa dirección web lleva espacios: revísala y vuelve a pegarla.")
    partes = urlparse(texto)
    if partes.scheme.lower() not in ("http", "https"):
        raise ValueError(
            f"La dirección debe empezar por http:// o https://. Has puesto: «{texto}»."
        )
    if not partes.hostname:
        raise ValueError("A esa dirección le falta el servidor (por ejemplo, https://ejemplo.com).")
    if partes.username or partes.password:
        raise ValueError(
            "No pongas el usuario ni la contraseña dentro de la dirección: "
            "si la API pide clave, ponla en su campo."
        )
    try:
        puerto = partes.port
    except ValueError:
        raise ValueError("El puerto de esa dirección no es válido: revísala.") from None
    anfitrion = partes.hostname.lower()
    if ":" in anfitrion and not anfitrion.startswith("["):
        anfitrion = f"[{anfitrion}]"  # dirección IPv6
    red = anfitrion if puerto is None else f"{anfitrion}:{puerto}"
    return urlunparse((partes.scheme.lower(), red, partes.path or "/", "", partes.query, ""))


def _proxy_para(direccion: str) -> str | None:
    """Proxy del entorno para una dirección pública, si lo hay.

    Args:
        direccion: dirección web ya validada.

    Returns:
        El proxy del entorno para direcciones públicas; None para
        direcciones locales o de red privada, que van directas. No se
        lee ``no_proxy``: en algunos entornos trae entradas que httpx
        no sabe interpretar, así que el proxy se decide aquí.
    """
    anfitrion = (urlparse(direccion).hostname or "").lower()
    if (
        anfitrion in ("localhost", "127.0.0.1", "::1")
        or anfitrion.startswith(("10.", "192.168."))
        or any(anfitrion.startswith(f"172.{numero}.") for numero in range(16, 32))
    ):
        return None
    return (
        os.environ.get("https_proxy")
        or os.environ.get("HTTPS_PROXY")
        or os.environ.get("http_proxy")
        or os.environ.get("HTTP_PROXY")
        or None
    )


def _cliente(
    direccion: str,
    cabeceras: dict[str, str],
    transporte: httpx.BaseTransport | None,
) -> httpx.Client:
    """Cliente HTTP para pedir una dirección web.

    Args:
        direccion: dirección ya validada (decide el proxy del entorno).
        cabeceras: cabeceras de la petición.
        transporte: transporte alternativo, solo para las pruebas; con
            transporte no se pone proxy, para que las pruebas sean locales.

    Returns:
        Cliente httpx listo para el GET; quien llama lo cierra.
    """
    return httpx.Client(
        headers=cabeceras,
        timeout=_ESPERA_SEGUNDOS,
        follow_redirects=False,  # a mano: ver _pedir
        transport=transporte,
        trust_env=False,
        proxy=None if transporte is not None else _proxy_para(direccion),
    )


def _pedir(
    direccion: str,
    cabeceras: dict[str, str],
    transporte: httpx.BaseTransport | None,
    que: str,
) -> httpx.Response:
    """Hace el GET y traduce los fallos a lenguaje llano.

    Args:
        direccion: dirección ya validada.
        cabeceras: cabeceras de la petición.
        transporte: transporte alternativo, solo para las pruebas.
        que: qué se pedía («la API» o «el archivo»), para el mensaje.

    Returns:
        La respuesta con estado 200.

    Raises:
        ValueError: en lenguaje llano si no responde, rechaza la clave,
            la dirección no existe o responde con otro error.
    """
    try:
        tope_mb = max(1, int(os.environ.get("ETLMASTER_MAX_SUBIDA_MB", "100")))
    except ValueError:
        tope_mb = 100
    try:
        # Redirecciones a mano (máx. 5): una dirección pública no debe
        # poder llevar a la app a la dirección interna de metadatos de
        # la nube (169.254.169.254) sin que la persona lo haya escrito.
        # La clave de la API tampoco viaja a otro servidor.
        direccion_actual = direccion
        cabeceras_actuales = dict(cabeceras)
        respuesta = None
        for _ in range(6):
            with (
                _cliente(direccion_actual, cabeceras_actuales, transporte) as cliente,
                cliente.stream("GET", direccion_actual) as respuesta_stream,
            ):
                if respuesta_stream.status_code in (301, 302, 303, 307, 308):
                    destino = respuesta_stream.headers.get("location", "")
                    if not destino:
                        break
                    siguiente = validar_direccion(urljoin(direccion_actual, destino))
                    anfitrion = (urlparse(siguiente).hostname or "").lower()
                    if (
                        anfitrion.startswith("169.254.")
                        or anfitrion in ("metadata.google.internal", "metadata")
                        or anfitrion.startswith("fe80:")
                    ):
                        raise ValueError(
                            "Esa dirección redirige a una dirección interna "
                            "del sistema y no se ha seguido. Comprueba el "
                            "enlace y pega la dirección final directamente."
                        )
                    if anfitrion != (urlparse(direccion_actual).hostname or "").lower():
                        cabeceras_actuales = {
                            clave: valor
                            for clave, valor in cabeceras_actuales.items()
                            if clave.lower() != "authorization"
                        }
                    direccion_actual = siguiente
                    continue
                # En trozos y con tope: una respuesta desbocada no llena
                # la memoria ni el disco antes de poder rechazarla.
                trozos: list[bytes] = []
                total = 0
                for trozo in respuesta_stream.iter_bytes():
                    total += len(trozo)
                    if total > tope_mb * 1024 * 1024:
                        raise ValueError(
                            f"Esa dirección devuelve más de {tope_mb} MB, el "
                            "máximo que acepta la aplicación. Pide menos "
                            "datos o sube el límite con "
                            "ETLMASTER_MAX_SUBIDA_MB en el .env."
                        )
                    trozos.append(trozo)
                respuesta = httpx.Response(
                    respuesta_stream.status_code,
                    content=b"".join(trozos),
                    headers=respuesta_stream.headers,
                )
                break
        if respuesta is None:
            raise ValueError(
                "Esa dirección redirige demasiadas veces sin llegar a "
                "ningún archivo. Pega la dirección final directamente."
            )
    except httpx.TransportError as exc:
        raise ValueError(
            f"No se ha podido conectar con {que} en esa dirección. Comprueba "
            "que la dirección es correcta, que hay conexión a internet y "
            "que el servidor está en marcha."
        ) from exc
    if respuesta.status_code in (401, 403):
        if que == "la API":
            raise ValueError(
                "Ese servicio no acepta la clave (o falta la clave): revisa "
                "la clave de acceso y vuelve a intentarlo."
            )
        raise ValueError(
            "Esa dirección no deja descargar el archivo sin permiso. "
            "Comprueba que el enlace es público."
        )
    if respuesta.status_code == 404:
        raise ValueError("En esa dirección no hay nada: revisa que sigue publicada ahí.")
    if respuesta.status_code >= 400:
        raise ValueError(
            "El servidor de esa dirección ha fallado. Inténtalo de nuevo dentro de un rato."
        )
    return respuesta


def _valor_en_bruto(valor: Any) -> Any:
    """Deja un valor JSON como valor de celda en bruto.

    Args:
        valor: valor leído de la respuesta JSON.

    Returns:
        El valor tal cual si es escalar; un objeto o lista anidados se
        conservan como texto JSON para no perder la información.
    """
    if valor is None or isinstance(valor, (str, int, float, bool)):
        return valor
    return json.dumps(valor, ensure_ascii=False)


def _filas_desde_json(datos: Any) -> list[dict]:
    """Saca la lista de filas de una respuesta JSON de API.

    Args:
        datos: JSON ya interpretado de la respuesta.

    Returns:
        La lista de objetos: la respuesta misma si es una lista, o la
        primera clave cuyo valor es una lista de objetos si es un objeto
        que la envuelve (por ejemplo ``{"datos": [...]}``).

    Raises:
        ValueError: en lenguaje llano si no hay filas que traer.
    """
    if isinstance(datos, dict):
        for valor in datos.values():
            if isinstance(valor, list) and valor and all(isinstance(fila, dict) for fila in valor):
                return valor
        if any(isinstance(valor, list) for valor in datos.values()):
            raise ValueError("Ese servicio ha respondido sin filas: no hay datos que traer.")
        raise ValueError(
            "Ese servicio no ha devuelto filas que se puedan leer. Comprueba "
            "que la dirección es la de los datos y no la de una página web."
        )
    if not isinstance(datos, list):
        raise ValueError(
            "Ese servicio no ha devuelto filas que se puedan leer. Comprueba "
            "que la dirección es la de los datos y no la de una página web."
        )
    if not datos:
        raise ValueError("Ese servicio ha respondido sin filas: no hay datos que traer.")
    if any(not isinstance(fila, dict) for fila in datos):
        raise ValueError(
            "Ese servicio no ha devuelto filas que se puedan leer. Comprueba "
            "que la dirección es la de los datos y no la de una página web."
        )
    return datos


def leer_api(
    direccion: str,
    clave: str | None = None,
    transporte: httpx.BaseTransport | None = None,
) -> tuple[list[str], list[dict]]:
    """Lee las filas de una API web que devuelve JSON, en bruto.

    Args:
        direccion: dirección http/https de la API.
        clave: clave de acceso, si la API la pide; se envía como
            ``Authorization: Bearer <clave>`` solo en esta petición y
            no se guarda en ningún sitio.
        transporte: transporte httpx alternativo, solo para las pruebas.

    Returns:
        Par (columnas, filas): las columnas son la unión de claves en
        orden de aparición y cada fila lleva todas las columnas (None
        donde falta) con los valores tal cual vinieron; los objetos o
        listas anidados llegan como texto JSON.

    Raises:
        ValueError: en lenguaje llano si la dirección no vale, la API no
            responde, rechaza la clave, no devuelve JSON o no trae filas.
    """
    direccion_valida = validar_direccion(direccion)
    cabeceras = {"Accept": "application/json"}
    if clave and clave.strip():
        cabeceras["Authorization"] = f"Bearer {clave.strip()}"
    respuesta = _pedir(direccion_valida, cabeceras, transporte, "la API")
    try:
        datos = respuesta.json()
    except ValueError:
        raise ValueError(
            "Esa dirección no ha devuelto datos que se puedan leer. Comprueba "
            "que es la dirección de los datos y no la de una página web."
        ) from None
    filas_crudas = _filas_desde_json(datos)
    columnas: list[str] = []
    for fila in filas_crudas:
        for clave_fila in fila:
            if clave_fila not in columnas:
                columnas.append(clave_fila)
    filas = [
        {columna: _valor_en_bruto(fila.get(columna)) for columna in columnas}
        for fila in filas_crudas
    ]
    return columnas, filas


# Formatos de texto que una dirección web puede traer, como la subida.
_FORMATOS_TEXTO_URL = {
    ".csv": "csv",
    ".tsv": "tsv",
    ".txt": "txt",
    ".json": "json",
    ".jsonl": "jsonl",
    ".ndjson": "ndjson",
    ".xml": "xml",
    ".yaml": "yaml",
    ".yml": "yml",
    ".html": "html",
    ".htm": "htm",
    ".bc3": "bc3",
    ".eiac": "eiac",
}
_TIPOS_CONTENIDO_URL = (
    ("ndjson", "jsonl"),
    ("json", "json"),
    ("tab-separated", "tsv"),
    ("csv", "csv"),
    ("xml", "xml"),
    ("yaml", "yaml"),
    ("html", "html"),
)


def _detectar_formato(direccion: str, tipo_contenido: str, contenido: bytes) -> str:
    """Decide el formato de texto de lo descargado, como en la subida.

    Returns:
        Extensión sin punto (``csv``, ``json``, ``jsonl``, ``xml``… o
        compuesta ``csv.gz``): manda la extensión de la dirección si es
        un formato de texto admitido, luego el contenido cuando es
        inequívoco (JSON, JSONL, XML o HTML), luego el tipo declarado y
        sin pistas, CSV.
    """
    nombre = Path(urlparse(direccion).path).name.lower()
    if nombre.endswith(".gz"):
        interior = Path(nombre[:-3]).suffix.lower()
        if interior in _FORMATOS_TEXTO_URL:
            return f"{_FORMATOS_TEXTO_URL[interior]}.gz"
        return "gz"
    extension = Path(nombre).suffix.lower()
    if extension in _FORMATOS_TEXTO_URL:
        return _FORMATOS_TEXTO_URL[extension]
    texto = contenido.decode("utf-8-sig", errors="ignore").lstrip()
    if texto[:1] in ("[", "{"):
        try:
            json.loads(texto)
        except ValueError:
            # Varias líneas-objeto: JSONL, no JSON roto.
            lineas = [linea for linea in texto.splitlines() if linea.strip()]
            if len(lineas) > 1 and all(linea.lstrip().startswith("{") for linea in lineas):
                return "jsonl"
        else:
            return "json"
    bajo = texto[:200].lower()
    if bajo.startswith("<!doctype html") or bajo.startswith("<html"):
        return "html"
    if texto[:1] == "<":
        return "xml"
    tipo = (tipo_contenido or "").lower()
    for pista, formato in _TIPOS_CONTENIDO_URL:
        if pista in tipo:
            return formato
    return "csv"


def leer_archivo_url(
    direccion: str,
    transporte: httpx.BaseTransport | None = None,
) -> tuple[list[str], list[dict], str]:
    """Descarga un archivo de texto de una dirección web, en bruto.

    Acepta los mismos formatos de texto que la subida (CSV, TSV, texto
    delimitado, JSON, JSONL/NDJSON, XML, YAML, HTML con tablas y esos
    comprimidos en .gz). El formato se detecta por la extensión, el
    contenido o el tipo declarado, y la lectura reutiliza la de un
    archivo subido (``formatos.leer_archivo``), con la misma llegada en
    bruto. Un .txt sin separador claro o un JSON con varias listas
    devuelve el error llano de elección (por URL no hay pantalla de
    elección: sube el archivo para elegir).

    Args:
        direccion: dirección http/https del archivo.
        transporte: transporte httpx alternativo, solo para las pruebas.

    Returns:
        Terna (columnas, filas, formato), con el formato detectado y los
        valores tal cual vinieron.

    Raises:
        ValueError: en lenguaje llano si la dirección no vale, no
            responde, no deja descargar, viene vacío o el archivo está
            corrupto.
    """
    direccion_valida = validar_direccion(direccion)
    respuesta = _pedir(
        direccion_valida,
        {
            "Accept": "text/csv, text/tab-separated-values, application/json, "
            "application/x-ndjson, application/xml, application/yaml, "
            "text/html, application/gzip, */*"
        },
        transporte,
        "el archivo",
    )
    contenido = respuesta.content
    if not contenido.strip():
        raise ValueError("Esa dirección devolvió un archivo vacío: no hay datos que traer.")
    formato = _detectar_formato(
        direccion_valida, respuesta.headers.get("content-type", ""), contenido
    )
    nombre = Path(urlparse(direccion_valida).path).name
    tallo = Path(nombre).stem if nombre else "archivo-descargado"
    if formato.endswith(".gz") and tallo.lower().endswith("." + formato[:-3]):
        tallo = tallo[: -(len(formato) - 2)]
    columnas, filas = leer_archivo(f"{tallo or 'archivo-descargado'}.{formato}", contenido)
    return columnas, filas, formato
