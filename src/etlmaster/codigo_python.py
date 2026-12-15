"""«Mi código Python» de Trabajo: paso avanzado con pandas, en sandbox.

Decisión de Angel (0.10.58): piezas avanzadas abiertas al máximo en
ambos bancos, con control estricto. En Trabajo, el nodo «Mi código
Python» es como el script de Spoon/Kettle: la persona escribe su
transformación con pandas. El contrato es cerrado y se declara en el
editor: entra UNA tabla en ``datos`` (un DataFrame de pandas, con
``pd`` y ``np`` ya cargados) y sale UNA tabla en ``resultado`` (otro
DataFrame). Las columnas numéricas y de fecha llegan convertidas
según su tipo declarado; lo que no encaja llega vacío y se cuenta en
el aviso del paso, nunca se transforma en silencio. Sin archivos,
sin red y sin sistema operativo.

Frontera, por capas verificables (nunca ``eval`` en el proceso
principal; el código corre siempre en un proceso hijo separado):

1. Validación estática AST previa: solo se puede importar pandas,
   numpy y una lista cerrada de módulos seguros de la biblioteca
   estándar. Sin ``open``/``eval``/``exec``/``compile``/``getattr`` ni
   nombres o atributos peligrosos (``os``, ``sys``, ``subprocess``,
   ``socket``, ``read_csv``, ``to_csv``, ``__class__``…); lo prohibido
   se nombra en llano y el código no se ejecuta.
2. Proceso hijo sin shell, con entorno mínimo sin secretos, carpeta
   temporal como cwd y solo tres archivos de paso (entrada, código y
   resultado). Dentro, el código se ejecuta con builtins recortados,
   un ``__import__`` vigilado con la misma lista cerrada y un gancho
   de auditoría (``sys.addaudithook``, no retirable) que bloquea
   abrir archivos fuera del intérprete, escribir archivos, red,
   subprocesos y cargar bibliotecas nativas, aunque algo se escapara
   de la validación estática.
3. En Linux, si bubblewrap está y funciona, el hijo va además en
   namespaces sin red (``--unshare-all``: la red queda inalcanzable),
   con el sistema de archivos mínimo en solo lectura (intérprete y
   bibliotecas) y solo su carpeta temporal escribible: ni la carpeta
   del usuario ni ``/etc`` existen dentro. Verificado en la VM de
   desarrollo el 2026-12-13.
4. Límites verificables: tiempo de pared y de CPU, memoria
   (``RLIMIT_AS`` donde el sistema lo permite), tamaño de archivo,
   descriptores y topes de filas/columnas de entrada y salida. Al
   pasar el tiempo se mata el árbol de procesos; el error queda
   aislado a este paso, en llano, y la app sigue igual.

Límites honestos, sin prometer aislamiento absoluto: en Windows y
macOS no hay bubblewrap, así que no hay aislamiento de red ni de
archivos por el sistema operativo; quedan la validación AST, los
builtins recortados, el gancho de auditoría, el proceso separado, el
entorno mínimo y el límite de tiempo (en Windows tampoco hay límite
de memoria/CPU por ``resource``). Un código muy retorcido podría
buscar un camino no previsto en su propio equipo, como en un Jupyter
propio. Por eso el paso va marcado como avanzado, su previa en el
editor solo corre al pulsar «Probar», y el resultado declara qué
aislamiento se usó de verdad en esa ejecución.
"""

import ast
import contextlib
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from .tipos import TIPOS, Columna, Tabla, convertir, es_vacio

MAX_CODIGO_PYTHON = 20_000
MAX_FILAS_CODIGO_PYTHON = 500_000
MAX_COLUMNAS_CODIGO_PYTHON = 200
TIEMPO_LIMITE_SEGUNDOS = 30
MEMORIA_LIMITE_MB = 1024

# Lista cerrada de módulos importables: pandas, numpy y biblioteca
# estándar segura para transformar tablas. Todo lo demás (os, sys,
# subprocess, socket, pathlib, shutil, pickle, importlib, ctypes,
# threading, urllib, requests…) queda fuera y se nombra al rechazar.
MODULOS_PERMITIDOS = frozenset(
    {
        "pandas",
        "numpy",
        "math",
        "statistics",
        "re",
        "datetime",
        "decimal",
        "fractions",
        "collections",
        "itertools",
        "functools",
        "json",
        "random",
        "unicodedata",
        "heapq",
        "bisect",
    }
)

