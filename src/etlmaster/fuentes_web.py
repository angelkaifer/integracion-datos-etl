"""Llegada desde la web: una API JSON o un archivo de texto por URL.

La llegada es en bruto, igual que con un archivo subido: los valores
llegan tal cual vienen, sin limpiar textos ni corregir valores «malos»
(eso es trabajo del lienzo). Los objetos o listas anidados dentro de una
fila de API se conservan como texto JSON para no perder información.

Este módulo no guarda la clave de una API: solo vive en la cabecera de
la petición del momento y nunca aparece en mensajes de error. Si la
persona marca guardarla como llave de la fuente al cargar (o la guarda
en Ajustes), quien llama la deja fuera del proyecto, en el llavero del
sistema en local o cifrada por cuenta en servidor (G4.1).
"""

import ipaddress
import json
import os
import socket
import struct
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlparse, urlunparse

import httpx

from etlmaster.formatos import (
    ClaveJsonDuplicadaError,
    cargar_json_sin_duplicadas,
    leer_archivo,
)
from etlmaster.validaciones import TextoNoSanoError

# Espera máxima de una petición web, en segundos.
_ESPERA_SEGUNDOS = 15.0


def token_api_enviable(clave: str) -> bool:
    """Si un token puede viajar en ``Authorization: Bearer``.

    La cabecera admite caracteres ASCII visibles sin espacios
    (RFC 6750); un token con acentos, eñes o espacios no tiene
    codificación estándar que el servicio reconozca como el
    mismo token, así que se rechaza en llano al guardarlo y al
    usarlo en vez de caer en un error genérico de codificación.
    """
    limpia = clave.strip()
    return bool(limpia) and all(33 <= ord(c) <= 126 for c in limpia)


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
            "La dirección debe empezar por http:// o https://; revísala "
            "y vuelve a pegarla sin usuario ni contraseña dentro."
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


