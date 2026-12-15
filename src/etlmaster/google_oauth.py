"""Conexión con Google por OAuth 2.0 (solo lectura de Google Sheets).

Flujo Authorization Code con PKCE (S256) y ``state`` aleatorio
anti-CSRF guardado en memoria de la instancia, con un cliente OAuth
tipo «Aplicación de escritorio» de Google Cloud. El identificador y el
secreto del cliente llegan de la configuración (variables
``ETLMASTER_GOOGLE_CLIENT_ID`` y ``ETLMASTER_GOOGLE_CLIENT_SECRET``) y
nunca se guardan en el proyecto. El token de la persona usuaria (acceso
+ refresco) se guarda en el archivo indicado, con permisos 0600, y
nunca se muestra en mensajes ni se guarda en la base de datos.

Solo se pide lectura de hojas (``spreadsheets.readonly``) y lectura de
Drive (``drive.readonly``, solo para listar «Mis hojas»); ``openid`` y
``email`` solo sirven para mostrar con qué cuenta se está conectado.
"""

import base64
import hashlib
import json
import logging
import os
import re
import secrets
import time
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlencode

import httpx

logger = logging.getLogger(__name__)

URL_AUTORIZACION = "https://accounts.google.com/o/oauth2/v2/auth"
# OJO: las bases para el cliente HTTP son solo el anfitrión, sin ruta.
# httpx une la base con la ruta pedida, y si la base ya trae una ruta la
# duplica ("/token" + "/token" -> "/token/token", error 404 de Google).
# Por eso aquí van las bases sin ruta y la ruta en cada petición.
_BASE_TOKEN = "https://oauth2.googleapis.com"
_BASE_USERINFO = "https://openidconnect.googleapis.com"
_BASE_GOOGLE_APIS = "https://www.googleapis.com"
_BASE_SHEETS = "https://sheets.googleapis.com"
# Google exige la URL completa como valor de los ámbitos de Sheets y
# Drive; el nombre corto («spreadsheets.readonly») lo rechaza.
AMBITOS = (
    "openid email https://www.googleapis.com/auth/spreadsheets.readonly "
    "https://www.googleapis.com/auth/drive.readonly"
)
# Redirección de bucle local: la aplicación corre en este puerto.
REDIRECT_URI = "http://127.0.0.1:8103/auth/google/callback"
# El inicio de sesión caduca si no se completa en 10 minutos.
_CADUCIDAD_PENDIENTE_SEGUNDOS = 600
# El token se renueva si caduca en menos de un minuto.
_MARGEN_REFRESCO_SEGUNDOS = 60


def extraer_id_hoja(texto: str) -> str:
    """Saca el identificador de una hoja de Sheets de un texto pegado.

    Args:
        texto: dirección de la hoja o su identificador suelto.

    Returns:
        El identificador de la hoja.

    Raises:
        ValueError: en lenguaje llano si no se reconoce ninguna hoja.
    """
    limpio = (texto or "").strip()
    if re.fullmatch(r"[A-Za-z0-9-_]{20,}", limpio):
        return limpio
    # Solo una dirección de Google de verdad: un documento de Docs o
    # un /spreadsheets/d/ en cualquier otro sitio no es una hoja y
    # aceptarlo llevaba el identificador a pedir otra cosa.
    from urllib.parse import urlparse

    partes = urlparse(limpio)
    anfitrion = (partes.hostname or "").casefold()
    if partes.scheme in ("http", "https") and (
        anfitrion == "google.com" or anfitrion.endswith(".google.com")
    ):
        coincidencia = re.search(r"/spreadsheets/d/([A-Za-z0-9-_]+)", partes.path)
        if coincidencia:
            return coincidencia.group(1)
        if anfitrion == "drive.google.com":
            coincidencia = re.search(r"/file/d/([A-Za-z0-9-_]+)", partes.path)
            if coincidencia:
                return coincidencia.group(1)
    raise ValueError(
        "No se reconoce la hoja de Google en ese texto. Pega la dirección "
        "completa de la hoja, por ejemplo "
        "https://docs.google.com/spreadsheets/d/…/edit."
    )