# Nombres que no se pueden usar ni como variable: abren archivos, red,
# sistema o evaluación dinámica. Se nombran en llano al rechazar.
NOMBRES_PROHIBIDOS = frozenset(
    {
        "open",
        "eval",
        "exec",
        "compile",
        "input",
        "globals",
        "locals",
        "vars",
        "dir",
        "getattr",
        "setattr",
        "delattr",
        "memoryview",
        "breakpoint",
        "help",
        "exit",
        "quit",
        "os",
        "sys",
        "subprocess",
        "socket",
        "pathlib",
        "shutil",
        "pickle",
        "importlib",
        "ctypes",
        "inspect",
        "threading",
        "multiprocessing",
        "urllib",
        "requests",
        "tempfile",
        "glob",
        "builtins",
        "gc",
        "signal",
        "resource",
        "asyncio",
        "webbrowser",
        "ftplib",
        "smtplib",
        "http",
        "ssl",
        "io",
        "code",
        "codeop",
        "runpy",
        "pkgutil",
        "marshal",
        "traceback",
        "linecache",
        "platform",
        "getpass",
        "pty",
        "mmap",
    }
)

# Atributos prohibidos en cualquier objeto: lectura/escritura de
# archivos y red por pandas/numpy, evaluación y llegadas al sistema.
# Los atributos que empiezan por «_» también quedan fuera (internos de
# pandas y dunder como «__class__»): el código de una transformación
# no los necesita y son la vía clásica de escape.
ATRIBUTOS_PROHIBIDOS = frozenset(
    {
        "eval",
        "query",
        "read_csv",
        "read_csv2",
        "read_table",
        "read_excel",
        "read_json",
        "read_parquet",
        "read_pickle",
        "read_sql",
        "read_sql_table",
        "read_sql_query",
        "read_html",
        "read_xml",
        "read_fwf",
        "read_clipboard",
        "read_hdf",
        "read_feather",
        "read_stata",
        "read_sas",
        "read_spss",
        "read_gbq",
        "read_orc",
        "to_csv",
        "to_excel",
        "to_json",
        "to_parquet",
        "to_pickle",
        "to_sql",
        "to_html",
        "to_xml",
        "to_clipboard",
        "to_hdf",
        "to_feather",
        "to_stata",
        "to_gbq",
        "to_orc",
        "to_latex",
        "to_markdown",
        "load",
        "save",
        "savez",
        "savez_compressed",
        "loadtxt",
        "savetxt",
        "genfromtxt",
        "fromfile",
        "tofile",
        "memmap",
        "system",
        "popen",
        "execv",
        "execve",
        "execl",
        "spawnl",
        "spawnv",
        "fork",
        "kill",
        "unlink",
        "rmdir",
        "mkdir",
        "listdir",
        "scandir",
        "getcwd",
        "chdir",
        "environ",
        "getenv",
        "putenv",
        "io",
        "os",
        "sys",
        "subprocess",
        "socket",
        "ctypes",
        "importlib",
        "pathlib",
        "shutil",
        "pickle",
        "modules",
        "builtins",
        "globals",
        "locals",
        "func_globals",
        "gi_frame",
        "cr_frame",
        "tb_frame",
        "mro",
        "subclasses",
        "attrgetter",
        "methodcaller",
        "itemgetter",
    }
)

# Plantilla visible al crear el paso: el contrato, en el propio editor.
PLANTILLA_CODIGO_PYTHON = """# Paso avanzado · Mi código Python (con pandas)
# Contrato: entra UNA tabla en «datos» y sale UNA tabla en «resultado».
# «datos» es un DataFrame de pandas; «pd» y «np» ya están cargados.
# Las columnas numéricas llegan como números y las de fecha como
# fechas, según el tipo declarado de cada columna; lo que no encaje
# en su tipo llega vacío (NaN) y el paso lo cuenta en su aviso.
# Sin archivos, sin red y sin sistema operativo: solo transformar.
# Puedes importar pandas, numpy y módulos seguros (math, re, datetime…).
# Ejemplo: quedarte con las filas de un canal y crear una columna.
#
#   resultado = datos[datos["canal"] == "Online"].copy()
#   resultado["importe_con_iva"] = resultado["importe"] * 1.21
#
# Tal cual está, el paso devuelve la tabla sin tocar:
resultado = datos.copy()
"""

_CONTRATO = (
    "En este paso solo entra una tabla («datos», un DataFrame de "
    "pandas) y sale una tabla («resultado», otro DataFrame), sin "
    "archivos, red ni sistema operativo."
)


