"""Llaves guardadas de fuentes para la pasada desatendida (G4.1).

Una llave es la contraseña de una base de datos o el token de una
API que una fuente necesita para traerse sola, sin una persona
delante. El valor nunca vive en la base de la aplicación, en el
proyecto, en una exportación, en una copia, en registros ni en
historiales: la fuente solo referencia su llave por su id y guarda
metadatos sin valor (guardada sí/no y cuándo).

Dónde vive el valor según el modo:

- Local: en el llavero del sistema operativo (Windows Credential
  Manager, macOS Keychain o Linux Secret Service) mediante la
  librería ``keyring``. Sin llavero disponible o bloqueado no se
  guarda en claro como apaño: se declara en llano y no se guarda.
- Servidor: cifrado en reposo (AES-256-GCM) en un archivo de la
  carpeta de datos de la cuenta, con clave derivada por cuenta
  (HKDF) de la clave maestra de entorno
  ``ETLMASTER_LLAVE_MAESTRA``. La maestra nunca se guarda junto al
  cifrado ni sale en mensajes. Sin maestra configurada no se
  guardan llaves y se declara en llano. El archivo de llaves
  cifradas no viaja en la copia de la cuenta, como el token de
  Google: al restaurar hay que volver a meter cada llave.

Ningún mensaje de error de este módulo lleva el valor de una llave.
"""

import base64
import contextlib
import json
import os
import secrets
import sys
import threading
import time
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

# Servicio con el que las llaves constan en el llavero del sistema.
SERVICIO_LLAVERO = "ETLMaster"
# Archivo de llaves cifradas dentro de la carpeta de datos de la
# cuenta en modo servidor. Excluido de copias como google_token.json.
ARCHIVO_LLAVES_SERVIDOR = "llaves_cifradas.json"
# Longitud mínima declarada de la clave maestra del servidor: una
# maestra corta se rechaza en llano antes que cifrar con ella.
MINIMO_CLAVE_MAESTRA = 16


class ErrorLlave(ValueError):
    """Fallo de llave guardada, en llano y sin filtrar el valor.

    Attributes:
        clase: ``ausente`` (no consta guardada), ``bloqueado`` (el
            llavero no responde o está bloqueado), ``sin_llavero``
            (este equipo no tiene llavero utilizable), ``sin_maestra``
            (servidor sin clave maestra válida) o ``cifrado`` (el
            archivo de llaves no se puede abrir).
    """

    def __init__(self, mensaje: str, clase: str = "ausente") -> None:
        super().__init__(mensaje)
        self.clase = clase


class ErrorPurgaLlaves(ValueError):
    """Purgar un proyecto se detiene: alguna llave no se borró.

    El proyecto queda en la papelera para reintentarlo tras
    desbloquear el almacén; solo una purga forzada y confirmada
    lo borra dejando esas llaves declaradas en el almacén.

    Attributes:
        llaves_no_borradas: nombres visibles de las fuentes cuya
            llave sigue en el almacén. Nunca valores.
    """

    def __init__(
        self, mensaje: str, llaves_no_borradas: list[str]
    ) -> None:
        super().__init__(mensaje)
        self.llaves_no_borradas = list(llaves_no_borradas)


def referencia_fuente(fuente_id: str) -> str:
    """Referencia de la llave de una fuente, por su id.

    Args:
        fuente_id: id interno de la fuente.

    Returns:
        Referencia estable para el llavero o el archivo cifrado;
        no lleva nombre visible ni ningún valor.
    """
    return f"fuente:{fuente_id}"


class BackendLlaves(Protocol):
    """Dónde vive el valor de las llaves según el modo."""

    def guardar(self, referencia: str, valor: str) -> None:
        """Guarda o sustituye el valor de una referencia."""
        ...

    def leer(self, referencia: str) -> str | None:
        """Valor guardado, o ``None`` si no consta."""
        ...

    def borrar(self, referencia: str) -> None:
        """Borra el valor si consta; sin valor no es un error."""
        ...

    def tiene(self, referencia: str) -> bool:
        """Si consta un valor para la referencia, sin enseñarlo."""
        ...

    def descripcion(self) -> str:
        """Dónde se guardan las llaves, en llano y sin prometer de más."""
        ...


def _nombre_llavero_sistema() -> str:
    """Nombre del llavero según el sistema operativo."""
    if sys.platform == "win32":
        return "el llavero de Windows (Credential Manager)"
    if sys.platform == "darwin":
        return "el llavero de macOS (Keychain)"
    return "el llavero del sistema (Secret Service)"


