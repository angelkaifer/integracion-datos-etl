"""Copias de seguridad: estado, automática perezosa y manifiesto (F7 G5).

Pieza compartida por la copia local («este equipo») y la de cuenta
(servidor): un solo camino para construir el ZIP, declarar su
contenido con huellas, guardar las fechas verdaderas de la tarjeta
(última manual, última automática, última restauración probada) y
hacer la copia automática perezosa de D7 A —al abrir la app, si la
última automática tiene más de 24 h, sin bloquear el trabajo y sin
prometer nada con la aplicación cerrada— con retención de las 7
últimas y una por semana hasta 4, permisos 0600/0700 donde el
sistema los respeta (D10 A) y sin cifrar, declarado en llano.

El estado vive fuera de la copia (carpeta ``copias/`` excluida del
ZIP y preservada al restaurar): restaurar una copia antigua no
borra la fecha de la última prueba ni resucita una automática que
no se hizo. Una copia que no se escribió entera nunca se marca
como hecha: se escribe a temporal y se renombra al terminar.
"""

import contextlib
import hashlib
import io
import json
import os
import re
import sqlite3
import tempfile
import threading
import zipfile
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Callable

# D7 A: automática si la última tiene más de 24 h; retención 7 + 4.
HORAS_ENTRE_AUTOMATICAS = 24
RETENCION_AUTOMATICAS = 7
RETENCION_SEMANALES = 4
NOMBRE_ESTADO = "estado-copia.json"
_PATRON_AUTOMATICA = re.compile(
    r"^copia-automatica-(\d{8})-(\d{6})(?:-\d+)?\.zip$")

AVISO_SIN_CIFRAR = (
    "La copia no va cifrada: lleva tus proyectos y tus datos, "
    "incluidas personas si las hay. Guárdala como una llave, en "
    "un sitio solo tuyo. No lleva llaves guardadas de fuentes ni "
    "la conexión de Google: al restaurarla habrá que volver a "
    "conectar Google y volver a meter cada llave guardada en "
    "Ajustes, «Llaves de fuentes».")
DECLARACION_CERRADA = (
    "La copia automática se hace al abrir ETLMaster si la última "
    "tiene más de 24 horas; con la aplicación cerrada no se "
    "hacen copias.")
DECLARACION_RETENCION = (
    "Se conservan las 7 copias automáticas más recientes y una "
    "por semana hasta 4 más antiguas. Las que descargues a mano "
    "no se borran nunca desde aquí.")
DECLARACION_RECONECTAR = (
    "La copia no llevaba llaves: si usabas Google Sheets, "
    "vuelve a conectarlo, y vuelve a meter cada llave guardada "
    "de tus fuentes en Ajustes, «Llaves de fuentes», porque las "
    "llaves no viajan en la copia; hasta entonces la pasada "
    "automática avisará de que faltan, sin pisar las últimas "
    "cifras. El panel sigue igual sin ellas.")


def declaracion_permisos() -> str:
    """Qué garantizan los permisos en este sistema, sin prometer de más."""
    if os.name == "nt":
        return (
            "En Windows la copia queda protegida por tu usuario "
            "del equipo; ETLMaster no puede prometer que solo "
            "tu usuario pueda leerla como en Linux o macOS, y "
            "la copia no va cifrada. Si el equipo se comparte, "
            "usa cuentas.")
    return (
        "Las copias automáticas y su carpeta quedan solo "
        "para tu usuario del equipo. La copia no "
        "va cifrada: quien entre con tu usuario del equipo "
        "puede leerla.")


def proteger(ruta: Path) -> None:
    """Permisos solo para el dueño donde el sistema los respeta (D10)."""
    if os.name != "nt":
        with contextlib.suppress(OSError):
            ruta.chmod(0o700 if ruta.is_dir() else 0o600)


def asegurar_carpeta_copias(carpeta: Path) -> Path:
    """Crea la carpeta de copias con permisos mínimos y la devuelve.

    Si no se puede crear —en su sitio hay un archivo, la carpeta
    está en solo lectura o sin permiso— no se lanza aquí: la
    imposibilidad se declara en llano al intentar escribir la
    copia o su estado y en la tarjeta (matriz G5-18), en vez de
    tumbar el estado con un error genérico.
    """
    with contextlib.suppress(OSError):
        carpeta.mkdir(parents=True, exist_ok=True)
    proteger(carpeta)
    return carpeta