def validar_codigo_python(codigo: str) -> None:
    """Control estricto previo del código Python, en llano.

    Args:
        codigo: código escrito por la persona en el paso.

    Raises:
        ValueError: si pasa el tope, no se entiende o usa archivos,
            red, sistema, módulos no permitidos o evaluación
            dinámica; nombra lo prohibido y el camino bueno.
    """
    if not isinstance(codigo, str) or not codigo.strip():
        raise ValueError(
            "Escribe tu código Python en el paso: entra «datos» y debe "
            "salir «resultado» con tu tabla transformada."
        )
    if len(codigo) > MAX_CODIGO_PYTHON:
        raise ValueError(
            f"Tu código Python pasa de {MAX_CODIGO_PYTHON:,} caracteres "
            "y no se ha ejecutado. Acórtalo; el resto del flujo sigue igual."
        )
    try:
        arbol = ast.parse(codigo)
    except SyntaxError as error:
        detalle = error.msg or "sintaxis no válida"
        raise ValueError(
            f"Tu código Python no se entiende (línea {error.lineno or '?'}: "
            f"{detalle}) y no se ha ejecutado. Revisa esa línea; el resto "
            "del flujo sigue igual."
        ) from None
    prohibidos: list[str] = []
    for nodo in ast.walk(arbol):
        if isinstance(nodo, ast.Import):
            for alias in nodo.names:
                if alias.name not in MODULOS_PERMITIDOS:
                    prohibidos.append(f"importar «{alias.name}»")
        elif isinstance(nodo, ast.ImportFrom):
            modulo = nodo.module or ""
            if nodo.level or modulo not in MODULOS_PERMITIDOS:
                prohibidos.append(f"importar desde «{modulo or '.'}»")
            for alias in nodo.names:
                if alias.name.startswith("_") or alias.name in ATRIBUTOS_PROHIBIDOS:
                    prohibidos.append(f"«{alias.name}»")
        elif isinstance(nodo, ast.Name):
            if nodo.id in NOMBRES_PROHIBIDOS or nodo.id.startswith("__"):
                prohibidos.append(f"«{nodo.id}»")
        elif isinstance(nodo, ast.Attribute):
            if nodo.attr.startswith("_") or nodo.attr in ATRIBUTOS_PROHIBIDOS:
                prohibidos.append(f"«.{nodo.attr}»")
        elif isinstance(nodo, ast.FunctionDef | ast.AsyncFunctionDef):
            if isinstance(nodo, ast.AsyncFunctionDef):
                prohibidos.append("«async def»")
            if nodo.name.startswith("__"):
                prohibidos.append(f"«{nodo.name}»")
        elif isinstance(nodo, ast.Await):
            prohibidos.append("«await»")
        elif isinstance(nodo, ast.Global | ast.Nonlocal):
            prohibidos.append("«global»" if isinstance(nodo, ast.Global) else "«nonlocal»")
        elif (
            isinstance(nodo, ast.Constant)
            and isinstance(nodo.value, str)
            # «{0.__class__}».format(…): la cadena esconde el atributo.
            and (".__" in nodo.value or "[__" in nodo.value)
        ):
            prohibidos.append("un atributo escondido en un texto de formato")
    if prohibidos:
        vistos: list[str] = []
        for prohibido in prohibidos:
            if prohibido not in vistos:
                vistos.append(prohibido)
        lista = ", ".join(vistos[:5])
        raise ValueError(
            f"Tu código Python usa {lista} y no se ha ejecutado: "
            + _CONTRATO
            + " Quita eso y vuelve a ejecutar; el resto del flujo sigue igual."
        )