class LlaveroSistema:
    """Llaves en el llavero del sistema operativo, vía ``keyring``.

    La librería se importa al usarla: si no está instalada o el
    equipo no tiene llavero utilizable (sin escritorio, bloqueado),
    cada operación declara en llano que no se puede y nunca se
    guarda en claro como apaño.
    """

    def _keyring(self):
        """Módulo keyring con backend real, o error llano si no hay."""
        try:
            import keyring
        except ImportError:
            raise ErrorLlave(
                "Este equipo no tiene disponible el llavero del "
                "sistema para guardar la llave, así que no se ha "
                "guardado en claro en ningún sitio. Cierra la "
                "aplicación y vuelve a abrirla con el instalador "
                "para que se instale lo que falta, y vuelve a "
                "intentarlo.",
                clase="sin_llavero",
            ) from None
        backend = keyring.get_keyring()
        modulo = type(backend).__module__
        # Los backends «fail» y «null» de keyring no guardan nada:
        # «null» incluso finge guardar. Sin llavero real no vale.
        if modulo.endswith((".fail", ".null")) or type(backend).__name__ in (
            "FailKeyring",
            "NullKeyring",
        ):
            raise ErrorLlave(
                "Este equipo no tiene un llavero del sistema "
                "utilizable ahora mismo (puede faltar el servicio "
                "de llavero del escritorio o estar bloqueado), así "
                "que la llave no se ha guardado en claro en ningún "
                "sitio. Desbloquea tu sesión o el llavero del "
                "sistema y vuelve a intentarlo.",
                clase="sin_llavero",
            )
        return keyring

    def _error_bloqueado(self, accion: str) -> ErrorLlave:
        return ErrorLlave(
            f"No se ha podido {accion} la llave en "
            f"{_nombre_llavero_sistema()}: puede estar bloqueado o "
            "no responder. Desbloquea tu sesión o el llavero del "
            "sistema y vuelve a intentarlo; no se ha guardado en "
            "claro en ningún sitio.",
            clase="bloqueado",
        )

    def guardar(self, referencia: str, valor: str) -> None:
        keyring = self._keyring()
        try:
            keyring.set_password(SERVICIO_LLAVERO, referencia, valor)
        except ErrorLlave:
            raise
        except Exception:
            raise self._error_bloqueado("guardar") from None

    def leer(self, referencia: str) -> str | None:
        keyring = self._keyring()
        try:
            return keyring.get_password(SERVICIO_LLAVERO, referencia)
        except ErrorLlave:
            raise
        except Exception:
            raise self._error_bloqueado("leer") from None

    def borrar(self, referencia: str) -> None:
        keyring = self._keyring()
        try:
            keyring.delete_password(SERVICIO_LLAVERO, referencia)
        except ErrorLlave:
            raise
        except Exception as error:
            # Borrar lo que no consta no es un fallo: la llave ya
            # no está, que es lo que se pedía.
            if type(error).__name__ == "PasswordDeleteError":
                return
            raise self._error_bloqueado("borrar") from None

    def tiene(self, referencia: str) -> bool:
        return self.leer(referencia) is not None

    def descripcion(self) -> str:
        return (
            f"En este equipo, cada llave guardada vive en "
            f"{_nombre_llavero_sistema()}, fuera de la base de "
            "ETLMaster: no viaja en exportaciones ni en copias."
        )


