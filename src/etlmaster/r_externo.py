"""R en tiempo de ejecución por ``Rscript`` como proceso externo.

Implementa el puerto ``MotorR``. Mecanismo acordado para que el usuario
tenga lo que necesitamos de R sin empaquetarlo en el instalador:

- Detección al primer uso: ruta configurada (``ETLMASTER_RSCRIPT``), PATH,
  carpeta de datos de la app (R portable de la instalación guiada) y, en
  Windows, el registro (``HKLM\\SOFTWARE\\R-core\\R``).
- Si falta, instalación guiada con consentimiento: en Windows se descarga
  el instalador oficial de CRAN y se instala en silencio en la carpeta de
  datos de la app, sin permisos de administrador; en otros sistemas se
  dan los pasos y el enlace oficial.
- Biblioteca de paquetes propia en la carpeta de datos, con versiones
  fijadas; el análisis actual usa solo R base, así que hoy no hace falta
  ningún paquete y el mecanismo queda listo para cuando haga falta.
- Estado en lenguaje llano («R listo» / «R no encontrado» / «falta el
  paquete X») con arreglo en un clic.
- Si R falla, solo falla ese elemento del dashboard, con aviso claro.

Seguridad de la ejecución: el script R lo genera la app desde una
plantilla cerrada de este módulo, nunca código libre del usuario; los
datos viajan por un archivo temporal con columnas renombradas (``grupo``
y ``valor``), el proceso corre sin shell, con tiempo límite y sin red en
el script. La instalación de paquetes es la única operación que usa la
red, y solo cuando el usuario pulsa el arreglo.
"""

import contextlib
import csv
import hashlib
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

from .tipos import Columna, Tabla, Valor, convertir, error_valores_que_no_encajan, es_vacio

ENLACE_OFICIAL_R = "https://cran.r-project.org/bin/windows/base/"
VERSION_R_GUIADA = "4.6.2"
# Huella MD5 publicada por CRAN junto al instalador fijado
# (md5sum.R-4.6.2.txt). MD5 solo detecta corrupción/manipulación frente
# a esta huella fijada en código; en Windows además se exige firma
# Authenticode válida de la R Foundation antes de ejecutar nada.
MD5_INSTALADOR_R_GUIADA = "d01b7413cce5540a35eaf8295ef32197"
# Paquetes que el análisis necesita, con versión fijada. Hoy ninguno: la
# mediana por grupo y los atípicos salen de R base (median, quantile).
PAQUETES_R: dict[str, str] = {}
TIEMPO_LIMITE_SEGUNDOS = 60
# Comprobar el estado debe responder pronto: si Rscript no contesta en
# este tiempo, Herramientas lo dice en vez de quedarse esperando.
TIEMPO_LIMITE_ESTADO_SEGUNDOS = 15
TIEMPO_LIMITE_INSTALACION_SEGUNDOS = 900
MAX_FILAS_ANALISIS_R = 500_000
MAX_SALIDA_PROCESO_R_BYTES = 1_000_000
_PATRON_PAQUETE_R = re.compile(r"^[A-Za-z][A-Za-z0-9.]*[A-Za-z0-9]$|^[A-Za-z]$")
_PATRON_VERSION_R = re.compile(r"^[0-9]+(?:[.-][0-9]+)*$")

# Plantilla cerrada del análisis. Lee grupo/valor de un CSV temporal y
# escribe grupo/mediana/filas/atipicos en otro. Sin red, sin paquetes.
_PLANTILLA_ANALISIS = """
args <- commandArgs(trailingOnly = TRUE)
entrada <- args[1]
salida <- args[2]
datos <- read.csv(entrada, colClasses = "character", check.names = FALSE,
                  na.strings = c(""), encoding = "UTF-8")
datos$valor <- suppressWarnings(as.numeric(datos$valor))
datos <- datos[!is.na(datos$valor), , drop = FALSE]
datos$grupo[is.na(datos$grupo)] <- "\u0001sin valor"
grupos <- sort(unique(datos$grupo))
resultado <- data.frame(grupo = character(), mediana = numeric(),
                        filas = integer(), atipicos = integer(),
                        stringsAsFactors = FALSE)
for (grupo in grupos) {
  valores <- datos$valor[datos$grupo == grupo]
  cuartiles <- quantile(valores, probs = c(0.25, 0.75), names = FALSE)
  rango <- cuartiles[2] - cuartiles[1]
  atipicos <- sum(valores < cuartiles[1] - 1.5 * rango |
                  valores > cuartiles[2] + 1.5 * rango)
  resultado <- rbind(resultado, data.frame(
    grupo = grupo, mediana = median(valores), filas = length(valores),
    atipicos = atipicos, stringsAsFactors = FALSE))
}
write.csv(resultado, salida, row.names = FALSE, fileEncoding = "UTF-8")
"""

