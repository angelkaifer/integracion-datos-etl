"""Instancia única del programador local por base de datos (G3.2).

El programador de pasadas puede vivir en la aplicación abierta o en
el proceso en segundo plano (``etlmaster programador``), pero nunca
en los dos a la vez sobre la misma base: duplicaría pasadas. Quien
llega primero toma un cerrojo del sistema operativo sobre un archivo
y lo mantiene abierto toda su vida; si el proceso muere, también de
golpe, el SO libera el cerrojo. Nunca vale «el archivo existe =
bloqueado»: ese archivo quedaría huérfano tras un cierre brusco y
bloquearía para siempre. El archivo cerrojo no se borra al salir
(borrarlo y recrearlo rompería la exclusión en POSIX); queda junto a
la base, sin datos dentro.

Dónde vive, según la base (``database_url`` configurable):

- SQLite de archivo (el defecto local): ``<base>.programador.lock``
  junto al archivo de la base, con la ruta resuelta absoluta, para
  que la misma base por ruta relativa o absoluta sea el mismo
  cerrojo y dos bases en la misma carpeta tengan cerrojos distintos.
  La misma base escrita como URI ``file:`` de SQLite
  (``sqlite:///file:/ruta/base.db?uri=true``, también relativa y con
  parámetros como ``mode=ro``) resuelve a ese mismo archivo y al
  mismo cerrojo: cambiar la escritura de la URL no duplica
  programador. La unicidad es de la base, así que el cerrojo viaja
  con ella. Y un segundo cerrojo nombrado por el inode de la base en
  la misma carpeta: la misma base con otro nombre (enlace duro o
  renombrada en su carpeta) es la misma base y tampoco duplica
  programador.
- SQLite en memoria (``:memory:``, ``file::memory:?uri=true`` o
  ``mode=memory``): cada proceso tiene su propia base que nadie más
  ve; no hay pasada que duplicar entre procesos y no se crea
  cerrojo.
- Otra URL (Postgres…): archivo en la carpeta estable del usuario
  del sistema operativo (``~/.etlmaster``), nombrado por huella
  SHA-256 de la identidad normalizada de la base (dialecto, equipo,
  puerto y nombre de la base): ni el usuario ni la contraseña ni
  ningún parámetro de la URL entran en la huella ni se escriben, y
  la carpeta de datos configurada no mueve el cerrojo, así que la
  misma base remota con otra credencial o otra carpeta de datos en
  el mismo equipo y usuario sí se excluye. Límite declarado: el
  cerrojo es por equipo y usuario del sistema operativo; la misma
  base remota abierta desde otro equipo o desde otro usuario del
  sistema no se excluye entre ellos (la vía de «corre sin tu
  equipo» es el modo servidor, no esto).

Supuesto del modo local: disco local. Los cerrojos de archivo sobre
carpetas de red (SMB/NFS) no son fiables en general, igual que la
propia SQLite sobre red.
"""

import errno
import hashlib
import os
import re
import sys
from pathlib import Path
from typing import BinaryIO
from urllib.parse import unquote


class ErrorCerrojoProgramador(Exception):
    """No se pudo ni crear/abrir el archivo cerrojo (sin permiso…).

    Distinto de «ocupado»: sin poder crear el cerrojo no hay garantía
    de instancia única, y quien llama decide (el segundo plano se
    niega a arrancar; la aplicación abre sin programador propio).
    """


def _es_uri_sqlite(url) -> bool:
    """True si la URL SQLite es URI ``file:`` de verdad.

    Sin ``uri=true`` SQLite trata ``file:base.db`` como un nombre de
    archivo literal más, y es otra base distinta de ``base.db``: no
    se resuelve como URI lo que SQLite no abriría como URI.
    """
    base = url.database or ""
    if not base.startswith("file:"):
        return False
    return str(url.query.get("uri", "")).lower() in ("true", "1")


def _en_memoria_sqlite(url) -> bool:
    """True si la base SQLite vive solo en la memoria del proceso."""
    base = url.database
    if not base or base == ":memory:":
        return True
    if str(url.query.get("mode", "")).lower() == "memory":
        return True
    return _es_uri_sqlite(url) and base in (
        "file::memory:", "file::memory")


def _ruta_base_sqlite(database_url: str) -> Path | None:
    """Archivo de una base SQLite, o None si no es SQLite de archivo.

    La forma normal (``sqlite:////ruta/base.db``, relativa o
    absoluta) y la URI de SQLite (``sqlite:///file:/ruta/base.db``
    con ``uri=true``, también relativa, con autoridad vacía o
    ``localhost`` y con parámetros como ``mode=ro``) resuelven al
    mismo archivo: es la misma base y lleva el mismo cerrojo.
    """
    from sqlalchemy.engine.url import make_url

    try:
        url = make_url(database_url)
    except Exception:
        return None
    if url.get_backend_name() != "sqlite" or _en_memoria_sqlite(url):
        return None
    base = url.database
    if _es_uri_sqlite(url):
        camino = base[len("file:"):]
        if camino.startswith("//"):
            # Autoridad de la URI: vacía o localhost en la práctica;
            # el archivo es lo que va tras ella.
            resto = camino[2:]
            barra = resto.find("/")
            camino = resto[barra:] if barra >= 0 else ""
        # SQLite decodifica %XX una vez sobre lo que recibe; la
        # misma pasada aquí deja la ruta del archivo que se abre.
        camino = unquote(camino)
        if sys.platform == "win32" and re.match(r"/[A-Za-z]:/", camino):
            camino = camino[1:]
        if not camino:
            return None
        base = camino
    ruta_base = Path(base).expanduser()
    if not ruta_base.is_absolute():
        ruta_base = Path.cwd() / ruta_base
    return ruta_base.resolve()


