"""Modo servidor multi-cliente de ETLMaster (0.11.6), opt-in.

Sin ``ETLMASTER_MODO_SERVIDOR=1`` este módulo no se usa: el modo local
de un solo usuario, sin cuentas, sigue intacto. Con el modo servidor,
cada cuenta tiene su propia base SQLite y su propia carpeta de datos
(proyectos, token de Google, paquetes de R y programaciones no se
comparten entre cuentas), y el servicio de aplicación de cada cuenta
se cachea con su propio programador.

Seguridad con solo la biblioteca estándar: contraseñas con scrypt
salado, sesiones con token aleatorio guardado solo como huella
SHA-256, expiración absoluta, límite de intentos de acceso y mensajes
que no dicen si una cuenta existe. No es todavía un servicio público
de producción: faltan TLS con dominio propio, correo de recuperación,
correo de recuperación y, si el volumen lo pide, Postgres
multi-tenant en vez de un SQLite por cuenta.
"""

import base64
import contextlib
import hashlib
import hmac
import io
import json
import os
import re
import secrets
import shutil
import sqlite3
import stat
import threading
import time
import unicodedata
import uuid
import zipfile
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from etlmaster import __version__
from etlmaster.formatos import ClaveJsonDuplicadaError, cargar_json_sin_duplicadas

# scrypt: coste pensado para un servidor modesto (~50-100 ms por
# comprobación) sin dejar la contraseña barata de adivinar fuera de
# línea. Los parámetros viajan en la propia huella para poder subirlos.
_SCRYPT_N = 2**14
_SCRYPT_R = 8
_SCRYPT_P = 1
_PATRON_CORREO = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,255}\.[^@\s]{2,}$")
MENSAJE_ACCESO = "Correo o contraseña incorrectos. Revisa los datos e inténtalo de nuevo."
# Lo que nunca viaja en la copia de una cuenta: el token de Google es
# una credencial (se vuelve a conectar), el R portable y los paquetes
# se reinstalan, y los temporales son de una ejecución concreta.
_EXCLUIDOS_COPIA = ("google_token.json", "r", "r-paquetes", "tmp-r", "parquet")
# Carpetas de primer nivel que restaurar conserva tal cual están en la
# cuenta (no viajan en la copia, pero tampoco se borran al restaurar).
_PRESERVADOS_RESTAURAR = ("r", "r-paquetes", "tmp-r", "parquet")
_EXTENSIONES_INSTALADOR = (".exe", ".msi", ".dmg", ".pkg", ".deb", ".rpm", ".appimage")


def _es_instalador(nombre: str) -> bool:
    """True si un nombre de archivo parece un instalador descargado."""
    bajo = nombre.lower()
    return bajo.endswith(_EXTENSIONES_INSTALADOR) or (
        bajo.startswith(("instalador", "installer", "setup")) and "." in bajo
    )


def _excluido_de_copia(relativa: Path) -> bool:
    """True si una ruta de ``datos/`` no debe viajar ni restaurarse.

    El token de Google y los instaladores se excluyen a cualquier
    nivel (un token anidado en una subcarpeta sigue siendo una
    credencial); las carpetas reservadas de R/Parquet/temporales se
    excluyen en el primer nivel, que es donde la app las crea. Sin
    distinguir mayúsculas: en Windows y macOS «R», «Parquet» o
    «TMP-R» son la misma carpeta que la reservada, y al restaurar
    chocaban con la preservada (se anidaba dentro o la tapaba).
    """
    partes = relativa.parts
    if not partes:
        return True
    if partes[0].casefold() in {nombre.casefold() for nombre in _EXCLUIDOS_COPIA}:
        return True
    if any(parte.casefold() == "google_token.json" for parte in partes):
        return True
    return _es_instalador(partes[-1])


# Nombres que Windows reserva en cualquier carpeta (con o sin
# extensión): restaurar «datos/CON.txt» allí falla o apunta al
# dispositivo, no a un archivo.
_RESERVADOS_WINDOWS = frozenset(
    {"con", "prn", "aux", "nul", "conin$", "conout$"}
    | {f"com{numero}" for numero in range(1, 10)}
    | {f"lpt{numero}" for numero in range(1, 10)}
)


def _componente_no_restaurable(parte: str) -> bool:
    """True si un componente de ruta no se puede restaurar tal cual.

    Reservado de Windows (CON, NUL, COM1…), caracteres que Windows
    no admite en nombres (<>:"|?* y controles) o punto/espacio al
    final, que Windows recorta en silencio y haría chocar dos
    archivos distintos en uno.
    """
    if parte != parte.rstrip(". "):
        return True
    if any(caracter in '<>:"|?*' or ord(caracter) < 0x20 for caracter in parte):
        return True
    return parte.split(".", 1)[0].casefold() in _RESERVADOS_WINDOWS


def _version_tupla(texto: object) -> tuple[int, ...] | None:
    """Versión «x.y.z» como tupla comparable, o None si no lo es."""
    if not isinstance(texto, str) or not re.fullmatch(r"\d+(?:\.\d+){1,3}", texto.strip()):
        return None
    return tuple(int(parte) for parte in texto.strip().split("."))


class ErrorServidor(ValueError):
    """Error en llano del modo servidor con su código HTTP."""

    def __init__(self, mensaje: str, codigo: int = 400) -> None:
        super().__init__(mensaje)
        self.codigo = codigo


ROLES = ("usuario", "admin")


@dataclass(frozen=True)
class Cuenta:
    """Cuenta local del modo servidor (sin la contraseña)."""

    id: str
    correo: str
    rol: str = "usuario"
    activa: bool = True
    cuota_mb: int = 0

    @property
    def es_admin(self) -> bool:
        return self.rol == "admin"


def _huella_contrasena(contrasena: str) -> str:
    """Huella scrypt salada de una contraseña, con sus parámetros."""
    sal = secrets.token_bytes(16)
    derivada = hashlib.scrypt(
        contrasena.encode("utf-8"),
        salt=sal,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=32,
    )
    return "scrypt${}${}${}${}${}".format(
        _SCRYPT_N,
        _SCRYPT_R,
        _SCRYPT_P,
        base64.b64encode(sal).decode("ascii"),
        base64.b64encode(derivada).decode("ascii"),
    )


def _contrasena_valida(contrasena: str, huella: str) -> bool:
    """Comprueba una contraseña contra su huella scrypt en tiempo fijo."""
    try:
        algoritmo, n, r, p, sal_b64, esperada_b64 = huella.split("$")
        if algoritmo != "scrypt":
            return False
        n_i, r_i, p_i = int(n), int(r), int(p)
        # Parámetros acotados: una huella manipulada no debe poder
        # pedir una derivación desbocada.
        if not (2**10 <= n_i <= 2**20 and 1 <= r_i <= 32 and 1 <= p_i <= 16):
            return False
        sal = base64.b64decode(sal_b64, validate=True)
        esperada = base64.b64decode(esperada_b64, validate=True)
        derivada = hashlib.scrypt(
            contrasena.encode("utf-8"), salt=sal, n=n_i, r=r_i, p=p_i, dklen=len(esperada)
        )
    except (ValueError, MemoryError):
        return False
    return hmac.compare_digest(derivada, esperada)


# Huella de relleno: comprobar una cuenta que no existe cuesta lo
# mismo que una que sí, para no filtrar existencia por el tiempo.
_HUELLA_RELLENO = _huella_contrasena(secrets.token_urlsafe(24))


def token_csrf(token_sesion: str) -> str:
    """Token CSRF derivado de la sesión (la cookie es HttpOnly).

    La interfaz lo recibe en ``/api/servidor/estado`` y lo devuelve en
    la cabecera ``X-CSRF-Token`` de cada mutación; otra página no puede
    leerlo ni adivinarlo sin conocer el token de sesión.
    """
    return hashlib.sha256(f"etlmaster-csrf:{token_sesion}".encode()).hexdigest()