class LlavesCifradasServidor:
    """Llaves cifradas en reposo por cuenta, en modo servidor.

    Args:
        ruta: archivo ``llaves_cifradas.json`` de la carpeta de
            datos de la cuenta.
        clave_maestra: maestra de entorno del servidor; nunca se
            guarda en disco ni sale en mensajes.
        cuenta_id: cuenta dueña; la clave de cifrado se deriva por
            cuenta y el cifrado se ata a cuenta+referencia, así el
            archivo de otra cuenta no abre aquí.
    """

    def __init__(
        self, ruta: str | Path, clave_maestra: str, cuenta_id: str | None
    ) -> None:
        self.ruta = Path(ruta)
        self._maestra = clave_maestra or ""
        self._cuenta_id = cuenta_id or "sin-cuenta"
        self._cerrojo = threading.Lock()

    def _exigir_maestra(self) -> None:
        if len(self._maestra.strip()) < MINIMO_CLAVE_MAESTRA:
            raise ErrorLlave(
                "En el servidor todavía no está configurada la "
                "clave maestra para guardar llaves cifradas "
                "(variable ETLMASTER_LLAVE_MAESTRA del entorno del "
                "servidor, de al menos "
                f"{MINIMO_CLAVE_MAESTRA} caracteres), así que la "
                "llave no se ha guardado en claro en ningún sitio. "
                "Pide a quien administra el servidor que la "
                "configure y vuelve a intentarlo.",
                clase="sin_maestra",
            )

    def _clave_cuenta(self) -> bytes:
        self._exigir_maestra()
        try:
            from cryptography.hazmat.primitives import hashes
            from cryptography.hazmat.primitives.kdf.hkdf import HKDF
        except ImportError:
            raise ErrorLlave(
                "En el servidor falta lo necesario para cifrar "
                "llaves, así que la llave no se ha guardado en "
                "claro en ningún sitio. Pide a quien administra el "
                "servidor que reinstale ETLMaster y vuelve a "
                "intentarlo.",
                clase="cifrado",
            ) from None
        return HKDF(
            algorithm=hashes.SHA256(),
            length=32,
            salt=b"etlmaster-llaves-v1",
            info=f"cuenta:{self._cuenta_id}".encode(),
        ).derive(self._maestra.strip().encode("utf-8"))

    def _aad(self, referencia: str) -> bytes:
        return f"{self._cuenta_id}:{referencia}".encode()

    def _leer_archivo(self) -> dict:
        if not self.ruta.is_file():
            return {}
        try:
            datos = json.loads(self.ruta.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raise ErrorLlave(
                "El archivo de llaves cifradas de tu cuenta no se "
                "puede leer, así que ninguna llave guardada se ha "
                "usado. Vuelve a guardar cada llave en Ajustes, "
                "«Llaves de fuentes».",
                clase="cifrado",
            ) from None
        llaves = datos.get("llaves") if isinstance(datos, dict) else None
        if not isinstance(llaves, dict):
            raise ErrorLlave(
                "El archivo de llaves cifradas de tu cuenta no se "
                "puede leer, así que ninguna llave guardada se ha "
                "usado. Vuelve a guardar cada llave en Ajustes, "
                "«Llaves de fuentes».",
                clase="cifrado",
            )
        return llaves

    @contextlib.contextmanager
    def _cerrojo_archivo(self, accion: str) -> Iterator[None]:
        """Cerrojo entre instancias y procesos sobre el archivo.

        El cerrojo de hilo solo serializa esta instancia: dos
        instancias (o dos procesos) sobre la misma cuenta leían el
        mismo archivo y la segunda escritura pisaba la llave de la
        primera. El cerrojo de archivo (``flock`` en POSIX,
        ``msvcrt.locking`` en Windows) serializa el ciclo entero
        releer→escribir; quien espera más de diez segundos recibe
        un error llano, sin rutas ni valores.
        """
        ruta_cerrojo = self.ruta.with_name(self.ruta.name + ".lock")
        try:
            self.ruta.parent.mkdir(parents=True, exist_ok=True)
            descriptor = os.open(
                ruta_cerrojo, os.O_CREAT | os.O_RDWR, 0o600)
        except OSError:
            raise ErrorLlave(
                f"No se ha podido {accion} la llave en el almacén "
                "cifrado de tu cuenta ahora mismo. Vuelve a "
                "intentarlo; si sigue pasando, pide a quien "
                "administra el servidor que lo revise. No se ha "
                "guardado nada en claro en ningún sitio.",
                clase="cifrado",
            ) from None
        try:
            limite = time.monotonic() + 10
            while True:
                try:
                    if os.name == "nt":
                        import msvcrt

                        if os.fstat(descriptor).st_size == 0:
                            os.write(descriptor, b"\0")
                        os.lseek(descriptor, 0, os.SEEK_SET)
                        msvcrt.locking(
                            descriptor, msvcrt.LK_NBLCK, 1)
                    else:
                        import fcntl

                        fcntl.flock(
                            descriptor,
                            fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except OSError:
                    if time.monotonic() >= limite:
                        raise ErrorLlave(
                            "El almacén de llaves cifradas de tu "
                            "cuenta está ocupado por otra operación "
                            f"y no se ha podido {accion} la llave. "
                            "Espera un momento y vuelve a "
                            "intentarlo; no se ha guardado nada en "
                            "claro en ningún sitio.",
                            clase="bloqueado",
                        ) from None
                    time.sleep(0.02)
            try:
                yield
            finally:
                with contextlib.suppress(OSError):
                    if os.name == "nt":
                        import msvcrt

                        os.lseek(descriptor, 0, os.SEEK_SET)
                        msvcrt.locking(
                            descriptor, msvcrt.LK_UNLCK, 1)
                    else:
                        import fcntl

                        fcntl.flock(descriptor, fcntl.LOCK_UN)
        finally:
            os.close(descriptor)

    def _escribir_archivo(self, llaves: dict) -> None:
        """Escritura atómica con temporal único, error llano.

        El temporal lleva el mismo prefijo que el archivo de
        llaves para que copias y reservas lo excluyan igual, y un
        sufijo único para que dos escrituras nunca compartan
        temporal. Un fallo de disco sale en llano, sin la ruta.
        """
        contenido = json.dumps(
            {
                "formato": "etlmaster-llaves-cifradas",
                "version": 1,
                "llaves": llaves,
            },
            ensure_ascii=False,
            indent=2,
        )
        temporal = self.ruta.with_name(
            f"{self.ruta.name}.{os.getpid()}."
            f"{secrets.token_hex(6)}.tmp")
        try:
            descriptor = os.open(
                temporal, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            try:
                os.write(descriptor, contenido.encode("utf-8"))
            finally:
                os.close(descriptor)
            os.replace(temporal, self.ruta)
            if os.name != "nt":
                with contextlib.suppress(OSError):
                    self.ruta.chmod(0o600)
        except OSError:
            with contextlib.suppress(OSError):
                temporal.unlink(missing_ok=True)
            raise ErrorLlave(
                "No se ha podido escribir el almacén de llaves "
                "cifradas de tu cuenta, así que la llave no se ha "
                "guardado en claro en ningún sitio. Vuelve a "
                "intentarlo; si sigue pasando, pide a quien "
                "administra el servidor que revise el espacio y "
                "los permisos de tu cuenta.",
                clase="cifrado",
            ) from None

    def guardar(self, referencia: str, valor: str) -> None:
        # La maestra y la librería se comprueban antes de importar
        # el cifrado: sin ellas el error es llano, nunca crudo.
        clave = self._clave_cuenta()
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        nonce = os.urandom(12)
        cifrado = AESGCM(clave).encrypt(
            nonce, valor.encode("utf-8"), self._aad(referencia)
        )
        with self._cerrojo, self._cerrojo_archivo("guardar"):
            # Relectura dentro del cerrojo: lo que otra instancia
            # o proceso haya guardado mientras tanto se conserva.
            llaves = self._leer_archivo()
            llaves[referencia] = {
                "guardada_en": datetime.now(UTC).isoformat(),
                "nonce": base64.b64encode(nonce).decode("ascii"),
                "cifrado": base64.b64encode(cifrado).decode("ascii"),
            }
            self._escribir_archivo(llaves)

    def leer(self, referencia: str) -> str | None:
        with self._cerrojo, self._cerrojo_archivo("leer"):
            entrada = self._leer_archivo().get(referencia)
        if not isinstance(entrada, dict):
            return None
        clave = self._clave_cuenta()
        from cryptography.exceptions import InvalidTag
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        try:
            nonce = base64.b64decode(str(entrada.get("nonce") or ""))
            cifrado = base64.b64decode(str(entrada.get("cifrado") or ""))
            valor = AESGCM(clave).decrypt(
                nonce, cifrado, self._aad(referencia)
            )
        except (ValueError, InvalidTag):
            raise ErrorLlave(
                "La llave guardada no se puede abrir con la clave "
                "maestra actual del servidor (puede haber cambiado "
                "desde que se guardó), así que no se ha usado. "
                "Vuelve a guardar la llave en Ajustes, «Llaves de "
                "fuentes».",
                clase="cifrado",
            ) from None
        return valor.decode("utf-8")

    def borrar(self, referencia: str) -> None:
        # Borrar no necesita la maestra: retirar el cifrado de una
        # fuente que desaparece debe poder hacerse aunque la
        # maestra falte o haya cambiado.
        with self._cerrojo, self._cerrojo_archivo("borrar"):
            llaves = self._leer_archivo()
            if referencia in llaves:
                del llaves[referencia]
                self._escribir_archivo(llaves)

    def tiene(self, referencia: str) -> bool:
        """Si la llave consta Y se puede abrir con la maestra actual.

        Comprobar solo que la entrada existe prometía «guardada,
        la trae sola» con la maestra ausente o cambiada. Se
        descifra sin devolver ni enseñar el valor; si no abre,
        ``ErrorLlave`` lo declara en llano.
        """
        return self.leer(referencia) is not None

    def descripcion(self) -> str:
        if len(self._maestra.strip()) < MINIMO_CLAVE_MAESTRA:
            return (
                "En el servidor todavía no está configurada la "
                "clave maestra para guardar llaves cifradas "
                "(ETLMASTER_LLAVE_MAESTRA), así que de momento no "
                "se pueden guardar llaves: cada fuente seguirá "
                "pidiendo su llave con una persona delante y la "
                "pasada automática avisará sin pisar cifras."
            )
        return (
            "En el servidor, cada llave guardada vive cifrada en "
            "tu cuenta, fuera de la base de proyectos: no viaja en "
            "exportaciones ni en la copia de tu cuenta, y ninguna "
            "otra cuenta ni administración puede leerla en claro."
        )