def ruta_base_sqlite(database_url: str) -> Path | None:
    """Archivo de una base SQLite de archivo, o None si no lo es."""
    return _ruta_base_sqlite(database_url)


# Puerto por defecto de cada dialecto remoto conocido: la misma base
# escrita sin puerto y con su puerto por defecto es la misma base.
_PUERTOS_POR_DEFECTO = {
    "postgresql": 5432,
    "mysql": 3306,
    "mariadb": 3306,
    "mssql": 1433,
    "oracle": 1521,
}


def _identidad_remota(database_url: str) -> str:
    """Identidad normalizada de una base que no es archivo local.

    Dialecto, equipo, puerto y nombre de la base, sin usuario, sin
    contraseña y sin parámetros: la misma base remota con otra
    credencial es la misma base y lleva el mismo cerrojo, y ninguna
    credencial entra en la huella ni se escribe. El equipo se
    normaliza en minúsculas y los alias de este equipo
    (``localhost``, ``127.0.0.1``, ``::1``) cuentan como el mismo;
    un ``host``/``port`` declarado en los parámetros manda sobre el
    de la URL, porque es a donde de verdad se conecta.
    """
    from sqlalchemy.engine.url import make_url

    try:
        url = make_url(database_url)
    except Exception:
        # URL ilegible: que falle luego al abrir la base con su error
        # llano de siempre; aquí su huella no escribe la URL.
        return "ilegible\0" + hashlib.sha256(
            database_url.encode("utf-8")).hexdigest()
    dialecto = url.get_backend_name()
    equipo = str(url.query.get("host") or url.host or "").strip().lower()
    if equipo in ("localhost", "127.0.0.1", "::1", "[::1]"):
        equipo = "127.0.0.1"
    puerto = url.query.get("port") or url.port or _PUERTOS_POR_DEFECTO.get(
        dialecto, "")
    return "\0".join(
        (dialecto, equipo, str(puerto), url.database or ""))


def ruta_cerrojo_programador(
    database_url: str, datos_dir: str | Path | None = None
) -> Path | None:
    """Archivo cerrojo de una base, o None si no hace falta cerrojo.

    Args:
        database_url: URL de SQLAlchemy de la base local.
        datos_dir: carpeta de datos de la app. Ya no mueve el
            cerrojo de una base remota: si lo moviera, la misma base
            con otra carpeta de datos en el mismo equipo no se
            excluiría. Se acepta por compatibilidad y no se usa.

    Returns:
        Ruta del archivo cerrojo, o None para SQLite en memoria.
    """
    from sqlalchemy.engine.url import make_url

    try:
        url = make_url(database_url)
    except Exception:
        url = None
    if url is not None and url.get_backend_name() == "sqlite":
        if _en_memoria_sqlite(url):
            return None
        ruta_base = _ruta_base_sqlite(database_url)
        if ruta_base is not None:
            return ruta_base.with_name(
                ruta_base.name + ".programador.lock")
    # Base remota (o URL ilegible): cerrojo en sitio estable por
    # equipo y usuario del sistema, con independencia de la carpeta
    # de datos configurada y de la credencial usada.
    carpeta = Path.home() / ".etlmaster"
    huella = hashlib.sha256(
        _identidad_remota(database_url).encode("utf-8")).hexdigest()[:16]
    return carpeta / f"programador-{huella}.lock"


def _rutas_cerrojo(
    database_url: str, datos_dir: str | Path | None
) -> list[Path] | None:
    """Archivos cerrojo a tomar todos, o None si no hace falta.

    En SQLite de archivo son dos: el de la ruta y el del inode de la
    base, para que la misma base con otro nombre en la misma carpeta
    (enlace duro, renombrada) tampoco duplique programador. La base
    se crea vacía si aún no existe (SQLite la trata como base vacía)
    para poder nombrar su inode antes de abrirla.
    """
    ruta = ruta_cerrojo_programador(database_url, datos_dir)
    if ruta is None:
        return None
    rutas = [ruta]
    ruta_base = _ruta_base_sqlite(database_url)
    if ruta_base is not None:
        try:
            ruta_base.parent.mkdir(parents=True, exist_ok=True)
            # Solo lectura declarada en la URL: no se crea nada;
            # abrir la base fallará con su error de siempre.
            if not ruta_base.exists() and \
                    "mode=ro" not in database_url and \
                    "immutable=1" not in database_url:
                ruta_base.touch()
            if ruta_base.exists():
                datos = ruta_base.stat()
                rutas.append(ruta_base.parent / (
                    f".etlmaster-programador-{datos.st_dev}-"
                    f"{datos.st_ino}.lock"))
        except OSError as error:
            raise ErrorCerrojoProgramador(
                "No se ha podido preparar el cerrojo del programador "
                f"junto a la base ({ruta_base}): sin él no se puede "
                "garantizar que no haya dos programadores a la vez "
                "sobre la misma base. Revisa la ruta de la base y el "
                "permiso de escritura de esa carpeta."
            ) from error
    return rutas
