"""Modo servidor multi-cliente de ETLMaster (0.11.6), opt-in.

Sin ``ETLMASTER_MODO_SERVIDOR=1`` este módulo no se usa: el modo local
de un solo usuario, sin cuentas, sigue intacto. Con el modo servidor,
cada cuenta tiene su propia base SQLite y su propia carpeta de datos
(proyectos, token de Google, paquetes de R y programaciones no se
comparten entre cuentas), y el servicio de aplicación de cada cuenta
se cachea con su propio programador.

Seguridad con solo la biblioteca estándar: contraseñas con scrypt
salado, sesiones con token aleatorio guardado solo como huella
SHA-256, expiración absoluta y cierre tras 30 minutos sin uso (F7
G3, D2), registro público solo hasta la primera cuenta salvo
apertura expresa, recuperación restableciendo administración desde
el panel o la CLI local (D3, sin correo), límite de intentos de
acceso y mensajes que no dicen si una cuenta existe. No finge
HTTPS (D4): fuera de casa hace falta un proxy HTTPS delante. No es
todavía un servicio público de producción: faltan TLS con dominio
propio, correo de recuperación y, si el volumen lo pide, Postgres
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
from etlmaster import copias as copias_mod
from etlmaster.formatos import ClaveJsonDuplicadaError, cargar_json_sin_duplicadas
from etlmaster.registro import (
    ACTOR_ADMINISTRACION_LOCAL_OBJ,
    ACTOR_SIN_REGISTRAR_OBJ,
    LIMITE_LECTURA_REGISTRO,
    MAX_LIMITE_LECTURA_REGISTRO,
    TIPOS_HECHO_ADMINISTRACION_CUENTA,
    TIPOS_HECHO_VISIBLES_ADMINISTRACION_AJENA,
    ActorRegistro,
    actor_cuenta,
    con_actor_registro,
    corte_retencion_registro,
    declaracion_retencion_registro,
    detalle_registro_de_json,
    limpiar_detalle_registro,
    limpiar_texto_registro,
    payload_hecho_registro,
)
from etlmaster.validaciones import TextoNoSanoError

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
# «copias» es la carpeta de copias automáticas y su estado (F7 G5):
# nunca viaja dentro de una copia ni se borra al restaurar.
_EXCLUIDOS_COPIA = (
    "google_token.json", "llaves_cifradas.json", "r", "r-paquetes",
    "tmp-r", "parquet", "copias")
# Carpetas de primer nivel que restaurar conserva tal cual están en la
# cuenta (no viajan en la copia, pero tampoco se borran al restaurar).
_PRESERVADOS_RESTAURAR = ("r", "r-paquetes", "tmp-r", "parquet", "copias")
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
    # El archivo de llaves y su cerrojo/temporales
    # («llaves_cifradas.json.lock», «….tmp») nunca viajan.
    if any(parte.casefold() == "google_token.json"
           or parte.casefold().startswith("llaves_cifradas.json")
           for parte in partes):
        return True
    return _es_instalador(partes[-1])


def _archivos_datos_admitidos(nombres: list[str]) -> int:
    """Archivos ``datos/`` que de verdad viajarían al restaurar.

    Es la cuenta que el manifiesto declara en
    ``contenido.archivos_datos`` al construir el ZIP; probar y
    restaurar la contrastan igual (matriz G5-11).
    """
    return sum(
        1 for nombre in nombres
        if nombre.startswith("datos/") and not nombre.endswith("/")
        and not _excluido_de_copia(
            Path(*nombre.removeprefix("datos/").split("/"))))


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


def probar_copia_contenido(
    contenido: bytes, *, max_bytes: int,
    correo_esperado: str | None, cuenta_id: str | None = None,
) -> dict:
    """Prueba una copia en temporal limpio, sin tocar lo vivo.

    La misma validación que restaurar (manifiesto, dueña, rutas,
    tamaño) y la base abierta de verdad con el repositorio en un
    temporal que se borra siempre; cuenta proyectos y paneles
    declarados. Si la copia está dañada, error en llano y lo vivo
    intacto. Camino mínimo G2-1/7 del productor G5: la fecha de
    última prueba para la tarjeta la guarda G5.
    """
    import tempfile

    archivo, nombres, manifiesto, cuenta_recreada = (
        GestorServidor._abrir_copia_validada(
            contenido, max_bytes=max_bytes,
            correo_esperado=correo_esperado, cuenta_id=cuenta_id))
    with tempfile.TemporaryDirectory(
            prefix="etlmaster-probar-copia-") as temporal:
        ruta = Path(temporal) / "etlmaster.db"
        ruta.write_bytes(archivo.read("etlmaster.db"))
        GestorServidor._validar_base_copia(ruta)
        # Cuentas declaradas (G5-9/11): la misma pieza que al
        # restaurar; una copia que declara 99 proyectos y abre
        # con 1 está dañada, se pruebe o se restaure.
        motivo = copias_mod.verificar_contenido_declarado(
            manifiesto, ruta, _archivos_datos_admitidos(nombres))
        if motivo:
            raise ErrorServidor(motivo, 422)
        conexion = sqlite3.connect(f"file:{ruta}?mode=ro", uri=True)
        try:
            proyectos = conexion.execute(
                "SELECT COUNT(*) FROM proyectos").fetchone()[0]
            tablas = {
                fila[0] for fila in conexion.execute(
                    "SELECT name FROM sqlite_master "
                    "WHERE type = 'table'")}
            paneles = (
                conexion.execute(
                    "SELECT COUNT(*) FROM dashboard_paneles"
                ).fetchone()[0]
                if "dashboard_paneles" in tablas else 0)
        finally:
            conexion.close()
    datos = _archivos_datos_admitidos(nombres)
    return {
        "probada": True,
        "proyectos": int(proyectos),
        "paneles": int(paneles),
        "archivos_datos": datos,
        "creada_en": manifiesto.get("creada_en") or "",
        "contenido": manifiesto.get("contenido") or {},
        "reconectar": copias_mod.DECLARACION_RECONECTAR,
        "cuenta_recreada": cuenta_recreada,
        "mensaje": (
            "La copia se puede restaurar: se ha abierto en un "
            "sitio temporal limpio, sin tocar lo tuyo, y el "
            "temporal se ha borrado."),
    }


class GestorServidor:
    """Cuentas, sesiones y servicio aislado por cuenta.

    Args:
        raiz: carpeta raíz del modo servidor; dentro viven
            ``cuentas.db`` (cuentas y sesiones) y ``cuentas/<id>/``
            con la base y los datos de cada cuenta.
        registro_abierto: None (defecto) = solo la primera cuenta,
            que administra; True = apertura expresa a cualquiera;
            False = cerrado siempre, ni la primera.
        sesion_horas: duración máxima de una sesión, aunque haya uso.
        sesion_inactividad_minutos: cierre sin uso (30 por defecto);
            solo el uso real de la interfaz lo renueva, nunca las
            peticiones de fondo.
        iniciar_programadores: arrancar el programador de cada cuenta
            al crear su servicio (en copia/restauración por CLI, no).
        max_intentos: fallos de acceso por ventana antes del 429.
        ventana_intentos_segundos: ventana del límite de intentos.
        max_sesiones_por_cuenta: sesiones vivas a la vez por cuenta;
            al entrar de nuevo se cierran las más antiguas.
        max_pasadas_simultaneas: pasadas programadas a la vez en
            todo el servidor (G3.1, 2 por defecto); las demás
            cuentas esperan turno, sin omitirse por esperar.
        intervalo_vigilancia_segundos: cada cuánto el proceso
            servidor revisa que toda cuenta activa tenga su
            programador en marcha (G3.1 corrección 3: reactivar
            por CLI tras desactivar por panel dejaba la cuenta
            activa sin servicio en el servidor).
    """

    def __init__(
        self,
        raiz: str | Path,
        *,
        registro_abierto: bool | None = None,
        sesion_horas: int = 24,
        sesion_inactividad_minutos: float = 30,
        iniciar_programadores: bool = True,
        max_intentos: int = 10,
        ventana_intentos_segundos: int = 15 * 60,
        max_servicios_cache: int = 64,
        max_sesiones_por_cuenta: int = 10,
        max_pasadas_simultaneas: int = 2,
        intervalo_vigilancia_segundos: float = 1.0,
    ) -> None:
        self.raiz = Path(raiz).expanduser()
        self.registro_abierto = registro_abierto
        self.sesion_horas = sesion_horas
        if not (sesion_inactividad_minutos and sesion_inactividad_minutos > 0):
            raise ValueError(
                "El cierre de sesión sin uso necesita un tiempo "
                "mayor que cero.")
        self.sesion_inactividad_minutos = float(sesion_inactividad_minutos)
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
        # G3.1: turno global de pasadas. Muchas cuentas a la misma
        # hora no pican a la vez: como mucho este máximo corre y
        # las demás esperan en su hilo programador. Acotado a un
        # rango sano aunque la configuración diga otra cosa.
        if isinstance(max_pasadas_simultaneas, bool) or not isinstance(
                max_pasadas_simultaneas, int) or not (
                1 <= max_pasadas_simultaneas <= 16):
            raise ValueError(
                "El máximo de pasadas simultáneas del servidor "
                "tiene que ser un entero entre 1 y 16.")
        self.max_pasadas_simultaneas = max_pasadas_simultaneas
        self._semaforo_pasadas = threading.BoundedSemaphore(
            max_pasadas_simultaneas)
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
        # Vigilancia de programadores (G3.1 corrección 3): el hilo
        # solo nace en ``iniciar_todos_los_programadores`` (proceso
        # servidor), nunca en la CLI local. ``_cuentas_arrancando``
        # reclama la cuenta mientras la vigilancia crea su servicio
        # para que restaurar/borrar/desactivar/copiar esperen a que
        # termine en vez de pisarse con el arranque.
        if not (intervalo_vigilancia_segundos
                and intervalo_vigilancia_segundos > 0):
            raise ValueError(
                "La vigilancia de programadores necesita un "
                "intervalo mayor que cero.")
        self.intervalo_vigilancia_segundos = float(
            intervalo_vigilancia_segundos)
        self._cuentas_arrancando: set[str] = set()
        self._hilo_vigilancia: threading.Thread | None = None
        self._detener_vigilancia = threading.Event()
        # Fallo de registro declarado sin perder lo ya hecho
        # (F7 G2-14): se enseña al listar el registro.
        self._fallo_registro_declaracion: str | None = None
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
                    expira_en TEXT NOT NULL,
                    ultima_actividad_en TEXT
                );
                CREATE TABLE IF NOT EXISTS intentos (
                    clave TEXT NOT NULL,
                    instante REAL NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_intentos_clave
                    ON intentos(clave, instante);
                CREATE TABLE IF NOT EXISTS registro (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    fecha TEXT NOT NULL,
                    actor_tipo TEXT NOT NULL,
                    actor_cuenta_id TEXT,
                    actor_correo TEXT,
                    actor_rol TEXT,
                    tipo TEXT NOT NULL,
                    texto TEXT NOT NULL,
                    objetivo_cuenta_id TEXT,
                    objetivo_correo TEXT,
                    resultado TEXT NOT NULL DEFAULT 'hecho',
                    detalle_json TEXT NOT NULL DEFAULT '{}'
                );
                CREATE INDEX IF NOT EXISTS idx_registro_actor
                    ON registro(actor_cuenta_id);
                CREATE INDEX IF NOT EXISTS idx_registro_objetivo
                    ON registro(objetivo_cuenta_id);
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
            columnas_sesiones = {
                fila[1] for fila in conexion.execute(
                    "PRAGMA table_info(sesiones)")}
            if "ultima_actividad_en" not in columnas_sesiones:
                conexion.execute(
                    "ALTER TABLE sesiones ADD COLUMN "
                    "ultima_actividad_en TEXT")
                # Sesiones vivas al actualizar: su plazo sin uso
                # empieza ahora, no se echa a nadie en silencio por
                # estrenar el cierre; la expiración absoluta manda
                # igual que antes.
                conexion.execute(
                    "UPDATE sesiones SET ultima_actividad_en = ? "
                    "WHERE ultima_actividad_en IS NULL",
                    (datetime.now(UTC).isoformat(),))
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

    # -- Registro con «quién» (F7 G2, D6 A) ---------------------------
    # Hechos de cuenta y administración en la base del gestor:
    # entrar, salir, fallo de acceso, contraseña, copia,
    # restauración y administración, firmados por la cuenta de
    # la sesión o por «administración local» (CLI). Sin IP (solo
    # vive en el freno de intentos y se purga con él), sin
    # contraseñas ni huellas. Sin clave foránea a cuentas a
    # propósito: borrar una cuenta borra su registro salvo los
    # hechos de administración que la nombran (G2-16). Los hechos
    # de proyecto viven en la base de cada cuenta y viajan en su
    # copia; estos no retroceden al restaurar una copia, porque
    # un acceso o una administración ya ocurridos no se borran
    # restaurando datos.

    def _insertar_hecho_registro(
        self, conexion, tipo: str, texto: str,
        actor: ActorRegistro, *, objetivo: Cuenta | None = None,
        objetivo_correo: str | None = None,
        resultado: str = "hecho", detalle: dict | None = None,
        fecha: datetime | None = None,
    ) -> None:
        """Inserta un hecho en la conexión dada (puede ser atómico)."""
        momento = fecha or datetime.now(UTC)
        if momento.tzinfo is None:
            momento = momento.replace(tzinfo=UTC)
        conexion.execute(
            "INSERT INTO registro (fecha, actor_tipo, "
            "actor_cuenta_id, actor_correo, actor_rol, tipo, "
            "texto, objetivo_cuenta_id, objetivo_correo, "
            "resultado, detalle_json) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                momento.astimezone(UTC).isoformat(),
                actor.tipo, actor.cuenta_id, actor.correo,
                actor.rol, tipo, limpiar_texto_registro(texto),
                objetivo.id if objetivo else None,
                limpiar_texto_registro(
                    objetivo.correo if objetivo
                    else objetivo_correo or "", 320) or None,
                resultado,
                json.dumps(
                    limpiar_detalle_registro(detalle),
                    ensure_ascii=False),
            ),
        )
        # Poda D6 también al registrar: 12 meses, declarada al
        # listar. Las fechas guardadas son ISO UTC comparables.
        conexion.execute(
            "DELETE FROM registro WHERE fecha < ?",
            (corte_retencion_registro(
                datetime.now(UTC)).isoformat(),),
        )

    def _registrar_hecho(
        self, tipo: str, texto: str, actor: ActorRegistro,
        **kwargs: Any,
    ) -> None:
        """Apunta un hecho en su propia transacción."""
        with self._cerrojo, self._conectar() as conexion:
            self._insertar_hecho_registro(
                conexion, tipo, texto, actor, **kwargs)

    def _hecho_registro_seguro(
        self, tipo: str, texto: str, actor: ActorRegistro,
        **kwargs: Any,
    ) -> None:
        """Hecho sin tumbar lo ya hecho; el fallo se declara (G2-14)."""
        try:
            self._registrar_hecho(tipo, texto, actor, **kwargs)
        except Exception:
            self._fallo_registro_declaracion = (
                "Un hecho no se pudo guardar en el registro; lo "
                "ya hecho no se ha perdido por eso. Revisa el "
                "espacio en disco: el registro volverá a guardar "
                "cuando pueda.")

    @staticmethod
    def _hecho_registro_de_fila(fila) -> dict:
        """Fila del registro central a dict del payload común.

        Detalle que no es JSON objeto se marca corrupto (G2-15):
        el payload lo enseña como aviso en su hueco, sin texto
        crudo, y el resto de la lista se lee entero.
        """
        detalle, detalle_corrupto = detalle_registro_de_json(
            fila["detalle_json"])
        try:
            fecha = datetime.fromisoformat(fila["fecha"])
            if fecha.tzinfo is None:
                fecha = fecha.replace(tzinfo=UTC)
            fecha = fecha.astimezone(UTC)
        except (ValueError, TypeError):
            fecha = None
        return {
            "id": f"cuenta-{fila['id']}",
            "fecha": fecha,
            "actor_tipo": fila["actor_tipo"],
            "actor_cuenta_id": fila["actor_cuenta_id"],
            "actor_correo": fila["actor_correo"],
            "actor_rol": fila["actor_rol"],
            "tipo": fila["tipo"],
            "texto": fila["texto"],
            "proyecto_id": None,
            "panel_id": None,
            "objetivo_correo": fila["objetivo_correo"],
            "resultado": fila["resultado"],
            "detalle": detalle,
            "detalle_corrupto": detalle_corrupto,
        }

    def _listar_registro_central(
        self, donde: str, parametros: tuple,
        limite: int, desplazamiento: int,
    ) -> dict:
        """Lista acotada del registro central, último primero."""
        if (not isinstance(limite, int) or isinstance(limite, bool)
                or not 1 <= limite <= 100_000):
            raise ErrorServidor(
                "El registro se lee de "
                f"1 a {MAX_LIMITE_LECTURA_REGISTRO} hechos por "
                "página cada "
                "vez: pide una cantidad en ese rango.", 422)
        if (not isinstance(desplazamiento, int)
                or isinstance(desplazamiento, bool)
                or desplazamiento < 0):
            raise ErrorServidor(
                "El desplazamiento del registro no puede ser "
                "negativo.", 422)
        purgados = 0
        with self._cerrojo, self._conectar() as conexion:
            cursor = conexion.execute(
                "DELETE FROM registro WHERE fecha < ?",
                (corte_retencion_registro(
                    datetime.now(UTC)).isoformat(),))
            purgados = int(cursor.rowcount or 0)
            total = conexion.execute(
                f"SELECT COUNT(*) FROM registro WHERE {donde}",
                parametros).fetchone()[0]
            filas = conexion.execute(
                f"SELECT * FROM registro WHERE {donde} "
                "ORDER BY id DESC LIMIT ? OFFSET ?",
                (*parametros, limite, desplazamiento)).fetchall()
            antigua = conexion.execute(
                f"SELECT MIN(fecha) FROM registro WHERE {donde}",
                parametros).fetchone()[0]
        desde = None
        if antigua:
            try:
                desde = datetime.fromisoformat(antigua)
            except ValueError:
                desde = None
        hechos = [
            payload_hecho_registro(
                self._hecho_registro_de_fila(fila))
            for fila in filas]
        return {
            "hechos": hechos,
            "total": int(total),
            "ensenados": len(hechos),
            "limite": limite,
            "desplazamiento": desplazamiento,
            "hay_mas": desplazamiento + len(hechos) < int(total),
            "desde": desde.isoformat() if desde else None,
            "retencion_meses": 12,
            "purgados": purgados,
            "declaracion": declaracion_retencion_registro(
                desde, purgados),
            "fallo_registro": self._fallo_registro_declaracion,
        }

    def listar_registro_admin(
        self, actor: Cuenta,
        limite: int = LIMITE_LECTURA_REGISTRO,
        desplazamiento: int = 0,
    ) -> dict:
        """Lo suyo y, de las demás, accesos y administración.

        D6 A (G2-10): administración no sigue cuándo otra cuenta
        hace copias, las prueba, restaura o cambia su contraseña;
        eso queda solo en el registro de su dueña. El filtro va
        en el WHERE para que total, desde y paginación también
        sean los de lo visible, no los del registro entero.
        """
        self._exigir_admin(actor)
        tipos = sorted(TIPOS_HECHO_VISIBLES_ADMINISTRACION_AJENA)
        marcas = ", ".join("?" for _ in tipos)
        return self._listar_registro_central(
            f"actor_cuenta_id = ? OR tipo IN ({marcas})",
            (actor.id, *tipos), limite, desplazamiento)

    def listar_registro_cuenta(
        self, cuenta: Cuenta,
        limite: int = LIMITE_LECTURA_REGISTRO,
        desplazamiento: int = 0,
    ) -> dict:
        """Hechos propios de cuenta: los suyos y los que la nombran.

        Los fallos de acceso no van aquí: quedan en el registro
        de administración (G2-5). Hechos de otras cuentas, nunca.
        """
        return self._listar_registro_central(
            "(actor_cuenta_id = ? OR objetivo_cuenta_id = ?) "
            "AND tipo != 'acceso_fallo'",
            (cuenta.id, cuenta.id), limite, desplazamiento)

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

    def estado_registro(self) -> dict:
        """Registro público tal como está ahora, en llano (D2).

        Sin apertura expresa solo cabe la primera cuenta; creada,
        el registro se cierra y las demás las crea administración.
        """
        with self._conectar() as conexion:
            total = conexion.execute(
                "SELECT COUNT(*) FROM cuentas").fetchone()[0]
        primera_pendiente = total == 0
        abierto = self.registro_abierto is True or (
            self.registro_abierto is None and primera_pendiente)
        return {
            "registro_abierto": abierto,
            "primera_cuenta_pendiente": primera_pendiente,
            "registro_expreso": self.registro_abierto is True,
            "registro_cerrado_expreso": self.registro_abierto is False,
        }

    def registrar(self, correo: str, contrasena: str, ip: str = "") -> tuple[Cuenta, str]:
        """Crea una cuenta y su primera sesión.

        Raises:
            ErrorServidor: registro cerrado, correo no válido,
                contraseña corta o cuenta no creada (sin decir si el
                correo ya existía).
        """
        if self.registro_abierto is False:
            raise ErrorServidor(
                "El registro de cuentas nuevas está cerrado. "
                "Pide a quien administra el servidor que te cree una cuenta.",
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
                    # D2 dentro de la transacción: dos registros a
                    # la vez con cero cuentas no crean dos primeras;
                    # sin apertura expresa, tras la primera el
                    # registro público queda cerrado.
                    if self.registro_abierto is None and total > 0:
                        conexion.rollback()
                        raise ErrorServidor(
                            "El registro de cuentas nuevas está "
                            "cerrado: ya existe la primera cuenta. "
                            "Pide a quien administra que te cree una "
                            "cuenta.",
                            403,
                        )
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
        token = self._crear_sesion(cuenta.id)
        self._hecho_registro_seguro(
            "cuenta_creada",
            "Cuenta creada y primera sesión abierta.",
            actor_cuenta(cuenta.id, cuenta.correo, cuenta.rol),
            objetivo=cuenta)
        return cuenta, token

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
            # F7 G2-5: fallo contado con fecha y cuenta intentada
            # en el registro de administración, sin decir en
            # pantalla si la cuenta existe, sin guardar la
            # contraseña probada ni su huella y sin IP.
            self._hecho_registro_seguro(
                "acceso_fallo",
                "Intento de acceso fallido para la cuenta "
                f"«{correo_limpio[:320]}».",
                ACTOR_SIN_REGISTRAR_OBJ,
                objetivo=(
                    Cuenta(id=fila["id"], correo=fila["correo"])
                    if fila else None),
                objetivo_correo=correo_limpio[:320],
                resultado="fallo")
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
            token = self._crear_sesion(cuenta.id)
            self._hecho_registro_seguro(
                "acceso_entrada", "Sesión abierta.",
                actor_cuenta(cuenta.id, cuenta.correo, cuenta.rol),
                objetivo=cuenta)
            return cuenta, token

    def _crear_sesion(self, cuenta_id: str) -> str:
        token = secrets.token_urlsafe(32)
        ahora = datetime.now(UTC)
        with self._cerrojo, self._conectar() as conexion:
            # Transacción inmediata: la cota se aplica entera aunque
            # dos accesos a la vez vengan de procesos distintos.
            conexion.execute("BEGIN IMMEDIATE")
            conexion.execute("DELETE FROM sesiones WHERE expira_en <= ?", (ahora.isoformat(),))
            corte_sin_uso = (
                ahora - timedelta(
                    minutes=self.sesion_inactividad_minutos)).isoformat()
            conexion.execute(
                "DELETE FROM sesiones WHERE "
                "COALESCE(ultima_actividad_en, creada_en) <= ?",
                (corte_sin_uso,))
            conexion.execute(
                "INSERT INTO sesiones (huella_token, cuenta_id, "
                "creada_en, expira_en, ultima_actividad_en) "
                "VALUES (?, ?, ?, ?, ?)",
                (
                    hashlib.sha256(token.encode()).hexdigest(),
                    cuenta_id,
                    ahora.isoformat(),
                    (ahora + timedelta(hours=self.sesion_horas)).isoformat(),
                    ahora.isoformat(),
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

    def _fila_sesion_vigente(self, token: str):
        """Fila de sesión viva o None, cerrándola si caducó.

        Caducan dos plazos, el que llegue antes: la expiración
        absoluta y el cierre sin uso (30 min, D2). Comprobar la
        sesión NO renueva el plazo sin uso: las peticiones de
        fondo de una pestaña abierta no son uso de la persona.
        Solo ``renovar_sesion`` (uso real de la interfaz o «seguir
        dentro») mueve la última actividad.
        """
        if not token or not isinstance(token, str):
            return None
        huella = hashlib.sha256(token.encode()).hexdigest()
        ahora = datetime.now(UTC)
        with self._cerrojo, self._conectar() as conexion:
            fila = conexion.execute(
                "SELECT c.id, c.correo, c.rol, c.activa, c.cuota_mb, "
                "s.creada_en, s.expira_en, s.ultima_actividad_en "
                "FROM sesiones s JOIN cuentas c ON c.id = s.cuenta_id "
                "WHERE s.huella_token = ? AND c.activa = 1",
                (huella,),
            ).fetchone()
            if fila is None:
                conexion.execute(
                    "DELETE FROM sesiones WHERE huella_token = ?",
                    (huella,))
                return None
            try:
                expira = datetime.fromisoformat(fila["expira_en"])
                actividad = datetime.fromisoformat(
                    fila["ultima_actividad_en"] or fila["creada_en"])
            except (TypeError, ValueError):
                expira = actividad = ahora
            if expira.tzinfo is None:
                expira = expira.replace(tzinfo=UTC)
            if actividad.tzinfo is None:
                actividad = actividad.replace(tzinfo=UTC)
            cierre_sin_uso = actividad + timedelta(
                minutes=self.sesion_inactividad_minutos)
            if ahora >= expira or ahora >= cierre_sin_uso:
                conexion.execute(
                    "DELETE FROM sesiones WHERE huella_token = ?",
                    (huella,))
                return None
            return fila

    def cuenta_de_sesion(self, token: str) -> Cuenta | None:
        """Cuenta de una sesión vigente, o None si no vale o caducó.

        No renueva el plazo sin uso (ver ``_fila_sesion_vigente``).
        """
        fila = self._fila_sesion_vigente(token)
        if fila is None:
            return None
        return Cuenta(
            id=fila["id"],
            correo=fila["correo"],
            rol=fila["rol"],
            activa=bool(fila["activa"]),
            cuota_mb=fila["cuota_mb"],
        )

    def info_sesion(self, token: str) -> dict | None:
        """Plazos de la sesión para avisar antes de cerrar (D2)."""
        fila = self._fila_sesion_vigente(token)
        if fila is None:
            return None
        actividad = datetime.fromisoformat(
            fila["ultima_actividad_en"] or fila["creada_en"])
        if actividad.tzinfo is None:
            actividad = actividad.replace(tzinfo=UTC)
        expira = datetime.fromisoformat(fila["expira_en"])
        if expira.tzinfo is None:
            expira = expira.replace(tzinfo=UTC)
        cierre_sin_uso = actividad + timedelta(
            minutes=self.sesion_inactividad_minutos)
        cierre = min(cierre_sin_uso, expira)
        # Aviso 2 minutos antes; con un plazo acortado de siembra
        # menor, a mitad de camino, para que siga habiendo aviso.
        aviso_antes = min(
            120.0, self.sesion_inactividad_minutos * 60 / 2)
        return {
            "inactividad_minutos": self.sesion_inactividad_minutos,
            "ultima_actividad_en": actividad.isoformat(),
            "cierra_sin_uso_en": cierre_sin_uso.isoformat(),
            "expira_en": expira.isoformat(),
            "cierra_en": cierre.isoformat(),
            "aviso_en": (
                cierre - timedelta(seconds=aviso_antes)).isoformat(),
            "aviso_segundos_antes": aviso_antes,
            "ahora_servidor": datetime.now(UTC).isoformat(),
        }

    def renovar_sesion(self, token: str) -> dict | None:
        """Uso real: mueve la última actividad y devuelve plazos.

        Si ya caducó (sin uso o absoluta) no resucita: devuelve
        None y la sesión queda cerrada en el servidor.
        """
        fila = self._fila_sesion_vigente(token)
        if fila is None:
            return None
        huella = hashlib.sha256(token.encode()).hexdigest()
        with self._cerrojo, self._conectar() as conexion:
            conexion.execute(
                "UPDATE sesiones SET ultima_actividad_en = ? "
                "WHERE huella_token = ?",
                (datetime.now(UTC).isoformat(), huella))
        return self.info_sesion(token)

    def cerrar_sesion(self, token: str) -> None:
        """Invalida la sesión en el servidor, no solo la cookie."""
        if not token or not isinstance(token, str):
            return
        cuenta = self.cuenta_de_sesion(token)
        with self._cerrojo, self._conectar() as conexion:
            conexion.execute(
                "DELETE FROM sesiones WHERE huella_token = ?",
                (hashlib.sha256(token.encode()).hexdigest(),),
            )
        if cuenta is not None:
            self._hecho_registro_seguro(
                "acceso_salida", "Sesión cerrada.",
                actor_cuenta(cuenta.id, cuenta.correo, cuenta.rol),
                objetivo=cuenta)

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
        self._hecho_registro_seguro(
            "contrasena_cambiada",
            "Contraseña cambiada; las demás sesiones se han "
            "cerrado.",
            actor_cuenta(cuenta.id, cuenta.correo, cuenta.rol),
            objetivo=cuenta)

    def restablecer_contrasena_admin(
        self, actor: Cuenta, correo: str, nueva: str,
    ) -> dict:
        """Administración restablece la contraseña de una cuenta.

        Camino mínimo D3 que la matriz G2-6 exige registrar: solo
        admin activo (reverificado en la transacción), sesiones de
        la cuenta cerradas y hecho firmado en la misma transacción.
        La pantalla que lo explica y el botón del panel son G3.
        """
        self._exigir_admin(actor)
        return self._restablecer_contrasena(
            correo, nueva,
            actor_cuenta(actor.id, actor.correo, actor.rol),
            actor_admin=actor)

    def restablecer_contrasena_local(
        self, correo: str, nueva: str,
    ) -> dict:
        """Restablecer desde la CLI local, vía de rescate D3.

        Quien tiene acceso al equipo del servidor ya manda sobre la
        carpeta de cuentas; firma «administración local».
        """
        return self._restablecer_contrasena(
            correo, nueva, ACTOR_ADMINISTRACION_LOCAL_OBJ)

    def _restablecer_contrasena(
        self, correo: str, nueva: str, firmante: ActorRegistro,
        actor_admin: Cuenta | None = None,
    ) -> dict:
        self._validar_contrasena(nueva)
        objetivo = self.cuenta_por_correo(correo)
        if objetivo is None:
            raise ErrorServidor(
                "No hay ninguna cuenta con ese correo.", 404)
        with self._cerrojo, self._conectar() as conexion:
            if actor_admin is not None:
                self._reverificar_admin_en(conexion, actor_admin)
            fila = conexion.execute(
                "SELECT id FROM cuentas WHERE id = ?",
                (objetivo.id,)).fetchone()
            if fila is None:
                raise ErrorServidor(
                    "No hay ninguna cuenta con ese correo.", 404)
            conexion.execute(
                "UPDATE cuentas SET huella = ? WHERE id = ?",
                (_huella_contrasena(nueva), objetivo.id))
            conexion.execute(
                "DELETE FROM sesiones WHERE cuenta_id = ?",
                (objetivo.id,))
            # G2-6: sin rastro no se aplica; ni la contraseña ni
            # su huella entran en el registro.
            self._insertar_hecho_registro(
                conexion, "contrasena_restablecida",
                "Contraseña restablecida por administración: "
                f"«{objetivo.correo}». Sus sesiones se han cerrado.",
                firmante, objetivo=objetivo)
        return {
            "restablecida": True, "correo": objetivo.correo,
            "mensaje": (
                "Contraseña restablecida. Las sesiones de esa "
                "cuenta se han cerrado; dile la nueva por un "
                "camino seguro."),
        }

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

    def _esperar_arranque_programador(
            self, cuenta_id: str, timeout: float = 30.0) -> bool:
        """Espera a que la vigilancia termine de arrancar la cuenta.

        Restaurar, borrar, desactivar o copiar mientras la
        vigilancia crea el servicio se pisaban con el arranque;
        esperar a que acabe (crear el servicio es breve) deja la
        operación sobre un estado quieto. Devuelve False si sigue
        arrancando tras el tope, para rechazar en llano.
        """
        limite = time.monotonic() + timeout
        while True:
            with self._cerrojo_cuentas:
                if cuenta_id not in self._cuentas_arrancando:
                    return True
            if time.monotonic() >= limite:
                return False
            time.sleep(0.02)

    def _reservar_desactivacion(self, cuenta_id: str) -> None:
        """Reserva desactivar o 409 si la cuenta está en uso/copia.

        La misma reserva para la CLI y para la acción combinada del
        panel: desactivar a mitad dejaba la operación trabajando
        sobre una cuenta ya desactivada (y la copia resucitaba su
        programador).
        """
        if not self._esperar_arranque_programador(cuenta_id):
            raise ErrorServidor(
                "Se está arrancando el programador de esa cuenta: "
                "espera a que termine para desactivarla. "
                "No se ha tocado nada.",
                409,
            )
        with self._cerrojo_cuentas:
            if (
                self._cuentas_en_uso.get(cuenta_id)
                or self._copias_activas.get(cuenta_id)
                or cuenta_id in self._cuentas_en_exclusiva
                or cuenta_id in self._cuentas_desactivando
                or cuenta_id in self._cuentas_arrancando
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

    def fijar_cuenta_activa(
        self, cuenta: Cuenta, activa: bool,
        actor: ActorRegistro | None = None,
    ) -> None:
        """Desactiva o reactiva una cuenta (administración por CLI).

        Desactivar cierra sus sesiones, para su programador y deja
        sus datos intactos; reactivar la devuelve tal cual y
        arranca su programador en el acto, sin esperar a que entre
        ni a reiniciar el servidor (G3.1 corrección). Lo usa la
        CLI local y el panel de administración (rol admin).
        """
        if not activa:
            self._reservar_desactivacion(cuenta.id)
        servicio_suspendido = None
        try:
            servicio_suspendido = self._suspender_para_desactivar(cuenta.id) if not activa else None
            self._fijar_cuenta_activa_reservada(cuenta, activa, actor)
        except Exception:
            self._desuspender(servicio_suspendido)
            raise
        finally:
            if not activa:
                self._liberar_desactivacion(cuenta.id)

    def _fijar_cuenta_activa_reservada(
        self, cuenta: Cuenta, activa: bool,
        actor: ActorRegistro | None = None,
    ) -> None:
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
            # F7 G2-6: administración firmada en la misma
            # transacción; sin rastro no se aplica el cambio.
            self._insertar_hecho_registro(
                conexion, "administracion_cuenta",
                ("Cuenta reactivada: " if activa else
                 "Cuenta desactivada y sesiones cerradas: ")
                + f"«{cuenta.correo}».",
                actor or ACTOR_ADMINISTRACION_LOCAL_OBJ,
                objetivo=cuenta, detalle={"activa": activa})
        if not activa:
            self._descartar_servicio(cuenta.id)
        else:
            self._arrancar_programador_tras_reactivar(cuenta)

    def _arrancar_programador_tras_reactivar(self, cuenta: Cuenta) -> None:
        """Reactivada = programador corriendo, sin login (G3.1).

        Desactivar descartó el servicio; si al reactivar nadie lo
        recrea, las veces que toquen hasta que la persona entre o
        el servidor reinicie no corren ni constan omitidas. Crear
        el servicio ya arranca su programador (``servicio_de``).
        Sin programadores en este proceso (CLI local) no se crea
        nada: la CLI no es el servidor que debe correr las
        pasadas. Una base dañada no deshace la reactivación ya
        guardada ni bloquea a las demás cuentas, igual que al
        arrancar todos: se salta y al entrar se dirá en llano.
        En exclusiva (restaurar/borrar), desactivándose o ya
        arrancando por la vigilancia no se crea nada, igual que
        la vigilancia (G3.1 corrección 4): crear el servicio
        abriría la base que la exclusiva está cambiando. La
        reactivación ya quedó guardada y la vigilancia arranca
        el programador al terminar la exclusiva. Reclamar
        ``_cuentas_arrancando`` antes de crear hace que una
        exclusiva que llegue en medio espere al arranque en vez
        de pisarse con él.
        """
        if not self.iniciar_programadores:
            return
        actual = self.cuenta_por_correo(cuenta.correo)
        if actual is None or actual.id != cuenta.id or not actual.activa:
            return
        with self._cerrojo_cuentas:
            if (
                actual.id in self._cuentas_en_exclusiva
                or actual.id in self._cuentas_desactivando
                or actual.id in self._cuentas_arrancando
            ):
                return
            self._cuentas_arrancando.add(actual.id)
        try:
            with contextlib.suppress(Exception):
                self.servicio_de(actual)
        finally:
            with self._cerrojo_cuentas:
                self._cuentas_arrancando.discard(actual.id)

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
        # G3.1 corrección 3 (p3): un enlace duro propio tiene dos
        # nombres y un solo inode; contar por nombre duplicaba su
        # tamaño y la cuota bloqueaba antes de lo que la cuenta
        # ocupa de verdad. Se cuenta cada inode una vez.
        vistos: set[tuple[int, int]] = set()
        if carpeta.is_dir() and not carpeta.is_symlink():
            for ruta in carpeta.rglob("*"):
                if ruta.is_file() and not ruta.is_symlink():
                    with contextlib.suppress(OSError):
                        info = ruta.stat()
                        clave = (info.st_dev, info.st_ino)
                        if clave not in vistos:
                            vistos.add(clave)
                            total += info.st_size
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
                    self._insertar_hecho_registro(
                        conexion, "administracion_cuenta",
                        f"Cuenta creada por administración: "
                        f"«{correo}» con rol «{rol}».",
                        actor_cuenta(
                            actor.id, actor.correo, actor.rol),
                        objetivo=cuenta, detalle={"rol": rol})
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
            self._insertar_hecho_registro(
                conexion, "administracion_cuenta",
                f"Rol cambiado a «{rol}»: «{objetivo.correo}».",
                actor_cuenta(actor.id, actor.correo, actor.rol),
                objetivo=objetivo, detalle={"rol": rol})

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
        self.fijar_cuenta_activa(
            objetivo, activa,
            actor_cuenta(actor.id, actor.correo, actor.rol))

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
            self._insertar_hecho_registro(
                conexion, "administracion_cuenta",
                "Cuota cambiada a "
                + (f"{cuota_mb} MB" if cuota_mb else "sin límite")
                + f": «{objetivo.correo}».",
                actor_cuenta(actor.id, actor.correo, actor.rol),
                objetivo=objetivo, detalle={"cuota_mb": cuota_mb})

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
                    # F7 G2-16: borrar la cuenta borra su registro
                    # salvo los hechos de administración que la
                    # nombran (administracion_cuenta y también
                    # contrasena_restablecida, G2-6), firmados por
                    # quien administró y sin más datos que el
                    # correo que ya constaba. La lista de tipos es
                    # el conjunto cerrado de registro.py: un tipo
                    # de administración nuevo se declara allí.
                    tipos_admin = sorted(
                        TIPOS_HECHO_ADMINISTRACION_CUENTA)
                    conexion.execute(
                        "DELETE FROM registro WHERE "
                        "(actor_cuenta_id = ? OR "
                        "objetivo_cuenta_id = ?) AND "
                        "tipo NOT IN ("
                        + ", ".join("?" * len(tipos_admin)) + ")",
                        (objetivo.id, objetivo.id, *tipos_admin))
                    conexion.execute("DELETE FROM cuentas WHERE id = ?", (objetivo.id,))
                    self._insertar_hecho_registro(
                        conexion, "administracion_cuenta",
                        f"Cuenta borrada: «{objetivo.correo}». Su "
                        "registro se ha borrado con ella; quedan "
                        "los hechos de administración que la "
                        "nombran.",
                        actor_cuenta(
                            actor.id, actor.correo, actor.rol),
                        objetivo=objetivo)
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
                cambios = []
                if rol:
                    cambios.append(f"rol «{rol}»")
                if activa is not None:
                    cambios.append(
                        "reactivada" if activa else
                        "desactivada y sesiones cerradas")
                if cuota_mb is not None:
                    cambios.append(
                        f"cuota {cuota_mb} MB" if cuota_mb
                        else "cuota sin límite")
                self._insertar_hecho_registro(
                    conexion, "administracion_cuenta",
                    "Administración de cuenta ("
                    + ", ".join(cambios)
                    + f"): «{objetivo.correo}».",
                    actor_cuenta(actor.id, actor.correo, actor.rol),
                    objetivo=objetivo,
                    detalle={
                        "rol": rol or None,
                        "activa": activa,
                        "cuota_mb": cuota_mb,
                    })
        except Exception:
            self._desuspender(servicio_suspendido)
            raise
        finally:
            if activa is False:
                self._liberar_desactivacion(objetivo.id)
        if activa is False:
            self._descartar_servicio(objetivo.id)
        elif activa is True:
            # Misma puerta que fijar_cuenta_activa: reactivar desde
            # el panel arranca el programador sin esperar login.
            self._arrancar_programador_tras_reactivar(objetivo)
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
            self._insertar_hecho_registro(
                conexion, "administracion_cuenta",
                f"Rol cambiado a «{rol}» desde la administración "
                f"local: «{objetivo.correo}».",
                ACTOR_ADMINISTRACION_LOCAL_OBJ,
                objetivo=objetivo, detalle={"rol": rol})

    def comprobar_cuota(
            self, cuenta: Cuenta, bytes_extra: int,
            contexto: str = "subida") -> None:
        """Rechaza en llano si algo supera la cuota de la cuenta.

        ``contexto`` dice qué no se ha hecho (G3.1): «subida» como
        siempre, «pasada» antes de traer, «carga» antes de
        registrar lo traído y «destino» antes de dejar el archivo
        fechado. La cuota se relee de la base en cada comprobación:
        bajarla o subirla desde administración manda en la
        siguiente pasada sin reiniciar el servidor.
        """
        actual = self._cuenta_para_cuota(cuenta)
        if (
            actual.cuota_mb
            and self._uso_bytes(actual.id) + max(0, bytes_extra) > actual.cuota_mb * 1024 * 1024
        ):
            que_no = {
                "pasada": (
                    "La pasada programada no se ha ejecutado y no "
                    "se ha traído ni pisado nada"),
                "carga": (
                    "La pasada programada no ha registrado las "
                    "cargas traídas ni ha pisado las últimas "
                    "cifras"),
                "destino": (
                    "El archivo de la carpeta destino no se ha "
                    "dejado; las cifras nuevas sí quedan "
                    "guardadas"),
            }.get(contexto, "No se ha subido nada")
            raise ErrorServidor(
                f"Tu cuenta ha llegado a su cuota de {actual.cuota_mb} MB. "
                "Borra proyectos o pide a quien administra el servidor "
                f"que la amplíe. {que_no}.",
                413,
            )

    @contextlib.contextmanager
    def turno_pasada(self):
        """Turno global de pasada programada en el servidor (G3.1)."""
        with self._semaforo_pasadas:
            yield

    def _cuenta_para_cuota(self, cuenta: Cuenta) -> Cuenta:
        """Cuenta cuya cuota y uso mandan, releyendo la guardada.

        La cuenta de la sesión puede ser una recreada con el
        mismo correo: su cuota es la de su id, no la de otra
        (G3.1 corrección 4: ``cuota_superada`` heredaba la cuota
        de quien hoy tuviera el correo; la misma guarda para
        las dos comprobaciones de cuota).
        """
        actual = self.cuenta_por_correo(cuenta.correo) or cuenta
        if actual.id != cuenta.id:
            actual = cuenta
        return actual

    def cuota_superada(self, cuenta: Cuenta) -> bool:
        actual = self._cuenta_para_cuota(cuenta)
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
                        antiguo = conexion.execute(
                            "SELECT MIN(instante) FROM intentos "
                            "WHERE clave = ? AND instante >= ?",
                            (clave, ahora - ventana),
                        ).fetchone()[0]
                        conexion.rollback()
                        espera = max(
                            1, int((antiguo or ahora) + ventana - ahora) + 1)
                        if espera >= 120:
                            cuando = (
                                f"unos {round(espera / 60)} minutos")
                        elif espera >= 60:
                            cuando = "un minuto"
                        else:
                            cuando = f"{espera} segundos"
                        raise ErrorServidor(
                            "Demasiados intentos seguidos. Espera "
                            f"{cuando} e inténtalo de nuevo. No se "
                            "dice si la cuenta existe, por seguridad.",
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

    def estado_intentos_cuenta(self, correo: str) -> dict:
        """Intentos fallidos recientes de la propia cuenta (G6 P9).

        Solo cuenta y fecha del último fallo en la ventana del
        freno, para la tarjeta Acceso de quien ya entró: sin
        direcciones de red, sin contraseñas probadas y sin decir
        nada de otras cuentas.
        """
        correo_limpio = self._limpiar_correo(correo)
        huella = hashlib.sha256(
            correo_limpio.encode()).hexdigest()[:16]
        clave = f"acceso-cuenta:{huella}"
        ahora = time.time()
        with self._conectar() as conexion:
            fila = conexion.execute(
                "SELECT COUNT(*), MAX(instante) FROM intentos "
                "WHERE clave = ? AND instante >= ?",
                (clave, ahora - self.ventana_intentos_segundos),
            ).fetchone()
        ultimo = fila[1] if fila else None
        return {
            "fallos_recientes": int(fila[0]) if fila else 0,
            "ultimo_fallo_en": (
                datetime.fromtimestamp(
                    ultimo, tz=UTC).isoformat()
                if ultimo else None),
            "ventana_minutos": max(
                1, round(self.ventana_intentos_segundos / 60)),
            "comprobado_en": datetime.now(UTC).isoformat(),
        }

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
                servicio.cuenta_duena = actor_cuenta(
                    cuenta.id, cuenta.correo,
                    (actual.rol if actual else cuenta.rol))
                servicio.comprobar_cuota_carga = lambda n, c=cuenta: self.comprobar_cuota(c, n)
                servicio.comprobar_cuota_pasada = (
                    lambda n, contexto, c=cuenta:
                    self.comprobar_cuota(c, n, contexto))
                servicio.turno_pasada_servidor = self.turno_pasada
                servicio.max_pasadas_simultaneas_servidor = (
                    self.max_pasadas_simultaneas)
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
                servicio = Servicio(
                    repo, datos_dir=datos, modo_servidor=True,
                    cuenta_id=cuenta.id)
            except Exception:
                raise ErrorServidor(
                    "La base de datos de tu cuenta está dañada y no se "
                    "puede abrir. Puedes restaurar una copia de tu "
                    "cuenta desde la pantalla de la cuenta; el resto "
                    "de cuentas sigue igual.",
                    500,
                ) from None
            self._proteger(carpeta / "etlmaster.db")
            servicio.cuenta_duena = actor_cuenta(
                cuenta.id, cuenta.correo,
                (actual.rol if actual else cuenta.rol))
            servicio.comprobar_cuota_carga = lambda n, c=cuenta: self.comprobar_cuota(c, n)
            servicio.comprobar_cuota_pasada = (
                lambda n, contexto, c=cuenta:
                self.comprobar_cuota(c, n, contexto))
            servicio.turno_pasada_servidor = self.turno_pasada
            servicio.max_pasadas_simultaneas_servidor = (
                self.max_pasadas_simultaneas)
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
                    hilo = getattr(otro, "_hilo_programador", None)
                    if (
                        self._cuentas_en_uso.get(otro_id)
                        or self._copias_activas.get(otro_id)
                        or otro_id in self._cuentas_en_exclusiva
                        or getattr(otro, "_ejecuciones_en_curso", None)
                        or getattr(otro, "_programador_revisando", False)
                        # G3.1: desalojar paraba el programador de
                        # una cuenta activa y sus pasadas dejaban
                        # de correr sin ventana en silencio. La
                        # cota de caché cede ante un programador
                        # vivo: la caché puede crecer hasta las
                        # cuentas activas, declarado en config.
                        or (hilo is not None and hilo.is_alive())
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
        """Arranca el programador de cada cuenta activa, sin login.

        Una cuenta con la base dañada no bloquea a las demás: se
        salta y no cuenta como arrancada. Cuenta desactivada no
        entra (``todas_las_cuentas`` solo trae activas) y su
        programador no corre; si se desactiva después, la
        revalidación por pasada lo para antes de ejecutar.

        Además deja en marcha la vigilancia periódica del proceso
        servidor (G3.1 corrección 3): desactivar por panel descarta
        el servicio y reactivar por CLI solo toca la base, así que
        sin vigilancia la cuenta quedaba activa sin programador
        hasta que entrara la persona o reiniciara el servidor.
        """
        cuentas = self.todas_las_cuentas()
        arrancados = 0
        for cuenta in cuentas:
            try:
                self.servicio_de(cuenta)
                arrancados += 1
            except Exception:
                continue
        self._arrancar_vigilancia_programadores()
        return arrancados

    def revisar_programadores(self) -> int:
        """Reconcilia programadores con el estado guardado de cuentas.

        Toda cuenta activa sin servicio (o con el hilo parado) en
        este proceso arranca; toda cuenta desactivada con servicio
        ocioso lo pierde, y también el servicio ocioso de una
        cuenta que ya no consta (borrada fuera de este proceso:
        sin esto su hilo y su base quedaban vivos para siempre,
        G3.1 corrección 4). Así la vía cruzada panel→CLI y CLI→panel
        converge sola: reactivar por CLI tras desactivar por panel
        vuelve a correr sin login ni reinicio, y desactivar por
        CLI para el programador del servidor. No toca cuentas en
        exclusiva (restaurar/borrar), desactivándose, en uso, en
        copia ni ejecutando: la siguiente revisión lo recoge. Una
        base dañada se salta sin bloquear a las demás, igual que
        al arrancar todos. Sin programadores en este proceso
        (CLI local) no hace nada: la CLI no es el servidor.

        Returns:
            Cuentas activas cuyo programador se ha arrancado ahora.
        """
        if not self.iniciar_programadores:
            return 0
        with self._conectar() as conexion:
            filas = conexion.execute(
                "SELECT id, correo, rol, activa, cuota_mb "
                "FROM cuentas ORDER BY creado_en"
            ).fetchall()
        arrancados = 0
        for fila in filas:
            cuenta = Cuenta(
                id=fila["id"], correo=fila["correo"],
                rol=fila["rol"], activa=bool(fila["activa"]),
                cuota_mb=fila["cuota_mb"])
            servicio = self._servicios.get(cuenta.id)
            hilo = getattr(servicio, "_hilo_programador", None)
            if cuenta.activa:
                if hilo is not None and hilo.is_alive():
                    continue
                with self._cerrojo_cuentas:
                    if (
                        cuenta.id in self._cuentas_en_exclusiva
                        or cuenta.id in self._cuentas_desactivando
                        or cuenta.id in self._cuentas_arrancando
                    ):
                        continue
                    self._cuentas_arrancando.add(cuenta.id)
                try:
                    self.servicio_de(cuenta)
                    arrancados += 1
                except Exception:
                    continue
                finally:
                    with self._cerrojo_cuentas:
                        self._cuentas_arrancando.discard(cuenta.id)
            elif servicio is not None:
                # Releer antes de descartar: si se reactivó entre
                # la foto y aquí, manda lo guardado ahora. Si la
                # cuenta ya no consta o el correo es de otra
                # recreada, la siguiente revisión lo recoge en el
                # barrido de ausentes por id.
                actual = self.cuenta_por_correo(cuenta.correo)
                if actual is not None and actual.id == cuenta.id \
                        and actual.activa:
                    continue
                if actual is not None and actual.id == cuenta.id:
                    self._descartar_servicio_ocioso(
                        cuenta.id, servicio)
        # Servicios de cuentas que ya no constan: borrada la fila
        # fuera de este proceso (otro proceso con la misma raíz o
        # la base tocada a mano), iterar solo las cuentas que
        # constan dejaba su hilo, su base abierta y su hueco de
        # caché vivos para siempre. No ejecutaba (la revalidación
        # por id lo para), pero tampoco se reconciliaba.
        conocidos = {fila["id"] for fila in filas}
        for cuenta_id, servicio in list(self._servicios.items()):
            if cuenta_id in conocidos:
                continue
            # Releer por id antes de descartar: una cuenta
            # registrada tras la foto de arriba no consta en ella
            # y su servicio es legítimo.
            with self._conectar() as conexion:
                fila = conexion.execute(
                    "SELECT id FROM cuentas WHERE id = ?",
                    (cuenta_id,)).fetchone()
            if fila is not None:
                continue
            self._descartar_servicio_ocioso(cuenta_id, servicio)
        return arrancados

    def _descartar_servicio_ocioso(
            self, cuenta_id: str, servicio) -> None:
        """Descarta el servicio si la cuenta está ociosa de verdad.

        En uso, en copia, en exclusiva, desactivándose, arrancando
        o ejecutando no se toca: la siguiente revisión lo recoge.
        Solo se descarta el servicio comprobado; si otro lo ha
        sustituido en la caché, ese no es el que sobraba.
        """
        with self._cerrojo_cuentas:
            ocupada = (
                self._cuentas_en_uso.get(cuenta_id)
                or self._copias_activas.get(cuenta_id)
                or cuenta_id in self._cuentas_en_exclusiva
                or cuenta_id in self._cuentas_desactivando
                or cuenta_id in self._cuentas_arrancando)
        if ocupada or getattr(
                servicio, "_ejecuciones_en_curso", None) \
                or getattr(servicio, "_programador_revisando", False):
            return
        with self._cerrojo:
            if self._servicios.get(cuenta_id) is not servicio:
                return
            self._servicios.pop(cuenta_id, None)
        with contextlib.suppress(Exception):
            servicio.detener_programador()
            servicio.repo.cerrar()

    def _arrancar_vigilancia_programadores(self) -> None:
        """Hilo del servidor que revisa programadores periódicamente."""
        if not self.iniciar_programadores:
            return
        if self._hilo_vigilancia is not None \
                and self._hilo_vigilancia.is_alive():
            return
        self._detener_vigilancia.clear()

        def bucle() -> None:
            while not self._detener_vigilancia.wait(
                    self.intervalo_vigilancia_segundos):
                # Raíz desaparecida (datos borrados): no recrear
                # nada ni seguir sondeando un servidor que ya no
                # existe.
                if not self.raiz.is_dir():
                    return
                with contextlib.suppress(Exception):
                    self.revisar_programadores()

        self._hilo_vigilancia = threading.Thread(
            target=bucle, name="vigilancia-programadores-etlmaster",
            daemon=True)
        self._hilo_vigilancia.start()

    def detener_vigilancia_programadores(self) -> None:
        """Para la vigilancia periódica (cierre ordenado y tests)."""
        self._detener_vigilancia.set()
        hilo = self._hilo_vigilancia
        if hilo is not None and hilo.is_alive() \
                and hilo is not threading.current_thread():
            hilo.join(timeout=5)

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
        if not self._esperar_arranque_programador(cuenta.id):
            raise ErrorServidor(
                "Se está arrancando el programador de tu cuenta: "
                "espera a que termine y vuelve a pedir la copia. "
                "No se ha tocado nada.",
                409,
            )
        with self._cerrojo_cuentas:
            if cuenta.id in self._cuentas_en_exclusiva or cuenta.id in self._cuentas_desactivando or cuenta.id in self._cuentas_arrancando:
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
        if not self._esperar_arranque_programador(cuenta.id):
            raise ErrorServidor(
                "Se está arrancando el programador de esa cuenta: "
                f"espera a que termine para {que}la. "
                "No se ha tocado nada.",
                409,
            )
        with self._cerrojo_cuentas:
            if cuenta.id in self._cuentas_arrancando:
                raise ErrorServidor(
                    "Se está arrancando el programador de esa "
                    f"cuenta: espera a que termine para {que}la. "
                    "No se ha tocado nada.",
                    409,
                )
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

    def _carpeta_copias_cuenta(self, cuenta: Cuenta) -> Path:
        """Carpeta de automáticas/estado de la cuenta, fuera de la copia."""
        carpeta = self.carpeta_cuenta(cuenta.id) / "copias"
        copias_mod.asegurar_carpeta_copias(carpeta)
        return carpeta

    def estado_copia_cuenta(
        self, cuenta: Cuenta, *, automatica_si_toca: bool = True,
    ) -> dict:
        """Estado verdadero de la copia para Ajustes (G5-5/6/10).

        Al abrir la app la interfaz pide este estado y, si la
        última automática supera 24 h, se hace aquí sin bloquear
        el trabajo (la interfaz no espera a esta respuesta para
        seguir); con la aplicación cerrada no se promete nada.
        """
        if automatica_si_toca:
            self.copia_automatica_cuenta_si_toca(cuenta)
        return copias_mod.payload_estado(
            self._carpeta_copias_cuenta(cuenta),
            donde="en la carpeta de copias de tu cuenta, en el servidor")

    def copia_automatica_cuenta_si_toca(
        self, cuenta: Cuenta, ahora: datetime | None = None,
    ) -> dict:
        """Automática perezosa D7 de la cuenta, firmada en el registro."""
        momento = ahora or datetime.now(UTC)
        carpeta = self._carpeta_copias_cuenta(cuenta)
        if not copias_mod.toca_automatica(
                copias_mod.leer_estado(carpeta), momento):
            return {"hecha": False, "tocaba": False}

        def construir() -> bytes:
            with self._cuenta_para_copia(cuenta):
                return self._copia_cuenta_reservada(cuenta)

        def registrar(bien: bool, motivo: str) -> None:
            firmante = actor_cuenta(cuenta.id, cuenta.correo, cuenta.rol)
            if bien:
                self._hecho_registro_seguro(
                    "copia_hecha",
                    "Copia de seguridad automática hecha al abrir "
                    "ETLMaster (la anterior tenía más de 24 horas).",
                    firmante, objetivo=cuenta,
                    detalle={"automatica": True})
            else:
                self._hecho_registro_seguro(
                    "copia_hecha",
                    "La copia automática no se pudo hacer: " + motivo,
                    firmante, objetivo=cuenta, resultado="fallo",
                    detalle={"automatica": True, "motivo": motivo})

        return copias_mod.hacer_automatica_si_toca(
            carpeta, construir, momento, registrar=registrar)

    def copia_cuenta(
        self, cuenta: Cuenta,
        actor: ActorRegistro | None = None,
        descargada: bool = True,
    ) -> bytes:
        """Copia de la cuenta, sin mezclarse con restaurar/borrarla.

        F7 G2-7: hecha/descargada queda firmada en el registro;
        si la copia falla, queda el fallo y no un éxito fingido;
        si el registro falla tras hacerla, la copia no se pierde
        y el fallo se declara al listar el registro (G2-14).
        """
        firmante = actor or actor_cuenta(
            cuenta.id, cuenta.correo, cuenta.rol)
        try:
            with self._cuenta_para_copia(cuenta):
                datos = self._copia_cuenta_reservada(cuenta)
        except Exception as error:
            self._hecho_registro_seguro(
                "copia_descargada" if descargada else "copia_hecha",
                "La copia de seguridad no se pudo hacer: "
                + copias_mod.motivo_llano(error),
                firmante, objetivo=cuenta, resultado="fallo",
                detalle={"motivo": limpiar_texto_registro(
                    str(error), 300)})
            raise
        self._hecho_registro_seguro(
            "copia_descargada" if descargada else "copia_hecha",
            "Copia de seguridad hecha y descargada."
            if descargada else "Copia de seguridad hecha.",
            firmante, objetivo=cuenta)
        # Fecha verdadera para la tarjeta (G5-10), fuera de la
        # copia: restaurar una antigua no la hace retroceder.
        with contextlib.suppress(Exception):
            copias_mod.guardar_estado(
                self._carpeta_copias_cuenta(cuenta),
                {"ultima_manual": datetime.now(UTC).isoformat()})
        return datos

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
            # F6 G6: la copia es de la propia cuenta y lleva su
            # base entera, avisos incluidos (reglas, episodios,
            # registro y resúmenes de sus proyectos); restaurar
            # solo puede hacerlo la misma cuenta.
            # F7 G2: la copia lleva la base entera, registro de
            # proyectos incluido; accesos y administración viven
            # en el gestor y no retroceden al restaurar.
            "registro": {
                "viaja": True,
                "declaracion": (
                    "El registro de tus proyectos viaja en esta "
                    "copia y vuelve tal cual al restaurarla; los "
                    "accesos y la administración no retroceden."),
            },
            "avisos": {
                "viajan": True,
                "declaracion": (
                    "Los avisos de tus proyectos viajan en esta "
                    "copia de tu cuenta (reglas, episodios, "
                    "registro y resúmenes) y solo tu cuenta "
                    "puede restaurarla."),
            },
        }
        # Un solo camino con la copia local (copias.py): base
        # consistente, manifiesto con contenido y huellas, y
        # exclusión de llaves/R/paquetes/copias automáticas.
        return copias_mod.construir_zip_copia(
            carpeta / "etlmaster.db", carpeta / "datos",
            manifiesto, _excluido_de_copia)

    def restaurar_cuenta(
        self, cuenta: Cuenta, contenido: bytes, *, max_bytes: int,
        actor: ActorRegistro | None = None,
    ) -> dict:
        """Restaura una copia de la cuenta, una cada vez por cuenta.

        Dos restauraciones a la vez sobre la misma cuenta compartían
        la carpeta de staging (``.restaurando``) y la base anterior:
        una borraba el staging de la otra y el resultado podía ser
        una mezcla o un error. La segunda se rechaza en llano sin
        tocar nada; otra cuenta restaura en paralelo sin esperar.
        """
        firmante = actor or actor_cuenta(
            cuenta.id, cuenta.correo, cuenta.rol)
        try:
            with self._cuenta_en_exclusiva(cuenta, "restaurar"):
                actual = self.cuenta_por_correo(cuenta.correo)
                if actual is None or actual.id != cuenta.id:
                    # Restaurar sobre una cuenta borrada la recreaba zombi.
                    raise ErrorServidor(MENSAJE_ACCESO, 401)
                resultado = self._restaurar_cuenta_validada(
                    cuenta, contenido, max_bytes=max_bytes)
        except Exception as error:
            # F7 G2-7: restauración rechazada o fallida queda
            # como fallo con su porqué en llano, nunca como éxito.
            self._hecho_registro_seguro(
                "copia_restaurada",
                "La restauración no se ha hecho: "
                + copias_mod.motivo_llano(error),
                firmante, objetivo=cuenta, resultado="fallo",
                detalle={"motivo": limpiar_texto_registro(
                    str(error), 300)})
            raise
        # F7 G2-17: el hecho de la propia restauración queda al
        # terminar, en el registro central y dentro de la base
        # restaurada, sin inventar hechos posteriores a la copia.
        # Un solo instante y una clave de hecho compartida en las
        # dos escrituras: la vista de la cuenta lo cuenta una
        # sola vez, también en destino limpio; otra restauración
        # lleva otra clave y cuenta como otro hecho.
        texto = (
            "Copia de seguridad restaurada"
            + (f" (copia del {resultado.get('creada_en')})"
               if resultado.get("creada_en") else "")
            + f": {resultado.get('proyectos', 0)} proyecto(s).")
        momento = datetime.now(UTC)
        detalle = {"hecho_id": uuid.uuid4().hex}
        self._hecho_registro_seguro(
            "copia_restaurada", texto, firmante, objetivo=cuenta,
            fecha=momento, detalle=detalle)
        with contextlib.suppress(Exception):
            servicio = self.servicio_de(cuenta)
            with con_actor_registro(firmante):
                servicio._hecho_registro_seguro(
                    "copia_restaurada", texto, fecha=momento,
                    detalle=detalle)
        with contextlib.suppress(Exception):
            copias_mod.guardar_estado(
                self._carpeta_copias_cuenta(cuenta),
                {"ultima_restauracion": momento.isoformat()})
        resultado["reconectar"] = copias_mod.DECLARACION_RECONECTAR
        resultado["mensaje"] = (
            "Copia restaurada. " + copias_mod.DECLARACION_RECONECTAR)
        return resultado

    def probar_restauracion_cuenta(
        self, cuenta: Cuenta, contenido: bytes, *, max_bytes: int,
        actor: ActorRegistro | None = None,
    ) -> dict:
        """Prueba una copia sin tocar lo vivo y lo registra (G2-1/7).

        Camino mínimo del productor G5: la misma validación que
        restaurar, base abierta de verdad en temporal limpio con
        proyectos y paneles contados, temporal borrado. Éxito o
        fallo quedan firmados; la fecha para la tarjeta es G5.
        """
        firmante = actor or actor_cuenta(
            cuenta.id, cuenta.correo, cuenta.rol)
        try:
            resultado = probar_copia_contenido(
                contenido, max_bytes=max_bytes,
                correo_esperado=cuenta.correo, cuenta_id=cuenta.id)
        except Exception as error:
            self._hecho_registro_seguro(
                "copia_probada",
                "La prueba de restauración no ha pasado: "
                + copias_mod.motivo_llano(error),
                firmante, objetivo=cuenta, resultado="fallo",
                detalle={"motivo": limpiar_texto_registro(
                    str(error), 300)})
            raise
        self._hecho_registro_seguro(
            "copia_probada",
            "Restauración probada sin tocar lo vivo: la copia"
            + (f" del {resultado['creada_en']}"
               if resultado.get("creada_en") else "")
            + f" se abre con {resultado['proyectos']} "
            f"proyecto(s) y {resultado['paneles']} panel(es).",
            firmante, objetivo=cuenta)
        with contextlib.suppress(Exception):
            copias_mod.guardar_estado(
                self._carpeta_copias_cuenta(cuenta),
                {"ultima_prueba": datetime.now(UTC).isoformat()})
        return resultado

    @staticmethod
    def _abrir_copia_validada(
        contenido: bytes, *, max_bytes: int,
        correo_esperado: str | None, cuenta_id: str | None = None,
    ):
        """Abre y valida manifiesto y entradas, sin tocar nada vivo.

        La misma validación para restaurar y para probar la
        restauración (G2-1/7): tamaño, ZIP, rutas admitidas,
        manifiesto sin claves repetidas, formato y versión, y
        dueña de la copia (la cuenta, o «este equipo» en local).
        Devuelve (archivo, nombres, manifiesto, cuenta_recreada).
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
        except TextoNoSanoError as fallo:
            raise ErrorServidor(
                f"El manifiesto de la copia trae en «{fallo.ruta}» un "
                "texto con caracteres que no se pueden guardar (un "
                "carácter suelto o de control), así que no se puede "
                "restaurar; vuelve a hacer la copia desde el origen. "
                "No se ha tocado nada.",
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
        if correo_esperado is None:
            # Copia local: el manifiesto declara «este equipo» y
            # ninguna cuenta; una copia de cuenta no se prueba ni
            # se restaura como local.
            if (manifiesto.get("correo") != "este equipo"
                    or manifiesto.get("cuenta_id") is not None):
                raise ErrorServidor(
                    "Esta copia no es de este equipo (sin cuentas), "
                    "así que no se puede usar aquí.",
                    403,
                )
        elif manifiesto.get("correo") != correo_esperado:
            raise ErrorServidor(
                "Esta copia no pertenece a tu cuenta, así que no se puede restaurar aquí.",
                403,
            )
        # Mismo correo con otro id: la cuenta se borró y se recreó.
        # El correo es único, así que es la misma persona recuperando
        # su copia; exigir el id viejo hacía la copia inservible justo
        # en el caso para el que existe.
        cuenta_recreada = (
            cuenta_id is not None
            and manifiesto.get("cuenta_id") != cuenta_id)
        # Huellas del manifiesto (G5-2): si viajan, cada archivo
        # debe cuadrar antes de tocar nada vivo.
        motivo_huellas = copias_mod.verificar_huellas(archivo, manifiesto)
        if motivo_huellas:
            raise ErrorServidor(motivo_huellas, 422)
        return archivo, nombres, manifiesto, cuenta_recreada

    def _restaurar_cuenta_validada(
        self, cuenta: Cuenta, contenido: bytes, *, max_bytes: int
    ) -> dict:
        """Restaura una copia validada, solo de la propia cuenta.

        Valida manifiesto, cuenta dueña, entradas del ZIP (sin rutas
        que escapen ni bombas) y la base SQLite (integridad y tablas
        de ETLMaster) antes de tocar nada. Si algo falla a mitad, se
        vuelve a la base anterior.
        """
        archivo, nombres, manifiesto, cuenta_recreada = (
            self._abrir_copia_validada(
                contenido, max_bytes=max_bytes,
                correo_esperado=cuenta.correo, cuenta_id=cuenta.id))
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
            # Contenido declarado (G5-11): restaurar valida igual
            # que probar, entero y antes de tocar nada vivo.
            motivo = copias_mod.verificar_contenido_declarado(
                manifiesto, staging / "etlmaster.db",
                _archivos_datos_admitidos(nombres))
            if motivo:
                raise ErrorServidor(motivo, 422)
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
                        # Excepción G2-17: el detalle roto de un
                        # hecho del registro no rechaza la copia.
                        # Ese hecho ya se lee tolerante y se enseña
                        # como aviso en su hueco (G2-15); rechazar
                        # por él dejaba la copia entera inservible
                        # y el proyecto sin volver. Todo otro JSON
                        # roto sigue rechazando, como hasta ahora.
                        if (tabla, columna) == (
                                "registro", "detalle_json"):
                            continue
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
        sesion_inactividad_minutos=config.sesion_inactividad_minutos,
        max_servicios_cache=config.servidor_max_servicios,
        max_sesiones_por_cuenta=config.servidor_max_sesiones,
        max_pasadas_simultaneas=config.servidor_max_pasadas,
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