# -- Estado de la tarjeta: fechas verdaderas, fuera de la copia -------

# Último fallo declarado por carpeta, también en memoria del
# proceso: el estado vive dentro de la carpeta de copias y, si esa
# carpeta es justo la que no deja escribir (solo lectura, disco
# lleno, sin permiso o sustituida por un archivo), el fallo no se
# puede apuntar en disco; sin esta memoria la tarjeta devolvería
# «sin fallo» y fingiría que no pasa nada (matriz G5-18). Cada
# apertura reintenta la automática y refresca o limpia el fallo;
# la memoria no sustituye al estado guardado.
_fallos_en_memoria: dict[str, dict] = {}
_cerrojo_fallos = threading.Lock()


def _clave_carpeta(carpeta: Path) -> str:
    return str(carpeta.resolve()) if carpeta.exists() else str(carpeta)


def _fallo_en_memoria(carpeta: Path) -> dict:
    with _cerrojo_fallos:
        return dict(_fallos_en_memoria.get(_clave_carpeta(carpeta), {}))


def _apuntar_fallo_en_memoria(carpeta: Path, cambios: dict) -> None:
    with _cerrojo_fallos:
        actual = _fallos_en_memoria.setdefault(_clave_carpeta(carpeta), {})
        for clave, valor in cambios.items():
            if valor is None:
                actual.pop(clave, None)
            else:
                actual[clave] = valor


def leer_estado(carpeta: Path) -> dict:
    """Estado guardado; vacío si no hay o no se entiende (nada inventado)."""
    ruta = carpeta / NOMBRE_ESTADO
    try:
        datos = json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return datos if isinstance(datos, dict) else {}


def _fecha_estado(valor: Any) -> datetime | None:
    if not isinstance(valor, str) or not valor:
        return None
    try:
        fecha = datetime.fromisoformat(valor)
    except ValueError:
        return None
    if fecha.tzinfo is None:
        fecha = fecha.replace(tzinfo=UTC)
    return fecha.astimezone(UTC)


def guardar_estado(carpeta: Path, cambios: dict) -> dict:
    """Actualiza el estado atómicamente (temporal + renombrar, 0600).

    Si no se puede guardar, se declara en el propio retorno con
    ``fallo_estado`` en vez de fingir la fecha: la copia hecha no
    se pierde por no poder apuntar su fecha.
    """
    asegurar_carpeta_copias(carpeta)
    estado = leer_estado(carpeta)
    estado.update(cambios)
    # Un fallo de estado anterior no se queda pegado en el archivo
    # cuando esta vez sí se puede guardar.
    estado.pop("fallo_estado", None)
    ruta = carpeta / NOMBRE_ESTADO
    temporal = carpeta / f".estado-copia-{os.getpid()}.tmp"
    try:
        temporal.write_text(
            json.dumps(estado, ensure_ascii=False, indent=2),
            encoding="utf-8")
        proteger(temporal)
        os.replace(temporal, ruta)
        proteger(ruta)
    except OSError as error:
        with contextlib.suppress(OSError):
            temporal.unlink(missing_ok=True)
        estado["fallo_estado"] = (
            "No se ha podido apuntar la fecha de la copia: "
            + motivo_llano(error))
        _apuntar_fallo_en_memoria(
            carpeta, {"fallo_estado": estado["fallo_estado"]})
        return estado
    _apuntar_fallo_en_memoria(carpeta, {"fallo_estado": None})
    return estado