_PLANTILLA_ESTADO = """
cat(R.version.string, "\\n", sep = "")
paquetes <- strsplit(commandArgs(trailingOnly = TRUE)[1], ",", fixed = TRUE)[[1]]
paquetes <- paquetes[nzchar(paquetes)]
for (paquete in paquetes) {
  version <- tryCatch(
    as.character(utils::packageVersion(paquete)),
    error = function(error) "AUSENTE"
  )
  cat(paquete, "=", version, "\\n", sep = "")
}
"""


def url_paquete_cran(paquete: str, version: str) -> str:
    """Dirección del paquete fijado en el archivo de CRAN.

    Args:
        paquete: nombre del paquete de R.
        version: versión fijada que la app instala.

    Returns:
        URL del ``.tar.gz`` de esa versión exacta en CRAN.
    """
    if not _PATRON_PAQUETE_R.fullmatch(paquete) or not _PATRON_VERSION_R.fullmatch(version):
        raise ValueError("Paquete o versión de R no válidos.")
    return f"https://cran.r-project.org/src/contrib/Archive/{paquete}/{paquete}_{version}.tar.gz"


def url_instalador_r(version: str = VERSION_R_GUIADA) -> str:
    """Dirección del instalador oficial de R para Windows en CRAN.

    Args:
        version: versión de R de la instalación guiada.

    Returns:
        URL del instalador ``R-<versión>-win.exe``.
    """
    if not _PATRON_VERSION_R.fullmatch(version):
        raise ValueError("Versión de R no válida.")
    # Ruta de archivo de CRAN: sigue existiendo cuando esa versión deja
    # de ser la actual (la ruta base solo guarda la última).
    return f"https://cran.r-project.org/bin/windows/base/old/{version}/R-{version}-win.exe"


