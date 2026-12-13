"""Extra opcional «parquet» (pyarrow) instalable desde Ajustes y ayuda.

Mismo trato que R (0.10.54, punto 10 del testeo 3): detección en
llano, instalación solo con consentimiento expreso, progreso visible,
error con el motivo en llano y reintento que limpia los parciales.
Sin gasto (pyarrow es gratuito, de PyPI) y sin permisos de
administrador: se instala en la carpeta de datos de la app
(``~/.etlmaster/parquet``) con el pip del propio Python que corre
ETLMaster, nunca en el Python del sistema.

Integridad como con R: versión fijada exacta y huellas SHA-256
fijadas en código de todas las ruedas oficiales de esa versión
(las de ``uv.lock``); pip se lanza con ``--require-hashes`` y
``--only-binary`` para que solo acepte una rueda cuya huella
coincida con una de las fijadas. Después de instalar se comprueba en
un proceso aparte que pyarrow importa, que es la versión fijada y
que escribe y lee un Parquet de verdad; solo entonces la instalación
se da por buena y se pone en su sitio. Si algo falla, la carpeta
parcial se borra y el resto de la app sigue igual.

En Docker no se ofrece el botón: instalar dentro del contenedor se
perdería al recrearlo y la app corre sin privilegios. El camino
correcto se dice en llano (reconstruir la imagen con el extra o usar
la copia local), sin prometer lo imposible.
"""

import contextlib
import importlib
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

from .r_externo import en_contenedor

VERSION_PYARROW_FIJADA = "26.0.1"
# Huellas SHA-256 de las ruedas oficiales de pyarrow 26.0.1 para
# CPython 3.12-3.15 (Windows, macOS y Linux), tal cual las fija
# uv.lock. pip acepta la rueda de este equipo solo si su huella es
# una de estas; cualquier otra cosa se rechaza sin instalar nada.
HUELLAS_PYARROW: tuple[str, ...] = (
    "217497a51fd41abb74502ba2f4900872e0944c226945c02ee8a1cb4f81df3392",
    "a2c5e9cec45b318917b630dc040cf197aef624d94866ab2c8e709708057123d2",
    "6c18167774fb599d42444b7ac558a893d49e750fb14232b538955e6f0d1d51ea",
    "c718bf97a92a6dea97fd1062c3b9f9e2e83cb9cc926e752289fa4ffff41738f9",
    "40aea57ab8bd3cf35a11e604cd7d0c7436dc90d1ce9b88b6711ef2f1a232968e",
    "73534fbda7f73cab0791b569b93112d4c9e1546cedd0f309d1f69889beb6a08f",
    "9379f0d1056cad6866c4697aec83a15830202ec7e0bd52f8bd508b316260fa61",
    "4cb739ccb87292c673e1f69819b68432a73bb8bb456e8599641bba9183a8a1dd",
    "50b40aea92f43b2b6da3427548a5337741b4b93b92e8015a8a3eefc0e75acca2",
    "a3a79661404ba3d41b7c9a45cb56113246a244b38cb1393fadae289bc66b91b4",
    "f71221bbc7707e3fad920d0478db9350791d4714ec445299ee0d56559fbc156c",
    "8ccfb9958bcd09f34678c64fb42a0e270b47cd092ae79578da51e0d7bb144296",
    "029e881af986375a2731da79c999fe734a72547fabb16503d65fc079d4bc7eb2",
    "8196f36a2f4cb8d2d6ef3651941b80e5ccf125d7653657d99af5bb298e7a7026",
    "15435b595c14583f6ac8495c3ef89ac3fed6bc94f168467bfd3b6ba53ad3a643",
    "a44a244867cac106cd326dd0a04be0850d2b8af3b1418ed7aeb8146d13aba360",
    "0044cb9303c3ae082cc52a2493312109c955bcfa84e87be768736f7d6d8f6257",
    "7ae48ab53610b85e004b03bccff593fbdf22186d0ab48ed42c90797915dac814",
    "a97df0c52c966ae8970ac0899ae75d81083c5400eca267de2608ca0f13e6e118",
    "5f665e73790222779613ae3d23d2a1d72f0f13a4646862277e9784bb46e14fca",
    "492dc499097968e51cac46e03e0054c68dd3c5f39d75098343f5ad05ec79f7df",
    "ec196b35270263eda71fc3f43bd31a89b778c6787f19872df5abb9d4264057ff",
    "8af2b4e004dc18da8dc77bce27d97c675d2f71348e3ade2741cecac85c3f0c21",
    "c2bf4444a7e86f109dc03e28b2c98eb6671e2eb95e6057c25043d25684e337e9",
    "b121de63e2f92704b6b9881fbe69cb3eeca786ea882379b59ce80b8012c1bd8c",
    "40b9c1a5841559030ba8d1b8c15d6160bccb702ff2596b4ce296e1efd7665781",
    "9519f70bd847f7628a2d16324d1ea8827e2ec1da347ee0bf96cc7c248195e923",
    "6d9b558e1bce3270f1f422c61fd682615cfb34ffd320a51e765e868e8c155a72",
    "2c118754a0abe0bf20ef17432f95534ebb0ded37a48b6e8690cdd02625a86d97",
    "99574d8eabad06cc4bb3fed327b298c8a44a3596abd2d575738fa019df7ac59e",
    "12c5edbdf9b8a0f121a0a222be150c3a711149bc4322736d6a04693fbfd8c723",
    "8cb5bcfe627ee6b910fbec27871d38cf4f28f331ea6328902ce6a6272851ac70",
    "e2ee5f01f84996109405759cba8bb92a16455c50deb6526a535ab3b8d5f4e326",
    "e25d4a886868c5ce136d194f308bd690e1335aebf6b8bcae3511b0becdb3a65a",
    "6cdad5f67a30bbcea54c3c2a27ea45bd5a170377bf45f80f4d7e3a726e8e3283",
    "12dc85cec96aa62d429d7c43749c072e9330c373b67d6ee458edeef444c8941f",
    "52e4daba8f1b4316b7b9ba7e84903a339cbc52998ebddc9a7c78b5ea37c23bbb",
    "322f6fc80c6db1ec87c9d905df3ce259cd22e922f47fbad3c58d0dd6f63bc7a9",
    "68b91f34e3424d55564e9d4d4f7491aaebd6db3998039cc33ba795a63167f04e",
    "b801300d65859adaf611c9c0a4cb39bd3cb1713b60b974ad20650a8a0f8af2fd",
    "2623b6c20637c0e2c40be96bda3d127dde49d6e6734ad6e71df91a013e40a3c4",
    "55b1d871f21c8ed249c93f7375a35c35aa9b7b3af6896405cb8a6b67ad9bc7f9",
)
ENLACE_OFICIAL_PARQUET = "https://pypi.org/project/pyarrow/"
TIEMPO_LIMITE_INSTALACION_SEGUNDOS = 900