def _nombres_unicos(cabeceras: list[Any]) -> list[str]:
    """Normaliza solo los nombres de columna, sin tocar los datos.

    Args:
        cabeceras: valores de la fila de cabecera, tal cual llegaron.

    Returns:
        Nombres únicos en el mismo orden: uno vacío pasa a «columna N»
        (su posición, desde 1) y uno repetido a «nombre (2)», etc., para
        no perder ninguna columna.
    """
    nombres: list[str] = []
    usados: set[str] = set()
    for posicion, cabecera in enumerate(cabeceras, start=1):
        nombre = "" if cabecera is None else str(cabecera)
        if not nombre.strip():
            nombre = f"columna {posicion}"
        if nombre in usados:
            sufijo = 2
            while f"{nombre} ({sufijo})" in usados:
                sufijo += 1
            nombre = f"{nombre} ({sufijo})"
        usados.add(nombre)
        nombres.append(nombre)
    return nombres


class GoogleOAuth:
    """Sesión de Google de la persona usuaria: conectar y leer hojas.

    Attributes:
        configurado: si hay identificador y secreto del cliente OAuth.
    """

    def __init__(
        self,
        client_id: str | None,
        client_secret: str | None,
        ruta_token: Path,
        transporte: httpx.BaseTransport | None = None,
        redirect_uri: str | None = None,
        exigir_redireccion: bool = False,
    ) -> None:
        """Prepara la conexión con Google (sin conectar todavía).

        Args:
            client_id: identificador del cliente OAuth de Google Cloud;
                vacío o None significa «sin configurar».
            client_secret: secreto de ese cliente; solo vive en memoria
                y en las peticiones a Google, nunca se guarda.
            ruta_token: archivo donde se guarda el token de la persona
                usuaria (permisos 0600).
            transporte: transporte httpx alternativo, solo para pruebas.
        """
        self._client_id = (client_id or "").strip()
        self._client_secret = (client_secret or "").strip()
        self._ruta_token = Path(ruta_token)
        self._transporte = transporte
        self._redirect_uri = (redirect_uri or REDIRECT_URI).strip()
        self._exigir_redireccion = exigir_redireccion and not redirect_uri
        # Inicio de sesión en curso: state + verificador PKCE, en memoria.
        self._pendiente: dict | None = None

    @property
    def configurado(self) -> bool:
        """Si la conexión con Google está configurada.

        Returns:
            True si hay identificador y secreto del cliente OAuth.
        """
        return bool(
            self._client_id
            and self._client_secret
            and not self._exigir_redireccion
            and self._redireccion_valida()
        )

    def _redireccion_valida(self) -> bool:
        from urllib.parse import urlparse

        partes = urlparse(self._redirect_uri)
        local = partes.hostname in ("127.0.0.1", "localhost", "::1")
        return bool(
            partes.hostname
            and partes.path == "/auth/google/callback"
            and (partes.scheme == "https" or (local and partes.scheme == "http"))
            and not partes.username
            and not partes.password
            and not partes.query
            and not partes.fragment
        )

    def _exigir_configurado(self) -> None:
        """Falla en lenguaje llano si falta la configuración de Google.

        Raises:
            ValueError: si no hay identificador o secreto del cliente.
        """
        if not self.configurado:
            raise ValueError(
                "Google Sheets todavía no está preparado en este equipo. "
                "Quien instaló la aplicación puede prepararlo: credenciales "
                "de Google en el archivo .env, creadas en Google Cloud "
                "Console: crea un "
                "proyecto, activa las API de Google Sheets y de Drive y crea "
                "credenciales OAuth de tipo «Aplicación de escritorio»."
            )

    def _cliente(self, base: str, token: str | None = None) -> httpx.Client:
        """Cliente HTTP para una base de Google (solo anfitrión, sin ruta).

        Args:
            base: base sin ruta (ver el aviso junto a las constantes).
            token: token de acceso para la cabecera Authorization, si va.

        Returns:
            Cliente httpx listo; quien llama lo cierra. Con transporte de
            pruebas no se pone proxy, para que las pruebas sean locales;
            sin él se usa el proxy del entorno si lo hay (sin leer
            ``no_proxy``, que en algunos entornos httpx no interpreta).
        """
        cabeceras = {"Authorization": f"Bearer {token}"} if token else {}
        proxy = None
        if self._transporte is None:
            proxy = (
                os.environ.get("https_proxy")
                or os.environ.get("HTTPS_PROXY")
                or os.environ.get("http_proxy")
                or os.environ.get("HTTP_PROXY")
                or None
            )
        return httpx.Client(
            base_url=base,
            headers=cabeceras,
            timeout=15.0,
            transport=self._transporte,
            trust_env=False,
            proxy=proxy,
        )

    def url_login(self) -> str:
        """Dirección de Google para conectar la cuenta.

        Guarda en memoria el ``state`` anti-CSRF y el verificador PKCE
        del intento; el callback los comprueba al volver. Cada llamada
        empieza un intento nuevo e invalida el anterior.

        Returns:
            URL de autorización de Google (Authorization Code + PKCE
            S256, redirección al bucle local de la aplicación).

        Raises:
            ValueError: en lenguaje llano si Google no está configurado.
        """
        self._exigir_configurado()
        estado = secrets.token_urlsafe(24)
        verificador = secrets.token_urlsafe(32)
        resumen = hashlib.sha256(verificador.encode("ascii")).digest()
        reto = base64.urlsafe_b64encode(resumen).decode("ascii").rstrip("=")
        self._pendiente = {
            "estado": estado,
            "verificador": verificador,
            "creado_en": time.time(),
        }
        parametros = {
            "client_id": self._client_id,
            "redirect_uri": self._redirect_uri,
            "response_type": "code",
            "scope": AMBITOS,
            "state": estado,
            "code_challenge": reto,
            "code_challenge_method": "S256",
            "access_type": "offline",
            "prompt": "consent",
        }
        return f"{URL_AUTORIZACION}?{urlencode(parametros)}"

    def _detalle_error(self, respuesta: httpx.Response) -> tuple[str, str]:
        """Código y descripción del error que devuelve Google.

        Args:
            respuesta: respuesta de error de Google.

        Returns:
            Par (código, descripción); vacíos si Google no los mandó. No
            contienen secretos: sirven para explicar el fallo en llano.
        """
        try:
            datos = respuesta.json()
        except ValueError:
            datos = {}
        if not isinstance(datos, dict):
            return "", ""
        error = datos.get("error")
        if isinstance(error, dict):
            # Formato de las API de Sheets/Drive: error.status/message.
            codigo = str(error.get("status") or error.get("code") or "").strip()
            descripcion = str(error.get("message") or "").strip()
            return codigo, descripcion
        return (
            str(error or "").strip(),
            str(datos.get("error_description") or "").strip(),
        )

    def _error_google(self, respuesta: httpx.Response, que: str) -> ValueError:
        """Traduce un error de Google a un ValueError en lenguaje llano.

        Args:
            respuesta: respuesta de error de Google.
            que: qué se intentaba («conectar con Google», «leer la hoja»…).

        Returns:
            ValueError listo para mostrar, con el detalle llano del caso:
            redirección no registrada, permiso denegado, API no activada,
            sesión caducada, permisos insuficientes u hoja no accesible.
        """
        codigo, descripcion = self._detalle_error(respuesta)
        detalle = f"{codigo} {descripcion}".lower()
        if codigo == "redirect_uri_mismatch" or "redirect_uri_mismatch" in detalle:
            return ValueError(
                "Google rechaza la conexión porque la dirección de vuelta no "
                f"está registrada: en el cliente OAuth de Google Cloud debe "
                f"figurar exactamente {self._redirect_uri}. Revísalo y vuelve a "
                "pulsar «Conectar con Google»."
            )
        if codigo == "access_denied" or "access_denied" in detalle:
            return ValueError(
                "Has denegado el permiso en Google, así que no se ha "
                "conectado la cuenta. Si quieres conectar, vuelve a pulsar "
                "«Conectar con Google» y acepta los permisos de lectura."
            )
        if any(
            marca in detalle
            for marca in (
                "service_disabled",
                "accessnotconfigured",
                "has not been used in project",
                "api has not been used",
                "is disabled",
            )
        ):
            return ValueError(
                "La API de Google no está activada en el proyecto de Google "
                "Cloud de estas credenciales. Activa la API de Google "
                "Sheets y la de Google Drive en ese proyecto y vuelve a "
                "intentarlo."
            )
        if codigo in ("invalid_client", "unauthorized_client"):
            return ValueError(
                "Google no reconoce la conexión preparada en este equipo. "
                "Quien instaló la aplicación puede revisar las credenciales "
                "de Google en el archivo .env."
            )
        if codigo == "invalid_grant":
            return ValueError(
                "El código de conexión de Google ya caducó o ya se usó. "
                "Vuelve a pulsar «Conectar con Google» e inténtalo de nuevo."
            )
        if respuesta.status_code == 401:
            return ValueError(
                "La sesión de Google caducó o se revocó. Desconecta y vuelve "
                "a conectar tu cuenta de Google."
            )
        if respuesta.status_code == 403:
            return ValueError(
                "Google no deja hacerlo con los permisos de esta sesión. "
                "Desconecta y vuelve a conectar tu cuenta de Google "
                "aceptando los permisos de lectura de hojas y Drive."
            )
        if respuesta.status_code == 404:
            return ValueError(
                "Google no encuentra esa hoja, o tu cuenta no tiene acceso "
                "a ella. Revisa la dirección y que la hoja esté compartida "
                "con tu cuenta."
            )
        # El código de Google va al registro del servidor, no a la pantalla.
        logger.warning(
            "Google respondió %s al %s (%s: %s)",
            respuesta.status_code,
            que,
            codigo,
            descripcion,
        )
        return ValueError(
            f"No se ha podido {que}. Inténtalo de nuevo; si sigue fallando, "
            "desconecta y vuelve a conectar tu cuenta de Google."
        )

    def _pedir(
        self,
        base: str,
        metodo: str,
        ruta: str,
        que: str,
        token: str | None = None,
        datos: dict | None = None,
        parametros: dict | None = None,
    ) -> dict:
        """Petición a Google con los errores ya traducidos a llano.

        Args:
            base: base sin ruta del servicio de Google.
            metodo: «GET» o «POST».
            ruta: ruta dentro de esa base (empieza por «/»).
            que: qué se intentaba, para el mensaje de error.
            token: token de acceso, si la petición lo lleva.
            datos: formulario del POST, si lo hay.
            parametros: parámetros de la dirección, si los hay.

        Returns:
            El JSON de la respuesta como dict.

        Raises:
            ValueError: en lenguaje llano si Google no responde o
                devuelve un error.
        """
        try:
            with self._cliente(base, token) as cliente:
                respuesta = cliente.request(metodo, ruta, data=datos, params=parametros)
        except httpx.TransportError as exc:
            raise ValueError(
                "No se ha podido conectar con Google. Comprueba la conexión "
                "a internet e inténtalo de nuevo."
            ) from exc
        if len(respuesta.content) > 32 * 1024 * 1024:
            raise ValueError(
                "Google ha devuelto demasiados datos de una vez. Reduce la hoja "
                "o la pestaña y vuelve a intentarlo; no se ha cargado nada."
            )
        if respuesta.status_code != 200:
            raise self._error_google(respuesta, que)
        try:
            cuerpo = respuesta.json()
        except ValueError:
            raise ValueError(
                f"Google ha respondido algo que no se entiende al {que}. Inténtalo de nuevo."
            ) from None
        return cuerpo if isinstance(cuerpo, dict) else {}

    def _guardar_token(self, datos: dict) -> None:
        """Guarda el token en su archivo con permisos 0600.

        Args:
            datos: token de acceso, de refresco, caducidad y correo.
        """
        self._ruta_token.parent.mkdir(parents=True, exist_ok=True)
        # Temporal exclusivo 0600 y renombrado atómico: si la ruta del
        # token fuera un enlace a otro archivo, se sustituye el enlace,
        # nunca se escribe sobre su destino.
        temporal = self._ruta_token.with_name(self._ruta_token.name + ".tmp")
        temporal.unlink(missing_ok=True)
        descriptor = os.open(temporal, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            os.write(descriptor, json.dumps(datos).encode("utf-8"))
        finally:
            os.close(descriptor)
        os.replace(temporal, self._ruta_token)
        os.chmod(self._ruta_token, 0o600)

    def _cargar_token(self) -> dict | None:
        """Token guardado de la persona usuaria, si hay sesión.

        Returns:
            El dict guardado, o None si no hay archivo o está corrupto.
        """
        try:
            datos = json.loads(self._ruta_token.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return datos if isinstance(datos, dict) and datos.get("refresh_token") else None

    def intercambiar_codigo(self, code: str, state: str) -> str:
        """Canjea el código que devuelve Google por el token y lo guarda.

        Args:
            code: código de autorización del callback de Google.
            state: ``state`` del callback; debe ser el del intento que
                empezó ``url_login`` en esta misma instancia.

        Returns:
            El correo de la cuenta conectada.

        Raises:
            ValueError: en lenguaje llano si el intento caducó o el
                ``state`` no coincide, Google deniega el permiso, la
                redirección no está registrada, la API no está activada
                o Google no devuelve el permiso para mantener la sesión.
        """
        self._exigir_configurado()
        pendiente = self._pendiente
        self._pendiente = None  # un intento, un uso: se consume siempre
        if (
            pendiente is None
            or not state
            or not secrets.compare_digest(str(pendiente["estado"]), str(state))
            or time.time() - float(pendiente["creado_en"]) > _CADUCIDAD_PENDIENTE_SEGUNDOS
        ):
            raise ValueError(
                "La conexión con Google caducó o no se inició aquí. "
                "Vuelve a pulsar «Conectar con Google»."
            )
        if not code:
            raise ValueError(
                "Google no ha completado la conexión. Vuelve a "
                "pulsar «Conectar con Google» e inténtalo de nuevo."
            )
        datos = self._pedir(
            _BASE_TOKEN,
            "POST",
            "/token",
            "conectar con Google",
            datos={
                "code": code,
                "client_id": self._client_id,
                "client_secret": self._client_secret,
                "redirect_uri": self._redirect_uri,
                "grant_type": "authorization_code",
                "code_verifier": pendiente["verificador"],
            },
        )
        anterior = self._cargar_token() or {}
        refresco = datos.get("refresh_token") or anterior.get("refresh_token")
        if not datos.get("access_token") or not refresco:
            raise ValueError(
                "Google no ha dado permiso para mantener la sesión. "
                "Vuelve a pulsar «Conectar con Google» e inténtalo de nuevo."
            )
        usuario = self._pedir(
            _BASE_USERINFO,
            "GET",
            "/v1/userinfo",
            "saber con qué cuenta has conectado",
            token=str(datos["access_token"]),
        )
        correo = str(usuario.get("email") or "").strip()
        if not correo:
            raise ValueError(
                "Google no ha dicho con qué cuenta has conectado. Vuelve a pulsar "
                "«Conectar con Google» e inténtalo de nuevo."
            )
        self._guardar_token(
            {
                "access_token": datos["access_token"],
                "refresh_token": refresco,
                "expira_en": time.time() + float(datos.get("expires_in", 3600)),
                "correo": correo,
            }
        )
        return correo

    def estado(self) -> dict:
        """Si hay sesión con Google y con qué cuenta.

        Returns:
            Dict ``{"conectado": bool, "correo": str | None}``.
        """
        token = self._cargar_token()
        if token is None:
            return {"conectado": False, "correo": None}
        return {"conectado": True, "correo": token.get("correo") or None}

    def desconectar(self) -> None:
        """Quita la sesión: revoca el token en Google y borra el archivo.

        La revocación es de mejor esfuerzo: si no hay red, el archivo se
        borra igual y la sesión deja de usarse en este equipo.
        """
        self._pendiente = None
        token = self._cargar_token()
        if token and token.get("refresh_token"):
            try:
                with self._cliente("https://oauth2.googleapis.com") as cliente:
                    cliente.post("/revoke", data={"token": str(token["refresh_token"])})
            except Exception:
                logger.warning("No se ha podido revocar la sesión de Google.")
        self._ruta_token.unlink(missing_ok=True)

    def token_valido(self) -> str:
        """Token de acceso válido, renovado solo si estaba caducando.

        Returns:
            El token de acceso para pedir hojas a Google.

        Raises:
            ValueError: en lenguaje llano si no hay sesión, Google no
                está configurado para renovarla o la sesión se revocó.
        """
        token = self._cargar_token()
        if token is None:
            raise ValueError("No hay sesión con Google: conecta tu cuenta para leer tus hojas.")
        if time.time() <= float(token.get("expira_en", 0)) - _MARGEN_REFRESCO_SEGUNDOS:
            return str(token["access_token"])
        self._exigir_configurado()
        datos = self._pedir(
            _BASE_TOKEN,
            "POST",
            "/token",
            "renovar la sesión de Google",
            datos={
                "grant_type": "refresh_token",
                "refresh_token": token["refresh_token"],
                "client_id": self._client_id,
                "client_secret": self._client_secret,
            },
        )
        if not datos.get("access_token"):
            raise ValueError(
                "La sesión de Google caducó o se revocó. Desconecta y vuelve a conectar con Google."
            )
        nuevo = {
            "access_token": datos["access_token"],
            # Google no siempre devuelve otro de refresco: vale el anterior.
            "refresh_token": datos.get("refresh_token") or token["refresh_token"],
            "expira_en": time.time() + float(datos.get("expires_in", 3600)),
            "correo": token.get("correo"),
        }
        self._guardar_token(nuevo)
        return str(nuevo["access_token"])

    def listar_hojas(self) -> list[dict]:
        """Hojas de cálculo de la cuenta en Google Drive («Mis hojas»).

        Returns:
            Lista de dicts ``{"id": ..., "titulo": ...}``, de la hoja
            modificada más recientemente a la más antigua.

        Raises:
            ValueError: en lenguaje llano si no hay sesión, falta el
                permiso de Drive o la API de Drive no está activada.
        """
        token = self.token_valido()
        hojas: list[dict] = []
        pagina: str | None = None
        for _ in range(100):
            parametros: dict[str, Any] = {
                "q": "mimeType = 'application/vnd.google-apps.spreadsheet' and trashed = false",
                "fields": "nextPageToken,files(id,name,modifiedTime)",
                "orderBy": "modifiedTime desc",
                "pageSize": 100,
            }
            if pagina:
                parametros["pageToken"] = pagina
            datos = self._pedir(
                _BASE_GOOGLE_APIS,
                "GET",
                "/drive/v3/files",
                "listar tus hojas de Google",
                token=token,
                parametros=parametros,
            )
            hojas.extend(
                {"id": str(archivo.get("id") or ""), "titulo": str(archivo.get("name") or "")}
                for archivo in datos.get("files", [])
                if isinstance(archivo, dict) and archivo.get("id")
            )
            pagina = datos.get("nextPageToken") or None
            if not pagina:
                return hojas
        raise ValueError(
            "Tu cuenta de Google tiene demasiadas hojas para listarlas de una "
            "vez. Pega la dirección de la hoja que quieres cargar."
        )

    def pestanas(self, hoja_id: str) -> dict:
        """Título y pestañas de una hoja de Google Sheets.

        Args:
            hoja_id: identificador de la hoja o su dirección completa.

        Returns:
            Dict ``{"titulo": ..., "pestanas": [...]}`` con los nombres
            de pestaña en el orden de la hoja.

        Raises:
            ValueError: en lenguaje llano si no hay sesión, la hoja no
                existe o la cuenta no tiene acceso a ella.
        """
        token = self.token_valido()
        identificador = extraer_id_hoja(hoja_id)
        datos = self._pedir(
            _BASE_SHEETS,
            "GET",
            f"/v4/spreadsheets/{quote(identificador, safe='')}",
            "leer la hoja de Google",
            token=token,
            parametros={"fields": "properties.title,sheets.properties.title"},
        )
        titulo = str((datos.get("properties") or {}).get("title") or "")
        nombres = [
            str((hoja.get("properties") or {}).get("title") or "")
            for hoja in datos.get("sheets", [])
            if isinstance(hoja, dict) and (hoja.get("properties") or {}).get("title")
        ]
        return {"titulo": titulo, "pestanas": nombres}

    def leer_hoja(self, hoja_id: str, pestana: str) -> tuple[list[str], list[dict]]:
        """Lee una pestaña entera en bruto, sin limpiar nada.

        La primera fila es la cabecera. Las filas cortas se completan
        con None y las filas más largas que la cabecera **amplían** la
        tabla con columnas «columna N» (decisión: en la llegada en
        bruto no se pierde ningún dato; recortar es trabajo del lienzo).

        Args:
            hoja_id: identificador de la hoja o su dirección completa.
            pestana: nombre de la pestaña; si viene vacío, la primera.

        Returns:
            Par (columnas, filas) con los valores tal cual están en la
            hoja (texto tal cual, celdas vacías como texto vacío o None
            donde la fila no llega).

        Raises:
            ValueError: en lenguaje llano si no hay sesión, la hoja o la
                pestaña no existen, la cuenta no tiene acceso o la
                pestaña está vacía.
        """
        token = self.token_valido()
        identificador = extraer_id_hoja(hoja_id)
        nombre_pestana = (pestana or "").strip()
        if not nombre_pestana:
            nombres = self.pestanas(identificador)["pestanas"]
            if not nombres:
                raise ValueError("Esa hoja de Google no tiene ninguna pestaña que leer.")
            nombre_pestana = nombres[0]
        # Rango A1 con el nombre entre comillas simples (se duplican las
        # que lleve dentro) y codificado entero para la dirección.
        rango = "'" + nombre_pestana.replace("'", "''") + "'"
        datos = self._pedir(
            _BASE_SHEETS,
            "GET",
            f"/v4/spreadsheets/{quote(identificador, safe='')}/values/{quote(rango, safe='')}",
            "leer la hoja de Google",
            token=token,
        )
        valores = datos.get("values") or []
        if sum(len(f) for f in valores if isinstance(f, list)) > 2_000_000:
            raise ValueError(
                "Esa pestaña tiene demasiadas celdas para traerla de una vez. "
                "Divide la hoja o carga una pestaña más pequeña; no se ha cargado nada."
            )
        if not valores or not isinstance(valores[0], list):
            raise ValueError(f"La pestaña «{nombre_pestana}» está vacía: no tiene ni cabecera.")
        ancho = max(len(fila) for fila in valores if isinstance(fila, list))
        cabeceras = list(valores[0]) + [None] * (ancho - len(valores[0]))
        columnas = _nombres_unicos(cabeceras)
        filas = [
            {
                columna: fila[indice] if indice < len(fila) else None
                for indice, columna in enumerate(columnas)
            }
            for fila in valores[1:]
            if isinstance(fila, list)
        ]
        return columnas, filas