class MotorRscript:
    """Motor R real: detecta, comprueba, instala y analiza con Rscript."""

    def __init__(
        self,
        rscript_path: str = "",
        datos_dir: str | Path | None = None,
        paquetes: dict[str, str] | None = None,
        tiempo_limite: int = TIEMPO_LIMITE_SEGUNDOS,
    ) -> None:
        """Guarda la configuración de detección y paquetes.

        Args:
            rscript_path: ruta a Rscript si no está en el PATH
                (``ETLMASTER_RSCRIPT``); vacío = buscar.
            datos_dir: carpeta de datos de la app; por defecto
                ``~/.etlmaster``. Ahí van el R portable y la biblioteca
                de paquetes gestionada.
            paquetes: paquetes necesarios con versión fijada; por defecto
                ``PAQUETES_R`` (hoy ninguno, R base basta).
            tiempo_limite: segundos máximos por análisis.
        """
        self.rscript_path = rscript_path
        self.datos_dir = Path(datos_dir).expanduser() if datos_dir else Path.home() / ".etlmaster"
        self.paquetes = dict(PAQUETES_R if paquetes is None else paquetes)
        for paquete, version in self.paquetes.items():
            if not _PATRON_PAQUETE_R.fullmatch(paquete) or not _PATRON_VERSION_R.fullmatch(version):
                raise ValueError(f"Paquete de R no válido: «{paquete}» {version}.")
        if not 1 <= tiempo_limite <= TIEMPO_LIMITE_INSTALACION_SEGUNDOS:
            raise ValueError("El tiempo límite de R debe estar entre 1 y 900 segundos.")
        self.tiempo_limite = tiempo_limite

    # -- Detección --------------------------------------------------------

    @property
    def carpeta_paquetes(self) -> Path:
        """Biblioteca de paquetes de R gestionada por la app."""
        return self.datos_dir / "r-paquetes"

    def _rscript_portable(self) -> Path:
        """Ruta del Rscript del R portable de la instalación guiada."""
        nombre = "Rscript.exe" if sys.platform == "win32" else "Rscript"
        return self.datos_dir / "r" / "bin" / nombre

    def _rscript_portable_x64(self) -> Path:
        """Ruta del Rscript de 64 bits del R portable (instalador Windows)."""
        nombre = "Rscript.exe" if sys.platform == "win32" else "Rscript"
        return self.datos_dir / "r" / "bin" / "x64" / nombre

    def _rscript_registro_windows(self) -> str | None:
        """Busca R en el registro de Windows (solo se ejecuta allí).

        Defensivo: cualquier fallo del registro (clave ausente, permisos,
        valor raro) devuelve ``None`` y el estado se dice en lenguaje
        llano, nunca una excepción sin respuesta en Herramientas. Se
        miran la máquina y el usuario, y ``bin`` y ``bin\\x64``.
        """
        if sys.platform != "win32":
            return None
        try:
            import winreg

            for raiz in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
                try:
                    with winreg.OpenKey(raiz, r"SOFTWARE\R-core\R") as clave:
                        ruta, _tipo = winreg.QueryValueEx(clave, "InstallPath")
                except OSError:
                    continue
                for candidato in (
                    Path(str(ruta)) / "bin" / "Rscript.exe",
                    Path(str(ruta)) / "bin" / "x64" / "Rscript.exe",
                ):
                    if candidato.is_file():
                        return str(candidato)
        except Exception:  # noqa: BLE001 - el registro no debe tumbar el estado
            return None
        return None

    @staticmethod
    def _es_ejecutable(ruta: str | Path) -> bool:
        """True si la ruta es un archivo ejecutable de verdad."""
        camino = Path(ruta)
        return camino.is_file() and os.access(camino, os.X_OK)

    def candidatos_rscript(self) -> list[tuple[str, str]]:
        """Candidatos en orden: configuración, portable, sistema, registro.

        La ruta configurada manda y no se tapa con otro R si está mal
        (se dice en el estado). Sin configuración, el R portable de la
        app va antes que el del sistema porque es el que la instalación
        guiada dejó verificado; un candidato que existe pero no es
        ejecutable no bloquea a los siguientes.
        """
        if self.rscript_path:
            if self._es_ejecutable(self.rscript_path):
                return [("configurada", self.rscript_path)]
            return []
        candidatos: list[tuple[str, str]] = []
        for portable in (self._rscript_portable(), self._rscript_portable_x64()):
            if self._es_ejecutable(portable):
                candidatos.append(("portable de ETLMaster", str(portable)))
                break
        en_path = shutil.which("Rscript")
        if (
            en_path
            and self._es_ejecutable(en_path)
            and all(en_path != ruta for _origen, ruta in candidatos)
        ):
            candidatos.append(("del sistema", en_path))
        registro = self._rscript_registro_windows()
        if (
            registro
            and self._es_ejecutable(registro)
            and all(registro != ruta for _origen, ruta in candidatos)
        ):
            candidatos.append(("del registro de Windows", registro))
        return candidatos

    def buscar_rscript(self) -> str | None:
        """Primer Rscript ejecutable según ``candidatos_rscript``."""
        candidatos = self.candidatos_rscript()
        return candidatos[0][1] if candidatos else None

    def _entorno(self) -> dict[str, str]:
        """Entorno del proceso R: biblioteca de paquetes de la app primero."""
        # Entorno mínimo: R no necesita los secretos de la aplicación
        # (clave de Google, clave API, URL de base de datos) y no los hereda.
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
        )
        entorno = {clave: os.environ[clave] for clave in permitidas if clave in os.environ}
        entorno["R_LIBS_USER"] = str(self.carpeta_paquetes)
        return entorno

    def _ejecutar(
        self, rscript: str, script: str, argumentos: list[str], tiempo_limite: int
    ) -> subprocess.CompletedProcess[str]:
        """Ejecuta una plantilla cerrada con Rscript, sin shell y con límite.

        La salida va a archivos temporales con tope de lectura: un R que
        escupa megabytes no llena la memoria de la app. Al pasar el
        tiempo límite se mata el árbol de procesos, no solo Rscript.

        Raises:
            ValueError: si R no arranca o se pasa del tiempo límite, en
                lenguaje llano.
        """
        with tempfile.TemporaryDirectory(prefix="etlmaster-r-") as carpeta:
            ruta_script = Path(carpeta) / "analisis.R"
            ruta_script.write_text(script, encoding="utf-8")
            salida_path = Path(carpeta) / "salida.txt"
            errores_path = Path(carpeta) / "errores.txt"
            try:
                with salida_path.open("wb") as salida_f, errores_path.open("wb") as errores_f:
                    proceso = subprocess.Popen(
                        [rscript, "--vanilla", str(ruta_script), *argumentos],
                        stdout=salida_f,
                        stderr=errores_f,
                        stdin=subprocess.DEVNULL,
                        cwd=carpeta,
                        env=self._entorno(),
                        start_new_session=sys.platform != "win32",
                    )
                    try:
                        codigo = proceso.wait(timeout=tiempo_limite)
                    except subprocess.TimeoutExpired as error:
                        self._matar_arbol(proceso)
                        raise ValueError(
                            "El análisis con R ha tardado demasiado y se ha detenido. "
                            "Prueba con una salida más pequeña."
                        ) from error
            except OSError as error:
                raise ValueError(
                    "No se ha podido arrancar R en este equipo. Revisa su estado en Herramientas."
                ) from error
            return subprocess.CompletedProcess(
                args=[rscript],
                returncode=codigo,
                stdout=self._leer_con_tope(salida_path),
                stderr=self._leer_con_tope(errores_path),
            )

    @staticmethod
    def _leer_con_tope(ruta: Path) -> str:
        """Lee como máximo el tope de salida de un proceso R."""
        try:
            with ruta.open("rb") as archivo:
                return archivo.read(MAX_SALIDA_PROCESO_R_BYTES).decode("utf-8", errors="replace")
        except OSError:
            return ""

    @staticmethod
    def _matar_arbol(proceso: subprocess.Popen) -> None:
        """Mata Rscript y lo que haya lanzado, sin dejar huérfanos."""
        try:
            if sys.platform == "win32":
                subprocess.run(
                    ["taskkill", "/PID", str(proceso.pid), "/T", "/F"],
                    capture_output=True,
                    timeout=10,
                    check=False,
                )
            else:
                os.killpg(proceso.pid, signal.SIGKILL)
        except (OSError, subprocess.TimeoutExpired):
            proceso.kill()
        with contextlib.suppress(subprocess.TimeoutExpired):
            proceso.wait(timeout=10)

    # -- Estado -----------------------------------------------------------

    def estado(self) -> dict:
        """Salud de R en lenguaje llano, con el arreglo si falta algo.

        Prueba los candidatos en orden: un Rscript que existe pero no
        responde no tapa a otro que sí. Los paquetes solo cuentan si
        están en la versión fijada exacta.

        Returns:
            Dict del puerto ``MotorR`` con origen de la detección y
            detalle de paquetes. Nunca lanza.
        """
        candidatos = self.candidatos_rscript()
        if not candidatos:
            mensaje = (
                "R no encontrado en este equipo. El dashboard funciona "
                "perfecto sin R; solo los elementos «Análisis con R» lo "
                "necesitan."
            )
            if self.rscript_path:
                mensaje = (
                    "La ruta de R configurada en ETLMASTER_RSCRIPT no "
                    f"existe o no se puede ejecutar: «{self.rscript_path}». "
                    "Corrígela en el .env o quita la variable para que la "
                    "app busque R sola. El dashboard funciona perfecto sin R."
                )
            return {
                "disponible": False,
                "estado": "no_encontrado",
                "mensaje": mensaje,
                "version": None,
                "origen": None,
                "paquetes_faltantes": [],
                "paquetes_detalle": [],
                "arreglo": "instalar_r",
                "enlace_oficial": ENLACE_OFICIAL_R,
            }
        ultimo_error = ""
        for origen, rscript in candidatos:
            try:
                proceso = self._ejecutar(
                    rscript,
                    _PLANTILLA_ESTADO,
                    [",".join(sorted(self.paquetes))],
                    min(self.tiempo_limite, TIEMPO_LIMITE_ESTADO_SEGUNDOS),
                )
            except ValueError as error:
                ultimo_error = str(error)
                continue
            lineas = [linea.strip() for linea in proceso.stdout.splitlines() if linea.strip()]
            version = lineas[0] if lineas and lineas[0].startswith("R version") else None
            if proceso.returncode != 0 or version is None:
                ultimo_error = "R está en este equipo pero no ha respondido al comprobarlo."
                continue
            instaladas = {}
            for linea in lineas[1:]:
                if "=" in linea:
                    nombre, instalada = linea.split("=", 1)
                    instaladas[nombre] = instalada
            detalle = [
                {
                    "paquete": paquete,
                    "version_fijada": fijada,
                    "version_instalada": (
                        None
                        if instaladas.get(paquete) in (None, "AUSENTE")
                        else instaladas[paquete]
                    ),
                }
                for paquete, fijada in sorted(self.paquetes.items())
            ]
            faltantes = [
                item["paquete"]
                for item in detalle
                if item["version_instalada"] != item["version_fijada"]
            ]
            if faltantes:
                lista = ", ".join(
                    f"«{item['paquete']}» {item['version_fijada']}"
                    + (f" (hay {item['version_instalada']})" if item["version_instalada"] else "")
                    for item in detalle
                    if item["paquete"] in faltantes
                )
                return {
                    "disponible": True,
                    "estado": "faltan_paquetes",
                    "mensaje": (
                        f"Falta el paquete {lista} de R en su versión fijada. "
                        "La app lo instala en su propia carpeta, sin tocar "
                        "el resto de tu R."
                    ),
                    "version": version,
                    "origen": origen,
                    "ruta": rscript,
                    "paquetes_faltantes": faltantes,
                    "paquetes_detalle": detalle,
                    "arreglo": "instalar_paquetes",
                    "enlace_oficial": ENLACE_OFICIAL_R,
                }
            return {
                "disponible": True,
                "estado": "listo",
                "mensaje": (
                    f"R listo ({origen}): los elementos «Análisis con R» pueden calcularse."
                ),
                "version": version,
                "origen": origen,
                "ruta": rscript,
                "paquetes_faltantes": [],
                "paquetes_detalle": detalle,
                "arreglo": None,
                "enlace_oficial": ENLACE_OFICIAL_R,
            }
        return {
            "disponible": False,
            "estado": "no_encontrado",
            "mensaje": (
                (ultimo_error + " " if ultimo_error else "")
                + "Revisa su instalación o instálalo de nuevo desde "
                "Herramientas. El dashboard funciona perfecto sin R."
            ),
            "version": None,
            "origen": None,
            "paquetes_faltantes": [],
            "paquetes_detalle": [],
            "arreglo": "instalar_r",
            "enlace_oficial": ENLACE_OFICIAL_R,
        }

    # -- Análisis -----------------------------------------------------------

    def analizar(
        self, tabla: Tabla, campo_grupo: str, campo_medida: str
    ) -> tuple[Tabla, tuple[str, ...]]:
        """Mediana por grupo y atípicos de una columna, calculados con R.

        Args:
            tabla: resultado actual de la salida.
            campo_grupo: columna por la que se agrupa.
            campo_medida: columna numérica que se resume por grupo.

        Returns:
            Tupla ``(tabla_resultado, avisos)`` con una fila por grupo:
            el grupo, la mediana de la columna, cuántas filas numéricas
            entraron y cuántos valores atípicos hay en el grupo. Los
            avisos cuentan los valores vacíos dejados fuera, sin tocar
            ninguno.

        Raises:
            ValueError: si un campo no está en la salida, algún valor no
                vacío no es número (sin cifra), R no está disponible o
                el análisis falla, en lenguaje llano.
        """
        if len(tabla.filas) > MAX_FILAS_ANALISIS_R:
            raise ValueError(
                f"Este elemento con R admite hasta {MAX_FILAS_ANALISIS_R:,} filas "
                "y la salida tiene más. Agrupa o filtra antes de analizar; "
                "el resto del dashboard sigue igual."
            )
        for campo in (campo_grupo, campo_medida):
            if tabla.columna(campo) is None:
                raise ValueError(f"El campo «{campo}» no está en la salida.")
        vacios = 0
        malos: list[Valor] = []
        filas_csv: list[dict[str, str]] = []
        for fila in tabla.filas:
            valor = fila.get(campo_medida)
            if es_vacio(valor):
                vacios += 1
                continue
            try:
                convertido = convertir(valor, "numero")
            except ValueError:
                malos.append(valor)
                continue
            grupo = fila.get(campo_grupo)
            filas_csv.append(
                {
                    "grupo": "" if es_vacio(grupo) else str(grupo),
                    "valor": repr(float(convertido)),  # type: ignore[arg-type]
                }
            )
        if malos:
            raise error_valores_que_no_encajan(campo_medida, malos, "numero")
        candidatos = self.candidatos_rscript()
        if not candidatos:
            raise ValueError(
                "R no encontrado en este equipo, así que este elemento no "
                "se puede calcular. El resto del dashboard sigue igual. "
                "Puedes instalar R desde Herramientas, con tu permiso."
            )
        avisos: list[str] = []
        if vacios:
            avisos.append(
                f"Se {'ha dejado' if vacios == 1 else 'han dejado'} fuera "
                f"{vacios} {'valor vacío' if vacios == 1 else 'valores vacíos'} "
                f"de «{campo_medida}» al analizar con R."
            )
        columnas = (
            Columna(campo_grupo, "texto"),
            Columna(f"mediana de {campo_medida}", "numero"),
            Columna("filas", "entero"),
            Columna("valores atípicos", "entero"),
        )
        if not filas_csv:
            avisos.append(
                f"«{campo_medida}» no tiene valores numéricos que analizar con R. "
                "Revisa la salida o elige otra columna."
            )
            return Tabla(columnas, []), tuple(avisos)
        with tempfile.TemporaryDirectory(prefix="etlmaster-r-datos-") as carpeta:
            entrada = Path(carpeta) / "datos.csv"
            salida = Path(carpeta) / "resultado.csv"
            with entrada.open("w", newline="", encoding="utf-8") as archivo:
                escritor = csv.DictWriter(archivo, fieldnames=["grupo", "valor"])
                escritor.writeheader()
                escritor.writerows(filas_csv)
            proceso = None
            for _origen, rscript in candidatos:
                salida.unlink(missing_ok=True)
                try:
                    proceso = self._ejecutar(
                        rscript,
                        _PLANTILLA_ANALISIS,
                        [str(entrada), str(salida)],
                        self.tiempo_limite,
                    )
                except ValueError:
                    if _origen == candidatos[-1][0]:
                        raise
                    continue
                if proceso.returncode == 0 and salida.is_file():
                    break
            if proceso is None or proceso.returncode != 0 or not salida.is_file():
                raise ValueError(
                    "El análisis con R ha fallado y este elemento no se ha "
                    "calculado. El resto del dashboard sigue igual. "
                    "Revisa el estado de R en Herramientas."
                )
            with salida.open(newline="", encoding="utf-8") as archivo:
                filas_r = list(csv.DictReader(archivo))
        filas = [
            {
                campo_grupo: "sin valor" if fila["grupo"] == "\x01sin valor" else fila["grupo"],
                f"mediana de {campo_medida}": _numero(fila["mediana"]),
                "filas": int(float(fila["filas"])),
                "valores atípicos": int(float(fila["atipicos"])),
            }
            for fila in filas_r
        ]
        filas.sort(
            key=lambda fila: (
                fila[campo_grupo] == "sin valor",
                str(fila[campo_grupo]).casefold(),
            )
        )
        return Tabla(columnas, filas), tuple(avisos)

    # -- Instalación guiada -------------------------------------------------

    def instalar_r(self, consentimiento: bool) -> dict:
        """Instalación guiada de R con consentimiento expreso.

        En Windows descarga el instalador oficial de CRAN y lo instala en
        silencio en la carpeta de datos de la app, sin permisos de
        administrador. En otros sistemas devuelve los pasos y el enlace
        oficial, porque instalar R ahí pide el gestor de paquetes del
        sistema y la app no debe pedir la contraseña del equipo.

        Args:
            consentimiento: True solo si el usuario lo ha pedido.

        Returns:
            Dict con el estado tras el intento, el mensaje en lenguaje
            llano y los pasos a seguir si quedan.

        Raises:
            ValueError: si no hay consentimiento o la descarga o la
                instalación fallan, en lenguaje llano.
        """
        if not consentimiento:
            raise ValueError(
                "Instalar R necesita tu permiso expreso: pulsa el botón "
                "de instalación en Herramientas cuando quieras hacerlo."
            )
        estado = self.estado()
        if estado["disponible"]:
            return {**estado, "pasos": []}
        if sys.platform != "win32":
            return {
                **estado,
                "pasos": [
                    "Instala R con el gestor de paquetes de tu sistema "
                    "(por ejemplo, en Ubuntu o Debian: sudo apt install r-base).",
                    "O descárgalo desde el enlace oficial de CRAN.",
                    "Vuelve a Herramientas y comprueba el estado: la app "
                    "detecta R sola, sin reiniciar.",
                ],
            }
        destino = self.datos_dir / "r"
        instalador = self.datos_dir / f"R-{VERSION_R_GUIADA}-win.exe"
        self.datos_dir.mkdir(parents=True, exist_ok=True)
        try:
            import httpx

            # Solo HTTPS de CRAN (con sus espejos https), con tope de
            # tamaño y escritura exclusiva: un enlace previo en la ruta
            # no debe desviar la descarga a otro archivo.
            with httpx.stream(
                "GET", url_instalador_r(), follow_redirects=True, timeout=300
            ) as respuesta:
                respuesta.raise_for_status()
                if respuesta.url.scheme != "https" or not (
                    respuesta.url.host == "cran.r-project.org"
                    or respuesta.url.host.endswith(".r-project.org")
                ):
                    raise ValueError("descarga no segura")
                instalador.unlink(missing_ok=True)
                descriptor = os.open(instalador, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                total = 0
                huella = hashlib.md5(usedforsecurity=False)
                try:
                    for trozo in respuesta.iter_bytes():
                        total += len(trozo)
                        if total > 500 * 1024 * 1024:
                            raise ValueError("descarga demasiado grande")
                        huella.update(trozo)
                        os.write(descriptor, trozo)
                finally:
                    os.close(descriptor)
                if total < 10 * 1024 * 1024 or huella.hexdigest() != MD5_INSTALADOR_R_GUIADA:
                    instalador.unlink(missing_ok=True)
                    raise ValueError("la huella del instalador no coincide con la de CRAN")
        except Exception as error:
            raise ValueError(
                "No se ha podido descargar R desde CRAN. Comprueba tu "
                "conexión o descárgalo tú desde el enlace oficial e "
                "instálalo; la app lo detectará sola."
            ) from error
        if not self._firma_instalador_valida(instalador):
            instalador.unlink(missing_ok=True)
            raise ValueError(
                "La firma del instalador de R no se ha podido verificar "
                "como válida de la R Foundation, así que no se ha "
                "ejecutado. Descárgalo tú desde el enlace oficial si "
                "quieres instalarlo a mano."
            )
        try:
            proceso = subprocess.run(
                [
                    str(instalador),
                    "/VERYSILENT",
                    "/SUPPRESSMSGBOXES",
                    "/NOICONS",
                    f"/DIR={destino}",
                ],
                capture_output=True,
                text=True,
                timeout=TIEMPO_LIMITE_INSTALACION_SEGUNDOS,
                check=False,
                env=self._entorno(),
                stdin=subprocess.DEVNULL,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            raise ValueError(
                "El instalador de R no ha terminado bien. Puedes "
                "instalarlo tú desde el enlace oficial; la app lo "
                "detectará sola."
            ) from error
        estado = self.estado()
        if proceso.returncode != 0 or not estado["disponible"]:
            raise ValueError(
                "R no ha quedado instalado en la carpeta de la app. "
                "Puedes instalarlo tú desde el enlace oficial; la app lo "
                "detectará sola."
            )
        return {**estado, "pasos": []}

    def _firma_instalador_valida(self, instalador: Path) -> bool:
        """Firma Authenticode válida y de la R Foundation (solo Windows).

        La ruta viaja por variable de entorno, nunca interpolada en el
        comando, para que un nombre raro no inyecte PowerShell.
        """
        if sys.platform != "win32":
            return False
        entorno = self._entorno()
        entorno["ETLMASTER_INSTALADOR_R"] = str(instalador)
        comando = (
            "$firma = Get-AuthenticodeSignature -LiteralPath "
            "$env:ETLMASTER_INSTALADOR_R; "
            "if ($firma.Status -eq 'Valid' -and "
            "$firma.SignerCertificate.Subject -match 'R Foundation') "
            "{ exit 0 } else { exit 1 }"
        )
        try:
            proceso = subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", comando],
                capture_output=True,
                timeout=60,
                check=False,
                env=entorno,
                stdin=subprocess.DEVNULL,
            )
        except (OSError, subprocess.TimeoutExpired):
            return False
        return proceso.returncode == 0

    def instalar_paquetes(self) -> dict:
        """Instala los paquetes de R que falten, con versiones fijadas.

        Los paquetes van a la biblioteca propia de la app
        (``r-paquetes`` en la carpeta de datos), nunca a la del sistema.
        Hoy el análisis usa solo R base y no falta ninguno.

        Returns:
            Dict con el estado tras instalar.

        Raises:
            ValueError: si R no está disponible o un paquete no se puede
                instalar, en lenguaje llano.
        """
        estado = self.estado()
        if not estado["disponible"]:
            raise ValueError(
                "R no encontrado en este equipo: primero hay que instalar R desde Herramientas."
            )
        faltantes = estado["paquetes_faltantes"]
        if not faltantes:
            return estado
        self.carpeta_paquetes.mkdir(parents=True, exist_ok=True)
        for paquete in faltantes:
            version = self.paquetes[paquete]
            script = (
                "install.packages(commandArgs(trailingOnly = TRUE)[1], "
                'repos = NULL, type = "source", '
                "lib = commandArgs(trailingOnly = TRUE)[2])\n"
            )
            proceso = self._ejecutar(
                estado.get("ruta") or self.buscar_rscript() or "",
                script,
                [url_paquete_cran(paquete, version), str(self.carpeta_paquetes)],
                TIEMPO_LIMITE_INSTALACION_SEGUNDOS,
            )
            if proceso.returncode != 0:
                raise ValueError(
                    f"No se ha podido instalar el paquete «{paquete}» de R. "
                    "Comprueba tu conexión y vuelve a intentarlo desde "
                    "Herramientas."
                )
        estado_final = self.estado()
        if estado_final["paquetes_faltantes"]:
            lista = ", ".join(f"«{paquete}»" for paquete in estado_final["paquetes_faltantes"])
            raise ValueError(
                f"El paquete {lista} de R no ha quedado en su versión "
                "fijada tras instalarlo. Comprueba tu conexión y vuelve "
                "a intentarlo desde Herramientas."
            )
        return estado_final


def _numero(texto: str) -> int | float:
    """Convierte un número escrito por R a int o float sin ruido binario.

    Raises:
        ValueError: en lenguaje llano si R devuelve NA/Inf (no se pudo
            calcular), nunca el error técnico de conversión.
    """
    try:
        valor = round(float(texto), 10)
    except (TypeError, ValueError):
        raise ValueError(
            "R no ha podido calcular ese resultado con estos datos. "
            "Revisa que la columna sea numérica y tenga valores."
        ) from None
    if valor != valor or valor in (float("inf"), float("-inf")):
        raise ValueError(
            "R no ha podido calcular ese resultado con estos datos. "
            "Revisa que la columna sea numérica y tenga valores."
        )
    return int(valor) if valor.is_integer() else valor