# Envoltorio del proceso hijo: lee la entrada, ejecuta el código con
# builtins recortados y gancho de auditoría, y escribe el resultado ya
# comprobado (una tabla, valores simples, topes). El error del código
# sale en un archivo aparte, en llano, con su línea.
_ENVOLTORIO = r"""
import builtins
import datetime
import decimal
import json
import math
import sys
from pathlib import Path

base = Path(sys.argv[1])
limites = json.loads(sys.argv[2])
salida_error = base / "error.json"
salida_resultado = base / "resultado.json"


def fallar(mensaje, tipo="error"):
    try:
        salida_error.write_text(
            json.dumps({"mensaje": str(mensaje)[:800], "tipo": tipo}),
            encoding="utf-8",
        )
    except OSError:
        pass
    raise SystemExit(3)


try:
    import numpy as np
    import pandas as pd
except Exception as error:  # pragma: no cover - pandas es dependencia base
    fallar("No se ha podido preparar pandas en el proceso aislado.", "preparacion")

# Límites del sistema donde existen (Linux/macOS). En Windows no hay
# resource: queda el límite de tiempo del proceso padre, declarado.
try:
    import resource

    memoria = int(limites["memoria_mb"]) * 1024 * 1024
    resource.setrlimit(resource.RLIMIT_AS, (memoria, memoria))
    cpu = int(limites["cpu_segundos"])
    resource.setrlimit(resource.RLIMIT_CPU, (cpu, cpu + 2))
    resource.setrlimit(resource.RLIMIT_FSIZE, (256 * 1024 * 1024,) * 2)
    resource.setrlimit(resource.RLIMIT_NOFILE, (128, 128))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
except (ImportError, OSError, ValueError):
    pass

try:
    entrada = json.loads((base / "entrada.json").read_text(encoding="utf-8"))
    codigo = (base / "codigo.py").read_text(encoding="utf-8")
except OSError:
    fallar("No se ha podido preparar la tabla de entrada.", "preparacion")

nombres = [columna["nombre"] for columna in entrada["columnas"]]
datos = pd.DataFrame(entrada["filas"], columns=nombres)
# Conversión según el tipo declarado de cada columna, contando lo
# que no encaja (llega vacío y el aviso del paso lo dice).
no_encajan = int(entrada.get("no_encajan") or 0)
for columna in entrada["columnas"]:
    nombre, tipo = columna["nombre"], columna["tipo"]
    serie = datos[nombre]
    con_valor = serie.notna() & (serie.astype(str).str.strip() != "")
    if tipo in ("numero", "entero", "porcentaje", "duracion"):
        convertida = pd.to_numeric(serie, errors="coerce")
        no_encajan += int((con_valor & convertida.isna()).sum())
        datos[nombre] = convertida
    elif tipo in ("fecha", "fecha_hora"):
        # Ya llegan en ISO desde el padre (formatos españoles leídos
        # con tipos.convertir). Con zonas mezcladas, pandas da
        # objetos y .dt no va: se pasa a hora de Madrid conservando
        # el instante; sin zona, tal cual, sin desplazar nada.
        textos = serie.astype(str)
        con_zona = bool(textos.str.contains(r"(?:[+-][0-9]{2}:[0-9]{2}|Z)$", regex=True).any())
        if con_zona:
            convertida = pd.to_datetime(serie, errors="coerce", format="mixed", utc=True)
            convertida = convertida.dt.tz_convert("Europe/Madrid").dt.tz_localize(None)
        else:
            convertida = pd.to_datetime(serie, errors="coerce", format="mixed")
        no_encajan += int((con_valor & convertida.isna()).sum())
        datos[nombre] = convertida
    elif tipo == "si_no":
        mapa = {"sí": True, "si": True, "true": True, "no": False, "false": False}
        convertida = serie.map(
            lambda v: v if isinstance(v, bool) else mapa.get(str(v).strip().lower())
        )
        no_encajan += int((con_valor & convertida.isna()).sum())
        datos[nombre] = convertida

MODULOS_PERMITIDOS = frozenset(json.loads(sys.argv[3]))
import_real = builtins.__import__


def importar_vigilado(nombre, globales=None, locales=None, fromlist=(), level=0):
    if level or nombre not in MODULOS_PERMITIDOS:
        raise ImportError(
            "«" + str(nombre) + "» no se puede importar en este paso: "
            "solo pandas, numpy y módulos seguros (math, re, datetime, "
            "statistics, collections, itertools, functools, json, "
            "random, decimal, fractions, unicodedata, heapq, bisect)."
        )
    return import_real(nombre, globales, locales, fromlist, level)


impreso = []


class SalidaConTope:
    def write(self, texto):
        if sum(len(parte) for parte in impreso) < 4000:
            impreso.append(str(texto)[:4000])
        return len(str(texto))

    def flush(self):
        pass


def imprimir(*args, **kwargs):
    kwargs.pop("file", None)
    builtins.print(*args, file=SalidaConTope(), **kwargs)


SEGUROS = (
    "abs all any bin bool bytearray bytes callable chr complex dict divmod enumerate "
    "filter float format frozenset hash hex int isinstance issubclass "
    "iter len list map max min next oct ord pow range repr reversed "
    "round set slice sorted str sum tuple type zip"
).split()
EXCEPCIONES = (
    "Exception ValueError TypeError KeyError IndexError "
    "ZeroDivisionError ArithmeticError LookupError RuntimeError "
    "StopIteration AssertionError AttributeError NameError"
).split()
builtins_recortados = {nombre: getattr(builtins, nombre) for nombre in SEGUROS}
builtins_recortados.update(
    {nombre: getattr(builtins, nombre) for nombre in EXCEPCIONES}
)
builtins_recortados["print"] = imprimir
builtins_recortados["__import__"] = importar_vigilado
builtins_recortados["__build_class__"] = builtins.__build_class__

# Gancho de auditoría: segunda capa, no retirable, activa solo
# mientras corre el código de la persona. Bloquea archivos fuera del
# intérprete, escritura de archivos, red, subprocesos y bibliotecas
# nativas aunque algo se escape de la validación estática.
estado = {"activo": False, "exec_propio": False}
raices_lectura = tuple(
    str(Path(raiz).resolve())
    for raiz in (sys.prefix, sys.base_prefix, "/usr/share/zoneinfo")
    if raiz
)
MODULOS_AUDITORIA_PROHIBIDOS = frozenset(
    "os sys subprocess socket ssl urllib http ftplib smtplib "
    "webbrowser shutil pathlib glob tempfile pickle marshal ctypes "
    "importlib inspect code codeop runpy pkgutil multiprocessing "
    "threading asyncio signal resource gc traceback linecache "
    "platform pty mmap getpass".split()
)


def gancho(evento, args):
    if not estado["activo"]:
        return
    if evento == "open":
        ruta, modo = args[0], args[1] if len(args) > 1 else None
        if isinstance(ruta, int):
            return
        texto_ruta = str(ruta)
        modo_texto = modo if isinstance(modo, str) else "r"
        if any(letra in modo_texto for letra in "wax+"):
            raise PermissionError(
                "escribir archivos no se puede en este paso: solo "
                "entra «datos» y sale «resultado»"
            )
        resuelta = str(Path(texto_ruta).resolve()) if texto_ruta else ""
        if not any(
            resuelta == raiz or resuelta.startswith(raiz + "/")
            for raiz in raices_lectura
        ):
            raise PermissionError(
                "leer archivos no se puede en este paso: solo entra "
                "«datos» y sale «resultado»"
            )
        return
    if evento == "import":
        modulo = str(args[0]).split(".")[0]
        if modulo in MODULOS_AUDITORIA_PROHIBIDOS:
            raise PermissionError(
                "«" + modulo + "» no se puede usar en este paso: solo "
                "entra «datos» y sale «resultado»"
            )
        return
    if evento in ("exec", "compile"):
        objeto = args[0]
        if (
            evento == "exec"
            and estado["exec_propio"]
            and getattr(objeto, "co_filename", "") == "mi_codigo_python"
        ):
            estado["exec_propio"] = False
            return
        nombre = getattr(objeto, "co_filename", "") or (
            args[1] if len(args) > 1 and isinstance(args[1], str) else ""
        )
        if nombre and not any(
            str(Path(str(nombre)).resolve()).startswith(raiz + "/")
            for raiz in raices_lectura
        ):
            raise PermissionError(
                "evaluar código dinámico no se puede en este paso ("
                + evento
                + ": "
                + str(nombre)[:120]
                + ")"
            )
        return
    if evento.split(".")[0] in (
        "socket",
        "subprocess",
        "os",
        "ctypes",
        "urllib",
        "ftplib",
        "smtplib",
        "webbrowser",
        "shutil",
        "pty",
    ):
        raise PermissionError(
            "archivos, red y sistema no se pueden usar en este paso: "
            "solo entra «datos» y sale «resultado»"
        )


sys.addaudithook(gancho)

entorno = {
    "__builtins__": builtins_recortados,
    "__name__": "mi_codigo_python",
    "datos": datos,
    "pd": pd,
    "np": np,
}
try:
    compilado = compile(codigo, "mi_codigo_python", "exec")
except SyntaxError as error:
    fallar(
        "línea " + str(error.lineno or "?") + ": " + (error.msg or "sintaxis no válida"),
        "sintaxis",
    )
estado["activo"] = True
estado["exec_propio"] = True
try:
    exec(compilado, entorno)
except MemoryError:
    estado["activo"] = False
    fallar(
        "tu código ha pedido más memoria de la permitida ("
        + str(limites["memoria_mb"])
        + " MB) y se ha detenido sin tumbar la app. Trabaja con "
        "menos filas o columnas, o agrupa antes.",
        "memoria",
    )
except RecursionError:
    estado["activo"] = False
    fallar("tu código se ha llamado a sí mismo sin parar y se ha detenido.", "error")
except Exception as error:
    estado["activo"] = False
    linea = ""
    rastro = error.__traceback__
    while rastro is not None:
        if rastro.tb_frame.f_code.co_filename == "mi_codigo_python":
            linea = "línea " + str(rastro.tb_lineno) + ": "
        rastro = rastro.tb_next
    fallar(linea + type(error).__name__ + ": " + str(error), "error")
estado["activo"] = False

if "resultado" not in entorno:
    fallar(
        "tu código no deja ningún «resultado»: asigna "
        "resultado = tu DataFrame transformado.",
        "contrato",
    )
resultado = entorno["resultado"]
if not isinstance(resultado, pd.DataFrame):
    fallar(
        "«resultado» debe ser una tabla (un DataFrame de pandas) y es "
        "un " + type(resultado).__name__ + ". Asigna por ejemplo "
        "resultado = datos.copy() y transforma esa tabla.",
        "contrato",
    )
if len(resultado) > limites["max_filas"] or len(resultado.columns) > limites["max_columnas"]:
    fallar(
        "«resultado» es demasiado grande para este paso (tope: "
        + format(limites["max_filas"], ",").replace(",", ".")
        + " filas y "
        + str(limites["max_columnas"])
        + " columnas). Filtra o agrupa antes de devolverlo.",
        "contrato",
    )
columnas = [str(nombre) for nombre in resultado.columns]
if len(set(columnas)) != len(columnas):
    repetidas = sorted({c for c in columnas if columnas.count(c) > 1})
    fallar(
        "«resultado» lleva columnas con el nombre repetido ("
        + ", ".join("«" + c + "»" for c in repetidas[:5])
        + "): renómbralas para que cada columna se distinga.",
        "contrato",
    )
if any(not columna.strip() for columna in columnas):
    fallar("«resultado» lleva una columna sin nombre: ponle nombre.", "contrato")


def valor_simple(valor, columna):
    if valor is None or valor is pd.NA or valor is pd.NaT:
        return None
    if isinstance(valor, bool) or isinstance(valor, np.bool_):
        return bool(valor)
    if isinstance(valor, (int, np.integer)):
        return int(valor)
    if isinstance(valor, (float, np.floating)):
        numero = float(valor)
        if math.isnan(numero):
            return None
        if math.isinf(numero):
            fallar(
                "«resultado» lleva infinitos en «" + columna + "» "
                "(por ejemplo al dividir entre cero): corrige esos "
                "valores o déjalos vacíos antes de devolver la tabla.",
                "contrato",
            )
        return numero
    if isinstance(valor, decimal.Decimal):
        return float(valor)
    if isinstance(valor, pd.Timestamp):
        if pd.isna(valor):
            return None
        return valor.isoformat()
    if isinstance(valor, datetime.datetime):
        return valor.isoformat()
    if isinstance(valor, datetime.date):
        return valor.isoformat()
    if isinstance(valor, str):
        return valor
    fallar(
        "«resultado» lleva en «" + columna + "» un valor que no es "
        "simple (" + type(valor).__name__ + "): cada celda debe ser "
        "texto, número, sí/no, fecha o vacío.",
        "contrato",
    )


filas = []
for registro in resultado.to_dict("records"):
    filas.append(
        {
            columna: valor_simple(registro[original], columna)
            for columna, original in zip(columnas, resultado.columns, strict=True)
        }
    )
salida_resultado.write_text(
    json.dumps(
        {
            "columnas": columnas,
            "filas": filas,
            "impreso": "".join(impreso).strip()[:2000],
            "no_encajan": no_encajan,
        },
        ensure_ascii=False,
    ),
    encoding="utf-8",
)
"""


