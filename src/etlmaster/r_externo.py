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

R es el lenguaje del banco de construcción (0.10.56): no hay
plantillas de script sueltas; cada pieza construible enseña su código
R y, donde aplica, la persona experta lo toca. Los contrastes de las
piezas sin tocar corren con el código generado por la app; el código
tocado corre solo cuando la persona pulsa ejecutar y por el control
estricto de ``validar_codigo_r_editado`` (entra una tabla, sale una
tabla o resultado, sin archivos, red ni sistema), con la frontera y
sus límites declarados ahí mismo, sin prometer aislamiento absoluto.
Los datos viajan por archivos temporales, el proceso corre sin shell,
con tiempo límite y entorno mínimo sin secretos. La instalación de
paquetes es la única operación que usa la red, y solo cuando el
usuario pulsa el arreglo.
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
import threading
import time
from pathlib import Path

from .tipos import (
    Columna,
    Tabla,
    Valor,
    clave_canonica,
    convertir,
    error_valores_que_no_encajan,
    es_vacio,
    etiqueta_canonica,
    etiqueta_grupo,
)


def _tipo_numerico_r(tabla: Tabla, campo: str) -> str:
    """Tipo con el que leer un número para R: el declarado si es numérico."""
    columna = tabla.columna(campo)
    if columna is not None and columna.tipo in ("entero", "numero", "porcentaje", "duracion"):
        return columna.tipo
    return "numero"


ENLACE_OFICIAL_R = "https://cran.r-project.org/bin/windows/base/"
VERSION_R_GUIADA = "4.6.2"
# Huella MD5 publicada por CRAN junto al instalador fijado
# (md5sum.R-4.6.2.txt). La descarga es HTTPS desde CRAN y esta huella
# fijada en código es la garantía que decide: si coincide, el archivo
# es byte a byte el instalador oficial fijado. La firma Authenticode
# es un refuerzo, no un bloqueo: en el Windows de Angel el certificado
# ni siquiera se puede leer («la forma especificada para el sujeto no
# es la compatible…», UnknownError sin firmante también al leer el
# certificado embebido), y rechazar por eso dejaba la instalación de
# un clic imposible pese a la huella coincidente. Solo bloquea un
# firmante legible distinto del esperado o una huella que no coincide.
# Ojo, causa raíz del fallo anterior
# en el Windows de Angel (2026-12-14): el instalador oficial de R para
# Windows NO lo firma la R Foundation, lo firma Martyn Plummer (del
# equipo de R) con su certificado personal de Sectigo, verificado
# extrayendo el certificado del instalador 4.6.2 descargado de CRAN
# (CN=Martyn Plummer, O=Martyn Plummer, emisor Sectigo Public Code
# Signing CA R36). Exigir «R Foundation» rechazaba siempre el
# instalador bueno. Se aceptan ambos firmantes exactos.
MD5_INSTALADOR_R_GUIADA = "d01b7413cce5540a35eaf8295ef32197"
# SHA-256 del mismo instalador, calculado sobre la descarga oficial
# de CRAN cuyo MD5 coincide con el publicado (2026-12-14). Se exigen
# ambas huellas: MD5 ata con lo publicado por CRAN y SHA-256 es la
# garantía fuerte aunque el certificado sea ilegible en Windows.
SHA256_INSTALADOR_R_GUIADA = "b0b0053baa1963b6d8a28c9642d50107ef9ce2f41c8b9a90e952846c8918b38a"
FIRMANTES_R_ACEPTADOS = ("Martyn Plummer", "R Foundation")


def verificacion_descarga_r() -> dict:
    """Qué se comprueba antes de ejecutar la descarga guiada de R.

    Datos para enseñar en Ajustes y ayuda sin abrir ayuda oculta: la
    versión fijada, su dirección oficial, las dos huellas exigidas,
    los firmantes exactos aceptados y las opciones guiadas. La firma
    refuerza; la garantía que decide es que MD5 y SHA-256 coincidan
    con los fijados (descarga HTTPS de CRAN). Un firmante legible
    distinto bloquea; un certificado ilegible en ese Windows
    (UnknownError sin firmante) no, si las huellas coinciden.
    """
    return {
        "version": VERSION_R_GUIADA,
        "url_instalador": url_instalador_r(),
        "enlace_oficial": ENLACE_OFICIAL_R,
        "md5": MD5_INSTALADOR_R_GUIADA,
        "sha256": SHA256_INSTALADOR_R_GUIADA,
        "firmantes_aceptados": list(FIRMANTES_R_ACEPTADOS),
        "que_se_comprueba": [
            "Descarga solo por HTTPS desde CRAN (cran.r-project.org o "
            "un espejo .r-project.org); si se desvía fuera, se detiene.",
            "Huella MD5 igual a la publicada por CRAN para esta versión.",
            "Huella SHA-256 igual a la fijada en ETLMaster para ese mismo instalador oficial.",
            "Firma Authenticode: se acepta el firmante exacto "
            "«Martyn Plummer» (quien firma el instalador oficial) o "
            "«R Foundation»; un firmante legible distinto bloquea y "
            "borra la descarga. Si Windows no puede leer el "
            "certificado (UnknownError sin firmante), deciden las "
            "huellas coincidentes.",
            "Si algo no coincide, no se ejecuta nada y la descarga se borra.",
        ],
        "opciones_guiadas": [
            "Instalación automática de R (Windows, con tu permiso): "
            "descarga de CRAN y se instala en la carpeta de datos de "
            "ETLMaster, sin permisos de administrador.",
            "Descargarlo tú desde CRAN (sitio oficial) e instalarlo a "
            "mano: ETLMaster lo detecta sola al comprobar de nuevo.",
            "En Linux o macOS, los pasos para instalarlo con tu "
            "sistema, sin pedirte la contraseña.",
            "En Docker no se puede instalar en tu Windows desde el "
            "contenedor: arranca la copia de iniciar.bat y pulsa ahí "
            "«Instalación automática de R».",
            "Paquetes de R: solo versiones fijadas descargadas por "
            "HTTPS desde CRAN y con su huella SHA-256 fijada "
            "comprobada antes de instalar; sin huella fijada no se "
            "descarga ni se instala nada.",
            "Seguir sin R: descriptivos, frecuencias, gráficos y el "
            "dashboard funcionan; solo espera en ámbar lo que "
            "contrasta o ejecuta código R, sin cifras inventadas.",
        ],
    }


# Paquetes que el análisis necesita, con versión fijada. Hoy ninguno: la
# mediana por grupo y los atípicos salen de R base (median, quantile).
PAQUETES_R: dict[str, str] = {}
# SHA-256 fijado de cada paquete de PAQUETES_R (tarball de CRAN de la
# versión fijada). Sin huella fijada no se descarga ni se instala:
# install.packages(url) a secas ejecutaba código de red sin verificar.
# Hoy ningún paquete, así que ninguna huella; al añadir uno hay que
# fijar versión y huella a la vez o la instalación falla cerrada.
PAQUETES_R_SHA256: dict[str, str] = {}
TIEMPO_LIMITE_SEGUNDOS = 60
# Comprobar el estado debe responder pronto: si Rscript no contesta en
# este tiempo, Ajustes y ayuda lo dice en vez de quedarse esperando.
TIEMPO_LIMITE_ESTADO_SEGUNDOS = 15
TIEMPO_LIMITE_INSTALACION_SEGUNDOS = 900
MAX_FILAS_ANALISIS_R = 500_000
MAX_SALIDA_PROCESO_R_BYTES = 1_000_000
_PATRON_PAQUETE_R = re.compile(r"^[A-Za-z][A-Za-z0-9.]*[A-Za-z0-9]$|^[A-Za-z]$")
_PATRON_VERSION_R = re.compile(r"^[0-9]+(?:[.-][0-9]+)*$")

# Todas las plantillas leen el CSV de entrada con
# blank.lines.skip = FALSE: en una tabla de una sola columna una fila
# vacía viaja como línea «""» y read.csv la saltaba por defecto, así
# que R veía menos filas de las que llegan y las cuentas no cuadraban.
# Plantilla cerrada del análisis. Lee grupo/valor de un CSV temporal y
# escribe grupo/mediana/filas/atipicos en otro. Sin red, sin paquetes.
_PLANTILLA_ANALISIS = """
args <- commandArgs(trailingOnly = TRUE)
entrada <- args[1]
salida <- args[2]
datos <- read.csv(entrada, colClasses = "character", check.names = FALSE,
                  na.strings = c(""), encoding = "UTF-8",
                  blank.lines.skip = FALSE)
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

# Código generado de «Comparar grupos» del banco (0.10.42). Lee
# grupo/valor de un CSV temporal y escribe clave=valor con el contraste
# de Welch, Mann-Whitney y Shapiro por grupo. R base, sin red ni paquetes.
_PLANTILLA_COMPARAR_GRUPOS = """
args <- commandArgs(trailingOnly = TRUE)
entrada <- args[1]
salida <- args[2]
grupo_a <- args[3]
grupo_b <- args[4]
datos <- read.csv(entrada, colClasses = "character", check.names = FALSE,
                  na.strings = c(""), encoding = "UTF-8",
                  blank.lines.skip = FALSE)
datos$valor <- suppressWarnings(as.numeric(datos$valor))
datos <- datos[!is.na(datos$valor) & !is.na(datos$grupo), , drop = FALSE]
a <- datos$valor[datos$grupo == grupo_a]
b <- datos$valor[datos$grupo == grupo_b]
contraste <- t.test(b, a, var.equal = FALSE)
mann <- suppressWarnings(wilcox.test(b, a))
shapiro <- function(x) {
  if (length(x) < 3 || length(x) > 5000 || length(unique(x)) < 2) return(NA)
  tryCatch(shapiro.test(x)$p.value, error = function(error) NA)
}
valores <- c(
  intervalo_min = unname(contraste$conf.int[1]),
  intervalo_max = unname(contraste$conf.int[2]),
  p_valor = contraste$p.value,
  p_valor_mann_whitney = mann$p.value,
  shapiro_a = shapiro(a),
  shapiro_b = shapiro(b)
)
lineas <- paste0(names(valores), "=", format(valores, digits = 15, scientific = TRUE))
writeLines(lineas, salida, useBytes = TRUE)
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

# --- Código R tocado del banco (0.10.56) ---------------------------------
# Frontera declarada, sin prometer aislamiento absoluto:
# 1) Solo se ejecuta al pulsar ejecutar (nunca al abrir/guardar/insertar).
# 2) Validación estática previa: sin archivos, red, sistema, paquetes
#    nuevos ni trucos de evaluación (eval/get/parse/:: salvo stats:: y
#    graphics::, comillas invertidas, <<-). Lo prohibido se nombra en llano.
# 3) En R, el código se evalúa en un entorno propio cuyo padre es el
#    paquete stats (no el entorno global de la app), con las funciones
#    peligrosas tapadas por un error en llano, «datos» como única entrada
#    y «resultado» como única salida comprobada (tabla/cifra con topes).
# 4) Proceso Rscript sin shell, --vanilla, carpeta temporal como cwd,
#    entorno mínimo sin secretos, tiempo límite y salida con tope.
# 5) En Linux, si bubblewrap está y funciona, el proceso va además
#    sin red (namespaces, --unshare-all) y con el sistema de
#    archivos en solo lectura salvo su carpeta temporal; verificado
#    en la VM de desarrollo el 2026-12-13. Si bubblewrap no puede,
#    se repite sin esa capa y el resto de la frontera queda intacto.
# 6) Límites de memoria y CPU por resource donde el sistema lo
#    permite (Linux/macOS); en Windows queda el límite de tiempo.
# Límites honestos: R no es una caja de arena; un código muy retorcido
# podría buscar un camino no previsto en su propio equipo (es el R de la
# persona, como en RStudio). Por eso el código tocado va marcado, solo
# corre con su clic y nunca viene ejecutado de un archivo o componente.

MAX_CODIGO_R_EDITADO = 20_000
MAX_FILAS_RESULTADO_R = 100_000
MAX_COLUMNAS_RESULTADO_R = 200