class CerrojoProgramador:
    """Cerrojo del SO tomado; soltarlo lo libera para el siguiente.

    Se mantienen los archivos abiertos mientras viva el proceso:
    cerrar los descriptores (o morir el proceso) libera el cerrojo.
    En POSIX no se vuelve a abrir la misma ruta en este proceso,
    porque cerrar cualquier descriptor de ese archivo soltaría el
    flock.
    """

    def __init__(
        self, ruta: Path | None, archivos: list[BinaryIO] | None = None
    ) -> None:
        self.ruta = ruta
        self._archivos = archivos or []

    @property
    def tomado(self) -> bool:
        """True si este proceso es el dueño del programador."""
        return bool(self._archivos) or self.ruta is None

    def liberar(self) -> None:
        """Suelta el cerrojo; los archivos quedan, vacíos, para el próximo."""
        archivos, self._archivos = self._archivos, []
        for archivo in archivos:
            try:
                if sys.platform == "win32":
                    import msvcrt

                    archivo.seek(0)
                    msvcrt.locking(archivo.fileno(), msvcrt.LK_UNLCK, 1)
                # En POSIX cerrar el descriptor suelta el flock.
            except OSError:
                pass
            finally:
                archivo.close()

    def __enter__(self) -> "CerrojoProgramador":
        return self

    def __exit__(self, *exc: object) -> None:
        self.liberar()


def _bloquear_archivo(ruta: Path) -> BinaryIO | None:
    """Bloquea un archivo cerrojo sin esperar; None si está ocupado."""
    try:
        ruta.parent.mkdir(parents=True, exist_ok=True)
        # El descriptor vive lo que vive el cerrojo: sin context
        # manager, que lo cerraría y soltaría el bloqueo.
        archivo = open(ruta, "a+b")  # noqa: SIM115
    except OSError as error:
        raise ErrorCerrojoProgramador(
            "No se ha podido crear el archivo cerrojo del programador "
            f"({ruta}): sin él no se puede garantizar que no haya dos "
            "programadores a la vez sobre la misma base. Revisa el "
            "permiso de escritura de esa carpeta."
        ) from error
    try:
        # Un byte presente para que Windows pueda bloquear el rango
        # [0, 1) también en un archivo recién creado. Si ya existe
        # no se escribe nada: el dueño puede tener ese byte bloqueado
        # y en Windows el bloqueo es obligatorio.
        archivo.seek(0, os.SEEK_END)
        if archivo.tell() == 0:
            archivo.write(b"\0")
            archivo.flush()
        if sys.platform == "win32":
            import msvcrt

            archivo.seek(0)
            msvcrt.locking(archivo.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(archivo.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as error:
        archivo.close()
        if error.errno in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
            # Ocupado: otro proceso tiene el programador de esta base.
            return None
        raise ErrorCerrojoProgramador(
            "El sistema no ha podido bloquear el archivo cerrojo del "
            f"programador ({ruta}): sin ese bloqueo no se puede "
            "garantizar que no haya dos programadores a la vez sobre "
            "la misma base. Si la base está en una carpeta de red, "
            "muévela a un disco local de este equipo."
        ) from error
    return archivo


def intentar_cerrojo_programador(
    database_url: str, datos_dir: str | Path | None = None
) -> CerrojoProgramador | None:
    """Intenta tomar el cerrojo del programador sin esperar.

    Args:
        database_url: URL de SQLAlchemy de la base local.
        datos_dir: carpeta de datos, para bases no SQLite de archivo.

    Returns:
        El cerrojo tomado (hay que mantenerlo vivo y liberarlo al
        salir), o None si otro proceso ya tiene el programador de
        esta base en marcha.

    Raises:
        ErrorCerrojoProgramador: si el archivo cerrojo no se puede
            crear o abrir; sin cerrojo no hay unicidad garantizada.
    """
    rutas = _rutas_cerrojo(database_url, datos_dir)
    if rutas is None:
        # Base en memoria: nadie más la ve, nada que duplicar.
        return CerrojoProgramador(None)
    archivos: list[BinaryIO] = []
    try:
        for ruta in rutas:
            archivo = _bloquear_archivo(ruta)
            if archivo is None:
                # Ocupado: se suelta lo tomado y no se toca nada más.
                CerrojoProgramador(rutas[0], archivos).liberar()
                return None
            archivos.append(archivo)
    except BaseException:
        CerrojoProgramador(rutas[0], archivos).liberar()
        raise
    return CerrojoProgramador(rutas[0], archivos)