# Causas que Carmen puede entender, con sus palabras. El disco
# lleno al construir el ZIP no llega como OSError(28): la API de
# copia de SQLite lanza sqlite3.OperationalError «database or disk
# is full» (re-QA 0.11.195 P18), y clasificar solo por errno dejaba
# pasar ese inglés crudo a la tarjeta y al registro. Se clasifica
# por errno, código SQLite, SQLSTATE y texto conocido, recorriendo
# la cadena de causas; el error técnico no clasificado se declara
# en llano genérico, nunca con su texto.
_CAUSAS_LLANAS = (
    ("no queda espacio en el disco; libera espacio y vuelve a "
     "intentarlo.",
     (28, 122), (13,),
     ("database or disk is full", "no space left on device",
      "disk full", "could not extend file", "disk quota exceeded")),
    ("la carpeta de copias está en solo lectura y no deja escribir.",
     (30,), (8,),
     ("readonly database", "attempt to write a readonly",
      "read-only file system")),
    ("la carpeta de copias no deja escribir: falta permiso.",
     (13, 1), (),
     ("permission denied", "operation not permitted")),
    ("la carpeta de copias no se puede usar como carpeta; revisa "
     "que en su sitio no haya otra cosa.",
     (20, 21, 2), (),
     ("not a directory", "is a directory", "no such file or directory")),
    ("la copia es demasiado grande para este sistema.",
     (27,), (18,),
     ("file too large",)),
    ("la base de datos estaba ocupada en ese momento; se "
     "reintentará al volver a abrir ETLMaster.",
     (), (5, 6),
     ("database is locked", "database table is locked")),
    ("no se ha podido leer la base de datos para copiarla.",
     (), (11, 26),
     ("database disk image is malformed", "file is not a database")),
)


def _causa_llana(texto: str) -> str | None:
    texto = texto.lower()
    for motivo, _errnos, _codigos, marcas in _CAUSAS_LLANAS:
        if any(marca in texto for marca in marcas):
            return motivo
    return None


def _con_punto(texto: str) -> str:
    texto = texto.strip()
    if texto and texto[-1] not in ".!?…":
        texto += "."
    return texto


def motivo_llano(error: BaseException) -> str:
    """Motivo de fallo en llano, sin errno ni rutas del equipo.

    Una sola pieza para la automática, la manual, probar y
    restaurar, en local y en cuenta (matriz G5-18/19): cada causa
    conocida se dice con palabras de Carmen y termina en punto;
    solo un ``ValueError`` ya llano de negocio se conserva tal
    cual (limpio de errno y rutas).
    """
    vistos: set[int] = set()
    actual: BaseException | None = error
    while actual is not None and id(actual) not in vistos:
        vistos.add(id(actual))
        errno = getattr(actual, "errno", None)
        codigo_sqlite = getattr(actual, "sqlite_errorcode", None)
        if isinstance(codigo_sqlite, int):
            codigo_sqlite &= 0xFF  # código extendido -> primario
        if (getattr(actual, "sqlstate", None) == "53100"
                or getattr(actual, "pgcode", None) == "53100"):
            return _CAUSAS_LLANAS[0][0]
        for motivo, errnos, codigos, _marcas in _CAUSAS_LLANAS:
            if errno in errnos or codigo_sqlite in codigos:
                return motivo
        causa = _causa_llana(str(actual))
        if causa is not None:
            return causa
        siguiente = (getattr(actual, "orig", None)
                     or actual.__cause__ or actual.__context__)
        actual = siguiente if isinstance(siguiente, BaseException) else None
    if isinstance(error, ValueError) and not isinstance(
            error, sqlite3.Error):
        texto = str(error)
        # Sin rutas ni errno: la línea del registro y la tarjeta
        # no enseñan dónde vive cada archivo (matriz G5-19).
        texto = re.sub(r"\[Errno \d+\]\s*", "", texto)
        texto = re.sub(
            r"(/[^\s'\"]+|[A-Za-z]:\\[^\s'\"]+)", "la carpeta", texto)
        return _con_punto(texto[:300]) or "motivo no conocido."
    return "el sistema no ha dejado escribir la copia."


def motivo_guardado_llano(motivo: str) -> str:
    """Sanea al leer un motivo guardado por una versión anterior.

    Un fallo apuntado por 0.11.195 puede llevar el inglés crudo de
    SQLite; la tarjeta no debe seguir enseñándolo tras actualizar.
    Lo ya llano se conserva, con su punto final.
    """
    causa = _causa_llana(motivo)
    if causa is not None:
        # «No se ha podido apuntar la fecha…: <inglés crudo>»
        # conserva su principio llano y traduce solo la causa.
        principio, separador, _resto = motivo.rpartition(": ")
        if separador and _causa_llana(principio) is None:
            return f"{principio}: {causa}"
        return causa
    return _con_punto(motivo) or "motivo no conocido."