MENSAJE_PARQUET_EN_DOCKER = (
    "ETLMaster está corriendo dentro de Docker, así que desde aquí no "
    "se instala el extra Parquet: lo instalado dentro del contenedor "
    "se perdería al recrearlo y la app corre sin privilegios, así que "
    "el botón no se ofrece. El resto funciona perfecto sin Parquet. "
    "El camino correcto en Docker es reconstruir la imagen con el "
    'extra (en el Dockerfile, «pip install ".[todas-bd,parquet]"») y '
    "volver a levantar el contenedor; o arrancar ETLMaster con "
    "iniciar.bat en tu Windows e instalarlo desde Ajustes y ayuda en "
    "esa copia, en la carpeta de datos de la app y sin permisos de "
    "administrador."
)

# Comprobación cerrada tras instalar: importa pyarrow desde la carpeta
# recién instalada, exige la versión fijada y hace ida y vuelta de un
# Parquet en memoria. Sin red y sin código del usuario.
_SCRIPT_VERIFICACION = """
import io
import sys

import pyarrow
import pyarrow.parquet as pq

if pyarrow.__version__ != sys.argv[1]:
    raise SystemExit("version distinta: " + pyarrow.__version__)
tabla = pyarrow.table({"columna": [1, 2, 3]})
destino = io.BytesIO()
pq.write_table(tabla, destino)
leida = pq.read_table(io.BytesIO(destino.getvalue()))
if leida.num_rows != 3:
    raise SystemExit("la ida y vuelta Parquet no cuadra")
print(pyarrow.__version__)
"""