class GestorServidor:
    """Cuentas, sesiones y servicio aislado por cuenta.

    Args:
        raiz: carpeta raíz del modo servidor; dentro viven
            ``cuentas.db`` (cuentas y sesiones) y ``cuentas/<id>/``
            con la base y los datos de cada cuenta.
        registro_abierto: si se pueden crear cuentas nuevas.
        sesion_horas: duración máxima de una sesión.
        iniciar_programadores: arrancar el programador de cada cuenta
            al crear su servicio (en copia/restauración por CLI, no).
        max_intentos: fallos de acceso por ventana antes del 429.
        ventana_intentos_segundos: ventana del límite de intentos.
        max_sesiones_por_cuenta: sesiones vivas a la vez por cuenta;
            al entrar de nuevo se cierran las más antiguas.
    """

    def __init__(
        self,
        raiz: str | Path,
        *,
        registro_abierto: bool = True,
        sesion_horas: int = 24,
        iniciar_programadores: bool = True,
        max_intentos: int = 10,
        ventana_intentos_segundos: int = 15 * 60,
        max_servicios_cache: int = 64,
        max_sesiones_por_cuenta: int = 10,
    ) -> None:
        self.raiz = Path(raiz).expanduser()
        self.registro_abierto = registro_abierto
        self.sesion_horas = sesion_horas
        self.iniciar_programadores = iniciar_programadores
        self.max_intentos = max_intentos
        self.ventana_intentos_segundos = ventana_intentos_segundos
        # Cota de la caché de servicios: sin ella, cada cuenta que
        # entra deja su servicio (base abierta e hilo programador)
        # para siempre y un servidor con muchas cuentas crece sin fin.
        self.max_servicios_cache = max(1, max_servicios_cache)
        # Cota de sesiones por cuenta: sin ella, cada acceso dejaba
        # una sesión viva hasta su expiración y entrar en bucle
        # hacía crecer la tabla (y los tokens válidos) sin fin.
        self.max_sesiones_por_cuenta = max(1, max_sesiones_por_cuenta)
        self._cerrojo = threading.RLock()
        self._servicios: dict[str, Any] = {}
        # Copia/restauración/borrado por cuenta: las copias pueden ir
        # en paralelo entre sí, pero restaurar o borrar es exclusivo.
        # Sin esto, una copia hecha mientras se restauraba podía
        # mezclar la base nueva con los datos viejos (o al revés), y
        # borrar a mitad dejaba una cuenta zombi recreada por la copia.
        self._cerrojo_cuentas = threading.Lock()
        self._copias_activas: dict[str, int] = {}
        self._cuentas_en_exclusiva: set[str] = set()
        self._cuentas_en_uso: dict[str, int] = {}
        self._cuentas_desactivando: set[str] = set()
        self.raiz.mkdir(parents=True, exist_ok=True)
        self._proteger(self.raiz)
        self._crear_esquema()

    # -- Infraestructura ---------------------------------------------------

    @staticmethod
    def _proteger(ruta: Path) -> None:
        """Permisos solo para el dueño donde el sistema los respeta."""
        if os.name != "nt":
            with _suprimir_oserror():
                ruta.chmod(0o700 if ruta.is_dir() else 0o600)

    def _conectar(self) -> sqlite3.Connection:
        conexion = sqlite3.connect(self.raiz / "cuentas.db", timeout=30)
        conexion.row_factory = sqlite3.Row
        conexion.execute("PRAGMA journal_mode=WAL")
        conexion.execute("PRAGMA foreign_keys=ON")
        return conexion

    def _crear_esquema(self) -> None:
        with self._cerrojo, self._conectar() as conexion:
            conexion.executescript(
                """
                CREATE TABLE IF NOT EXISTS cuentas (
                    id TEXT PRIMARY KEY,
                    correo TEXT NOT NULL UNIQUE,
                    huella TEXT NOT NULL,
                    creado_en TEXT NOT NULL,
                    activa INTEGER NOT NULL DEFAULT 1,
                    rol TEXT NOT NULL DEFAULT 'usuario',
                    cuota_mb INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS sesiones (
                    huella_token TEXT PRIMARY KEY,
                    cuenta_id TEXT NOT NULL REFERENCES cuentas(id),
                    creada_en TEXT NOT NULL,
                    expira_en TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS intentos (
                    clave TEXT NOT NULL,
                    instante REAL NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_intentos_clave
                    ON intentos(clave, instante);
                """
            )
            # Cuentas creadas antes de existir «activa» (0.11.10).
            columnas = {fila[1] for fila in conexion.execute("PRAGMA table_info(cuentas)")}
            if "activa" not in columnas:
                conexion.execute("ALTER TABLE cuentas ADD COLUMN activa INTEGER NOT NULL DEFAULT 1")
            rol_nuevo = "rol" not in columnas
            if rol_nuevo:
                conexion.execute(
                    "ALTER TABLE cuentas ADD COLUMN rol TEXT NOT NULL DEFAULT 'usuario'"
                )
            if "cuota_mb" not in columnas:
                conexion.execute(
                    "ALTER TABLE cuentas ADD COLUMN cuota_mb INTEGER NOT NULL DEFAULT 0"
                )
            # Instalaciones anteriores a los roles: la cuenta activa
            # más antigua pasa a administrar, o nadie podría entrar
            # al panel. En instalaciones nuevas lo es la primera que
            # se registra (ver registrar).
            # Solo en la migración que crea la columna: promover en
            # cada arranque convertía en admin al usuario más antiguo
            # si el único admin se desactivaba.
            if rol_nuevo:
                conexion.execute(
                    "UPDATE cuentas SET rol = 'admin' WHERE id = ("
                    "SELECT id FROM cuentas WHERE activa = 1 "
                    "ORDER BY creado_en LIMIT 1)"
                )
        self._proteger(self.raiz / "cuentas.db")

    def carpeta_cuenta(self, cuenta_id: str) -> Path:
        """Carpeta privada de una cuenta (id validado, sin rutas)."""
        if not re.fullmatch(r"[0-9a-f]{32}", cuenta_id or ""):
            raise ErrorServidor("Cuenta no válida.", 400)
        return self.raiz / "cuentas" / cuenta_id

    # -- Cuentas y sesiones --------------------------------------------------

    @staticmethod
    def _limpiar_correo(correo: str) -> str:
        # NFC: «niño@…» compuesto y descompuesto son el mismo correo;
        # sin normalizar eran dos cuentas y el acceso fallaba según
        # cómo tecleara el acento el teclado.
        return unicodedata.normalize("NFC", correo or "").strip().lower()

    @classmethod
    def _normalizar_correo(cls, correo: str) -> str:
        limpio = cls._limpiar_correo(correo)
        if len(limpio) > 320 or not _PATRON_CORREO.match(limpio):
            raise ErrorServidor("Escribe un correo válido, por ejemplo nombre@empresa.es.", 422)
        return limpio

    @staticmethod
    def _validar_contrasena(contrasena: str) -> None:
        if not isinstance(contrasena, str) or len(contrasena) < 10:
            raise ErrorServidor(
                "La contraseña necesita al menos 10 caracteres. "
                "Una frase corta que recuerdes vale más que símbolos raros.",
                422,
            )
        if len(contrasena) > 256:
            raise ErrorServidor("La contraseña es demasiado larga.", 422)
        if contrasena != contrasena.strip():
            # Diez espacios pasaban como contraseña, y un espacio al
            # principio o al final se teclea sin querer y luego no
            # hay manera de reproducirlo al entrar. Dentro sí valen
            # (frases). No se recorta en silencio: se dice.
            raise ErrorServidor(
                "La contraseña no puede empezar ni terminar con "
                "espacios: se teclean sin querer y luego no se puede "
                "entrar. Quítalos de los extremos; dentro sí valen.",
                422,
            )

    def registrar(self, correo: str, contrasena: str, ip: str = "") -> tuple[Cuenta, str]:
        """Crea una cuenta y su primera sesión.

        Raises:
            ErrorServidor: registro cerrado, correo no válido,
                contraseña corta o cuenta no creada (sin decir si el
                correo ya existía).
        """
        if not self.registro_abierto:
            raise ErrorServidor(
                "El registro de cuentas nuevas está cerrado. "
                "Pide a quien administra el servidor que te cree una.",
                403,
            )
        # El límite se reserva de forma atómica antes de validar: los
        # intentos fallidos (correo malo, contraseña corta, cuenta ya
        # existente) también cuentan, o el límite no limita nada, y
        # una ráfaga en paralelo no puede colarse entre comprobar y
        # contar.
        self._reservar_intentos([(f"registro:{ip}", 20, 3600)])
        correo = self._normalizar_correo(correo)
        self._validar_contrasena(contrasena)
        with self._cerrojo:
            try:
                with self._conectar() as conexion:
                    conexion.execute("BEGIN IMMEDIATE")
                    total = conexion.execute("SELECT COUNT(*) FROM cuentas").fetchone()[0]
                    rol = "admin" if total == 0 else "usuario"
                    cuenta = Cuenta(id=uuid.uuid4().hex, correo=correo, rol=rol)
                    conexion.execute(
                        "INSERT INTO cuentas (id, correo, huella, creado_en, rol) "
                        "VALUES (?, ?, ?, ?, ?)",
                        (
                            cuenta.id,
                            cuenta.correo,
                            _huella_contrasena(contrasena),
                            datetime.now(UTC).isoformat(),
                            rol,
                        ),
                    )
                    conexion.commit()
            except sqlite3.IntegrityError:
                raise ErrorServidor(
                    "No se ha podido crear la cuenta. Prueba a iniciar sesión o usa otro correo.",
                    409,
                ) from None
            carpeta = self.carpeta_cuenta(cuenta.id)
            (carpeta / "datos").mkdir(parents=True, exist_ok=True)
            self._proteger(carpeta)
            self._proteger(carpeta / "datos")
        # Crear el servicio ya deja la base de la cuenta migrada y su
        # programador en marcha, sin esperar al primer proyecto.
        self.servicio_de(cuenta)
        return cuenta, self._crear_sesion(cuenta.id)

    def iniciar_sesion(self, correo: str, contrasena: str, ip: str = "") -> tuple[Cuenta, str]:
        """Comprueba credenciales y crea sesión, sin filtrar existencia."""
        correo_limpio = self._limpiar_correo(correo)
        huella_correo = hashlib.sha256(correo_limpio.encode()).hexdigest()[:16]
        clave = f"acceso:{ip}:{huella_correo}"
        # También por cuenta a secas: adivinar desde muchas IP a la
        # vez no debe saltarse el límite (con margen más amplio).
        clave_cuenta = f"acceso-cuenta:{huella_correo}"
        # Reserva atómica ANTES de scrypt: contar después de comprobar
        # la contraseña dejaba pasar una ráfaga en paralelo entera
        # (24 intentos a la vez sin ningún 429). La reserva se borra
        # si el acceso sale bien; si falla, queda como intento fallido.
        # La clave lleva cuenta+IP y además cuenta a secas: tras un
        # proxy que comparte IP entre clientes, el límite por cuenta
        # sigue protegiendo cada cuenta sin bloquear a las demás por
        # la IP común (ver docs/modo-servidor.md).
        reservas = self._reservar_intentos(
            [
                (clave, self.max_intentos, self.ventana_intentos_segundos),
                (clave_cuenta, self.max_intentos * 3, self.ventana_intentos_segundos),
                # Y por IP a secas: probar contraseñas contra muchas
                # cuentas distintas desde la misma IP no debe salir
                # gratis por cambiar de cuenta en cada intento.
                (f"acceso-ip:{ip}", self.max_intentos * 3, self.ventana_intentos_segundos),
            ]
        )
        with self._conectar() as conexion:
            fila = conexion.execute(
                "SELECT id, correo, huella, activa, rol, cuota_mb FROM cuentas WHERE correo = ?",
                (correo_limpio,),
            ).fetchone()
        huella = fila["huella"] if fila else _HUELLA_RELLENO
        if (
            not isinstance(contrasena, str)
            or not _contrasena_valida(contrasena, huella)
            or fila is None
            or not fila["activa"]
        ):
            raise ErrorServidor(MENSAJE_ACCESO, 401)
        self._liberar_reservas(reservas)
        cuenta = Cuenta(
            id=fila["id"], correo=fila["correo"], rol=fila["rol"], cuota_mb=fila["cuota_mb"]
        )
        with self.cuenta_en_uso(cuenta):
            # Credenciales buenas pero la base de la cuenta no
            # arranca (dañada): la sesión se crea igual para que la
            # interfaz pueda enseñar el estado y restaurar una
            # copia. Sin esto ni entrar se podía.
            with contextlib.suppress(Exception):
                self.servicio_de(cuenta)
            return cuenta, self._crear_sesion(cuenta.id)

    def _crear_sesion(self, cuenta_id: str) -> str:
        token = secrets.token_urlsafe(32)
        ahora = datetime.now(UTC)
        with self._cerrojo, self._conectar() as conexion:
            # Transacción inmediata: la cota se aplica entera aunque
            # dos accesos a la vez vengan de procesos distintos.
            conexion.execute("BEGIN IMMEDIATE")
            conexion.execute("DELETE FROM sesiones WHERE expira_en <= ?", (ahora.isoformat(),))
            conexion.execute(
                "INSERT INTO sesiones (huella_token, cuenta_id, creada_en, expira_en) "
                "VALUES (?, ?, ?, ?)",
                (
                    hashlib.sha256(token.encode()).hexdigest(),
                    cuenta_id,
                    ahora.isoformat(),
                    (ahora + timedelta(hours=self.sesion_horas)).isoformat(),
                ),
            )
            # Cota por cuenta: se quedan las más recientes y se
            # cierran las antiguas (entrar en un equipo nuevo no
            # rechaza el acceso, cierra la sesión más vieja). El
            # rowid desempata sesiones creadas en el mismo instante.
            conexion.execute(
                "DELETE FROM sesiones WHERE cuenta_id = ? AND huella_token NOT IN ("
                "SELECT huella_token FROM sesiones WHERE cuenta_id = ? "
                "ORDER BY creada_en DESC, rowid DESC LIMIT ?)",
                (cuenta_id, cuenta_id, self.max_sesiones_por_cuenta),
            )
        return token

    def cuenta_activa_por_id(self, cuenta_id: str) -> bool:
        """Si esa cuenta (por id, no por correo) sigue activa en la BD.

        Lo consulta el programador de la cuenta antes de ejecutar:
        desactivarla desde la CLI (otro proceso) no puede parar el
        hilo del servidor, pero sí deja ``activa = 0`` aquí. Por id y
        no por correo: si la cuenta se borró y se recreó con el mismo
        correo, el servicio viejo no debe ejecutar para la nueva.
        """
        with self._conectar() as conexion:
            fila = conexion.execute(
                "SELECT activa FROM cuentas WHERE id = ?", (cuenta_id,)
            ).fetchone()
        return bool(fila and fila["activa"])

    def cuenta_de_sesion(self, token: str) -> Cuenta | None:
        """Cuenta de una sesión vigente, o None si no vale o expiró."""
        if not token or not isinstance(token, str):
            return None
        huella = hashlib.sha256(token.encode()).hexdigest()
        ahora = datetime.now(UTC).isoformat()
        with self._conectar() as conexion:
            fila = conexion.execute(
                "SELECT c.id, c.correo, c.rol, c.activa, c.cuota_mb "
                "FROM sesiones s JOIN cuentas c ON c.id = s.cuenta_id "
                "WHERE s.huella_token = ? AND s.expira_en > ? AND c.activa = 1",
                (huella, ahora),
            ).fetchone()
            if fila is None:
                conexion.execute("DELETE FROM sesiones WHERE huella_token = ?", (huella,))
                return None
        return Cuenta(
            id=fila["id"],
            correo=fila["correo"],
            rol=fila["rol"],
            activa=bool(fila["activa"]),
            cuota_mb=fila["cuota_mb"],
        )

    def cerrar_sesion(self, token: str) -> None:
        """Invalida la sesión en el servidor, no solo la cookie."""
        if not token or not isinstance(token, str):
            return
        with self._cerrojo, self._conectar() as conexion:
            conexion.execute(
                "DELETE FROM sesiones WHERE huella_token = ?",
                (hashlib.sha256(token.encode()).hexdigest(),),
            )

    def cuenta_por_correo(self, correo: str) -> Cuenta | None:
        """Cuenta por correo para la CLI de administración local."""
        with self._conectar() as conexion:
            fila = conexion.execute(
                "SELECT id, correo, rol, activa, cuota_mb FROM cuentas WHERE correo = ?",
                (self._limpiar_correo(correo),),
            ).fetchone()
        return (
            Cuenta(
                id=fila["id"],
                correo=fila["correo"],
                rol=fila["rol"],
                activa=bool(fila["activa"]),
                cuota_mb=fila["cuota_mb"],
            )
            if fila
            else None
        )

    def todas_las_cuentas(self) -> list[Cuenta]:
        """Cuentas activas, para arrancar sus programadores."""
        with self._conectar() as conexion:
            filas = conexion.execute(
                "SELECT id, correo, rol, activa, cuota_mb FROM cuentas "
                "WHERE activa = 1 ORDER BY creado_en"
            ).fetchall()
        return [
            Cuenta(
                id=fila["id"],
                correo=fila["correo"],
                rol=fila["rol"],
                activa=bool(fila["activa"]),
                cuota_mb=fila["cuota_mb"],
            )
            for fila in filas
        ]

    def cambiar_contrasena(
        self, cuenta: Cuenta, actual: str, nueva: str, token_sesion: str = ""
    ) -> None:
        """Cambia la contraseña de la propia cuenta y cierra el resto.

        Exige la contraseña actual (una sesión robada sin la
        contraseña no puede cambiarla), valida la nueva como en el
        registro, limita los intentos y deja viva solo la sesión que
        hace el cambio; las demás se cierran en el servidor.
        """
        self._validar_contrasena(nueva)
        reservas = self._reservar_intentos(
            [(f"cambio-contrasena:{cuenta.id}", self.max_intentos, self.ventana_intentos_segundos)]
        )
        with self._conectar() as conexion:
            fila = conexion.execute(
                "SELECT huella, activa FROM cuentas WHERE id = ?", (cuenta.id,)
            ).fetchone()
        if (
            fila is None
            or not fila["activa"]
            or not isinstance(actual, str)
            or not _contrasena_valida(actual, fila["huella"])
        ):
            raise ErrorServidor(
                "La contraseña actual no es correcta y no se ha cambiado nada.", 401
            )
        huella_sesion = hashlib.sha256(token_sesion.encode()).hexdigest() if token_sesion else ""
        with self._cerrojo, self._conectar() as conexion:
            conexion.execute("BEGIN IMMEDIATE")
            # Atómico: solo se cambia si la huella sigue siendo la
            # comprobada. Dos cambios a la vez con la misma actual (o
            # un reseteo en medio) ya no se pisan: gana el primero y
            # el segundo se entera de que su actual ya no vale. El
            # cierre de las demás sesiones va en la misma transacción.
            cursor = conexion.execute(
                "UPDATE cuentas SET huella = ? WHERE id = ? AND huella = ? AND activa = 1",
                (_huella_contrasena(nueva), cuenta.id, fila["huella"]),
            )
            if cursor.rowcount != 1:
                conexion.rollback()
                raise ErrorServidor(
                    "La contraseña actual no es correcta y no se ha cambiado nada.", 401
                )
            conexion.execute(
                "DELETE FROM sesiones WHERE cuenta_id = ? AND huella_token != ?",
                (cuenta.id, huella_sesion),
            )
            conexion.commit()
        self._liberar_reservas(reservas)

    def _exigir_sin_ejecucion(self, cuenta_id: str) -> None:
        """Desactivar a mitad de ejecución deja el trabajo huérfano."""
        servicio = self._servicios.get(cuenta_id)
        if servicio is not None and (
            getattr(servicio, "_ejecuciones_en_curso", None)
            or getattr(servicio, "_programador_revisando", False)
        ):
            raise ErrorServidor(
                "Se está ejecutando una transformación en esa cuenta: "
                "espera a que termine para desactivarla. No se ha tocado nada.",
                409,
            )

    def _suspender_para_desactivar(self, cuenta_id: str):
        """Suspende el programador atómicamente o rechaza con 409.

        Sin esto había hueco: se comprobaba «sin ejecución», el
        programador arrancaba una y la desactivación seguía.
        """
        servicio = self._servicios.get(cuenta_id)
        if servicio is None:
            return None
        cerrojo = getattr(servicio, "_cerrojo_estado_programador", None)
        if cerrojo is None:
            self._exigir_sin_ejecucion(cuenta_id)
            servicio.suspendido = True
            return servicio
        with cerrojo:
            if getattr(servicio, "_ejecuciones_en_curso", None):
                raise ErrorServidor(
                    "Se está ejecutando una transformación en esa cuenta: "
                    "espera a que termine para desactivarla. No se ha tocado nada.",
                    409,
                )
            # Revisando sin ejecución no es ejecutar: se suspende y
            # se espera a que la revisión acabe (comprueba
            # «suspendido» entre programaciones y no arranca nada
            # nuevo). Antes esto era un 409 que dependía de si el
            # hilo del programador pasaba justo en ese instante.
            servicio.suspendido = True
            revisando = getattr(servicio, "_programador_revisando", False)
        if revisando:
            evento = getattr(servicio, "_revision_terminada", None)
            if evento is not None:
                evento.wait(timeout=30)
            if getattr(servicio, "_ejecuciones_en_curso", None) or getattr(
                servicio, "_programador_revisando", False
            ):
                # Arrancó una ejecución de verdad (o la revisión no
                # termina): manda el 409 de siempre, sin suspender.
                with cerrojo:
                    servicio.suspendido = False
                raise ErrorServidor(
                    "Se está ejecutando una transformación en esa cuenta: "
                    "espera a que termine para desactivarla. No se ha tocado nada.",
                    409,
                )
        return servicio

    @staticmethod
    def _desuspender(servicio) -> None:
        if servicio is not None:
            cerrojo = getattr(servicio, "_cerrojo_estado_programador", None)
            if cerrojo is None:
                servicio.suspendido = False
            else:
                with cerrojo:
                    servicio.suspendido = False

    def _reservar_desactivacion(self, cuenta_id: str) -> None:
        """Reserva desactivar o 409 si la cuenta está en uso/copia.

        La misma reserva para la CLI y para la acción combinada del
        panel: desactivar a mitad dejaba la operación trabajando
        sobre una cuenta ya desactivada (y la copia resucitaba su
        programador).
        """
        with self._cerrojo_cuentas:
            if (
                self._cuentas_en_uso.get(cuenta_id)
                or self._copias_activas.get(cuenta_id)
                or cuenta_id in self._cuentas_en_exclusiva
                or cuenta_id in self._cuentas_desactivando
            ):
                raise ErrorServidor(
                    "Esa cuenta está en uso o se está haciendo una copia "
                    "de ella: espera a que termine para desactivarla. "
                    "No se ha tocado nada.",
                    409,
                )
            self._cuentas_desactivando.add(cuenta_id)

    def _liberar_desactivacion(self, cuenta_id: str) -> None:
        with self._cerrojo_cuentas:
            self._cuentas_desactivando.discard(cuenta_id)

    def fijar_cuenta_activa(self, cuenta: Cuenta, activa: bool) -> None:
        """Desactiva o reactiva una cuenta (administración por CLI).

        Desactivar cierra sus sesiones, para su programador y deja
        sus datos intactos; reactivar la devuelve tal cual. Lo usa
        la CLI local y el panel de administración (rol admin).
        """
        if not activa:
            self._reservar_desactivacion(cuenta.id)
        servicio_suspendido = None
        try:
            servicio_suspendido = self._suspender_para_desactivar(cuenta.id) if not activa else None
            self._fijar_cuenta_activa_reservada(cuenta, activa)
        except Exception:
            self._desuspender(servicio_suspendido)
            raise
        finally:
            if not activa:
                self._liberar_desactivacion(cuenta.id)

    def _fijar_cuenta_activa_reservada(self, cuenta: Cuenta, activa: bool) -> None:
        with self._cerrojo, self._conectar() as conexion:
            if not activa:
                fila = conexion.execute(
                    "SELECT rol, activa FROM cuentas WHERE id = ?", (cuenta.id,)
                ).fetchone()
                if (
                    fila
                    and fila["rol"] == "admin"
                    and fila["activa"]
                    and self._admins_activos(conexion) <= 1
                ):
                    raise ErrorServidor(
                        "Es la única cuenta administradora activa y no "
                        "se puede desactivar. Nombra otra antes.",
                        409,
                    )
            conexion.execute(
                "UPDATE cuentas SET activa = ? WHERE id = ?",
                (1 if activa else 0, cuenta.id),
            )
            if not activa:
                conexion.execute("DELETE FROM sesiones WHERE cuenta_id = ?", (cuenta.id,))
        if not activa:
            self._descartar_servicio(cuenta.id)

    # -- Administración (roles) ----------------------------------------------

    def _exigir_admin(self, actor: Cuenta) -> None:
        """Solo una cuenta admin activa administra; el resto, 403 llano."""
        actual = self.cuenta_por_correo(actor.correo) if actor else None
        if actual is None or not actual.es_admin or not actual.activa:
            raise ErrorServidor("Esta parte es solo para quien administra el servidor.", 403)

    def _reverificar_admin_en(self, conexion, actor: Cuenta) -> None:
        """Reverifica al actor dentro de la transacción que aplica.

        TOCTOU: otro admin puede degradar/desactivar al actor entre
        la comprobación inicial y aplicar el cambio; sin reverificar
        dentro del cerrojo, un ex-admin seguía administrando.
        """
        fila = conexion.execute(
            "SELECT rol, activa FROM cuentas WHERE id = ?", (actor.id,)
        ).fetchone()
        if fila is None or fila["rol"] != "admin" or not fila["activa"]:
            raise ErrorServidor("Esta parte es solo para quien administra el servidor.", 403)

    def _uso_bytes(self, cuenta_id: str) -> int:
        carpeta = self.carpeta_cuenta(cuenta_id)
        total = 0
        if carpeta.is_dir() and not carpeta.is_symlink():
            for ruta in carpeta.rglob("*"):
                if ruta.is_file() and not ruta.is_symlink():
                    with contextlib.suppress(OSError):
                        total += ruta.stat().st_size
        return total

    def listar_cuentas_admin(self, actor: Cuenta) -> list[dict]:
        """Cuentas con rol, estado, cuota y uso, solo para admin."""
        self._exigir_admin(actor)
        return self._listar_cuentas(actor.correo)

    def listar_cuentas_local(self) -> list[dict]:
        """Cuentas para la CLI local (rescate: también sin admin activo)."""
        return self._listar_cuentas("")

    def _listar_cuentas(self, correo_actor: str) -> list[dict]:
        with self._conectar() as conexion:
            filas = conexion.execute(
                "SELECT id, correo, rol, activa, cuota_mb, creado_en "
                "FROM cuentas ORDER BY creado_en"
            ).fetchall()
        return [
            {
                "correo": fila["correo"],
                "rol": fila["rol"],
                "activa": bool(fila["activa"]),
                "cuota_mb": fila["cuota_mb"],
                "creado_en": fila["creado_en"],
                "uso_mb": round(self._uso_bytes(fila["id"]) / (1024 * 1024), 2),
                "es_tu_cuenta": fila["correo"] == correo_actor,
            }
            for fila in filas
        ]

    def crear_cuenta_admin(
        self, actor: Cuenta, correo: str, contrasena: str, rol: str = "usuario"
    ) -> Cuenta:
        """Crea una cuenta desde el panel, aunque el registro esté cerrado."""
        self._exigir_admin(actor)
        if rol not in ROLES:
            raise ErrorServidor("El rol debe ser «usuario» o «admin».", 422)
        correo = self._normalizar_correo(correo)
        self._validar_contrasena(contrasena)
        cuenta = Cuenta(id=uuid.uuid4().hex, correo=correo, rol=rol)
        with self._cerrojo:
            try:
                with self._conectar() as conexion:
                    self._reverificar_admin_en(conexion, actor)
                    conexion.execute(
                        "INSERT INTO cuentas (id, correo, huella, creado_en, rol) "
                        "VALUES (?, ?, ?, ?, ?)",
                        (
                            cuenta.id,
                            correo,
                            _huella_contrasena(contrasena),
                            datetime.now(UTC).isoformat(),
                            rol,
                        ),
                    )
            except sqlite3.IntegrityError:
                raise ErrorServidor(
                    "Ya hay una cuenta con ese correo en este servidor.", 409
                ) from None
            carpeta = self.carpeta_cuenta(cuenta.id)
            (carpeta / "datos").mkdir(parents=True, exist_ok=True)
            self._proteger(carpeta)
            self._proteger(carpeta / "datos")
        self.servicio_de(cuenta)
        return cuenta

    def _admins_activos(self, conexion) -> int:
        return conexion.execute(
            "SELECT COUNT(*) FROM cuentas WHERE rol = 'admin' AND activa = 1"
        ).fetchone()[0]

    def fijar_rol_admin(self, actor: Cuenta, correo: str, rol: str) -> None:
        """Cambia el rol protegiendo al último admin activo."""
        self._exigir_admin(actor)
        if rol not in ROLES:
            raise ErrorServidor("El rol debe ser «usuario» o «admin».", 422)
        objetivo = self.cuenta_por_correo(correo)
        if objetivo is None:
            raise ErrorServidor("No hay ninguna cuenta con ese correo.", 404)
        with self._cerrojo, self._conectar() as conexion:
            self._reverificar_admin_en(conexion, actor)
            fila = conexion.execute(
                "SELECT rol, activa FROM cuentas WHERE id = ?", (objetivo.id,)
            ).fetchone()
            if fila is None:
                raise ErrorServidor("No hay ninguna cuenta con ese correo.", 404)
            if (
                fila["rol"] == "admin"
                and fila["activa"]
                and rol != "admin"
                and self._admins_activos(conexion) <= 1
            ):
                raise ErrorServidor(
                    "Es la única cuenta administradora activa: nombra otra "
                    "antes de quitarle el rol.",
                    409,
                )
            conexion.execute("UPDATE cuentas SET rol = ? WHERE id = ?", (rol, objetivo.id))

    def fijar_activa_admin(self, actor: Cuenta, correo: str, activa: bool) -> None:
        """Desactiva/reactiva desde el panel, sin dejar el servidor sin admin."""
        self._exigir_admin(actor)
        objetivo = self.cuenta_por_correo(correo)
        if objetivo is None:
            raise ErrorServidor("No hay ninguna cuenta con ese correo.", 404)
        if not activa and objetivo.correo == actor.correo:
            raise ErrorServidor("No puedes desactivar tu propia cuenta.", 409)
        with self._cerrojo, self._conectar() as conexion:
            self._reverificar_admin_en(conexion, actor)
            fila = conexion.execute(
                "SELECT rol, activa FROM cuentas WHERE id = ?", (objetivo.id,)
            ).fetchone()
            if fila is None:
                raise ErrorServidor("No hay ninguna cuenta con ese correo.", 404)
            if (
                not activa
                and fila["rol"] == "admin"
                and fila["activa"]
                and self._admins_activos(conexion) <= 1
            ):
                raise ErrorServidor(
                    "Es la única cuenta administradora activa y no se puede desactivar.", 409
                )
        self.fijar_cuenta_activa(objetivo, activa)

    def fijar_cuota_admin(self, actor: Cuenta, correo: str, cuota_mb: int) -> None:
        """Cuota de espacio en MB (0 = sin límite) para subidas/restaurar."""
        self._exigir_admin(actor)
        if (
            not isinstance(cuota_mb, int)
            or isinstance(cuota_mb, bool)
            or not 0 <= cuota_mb <= 1_000_000
        ):
            raise ErrorServidor("La cuota debe ser un número de MB entre 0 y 1000000.", 422)
        objetivo = self.cuenta_por_correo(correo)
        if objetivo is None:
            raise ErrorServidor("No hay ninguna cuenta con ese correo.", 404)
        with self._cerrojo, self._conectar() as conexion:
            self._reverificar_admin_en(conexion, actor)
            conexion.execute(
                "UPDATE cuentas SET cuota_mb = ? WHERE id = ?", (cuota_mb, objetivo.id)
            )

    def borrar_cuenta_admin(self, actor: Cuenta, correo: str) -> None:
        """Borra una cuenta y su carpeta; nunca la propia ni el último admin."""
        self._exigir_admin(actor)
        objetivo = self.cuenta_por_correo(correo)
        if objetivo is None:
            raise ErrorServidor("No hay ninguna cuenta con ese correo.", 404)
        if objetivo.correo == actor.correo:
            raise ErrorServidor("No puedes borrar tu propia cuenta.", 409)
        # Exclusiva frente a copia/restauración de esa cuenta: borrar
        # a mitad de una copia dejaba la carpeta recreada zombi.
        with self._cuenta_en_exclusiva(objetivo, "borrar"):
            objetivo = self.cuenta_por_correo(correo)
            if objetivo is None:
                raise ErrorServidor("No hay ninguna cuenta con ese correo.", 404)
            with self._cerrojo:
                with self._conectar() as conexion:
                    self._reverificar_admin_en(conexion, actor)
                    if (
                        objetivo.es_admin
                        and objetivo.activa
                        and self._admins_activos(conexion) <= 1
                    ):
                        raise ErrorServidor(
                            "Es la única cuenta administradora activa y no se puede borrar.",
                            409,
                        )
                    conexion.execute("DELETE FROM sesiones WHERE cuenta_id = ?", (objetivo.id,))
                    conexion.execute("DELETE FROM cuentas WHERE id = ?", (objetivo.id,))
                self._descartar_servicio(objetivo.id)
                carpeta = self.carpeta_cuenta(objetivo.id)
                if carpeta.is_dir() and not carpeta.is_symlink():
                    shutil.rmtree(carpeta)

    def accion_admin(
        self,
        actor: Cuenta,
        correo: str,
        rol: str = "",
        activa: bool | None = None,
        cuota_mb: int | None = None,
    ) -> dict:
        """Acción combinada del panel, validada entera antes de tocar nada.

        Rol, activa y cuota se comprueban todos primero y se aplican
        en una sola transacción: si una parte no vale (p. ej.
        desactivarse a uno mismo), ninguna se aplica a medias.
        «borrar» es excluyente: combinado con otra cosa se rechaza.
        """
        self._exigir_admin(actor)
        if not rol and activa is None and cuota_mb is None:
            raise ErrorServidor("Elige qué quieres cambiar de esa cuenta.", 422)
        if rol == "borrar":
            if activa is not None or cuota_mb is not None:
                raise ErrorServidor(
                    "Borrar una cuenta no se combina con cambiar su rol, "
                    "estado o cuota: hazlo en dos pasos o deja solo borrar.",
                    422,
                )
            self.borrar_cuenta_admin(actor, correo)
            return {"borrada": True, "correo": correo}
        if rol and rol not in ROLES:
            raise ErrorServidor("El rol debe ser «usuario» o «admin».", 422)
        if cuota_mb is not None and (
            not isinstance(cuota_mb, int)
            or isinstance(cuota_mb, bool)
            or not 0 <= cuota_mb <= 1_000_000
        ):
            raise ErrorServidor("La cuota debe ser un número de MB entre 0 y 1000000.", 422)
        objetivo = self.cuenta_por_correo(correo)
        if objetivo is None:
            raise ErrorServidor("No hay ninguna cuenta con ese correo.", 404)
        if activa is False and objetivo.correo == actor.correo:
            raise ErrorServidor("No puedes desactivar tu propia cuenta.", 409)
        # Desactivar respeta en uso/copia igual que la CLI, y antes
        # de tocar rol/cuota: si es 409, nada se aplica a medias.
        if activa is False:
            self._reservar_desactivacion(objetivo.id)
        servicio_suspendido = None
        try:
            if activa is False:
                servicio_suspendido = self._suspender_para_desactivar(objetivo.id)
        except Exception:
            if activa is False:
                self._liberar_desactivacion(objetivo.id)
            raise
        # Estado resultante: el servidor nunca queda sin admin activo,
        # mirando rol y activa ya combinados (demotarse y desactivarse
        # a la vez cuenta como las dos cosas).
        try:
            with self._cerrojo, self._conectar() as conexion:
                self._reverificar_admin_en(conexion, actor)
                fila = conexion.execute(
                    "SELECT rol, activa, cuota_mb FROM cuentas WHERE id = ?",
                    (objetivo.id,),
                ).fetchone()
                if fila is None:
                    raise ErrorServidor("No hay ninguna cuenta con ese correo.", 404)
                rol_final = rol or fila["rol"]
                activa_final = bool(fila["activa"]) if activa is None else activa
                if (
                    fila["rol"] == "admin"
                    and fila["activa"]
                    and not (rol_final == "admin" and activa_final)
                    and self._admins_activos(conexion) <= 1
                ):
                    raise ErrorServidor(
                        "Es la única cuenta administradora activa: nombra otra "
                        "antes de quitarle el rol o desactivarla.",
                        409,
                    )
                conexion.execute(
                    "UPDATE cuentas SET rol = ?, activa = ?, cuota_mb = ? WHERE id = ?",
                    (
                        rol_final,
                        1 if activa_final else 0,
                        fila["cuota_mb"] if cuota_mb is None else cuota_mb,
                        objetivo.id,
                    ),
                )
                if activa is False:
                    conexion.execute("DELETE FROM sesiones WHERE cuenta_id = ?", (objetivo.id,))
        except Exception:
            self._desuspender(servicio_suspendido)
            raise
        finally:
            if activa is False:
                self._liberar_desactivacion(objetivo.id)
        if activa is False:
            self._descartar_servicio(objetivo.id)
        return {"hecho": True, "correo": correo}

    def fijar_rol_local(self, correo: str, rol: str) -> None:
        """Rol desde la CLI local: vía de rescate, también sin admin.

        Quien tiene acceso al equipo del servidor ya manda sobre la
        carpeta de cuentas; la CLI debe poder nombrar un admin aunque
        no quede ninguno activo, o el panel queda inaccesible para
        siempre. Quitar el rol al último admin activo sigue prohibido.
        """
        if rol not in ROLES:
            raise ErrorServidor("El rol debe ser «usuario» o «admin».", 422)
        objetivo = self.cuenta_por_correo(correo)
        if objetivo is None:
            raise ErrorServidor("No hay ninguna cuenta con ese correo.", 404)
        with self._cerrojo, self._conectar() as conexion:
            if (
                objetivo.es_admin
                and objetivo.activa
                and rol != "admin"
                and self._admins_activos(conexion) <= 1
            ):
                raise ErrorServidor(
                    "Es la única cuenta administradora activa: nombra otra "
                    "antes de quitarle el rol.",
                    409,
                )
            conexion.execute("UPDATE cuentas SET rol = ? WHERE id = ?", (rol, objetivo.id))

    def comprobar_cuota(self, cuenta: Cuenta, bytes_extra: int) -> None:
        """Rechaza en llano si la subida supera la cuota de la cuenta."""
        actual = self.cuenta_por_correo(cuenta.correo) or cuenta
        if (
            actual.cuota_mb
            and self._uso_bytes(actual.id) + max(0, bytes_extra) > actual.cuota_mb * 1024 * 1024
        ):
            raise ErrorServidor(
                f"Tu cuenta ha llegado a su cuota de {actual.cuota_mb} MB. "
                "Borra proyectos o pide a quien administra el servidor "
                "que la amplíe; no se ha subido nada.",
                413,
            )

    def cuota_superada(self, cuenta: Cuenta) -> bool:
        actual = self.cuenta_por_correo(cuenta.correo) or cuenta
        return bool(actual.cuota_mb and self._uso_bytes(actual.id) > actual.cuota_mb * 1024 * 1024)

    @contextlib.contextmanager
    def cuenta_en_uso(self, cuenta: Cuenta):
        """Uso normal de la cuenta; incompatible con restaurar/borrar."""
        with self._cerrojo_cuentas:
            if cuenta.id in self._cuentas_en_exclusiva or cuenta.id in self._cuentas_desactivando:
                raise ErrorServidor(
                    "Se está restaurando, borrando o desactivando tu cuenta: "
                    "espera a que termine. No se ha tocado nada.",
                    409,
                )
            self._cuentas_en_uso[cuenta.id] = self._cuentas_en_uso.get(cuenta.id, 0) + 1
        try:
            yield
        finally:
            with self._cerrojo_cuentas:
                quedan = self._cuentas_en_uso.get(cuenta.id, 1) - 1
                if quedan:
                    self._cuentas_en_uso[cuenta.id] = quedan
                else:
                    self._cuentas_en_uso.pop(cuenta.id, None)

    # -- Límite de intentos ----------------------------------------------------

    def _reservar_intentos(self, limites: list[tuple[str, int, int]]) -> list[int]:
        """Reserva intentos de forma atómica y devuelve sus rowid.

        Comprobar el límite y contar el intento van en la misma
        transacción inmediata y bajo el cerrojo del gestor: una
        ráfaga en paralelo se cuenta entera antes de que ninguna
        petición llegue a scrypt, y a partir del máximo responde 429
        sin gastar derivación. Si la operación sale bien, quien
        llama libera la reserva con ``_liberar_reservas``; si falla,
        la reserva queda como intento fallido en la ventana.
        """
        ahora = time.time()
        with self._cerrojo:
            conexion = self._conectar()
            try:
                conexion.execute("BEGIN IMMEDIATE")
                conexion.execute("DELETE FROM intentos WHERE instante < ?", (ahora - 86400,))
                for clave, maximo, ventana in limites:
                    total = conexion.execute(
                        "SELECT COUNT(*) FROM intentos WHERE clave = ? AND instante >= ?",
                        (clave, ahora - ventana),
                    ).fetchone()[0]
                    if total >= maximo:
                        conexion.rollback()
                        raise ErrorServidor(
                            "Demasiados intentos seguidos. Espera unos minutos "
                            "e inténtalo de nuevo.",
                            429,
                        )
                reservas = []
                for clave, _maximo, _ventana in limites:
                    cursor = conexion.execute(
                        "INSERT INTO intentos (clave, instante) VALUES (?, ?)",
                        (clave, ahora),
                    )
                    reservas.append(int(cursor.lastrowid))
                conexion.commit()
                return reservas
            finally:
                conexion.close()

    def _liberar_reservas(self, reservas: list[int]) -> None:
        """Borra las reservas de una operación que salió bien."""
        if not reservas:
            return
        with self._cerrojo, self._conectar() as conexion:
            conexion.executemany(
                "DELETE FROM intentos WHERE rowid = ?", [(rowid,) for rowid in reservas]
            )

    # -- Servicio aislado por cuenta ------------------------------------------

    def servicio_de(self, cuenta: Cuenta, *, permitir_inactiva: bool = False) -> Any:
        """Servicio de aplicación de la cuenta, cacheado con cerrojo.

        Cada cuenta: su SQLite, su carpeta de datos (token de Google,
        biblioteca de paquetes de R y temporales de R propios) y su
        programador. Nada se comparte con otra cuenta.
        """
        actual = self.cuenta_por_correo(cuenta.correo)
        if not permitir_inactiva and (actual is None or not actual.activa):
            raise ErrorServidor(MENSAJE_ACCESO, 401)
        # Una cuenta desactivada no tiene programador: pedir su
        # servicio para una copia no debe resucitarlo.
        cuenta_activa = bool(actual and actual.id == cuenta.id and actual.activa)
        desalojados: list[Any] = []
        with self._cerrojo:
            if not permitir_inactiva:
                actual = self.cuenta_por_correo(cuenta.correo)
                if actual is None or actual.id != cuenta.id or not actual.activa:
                    raise ErrorServidor(MENSAJE_ACCESO, 401)
                cuenta_activa = True
            servicio = self._servicios.pop(cuenta.id, None)
            if servicio is not None:
                self._servicios[cuenta.id] = servicio  # LRU: al final
                servicio.comprobar_cuota_carga = lambda n, c=cuenta: self.comprobar_cuota(c, n)
                servicio.comprobar_cuenta_activa = lambda cuenta_id=cuenta.id: (
                    self.cuenta_activa_por_id(cuenta_id)
                )
                if cuenta_activa and self.iniciar_programadores:
                    servicio.iniciar_programador()
                return servicio
            from etlmaster.aplicacion import Servicio
            from etlmaster.persistencia import crear_repositorio

            carpeta = self.carpeta_cuenta(cuenta.id)
            datos = carpeta / "datos"
            datos.mkdir(parents=True, exist_ok=True)
            self._proteger(carpeta)
            self._proteger(datos)
            try:
                repo = crear_repositorio(f"sqlite:///{carpeta / 'etlmaster.db'}")
                servicio = Servicio(repo, datos_dir=datos, modo_servidor=True)
            except Exception:
                raise ErrorServidor(
                    "La base de datos de tu cuenta está dañada y no se "
                    "puede abrir. Puedes restaurar una copia de tu "
                    "cuenta desde la pantalla de la cuenta; el resto "
                    "de cuentas sigue igual.",
                    500,
                ) from None
            self._proteger(carpeta / "etlmaster.db")
            servicio.comprobar_cuota_carga = lambda n, c=cuenta: self.comprobar_cuota(c, n)
            servicio.comprobar_cuenta_activa = lambda cuenta_id=cuenta.id: (
                self.cuenta_activa_por_id(cuenta_id)
            )
            self._servicios[cuenta.id] = servicio
            if cuenta_activa and self.iniciar_programadores:
                servicio.iniciar_programador()
            # Cota de caché: se desaloja el servicio inactivo más
            # antiguo (sin uso, copia, exclusiva ni ejecución). Su
            # programador se para; al volver a entrar se recrea. Si
            # todos están ocupados se supera la cota antes que cortar
            # trabajo en curso.
            while len(self._servicios) > self.max_servicios_cache:
                candidato = None
                for otro_id, otro in self._servicios.items():
                    if otro_id == cuenta.id:
                        continue
                    if (
                        self._cuentas_en_uso.get(otro_id)
                        or self._copias_activas.get(otro_id)
                        or otro_id in self._cuentas_en_exclusiva
                        or getattr(otro, "_ejecuciones_en_curso", None)
                        or getattr(otro, "_programador_revisando", False)
                    ):
                        continue
                    candidato = otro_id
                    break
                if candidato is None:
                    break
                desalojados.append(self._servicios.pop(candidato))
        for desalojado in desalojados:
            with contextlib.suppress(Exception):
                desalojado.detener_programador()
                desalojado.repo.cerrar()
        return servicio

    def iniciar_todos_los_programadores(self) -> int:
        """Crea el servicio de cada cuenta para que programe sin login."""
        cuentas = self.todas_las_cuentas()
        arrancados = 0
        for cuenta in cuentas:
            try:
                self.servicio_de(cuenta)
                arrancados += 1
            except Exception:
                continue
        return arrancados

    def _descartar_servicio(self, cuenta_id: str) -> None:
        """Para el programador y cierra la base de una cuenta."""
        with self._cerrojo:
            servicio = self._servicios.pop(cuenta_id, None)
        if servicio is not None:
            servicio.detener_programador()
            servicio.repo.cerrar()

    @contextlib.contextmanager
    def _cuenta_para_copia(self, cuenta: Cuenta):
        """Reserva la cuenta para copiarla (varias copias a la vez valen)."""
        with self._cerrojo_cuentas:
            if cuenta.id in self._cuentas_en_exclusiva or cuenta.id in self._cuentas_desactivando:
                raise ErrorServidor(
                    "Se está restaurando, borrando o desactivando tu cuenta: "
                    "espera a que termine y vuelve a pedir la copia. "
                    "No se ha tocado nada.",
                    409,
                )
            self._copias_activas[cuenta.id] = self._copias_activas.get(cuenta.id, 0) + 1
        try:
            actual = self.cuenta_por_correo(cuenta.correo)
            if actual is None or actual.id != cuenta.id:
                # Copiar una cuenta ya borrada la recreaba zombi con
                # una base vacía (servicio_de crea carpeta y base).
                raise ErrorServidor(MENSAJE_ACCESO, 401)
            yield
        finally:
            with self._cerrojo_cuentas:
                quedan = self._copias_activas.get(cuenta.id, 1) - 1
                if quedan:
                    self._copias_activas[cuenta.id] = quedan
                else:
                    self._copias_activas.pop(cuenta.id, None)

    @contextlib.contextmanager
    def _cuenta_en_exclusiva(self, cuenta: Cuenta, que: str):
        """Reserva la cuenta en exclusiva para restaurar o borrarla.

        ``que`` es «restaurar» o «borrar», para el mensaje en llano si
        ya hay una copia, una restauración o un borrado en curso.
        """
        with self._cerrojo_cuentas:
            if cuenta.id in self._cuentas_en_exclusiva:
                raise ErrorServidor(
                    "Ya se está restaurando o borrando esa cuenta: espera a "
                    "que termine y vuelve a intentarlo. No se ha tocado nada.",
                    409,
                )
            if self._copias_activas.get(cuenta.id):
                raise ErrorServidor(
                    "Se está haciendo una copia de esa cuenta: espera a que "
                    f"termine para {que}la. No se ha tocado nada.",
                    409,
                )
            if self._cuentas_en_uso.get(cuenta.id):
                raise ErrorServidor(
                    "Tu cuenta está en uso o ejecutando algo: espera a que termine "
                    f"para {que}la. No se ha tocado nada.",
                    409,
                )
            servicio = self._servicios.get(cuenta.id)
            if servicio is not None and (
                getattr(servicio, "_ejecuciones_en_curso", None)
                or getattr(servicio, "_programador_revisando", False)
            ):
                raise ErrorServidor(
                    "Se está ejecutando una transformación: espera a que termine "
                    f"para {que} la cuenta. No se ha tocado nada.",
                    409,
                )
            if servicio is not None:
                cerrojo = getattr(servicio, "_cerrojo_estado_programador", None)
                if cerrojo is None:
                    servicio.suspendido = True
                else:
                    with cerrojo:
                        if getattr(servicio, "_programador_revisando", False):
                            raise ErrorServidor(
                                "Se está ejecutando una transformación: espera a "
                                f"que termine para {que} la cuenta. No se ha tocado nada.",
                                409,
                            )
                        servicio.suspendido = True
            self._cuentas_en_exclusiva.add(cuenta.id)
        try:
            yield
        finally:
            if servicio is not None and self._servicios.get(cuenta.id) is servicio:
                self._desuspender(servicio)
            with self._cerrojo_cuentas:
                self._cuentas_en_exclusiva.discard(cuenta.id)

    # -- Copia de seguridad por cuenta -----------------------------------------

    def copia_cuenta(self, cuenta: Cuenta) -> bytes:
        """Copia de la cuenta, sin mezclarse con restaurar/borrarla."""
        with self._cuenta_para_copia(cuenta):
            return self._copia_cuenta_reservada(cuenta)

    def _copia_cuenta_reservada(self, cuenta: Cuenta) -> bytes:
        """ZIP consistente de la cuenta: base SQLite y datos propios.

        La base se copia con la API de copia de SQLite (consistente
        aunque haya escrituras en curso), no copiando el archivo a
        pelo. No viajan el token de Google ni R/paquetes (ver
        ``_EXCLUIDOS_COPIA``).
        """
        self.servicio_de(cuenta, permitir_inactiva=True)  # base creada y migrada
        carpeta = self.carpeta_cuenta(cuenta.id)
        manifiesto = {
            "formato": "etlmaster-copia-cuenta",
            "version_formato": 1,
            "version_app": __version__,
            "cuenta_id": cuenta.id,
            "correo": cuenta.correo,
            "creada_en": datetime.now(UTC).isoformat(),
        }
        bufer = io.BytesIO()
        with zipfile.ZipFile(bufer, "w", zipfile.ZIP_DEFLATED) as archivo:
            archivo.writestr(
                "manifiesto.json", json.dumps(manifiesto, ensure_ascii=False, indent=2)
            )
            temporal = carpeta / f".copia-temporal-{uuid.uuid4().hex}.db"
            try:
                origen = sqlite3.connect(f"file:{carpeta / 'etlmaster.db'}?mode=ro", uri=True)
                destino = sqlite3.connect(temporal)
                try:
                    origen.backup(destino)
                finally:
                    destino.close()
                    origen.close()
                archivo.write(temporal, "etlmaster.db")
            finally:
                temporal.unlink(missing_ok=True)
            datos = carpeta / "datos"
            if datos.is_dir() and not datos.is_symlink():
                for ruta in sorted(datos.rglob("*")):
                    # Sin seguir enlaces: un symlink dentro de datos no
                    # puede arrastrar archivos de fuera a la copia.
                    if ruta.is_symlink() or not ruta.is_file():
                        continue
                    relativa = ruta.relative_to(datos)
                    if _excluido_de_copia(relativa):
                        continue
                    if any(
                        (datos / Path(*relativa.parts[:i])).is_symlink()
                        for i in range(1, len(relativa.parts))
                    ):
                        continue
                    archivo.write(ruta, f"datos/{relativa.as_posix()}")
        return bufer.getvalue()

    def restaurar_cuenta(self, cuenta: Cuenta, contenido: bytes, *, max_bytes: int) -> dict:
        """Restaura una copia de la cuenta, una cada vez por cuenta.

        Dos restauraciones a la vez sobre la misma cuenta compartían
        la carpeta de staging (``.restaurando``) y la base anterior:
        una borraba el staging de la otra y el resultado podía ser
        una mezcla o un error. La segunda se rechaza en llano sin
        tocar nada; otra cuenta restaura en paralelo sin esperar.
        """
        with self._cuenta_en_exclusiva(cuenta, "restaurar"):
            actual = self.cuenta_por_correo(cuenta.correo)
            if actual is None or actual.id != cuenta.id:
                # Restaurar sobre una cuenta borrada la recreaba zombi.
                raise ErrorServidor(MENSAJE_ACCESO, 401)
            return self._restaurar_cuenta_validada(cuenta, contenido, max_bytes=max_bytes)

    def _restaurar_cuenta_validada(
        self, cuenta: Cuenta, contenido: bytes, *, max_bytes: int
    ) -> dict:
        """Restaura una copia validada, solo de la propia cuenta.

        Valida manifiesto, cuenta dueña, entradas del ZIP (sin rutas
        que escapen ni bombas) y la base SQLite (integridad y tablas
        de ETLMaster) antes de tocar nada. Si algo falla a mitad, se
        vuelve a la base anterior.
        """
        if len(contenido) > max_bytes:
            raise ErrorServidor("La copia supera el tamaño máximo admitido.", 413)
        try:
            archivo = zipfile.ZipFile(io.BytesIO(contenido))
            nombres = archivo.namelist()
        except zipfile.BadZipFile:
            raise ErrorServidor(
                "Ese archivo no es una copia de cuenta de ETLMaster válida.", 422
            ) from None
        if len(nombres) > 10_000:
            raise ErrorServidor("La copia contiene demasiados archivos.", 422)
        claves_normalizadas = [
            unicodedata.normalize("NFD", nombre).casefold() for nombre in nombres
        ]
        if len(set(claves_normalizadas)) != len(claves_normalizadas):
            # Entradas repetidas, también las que solo se distinguen
            # por mayúsculas o por acentos compuestos/descompuestos:
            # en Windows y macOS son el mismo archivo y una taparía
            # a la otra al restaurar. Qué copia vale sería ambiguo.
            raise ErrorServidor("Ese archivo no es una copia de cuenta de ETLMaster válida.", 422)
        total_descomprimido = 0
        for info in archivo.infolist():
            nombre = info.filename
            # Solo tres clases de entrada: manifiesto, base y datos/…
            # con componentes limpios. «datos//ruta/absoluta» pasaba el
            # control de «..» y Path la convertía en ruta absoluta al
            # unirla: se rechaza cualquier componente vacío, «.»,
            # «..», barra invertida, «:» (unidad/ADS de Windows) o NUL,
            # y cualquier entrada que no sea archivo o carpeta normal
            # (enlaces simbólicos y especiales incluidos).
            es_carpeta = nombre.endswith("/")
            limpio = nombre[:-1] if es_carpeta else nombre
            partes = limpio.split("/")
            modo = (info.external_attr >> 16) & 0xFFFF
            tipo = stat.S_IFMT(modo) if modo else 0
            if (
                not limpio
                or "\\" in nombre
                or "\x00" in nombre
                or any(
                    parte in ("", ".", "..") or ":" in parte or _componente_no_restaurable(parte)
                    for parte in partes
                )
                or limpio.startswith("/")
                or (tipo and tipo not in (stat.S_IFREG, stat.S_IFDIR))
                or (es_carpeta and limpio not in ("datos",) and not limpio.startswith("datos/"))
                or (
                    not es_carpeta
                    and limpio not in ("manifiesto.json", "etlmaster.db")
                    and not limpio.startswith("datos/")
                )
            ):
                raise ErrorServidor("La copia contiene rutas no admitidas.", 422)
            total_descomprimido += info.file_size
            if total_descomprimido > max_bytes * 4:
                raise ErrorServidor("La copia descomprimida es demasiado grande.", 422)
        if "manifiesto.json" not in nombres or "etlmaster.db" not in nombres:
            raise ErrorServidor("Ese archivo no es una copia de cuenta de ETLMaster válida.", 422)
        try:
            # Sin claves repetidas: un manifiesto artesanal con
            # «correo» o «cuenta_id» dos veces se quedaba con el último
            # valor sin aviso, y es justo lo que decide de quién es la
            # copia (mismo control que la llegada de datos, 0.11.13).
            manifiesto = cargar_json_sin_duplicadas(archivo.read("manifiesto.json").decode("utf-8"))
        except ClaveJsonDuplicadaError as fallo:
            raise ErrorServidor(
                f"El manifiesto de la copia trae la clave «{fallo.clave}» "
                "repetida y un valor taparía al otro, así que no se puede "
                "restaurar; no se ha tocado nada.",
                422,
            ) from None
        except (ValueError, UnicodeDecodeError, KeyError, RecursionError):
            raise ErrorServidor("El manifiesto de la copia no se puede leer.", 422) from None
        if not isinstance(manifiesto, dict):
            raise ErrorServidor("Ese archivo no es una copia de cuenta de ETLMaster válida.", 422)
        if manifiesto.get("formato") != "etlmaster-copia-cuenta":
            raise ErrorServidor("Ese archivo no es una copia de cuenta de ETLMaster válida.", 422)
        if manifiesto.get("version_formato") != 1 or isinstance(
            manifiesto.get("version_formato"), bool
        ):
            raise ErrorServidor(
                "Esa copia es de un formato que esta versión no sabe restaurar.", 422
            )
        version_copia = _version_tupla(manifiesto.get("version_app"))
        version_actual = _version_tupla(__version__) or (0,)
        if version_copia is None or version_copia > version_actual:
            raise ErrorServidor(
                "Esa copia viene de una versión más nueva de ETLMaster y "
                "no se puede restaurar aquí sin perder datos. Actualiza "
                "ETLMaster y vuelve a intentarlo; no se ha tocado nada.",
                422,
            )
        creada_en = manifiesto.get("creada_en")
        try:
            datetime.fromisoformat(str(creada_en))
        except ValueError:
            raise ErrorServidor("El manifiesto de la copia no se puede leer.", 422) from None
        if manifiesto.get("correo") != cuenta.correo:
            raise ErrorServidor(
                "Esta copia no pertenece a tu cuenta, así que no se puede restaurar aquí.",
                403,
            )
        # Mismo correo con otro id: la cuenta se borró y se recreó.
        # El correo es único, así que es la misma persona recuperando
        # su copia; exigir el id viejo hacía la copia inservible justo
        # en el caso para el que existe.
        cuenta_recreada = manifiesto.get("cuenta_id") != cuenta.id
        carpeta = self.carpeta_cuenta(cuenta.id)
        carpeta.mkdir(parents=True, exist_ok=True)
        # La cuota es de espacio, no del ZIP comprimido: una copia de
        # ceros comprime a casi nada y al restaurar ocuparía megas.
        # Cuenta lo que de verdad se restaura (base y datos admitidos,
        # sin lo excluido) más lo que se conserva de la cuenta (R,
        # token y demás no incluido en la copia).
        actual = self.cuenta_por_correo(cuenta.correo) or cuenta
        if actual.cuota_mb:
            admitido = sum(
                info.file_size
                for info in archivo.infolist()
                if info.filename == "etlmaster.db"
                or (
                    info.filename.startswith("datos/")
                    and not info.filename.endswith("/")
                    and not _excluido_de_copia(
                        Path(*info.filename.removeprefix("datos/").split("/"))
                    )
                )
            )
            conservado = 0
            if carpeta.is_dir() and not carpeta.is_symlink():
                for ruta in carpeta.rglob("*"):
                    if not ruta.is_file() or ruta.is_symlink():
                        continue
                    relativa = ruta.relative_to(carpeta)
                    if relativa.name.startswith("etlmaster.db"):
                        continue
                    if relativa.parts[0] == "datos" and not _excluido_de_copia(
                        Path(*relativa.parts[1:])
                    ):
                        continue
                    if relativa.parts[0] == ".restaurando":
                        continue
                    with contextlib.suppress(OSError):
                        conservado += ruta.stat().st_size
            if admitido + conservado > actual.cuota_mb * 1024 * 1024:
                raise ErrorServidor(
                    f"Restaurar esta copia dejaría tu cuenta por encima "
                    f"de su cuota de {actual.cuota_mb} MB (la copia "
                    "descomprimida ocupa más que el archivo comprimido). "
                    "Pide a quien administra el servidor que amplíe la "
                    "cuota; no se ha tocado nada.",
                    413,
                )
        staging = carpeta / ".restaurando"
        if staging.exists():
            shutil.rmtree(staging)
        staging.mkdir(parents=True)
        self._proteger(staging)
        try:
            (staging / "etlmaster.db").write_bytes(archivo.read("etlmaster.db"))
            self._validar_base_copia(staging / "etlmaster.db")
            datos_nuevos = staging / "datos"
            datos_nuevos.mkdir()
            raiz_datos = datos_nuevos.resolve()
            for nombre in nombres:
                if not nombre.startswith("datos/") or nombre.endswith("/"):
                    continue
                relativa = Path(*nombre.removeprefix("datos/").split("/"))
                if _excluido_de_copia(relativa):
                    continue
                destino = datos_nuevos / relativa
                # Contención comprobada sobre la ruta resuelta, no
                # solo sobre el texto: nada puede salir de staging.
                if raiz_datos not in destino.resolve().parents:
                    raise ErrorServidor("La copia contiene rutas no admitidas.", 422)
                destino.parent.mkdir(parents=True, exist_ok=True)
                with destino.open("xb") as salida:
                    salida.write(archivo.read(nombre))
            datos = carpeta / "datos"
            anterior = carpeta / "etlmaster.db.antes-de-restaurar"
            datos_anteriores = staging / "datos-anteriores"
            with self._cerrojo:
                self._descartar_servicio(cuenta.id)
                tenia_base = (carpeta / "etlmaster.db").exists()
                # Banderas de qué se ha tocado de verdad: el rollback
                # solo deshace eso. Antes borraba «datos» entero
                # (con el token y los paquetes ya devueltos dentro)
                # y luego intentaba devolverlos de un «preservados»
                # ya vacío: restaurar fallando perdía el token.
                copia_anterior_completa = False
                datos_apartados = False
                datos_nuevos_puestos = False
                base_reemplazada = False
                preservados = staging / "preservados"
                preservados.mkdir()
                try:
                    if tenia_base:
                        shutil.copy2(carpeta / "etlmaster.db", anterior)
                        copia_anterior_completa = True
                    # Lo que no viaja en la copia se aparta y se devuelve:
                    # token de Google, R, paquetes, temporales y Parquet
                    # de la cuenta no se borran al restaurar.
                    if datos.exists() and not datos.is_symlink():
                        for nombre_preservado in (
                            "google_token.json",
                            *_PRESERVADOS_RESTAURAR,
                        ):
                            origen = datos / nombre_preservado
                            if origen.exists() or origen.is_symlink():
                                shutil.move(str(origen), str(preservados / nombre_preservado))
                        shutil.move(str(datos), str(datos_anteriores))
                        datos_apartados = True
                    os.replace(staging / "etlmaster.db", carpeta / "etlmaster.db")
                    base_reemplazada = True
                    for sufijo in ("-wal", "-shm"):
                        Path(f"{carpeta / 'etlmaster.db'}{sufijo}").unlink(missing_ok=True)
                    shutil.move(str(datos_nuevos), str(datos))
                    datos_nuevos_puestos = True
                    for preservado in list(preservados.iterdir()):
                        shutil.move(str(preservado), str(datos / preservado.name))
                    if (datos / "google_token.json").is_file():
                        self._proteger(datos / "google_token.json")
                    self._proteger(carpeta / "etlmaster.db")
                    # Servicio nuevo sobre la base restaurada: si no
                    # arranca o no lista, se vuelve a lo anterior entero
                    # (base y datos), no se deja la cuenta inutilizable.
                    servicio = self.servicio_de(cuenta)
                    proyectos = len(servicio.listar_proyectos())
                except Exception:
                    self._descartar_servicio(cuenta.id)
                    try:
                        # Rescatar primero lo preservado que ya esté
                        # dentro del «datos» nuevo, antes de borrarlo.
                        if datos_nuevos_puestos and datos.exists():
                            for nombre_preservado in (
                                "google_token.json",
                                *_PRESERVADOS_RESTAURAR,
                            ):
                                origen = datos / nombre_preservado
                                destino = preservados / nombre_preservado
                                if (origen.exists() or origen.is_symlink()) and not (
                                    destino.exists() or destino.is_symlink()
                                ):
                                    shutil.move(str(origen), str(destino))
                        if datos_nuevos_puestos and datos.exists():
                            shutil.rmtree(datos)
                        if datos_apartados and datos_anteriores.exists():
                            shutil.move(str(datos_anteriores), str(datos))
                        if datos.exists() and not datos.is_symlink():
                            for preservado in list(preservados.iterdir()):
                                destino = datos / preservado.name
                                if destino.exists() or destino.is_symlink():
                                    if destino.is_dir() and not destino.is_symlink():
                                        shutil.rmtree(destino)
                                    else:
                                        destino.unlink()
                                shutil.move(str(preservado), str(destino))
                        if base_reemplazada and copia_anterior_completa and anterior.exists():
                            shutil.copy2(anterior, carpeta / "etlmaster.db")
                            for sufijo in ("-wal", "-shm"):
                                Path(f"{carpeta / 'etlmaster.db'}{sufijo}").unlink(missing_ok=True)
                        elif base_reemplazada and not tenia_base:
                            (carpeta / "etlmaster.db").unlink(missing_ok=True)
                            for sufijo in ("-wal", "-shm"):
                                Path(f"{carpeta / 'etlmaster.db'}{sufijo}").unlink(missing_ok=True)
                    except OSError:
                        pass
                    raise ErrorServidor(
                        "No se ha podido restaurar la copia y se ha conservado "
                        "lo que había. Inténtalo de nuevo.",
                        500,
                    ) from None
            # La base anterior solo era red de seguridad durante la
            # restauración: con el servicio ya en marcha sobre la
            # nueva, no se queda una copia vieja en la carpeta.
            anterior.unlink(missing_ok=True)
            return {
                "restaurada": True,
                "proyectos": proyectos,
                "creada_en": manifiesto.get("creada_en") or "",
                "cuenta_recreada": cuenta_recreada,
            }
        finally:
            if staging.exists():
                shutil.rmtree(staging, ignore_errors=True)

    @staticmethod
    def _validar_base_copia(ruta: Path) -> None:
        """Valida la base de la copia en staging, sin tocar la cuenta.

        No basta con que existan tres tablas con el nombre esperado:
        una base artesanal con ``proyectos/fuentes/nodos`` y una
        columna ``x`` pasaba y dejaba la cuenta inutilizable. Se
        exige integridad, claves foráneas sanas, ninguna vista ni
        disparador (código que se ejecutaría al escribir), el esquema
        inicial completo y, sobre todo, abrirla de verdad con el
        repositorio (migraciones incluidas) y listar proyectos en
        staging. Solo si todo eso funciona se sustituye la de verdad.
        """
        mensaje = (
            "La base de datos de la copia no es de ETLMaster o está dañada; "
            "no se ha restaurado nada."
        )
        # Esquema inicial (migración 0001): lo mínimo que cualquier
        # copia legítima, también de una versión anterior, trae.
        nucleo = {
            "proyectos": {"id", "nombre", "creado_en"},
            "fuentes": {"id", "proyecto_id", "nombre", "columnas_json"},
            "cargas": {"id", "fuente_id", "fecha", "num_filas"},
            "filas_cargadas": {"id", "carga_id", "datos_json"},
            "nodos": {"id", "proyecto_id", "tipo", "nombre", "parametros_json"},
            "conexiones": {"id", "proyecto_id", "origen_id", "destino_id"},
            "salidas": {"id", "proyecto_id", "nodo_id", "nombre"},
            "informes": {"id", "proyecto_id", "salida_id", "nombre"},
            "copias_informe": {"id", "informe_id", "fecha"},
            "actividad": {"id", "proyecto_id", "texto", "fecha"},
        }
        try:
            conexion = sqlite3.connect(f"file:{ruta}?mode=ro", uri=True)
            try:
                integridad = conexion.execute("PRAGMA integrity_check").fetchone()[0]
                foraneas = conexion.execute("PRAGMA foreign_key_check").fetchall()
                objetos = conexion.execute(
                    "SELECT type, name FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'"
                ).fetchall()
                tablas = {nombre for tipo, nombre in objetos if tipo == "table"}
                columnas = {
                    tabla: {fila[1] for fila in conexion.execute(f"PRAGMA table_info({tabla})")}
                    for tabla in nucleo
                    if tabla in tablas
                }
            finally:
                conexion.close()
        except sqlite3.DatabaseError:
            raise ErrorServidor(mensaje, 422) from None
        if (
            integridad != "ok"
            or foraneas
            or any(tipo in ("view", "trigger") for tipo, _nombre in objetos)
            or not set(nucleo) <= tablas
            or any(
                not columnas_minimas <= columnas.get(tabla, set())
                for tabla, columnas_minimas in nucleo.items()
            )
        ):
            raise ErrorServidor(mensaje, 422)
        # Apertura real en staging: migraciones + esquema completo
        # actual + lectura de proyectos. Si algo de esto falla, la
        # cuenta de verdad ni se ha tocado.
        from etlmaster.persistencia import crear_repositorio, metadatos

        repo = None
        try:
            repo = crear_repositorio(f"sqlite:///{ruta}")
            # Validación profunda: listar proyectos no ve un JSON
            # roto en nodos/fuentes/informes, y restaurar eso dejaba
            # el proyecto inutilizable al abrirlo. Todo JSON guardado
            # debe ser JSON válido y todo se lee de verdad por el
            # repositorio (fuentes, flujo, salidas, informes y copias,
            # ejecuciones, banco, componentes y programaciones).
            conexion_json = sqlite3.connect(f"file:{ruta}?mode=ro", uri=True)
            try:
                for (tabla,) in conexion_json.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                ).fetchall():
                    for fila_columna in conexion_json.execute(
                        f'PRAGMA table_info("{tabla}")'
                    ).fetchall():
                        columna = fila_columna[1]
                        if columna.endswith("_json"):
                            rotos = conexion_json.execute(
                                f'SELECT COUNT(*) FROM "{tabla}" '
                                f'WHERE "{columna}" IS NOT NULL '
                                f'AND NOT json_valid("{columna}")'
                            ).fetchone()[0]
                            if rotos:
                                raise ErrorServidor(mensaje, 422)
            finally:
                conexion_json.close()
            for proyecto in repo.listar_proyectos():
                for fuente in repo.listar_fuentes(proyecto.id):
                    for carga in repo.listar_cargas(fuente.id):
                        repo.filas_de_carga(carga.id)
                repo.cargar_flujo(proyecto.id)
                repo.listar_salidas(proyecto.id)
                for informe in repo.listar_informes(proyecto.id):
                    repo.listar_copias_con_datos(informe.id)
                repo.listar_copias_conservadas(proyecto.id)
                repo.listar_ejecuciones(proyecto.id, limite=100000)
                repo.listar_resultados_paso(proyecto.id, incluir_filas=True)
                repo.cargar_banco(proyecto.id)
                repo.listar_resultados_banco(proyecto.id)
                repo.listar_componentes_banco(proyecto.id)
                for programacion in repo.listar_programaciones(proyecto.id):
                    repo.listar_ejecuciones_programadas(programacion.id, limite=100000)
                repo.listar_actividad(proyecto.id, limite=100000)
            conexion = sqlite3.connect(f"file:{ruta}?mode=ro", uri=True)
            try:
                tablas_despues = {
                    fila[0]
                    for fila in conexion.execute(
                        "SELECT name FROM sqlite_master WHERE type = 'table'"
                    )
                }
                for tabla in metadatos.tables.values():
                    presentes = {
                        fila[1] for fila in conexion.execute(f"PRAGMA table_info({tabla.name})")
                    }
                    if not {columna.name for columna in tabla.columns} <= presentes:
                        raise ErrorServidor(mensaje, 422)
            finally:
                conexion.close()
            if not set(metadatos.tables) <= tablas_despues:
                raise ErrorServidor(mensaje, 422)
        except ErrorServidor:
            raise
        except Exception:
            raise ErrorServidor(mensaje, 422) from None
        finally:
            if repo is not None:
                repo.cerrar()
            for sufijo in ("-wal", "-shm"):
                Path(f"{ruta}{sufijo}").unlink(missing_ok=True)


class _suprimir_oserror:
    """Contexto que traga OSError (permisos best-effort en Windows)."""

    def __enter__(self) -> None:
        return None

    def __exit__(self, *args: object) -> bool:
        return True


def gestor_desde_config() -> GestorServidor:
    """Gestor según la configuración del entorno (modo servidor)."""
    from etlmaster.config import obtener_config

    config = obtener_config()
    raiz = config.servidor_dir or str(Path.home() / ".etlmaster-servidor")
    return GestorServidor(
        raiz,
        registro_abierto=config.registro_abierto,
        sesion_horas=config.sesion_horas,
        max_servicios_cache=config.servidor_max_servicios,
        max_sesiones_por_cuenta=config.servidor_max_sesiones,
    )


def modo_servidor_activado() -> bool:
    """True si el entorno pide el modo servidor multi-cliente."""
    declarado = os.environ.get("ETLMASTER_MODO_SERVIDOR", "").strip().lower()
    if declarado in ("1", "true", "si", "sí"):
        return True
    if declarado in ("0", "false", "no"):
        return False
    try:
        from etlmaster.config import obtener_config

        return bool(obtener_config().modo_servidor)
    except Exception:
        return False