def automaticas(carpeta: Path) -> list[Path]:
    """Copias automáticas guardadas, la más reciente primero."""
    if not carpeta.is_dir():
        return []
    encontradas = [
        ruta for ruta in carpeta.iterdir()
        if ruta.is_file() and not ruta.is_symlink()
        and _PATRON_AUTOMATICA.match(ruta.name)]
    return sorted(
        encontradas,
        key=lambda ruta: (ruta.stat().st_mtime, ruta.name),
        reverse=True)


def _semana_iso(ruta: Path) -> tuple[int, int]:
    momento = datetime.fromtimestamp(ruta.stat().st_mtime, tz=UTC)
    iso = momento.isocalendar()
    return iso[0], iso[1]


def podar_automaticas(carpeta: Path) -> list[str]:
    """Retención D7: 7 últimas + una por semana hasta 4. Devuelve podadas.

    Nunca poda la última buena (está entre las 7) ni toca archivos
    que no sean automáticas de ETLMaster: lo descargado a mano y
    cualquier otro archivo de la carpeta se quedan.
    """
    todas = automaticas(carpeta)
    conservar = {ruta.name for ruta in todas[:RETENCION_AUTOMATICAS]}
    semanas: set[tuple[int, int]] = set()
    semanales = 0
    for ruta in todas[RETENCION_AUTOMATICAS:]:
        semana = _semana_iso(ruta)
        if semana in semanas or semanales >= RETENCION_SEMANALES:
            continue
        semanas.add(semana)
        semanales += 1
        conservar.add(ruta.name)
    podadas = []
    for ruta in todas:
        if ruta.name not in conservar:
            with contextlib.suppress(OSError):
                ruta.unlink()
                podadas.append(ruta.name)
    return podadas


# Cerrojo por carpeta: dos aperturas a la vez no hacen dos
# automáticas ni se pisan el estado.
_cerrojos: dict[str, threading.Lock] = {}
_cerrojo_cerrojos = threading.Lock()


def _cerrojo_de(carpeta: Path) -> threading.Lock:
    with _cerrojo_cerrojos:
        return _cerrojos.setdefault(_clave_carpeta(carpeta), threading.Lock())


def toca_automatica(estado: dict, ahora: datetime) -> bool:
    """True si no hay automática o la última supera las 24 h (D7)."""
    ultima = _fecha_estado(estado.get("ultima_automatica"))
    if ultima is None:
        return True
    return ahora - ultima > timedelta(hours=HORAS_ENTRE_AUTOMATICAS)