_FUNCIONES_R_PROHIBIDAS = frozenset(
    {
        "system",
        "system2",
        "shell",
        "shell.exec",
        "pipe",
        "fifo",
        "file",
        "url",
        "gzfile",
        "bzfile",
        "xzfile",
        "unz",
        "socketConnection",
        "download.file",
        "read.csv",
        "read.csv2",
        "read.table",
        "read.delim",
        "read.delim2",
        "read.fwf",
        "readRDS",
        "readLines",
        "readBin",
        "readChar",
        "scan",
        "write.csv",
        "write.csv2",
        "write.table",
        "saveRDS",
        "save",
        "save.image",
        "load",
        "source",
        "sys.source",
        "library",
        "require",
        "requireNamespace",
        "loadNamespace",
        "install.packages",
        "remove.packages",
        "update.packages",
        "setwd",
        "getwd",
        "list.files",
        "list.dirs",
        "dir",
        "file.exists",
        "file.remove",
        "file.create",
        "file.rename",
        "file.copy",
        "file.append",
        "file.symlink",
        "file.link",
        "dir.create",
        "unlink",
        "tempfile",
        "tempdir",
        "path.expand",
        "normalizePath",
        "eval",
        "evalq",
        "parse",
        "get",
        "get0",
        "mget",
        "assign",
        "do.call",
        "match.fun",
        "environment",
        "parent.frame",
        "parent.env",
        "globalenv",
        "baseenv",
        "emptyenv",
        "new.env",
        "attach",
        "detach",
        "options",
        "sink",
        "quit",
        "q",
        "dyn.load",
        "dyn.unload",
        ".Internal",
        ".Call",
        ".External",
        ".Fortran",
        ".Primitive",
        "serialize",
        "unserialize",
        "pdf",
        "png",
        "jpeg",
        "tiff",
        "bmp",
        "svg",
        "postscript",
        "dev.off",
        "dev.new",
        "x11",
        "windows",
        "quartz",
        "data",
        "help",
        "example",
        "demo",
        "vignette",
        "browseURL",
        "edit",
        "fix",
        "browser",
        "debug",
        "trace",
        "setTimeLimit",
        "Sys.setenv",
        "Sys.getenv",
        "Sys.unsetenv",
        "Sys.chmod",
        "Sys.umask",
        "Sys.sleep",
        "system.file",
        "R.home",
        "connections",
        "showConnections",
        "closeAllConnections",
        "writeLines",
        "writeBin",
        "writeChar",
        "cat",
        "print",
        "message",
        "warning",
        "stop",
        "readline",
        "menu",
        "choose.files",
        "choose.dir",
        "file.choose",
        "getExportedValue",
        # Quitar la tapa del entorno o llegar a otro entorno desharía
        # la frontera: también prohibido.
        "rm",
        "remove",
        "getNamespace",
        ".getNamespace",
        "asNamespace",
        "as.environment",
        "pos.to.env",
        "topenv",
        "sys.frame",
        "sys.call",
        "sys.function",
        "sys.parent",
        "eval.parent",
        "unlockBinding",
        "lockBinding",
        "makeActiveBinding",
        "activeBindingFunction",
        "textConnection",
        "rawConnection",
        "gzcon",
        "socketAccept",
        "serverSocket",
        "getLoadedDLLs",
        "getDLLRegisteredRoutines",
        "dynGet",
        "getFromNamespace",
        "getNativeSymbolInfo",
        "loadedNamespaces",
        "search",
        "searchpaths",
        "find.package",
        "packageVersion",
        "sessionInfo",
        "capabilities",
        "extSoftVersion",
        "commandArgs",
        "Sys.info",
        "Sys.getpid",
        "Sys.time",
        "Sys.Date",
        "Sys.which",
        "stdin",
        "stdout",
        "stderr",
        "getConnection",
        "open",
        "close",
        "readRenviron",
        "R.Version",
        ".libPaths",
        "installed.packages",
        "available.packages",
        "getOption",
        "formals",
        "body",
        "sys.parents",
        "sys.nframe",
        "match.call",
        "deparse",
        "dump",
        "savehistory",
        "loadhistory",
        "timestamp",
        "alarm",
        "setSessionTimeLimit",
        "proc.time",
        "system.time",
        "gc",
        "memory.size",
        "memory.limit",
        "object.size",
        "tracemem",
        "retracemem",
        "untracemem",
        "refcnt",
        "inspect",
    }
)
# Escapes que la denylist anterior no veía (sonda 0.11.10):
# getAnywhere localizaba «system» en cualquier namespace, cat/dput/
# write.dcf escribían archivos, read.dcf leía /etc/passwd, Sys.glob y
# file.info exploraban el disco, str2lang construía llamadas y
# sys.status llegaba a los marcos del envoltorio. Se prohíben por
# nombre y, en validar_codigo_r_editado, por prefijo entero
# (Sys.*, file.*, read.*, write.*, sys.*, dev.*).
_FUNCIONES_R_PROHIBIDAS = _FUNCIONES_R_PROHIBIDAS | frozenset(
    {
        "getAnywhere",
        "read.dcf",
        "write.dcf",
        "dput",
        "Sys.glob",
        "file.info",
        "str2lang",
        "str2expression",
        "sys.status",
        "sys.calls",
        "sys.frames",
        "apropos",
        "find",
        "objects",
        "ls",
        "ls.str",
        "exists",
        "quote",
        "call",
        "as.call",
        "as.name",
        "as.symbol",
        "substitute",
        "expression",
        "namespaceExport",
        "namespaceImport",
        "namespaceImportFrom",
        "namespaceImportClasses",
        "namespaceImportMethods",
        "list2env",
        "getExportedValue",
        "library.dynam",
        ".dynLibs",
        ".External2",
        ".Call.graphics",
        ".External.graphics",
        ".Traceback",
        ".Last",
        ".First",
        "file.edit",
        "file.show",
        "file.access",
        "file_test",
        "Sys.readlink",
        "Sys.setFileTime",
        "Sys.getlocale",
        "Sys.setlocale",
        "Sys.timezone",
        "download",
        "contrib.url",
        "setRepositories",
        "chooseCRANmirror",
        "old.packages",
        "new.packages",
        "flush.connection",
        "seek",
        "truncate",
        "pushBack",
        "clipboard",
        "recover",
        "dump.frames",
        "traceback",
        "untrace",
        "data.entry",
        "xedit",
        "citation",
        "help.search",
        "RShowDoc",
        "news",
        # Dispositivos gráficos y archivos comprimidos: escriben en
        # disco igual que pdf/png (ya prohibidos) y tar/zip empaquetan.
        "capture.output",
        "bitmap",
        "dev2bitmap",
        "cairo_pdf",
        "cairo_ps",
        "savePlot",
        "recordPlot",
        "replayPlot",
        "X11",
        "win.metafile",
        "pictex",
        "setEPS",
        "tar",
        "untar",
        "zip",
        "unzip",
        "zstdfile",
        # Red, disco, namespace y ejecución diferida que la lista no
        # veía (sonda 0.11.34): curlGetHeaders y make.socket abren
        # red, dir.exists explora el disco, assignInNamespace toca
        # otro namespace, Rprof escribe un archivo de perfil, el
        # portapapeles y los diálogos salen del proceso, y
        # reg.finalizer/setHook/addTaskCallback dejan código para
        # después.
        "curlGetHeaders",
        "make.socket",
        "close.socket",
        "socketSelect",
        "dir.exists",
        "assignInNamespace",
        "assignInMyNamespace",
        "attachNamespace",
        "reg.finalizer",
        "setHook",
        "getHook",
        "addTaskCallback",
        "removeTaskCallback",
        "getTaskCallbackNames",
        "Rprof",
        "Rprofmem",
        "memory.profile",
        "readClipboard",
        "writeClipboard",
        "getClipboardFormats",
        "winDialog",
        "winMenuAdd",
        "msgWindow",
        "bringToTop",
        "history",
        "fixInNamespace",
        "debugonce",
        "undebug",
        "isdebugged",
        "debuggingState",
        "registerS3method",
        "getS3method",
        "flush.console",
    }
)
# stop/message/cat/print no se prohíben al escribir: son inofensivos
# sin archivo (cat con file= sí se rechaza en la validación) y el
# error en llano sale por la pieza. Se retiran de la lista estática
# para no castigar código normal.
_FUNCIONES_R_PROHIBIDAS = _FUNCIONES_R_PROHIBIDAS - {"cat", "print", "message", "warning", "stop"}
_PREFIJOS_R_PROHIBIDOS = ("Sys.", "file.", "read.", "write.", "sys.", "dev.")


def _codigo_r_sin_textos(codigo: str) -> str:
    """Código R sin comentarios ni cadenas, para buscar lo prohibido.

    Una cadena que dice «system» es inofensiva sin eval/get (también
    prohibidos); buscar dentro de cadenas solo daría falsos avisos.
    """
    salida: list[str] = []
    i = 0
    while i < len(codigo):
        caracter = codigo[i]
        # Cadenas crudas de R: r"(...)", r'---[...]---'. Sin tratarlas,
        # una comilla dentro cambiaba la paridad del escáner y lo que
        # venía después (un system(...)) quedaba «dentro de una cadena».
        if (
            caracter in ("r", "R")
            and i + 1 < len(codigo)
            and codigo[i + 1] in ('"', "'")
            and (i == 0 or not (codigo[i - 1].isalnum() or codigo[i - 1] in "._"))
        ):
            comilla = codigo[i + 1]
            j = i + 2
            while j < len(codigo) and codigo[j] == "-":
                j += 1
            apertura = codigo[j] if j < len(codigo) else ""
            cierre = {"(": ")", "[": "]", "{": "}"}.get(apertura)
            if cierre is not None:
                terminador = cierre + codigo[i + 2 : j] + comilla
                fin = codigo.find(terminador, j + 1)
                i = len(codigo) if fin == -1 else fin + len(terminador)
                salida.append('""')
                continue
        if caracter == "#":
            while i < len(codigo) and codigo[i] != "\n":
                i += 1
            continue
        if caracter in ('"', "'"):
            comilla = caracter
            i += 1
            while i < len(codigo):
                if codigo[i] == "\\":
                    i += 2
                    continue
                if codigo[i] == comilla:
                    i += 1
                    break
                i += 1
            salida.append('""')
            continue
        salida.append(caracter)
        i += 1
    return "".join(salida)


PAQUETES_R_GENERADO_PERMITIDOS = frozenset(
    {"stats", "graphics", "survival", "cluster", "rpart", "boot", "MASS", "nnet", "nlme"}
)


def validar_codigo_r_editado(codigo: str, paquetes_permitidos=()) -> None:
    """Control estricto previo del código R tocado, en llano.

    Args:
        codigo: código R escrito por la persona en una pieza.

    Raises:
        ValueError: si pasa el tope o usa archivos, red, sistema,
            paquetes o trucos de evaluación; nombra lo prohibido y el
            camino bueno (datos -> resultado).
    """
    if len(codigo) > MAX_CODIGO_R_EDITADO:
        raise ValueError(
            f"Tu código R pasa de {MAX_CODIGO_R_EDITADO:,} caracteres y no "
            "se ha ejecutado. Acórtalo o vuelve al código generado; el "
            "resto del banco sigue igual."
        )
    limpio = _codigo_r_sin_textos(codigo)
    if "`" in limpio:
        raise ValueError(
            "Tu código R usa comillas invertidas (`...`) y no se ha "
            "ejecutado: con ellas se pueden esconder funciones de sistema. "
            "Escribe el nombre de la función tal cual; entra «datos» y "
            "sale «resultado»."
        )
    if "<<-" in limpio or "->>" in limpio:
        raise ValueError(
            "Tu código R usa asignación hacia fuera (<<- o ->>) y no se ha "
            "ejecutado: la pieza solo recibe «datos» y devuelve "
            "«resultado», sin tocar nada fuera."
        )
    if ":::" in limpio:
        raise ValueError(
            "Tu código R usa «:::» para llegar a lo interno de un paquete "
            "y no se ha ejecutado: solo se permite stats:: y graphics:: "
            "de R base, sin paquetes nuevos ni funciones de sistema "
            "escondidas."
        )
    permitidos = {"stats", "graphics", *paquetes_permitidos}
    sin_permitidos = limpio
    for paquete in permitidos:
        sin_permitidos = sin_permitidos.replace(f"{paquete}::", "")
    if "::" in sin_permitidos:
        raise ValueError(
            "Tu código R usa «::» para llegar a un paquete y no se ha "
            "ejecutado: solo se permite stats:: y graphics:: de R base "
            "(y, en código generado por la app, los paquetes declarados "
            "del catálogo cerrado), sin paquetes nuevos ni funciones de "
            "sistema escondidas."
        )
    # Llamadas y referencias: «f <- scan; f(...)» o «(system)(...)»
    # llegaban a la función sin llamarla por su nombre. Se prohíbe el
    # identificador suelto, salvo nombre de argumento («data = marco»,
    # «q = 1»: prohibirlos rompía el código que la propia app genera
    # para lm/glm/arima) y campo tras «$» o «@» («datos$file» es una
    # columna, no la función file()).
    # cat(..., file = "...") escribe en un archivo: se rechaza solo
    # esa forma; cat a secas sigue valiendo para depurar. Se mira el
    # paréntesis entero, con anidados, no hasta el primer «)».
    cat_con_archivo = False
    for coincidencia in re.finditer(r"\bcat\s*\(", limpio):
        profundidad = 0
        for indice in range(coincidencia.end() - 1, len(limpio)):
            if limpio[indice] == "(":
                profundidad += 1
            elif limpio[indice] == ")":
                profundidad -= 1
                if profundidad == 0:
                    if re.search(r"\bfile\s*=", limpio[coincidencia.end() : indice]):
                        cat_con_archivo = True
                    break
    if cat_con_archivo:
        raise ValueError(
            "Tu código R usa «cat» con «file =» para escribir en un "
            "archivo y no se ha ejecutado: en el banco solo entra una "
            "tabla («datos») y sale una tabla o resultado "
            "(«resultado»), sin archivos, red ni sistema."
        )
    referencias = set()
    for coincidencia in re.finditer(r"[A-Za-z.][A-Za-z0-9._]*", limpio):
        nombre = coincidencia.group(0)
        if nombre not in _FUNCIONES_R_PROHIBIDAS and not nombre.startswith(_PREFIJOS_R_PROHIBIDOS):
            continue
        antes = limpio[: coincidencia.start()].rstrip()
        despues = limpio[coincidencia.end() :].lstrip()
        if antes.endswith(("$", "@")):
            continue
        if despues.startswith("=") and not despues.startswith("=="):
            continue  # nombre de argumento o de elemento de lista
        referencias.add(nombre)
    prohibidas = sorted(referencias)
    if prohibidas:
        lista = ", ".join(f"«{nombre}»" for nombre in prohibidas[:5])
        raise ValueError(
            f"Tu código R usa {lista} y no se ha ejecutado: en el banco "
            "solo entra una tabla («datos») y sale una tabla o resultado "
            "(«resultado»), sin archivos, red ni sistema. Quita eso o "
            "vuelve al código generado; el resto del banco sigue igual."
        )


# Envoltorio en R del código tocado: lee «datos», evalúa el código en un
# entorno propio con lo peligroso tapado y escribe «resultado» ya
# comprobado. El error del código sale en un archivo aparte, en llano.
_PLANTILLA_CODIGO_BANCO = """
args <- commandArgs(trailingOnly = TRUE)
entrada <- args[1]; salida_tabla <- args[2]; salida_cifra <- args[3]
salida_error <- args[4]; ruta_codigo <- args[5]
semilla <- suppressWarnings(as.integer(args[6]))
if (is.na(semilla)) semilla <- 20261213L
fallar <- function(mensaje) {
  writeLines(substr(mensaje, 1, 500), salida_error, useBytes = TRUE)
  quit(save = "no", status = 3)
}
datos <- tryCatch(
  read.csv(entrada, colClasses = "character", check.names = FALSE,
           na.strings = c(""), encoding = "UTF-8",
           blank.lines.skip = FALSE),
  error = function(error) fallar("No se ha podido preparar la tabla de entrada."))
for (columna in names(datos)) {
  valores <- datos[[columna]]
  numeros <- suppressWarnings(as.numeric(valores))
  if (all(is.na(valores) | !is.na(numeros))) datos[[columna]] <- numeros
}
codigo <- paste(readLines(ruta_codigo, warn = FALSE, encoding = "UTF-8"),
                collapse = "\\n")
expresiones <- tryCatch(parse(text = codigo),
  error = function(error) fallar(paste0(
    "Tu código R no se entiende: ", conditionMessage(error))))
entorno <- new.env(parent = as.environment("package:stats"))
entorno$datos <- datos
tapadas <- c(__TAPADAS_R__)
for (nombre in tapadas) {
  entorno[[nombre]] <- local({
    n <- nombre
    function(...) stop(paste0("«", n, "» no se puede usar en el banco: ",
      "solo entra «datos» y sale «resultado», sin archivos, red ni sistema."))
  })
}
# cat sin archivo vale para depurar; con file= escribiría fuera.
entorno$cat <- function(..., file = "", sep = " ", fill = FALSE,
                        labels = NULL, append = FALSE) {
  if (!identical(file, "")) {
    stop("«cat» con «file =» no se puede usar en el banco: solo entra ",
         "«datos» y sale «resultado», sin archivos, red ni sistema.")
  }
  base::cat(..., file = "", sep = sep, fill = fill, labels = labels,
            append = append)
}
set.seed(semilla)
tryCatch(eval(expresiones, envir = entorno),
  error = function(error) fallar(conditionMessage(error)))
if (!exists("resultado", envir = entorno, inherits = FALSE)) {
  fallar(paste0("Tu código R no deja ningún «resultado»: asigna ",
    "resultado <- tu tabla (o list(tabla = ..., cifra = ...))."))
}
resultado <- get("resultado", envir = entorno, inherits = FALSE)
tabla <- NULL; cifra <- NULL
if (is.data.frame(resultado)) {
  tabla <- resultado
} else if (is.list(resultado) && !is.null(resultado$tabla)) {
  tabla <- resultado$tabla; cifra <- resultado$cifra
} else if (is.numeric(resultado) && !is.null(names(resultado))) {
  cifra <- resultado
  tabla <- data.frame(nombre = names(resultado),
                      valor = as.numeric(resultado),
                      stringsAsFactors = FALSE)
} else {
  fallar(paste0("«resultado» debe ser una tabla (data.frame), un vector ",
    "numérico con nombres o list(tabla = ..., cifra = ...)."))
}
if (!is.data.frame(tabla)) fallar("La tabla de «resultado» no es una tabla.")
if (nrow(tabla) > 100000 || ncol(tabla) > 200) {
  fallar(paste0("«resultado» es demasiado grande para la pieza ",
    "(tope: 100.000 filas y 200 columnas). Agrupa o filtra antes."))
}
for (columna in names(tabla)) {
  if (is.factor(tabla[[columna]])) tabla[[columna]] <- as.character(tabla[[columna]])
  if (is.list(tabla[[columna]])) {
    fallar("«resultado» lleva una columna que no es de valores simples.")
  }
}
write.csv(tabla, salida_tabla, row.names = FALSE, fileEncoding = "UTF-8")
if (!is.null(cifra)) {
  if (!is.numeric(cifra) || is.null(names(cifra))) {
    fallar("La cifra de «resultado» debe ser un vector numérico con nombres.")
  }
  lineas <- paste0(names(cifra), "=",
                   format(as.numeric(cifra), digits = 15, scientific = TRUE))
  writeLines(lineas, salida_cifra, useBytes = TRUE)
}
"""