def _ip_de_anfitrion(anfitrion: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    """IP literal de un anfitrión, incluidas formas enteras/hexadecimales.

    ``0x7f000001`` y ``2130706433`` son 127.0.0.1 para los navegadores y
    para inet_aton; sin esto, una redirección los colaba como «nombre».
    """
    nombre = anfitrion.rstrip(".").lower()
    try:
        return ipaddress.ip_address(nombre)
    except ValueError:
        pass
    try:
        return ipaddress.IPv4Address(struct.unpack("!I", socket.inet_aton(nombre))[0])
    except (OSError, struct.error):
        return None


def _es_interna(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    """Si una IP es local, privada, de enlace o reservada (no pública)."""
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return bool(
        ip.is_loopback
        or ip.is_private
        or ip.is_link_local
        or ip.is_reserved
        or ip.is_multicast
        or ip.is_unspecified
        or not ip.is_global
    )


def _redireccion_interna(anfitrion: str, resolver: bool) -> bool:
    """Si una redirección apunta a la red interna sin haberla escrito.

    La dirección que escribe la persona puede ser de su red local (una
    API de la oficina); lo que no puede es que una dirección pública
    redirija allí. Se bloquean IP internas literales en cualquier
    forma, nombres de metadatos y, en peticiones reales, nombres que
    resuelven a IP interna.
    """
    nombre = anfitrion.strip().rstrip(".").lower()
    # Un servidor IPv6 se escribe entre corchetes («[::1]», también con
    # puerto «[::1]:5432»): sin quitarlos no se reconocía como IP y
    # una cuenta en servidor conectaba a la red interna.
    if nombre.startswith("["):
        cierre = nombre.find("]")
        if cierre > 0:
            nombre = nombre[1:cierre]
    if nombre in ("localhost", "metadata", "metadata.google.internal"):
        return True
    ip = _ip_de_anfitrion(nombre)
    if ip is not None:
        return _es_interna(ip)
    if resolver:
        try:
            infos = socket.getaddrinfo(nombre, None, proto=socket.IPPROTO_TCP)
        except OSError:
            return True  # sin resolver no se puede afirmar que es pública
        for info in infos:
            try:
                resuelta = ipaddress.ip_address(info[4][0])
            except ValueError:
                continue
            if _es_interna(resuelta):
                return True
    return False


def _nombre_limpio(anfitrion: str) -> str:
    """Nombre de anfitrión sin corchetes IPv6 ni punto final."""
    nombre = anfitrion.strip().rstrip(".").lower()
    if nombre.startswith("["):
        cierre = nombre.find("]")
        if cierre > 0:
            nombre = nombre[1:cierre]
    return nombre


def _resolver_validado(
    anfitrion: str, puerto: int, proteger: bool
) -> list[ipaddress.IPv4Address | ipaddress.IPv6Address]:
    """Resuelve una vez y devuelve las IP a las que se puede conectar.

    Validar y luego dejar que httpx re-resuelva al conectar es
    sorteable con DNS rebinding (TTL 0: pública al validar, interna
    al conectar). Por eso la conexión se fija a una IP de esta lista,
    con Host y SNI originales. Si ``proteger`` y alguna IP resuelta
    es interna, se bloquea; un fallo de DNS cierra, no abre.

    Raises:
        ValueError: en llano si apunta a la red interna o no resuelve.
    """
    nombre = _nombre_limpio(anfitrion)
    if proteger and nombre in ("localhost", "metadata", "metadata.google.internal"):
        raise ValueError(
            "Esa dirección apunta a una dirección interna y no se ha seguido. "
            "Comprueba el enlace y pega la dirección final directamente."
        )
    ip = _ip_de_anfitrion(nombre)
    if ip is not None:
        ips = [ip]
    else:
        try:
            infos = socket.getaddrinfo(
                nombre.encode("idna").decode("ascii"),
                puerto,
                type=socket.SOCK_STREAM,
            )
        except (OSError, UnicodeError):
            raise ValueError(
                "No se ha podido resolver el servidor de esa dirección. "
                "Comprueba que la dirección es correcta y que hay conexión."
            ) from None
        ips = []
        for info in infos:
            try:
                resuelta = ipaddress.ip_address(info[4][0])
            except ValueError:
                continue
            if resuelta not in ips:
                ips.append(resuelta)
        if not ips:
            raise ValueError(
                "No se ha podido resolver el servidor de esa dirección. "
                "Comprueba que la dirección es correcta y que hay conexión."
            )
    if proteger and any(_es_interna(ip) for ip in ips):
        raise ValueError(
            "Esa dirección apunta a una dirección interna y no se ha seguido. "
            "Comprueba el enlace y pega la dirección final directamente."
        )
    return ips


def ips_publicas_fijadas(anfitrion: str, puerto: int) -> list[str]:
    """IP públicas de un anfitrión, resueltas una sola vez para fijarlas.

    Para conectar a una base de datos externa en modo servidor sin
    DNS rebinding: se resuelve y valida aquí, y quien conecta usa
    una de estas IP tal cual, sin volver a resolver el nombre (la
    segunda resolución, con TTL 0, podría dar una IP interna).

    Raises:
        ValueError: en llano si apunta a la red interna o no resuelve.
    """
    nombre = _nombre_limpio(anfitrion)
    if nombre in ("localhost", "metadata", "metadata.google.internal"):
        raise ValueError(
            "Esa base de datos apunta a la red interna del servidor y "
            "no se puede conectar desde una cuenta. Usa una base "
            "externa; no se ha tocado nada."
        )
    ip = _ip_de_anfitrion(nombre)
    if ip is not None:
        ips = [ip]
    else:
        try:
            infos = socket.getaddrinfo(
                nombre.encode("idna").decode("ascii"), puerto, type=socket.SOCK_STREAM
            )
        except (OSError, UnicodeError):
            raise ValueError(
                "No se ha podido resolver el servidor de esa base de "
                "datos. Comprueba que el nombre es correcto y que hay "
                "conexión; no se ha tocado nada."
            ) from None
        ips = []
        for info in infos:
            try:
                resuelta = ipaddress.ip_address(info[4][0])
            except ValueError:
                continue
            if resuelta not in ips:
                ips.append(resuelta)
        if not ips:
            raise ValueError(
                "No se ha podido resolver el servidor de esa base de "
                "datos. Comprueba que el nombre es correcto y que hay "
                "conexión; no se ha tocado nada."
            )
    if any(_es_interna(ip) for ip in ips):
        raise ValueError(
            "Esa base de datos apunta a la red interna del servidor y "
            "no se puede conectar desde una cuenta. Usa una base "
            "externa; no se ha tocado nada."
        )
    return [str(ip) for ip in ips]


def destino_autorizado(direccion: str, destinos: str) -> bool:
    """True si la dirección está entre los destinos autorizados.

    ``destinos`` es la lista de administración separada por comas:
    orígenes exactos (``https://api.ejemplo.com`` o con puerto),
    anfitriones (``api.ejemplo.com``) o comodín de subdominio
    (``*.ejemplo.com``). Sin lista, ningún destino está autorizado:
    la clave global del servidor no viaja «a donde pida una cuenta».
    """
    esquema, anfitrion, puerto = _origen(validar_direccion(direccion))
    for entrada in (destinos or "").split(","):
        entrada = entrada.strip().lower().rstrip("/")
        if not entrada:
            continue
        if "://" in entrada:
            try:
                e_esquema, e_anfitrion, e_puerto = _origen(validar_direccion(entrada))
            except ValueError:
                continue
            if (esquema, anfitrion, puerto) == (e_esquema, e_anfitrion, e_puerto):
                return True
        elif entrada.startswith("*."):
            if anfitrion.endswith(entrada[1:]) and anfitrion != entrada[2:]:
                return True
        else:
            nombre, separador, puerto_texto = entrada.rpartition(":")
            if separador and puerto_texto.isdigit():
                if anfitrion == nombre and puerto == int(puerto_texto):
                    return True
            elif anfitrion == entrada.rstrip("."):
                return True
    return False


def _origen(direccion: str) -> tuple[str, str, int]:
    """Origen (esquema, anfitrión, puerto) de una dirección validada."""
    partes = urlparse(direccion)
    puerto = partes.port or (443 if partes.scheme == "https" else 80)
    return (partes.scheme.lower(), (partes.hostname or "").lower().rstrip("."), puerto)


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
    sin_proxy: bool = False,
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
        # En modo servidor (bloquear_internas) no se usa el proxy del
        # entorno: la comprobación de destino interno debe ser la que
        # manda, no la resolución que haga un proxy.
        proxy=None if transporte is not None or sin_proxy else _proxy_para(direccion),
    )


def _pedir(
    direccion: str,
    cabeceras: dict[str, str],
    transporte: httpx.BaseTransport | None,
    que: str,
    bloquear_internas: bool = False,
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
        inicial_interna = _redireccion_interna(
            (urlparse(direccion).hostname or "").lower(), resolver=False
        )
        for _salto in range(6):
            esquema, anfitrion_actual, puerto_actual = _origen(direccion_actual)
            # Proteger = no conectar a la red interna en este salto:
            # siempre en modo servidor; en local, salvo que la propia
            # persona escribiera una dirección interna (su oficina).
            # Salto 0 en local: lo escrito manda (puede ser su oficina),
            # pero se fija la IP resuelta; redirecciones, protegidas
            # salvo que la inicial ya fuera interna.
            proteger = bloquear_internas or (_salto > 0 and not inicial_interna)
            if transporte is not None:
                # Solo pruebas: sin red real no hay rebinding que fijar,
                # pero los literales internos siguen bloqueados.
                if proteger and _redireccion_interna(anfitrion_actual, resolver=False):
                    raise ValueError(
                        "Esa dirección apunta a una dirección interna y no se ha "
                        "seguido. Comprueba el enlace y pega la dirección "
                        "final directamente."
                    )
                intentos: list = [None]
                sin_proxy = True
            elif not proteger and _proxy_para(direccion_actual):
                # Red propia con proxy del entorno: quien resuelve es
                # el proxy de la persona, como hasta ahora.
                intentos = [None]
                sin_proxy = False
            else:
                # Fijar la IP validada: httpx no re-resuelve el nombre
                # al conectar (DNS rebinding) y el proxy no puede
                # re-resolver por su cuenta en saltos protegidos.
                intentos = list(_resolver_validado(anfitrion_actual, puerto_actual, proteger))
                if _salto == 0:
                    inicial_interna = any(_es_interna(ip) for ip in intentos)
                sin_proxy = True
            destino_redireccion = None
            for indice_intento, ip in enumerate(intentos):
                if ip is None:
                    url_peticion = direccion_actual
                    cabeceras_peticion = cabeceras_actuales
                    extensiones: dict = {}
                else:
                    url_peticion = str(httpx.URL(direccion_actual).copy_with(host=str(ip)))
                    host_original = anfitrion_actual
                    if ":" in host_original and not host_original.startswith("["):
                        host_original = f"[{host_original}]"
                    puerto_defecto = 443 if esquema == "https" else 80
                    if puerto_actual != puerto_defecto:
                        host_original = f"{host_original}:{puerto_actual}"
                    cabeceras_peticion = {**cabeceras_actuales, "Host": host_original}
                    extensiones = (
                        {"sni_hostname": _nombre_limpio(anfitrion_actual)}
                        if esquema == "https"
                        and _ip_de_anfitrion(_nombre_limpio(anfitrion_actual)) is None
                        else {}
                    )
                try:
                    with (
                        _cliente(
                            direccion_actual,
                            cabeceras_peticion,
                            transporte,
                            sin_proxy=sin_proxy,
                        ) as cliente,
                        cliente.stream(
                            "GET", url_peticion, extensions=extensiones
                        ) as respuesta_stream,
                    ):
                        if respuesta_stream.status_code in (301, 302, 303, 307, 308):
                            destino_redireccion = respuesta_stream.headers.get("location", "")
                            break
                        # En trozos y con tope: una respuesta desbocada
                        # no llena la memoria ni el disco.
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
                except (httpx.ConnectError, httpx.ConnectTimeout):
                    # Otra IP validada puede responder; nunca una nueva
                    # resolución sin validar.
                    if indice_intento == len(intentos) - 1:
                        raise
                    continue
            if respuesta is not None:
                break
            if not destino_redireccion:
                break
            siguiente = validar_direccion(urljoin(direccion_actual, destino_redireccion))
            if _origen(siguiente) != _origen(direccion_actual):
                cabeceras_actuales = {
                    clave: valor
                    for clave, valor in cabeceras_actuales.items()
                    if clave.lower() != "authorization"
                }
            direccion_actual = siguiente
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
        listas = [
            (clave, valor)
            for clave, valor in datos.items()
            if isinstance(valor, list) and valor and all(isinstance(fila, dict) for fila in valor)
        ]
        if listas:
            # La clave que dice «aquí van las filas» manda sobre una
            # lista de enlaces que venga antes; con varias listas y
            # ninguna reconocible no se elige a ciegas la primera,
            # que puede ser justo la que no es.
            conocidas = (
                "datos",
                "data",
                "resultados",
                "results",
                "items",
                "filas",
                "rows",
                "registros",
                "records",
                "elementos",
            )
            for clave, valor in listas:
                if clave.casefold() in conocidas:
                    return valor
            if len(listas) == 1:
                return listas[0][1]
            nombres = ", ".join(f"«{clave}»" for clave, _ in listas)
            raise ValueError(
                f"Ese servicio devuelve varias listas de filas ({nombres}) "
                "y no se sabe cuál traer. Pide la dirección de una sola "
                "lista o descarga el archivo y súbelo para elegir."
            )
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
    bloquear_internas: bool = False,
) -> tuple[list[str], list[dict]]:
    """Lee las filas de una API web que devuelve JSON, en bruto.

    Args:
        direccion: dirección http/https de la API.
        clave: clave de acceso, si la API la pide; se envía como
            ``Authorization: Bearer <clave>`` solo en esta petición;
            esta función no la guarda en ningún sitio (guardarla
            como llave, si se marca al cargar, es de quien llama y
            fuera del proyecto).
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
        if not token_api_enviable(clave):
            raise ValueError(
                "El token de la API lleva caracteres que no se "
                "pueden enviar en la cabecera de acceso (acentos, "
                "eñes, espacios o caracteres de control): los "
                "tokens de API solo admiten letras, números y "
                "signos habituales sin espacios. Revisa el token "
                "en el servicio, vuelve a meterlo tal cual te lo "
                "dieron y, si era la llave guardada de la fuente, "
                "cámbiala en Ajustes, «Llaves de fuentes». No se "
                "ha enviado nada."
            )
        esquema, anfitrion, _puerto = _origen(direccion_valida)
        ip = _ip_de_anfitrion(anfitrion)
        es_local = anfitrion.rstrip(".") in ("localhost",) or (ip is not None and ip.is_loopback)
        if esquema != "https" and not es_local:
            raise ValueError(
                "La clave de la API solo se envía por una dirección segura "
                "(https://), para que no viaje en claro. Pide la dirección "
                "https de ese servicio y vuelve a intentarlo."
            )
        cabeceras["Authorization"] = f"Bearer {clave.strip()}"
    respuesta = _pedir(
        direccion_valida, cabeceras, transporte, "la API", bloquear_internas=bloquear_internas
    )
    try:
        # El mismo JSON estricto de la llegada: una clave repetida
        # taparía un valor, Infinity/NaN no son JSON y un número que
        # no cabe llegaría infinito o redondeado sin decir nada.
        datos = cargar_json_sin_duplicadas(respuesta.text)
    except ClaveJsonDuplicadaError as fallo:
        raise ValueError(
            f"Ese servicio devuelve la clave «{fallo.clave}» repetida en "
            "un objeto y un valor taparía al otro. No se ha traído nada."
        ) from None
    except TextoNoSanoError as fallo:
        raise ValueError(
            f"Ese servicio devuelve en «{fallo.ruta}» un texto con "
            "caracteres que no se pueden guardar (un carácter suelto "
            "o de control). No se ha traído nada: revisa ese campo "
            "en el servicio y vuelve a intentarlo."
        ) from None
    except ValueError:
        raise ValueError(
            "Esa dirección no ha devuelto datos que se puedan leer. Comprueba "
            "que es la dirección de los datos y no la de una página web."
        ) from None
    filas_crudas = _filas_desde_json(datos)
    if len(filas_crudas) > 2_000_000:
        raise ValueError(
            "Esa API devuelve demasiadas filas. Pide menos datos "
            "(por ejemplo, un periodo más corto) y vuelve a intentarlo."
        )
    columnas = []
    vistas: set[str] = set()
    for fila in filas_crudas:
        for clave_fila in fila:
            if clave_fila not in vistas:
                vistas.add(clave_fila)
                columnas.append(clave_fila)
                if len(columnas) > 1000:
                    raise ValueError(
                        "Esa API devuelve demasiadas columnas distintas. "
                        "Pide menos datos y vuelve a intentarlo."
                    )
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
    ".sepa": "sepa",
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
    # Un comentario o la declaración XML delante no convierten una
    # página HTML en XML: se saltan antes de mirar la raíz.
    raiz = texto
    while raiz.startswith("<!--") and "-->" in raiz:
        raiz = raiz.split("-->", 1)[1].lstrip()
    if raiz.startswith("<?xml") and "?>" in raiz:
        raiz = raiz.split("?>", 1)[1].lstrip()
        while raiz.startswith("<!--") and "-->" in raiz:
            raiz = raiz.split("-->", 1)[1].lstrip()
    bajo = raiz[:200].lower()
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
    bloquear_internas: bool = False,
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
        bloquear_internas=bloquear_internas,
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