def hacer_automatica_si_toca(
    carpeta: Path,
    construir_zip: Callable[[], bytes],
    ahora: datetime,
    *,
    registrar: Callable[[bool, str], None] | None = None,
) -> dict:
    """Copia automática perezosa: solo si toca, entera o declarada.

    ``construir_zip`` construye la copia consistente (API de copia
    SQLite en quien llama); aquí se escribe a temporal 0600, se
    renombra al terminar, se poda según retención y se apunta la
    fecha. Si algo falla —disco lleno, carpeta sin permiso— no se
    marca ninguna copia como hecha: queda el fallo con su motivo
    llano y la fecha de la última buena (matriz G5-18).
    """
    with _cerrojo_de(carpeta):
        estado = leer_estado(carpeta)
        if not toca_automatica(estado, ahora):
            return {"hecha": False, "tocaba": False, "estado": estado}
        try:
            asegurar_carpeta_copias(carpeta)
            datos = construir_zip()
            marca = ahora.astimezone(UTC).strftime("%Y%m%d-%H%M%S")
            destino = carpeta / f"copia-automatica-{marca}.zip"
            sufijo = 1
            while destino.exists():
                sufijo += 1
                destino = carpeta / f"copia-automatica-{marca}-{sufijo}.zip"
            temporal = carpeta / f".copia-automatica-{os.getpid()}.tmp"
            try:
                with temporal.open("wb") as salida:
                    salida.write(datos)
                    salida.flush()
                    os.fsync(salida.fileno())
                proteger(temporal)
                os.replace(temporal, destino)
                proteger(destino)
            except BaseException:
                with contextlib.suppress(OSError):
                    temporal.unlink(missing_ok=True)
                raise
            podar_automaticas(carpeta)
        except Exception as error:  # noqa: BLE001 - se declara, no se finge
            motivo = motivo_llano(error)
            fallo = {
                "fecha": ahora.astimezone(UTC).isoformat(),
                "motivo": motivo,
            }
            # Sin repetir hechos: el mismo fallo en cada apertura
            # no añade una línea idéntica al registro cada vez; la
            # fecha de la tarjeta sí se actualiza a este intento.
            # Motivo distinto, hecho nuevo.
            previo = (
                _fallo_en_memoria(carpeta).get("ultimo_fallo_automatica")
                or estado.get("ultimo_fallo_automatica"))
            ya_registrado = (
                isinstance(previo, dict)
                and previo.get("motivo") == motivo)
            estado = guardar_estado(carpeta, {
                "ultimo_fallo_automatica": fallo})
            # Si la carpeta que falla no deja apuntar el estado,
            # el fallo queda en memoria para la tarjeta de esta
            # apertura (payload_estado lo declara igual).
            _apuntar_fallo_en_memoria(
                carpeta, {"ultimo_fallo_automatica": fallo})
            estado["ultimo_fallo_automatica"] = fallo
            if registrar is not None and not ya_registrado:
                registrar(False, motivo)
            return {"hecha": False, "tocaba": True,
                    "fallo": motivo, "estado": estado}
        _apuntar_fallo_en_memoria(
            carpeta, {"ultimo_fallo_automatica": None})
        estado = guardar_estado(carpeta, {
            "ultima_automatica": ahora.astimezone(UTC).isoformat(),
            "ultimo_fallo_automatica": None,
        })
        if registrar is not None:
            registrar(True, "")
        return {"hecha": True, "tocaba": True, "estado": estado}


def payload_estado(
    carpeta: Path, *, donde: str, ahora: datetime | None = None,
) -> dict:
    """Estado verdadero para la tarjeta de Ajustes (G5-6/10, G6 compone).

    Fechas tal cual se guardaron; sin copia o sin prueba se dice
    «todavía ninguna», nunca una fecha inventada. El sitio se
    declara en llano sin enseñar rutas del equipo.
    """
    estado = leer_estado(carpeta)
    guardadas = automaticas(carpeta)
    ocupados = sum(ruta.stat().st_size for ruta in guardadas)

    def fecha(clave: str) -> str | None:
        momento = _fecha_estado(estado.get(clave))
        return momento.isoformat() if momento else None

    ultima_manual = fecha("ultima_manual")
    ultima_automatica = fecha("ultima_automatica")
    ultima_prueba = fecha("ultima_prueba")
    # El fallo guardado y el de memoria (cuando la carpeta que
    # falla no dejó apuntarlo): manda el más reciente, para que la
    # tarjeta declare el fallo de esta apertura con su motivo
    # llano y la fecha de la última buena de arriba (G5-18).
    en_memoria = _fallo_en_memoria(carpeta)
    candidatos = [
        candidato for candidato in (
            estado.get("ultimo_fallo_automatica"),
            en_memoria.get("ultimo_fallo_automatica"))
        if isinstance(candidato, dict) and candidato.get("motivo")]
    fallo = max(
        candidatos,
        key=lambda candidato: (
            _fecha_estado(candidato.get("fecha"))
            or datetime.min.replace(tzinfo=UTC)),
        default=None)
    if fallo is not None:
        # Motivo apuntado por una versión anterior (0.11.195
        # guardaba el inglés crudo de SQLite): se sanea al leer,
        # sin reescribir el estado ni inventar nada.
        fallo = {**fallo,
                 "motivo": motivo_guardado_llano(str(fallo["motivo"]))}
    fallo_estado = (
        en_memoria.get("fallo_estado") or estado.get("fallo_estado"))
    if isinstance(fallo_estado, str) and fallo_estado:
        fallo_estado = motivo_guardado_llano(fallo_estado)
    if fallo is None and carpeta.exists() and not carpeta.is_dir():
        # Carpeta sustituida por un archivo y aún sin intento en
        # esta apertura: se declara en llano, sin fecha inventada.
        fallo_estado = fallo_estado or (
            "La carpeta de copias no se puede usar como carpeta; "
            "revisa que en su sitio no haya otra cosa. La copia "
            "automática no se puede hacer hasta arreglarlo.")
    return {
        "ultima_copia_manual": ultima_manual,
        "ultima_copia_manual_texto": (
            ultima_manual or "todavía ninguna"),
        "ultima_copia_automatica": ultima_automatica,
        "ultima_copia_automatica_texto": (
            ultima_automatica or "todavía ninguna"),
        "ultima_restauracion_probada": ultima_prueba,
        "ultima_restauracion_probada_texto": (
            ultima_prueba or "todavía ninguna"),
        "ultima_restauracion": fecha("ultima_restauracion"),
        "automaticas_guardadas": len(guardadas),
        "automaticas_bytes": ocupados,
        "automaticas_sitio": donde,
        "retencion": DECLARACION_RETENCION,
        "automatica_declaracion": DECLARACION_CERRADA,
        "sin_cifrar": AVISO_SIN_CIFRAR,
        "permisos": declaracion_permisos(),
        "reconectar": DECLARACION_RECONECTAR,
        "ultimo_fallo_automatica": fallo,
        "fallo_estado": fallo_estado,
    }