# Las tapas del entorno salen de la misma lista que la validación
# estática: una sola fuente, sin divergencia entre lo que se prohíbe
# al escribir y lo que se tapa al ejecutar.
_PLANTILLA_CODIGO_BANCO = _PLANTILLA_CODIGO_BANCO.replace(
    "__TAPADAS_R__",
    ", ".join(f'"{nombre}"' for nombre in sorted(_FUNCIONES_R_PROHIBIDAS)),
)

# Plantilla cerrada de contingencia: lee las dos columnas y devuelve el
# valor p de chi-cuadrado o Fisher (simulado con semilla si se pide).
_PLANTILLA_CONTINGENCIA = """
args <- commandArgs(trailingOnly = TRUE)
entrada <- args[1]; salida <- args[2]; metodo <- args[3]
simular <- identical(args[4], "1")
semilla <- suppressWarnings(as.integer(args[5]))
if (is.na(semilla)) semilla <- 20261213L
datos <- read.csv(entrada, colClasses = "character", check.names = FALSE,
                  na.strings = c(""), encoding = "UTF-8",
                  blank.lines.skip = FALSE)
datos <- datos[!is.na(datos$en_filas) & !is.na(datos$en_columnas), , drop = FALSE]
cruce <- table(datos$en_filas, datos$en_columnas)
set.seed(semilla)
contraste <- if (identical(metodo, "fisher")) {
  fisher.test(cruce, simulate.p.value = simular, B = 10000)
} else {
  chisq.test(cruce, correct = FALSE, simulate.p.value = simular, B = 10000)
}
writeLines(paste0("p_valor=", format(contraste$p.value, digits = 15,
                                     scientific = TRUE)),
           salida, useBytes = TRUE)
"""

# Plantillas cerradas familia 2 (0.10.57). Mismo patrón: CSV temporal
# con columnas renombradas, R base, clave=valor de vuelta. El
# coeficiente, el ajuste y la previsión puntual ya los calculó la
# pieza; aquí solo viaja el contraste (intervalo, p, errores estándar
# e intervalo de predicción).
_PLANTILLA_CORRELACION = """
args <- commandArgs(trailingOnly = TRUE)
entrada <- args[1]; salida <- args[2]; metodo <- args[3]
datos <- read.csv(entrada, colClasses = "character", check.names = FALSE,
                  na.strings = c(""), encoding = "UTF-8",
                  blank.lines.skip = FALSE)
datos$x <- suppressWarnings(as.numeric(datos$x))
datos$y <- suppressWarnings(as.numeric(datos$y))
datos <- datos[!is.na(datos$x) & !is.na(datos$y), , drop = FALSE]
valores <- c()
if (metodo %in% c("ambos", "pearson")) {
  pearson <- cor.test(datos$x, datos$y, method = "pearson")
  valores <- c(valores,
    pearson_intervalo_min = unname(pearson$conf.int[1]),
    pearson_intervalo_max = unname(pearson$conf.int[2]),
    pearson_p = pearson$p.value)
}
if (metodo %in% c("ambos", "spearman")) {
  spearman <- suppressWarnings(cor.test(datos$x, datos$y, method = "spearman"))
  valores <- c(valores, spearman_p = spearman$p.value)
}
lineas <- paste0(names(valores), "=", format(valores, digits = 15, scientific = TRUE))
writeLines(lineas, salida, useBytes = TRUE)
"""

_PLANTILLA_REGRESION = """
args <- commandArgs(trailingOnly = TRUE)
entrada <- args[1]; salida <- args[2]
datos <- read.csv(entrada, colClasses = "character", check.names = FALSE,
                  na.strings = c(""), encoding = "UTF-8",
                  blank.lines.skip = FALSE)
for (columna in names(datos)) {
  datos[[columna]] <- suppressWarnings(as.numeric(datos[[columna]]))
}
datos <- datos[complete.cases(datos), , drop = FALSE]
predictoras <- setdiff(names(datos), "y")
modelo <- lm(reformulate(predictoras, response = "y"), data = datos)
resumen <- summary(modelo)
coeficientes <- resumen$coefficients
valores <- c()
for (i in seq_len(nrow(coeficientes))) {
  valores[paste0("coef_", i - 1, "_error")] <- coeficientes[i, "Std. Error"]
  valores[paste0("coef_", i - 1, "_t")] <- coeficientes[i, "t value"]
  valores[paste0("coef_", i - 1, "_p")] <- coeficientes[i, "Pr(>|t|)"]
}
valores["r2"] <- resumen$r.squared
valores["r2_ajustado"] <- resumen$adj.r.squared
valores["sigma"] <- resumen$sigma
f <- resumen$fstatistic
if (!is.null(f)) {
  valores["p_modelo"] <- pf(f[1], f[2], f[3], lower.tail = FALSE)
}
lineas <- paste0(names(valores), "=", format(valores, digits = 15, scientific = TRUE))
writeLines(lineas, salida, useBytes = TRUE)
"""

_PLANTILLA_SERIE_TEMPORAL = """
args <- commandArgs(trailingOnly = TRUE)
entrada <- args[1]; salida <- args[2]
periodo <- suppressWarnings(as.integer(args[3]))
pasos <- suppressWarnings(as.integer(args[4]))
if (is.na(periodo)) periodo <- 0L
if (is.na(pasos) || pasos < 1L) pasos <- 1L
datos <- read.csv(entrada, colClasses = "character", check.names = FALSE,
                  na.strings = c(""), encoding = "UTF-8",
                  blank.lines.skip = FALSE)
valores <- suppressWarnings(as.numeric(datos$valor))
valores <- valores[!is.na(valores)]
n <- length(valores); t <- seq_len(n)
if (periodo >= 2 && n >= 2 * periodo) {
  posicion <- factor((t - 1) %% periodo + 1)
  modelo <- lm(valores ~ t + posicion)
  futuro <- data.frame(t = (n + 1):(n + pasos),
    posicion = factor(((n + 1):(n + pasos) - 1) %% periodo + 1,
                      levels = levels(posicion)))
} else {
  modelo <- lm(valores ~ t)
  futuro <- data.frame(t = (n + 1):(n + pasos))
}
prevision <- predict(modelo, newdata = futuro,
                     interval = "prediction", level = 0.95)
salida_valores <- c()
for (i in seq_len(pasos)) {
  salida_valores[paste0("prev_", i)] <- prevision[i, "fit"]
  salida_valores[paste0("prev_", i, "_min")] <- prevision[i, "lwr"]
  salida_valores[paste0("prev_", i, "_max")] <- prevision[i, "upr"]
}
lineas <- paste0(names(salida_valores), "=",
                 format(salida_valores, digits = 15, scientific = TRUE))
writeLines(lineas, salida, useBytes = TRUE)
"""


def en_contenedor() -> bool:
    """True si la app corre dentro de un contenedor (Docker o similar).

    Dentro de un contenedor la app no puede instalar nada en el sistema
    del usuario que abre el navegador: el aviso permanente de que
    falta R lleva «Instalación automática de R», pero al pulsarlo en
    Docker se explica el camino bueno (iniciar.bat) en vez de
    prometer lo imposible o devolver pasos de apt que el usuario sin
    privilegios del contenedor ni siquiera puede seguir.
    La imagen Docker lo declara con ``ETLMASTER_EN_CONTENEDOR=1``; sin
    esa variable se miran las marcas habituales del entorno.
    """
    declarado = os.environ.get("ETLMASTER_EN_CONTENEDOR", "").strip().lower()
    if declarado in ("1", "true", "si", "sí"):
        return True
    if declarado in ("0", "false", "no"):
        return False
    if Path("/.dockerenv").exists() or Path("/run/.containerenv").exists():
        return True
    try:
        cgroup = Path("/proc/1/cgroup").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    return any(marca in cgroup for marca in ("docker", "containerd", "kubepods", "lxc"))


# Mensaje único para el camino Docker: en llano, con el camino correcto.
MENSAJE_R_EN_DOCKER = (
    "En espera: falta R en esta copia de Docker. R es una dependencia "
    "externa guiada, no viene incluido en ETLMaster, y desde el "
    "contenedor no se puede instalar en tu Windows; además, un R "
    "instalado en tu Windows no lo vería el contenedor. El dashboard "
    "funciona perfecto sin R y el resto también; solo esperan en ámbar "
    "las piezas que contrastan o ejecutan código R. Si quieres que "
    "calculen con R, arranca ETLMaster con iniciar.bat en tu Windows "
    "y pulsa ahí «Instalación automática de R» en el aviso: ahí sí se "
    "descarga de CRAN y se instala en la carpeta de datos de la app, "
    "sin permisos de administrador."
)

# Significado llano de los códigos de salida del instalador de R
# (Inno Setup), para no tirar el código a la basura al fallar.
_SIGNIFICADO_CODIGO_INSTALADOR = {
    1: "el instalador no ha podido ni arrancar",
    2: "la instalación se ha cancelado antes de empezar",
    3: "ha habido un error grave preparando la instalación",
    4: "ha habido un error grave durante la instalación",
    5: "la instalación se ha cancelado mientras instalaba",
}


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


MEMORIA_LIMITE_CODIGO_R_MB = 2048


def _limites_codigo_banco(tiempo_limite: int):
    """Límites memoria/CPU/archivo para el hijo de código del banco.

    Devuelve la función ``preexec_fn`` o ``None`` si el sistema no
    tiene ``resource`` (Windows: queda el límite de tiempo, declarado
    en la interfaz). Memoria generosa para R base; lo que se busca es
    que un código que se desboca muera en su pieza, no en la app.
    """
    try:
        import resource
    except ImportError:
        return None

    def aplicar() -> None:
        memoria = MEMORIA_LIMITE_CODIGO_R_MB * 1024 * 1024
        resource.setrlimit(resource.RLIMIT_AS, (memoria, memoria))
        resource.setrlimit(resource.RLIMIT_CPU, (tiempo_limite + 5, tiempo_limite + 10))
        resource.setrlimit(resource.RLIMIT_FSIZE, (256 * 1024 * 1024,) * 2)
        resource.setrlimit(resource.RLIMIT_NOFILE, (256, 256))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))

    return aplicar