def _entorno_minimo(carpeta: Path) -> dict[str, str]:
    """Entorno del hijo: sin secretos de la app, con hora de negocio."""
    entorno = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": str(carpeta),
        "TMPDIR": str(carpeta),
        "TEMP": str(carpeta),
        "TMP": str(carpeta),
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
        "TZ": "Europe/Madrid",
        "PYTHONHASHSEED": "0",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONNOUSERSITE": "1",
        "OMP_NUM_THREADS": "1",
        "OPENBLAS_NUM_THREADS": "1",
        "MKL_NUM_THREADS": "1",
        "NUMEXPR_NUM_THREADS": "1",
    }
    for clave in ("SYSTEMROOT", "WINDIR", "COMSPEC", "PATHEXT"):
        if clave in os.environ:
            entorno[clave] = os.environ[clave]
    return entorno


def _comando_bubblewrap(carpeta: Path, comando: list[str], entorno: dict) -> list[str] | None:
    """Comando con bubblewrap si está: sin red y FS mínimo solo lectura.

    Solo se montan el intérprete y las bibliotecas del sistema en
    solo lectura y la carpeta temporal de esta ejecución escribible;
    la carpeta del usuario y ``/etc`` no existen dentro. Devuelve
    ``None`` si bubblewrap no está o no es Linux.
    """
    if sys.platform == "win32":
        return None
    bwrap = shutil.which("bwrap")
    if not bwrap:
        return None
    montajes: list[str] = []
    for ruta in ("/usr", "/lib", "/lib64", "/bin", "/sbin"):
        if Path(ruta).exists():
            montajes += ["--ro-bind", ruta, ruta]
    for raiz in {sys.prefix, sys.base_prefix}:
        if raiz and Path(raiz).exists() and not raiz.startswith(("/usr/", "/lib")):
            montajes += ["--ro-bind", raiz, raiz]
    variables: list[str] = []
    for clave, valor in entorno.items():
        variables += ["--setenv", clave, valor]
    return [
        bwrap,
        *montajes,
        "--dev",
        "/dev",
        "--tmpfs",
        "/tmp",
        "--bind",
        str(carpeta),
        str(carpeta),
        "--unshare-all",
        "--die-with-parent",
        "--clearenv",
        *variables,
        "--chdir",
        str(carpeta),
        *comando,
    ]