# -- Construcción del ZIP con manifiesto, contenido y huellas ---------

_TABLAS_CONTENIDO = {
    "proyectos": "proyectos",
    "fuentes": "fuentes",
    "cargas": "cargas",
    "salidas": "salidas",
    "informes": "informes",
    "paneles": "dashboard_paneles",
    "versiones_panel": "dashboard_versiones",
    "fotos_historicas": "dashboard_fotos_panel",
    "marcas_personales": "dashboard_marcas_personales",
    "registro": "registro",
    "piezas_banco": "analisis_piezas",
}


def contenido_de_base(ruta_base: Path) -> dict:
    """Cuentas declaradas del manifiesto, leídas de la base copiada."""
    contenido: dict[str, int] = {}
    conexion = sqlite3.connect(f"file:{ruta_base}?mode=ro", uri=True)
    try:
        tablas = {
            fila[0] for fila in conexion.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'")}
        for clave, tabla in _TABLAS_CONTENIDO.items():
            contenido[clave] = (
                int(conexion.execute(
                    f'SELECT COUNT(*) FROM "{tabla}"').fetchone()[0])
                if tabla in tablas else 0)
    finally:
        conexion.close()
    return contenido


def verificar_contenido_declarado(
    manifiesto: dict, ruta_base: Path, archivos_datos: int,
) -> str | None:
    """None si lo declarado cuadra; motivo llano si la copia miente.

    Una sola validación para probar y para restaurar (local y
    cuenta), antes de tocar nada vivo: si el manifiesto declara su
    contenido, cada cuenta debe cuadrar con la base abierta de
    verdad y con los archivos de datos admitidos que trae el ZIP.
    Una copia antigua sin contenido declarado se acepta como hasta
    ahora; un contenido que no es un objeto de cuentas enteras no
    negativas es una copia dañada, no un detalle que ignorar.
    """
    declarado = manifiesto.get("contenido")
    if declarado is None:
        return None
    mensaje = (
        "La copia está dañada: lo que abre no cuadra con el "
        "contenido que su manifiesto declara. No se ha tocado nada.")
    if not isinstance(declarado, dict):
        return mensaje
    real = contenido_de_base(ruta_base)
    real["archivos_datos"] = archivos_datos
    for clave, valor in declarado.items():
        if (isinstance(valor, bool) or not isinstance(valor, int)
                or valor < 0 or real.get(clave) != valor):
            return mensaje
    return None


def construir_zip_copia(
    ruta_base: Path,
    datos_dir: Path | None,
    manifiesto: dict,
    excluido: Callable[[Path], bool],
) -> bytes:
    """ZIP consistente: base por API de copia SQLite + datos admitidos.

    El manifiesto declara formato, versión, fecha, cuenta o «este
    equipo», contenido con cuentas y la huella SHA-256 de cada
    archivo que viaja (menos el propio manifiesto), para comprobar
    al probar/restaurar que nada se ha dañado por el camino. No
    viajan llaves: quien llama excluye token de Google, R,
    paquetes, temporales, instaladores y la carpeta de copias.
    """
    entradas: list[tuple[str, bytes]] = []
    with tempfile.TemporaryDirectory(
            prefix="etlmaster-copia-") as temporal:
        destino_ruta = Path(temporal) / "etlmaster.db"
        origen = sqlite3.connect(f"file:{ruta_base}?mode=ro", uri=True)
        destino = sqlite3.connect(destino_ruta)
        try:
            origen.backup(destino)
        finally:
            destino.close()
            origen.close()
        contenido = contenido_de_base(destino_ruta)
        entradas.append(("etlmaster.db", destino_ruta.read_bytes()))
    archivos_datos = 0
    if (datos_dir is not None and datos_dir.is_dir()
            and not datos_dir.is_symlink()):
        for ruta in sorted(datos_dir.rglob("*")):
            if ruta.is_symlink() or not ruta.is_file():
                continue
            relativa = ruta.relative_to(datos_dir)
            if excluido(relativa):
                continue
            if any(
                (datos_dir / Path(*relativa.parts[:i])).is_symlink()
                for i in range(1, len(relativa.parts))):
                continue
            entradas.append(
                (f"datos/{relativa.as_posix()}", ruta.read_bytes()))
            archivos_datos += 1
    contenido["archivos_datos"] = archivos_datos
    manifiesto = dict(manifiesto)
    manifiesto["contenido"] = contenido
    manifiesto["lleva"] = (
        "Proyectos, fuentes con su historial de cargas, flujo, "
        "salidas, informes, banco de construcción, paneles con "
        "sus versiones, fotos históricas, marcas de personales "
        "y registro.")
    manifiesto["no_lleva"] = (
        "Contraseñas de cuenta, llaves guardadas de fuentes "
        "(contraseñas de bases de datos y tokens de API), token "
        "de Google ni clave de API de configuración: al "
        "restaurar habrá que volver a conectar Google y volver "
        "a meter cada llave guardada en Ajustes, «Llaves de "
        "fuentes».")
    manifiesto["sin_cifrar"] = AVISO_SIN_CIFRAR
    manifiesto["huellas"] = {
        nombre: hashlib.sha256(datos).hexdigest()
        for nombre, datos in entradas}
    bufer = io.BytesIO()
    with zipfile.ZipFile(bufer, "w", zipfile.ZIP_DEFLATED) as archivo:
        archivo.writestr(
            "manifiesto.json",
            json.dumps(manifiesto, ensure_ascii=False, indent=2))
        for nombre, datos in entradas:
            archivo.writestr(nombre, datos)
    return bufer.getvalue()


def verificar_huellas(archivo: zipfile.ZipFile, manifiesto: dict) -> str | None:
    """None si las huellas cuadran; motivo llano si la copia está dañada.

    Copias antiguas sin huellas se aceptan como hasta ahora; si el
    manifiesto las trae, cada archivo debe estar y cuadrar, sin
    archivos de más ni de menos.
    """
    huellas = manifiesto.get("huellas")
    if huellas is None:
        return None
    if not isinstance(huellas, dict) or not huellas:
        return "El manifiesto de la copia no se puede leer."
    nombres = {
        nombre for nombre in archivo.namelist()
        if nombre != "manifiesto.json" and not nombre.endswith("/")}
    if set(huellas) != nombres:
        return ("La copia está dañada: no trae exactamente los "
                "archivos que su manifiesto declara. No se ha "
                "tocado nada.")
    for nombre, esperada in huellas.items():
        if not isinstance(esperada, str) or not re.fullmatch(
                r"[0-9a-f]{64}", esperada):
            return "El manifiesto de la copia no se puede leer."
        real = hashlib.sha256(archivo.read(nombre)).hexdigest()
        if real != esperada:
            return ("La copia está dañada: un archivo no cuadra "
                    "con su huella. No se ha tocado nada.")
    return None