class MotorRscript:
    """Motor R real: detecta, comprueba, instala y analiza con Rscript."""

    def __init__(
        self,
        rscript_path: str = "",
        datos_dir: str | Path | None = None,
        paquetes: dict[str, str] | None = None,
        huellas_paquetes: dict[str, str] | None = None,
        tiempo_limite: int = TIEMPO_LIMITE_SEGUNDOS,
        plataforma: str | None = None,
        contenedor: bool | None = None,
        modo_servidor: bool = False,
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
            huellas_paquetes: SHA-256 fijado del tarball de cada paquete;
                por defecto ``PAQUETES_R_SHA256``. Sin huella no se instala.
            tiempo_limite: segundos máximos por análisis.
            plataforma: sistema donde corre la app (``win32`` habilita la
                instalación guiada); por defecto el real. Inyectable
                para probar el flujo Windows con simulación.
            contenedor: True si la app corre en Docker; por defecto se
                detecta. Inyectable para pruebas.
            modo_servidor: True en el servicio multi-cliente: sin
                instalación automática (solo administración, fuera de
                la aplicación) y ejecución con temporales, HOME y
                biblioteca de paquetes dentro de la carpeta de la
                cuenta (``datos_dir``).
        """
        self.rscript_path = rscript_path
        self.modo_servidor = modo_servidor
        self.plataforma = plataforma or sys.platform
        self._contenedor_forzado = contenedor
        self.datos_dir = Path(datos_dir).expanduser() if datos_dir else Path.home() / ".etlmaster"
        # Instalación guiada: un solo intento a la vez y progreso visible.
        # Sin esto, repetir el clic mientras descargaba lanzaba una
        # segunda descarga sobre el mismo archivo y ambas se estropeaban.
        self._bloqueo_instalacion = threading.Lock()
        self._hilo_instalacion: threading.Thread | None = None
        self._progreso: dict = {
            "fase": "sin_empezar",
            "mensaje": "",
            "porcentaje": None,
            "bytes_descargados": None,
            "bytes_totales": None,
            "error": None,
            "resultado": None,
        }
        self._progreso_iniciado_en: float | None = None
        self.paquetes = dict(PAQUETES_R if paquetes is None else paquetes)
        self.huellas_paquetes = dict(
            PAQUETES_R_SHA256 if huellas_paquetes is None else huellas_paquetes
        )
        for paquete, version in self.paquetes.items():
            if not _PATRON_PAQUETE_R.fullmatch(paquete) or not _PATRON_VERSION_R.fullmatch(version):
                raise ValueError(f"Paquete de R no válido: «{paquete}» {version}.")
        for paquete, huella in self.huellas_paquetes.items():
            if not re.fullmatch(r"[0-9a-f]{64}", huella or ""):
                raise ValueError(f"Huella SHA-256 no válida para el paquete «{paquete}».")
        if not 1 <= tiempo_limite <= TIEMPO_LIMITE_INSTALACION_SEGUNDOS:
            raise ValueError("El tiempo límite de R debe estar entre 1 y 900 segundos.")
        self.tiempo_limite = tiempo_limite

    # -- Detección --------------------------------------------------------

    @property
    def carpeta_paquetes(self) -> Path:
        """Biblioteca de paquetes de R gestionada por la app."""
        return self.datos_dir / "r-paquetes"

    @property
    def en_contenedor(self) -> bool:
        """True si la app corre en Docker (detectado o forzado en pruebas)."""
        if self._contenedor_forzado is not None:
            return self._contenedor_forzado
        return en_contenedor()

    @property
    def entorno(self) -> str:
        """``docker``, ``windows`` u ``otro``: decide qué promete la UI."""
        if self.en_contenedor:
            return "docker"
        return "windows" if self.plataforma == "win32" else "otro"

    @property
    def instalacion_guiada_posible(self) -> bool:
        """Solo en Windows sin Docker el botón puede instalar de verdad.

        En modo servidor nunca: instalar es cosa de administración.
        """
        return not self.modo_servidor and self.entorno == "windows"

    @property
    def carpeta_temporales(self) -> Path:
        """Temporales de ejecución de R de esta cuenta (modo servidor)."""
        return self.datos_dir / "tmp-r"

    def _temporal(self, prefijo: str) -> tempfile.TemporaryDirectory:
        """Carpeta temporal de una ejecución de R.

        En modo servidor vive dentro de la carpeta de la cuenta, no
        en el temporal compartido del sistema; en local, como siempre.
        """
        if self.modo_servidor:
            self.carpeta_temporales.mkdir(parents=True, exist_ok=True)
            return tempfile.TemporaryDirectory(prefix=prefijo, dir=self.carpeta_temporales)
        return tempfile.TemporaryDirectory(prefix=prefijo)

    def _sin_instalacion_en_servidor(self) -> None:
        if self.modo_servidor:
            raise ValueError(
                "En el servicio web la instalación automática de R está "
                "desactivada: solo quien administra el servidor puede "
                "instalarlo fuera de la aplicación. El resto funciona sin R."
            )

    def _rscript_portable(self) -> Path:
        """Ruta del Rscript del R portable de la instalación guiada."""
        nombre = "Rscript.exe" if self.plataforma == "win32" else "Rscript"
        return self.datos_dir / "r" / "bin" / nombre

    def _rscript_portable_x64(self) -> Path:
        """Ruta del Rscript de 64 bits del R portable (instalador Windows)."""
        nombre = "Rscript.exe" if self.plataforma == "win32" else "Rscript"
        return self.datos_dir / "r" / "bin" / "x64" / nombre

    def _rscript_registro_windows(self) -> str | None:
        """Busca R en el registro de Windows (solo se ejecuta allí).

        Defensivo: cualquier fallo del registro (clave ausente, permisos,
        valor raro) devuelve ``None`` y el estado se dice en lenguaje
        llano, nunca una excepción sin respuesta en Ajustes y ayuda. Se
        miran la máquina y el usuario, y ``bin`` y ``bin\\x64``.

        La ruta no cuelga de ``R`` directamente: el instalador escribe
        ``R\\Current Version`` y ``R\\<versión>\\InstallPath`` (y lo mismo
        bajo ``R64``). Leer ``InstallPath`` de ``R`` a secas, como se
        hacía, no encontraba nunca un R instalado a mano.
        """
        if self.plataforma != "win32":
            return None
        try:
            import winreg

            for raiz in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
                for base in (r"SOFTWARE\R-core\R", r"SOFTWARE\R-core\R64"):
                    for ruta in self._rutas_registro_windows(winreg, raiz, base):
                        for candidato in (
                            Path(ruta) / "bin" / "Rscript.exe",
                            Path(ruta) / "bin" / "x64" / "Rscript.exe",
                        ):
                            if candidato.is_file():
                                return str(candidato)
        except Exception:  # noqa: BLE001 - el registro no debe tumbar el estado
            return None
        return None

    @staticmethod
    def _rutas_registro_windows(winreg, raiz, base: str) -> list[str]:
        """InstallPath de la versión actual y de cada subclave de versión."""
        rutas: list[str] = []
        try:
            with winreg.OpenKey(raiz, base) as clave:
                try:
                    version, _tipo = winreg.QueryValueEx(clave, "Current Version")
                    subclaves = [str(version)]
                except OSError:
                    subclaves = []
                indice = 0
                while True:
                    try:
                        nombre = winreg.EnumKey(clave, indice)
                    except OSError:
                        break
                    if nombre not in subclaves:
                        subclaves.append(nombre)
                    indice += 1
        except OSError:
            return rutas
        for subclave in subclaves:
            try:
                with winreg.OpenKey(raiz, base + "\\" + subclave) as clave:
                    ruta, _tipo = winreg.QueryValueEx(clave, "InstallPath")
            except OSError:
                continue
            if ruta and str(ruta) not in rutas:
                rutas.append(str(ruta))
        return rutas

    def _rscript_carpetas_habituales_windows(self) -> str | None:
        """R instalado a mano en su sitio habitual, sin pasar por registro.

        Desde R 4.2 el instalador sin administrador deja R en
        ``%LOCALAPPDATA%\\Programs\\R\\R-<versión>`` y con administrador
        en ``Program Files\\R\\R-<versión>``. Si el usuario desmarcó
        guardar la versión en el registro, esta es la única pista; sin
        mirarla, «instálalo tú y la app lo detectará sola» era falso.
        """
        if self.plataforma != "win32":
            return None
        bases: list[Path] = []
        local = os.environ.get("LOCALAPPDATA")
        if local:
            bases.append(Path(local) / "Programs" / "R")
        for variable in ("ProgramFiles", "ProgramFiles(x86)"):
            valor = os.environ.get(variable)
            if valor:
                bases.append(Path(valor) / "R")
        for base in bases:
            try:
                versiones = sorted(
                    (carpeta for carpeta in base.iterdir() if carpeta.is_dir()),
                    key=lambda carpeta: carpeta.name,
                    reverse=True,
                )
            except OSError:
                continue
            for carpeta in versiones:
                for candidato in (
                    carpeta / "bin" / "Rscript.exe",
                    carpeta / "bin" / "x64" / "Rscript.exe",
                ):
                    if candidato.is_file():
                        return str(candidato)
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
        habitual = self._rscript_carpetas_habituales_windows()
        if (
            habitual
            and self._es_ejecutable(habitual)
            and all(habitual != ruta for _origen, ruta in candidatos)
        ):
            candidatos.append(("instalado en Windows", habitual))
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
            # R en Windows busca su biblioteca personal bajo LOCALAPPDATA
            # y el perfil bajo APPDATA; sin ellas puede no arrancar igual
            # que en la consola del usuario.
            "APPDATA",
            "LOCALAPPDATA",
            "USERNAME",
        )
        entorno = {clave: os.environ[clave] for clave in permitidas if clave in os.environ}
        if sys.platform != "win32":
            # Con locale POSIX/C, R leía «sí» como bytes sueltos y el
            # binomial contaba 0 éxitos en silencio. Se fuerza UTF-8
            # en el proceso R, venga lo que venga del entorno.
            entorno["LANG"] = "C.UTF-8"
            entorno["LC_ALL"] = "C.UTF-8"
        entorno["R_LIBS_USER"] = str(self.carpeta_paquetes)
        if self.modo_servidor:
            # Ni HOME ni temporales compartidos entre cuentas.
            self.carpeta_temporales.mkdir(parents=True, exist_ok=True)
            entorno["HOME"] = str(self.datos_dir)
            entorno["TMPDIR"] = str(self.carpeta_temporales)
            entorno["TMP"] = str(self.carpeta_temporales)
            entorno["TEMP"] = str(self.carpeta_temporales)
        return entorno

    def _entorno_instalador(self) -> dict[str, str]:
        """Entorno para el instalador de R y para PowerShell (firma).

        Lista blanca de variables del sistema, sin secretos de la app.
        El instalador (Inno Setup) y PowerShell necesitan las carpetas
        del usuario y del sistema (APPDATA, LOCALAPPDATA, ProgramData,
        ProgramFiles…): lanzar el instalador con el entorno mínimo de
        Rscript lo dejaba sin saber dónde están esas carpetas.
        """
        permitidas = (
            "PATH",
            "PATHEXT",
            "HOME",
            "USERPROFILE",
            "USERNAME",
            "USERDOMAIN",
            "HOMEDRIVE",
            "HOMEPATH",
            "APPDATA",
            "LOCALAPPDATA",
            "PROGRAMDATA",
            "PROGRAMFILES",
            "PROGRAMFILES(X86)",
            "COMMONPROGRAMFILES",
            "COMMONPROGRAMFILES(X86)",
            "TEMP",
            "TMP",
            "SYSTEMROOT",
            "WINDIR",
            "COMSPEC",
            "OS",
            "PROCESSOR_ARCHITECTURE",
            "PROCESSOR_IDENTIFIER",
            "NUMBER_OF_PROCESSORS",
            "LANG",
            "LC_ALL",
        )
        # En Windows las claves del entorno no distinguen mayúsculas:
        # se busca cada permitida sin importar cómo venga escrita.
        por_mayusculas = {clave.upper(): valor for clave, valor in os.environ.items()}
        return {
            clave: por_mayusculas[clave.upper()]
            for clave in permitidas
            if clave.upper() in por_mayusculas
        }

    def _comando_aislado(
        self,
        bwrap: str,
        comando: list[str],
        carpeta: str,
        carpetas_aislamiento: tuple[Path, ...],
        rscript: str,
    ) -> list[str]:
        """Comando bubblewrap con el disco casi vacío, no solo lectura.

        Antes se montaba ``/`` entero en solo lectura: el código que
        escapara de la validación podía LEER /etc/passwd y las
        carpetas de otras cuentas. Ahora dentro solo existe /usr
        (R y sus bibliotecas), lo mínimo de /etc para que R arranque
        (/etc/R, alternatives, ld.so.cache, hora local), /dev, un
        /tmp vacío y la carpeta temporal de esta ejecución. Sin red
        (``--unshare-all``) y sin /proc. La biblioteca de paquetes
        de la propia cuenta y un Rscript fuera de /usr se montan en
        solo lectura en su ruta; nada más de la cuenta entra.
        """
        argumentos = [bwrap, "--ro-bind", "/usr", "/usr"]
        for nombre in ("bin", "lib", "lib64", "sbin"):
            ruta = Path("/") / nombre
            if ruta.is_symlink():
                argumentos += ["--symlink", os.readlink(ruta), str(ruta)]
            elif ruta.is_dir():
                argumentos += ["--ro-bind", str(ruta), str(ruta)]
        argumentos += ["--dev", "/dev", "--tmpfs", "/tmp", "--tmpfs", "/etc"]
        for ruta_etc in (
            "/etc/R",
            "/etc/alternatives",
            "/etc/ld.so.cache",
            "/etc/localtime",
            "/etc/timezone",
        ):
            if Path(ruta_etc).exists():
                argumentos += ["--ro-bind", ruta_etc, ruta_etc]
        # Rscript fuera de /usr (R portable de la cuenta, /opt…): se
        # monta solo su prefijo de instalación, en solo lectura.
        ruta_rscript = Path(rscript)
        if not str(ruta_rscript).startswith("/usr/"):
            prefijo = ruta_rscript.parent.parent
            if prefijo.name == "bin":
                prefijo = prefijo.parent
            if len(prefijo.parts) >= 3 and prefijo.is_dir():
                argumentos += ["--ro-bind", str(prefijo), str(prefijo)]
        if self.carpeta_paquetes.is_dir():
            argumentos += [
                "--ro-bind",
                str(self.carpeta_paquetes),
                str(self.carpeta_paquetes),
            ]
        argumentos += ["--bind", carpeta, carpeta]
        for extra in carpetas_aislamiento:
            if str(extra) != carpeta:
                argumentos += ["--bind", str(extra), str(extra)]
        argumentos += [
            "--unshare-all",
            "--die-with-parent",
            "--chdir",
            carpeta,
            *comando,
        ]
        return argumentos

    def _ejecutar(
        self,
        rscript: str,
        script: str,
        argumentos: list[str],
        tiempo_limite: int,
        aislar: bool = False,
        carpetas_aislamiento: tuple[Path, ...] = (),
    ) -> subprocess.CompletedProcess[str]:
        """Ejecuta un guion R con Rscript, sin shell y con límite.

        La salida va a archivos temporales con tope de lectura: un R que
        escupa megabytes no llena la memoria de la app. Al pasar el
        tiempo límite se mata el árbol de procesos, no solo Rscript.

        Raises:
            ValueError: si R no arranca o se pasa del tiempo límite, en
                lenguaje llano.
        """
        with self._temporal("etlmaster-r-") as carpeta:
            ruta_script = Path(carpeta) / "analisis.R"
            ruta_script.write_text(script, encoding="utf-8")
            salida_path = Path(carpeta) / "salida.txt"
            errores_path = Path(carpeta) / "errores.txt"
            try:
                with salida_path.open("wb") as salida_f, errores_path.open("wb") as errores_f:
                    comando = [rscript, "--vanilla", str(ruta_script), *argumentos]
                    entorno = self._entorno()
                    if aislar:
                        bwrap = shutil.which("bwrap") if sys.platform != "win32" else None
                        if bwrap:
                            comando = self._comando_aislado(
                                bwrap, comando, carpeta, carpetas_aislamiento, rscript
                            )
                            # Dentro del aislamiento solo existe la
                            # carpeta temporal: HOME y temporales ahí.
                            entorno["HOME"] = carpeta
                            entorno["TMPDIR"] = carpeta
                            entorno["TMP"] = carpeta
                            entorno["TEMP"] = carpeta
                            if not self.carpeta_paquetes.is_dir():
                                entorno["R_LIBS_USER"] = str(Path(carpeta) / "r-paquetes")
                        elif self.modo_servidor:
                            # Fallar cerrado: en el servicio web el
                            # código R de una cuenta no corre sin
                            # aislamiento del sistema de archivos y la
                            # red, aunque pase la validación estática.
                            raise ValueError(
                                "En el servicio web el código R solo se ejecuta "
                                "con aislamiento (bubblewrap) y en este servidor "
                                "no está disponible, así que esta pieza no se ha "
                                "calculado. El resto del banco y el dashboard "
                                "funcionan sin R; pide a quien administra el "
                                "servidor que instale bubblewrap."
                            )
                    proceso = subprocess.Popen(
                        comando,
                        stdout=salida_f,
                        stderr=errores_f,
                        stdin=subprocess.DEVNULL,
                        cwd=carpeta,
                        env=entorno,
                        start_new_session=sys.platform != "win32",
                        preexec_fn=(
                            _limites_codigo_banco(tiempo_limite)
                            if aislar and sys.platform != "win32"
                            else None
                        ),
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
                    "No se ha podido arrancar R en este equipo. "
                    "Revisa su estado en Ajustes y ayuda."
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

    def _con_entorno(self, estado: dict) -> dict:
        """Añade entorno, si el botón puede instalar y el progreso vivo."""
        return {
            **estado,
            "entorno": self.entorno,
            "modo_servidor": self.modo_servidor,
            "instalacion_automatica": not self.modo_servidor,
            "instalacion_guiada_posible": self.instalacion_guiada_posible,
            "instalacion": self.progreso_instalacion_r(),
            "verificacion_descarga": verificacion_descarga_r(),
        }

    def progreso_instalacion_r(self) -> dict:
        """Progreso de la instalación guiada, para pintarlo en Ajustes y ayuda.

        La descarga son unos 91 MB y la instalación tarda: sin progreso
        visible el usuario solo veía un mensaje fijo, repetía el clic o
        comprobaba y seguía «no encontrado». Esto responde al instante,
        también tras recargar la página.
        """
        progreso = dict(self._progreso)
        progreso["en_curso"] = progreso["fase"] not in (
            "sin_empezar",
            "listo",
            "error",
            "pasos",
        )
        progreso["segundos"] = (
            round(time.monotonic() - self._progreso_iniciado_en)
            if self._progreso_iniciado_en is not None
            else None
        )
        return progreso

    def _fijar_progreso(self, fase: str, mensaje: str, **extra) -> dict:
        """Actualiza el progreso visible y lo devuelve."""
        if fase not in ("listo", "error", "pasos") and self._progreso["fase"] in (
            "sin_empezar",
            "listo",
            "error",
            "pasos",
        ):
            self._progreso_iniciado_en = time.monotonic()
            self._progreso["error"] = None
            self._progreso["resultado"] = None
        self._progreso.update({"fase": fase, "mensaje": mensaje, **extra})
        return self.progreso_instalacion_r()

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
                "R no encontrado en este equipo. R es una dependencia "
                "externa guiada, no viene incluido en ETLMaster. El "
                "dashboard funciona perfecto sin R; solo las piezas del "
                "banco que contrastan o llevan código R tocado lo "
                "necesitan, y quedan en espera en ámbar con sus "
                "descriptivos. Pulsa «Instalación automática de R» en "
                "este aviso para instalarlo con tu permiso."
            )
            pasos: list[str] = []
            if self.rscript_path:
                mensaje = (
                    "La ruta de R configurada en ETLMASTER_RSCRIPT no "
                    f"existe o no se puede ejecutar: «{self.rscript_path}». "
                    "Corrígela en el .env o quita la variable para que la "
                    "app busque R sola. El dashboard funciona perfecto sin R. "
                    "Si prefieres la instalación guiada, pulsa "
                    "«Instalación automática de R» en este aviso."
                )
            if self.en_contenedor:
                # En Docker el botón del aviso no promete lo
                # imposible: se dice en llano y se da el camino bueno.
                mensaje = MENSAJE_R_EN_DOCKER
                if self.rscript_path:
                    mensaje += (
                        f" Además, la ruta configurada en ETLMASTER_RSCRIPT "
                        f"(«{self.rscript_path}») no existe dentro del contenedor."
                    )
            return self._con_entorno(
                {
                    "disponible": False,
                    "estado": "no_encontrado",
                    "mensaje": mensaje,
                    "version": None,
                    "origen": None,
                    "paquetes_faltantes": [],
                    "paquetes_detalle": [],
                    "arreglo": None if (self.en_contenedor or self.modo_servidor) else "instalar_r",
                    "enlace_oficial": ENLACE_OFICIAL_R,
                    "pasos": pasos,
                }
            )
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
                return self._con_entorno(
                    {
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
                )
            return self._con_entorno(
                {
                    "disponible": True,
                    "estado": "listo",
                    "mensaje": (
                        f"R listo ({origen}): R es el lenguaje del banco; las piezas "
                        "pueden contrastar y ejecutar su código R."
                    ),
                    "version": version,
                    "origen": origen,
                    "ruta": rscript,
                    "paquetes_faltantes": [],
                    "paquetes_detalle": detalle,
                    "arreglo": None,
                    "enlace_oficial": ENLACE_OFICIAL_R,
                }
            )
        mensaje = (
            (ultimo_error + " " if ultimo_error else "")
            + "Revisa su instalación o pulsa «Instalación automática "
            "de R» en este aviso para instalarlo de nuevo con tu "
            "permiso. El dashboard funciona perfecto sin R."
        )
        if self.en_contenedor:
            mensaje = MENSAJE_R_EN_DOCKER
        return self._con_entorno(
            {
                "disponible": False,
                "estado": "no_encontrado",
                "mensaje": mensaje,
                "version": None,
                "origen": None,
                "paquetes_faltantes": [],
                "paquetes_detalle": [],
                "arreglo": None if (self.en_contenedor or self.modo_servidor) else "instalar_r",
                "enlace_oficial": ENLACE_OFICIAL_R,
                "pasos": [],
            }
        )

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
                convertido = convertir(valor, _tipo_numerico_r(tabla, campo_medida))
            except ValueError:
                malos.append(valor)
                continue
            grupo = fila.get(campo_grupo)
            filas_csv.append(
                {
                    "grupo": "" if es_vacio(grupo) else etiqueta_grupo(grupo),
                    "valor": repr(float(convertido)),  # type: ignore[arg-type]
                }
            )
        if malos:
            raise error_valores_que_no_encajan(
                campo_medida, malos, _tipo_numerico_r(tabla, campo_medida)
            )
        candidatos = self.candidatos_rscript()
        if not candidatos:
            raise ValueError(
                "R no encontrado en este equipo, así que este elemento no "
                "se puede calcular. El resto del dashboard sigue igual. "
                "Pulsa «Instalación automática de R» en este aviso para "
                "instalarlo con tu permiso."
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
        with self._temporal("etlmaster-r-datos-") as carpeta:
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
                    "Revisa el estado de R en Ajustes y ayuda."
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

    def comparar_grupos(
        self,
        tabla: Tabla,
        columna_grupo: str,
        columna_valor: str,
        grupo_a: str,
        grupo_b: str,
    ) -> dict:
        """Contrasta dos grupos con R base vía Rscript.

        Welch (no exige varianzas iguales), Mann-Whitney como alternativa
        sin suponer campana y Shapiro-Wilk por grupo para el supuesto de
        forma. Los datos viajan por CSV temporal con columnas renombradas
        (``grupo``/``valor``); el proceso corre sin shell, con tiempo
        límite y entorno mínimo, igual que el análisis del dashboard.

        Args:
            tabla: tabla que llega a la pieza.
            columna_grupo: columna que separa los grupos.
            columna_valor: columna numérica comparada.
            grupo_a: primer grupo (referencia).
            grupo_b: segundo grupo; la diferencia es B menos A.

        Returns:
            Dict con ``intervalo_min``, ``intervalo_max``, ``p_valor``,
            ``p_valor_mann_whitney``, ``shapiro_a`` y ``shapiro_b``
            (estos dos últimos pueden faltar si el grupo es muy pequeño
            o muy grande para Shapiro).

        Raises:
            ValueError: si R no está disponible o el contraste falla,
                con el motivo en lenguaje llano. El fallo queda aislado
                a esta pieza: el resto del banco sigue igual.
        """
        if len(tabla.filas) > MAX_FILAS_ANALISIS_R:
            raise ValueError(
                f"Comparar grupos admite hasta {MAX_FILAS_ANALISIS_R:,} filas "
                "y la tabla que llega tiene más. Filtra o agrupa antes de comparar."
            )
        for campo in (columna_grupo, columna_valor):
            if tabla.columna(campo) is None:
                raise ValueError(f"El campo «{campo}» no está en la tabla que llega.")
        filas_csv: list[dict[str, str]] = []
        malos: list[Valor] = []
        tipo_grupo = tabla.columna(columna_grupo).tipo  # type: ignore[union-attr]
        registro_grupos: dict = {}
        # Grupo elegido con otra escritura = mismo grupo según tipo.
        claves_elegidas = {
            clave_canonica(grupo_a, tipo_grupo),
            clave_canonica(grupo_b, tipo_grupo),
        }
        for fila in tabla.filas:
            grupo = fila.get(columna_grupo)
            valor = fila.get(columna_valor)
            if es_vacio(grupo) or es_vacio(valor):
                continue
            try:
                convertido = convertir(valor, _tipo_numerico_r(tabla, columna_valor))
            except ValueError:
                malos.append(valor)
                continue
            # La misma etiqueta canónica que enseña la pieza: la
            # misma fecha/número escrito de otra manera es un grupo,
            # y «sin valor» escrito se distingue del hueco vacío.
            etiqueta = etiqueta_canonica(grupo, tipo_grupo, registro_grupos)
            if (
                etiqueta not in (grupo_a, grupo_b)
                and clave_canonica(grupo, tipo_grupo) not in claves_elegidas
            ):
                continue
            # A R viaja la etiqueta elegida, para que su a/b sean los
            # de la pieza aunque la primera escritura fuera otra.
            if clave_canonica(grupo, tipo_grupo) == clave_canonica(grupo_a, tipo_grupo):
                etiqueta = grupo_a
            elif clave_canonica(grupo, tipo_grupo) == clave_canonica(grupo_b, tipo_grupo):
                etiqueta = grupo_b
            filas_csv.append(
                {"grupo": etiqueta, "valor": repr(float(convertido))}  # type: ignore[arg-type]
            )
        if malos:
            raise error_valores_que_no_encajan(
                columna_valor, malos, _tipo_numerico_r(tabla, columna_valor)
            )
        # Grupo pequeño o constante en los dos: error en llano aquí,
        # no el fallo genérico de R («essentially constant» en inglés
        # tras el proceso). Un solo grupo constante sí se contrasta.
        if grupo_a == grupo_b:
            raise ValueError(
                f"Elige dos grupos distintos para comparar: «{grupo_a}» "
                "contra sí mismo no es una comparación."
            )
        valores_por_grupo = {
            grupo: [float(fila["valor"]) for fila in filas_csv if fila["grupo"] == grupo]
            for grupo in (grupo_a, grupo_b)
        }
        if any(len(valores) < 2 for valores in valores_por_grupo.values()):
            raise ValueError(
                "No se puede contrastar: un grupo tiene menos de 2 filas "
                f"usadas («{grupo_a}»: {len(valores_por_grupo[grupo_a])}, "
                f"«{grupo_b}»: {len(valores_por_grupo[grupo_b])}). "
                "Añade filas o elige otros grupos."
            )
        if all(len(set(valores)) < 2 for valores in valores_por_grupo.values()):
            raise ValueError(
                "No se puede contrastar: en los dos grupos todos los "
                "valores son iguales, así que no hay variación que comparar."
            )
        candidatos = self.candidatos_rscript()
        if not candidatos:
            raise ValueError(
                "R no encontrado en este equipo, así que esta pieza no se "
                "puede contrastar. El resto del banco y el dashboard "
                "funcionan perfectos sin R. Pulsa «Instalación "
                "automática de R» en este aviso para instalarlo con "
                "tu permiso."
            )
        with self._temporal("etlmaster-r-comparar-") as carpeta:
            entrada = Path(carpeta) / "datos.csv"
            salida = Path(carpeta) / "resultado.txt"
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
                        _PLANTILLA_COMPARAR_GRUPOS,
                        [str(entrada), str(salida), grupo_a, grupo_b],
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
                    "El contraste con R ha fallado y esta pieza no se ha "
                    "calculado. Revisa el estado de R en Ajustes y ayuda."
                )
            texto = salida.read_text(encoding="utf-8", errors="replace")
        contraste: dict[str, float] = {}
        for linea in texto.splitlines():
            clave, separador, valor = linea.partition("=")
            if not separador:
                continue
            try:
                numero = float(valor.strip())
            except ValueError:
                continue
            if numero == numero:  # NA de R llega como NaN: no se enseña
                contraste[clave.strip()] = numero
        if "p_valor" not in contraste:
            raise ValueError(
                "El contraste con R no ha devuelto un resultado que se "
                "entienda y esta pieza no se ha calculado."
            )
        return contraste

    def contingencia(
        self,
        tabla: Tabla,
        columna_filas: str,
        columna_columnas: str,
        metodo: str,
        simular: bool,
        semilla: int,
    ) -> dict:
        """Valor p del cruce de dos columnas con R base.

        Chi-cuadrado sin corrección de Yates o Fisher; con p simulado
        y semilla visible cuando los esperados son pequeños o Fisher
        cruza más de 2x2. Los conteos y supuestos ya los calculó la
        pieza; aquí solo viaja el contraste.

        Args:
            tabla: tabla que llega a la pieza.
            columna_filas: columna de las filas del cruce.
            columna_columnas: columna de las columnas del cruce.
            metodo: ``chi_cuadrado`` o ``fisher`` (ya decidido).
            simular: True si el p se simula.
            semilla: semilla visible de la simulación.

        Returns:
            Dict con ``p_valor``.

        Raises:
            ValueError: si R falta o el contraste falla, en llano y
                aislado a esta pieza.
        """
        if len(tabla.filas) > MAX_FILAS_ANALISIS_R:
            raise ValueError(
                f"La tabla de contingencia admite hasta {MAX_FILAS_ANALISIS_R:,} "
                "filas y la tabla que llega tiene más. Filtra o agrupa antes."
            )
        for campo in (columna_filas, columna_columnas):
            if tabla.columna(campo) is None:
                raise ValueError(f"El campo «{campo}» no está en la tabla que llega.")
        filas_csv: list[dict[str, str]] = []
        registro_filas: dict = {}
        registro_columnas: dict = {}
        tipo_filas = tabla.columna(columna_filas).tipo  # type: ignore[union-attr]
        tipo_columnas = tabla.columna(columna_columnas).tipo  # type: ignore[union-attr]
        for fila in tabla.filas:
            valor_fila = fila.get(columna_filas)
            valor_columna = fila.get(columna_columnas)
            if es_vacio(valor_fila) or es_vacio(valor_columna):
                continue
            # Misma categoría escrita de otra manera según su tipo
            # (fecha, número): un solo nivel en el cruce de R, como
            # en los conteos de la pieza.
            filas_csv.append(
                {
                    "en_filas": etiqueta_canonica(valor_fila, tipo_filas, registro_filas),
                    "en_columnas": etiqueta_canonica(
                        valor_columna, tipo_columnas, registro_columnas
                    ),
                }
            )
        candidatos = self.candidatos_rscript()
        if not candidatos:
            raise ValueError(
                "R no encontrado en este equipo, así que esta pieza no se "
                "puede contrastar. El resto del banco y el dashboard "
                "funcionan perfectos sin R. Pulsa «Instalación "
                "automática de R» en este aviso para instalarlo con "
                "tu permiso."
            )
        with self._temporal("etlmaster-r-contingencia-") as carpeta:
            entrada = Path(carpeta) / "datos.csv"
            salida = Path(carpeta) / "resultado.txt"
            with entrada.open("w", newline="", encoding="utf-8") as archivo:
                escritor = csv.DictWriter(archivo, fieldnames=["en_filas", "en_columnas"])
                escritor.writeheader()
                escritor.writerows(filas_csv)
            proceso = None
            for _origen, rscript in candidatos:
                salida.unlink(missing_ok=True)
                try:
                    proceso = self._ejecutar(
                        rscript,
                        _PLANTILLA_CONTINGENCIA,
                        [
                            str(entrada),
                            str(salida),
                            "fisher" if metodo == "fisher" else "chi",
                            "1" if simular else "0",
                            str(semilla),
                        ],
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
                    "El contraste con R ha fallado y esta pieza no se ha "
                    "calculado. Revisa el estado de R en Ajustes y ayuda."
                )
            texto = salida.read_text(encoding="utf-8", errors="replace")
        for linea in texto.splitlines():
            clave, separador, valor = linea.partition("=")
            if separador and clave.strip() == "p_valor":
                try:
                    numero = float(valor.strip())
                except ValueError:
                    break
                if numero == numero:
                    return {"p_valor": numero}
        raise ValueError(
            "El contraste con R no ha devuelto un resultado que se "
            "entienda y esta pieza no se ha calculado."
        )

    def _contraste_clave_valor(
        self,
        plantilla: str,
        campos: list[str],
        filas_csv: list[dict[str, str]],
        argumentos: list[str],
        prefijo: str,
        que: str,
    ) -> dict[str, float]:
        """Ejecuta una plantilla cerrada que devuelve clave=valor.

        Mismo control que comparar/contingencia: CSV temporal, proceso
        sin shell con tiempo límite y entorno mínimo, candidatos de
        Rscript en orden y fallo en llano aislado a la pieza.
        """
        candidatos = self.candidatos_rscript()
        if not candidatos:
            raise ValueError(
                "R no encontrado en este equipo, así que esta pieza no se "
                "puede contrastar. El resto del banco y el dashboard "
                "funcionan perfectos sin R. Pulsa «Instalación "
                "automática de R» en este aviso para instalarlo con "
                "tu permiso."
            )
        with self._temporal(prefijo) as carpeta:
            entrada = Path(carpeta) / "datos.csv"
            salida = Path(carpeta) / "resultado.txt"
            with entrada.open("w", newline="", encoding="utf-8") as archivo:
                escritor = csv.DictWriter(archivo, fieldnames=campos)
                escritor.writeheader()
                escritor.writerows(filas_csv)
            proceso = None
            for _origen, rscript in candidatos:
                salida.unlink(missing_ok=True)
                try:
                    proceso = self._ejecutar(
                        rscript,
                        plantilla,
                        [str(entrada), str(salida), *argumentos],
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
                    f"{que} con R ha fallado y esta pieza no se ha "
                    "contrastado. Revisa el estado de R en Ajustes y ayuda."
                )
            texto = salida.read_text(encoding="utf-8", errors="replace")
        contraste: dict[str, float] = {}
        for linea in texto.splitlines():
            clave, separador, valor = linea.partition("=")
            if not separador:
                continue
            try:
                numero = float(valor.strip())
            except ValueError:
                continue
            if numero == numero:  # NA de R llega como NaN: no se enseña
                contraste[clave.strip()] = numero
        if not contraste:
            raise ValueError(
                f"{que} con R no ha devuelto un resultado que se "
                "entienda y esta pieza no se ha contrastado."
            )
        return contraste

    def _filas_numericas_csv(
        self, tabla: Tabla, columnas: list[tuple[str, str]]
    ) -> list[dict[str, str]]:
        """Filas completas de columnas numéricas, renombradas para R."""
        for _renombrada, campo in columnas:
            if tabla.columna(campo) is None:
                raise ValueError(f"El campo «{campo}» no está en la tabla que llega.")
        filas_csv: list[dict[str, str]] = []
        malos: dict[str, list[Valor]] = {campo: [] for _, campo in columnas}
        for fila in tabla.filas:
            registro: dict[str, str] = {}
            completa = True
            for renombrada, campo in columnas:
                valor = fila.get(campo)
                if es_vacio(valor):
                    completa = False
                    continue
                try:
                    convertido = convertir(valor, _tipo_numerico_r(tabla, campo))
                except ValueError:
                    malos[campo].append(valor)
                    completa = False
                    continue
                registro[renombrada] = repr(float(convertido))  # type: ignore[arg-type]
            if completa:
                filas_csv.append(registro)
        for _renombrada, campo in columnas:
            if malos[campo]:
                raise error_valores_que_no_encajan(
                    campo, malos[campo], _tipo_numerico_r(tabla, campo)
                )
        return filas_csv

    def correlacion(self, tabla: Tabla, columna_x: str, columna_y: str, metodo: str) -> dict:
        """Intervalo y valor p de la correlación con R base.

        Pearson con su intervalo del 95 %; Spearman solo con valor p
        (R no da intervalo aquí y no se inventa). El coeficiente ya lo
        calculó la pieza.

        Raises:
            ValueError: si R falta o el contraste falla, en llano y
                aislado a esta pieza.
        """
        if len(tabla.filas) > MAX_FILAS_ANALISIS_R:
            raise ValueError(
                f"La correlación admite hasta {MAX_FILAS_ANALISIS_R:,} filas "
                "y la tabla que llega tiene más. Filtra o agrupa antes."
            )
        filas_csv = self._filas_numericas_csv(tabla, [("x", columna_x), ("y", columna_y)])
        return self._contraste_clave_valor(
            _PLANTILLA_CORRELACION,
            ["x", "y"],
            filas_csv,
            [metodo],
            "etlmaster-r-correlacion-",
            "La correlación",
        )

    def regresion(
        self, tabla: Tabla, columna_respuesta: str, columnas_predictoras: list[str]
    ) -> dict:
        """Errores estándar, t y valores p de la regresión con ``lm``.

        Coeficientes, R² y residuos ya los calculó la pieza; aquí
        viaja el contraste de cada término y el del modelo.

        Raises:
            ValueError: si R falta o el contraste falla, en llano.
        """
        if len(tabla.filas) > MAX_FILAS_ANALISIS_R:
            raise ValueError(
                f"La regresión admite hasta {MAX_FILAS_ANALISIS_R:,} filas "
                "y la tabla que llega tiene más. Filtra o agrupa antes."
            )
        columnas = [("y", columna_respuesta)] + [
            (f"x{i}", nombre) for i, nombre in enumerate(columnas_predictoras, start=1)
        ]
        filas_csv = self._filas_numericas_csv(tabla, columnas)
        return self._contraste_clave_valor(
            _PLANTILLA_REGRESION,
            [renombrada for renombrada, _ in columnas],
            filas_csv,
            [],
            "etlmaster-r-regresion-",
            "La regresión",
        )

    def serie_temporal(self, valores: list[float], periodo: int, pasos: int) -> dict:
        """Intervalo de predicción de la serie con ``predict.lm``.

        Mismo modelo aditivo declarado de la pieza (tendencia recta
        más estacional por posición si el periodo se pudo estimar);
        la previsión puntual ya la calculó la pieza y aquí viaja su
        intervalo del 95 %, que incluye el ruido de cada paso.

        Raises:
            ValueError: si R falta o el contraste falla, en llano.
        """
        if len(valores) > MAX_FILAS_ANALISIS_R:
            raise ValueError(
                f"La serie admite hasta {MAX_FILAS_ANALISIS_R:,} pasos "
                "y la tabla que llega tiene más. Agrupa antes a pasos más grandes."
            )
        filas_csv = [{"valor": repr(float(valor))} for valor in valores]
        return self._contraste_clave_valor(
            _PLANTILLA_SERIE_TEMPORAL,
            ["valor"],
            filas_csv,
            [str(periodo), str(pasos)],
            "etlmaster-r-serie-",
            "La serie temporal",
        )

    def ejecutar_codigo_generado_banco(
        self, tabla: Tabla, codigo: str, semilla: int, paquetes_permitidos=()
    ) -> dict:
        """Ejecuta código generado por la app con paquetes declarados.

        Solo namespaces del catálogo cerrado/recomendados que viajan
        con R; el resto de la frontera (sin archivos/red/sistema) es
        la misma que para código tocado. Código de la persona nunca
        entra por aquí.
        """
        permitidos = tuple(p for p in paquetes_permitidos if p in PAQUETES_R_GENERADO_PERMITIDOS)
        return self.ejecutar_codigo_banco(tabla, codigo, semilla, paquetes_permitidos=permitidos)

    def ejecutar_codigo_banco(
        self, tabla: Tabla, codigo: str, semilla: int, paquetes_permitidos=()
    ) -> dict:
        """Ejecuta el código R tocado de una pieza del banco.

        Frontera (ver el bloque de ``validar_codigo_r_editado``):
        validación estática sin archivos/red/sistema, entorno R propio
        con lo peligroso tapado, entra «datos» y sale «resultado»
        comprobado, proceso sin shell con tiempo límite y entorno
        mínimo, y en Linux bubblewrap en solo lectura si funciona.
        No es un aislamiento absoluto y así se declara en la interfaz.

        Args:
            tabla: tabla que llega a la pieza (única entrada).
            codigo: código R tocado por la persona.
            semilla: semilla visible para lo aleatorio.

        Returns:
            Dict ``{tabla: {columnas, filas}, cifra: dict o None}``.

        Raises:
            ValueError: en llano si el código usa lo prohibido, falta
                R o el código falla; aislado a esta pieza.
        """
        validar_codigo_r_editado(codigo, paquetes_permitidos)
        if len(tabla.filas) > MAX_FILAS_ANALISIS_R:
            raise ValueError(
                f"El código R de esta pieza admite hasta {MAX_FILAS_ANALISIS_R:,} "
                "filas y la tabla que llega tiene más. Filtra o agrupa antes."
            )
        candidatos = self.candidatos_rscript()
        if not candidatos:
            raise ValueError(
                "R no encontrado en este equipo, así que el código tocado "
                "de esta pieza no se puede ejecutar. El resto del banco y "
                "el dashboard funcionan perfectos sin R. Pulsa "
                "«Instalación automática de R» en este aviso para "
                "instalarlo con tu permiso, o vuelve al código "
                "generado."
            )
        nombres = [columna.nombre for columna in tabla.columnas]
        with self._temporal("etlmaster-r-codigo-") as carpeta:
            base = Path(carpeta)
            entrada = base / "datos.csv"
            salida_tabla = base / "resultado.csv"
            salida_cifra = base / "cifra.txt"
            salida_error = base / "error.txt"
            ruta_codigo = base / "codigo_pieza.R"
            ruta_codigo.write_text(codigo, encoding="utf-8")
            with entrada.open("w", newline="", encoding="utf-8") as archivo:
                escritor = csv.DictWriter(archivo, fieldnames=nombres)
                escritor.writeheader()
                tipos = {columna.nombre: columna.tipo for columna in tabla.columnas}
                for fila in tabla.filas:
                    registro = {}
                    for nombre in nombres:
                        valor = fila.get(nombre)
                        if es_vacio(valor):
                            registro[nombre] = ""
                        elif tipos.get(nombre) in ("porcentaje", "duracion"):
                            # Según su tipo: puntos porcentuales y
                            # minutos, como los lee la pieza en Python.
                            # El .numero de R es estricto como «numero»
                            # («28,5 %» no es un número a secas).
                            try:
                                registro[nombre] = repr(
                                    float(convertir(valor, tipos[nombre]))  # type: ignore[arg-type]
                                )
                            except ValueError:
                                registro[nombre] = valor
                        else:
                            registro[nombre] = valor
                    escritor.writerow(registro)
            argumentos = [
                str(entrada),
                str(salida_tabla),
                str(salida_cifra),
                str(salida_error),
                str(ruta_codigo),
                str(semilla),
            ]
            proceso = None
            for _origen, rscript in candidatos:
                for ruta in (salida_tabla, salida_cifra, salida_error):
                    ruta.unlink(missing_ok=True)
                try:
                    proceso = self._ejecutar(
                        rscript,
                        _PLANTILLA_CODIGO_BANCO,
                        argumentos,
                        self.tiempo_limite,
                        aislar=True,
                        carpetas_aislamiento=(base,),
                    )
                except ValueError:
                    if _origen == candidatos[-1][0]:
                        raise
                    continue
                if salida_tabla.is_file() or salida_error.is_file():
                    break
                if proceso.stderr.strip().startswith("bwrap:"):
                    if self.modo_servidor:
                        # Fallar cerrado: en el servicio web no se
                        # repite sin aislamiento.
                        raise ValueError(
                            "En el servicio web el código R solo se ejecuta "
                            "con aislamiento (bubblewrap) y en este servidor "
                            "no ha podido arrancar, así que esta pieza no se "
                            "ha calculado. El resto del banco y el dashboard "
                            "funcionan sin R; pide a quien administra el "
                            "servidor que revise bubblewrap."
                        )
                    # En local, bubblewrap no puede en este equipo: se
                    # repite sin esa capa, con el resto de la frontera
                    # intacta y declarada (es el R de la propia persona).
                    for ruta in (salida_tabla, salida_cifra, salida_error):
                        ruta.unlink(missing_ok=True)
                    proceso = self._ejecutar(
                        rscript,
                        _PLANTILLA_CODIGO_BANCO,
                        argumentos,
                        self.tiempo_limite,
                    )
                    break
            if salida_error.is_file():
                mensaje = salida_error.read_text(encoding="utf-8", errors="replace").strip()
                mensaje = mensaje.replace(carpeta, "la carpeta temporal")
                raise ValueError(
                    "Tu código R ha fallado en esta pieza: "
                    + (mensaje[:500] or "error sin detalle")
                    + " Revisa el código, deshaz el cambio o vuelve al "
                    "código generado; el resto del banco sigue igual."
                )
            if proceso is None or proceso.returncode != 0 or not salida_tabla.is_file():
                raise ValueError(
                    "El código R de esta pieza no ha devuelto un resultado "
                    "que se entienda y la pieza no se ha calculado. Revisa "
                    "el estado de R en Ajustes y ayuda; el resto sigue igual."
                )
            with salida_tabla.open(newline="", encoding="utf-8") as archivo:
                lector = csv.DictReader(archivo)
                columnas_salida = list(lector.fieldnames or [])
                filas_crudas = list(lector)
            if (
                len(filas_crudas) > MAX_FILAS_RESULTADO_R
                or len(columnas_salida) > MAX_COLUMNAS_RESULTADO_R
            ):
                raise ValueError(
                    "«resultado» es demasiado grande para la pieza. Agrupa o filtra antes."
                )
            cifra: dict[str, float] | None = None
            if salida_cifra.is_file():
                cifra = {}
                for linea in salida_cifra.read_text(
                    encoding="utf-8", errors="replace"
                ).splitlines():
                    clave, separador, valor = linea.partition("=")
                    if not separador:
                        continue
                    try:
                        numero = float(valor.strip())
                    except ValueError:
                        continue
                    if numero == numero:
                        cifra[clave.strip()] = numero
                if not cifra:
                    cifra = None
        filas: list[dict] = []
        tipos: dict[str, str] = {}
        for nombre in columnas_salida:
            numerica = True
            for fila in filas_crudas:
                valor = fila.get(nombre)
                if valor in (None, "", "NA"):
                    continue
                try:
                    float(valor)
                except (TypeError, ValueError):
                    numerica = False
                    break
            tipos[nombre] = "numero" if numerica else "texto"
        for fila in filas_crudas:
            limpia: dict[str, object] = {}
            for nombre in columnas_salida:
                valor = fila.get(nombre)
                if valor in (None, "", "NA"):
                    limpia[nombre] = None
                elif tipos[nombre] == "numero":
                    numero = float(valor)  # type: ignore[arg-type]
                    limpia[nombre] = int(numero) if numero == int(numero) else numero
                else:
                    limpia[nombre] = valor
            filas.append(limpia)
        return {
            "tabla": {
                "columnas": [
                    {"nombre": nombre, "tipo": tipos[nombre]} for nombre in columnas_salida
                ],
                "filas": filas,
            },
            "cifra": cifra,
        }

    # -- Instalación guiada -------------------------------------------------

    def iniciar_instalacion_r(self, consentimiento: bool) -> dict:
        """Arranca la instalación guiada en segundo plano y da el progreso.

        La petición HTTP ya no se queda minutos esperando sin decir
        nada: responde al instante con la fase y Ajustes y ayuda pregunta
        el progreso hasta que termina bien o con el error en llano. Si
        ya hay una instalación en curso, devuelve su progreso en vez de
        lanzar otra encima.

        Raises:
            ValueError: sin consentimiento, o en Docker, donde el botón
                no puede instalar en el Windows del usuario.
        """
        self._sin_instalacion_en_servidor()
        if not consentimiento:
            raise ValueError(
                "Instalar R necesita tu permiso expreso: pulsa "
                "«Instalación automática de R» en el aviso cuando "
                "quieras hacerlo."
            )
        if self.progreso_instalacion_r()["en_curso"]:
            return self.progreso_instalacion_r()
        if self.en_contenedor:
            raise ValueError(MENSAJE_R_EN_DOCKER)
        estado = self.estado()
        if estado["disponible"]:
            return self._fijar_progreso(
                "listo", estado["mensaje"], error=None, resultado={**estado, "pasos": []}
            )
        if self.plataforma != "win32":
            resultado = self.instalar_r(True)
            return self._fijar_progreso(
                "pasos",
                "Sigue los pasos de arriba para terminar de instalar R.",
                error=None,
                resultado=resultado,
            )
        self._fijar_progreso(
            "comprobando",
            "Preparando la instalación de R…",
            porcentaje=None,
            bytes_descargados=None,
            bytes_totales=None,
            error=None,
            resultado=None,
        )
        hilo = threading.Thread(
            target=self._instalar_en_segundo_plano, name="etlmaster-instalar-r", daemon=True
        )
        self._hilo_instalacion = hilo
        hilo.start()
        return self.progreso_instalacion_r()

    def _instalar_en_segundo_plano(self) -> None:
        """Hilo de la instalación: el error queda en el progreso, visible."""
        # instalar_r ya dejó el error en el progreso visible.
        with contextlib.suppress(ValueError):
            self.instalar_r(True)

    def instalar_r(self, consentimiento: bool) -> dict:
        """Instalación guiada de R con consentimiento expreso.

        En Windows descarga el instalador oficial de CRAN y lo instala en
        silencio para el usuario actual (``/CURRENTUSER``, sin permisos
        de administrador ni ventana de elevación) en la carpeta de
        datos de la app. En Docker se niega en llano: desde el
        contenedor no se puede instalar en el Windows del usuario. En
        otros sistemas devuelve los pasos y el enlace oficial, porque
        instalar R ahí pide el gestor de paquetes del sistema y la app
        no debe pedir la contraseña del equipo.

        Cada fase actualiza el progreso visible y cada fallo dice qué
        ha fallado (red, huella, firma, código del instalador, Rscript
        que no aparece) con el siguiente paso; nada se traga en silencio
        y reintentar limpia los parciales.

        Args:
            consentimiento: True solo si el usuario lo ha pedido.

        Returns:
            Dict con el estado tras el intento, el mensaje en lenguaje
            llano y los pasos a seguir si quedan.

        Raises:
            ValueError: si no hay consentimiento o la descarga o la
                instalación fallan, en lenguaje llano y con detalle.
        """
        self._sin_instalacion_en_servidor()
        if not consentimiento:
            raise ValueError(
                "Instalar R necesita tu permiso expreso: pulsa "
                "«Instalación automática de R» en el aviso cuando "
                "quieras hacerlo."
            )
        if not self._bloqueo_instalacion.acquire(blocking=False):
            raise ValueError(
                "Ya hay una instalación de R en curso: mira su progreso "
                "en Ajustes y ayuda y espera a que termine antes de repetir."
            )
        try:
            return self._instalar_r_con_bloqueo()
        except ValueError as error:
            self._fijar_progreso("error", str(error), error=str(error), resultado=None)
            raise
        finally:
            self._bloqueo_instalacion.release()

    def _instalar_r_con_bloqueo(self) -> dict:
        """Cuerpo de la instalación guiada, con el bloqueo ya tomado."""
        if self.en_contenedor:
            raise ValueError(MENSAJE_R_EN_DOCKER)
        self._fijar_progreso(
            "comprobando",
            "Comprobando si R ya está en este equipo…",
            porcentaje=None,
            bytes_descargados=None,
            bytes_totales=None,
            error=None,
            resultado=None,
        )
        estado = self.estado()
        if estado["disponible"]:
            resultado = {**estado, "pasos": []}
            self._fijar_progreso("listo", estado["mensaje"], resultado=resultado)
            return resultado
        if self.plataforma != "win32":
            resultado = {
                **estado,
                "pasos": [
                    "Instala R con el gestor de paquetes de tu sistema "
                    "(por ejemplo, en Ubuntu o Debian: sudo apt install r-base).",
                    "O descárgalo desde el enlace oficial de CRAN.",
                    "Vuelve a Ajustes y ayuda y comprueba el estado: la app "
                    "detecta R sola, sin reiniciar.",
                ],
            }
            self._fijar_progreso(
                "pasos",
                "Sigue los pasos de arriba para terminar de instalar R.",
                resultado=resultado,
            )
            return resultado
        destino = self.datos_dir / "r"
        instalador = self.datos_dir / f"R-{VERSION_R_GUIADA}-win.exe"
        parcial = self.datos_dir / f"R-{VERSION_R_GUIADA}-win.exe.part"
        registro = self.datos_dir / "r-instalacion.log"
        self.datos_dir.mkdir(parents=True, exist_ok=True)
        self._limpiar_parciales(destino, parcial)
        if instalador.is_file() and self._huellas_archivo(instalador) == (
            MD5_INSTALADOR_R_GUIADA,
            SHA256_INSTALADOR_R_GUIADA,
        ):
            # Reintento tras un fallo del instalador: el archivo ya
            # descargado y verificado no se vuelve a bajar (91 MB).
            self._fijar_progreso(
                "verificando_firma",
                "El instalador de R ya estaba descargado y su huella "
                "coincide con la de CRAN; comprobando su firma…",
                porcentaje=100,
            )
        else:
            instalador.unlink(missing_ok=True)
            self._descargar_instalador(parcial)
            os.replace(parcial, instalador)
        firma_valida, detalle_firma = self._verificar_firma(instalador)
        if not firma_valida:
            instalador.unlink(missing_ok=True)
            raise ValueError(
                "La firma del instalador de R no se ha podido verificar "
                f"como la del instalador oficial de R ({detalle_firma}), así "
                "que no se ha ejecutado y se ha borrado la descarga. "
                "Pulsa «Reintentar: instalación automática de R»; si se repite, "
                "descárgalo tú desde el enlace oficial e instálalo a mano."
            )
        self._fijar_progreso(
            "instalando",
            "Instalando R en la carpeta de datos de ETLMaster, sin "
            "permisos de administrador… puede tardar un par de minutos.",
            porcentaje=None,
        )
        registro.unlink(missing_ok=True)
        try:
            proceso = subprocess.run(
                [
                    str(instalador),
                    "/VERYSILENT",
                    "/SUPPRESSMSGBOXES",
                    "/NOICONS",
                    "/NORESTART",
                    "/SP-",
                    # Sin /CURRENTUSER, con una cuenta con privilegios de
                    # administrador el instalador entra en modo
                    # administrativo y pide elevación (UAC) o falla sin
                    # instalar para el usuario: era un camino de «pide
                    # permiso pero no instala». Para el usuario actual
                    # no necesita administrador.
                    "/CURRENTUSER",
                    f"/DIR={destino}",
                    f"/LOG={registro}",
                ],
                capture_output=True,
                text=True,
                timeout=TIEMPO_LIMITE_INSTALACION_SEGUNDOS,
                check=False,
                env=self._entorno_instalador(),
                stdin=subprocess.DEVNULL,
            )
        except subprocess.TimeoutExpired as error:
            raise ValueError(
                "El instalador de R ha tardado demasiado y se ha "
                f"detenido. Su registro está en «{registro}». Vuelve a "
                "intentarlo con «Reintentar: instalación automática de R» "
                "(se limpian los parciales) "
                "o instálalo tú desde el enlace oficial."
            ) from error
        except OSError as error:
            raise ValueError(
                "No se ha podido arrancar el instalador de R "
                f"({error}). Puede que un antivirus lo esté bloqueando. "
                "Pulsa «Reintentar: instalación automática de R» o instálalo tú "
                "desde el enlace oficial; la app lo detectará sola."
            ) from error
        self._fijar_progreso(
            "comprobando_resultado",
            "Comprobando que R ha quedado instalado y responde…",
        )
        estado = self.estado()
        if proceso.returncode != 0:
            significado = _SIGNIFICADO_CODIGO_INSTALADOR.get(
                proceso.returncode, "el instalador ha terminado con error"
            )
            raise ValueError(
                f"El instalador de R ha terminado con código "
                f"{proceso.returncode}: {significado}. "
                + self._cola_registro_instalador(registro)
                + "Pulsa «Reintentar: instalación automática de R» (se limpian "
                "los parciales y no se vuelve a descargar) o instálalo "
                "tú desde el enlace oficial; la app lo detectará sola."
            )
        if not estado["disponible"]:
            raise ValueError(
                "El instalador de R ha terminado sin error, pero R no "
                f"aparece donde la app lo busca («{self._rscript_portable()}» "
                f"ni «{self._rscript_portable_x64()}»). "
                + self._cola_registro_instalador(registro)
                + "Pulsa «Reintentar: instalación automática de R» o instálalo tú "
                "desde el enlace oficial; la app lo detectará sola."
            )
        resultado = {**estado, "pasos": []}
        self._fijar_progreso(
            "listo",
            "R instalado correctamente. Ya puedes ejecutar las piezas del banco con R.",
            porcentaje=100,
            resultado=resultado,
        )
        return resultado

    def _limpiar_parciales(self, destino: Path, parcial: Path) -> None:
        """Borra descarga a medias e instalación parcial antes de reintentar.

        Solo toca la carpeta ``r`` dentro de la carpeta de datos de la
        app (su R portable gestionado) y solo cuando R no está
        disponible: un R que funciona nunca se borra aquí.
        """
        parcial.unlink(missing_ok=True)
        if destino.name != "r" or destino.parent != self.datos_dir:
            return
        if destino.exists():
            try:
                shutil.rmtree(destino)
            except OSError as error:
                raise ValueError(
                    "Queda una instalación de R a medias en "
                    f"«{destino}» y no se ha podido limpiar ({error}). "
                    "Cierra cualquier programa de R que esté abierto y "
                    "pulsa «Reintentar: instalación automática de R»."
                ) from error

    @staticmethod
    def _huellas_archivo(ruta: Path) -> tuple[str, str] | None:
        """(MD5, SHA-256) de un archivo, o None si no se puede leer."""
        md5 = hashlib.md5(usedforsecurity=False)
        sha256 = hashlib.sha256()
        try:
            with ruta.open("rb") as archivo:
                for trozo in iter(lambda: archivo.read(1024 * 1024), b""):
                    md5.update(trozo)
                    sha256.update(trozo)
        except OSError:
            return None
        return md5.hexdigest(), sha256.hexdigest()

    @staticmethod
    @contextlib.contextmanager
    def _flujo_https_cran(url: str, que: str):
        """GET a CRAN siguiendo redirecciones a mano, validadas antes.

        Con ``follow_redirects=True`` el GET al destino desviado ya se
        había hecho cuando se comprobaba el camino: un espejo
        comprometido podía hacer golpear un servicio interno. Aquí
        cada ``Location`` se valida (HTTPS y host de CRAN) antes de
        pedirla; si se desvía, no se hace esa petición.
        """
        import httpx

        def valida(destino: str) -> None:
            url_destino = httpx.URL(destino)
            if url_destino.scheme != "https" or not (
                url_destino.host == "cran.r-project.org"
                or url_destino.host.endswith(".r-project.org")
            ):
                raise ValueError(
                    f"La descarga de {que} se ha desviado fuera de CRAN "
                    f"(«{url_destino.host}»), así que se ha detenido por "
                    "seguridad y no se ha ejecutado ni instalado nada. "
                    "Vuelve a intentarlo o descárgalo tú desde el enlace "
                    "oficial."
                )

        actual = url
        for _ in range(6):
            valida(actual)
            with httpx.stream(
                "GET",
                actual,
                follow_redirects=False,
                timeout=httpx.Timeout(connect=30, read=120, write=30, pool=30),
                headers={"User-Agent": "ETLMaster"},
            ) as respuesta:
                if respuesta.status_code in (301, 302, 303, 307, 308):
                    destino = respuesta.headers.get("location", "")
                    if not destino:
                        respuesta.raise_for_status()
                    actual = str(httpx.URL(actual).join(destino))
                    continue
                respuesta.raise_for_status()
                yield respuesta
                return
        raise ValueError(
            f"La descarga de {que} ha redirigido demasiadas veces y se "
            "ha detenido por seguridad; no se ha ejecutado nada."
        )

    def _descargar_instalador(self, parcial: Path) -> None:
        """Descarga el instalador de CRAN a un .part, con progreso.

        Solo HTTPS de CRAN (con sus espejos https), con tope de tamaño
        y escritura exclusiva: un enlace previo en la ruta no debe
        desviar la descarga a otro archivo. Cada fallo se dice con su
        motivo (red, respuesta HTTP, huella), no con un genérico.

        Raises:
            ValueError: en lenguaje llano, con el motivo concreto.
        """
        import httpx

        self._fijar_progreso(
            "descargando",
            f"Descargando R {VERSION_R_GUIADA} desde CRAN (sitio oficial)…",
            porcentaje=0,
            bytes_descargados=0,
            bytes_totales=None,
        )
        try:
            with self._flujo_https_cran(url_instalador_r(), "R") as respuesta:
                cabecera_total = respuesta.headers.get("content-length", "")
                bytes_totales = int(cabecera_total) if cabecera_total.isdigit() else None
                parcial.unlink(missing_ok=True)
                descriptor = os.open(parcial, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                total = 0
                huella = hashlib.md5(usedforsecurity=False)
                huella_sha256 = hashlib.sha256()
                try:
                    for trozo in respuesta.iter_bytes(chunk_size=256 * 1024):
                        total += len(trozo)
                        if total > 500 * 1024 * 1024:
                            raise ValueError(
                                "La descarga de R es demasiado grande para "
                                "ser el instalador oficial, así que se ha "
                                "detenido y no se ha ejecutado nada."
                            )
                        huella.update(trozo)
                        huella_sha256.update(trozo)
                        os.write(descriptor, trozo)
                        porcentaje = (
                            min(100, round(total * 100 / bytes_totales)) if bytes_totales else None
                        )
                        self._fijar_progreso(
                            "descargando",
                            "Descargando R "
                            f"{VERSION_R_GUIADA} desde CRAN: "
                            f"{total / 1048576:.0f} MB"
                            + (
                                f" de {bytes_totales / 1048576:.0f} MB ({porcentaje} %)."
                                if bytes_totales
                                else "."
                            ),
                            porcentaje=porcentaje,
                            bytes_descargados=total,
                            bytes_totales=bytes_totales,
                        )
                finally:
                    os.close(descriptor)
        except ValueError:
            parcial.unlink(missing_ok=True)
            raise
        except httpx.HTTPStatusError as error:
            parcial.unlink(missing_ok=True)
            raise ValueError(
                "CRAN ha respondido con un error al descargar R "
                f"(código HTTP {error.response.status_code}). Vuelve a "
                "intentarlo dentro de un rato o descárgalo tú desde el "
                "enlace oficial e instálalo; la app lo detectará sola."
            ) from error
        except httpx.HTTPError as error:
            parcial.unlink(missing_ok=True)
            raise ValueError(
                "No se ha podido descargar R desde CRAN por un problema "
                f"de red ({type(error).__name__}). Comprueba tu conexión "
                "y pulsa «Reintentar: instalación automática de R», o descárgalo "
                "tú desde el enlace oficial; la app lo detectará sola."
            ) from error
        except OSError as error:
            parcial.unlink(missing_ok=True)
            raise ValueError(
                "No se ha podido guardar la descarga de R en "
                f"«{parcial.parent}» ({error}). Comprueba que hay "
                "espacio en disco y vuelve a intentarlo."
            ) from error
        self._fijar_progreso(
            "verificando_huella",
            "Descarga completa. Comprobando que su huella coincide con la publicada por CRAN…",
            porcentaje=100,
        )
        if (
            total < 10 * 1024 * 1024
            or huella.hexdigest() != MD5_INSTALADOR_R_GUIADA
            or huella_sha256.hexdigest() != SHA256_INSTALADOR_R_GUIADA
        ):
            parcial.unlink(missing_ok=True)
            raise ValueError(
                "Lo descargado no coincide con el instalador oficial de "
                f"R {VERSION_R_GUIADA}: su huella MD5 es "
                f"{huella.hexdigest()} (la publicada por CRAN es "
                f"{MD5_INSTALADOR_R_GUIADA}) y su SHA-256 es "
                f"{huella_sha256.hexdigest()} (el fijado es "
                f"{SHA256_INSTALADOR_R_GUIADA}). No se ha ejecutado nada y se "
                "ha borrado la descarga. Vuelve a intentarlo desde "
                "Ajustes y ayuda; si se repite, descárgalo tú desde el "
                "enlace oficial."
            )

    @staticmethod
    def _cola_registro_instalador(registro: Path) -> str:
        """Últimas líneas del registro del instalador, si existe."""
        try:
            lineas = [
                linea.strip()
                for linea in registro.read_text(encoding="utf-8", errors="replace").splitlines()
                if linea.strip()
            ]
        except OSError:
            return ""
        if not lineas:
            return ""
        cola = " | ".join(lineas[-3:])[:400]
        return f"El registro del instalador («{registro}») termina: «{cola}». "

    @staticmethod
    def _decision_firma(
        estado_firma: str, firmante: str, huella_coincide: bool
    ) -> tuple[bool, str]:
        """Decide si se puede ejecutar el instalador descargado.

        La garantía que decide es la huella oficial fijada: la
        descarga llega por HTTPS de CRAN y, si la huella coincide, el
        archivo es byte a byte el instalador oficial fijado. La firma
        Authenticode refuerza, no bloquea: en el Windows de Angel
        devuelve UnknownError sin firmante y el certificado embebido
        tampoco se puede leer («la forma especificada para el sujeto
        no es la compatible o la conocida por el proveedor de
        confianza especificado»), así que exigir un firmante legible
        rechazaba el instalador bueno y borraba la descarga.

        Bloquea solo lo que sí es señal de peligro: un firmante
        legible distinto del esperado (Martyn Plummer, que firma el
        instalador oficial, o R Foundation) o una huella que no
        coincide con la fijada.
        """
        # Firmante exacto por componentes del sujeto (CN=… / O=…):
        # por subcadena, «CN=Martyn Plummer Falso» también pasaba.
        componentes: dict[str, set[str]] = {}
        for parte in firmante.split(","):
            if "=" in parte:
                clave, valor = parte.split("=", 1)
                componentes.setdefault(clave.strip().upper(), set()).add(
                    valor.strip().strip('"')
                )
        # Firmante exacto de verdad: un solo CN aceptado, sin CN
        # vacío ni duplicado distinto, y la organización, si viene,
        # también aceptada. Sin CN, manda el O exacto único.
        cns = componentes.get("CN", set())
        organizaciones = componentes.get("O", set())
        if cns:
            firmante_aceptado = (
                len(cns) == 1
                and next(iter(cns)) in FIRMANTES_R_ACEPTADOS
                and organizaciones <= set(FIRMANTES_R_ACEPTADOS)
            )
        else:
            firmante_aceptado = (
                len(organizaciones) == 1
                and next(iter(organizaciones)) in FIRMANTES_R_ACEPTADOS
            )
        if firmante and not firmante_aceptado:
            return False, f"firmante no esperado: «{firmante}»"
        if not huella_coincide:
            return False, "la huella no coincide con la oficial fijada de CRAN"
        if estado_firma == "Valid" and firmante_aceptado:
            return True, f"firma válida de «{firmante}» y huella oficial de CRAN"
        if estado_firma == "UnknownError" and firmante_aceptado:
            return True, (
                f"firma de «{firmante}»; Windows no pudo completar la "
                "cadena de certificados (UnknownError), pero la huella "
                "coincide con la oficial de CRAN"
            )
        if estado_firma in ("UnknownError", "") and not firmante:
            # Caso exacto de Angel: certificado ilegible en ese
            # Windows. La huella fijada coincidente basta.
            return True, (
                "Windows no ha podido leer el certificado del "
                "instalador (UnknownError, sin firmante), pero la "
                "huella coincide con la oficial fijada de CRAN y la "
                "descarga es HTTPS de CRAN"
            )
        return False, f"estado de la firma: {estado_firma}" + (
            f", firmante: «{firmante}»" if firmante else ", sin firmante"
        )

    def _verificar_firma(self, instalador: Path) -> tuple[bool, str]:
        """Firma Authenticode del instalador oficial de R, con detalle.

        Returns:
            ``(True, detalle)`` si la huella fijada de CRAN coincide
            y no hay un firmante legible distinto del esperado: la
            firma es refuerzo y un certificado ilegible en ese
            Windows (UnknownError sin firmante) no bloquea. Si no,
            ``(False, motivo llano)`` con estado, firmante y mensaje
            de Windows, para que el fallo no sea un silencio.
        """
        if self.plataforma != "win32":
            return False, "la firma solo se puede comprobar en Windows"
        entorno = self._entorno_instalador()
        entorno["ETLMASTER_INSTALADOR_R"] = str(instalador)
        # La ruta viaja por variable de entorno, nunca interpolada en el
        # comando, para que un nombre raro no inyecte PowerShell. Si
        # Get-AuthenticodeSignature no devuelve firmante (UnknownError),
        # el certificado embebido se lee aparte con CreateFromSignedFile,
        # que no necesita completar la cadena.
        comando = (
            "$firma = Get-AuthenticodeSignature -LiteralPath "
            "$env:ETLMASTER_INSTALADOR_R; "
            "$firmante = ''; "
            "if ($firma.SignerCertificate) "
            "{ $firmante = $firma.SignerCertificate.Subject }; "
            "if (-not $firmante) { try { $firmante = "
            "[System.Security.Cryptography.X509Certificates."
            "X509Certificate]::CreateFromSignedFile("
            "$env:ETLMASTER_INSTALADOR_R).Subject } catch { } }; "
            "Write-Output ($firma.Status.ToString() + '|' + $firmante + "
            "'|' + $firma.StatusMessage)"
        )
        huella_coincide = self._huellas_archivo(instalador) == (
            MD5_INSTALADOR_R_GUIADA,
            SHA256_INSTALADOR_R_GUIADA,
        )
        ultimo: tuple[bool, str] = (False, "Windows no ha devuelto el estado de la firma")
        # UnknownError puede ser un tropiezo transitorio de red al
        # bajar la cadena/revocación: un reintento antes de rendirse.
        for _intento in range(2):
            try:
                proceso = subprocess.run(
                    ["powershell", "-NoProfile", "-NonInteractive", "-Command", comando],
                    capture_output=True,
                    text=True,
                    timeout=60,
                    check=False,
                    env=entorno,
                    stdin=subprocess.DEVNULL,
                )
            except (OSError, subprocess.TimeoutExpired) as error:
                # Ni siquiera se pudo preguntar por la firma: si la
                # huella fijada coincide, basta (firma = refuerzo).
                if huella_coincide:
                    return True, (
                        "Windows no ha podido comprobar la firma "
                        f"({error}), pero la huella coincide con la "
                        "oficial fijada de CRAN"
                    )
                return False, f"Windows no ha podido comprobar la firma ({error})"
            salida = (proceso.stdout or "").strip().splitlines()
            detalle = salida[-1] if salida else ""
            partes = detalle.split("|", 2)
            estado_firma = partes[0] if partes else ""
            firmante = partes[1] if len(partes) > 1 else ""
            mensaje = partes[2].strip() if len(partes) > 2 else ""
            ultimo = self._decision_firma(estado_firma, firmante, huella_coincide)
            if ultimo[0] or estado_firma != "UnknownError":
                return ultimo
            if mensaje:
                ultimo = (False, f"{ultimo[1]} ({mensaje})")
        return ultimo

    def _firma_instalador_valida(self, instalador: Path) -> bool:
        """Firma Authenticode del instalador oficial de R (solo Windows)."""
        return self._verificar_firma(instalador)[0]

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
        self._sin_instalacion_en_servidor()
        estado = self.estado()
        if not estado["disponible"]:
            raise ValueError(
                "R no encontrado en este equipo: primero pulsa "
                "«Instalación automática de R» en este aviso para "
                "instalarlo con tu permiso."
            )
        faltantes = estado["paquetes_faltantes"]
        if not faltantes:
            return estado
        # Fallar cerrado antes de tocar la red: sin huella SHA-256
        # fijada en código no se descarga código de CRAN para
        # ejecutarlo en la instalación.
        sin_huella = [p for p in faltantes if p not in self.huellas_paquetes]
        if sin_huella:
            lista = ", ".join(f"«{paquete}»" for paquete in sin_huella)
            raise ValueError(
                f"El paquete {lista} de R no tiene huella SHA-256 fijada "
                "en esta versión y no se ha descargado ni instalado nada: "
                "sin huella verificada no se ejecuta código de red. "
                "El resto del banco funciona con R base."
            )
        self.carpeta_paquetes.mkdir(parents=True, exist_ok=True)
        for paquete in faltantes:
            version = self.paquetes[paquete]
            with tempfile.TemporaryDirectory(prefix="etlmaster-r-paquete-") as carpeta:
                tarball = Path(carpeta) / f"{paquete}_{version}.tar.gz"
                try:
                    self._descargar_paquete(url_paquete_cran(paquete, version), tarball)
                except ValueError:
                    raise
                except Exception:
                    raise ValueError(
                        f"No se ha podido descargar el paquete «{paquete}» de R "
                        "desde CRAN. Comprueba tu conexión y pulsa «Instalación "
                        "automática de R» en este aviso para intentarlo de nuevo."
                    ) from None
                huellas = self._huellas_archivo(tarball)
                if huellas is None or huellas[1] != self.huellas_paquetes[paquete]:
                    raise ValueError(
                        f"La huella SHA-256 del paquete «{paquete}» de R no "
                        "coincide con la fijada en esta versión y no se ha "
                        "instalado nada. Comprueba tu conexión y pulsa "
                        "«Instalación automática de R» en este aviso para "
                        "intentarlo de nuevo."
                    )
                script = (
                    "install.packages(commandArgs(trailingOnly = TRUE)[1], "
                    'repos = NULL, type = "source", '
                    "lib = commandArgs(trailingOnly = TRUE)[2])\n"
                )
                proceso = self._ejecutar(
                    estado.get("ruta") or self.buscar_rscript() or "",
                    script,
                    [str(tarball), str(self.carpeta_paquetes)],
                    TIEMPO_LIMITE_INSTALACION_SEGUNDOS,
                )
            if proceso.returncode != 0:
                raise ValueError(
                    f"No se ha podido instalar el paquete «{paquete}» de R. "
                    "Comprueba tu conexión y pulsa «Instalación "
                    "automática de R» en este aviso para intentarlo "
                    "de nuevo."
                )
        estado_final = self.estado()
        if estado_final["paquetes_faltantes"]:
            lista = ", ".join(f"«{paquete}»" for paquete in estado_final["paquetes_faltantes"])
            raise ValueError(
                f"El paquete {lista} de R no ha quedado en su versión "
                "fijada tras instalarlo. Comprueba tu conexión y pulsa "
                "«Instalación automática de R» en este aviso para "
                "intentarlo de nuevo."
            )
        return estado_final

    @staticmethod
    def _descargar_paquete(url: str, destino: Path) -> None:
        """Descarga el tarball de CRAN a un archivo temporal, con control.

        Mismo control que el instalador: solo HTTPS de CRAN en todo el
        camino de redirecciones, tope de tamaño y escritura exclusiva.
        Antes iba con urllib sin mirar a dónde redirigía ni cuánto
        bajaba. La huella SHA-256 la verifica quien llama, antes de
        instalar; si la descarga se desvía, no queda archivo.

        Raises:
            ValueError: si se desvía fuera de CRAN o es demasiado grande.
        """
        try:
            with MotorRscript._flujo_https_cran(url, "el paquete de R") as respuesta:
                destino.unlink(missing_ok=True)
                descriptor = os.open(destino, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                total = 0
                try:
                    for trozo in respuesta.iter_bytes(chunk_size=256 * 1024):
                        total += len(trozo)
                        if total > 500 * 1024 * 1024:
                            raise ValueError(
                                "La descarga del paquete de R es demasiado "
                                "grande para ser el paquete fijado de CRAN, "
                                "así que se ha detenido y no se ha "
                                "instalado nada."
                            )
                        os.write(descriptor, trozo)
                finally:
                    os.close(descriptor)
        except BaseException:
            destino.unlink(missing_ok=True)
            raise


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