def requisitos_con_huellas() -> str:
    """Requisito pip de pyarrow fijado con todas sus huellas.

    Returns:
        Línea de requisitos para ``pip install --require-hashes``.
    """
    huellas = " \\\n    ".join(f"--hash=sha256:{huella}" for huella in HUELLAS_PYARROW)
    return f"pyarrow=={VERSION_PYARROW_FIJADA} \\\n    {huellas}\n"


class ExtraParquet:
    """Detección e instalación guiada del extra opcional Parquet."""

    def __init__(
        self,
        datos_dir: str | Path | None = None,
        contenedor: bool | None = None,
        ejecutable_python: str | None = None,
        lanzador: object = None,
    ) -> None:
        """Guarda la configuración de detección e instalación.

        Args:
            datos_dir: carpeta de datos de la app; por defecto
                ``~/.etlmaster``. Ahí vive ``parquet/`` con pyarrow.
            contenedor: True si la app corre en Docker; por defecto
                se detecta. Inyectable para pruebas.
            ejecutable_python: Python con cuyo pip se instala; por
                defecto el que corre la app (``sys.executable``).
            lanzador: función que ejecuta un comando y devuelve el
                proceso terminado (como ``subprocess.run``);
                inyectable para probar sin red ni descargas reales.
        """
        self.datos_dir = Path(datos_dir).expanduser() if datos_dir else Path.home() / ".etlmaster"
        self._contenedor_forzado = contenedor
        self.ejecutable_python = ejecutable_python or sys.executable
        self._lanzador = lanzador or subprocess.run
        self._bloqueo_instalacion = threading.Lock()
        self._hilo_instalacion: threading.Thread | None = None
        self._progreso: dict = {
            "fase": "sin_empezar",
            "mensaje": "",
            "porcentaje": None,
            "error": None,
            "resultado": None,
        }
        self._progreso_iniciado_en: float | None = None
        self.registrar_en_ruta()

    @property
    def carpeta(self) -> Path:
        """Carpeta del extra instalado por la app."""
        return self.datos_dir / "parquet"

    @property
    def en_contenedor(self) -> bool:
        """True si la app corre en Docker (detectado o forzado)."""
        if self._contenedor_forzado is not None:
            return self._contenedor_forzado
        return en_contenedor()

    @property
    def entorno(self) -> str:
        """``docker`` u ``otro``: decide qué promete la interfaz."""
        return "docker" if self.en_contenedor else "otro"

    def registrar_en_ruta(self) -> None:
        """Pone la carpeta del extra en ``sys.path`` si ya existe.

        Así, un pyarrow instalado desde Ajustes y ayuda en una sesión
        anterior se usa al arrancar sin reiniciar nada a mano, y el
        recién instalado se puede importar en esta misma sesión.
        """
        carpeta = str(self.carpeta)
        # Solo una instalación completa entra en la ruta: una carpeta
        # parcial sin paquete de verdad no debe tapar a un pyarrow
        # bueno ni presentarse como importable.
        completa = (self.carpeta / "pyarrow" / "__init__.py").is_file()
        if completa and carpeta not in sys.path:
            sys.path.insert(0, carpeta)
            importlib.invalidate_caches()

    def _version_importable(self) -> tuple[str | None, str | None]:
        """Versión de pyarrow importable y su origen, o ``(None, None)``.

        Se mira el módulo ya importado o se importa; un pyarrow roto
        (parcial de una instalación interrumpida) cuenta como ausente
        y su carpeta se limpia al reintentar, nunca se da por bueno.
        """
        self.registrar_en_ruta()
        try:
            modulo = importlib.import_module("pyarrow")
        except Exception:  # noqa: BLE001 - roto o ausente: no está listo
            return None, None
        version = str(getattr(modulo, "__version__", "") or "") or None
        if version is None:
            return None, None
        ruta = str(getattr(modulo, "__file__", "") or "")
        origen = (
            "instalado desde Ajustes y ayuda"
            if ruta and Path(ruta).is_relative_to(self.carpeta)
            else "ya estaba en este equipo"
        )
        return version, origen

    def estado(self) -> dict:
        """Salud del extra Parquet en llano, con el arreglo si falta.

        Returns:
            Dict {disponible, estado, mensaje, version, origen,
            arreglo, entorno, enlace_oficial, instalacion}. Nunca
            lanza: Ajustes y ayuda siempre recibe respuesta.
        """
        version, origen = self._version_importable()
        if version is not None:
            estado = {
                "disponible": True,
                "estado": "listo",
                "mensaje": (
                    f"Parquet, Feather y ORC se pueden leer y escribir en este equipo ({origen})."
                ),
                "version": version,
                "origen": origen,
                "arreglo": None,
            }
        elif self.en_contenedor:
            estado = {
                "disponible": False,
                "estado": "no_instalado",
                "mensaje": MENSAJE_PARQUET_EN_DOCKER,
                "version": None,
                "origen": None,
                "arreglo": None,
            }
        else:
            estado = {
                "disponible": False,
                "estado": "no_instalado",
                "mensaje": (
                    "El extra opcional Parquet no está instalado: sin "
                    "él no se pueden leer ni escribir Parquet, Feather "
                    "ni ORC, y el resto funciona perfecto. Se instala "
                    "gratis desde PyPI en la carpeta de datos de "
                    "ETLMaster, sin permisos de administrador, solo "
                    "con tu permiso y comprobando la huella fijada de "
                    "lo descargado."
                ),
                "version": None,
                "origen": None,
                "arreglo": "instalar_parquet",
            }
        return {
            **estado,
            "entorno": self.entorno,
            "enlace_oficial": ENLACE_OFICIAL_PARQUET,
            "instalacion": self.progreso_instalacion(),
        }

    # -- Progreso ---------------------------------------------------------

    def progreso_instalacion(self) -> dict:
        """Progreso de la instalación, para pintarlo en Ajustes y ayuda."""
        progreso = dict(self._progreso)
        progreso["en_curso"] = progreso["fase"] not in (
            "sin_empezar",
            "listo",
            "error",
        )
        progreso["segundos"] = (
            round(time.monotonic() - self._progreso_iniciado_en)
            if self._progreso_iniciado_en is not None
            else None
        )
        return progreso

    def _fijar_progreso(self, fase: str, mensaje: str, **extra) -> dict:
        """Actualiza el progreso visible y lo devuelve."""
        if fase not in ("listo", "error") and self._progreso["fase"] in (
            "sin_empezar",
            "listo",
            "error",
        ):
            self._progreso_iniciado_en = time.monotonic()
            self._progreso["error"] = None
            self._progreso["resultado"] = None
        self._progreso.update({"fase": fase, "mensaje": mensaje, **extra})
        return self.progreso_instalacion()

    # -- Instalación --------------------------------------------------------

    def iniciar_instalacion(self, consentimiento: bool) -> dict:
        """Arranca la instalación en segundo plano y da el progreso.

        Raises:
            ValueError: sin consentimiento, o en Docker, donde el
                botón no puede cumplir lo que promete.
        """
        if not consentimiento:
            raise ValueError(
                "Instalar el extra Parquet necesita tu permiso expreso: "
                "pulsa el botón de instalación en Ajustes y ayuda "
                "cuando quieras hacerlo."
            )
        if self.progreso_instalacion()["en_curso"]:
            return self.progreso_instalacion()
        if self.en_contenedor:
            raise ValueError(MENSAJE_PARQUET_EN_DOCKER)
        estado = self.estado()
        if estado["disponible"]:
            return self._fijar_progreso("listo", estado["mensaje"], error=None, resultado=estado)
        self._fijar_progreso(
            "comprobando",
            "Preparando la instalación del extra Parquet…",
            porcentaje=None,
            error=None,
            resultado=None,
        )
        hilo = threading.Thread(
            target=self._instalar_en_segundo_plano,
            name="etlmaster-instalar-parquet",
            daemon=True,
        )
        self._hilo_instalacion = hilo
        hilo.start()
        return self.progreso_instalacion()

    def _instalar_en_segundo_plano(self) -> None:
        """Hilo de la instalación: el error queda en el progreso."""
        with contextlib.suppress(ValueError):
            self.instalar(True)

    def instalar(self, consentimiento: bool) -> dict:
        """Instala pyarrow fijado en la carpeta de datos, con permiso.

        Descarga solo la rueda oficial cuya huella SHA-256 coincide
        con una de las fijadas en código, la instala en una carpeta
        temporal hermana y la verifica en un proceso aparte (importa,
        versión exacta, ida y vuelta Parquet) antes de ponerla en su
        sitio. Reintentar limpia los parciales de intentos anteriores.
        Sin administrador y sin tocar el Python del sistema.

        Args:
            consentimiento: True solo si la persona lo ha pedido.

        Returns:
            Estado del extra tras la instalación.

        Raises:
            ValueError: sin consentimiento, en Docker, o si la
                descarga, la huella o la verificación fallan, en
                llano y con el siguiente paso.
        """
        if not consentimiento:
            raise ValueError(
                "Instalar el extra Parquet necesita tu permiso expreso: "
                "pulsa el botón de instalación en Ajustes y ayuda "
                "cuando quieras hacerlo."
            )
        if not self._bloqueo_instalacion.acquire(blocking=False):
            raise ValueError(
                "Ya hay una instalación del extra Parquet en curso: "
                "mira su progreso en Ajustes y ayuda y espera a que "
                "termine antes de repetir."
            )
        try:
            return self._instalar_con_bloqueo()
        except ValueError as error:
            self._fijar_progreso("error", str(error), error=str(error), resultado=None)
            raise
        finally:
            self._bloqueo_instalacion.release()

    def _entorno_minimo(self, carpeta_extra: Path | None = None) -> dict[str, str]:
        """Entorno sin secretos de la app para pip y la verificación."""
        permitidas = (
            "PATH",
            "HOME",
            "USERPROFILE",
            "TEMP",
            "TMP",
            "TMPDIR",
            "LANG",
            "LC_ALL",
            "SYSTEMROOT",
            "WINDIR",
            "COMSPEC",
            "APPDATA",
            "LOCALAPPDATA",
            "USERNAME",
            # Proxies de la red del usuario: sin ellos pip no sale en
            # equipos tras proxy; no son secretos de la app.
            "HTTP_PROXY",
            "HTTPS_PROXY",
            "NO_PROXY",
            "http_proxy",
            "https_proxy",
            "no_proxy",
        )
        entorno = {clave: os.environ[clave] for clave in permitidas if clave in os.environ}
        if carpeta_extra is not None:
            entorno["PYTHONPATH"] = str(carpeta_extra)
        return entorno

    @staticmethod
    def _motivo_llano(salida: str) -> str:
        """Traduce la salida de pip a un motivo en llano con arreglo."""
        texto = salida.lower()
        if "hash" in texto and ("mismatch" in texto or "do not match" in texto):
            return (
                "Lo descargado no coincide con la huella fijada de "
                "pyarrow, así que se ha rechazado sin instalar nada. "
                "Vuelve a intentarlo; si se repite, no lo fuerces: "
                "puede que la descarga se esté alterando por el camino."
            )
        if "no matching distribution" in texto or "could not find a version" in texto:
            return (
                "No hay una rueda oficial de pyarrow "
                f"{VERSION_PYARROW_FIJADA} para este Python y este "
                "sistema, así que no se ha instalado nada. El resto "
                "funciona perfecto sin Parquet; si lo necesitas, "
                "instala el extra a mano con «uv sync --extra "
                "parquet» en la carpeta de ETLMaster."
            )
        if "no module named pip" in texto:
            return (
                "El Python que corre ETLMaster no tiene pip, así que "
                "desde aquí no se puede instalar el extra. Instálalo "
                "a mano con «uv sync --extra parquet» en la carpeta "
                "de ETLMaster y vuelve a comprobar."
            )
        if any(
            marca in texto
            for marca in (
                "temporary failure",
                "connection",
                "timed out",
                "timeout",
                "network",
                "name or service not known",
                "getaddrinfo",
            )
        ):
            return (
                "No se ha podido descargar pyarrow desde PyPI: parece "
                "un problema de conexión. Comprueba tu internet y "
                "pulsa «Reintentar»; no se ha instalado nada a medias."
            )
        if "permission" in texto or "access is denied" in texto or "denegado" in texto:
            return (
                "No se ha podido escribir en la carpeta de datos de "
                "ETLMaster. Comprueba que tu usuario puede escribir "
                "en ella y pulsa «Reintentar»; no hacen falta "
                "permisos de administrador."
            )
        return (
            "La instalación del extra Parquet ha fallado y no se ha "
            "instalado nada a medias. Pulsa «Reintentar»; si se "
            "repite, instala el extra a mano con «uv sync --extra "
            "parquet» en la carpeta de ETLMaster."
        )

    def _instalar_con_bloqueo(self) -> dict:
        """Cuerpo de la instalación, con el bloqueo ya tomado."""
        if self.en_contenedor:
            raise ValueError(MENSAJE_PARQUET_EN_DOCKER)
        self._fijar_progreso(
            "comprobando",
            "Comprobando si el extra Parquet ya está en este equipo…",
            porcentaje=None,
            error=None,
            resultado=None,
        )
        estado = self.estado()
        if estado["disponible"]:
            self._fijar_progreso("listo", estado["mensaje"], resultado=estado)
            return estado
        self.datos_dir.mkdir(parents=True, exist_ok=True)
        temporal = self.datos_dir / "parquet.instalando"
        # Reintento limpio: fuera parciales de intentos anteriores,
        # incluida una carpeta «parquet» rota que no importa.
        shutil.rmtree(temporal, ignore_errors=True)
        if self.carpeta.exists():
            shutil.rmtree(self.carpeta, ignore_errors=True)
        requisitos = self.datos_dir / "parquet-requisitos.txt"
        requisitos.write_text(requisitos_con_huellas(), encoding="utf-8")
        self._fijar_progreso(
            "descargando",
            f"Descargando pyarrow {VERSION_PYARROW_FIJADA} desde PyPI "
            "(unos 40-60 MB, gratis) y comprobando su huella fijada…",
            porcentaje=None,
        )
        try:
            proceso = self._lanzador(
                [
                    self.ejecutable_python,
                    "-m",
                    "pip",
                    "install",
                    "--no-cache-dir",
                    "--disable-pip-version-check",
                    "--no-deps",
                    "--only-binary=:all:",
                    "--require-hashes",
                    "--target",
                    str(temporal),
                    "-r",
                    str(requisitos),
                ],
                capture_output=True,
                text=True,
                timeout=TIEMPO_LIMITE_INSTALACION_SEGUNDOS,
                env=self._entorno_minimo(),
                check=False,
            )
        except subprocess.TimeoutExpired:
            shutil.rmtree(temporal, ignore_errors=True)
            raise ValueError(
                "La descarga de pyarrow ha tardado demasiado y se ha "
                "parado sin instalar nada. Comprueba tu conexión y "
                "pulsa «Reintentar»."
            ) from None
        except OSError as error:
            shutil.rmtree(temporal, ignore_errors=True)
            raise ValueError(
                "No se ha podido lanzar la instalación del extra "
                f"Parquet ({error}). No se ha instalado nada; pulsa "
                "«Reintentar» o instala el extra a mano con «uv sync "
                "--extra parquet»."
            ) from None
        if proceso.returncode != 0:
            salida = f"{proceso.stdout or ''}\n{proceso.stderr or ''}"
            shutil.rmtree(temporal, ignore_errors=True)
            raise ValueError(self._motivo_llano(salida))
        self._fijar_progreso(
            "verificando",
            "Descargado con la huella correcta. Comprobando que "
            "pyarrow importa y que escribe y lee un Parquet de verdad…",
            porcentaje=None,
        )
        try:
            verificacion = self._lanzador(
                [
                    self.ejecutable_python,
                    "-c",
                    _SCRIPT_VERIFICACION,
                    VERSION_PYARROW_FIJADA,
                ],
                capture_output=True,
                text=True,
                timeout=120,
                env=self._entorno_minimo(temporal),
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            verificacion = None
        if verificacion is None or verificacion.returncode != 0:
            shutil.rmtree(temporal, ignore_errors=True)
            raise ValueError(
                "pyarrow se descargó con la huella correcta pero no "
                "ha pasado la comprobación de arranque en este "
                "equipo, así que se ha borrado y no se ha dado por "
                "instalado. El resto funciona perfecto sin Parquet; "
                "pulsa «Reintentar» por si fue un corte a medias."
            )
        # Solo lo verificado se pone en su sitio, de una vez.
        os.replace(temporal, self.carpeta)
        self.registrar_en_ruta()
        estado = self.estado()
        if not estado["disponible"]:
            raise ValueError(
                "pyarrow quedó instalado en la carpeta de datos pero "
                "esta copia de ETLMaster aún no lo ve: cierra y "
                "vuelve a abrir ETLMaster y comprueba en Ajustes y "
                "ayuda. No se ha perdido nada."
            )
        self._fijar_progreso(
            "listo",
            f"Extra Parquet instalado (pyarrow {estado['version']}). "
            "Ya puedes leer y escribir Parquet, Feather y ORC.",
            porcentaje=100,
            resultado=estado,
        )
        return estado
