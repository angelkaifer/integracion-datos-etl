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
panel de administración y, si el volumen lo pide, Postgres
multi-tenant en vez de un SQLite por cuenta.
"""

import base64
import hashlib
import hmac
import io
import json
import os
import re
import secrets
import shutil
import sqlite3
import threading
import time
import uuid
import zipfile
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from etlmaster import __version__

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


class ErrorServidor(ValueError):
    """Error en llano del modo servidor con su código HTTP."""

    def __init__(self, mensaje: str, codigo: int = 400) -> None:
        super().__init__(mensaje)
        self.codigo = codigo


@dataclass(frozen=True)
class Cuenta:
    """Cuenta local del modo servidor (sin la contraseña)."""

    id: str
    correo: str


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
    ) -> None:
        self.raiz = Path(raiz).expanduser()
        self.registro_abierto = registro_abierto
        self.sesion_horas = sesion_horas
        self.iniciar_programadores = iniciar_programadores
        self.max_intentos = max_intentos
        self.ventana_intentos_segundos = ventana_intentos_segundos
        self._cerrojo = threading.RLock()
        self._servicios: dict[str, Any] = {}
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
                    creado_en TEXT NOT NULL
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
        self._proteger(self.raiz / "cuentas.db")

    def carpeta_cuenta(self, cuenta_id: str) -> Path:
        """Carpeta privada de una cuenta (id validado, sin rutas)."""
        if not re.fullmatch(r"[0-9a-f]{32}", cuenta_id or ""):
            raise ErrorServidor("Cuenta no válida.", 400)
        return self.raiz / "cuentas" / cuenta_id

    # -- Cuentas y sesiones --------------------------------------------------

    @staticmethod
    def _normalizar_correo(correo: str) -> str:
        limpio = (correo or "").strip().lower()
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
        # El límite se comprueba y se cuenta antes de validar: los
        # intentos fallidos (correo malo, contraseña corta, cuenta ya
        # existente) también cuentan, o el límite no limita nada.
        self._comprobar_limite(f"registro:{ip}", maximo=20, ventana=3600)
        self._registrar_intento(f"registro:{ip}")
        correo = self._normalizar_correo(correo)
        self._validar_contrasena(contrasena)
        cuenta = Cuenta(id=uuid.uuid4().hex, correo=correo)
        with self._cerrojo:
            try:
                with self._conectar() as conexion:
                    conexion.execute(
                        "INSERT INTO cuentas (id, correo, huella, creado_en) VALUES (?, ?, ?, ?)",
                        (
                            cuenta.id,
                            cuenta.correo,
                            _huella_contrasena(contrasena),
                            datetime.now(UTC).isoformat(),
                        ),
                    )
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
        correo_limpio = (correo or "").strip().lower()
        huella_correo = hashlib.sha256(correo_limpio.encode()).hexdigest()[:16]
        clave = f"acceso:{ip}:{huella_correo}"
        # También por cuenta a secas: adivinar desde muchas IP a la
        # vez no debe saltarse el límite (con margen más amplio).
        clave_cuenta = f"acceso-cuenta:{huella_correo}"
        self._comprobar_limite(
            clave, maximo=self.max_intentos, ventana=self.ventana_intentos_segundos
        )
        self._comprobar_limite(
            clave_cuenta,
            maximo=self.max_intentos * 3,
            ventana=self.ventana_intentos_segundos,
        )
        with self._conectar() as conexion:
            fila = conexion.execute(
                "SELECT id, correo, huella FROM cuentas WHERE correo = ?", (correo_limpio,)
            ).fetchone()
        huella = fila["huella"] if fila else _HUELLA_RELLENO
        if (
            not isinstance(contrasena, str)
            or not _contrasena_valida(contrasena, huella)
            or fila is None
        ):
            self._registrar_intento(clave)
            self._registrar_intento(clave_cuenta)
            raise ErrorServidor(MENSAJE_ACCESO, 401)
        self._limpiar_intentos(clave)
        self._limpiar_intentos(clave_cuenta)
        cuenta = Cuenta(id=fila["id"], correo=fila["correo"])
        self.servicio_de(cuenta)
        return cuenta, self._crear_sesion(cuenta.id)

    def _crear_sesion(self, cuenta_id: str) -> str:
        token = secrets.token_urlsafe(32)
        ahora = datetime.now(UTC)
        with self._cerrojo, self._conectar() as conexion:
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
        return token

    def cuenta_de_sesion(self, token: str) -> Cuenta | None:
        """Cuenta de una sesión vigente, o None si no vale o expiró."""
        if not token or not isinstance(token, str):
            return None
        huella = hashlib.sha256(token.encode()).hexdigest()
        ahora = datetime.now(UTC).isoformat()
        with self._conectar() as conexion:
            fila = conexion.execute(
                "SELECT c.id, c.correo FROM sesiones s JOIN cuentas c ON c.id = s.cuenta_id "
                "WHERE s.huella_token = ? AND s.expira_en > ?",
                (huella, ahora),
            ).fetchone()
            if fila is None:
                conexion.execute("DELETE FROM sesiones WHERE huella_token = ?", (huella,))
                return None
        return Cuenta(id=fila["id"], correo=fila["correo"])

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
                "SELECT id, correo FROM cuentas WHERE correo = ?",
                ((correo or "").strip().lower(),),
            ).fetchone()
        return Cuenta(id=fila["id"], correo=fila["correo"]) if fila else None

    def todas_las_cuentas(self) -> list[Cuenta]:
        """Cuentas existentes, para arrancar sus programadores."""
        with self._conectar() as conexion:
            filas = conexion.execute("SELECT id, correo FROM cuentas ORDER BY creado_en").fetchall()
        return [Cuenta(id=fila["id"], correo=fila["correo"]) for fila in filas]

    # -- Límite de intentos ----------------------------------------------------

    def _comprobar_limite(self, clave: str, *, maximo: int, ventana: int) -> None:
        desde = time.time() - ventana
        with self._conectar() as conexion:
            conexion.execute("DELETE FROM intentos WHERE instante < ?", (time.time() - 86400,))
            total = conexion.execute(
                "SELECT COUNT(*) FROM intentos WHERE clave = ? AND instante >= ?",
                (clave, desde),
            ).fetchone()[0]
        if total >= maximo:
            raise ErrorServidor(
                "Demasiados intentos seguidos. Espera unos minutos e inténtalo de nuevo.",
                429,
            )

    def _registrar_intento(self, clave: str) -> None:
        with self._cerrojo, self._conectar() as conexion:
            conexion.execute(
                "INSERT INTO intentos (clave, instante) VALUES (?, ?)", (clave, time.time())
            )

    def _limpiar_intentos(self, clave: str) -> None:
        with self._cerrojo, self._conectar() as conexion:
            conexion.execute("DELETE FROM intentos WHERE clave = ?", (clave,))

    # -- Servicio aislado por cuenta ------------------------------------------

    def servicio_de(self, cuenta: Cuenta) -> Any:
        """Servicio de aplicación de la cuenta, cacheado con cerrojo.

        Cada cuenta: su SQLite, su carpeta de datos (token de Google,
        biblioteca de paquetes de R y temporales de R propios) y su
        programador. Nada se comparte con otra cuenta.
        """
        with self._cerrojo:
            servicio = self._servicios.get(cuenta.id)
            if servicio is not None:
                return servicio
            from etlmaster.aplicacion import Servicio
            from etlmaster.persistencia import crear_repositorio

            carpeta = self.carpeta_cuenta(cuenta.id)
            datos = carpeta / "datos"
            datos.mkdir(parents=True, exist_ok=True)
            self._proteger(carpeta)
            self._proteger(datos)
            repo = crear_repositorio(f"sqlite:///{carpeta / 'etlmaster.db'}")
            self._proteger(carpeta / "etlmaster.db")
            servicio = Servicio(repo, datos_dir=datos, modo_servidor=True)
            self._servicios[cuenta.id] = servicio
            if self.iniciar_programadores:
                servicio.iniciar_programador()
            return servicio

    def iniciar_todos_los_programadores(self) -> int:
        """Crea el servicio de cada cuenta para que programe sin login."""
        cuentas = self.todas_las_cuentas()
        for cuenta in cuentas:
            self.servicio_de(cuenta)
        return len(cuentas)

    def _descartar_servicio(self, cuenta_id: str) -> None:
        """Para el programador y cierra la base de una cuenta."""
        with self._cerrojo:
            servicio = self._servicios.pop(cuenta_id, None)
        if servicio is not None:
            servicio.detener_programador()
            servicio.repo.cerrar()

    # -- Copia de seguridad por cuenta -----------------------------------------

    def copia_cuenta(self, cuenta: Cuenta) -> bytes:
        """ZIP consistente de la cuenta: base SQLite y datos propios.

        La base se copia con la API de copia de SQLite (consistente
        aunque haya escrituras en curso), no copiando el archivo a
        pelo. No viajan el token de Google ni R/paquetes (ver
        ``_EXCLUIDOS_COPIA``).
        """
        self.servicio_de(cuenta)  # base creada y migrada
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
            if datos.is_dir():
                for ruta in sorted(datos.rglob("*")):
                    if not ruta.is_file() or ruta.is_symlink():
                        continue
                    relativa = ruta.relative_to(datos)
                    if relativa.parts and relativa.parts[0] in _EXCLUIDOS_COPIA:
                        continue
                    archivo.write(ruta, f"datos/{relativa.as_posix()}")
        return bufer.getvalue()

    def restaurar_cuenta(self, cuenta: Cuenta, contenido: bytes, *, max_bytes: int) -> dict:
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
        if len(set(nombres)) != len(nombres):
            # Entradas repetidas: qué copia vale sería ambiguo.
            raise ErrorServidor("Ese archivo no es una copia de cuenta de ETLMaster válida.", 422)
        total_descomprimido = 0
        for info in archivo.infolist():
            nombre = info.filename
            if (
                nombre.startswith(("/", "\\"))
                or ".." in Path(nombre).parts
                or ":" in nombre.split("/")[0]
            ):
                raise ErrorServidor("La copia contiene rutas no admitidas.", 422)
            total_descomprimido += info.file_size
            if total_descomprimido > max_bytes * 4:
                raise ErrorServidor("La copia descomprimida es demasiado grande.", 422)
        if "manifiesto.json" not in nombres or "etlmaster.db" not in nombres:
            raise ErrorServidor("Ese archivo no es una copia de cuenta de ETLMaster válida.", 422)
        try:
            manifiesto = json.loads(archivo.read("manifiesto.json").decode("utf-8"))
        except (ValueError, UnicodeDecodeError, KeyError):
            raise ErrorServidor("El manifiesto de la copia no se puede leer.", 422) from None
        if not isinstance(manifiesto, dict):
            raise ErrorServidor("Ese archivo no es una copia de cuenta de ETLMaster válida.", 422)
        if manifiesto.get("formato") != "etlmaster-copia-cuenta":
            raise ErrorServidor("Ese archivo no es una copia de cuenta de ETLMaster válida.", 422)
        if manifiesto.get("cuenta_id") != cuenta.id:
            # Ni se confirma de quién es: solo que no es de esta cuenta.
            raise ErrorServidor(
                "Esta copia no pertenece a tu cuenta, así que no se puede restaurar aquí.",
                403,
            )
        carpeta = self.carpeta_cuenta(cuenta.id)
        carpeta.mkdir(parents=True, exist_ok=True)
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
            for nombre in nombres:
                if not nombre.startswith("datos/") or nombre.endswith("/"):
                    continue
                relativa = Path(nombre.removeprefix("datos/"))
                if relativa.parts and relativa.parts[0] in _EXCLUIDOS_COPIA:
                    continue
                destino = datos_nuevos / relativa
                destino.parent.mkdir(parents=True, exist_ok=True)
                destino.write_bytes(archivo.read(nombre))
            with self._cerrojo:
                self._descartar_servicio(cuenta.id)
                anterior = carpeta / "etlmaster.db.antes-de-restaurar"
                tenia_base = (carpeta / "etlmaster.db").exists()
                if tenia_base:
                    shutil.copy2(carpeta / "etlmaster.db", anterior)
                try:
                    os.replace(staging / "etlmaster.db", carpeta / "etlmaster.db")
                    for sufijo in ("-wal", "-shm"):
                        Path(f"{carpeta / 'etlmaster.db'}{sufijo}").unlink(missing_ok=True)
                    datos = carpeta / "datos"
                    if datos.exists():
                        # Se conserva el token de Google actual: no viaja
                        # en la copia y restaurar no debe desconectarlo.
                        token = datos / "google_token.json"
                        token_guardado = token.read_bytes() if token.is_file() else None
                        shutil.rmtree(datos)
                    else:
                        token_guardado = None
                    shutil.move(str(datos_nuevos), str(datos))
                    if token_guardado is not None:
                        (datos / "google_token.json").write_bytes(token_guardado)
                        self._proteger(datos / "google_token.json")
                except OSError:
                    if tenia_base and anterior.exists():
                        shutil.copy2(anterior, carpeta / "etlmaster.db")
                    raise ErrorServidor(
                        "No se ha podido restaurar la copia y se ha conservado "
                        "lo que había. Inténtalo de nuevo.",
                        500,
                    ) from None
                self._proteger(carpeta / "etlmaster.db")
            # Servicio nuevo sobre la base restaurada: migra si la copia
            # era de una versión anterior y reanuda su programador.
            servicio = self.servicio_de(cuenta)
            # La base anterior solo era red de seguridad durante la
            # restauración: con el servicio ya en marcha sobre la
            # nueva, no se queda una copia vieja en la carpeta.
            (carpeta / "etlmaster.db.antes-de-restaurar").unlink(missing_ok=True)
            return {
                "restaurada": True,
                "proyectos": len(servicio.listar_proyectos()),
                "creada_en": manifiesto.get("creada_en") or "",
            }
        finally:
            if staging.exists():
                shutil.rmtree(staging, ignore_errors=True)

    @staticmethod
    def _validar_base_copia(ruta: Path) -> None:
        try:
            conexion = sqlite3.connect(f"file:{ruta}?mode=ro", uri=True)
            try:
                integridad = conexion.execute("PRAGMA integrity_check").fetchone()[0]
                tablas = {
                    fila[0]
                    for fila in conexion.execute(
                        "SELECT name FROM sqlite_master WHERE type = 'table'"
                    )
                }
            finally:
                conexion.close()
        except sqlite3.DatabaseError:
            raise ErrorServidor(
                "La base de datos de la copia está dañada y no se ha restaurado nada.",
                422,
            ) from None
        if integridad != "ok" or not {"proyectos", "fuentes", "nodos"} <= tablas:
            raise ErrorServidor(
                "La base de datos de la copia no es de ETLMaster o está dañada; "
                "no se ha restaurado nada.",
                422,
            )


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