def _matar_arbol(proceso: subprocess.Popen) -> None:
    """Mata el hijo y lo que haya lanzado, sin dejar huérfanos."""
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


def _tipo_columna(valores: list) -> str:
    """Tipo ETLMaster de una columna de salida, desde sus valores."""
    con_valor = [valor for valor in valores if valor is not None]
    if not con_valor:
        return "texto"
    if all(isinstance(valor, bool) for valor in con_valor):
        return "si_no"
    if all(isinstance(valor, int) and not isinstance(valor, bool) for valor in con_valor):
        return "entero"
    if all(isinstance(valor, int | float) and not isinstance(valor, bool) for valor in con_valor):
        return "numero"
    return "texto"


def ejecutar_codigo_python(
    tabla: Tabla,
    codigo: str,
    *,
    tiempo_limite: int = TIEMPO_LIMITE_SEGUNDOS,
    memoria_mb: int = MEMORIA_LIMITE_MB,
) -> dict:
    """Ejecuta el código del paso en el sandbox y devuelve su tabla.

    Args:
        tabla: tabla que entra (única entrada, como ``datos``).
        codigo: código Python de la persona.
        tiempo_limite: segundos de pared antes de detener el hijo.
        memoria_mb: tope de memoria del hijo donde el sistema lo
            permite (``RLIMIT_AS``).

    Returns:
        Dict ``{tabla, impreso, aislamiento, no_encajan}``: la tabla
        de salida ya
        tipada, lo que el código imprimió (con tope) y qué aislamiento
        se usó de verdad («bubblewrap» o «proceso_separado»).

    Raises:
        ValueError: en llano si el código usa lo prohibido, falla,
            se pasa de tiempo o memoria o no devuelve una tabla;
            aislado a este paso, sin tumbar la app.
    """
    validar_codigo_python(codigo)
    if len(tabla.filas) > MAX_FILAS_CODIGO_PYTHON:
        raise ValueError(
            f"Este paso admite hasta {MAX_FILAS_CODIGO_PYTHON:,} filas y "
            "la tabla que llega tiene más. Filtra o agrupa antes."
        )
    limites = {
        "memoria_mb": memoria_mb,
        "cpu_segundos": max(1, tiempo_limite - 2),
        "max_filas": MAX_FILAS_CODIGO_PYTHON,
        "max_columnas": MAX_COLUMNAS_CODIGO_PYTHON,
    }
    # Conversión en el padre con el mismo lector que el resto de la
    # app: «1.234,56 €», «28,5 %», «7:30», «05/02/2026» (5 de
    # febrero) llegan ya canónicos al hijo. Lo que no encaja llega
    # vacío y se cuenta; el texto viaja tal cual.
    filas_entrada: list[dict] = []
    no_encajan = 0
    for fila in tabla.filas:
        convertida: dict = {}
        for columna in tabla.columnas:
            valor = fila.get(columna.nombre)
            if columna.tipo == "texto" or columna.tipo not in TIPOS or es_vacio(valor):
                convertida[columna.nombre] = valor
                continue
            try:
                convertida[columna.nombre] = convertir(valor, columna.tipo)
            except ValueError:
                convertida[columna.nombre] = None
                no_encajan += 1
        filas_entrada.append(convertida)
    with tempfile.TemporaryDirectory(prefix="etlmaster-python-") as carpeta_texto:
        carpeta = Path(carpeta_texto)
        (carpeta / "entrada.json").write_text(
            json.dumps(
                {
                    "columnas": [
                        {"nombre": columna.nombre, "tipo": columna.tipo}
                        for columna in tabla.columnas
                    ],
                    "filas": filas_entrada,
                    "no_encajan": no_encajan,
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        (carpeta / "codigo.py").write_text(codigo, encoding="utf-8")
        (carpeta / "envoltorio.py").write_text(_ENVOLTORIO, encoding="utf-8")
        comando = [
            sys.executable,
            "-I",
            str(carpeta / "envoltorio.py"),
            str(carpeta),
            json.dumps(limites),
            json.dumps(sorted(MODULOS_PERMITIDOS)),
        ]
        entorno = _entorno_minimo(carpeta)
        intentos: list[tuple[str, list[str]]] = []
        con_bwrap = _comando_bubblewrap(carpeta, comando, entorno)
        if con_bwrap is not None:
            intentos.append(("bubblewrap", con_bwrap))
        # En modo servidor, sin aislamiento del sistema no se ejecuta
        # (igual que R): una cuenta no corre código solo con AST. El
        # modo se detecta como en el resto (1/true/sí o config), no
        # solo «=1»: con «=true» el servidor arrancaba con cuentas y
        # aquí se caía a proceso separado sin aislamiento.
        from etlmaster.servidor import modo_servidor_activado

        en_servidor = modo_servidor_activado()
        if en_servidor:
            if not intentos:
                raise ValueError(
                    "En el servicio web, «Mi código Python» necesita "
                    "aislamiento del sistema (bubblewrap) y aquí no "
                    "está disponible, así que no se ha ejecutado nada."
                )
        else:
            intentos.append(("proceso_separado", comando))
        aislamiento = "proceso_separado"
        codigo_salida: int | None = None
        transcurrido = 0.0
        errores_hijo = ""
        for indice, (nombre_aislamiento, comando_intento) in enumerate(intentos):
            for nombre in ("resultado.json", "error.json"):
                (carpeta / nombre).unlink(missing_ok=True)
            inicio_intento = time.monotonic()
            try:
                with (
                    (carpeta / "stdout.txt").open("wb") as salida_f,
                    (carpeta / "stderr.txt").open("wb") as errores_f,
                ):
                    proceso = subprocess.Popen(
                        comando_intento,
                        stdout=salida_f,
                        stderr=errores_f,
                        stdin=subprocess.DEVNULL,
                        cwd=carpeta,
                        env=entorno,
                        start_new_session=sys.platform != "win32",
                    )
                    try:
                        codigo_salida = proceso.wait(timeout=tiempo_limite)
                    except subprocess.TimeoutExpired:
                        _matar_arbol(proceso)
                        raise ValueError(
                            "Tu código Python ha tardado más de "
                            f"{tiempo_limite} segundos y se ha detenido "
                            "sin tumbar la app. Revisa si hay un bucle "
                            "que no termina o trabaja con menos filas; "
                            "el resto del flujo sigue igual."
                        ) from None
            except OSError as error:
                if indice + 1 < len(intentos):
                    continue
                raise ValueError(
                    "No se ha podido arrancar el proceso aislado de "
                    "este paso. El resto del flujo sigue igual."
                ) from error
            aislamiento = nombre_aislamiento
            transcurrido = time.monotonic() - inicio_intento
            errores_hijo = (carpeta / "stderr.txt").read_text(encoding="utf-8", errors="replace")[
                :2000
            ]
            if (carpeta / "resultado.json").is_file() or (carpeta / "error.json").is_file():
                break
            if nombre_aislamiento == "bubblewrap" and errores_hijo.strip().startswith("bwrap:"):
                if en_servidor:
                    # Fallar cerrado y en llano: en servidor no se
                    # repite sin aislamiento.
                    raise ValueError(
                        "En el servicio web, «Mi código Python» necesita "
                        "aislamiento del sistema (bubblewrap) y aquí no ha "
                        "podido arrancar, así que no se ha ejecutado nada. "
                        "Pide a quien administra el servidor que lo revise."
                    )
                # bubblewrap no puede en este equipo: se repite sin esa
                # capa, con el resto de la frontera intacta, y el
                # resultado declara el aislamiento real.
                continue
            break
        ruta_error = carpeta / "error.json"
        if ruta_error.is_file():
            try:
                datos_error = json.loads(ruta_error.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                datos_error = {}
            mensaje = str(datos_error.get("mensaje") or "error sin detalle")
            raise ValueError(
                "Tu código Python ha fallado en este paso: "
                + mensaje
                + " Revisa el código; el resto del flujo sigue igual."
            )
        ruta_resultado = carpeta / "resultado.json"
        if codigo_salida != 0 or not ruta_resultado.is_file():
            # bubblewrap devuelve 128+señal cuando el hijo muere por
            # una señal; sin bubblewrap, el código es -señal.
            senal = None
            if codigo_salida is not None and codigo_salida < 0:
                senal = -codigo_salida
            elif codigo_salida is not None and codigo_salida > 128:
                senal = codigo_salida - 128
            if senal is not None:
                if senal == getattr(signal, "SIGXCPU", -1) or (
                    senal == signal.SIGKILL and transcurrido >= tiempo_limite - 3
                ):
                    raise ValueError(
                        "Tu código Python ha pasado el límite de tiempo "
                        "de cálculo y se ha detenido sin tumbar la app. "
                        "Revisa si hay un bucle que no termina; el resto "
                        "del flujo sigue igual."
                    )
                if senal == signal.SIGKILL:
                    raise ValueError(
                        "Tu código Python se ha detenido por pasar el "
                        "límite de memoria o de tiempo, sin tumbar la "
                        "app. Trabaja con menos filas o columnas; el "
                        "resto del flujo sigue igual."
                    )
            raise ValueError(
                "Tu código Python no ha devuelto una tabla que se "
                "entienda y este paso no se ha calculado. Revisa el "
                "código; el resto del flujo sigue igual."
            )
        if ruta_resultado.stat().st_size > 256 * 1024 * 1024:
            raise ValueError(
                "«resultado» es demasiado grande para este paso. "
                "Filtra o agrupa antes de devolverlo."
            )
        datos_resultado = json.loads(ruta_resultado.read_text(encoding="utf-8"))
    nombres = [str(nombre) for nombre in datos_resultado.get("columnas") or []]
    filas = datos_resultado.get("filas") or []
    if len(filas) > MAX_FILAS_CODIGO_PYTHON or len(nombres) > MAX_COLUMNAS_CODIGO_PYTHON:
        raise ValueError("«resultado» es demasiado grande para este paso. Filtra o agrupa antes.")
    columnas = tuple(
        Columna(nombre, _tipo_columna([fila.get(nombre) for fila in filas])) for nombre in nombres
    )
    return {
        "tabla": Tabla(columnas, filas),
        "impreso": str(datos_resultado.get("impreso") or ""),
        "aislamiento": aislamiento,
        "no_encajan": int(datos_resultado.get("no_encajan") or 0),
    }
