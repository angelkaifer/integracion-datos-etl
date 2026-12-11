"""Lectura y escritura de archivos en bruto: CSV, JSON, XLSX, ODS, XML y TSV.

La llegada es en bruto: ``leer_archivo`` devuelve las filas tal cual vienen,
sin limpiar, convertir ni rechazar valores («NO ES UN NÚMERO», una fecha
imposible o un email roto llegan tal cual; corregirlos es trabajo del
lienzo). Solo un archivo corrupto o no admitido es error de fuente, con un
``ValueError`` en lenguaje llano.

La escritura convierte una ``Tabla`` del dominio a bytes descargables sin
limpiar nada: None sale vacío (``null`` en JSON) y los booleanos salen como
«sí»/«no» (``true``/``false`` en JSON). Un importe guardado como texto
«20.00» sale «20.00» en los formatos máquina; en el CSV español sale
«20,00» con separador punto y coma, como guarda Excel en español. Si el
valor ya es un número (20.0), sale como número y los ceros finales no
existen que conservar. La copia de informe en PDF va aparte
(``escribir_pdf``), con el origen de las cifras.
"""

import csv
import io
import json
import math
import re
import xml.etree.ElementTree as ET
import zipfile
from datetime import date, datetime, time
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from etlmaster.dominio import Tabla

# Valor de celda tal cual llegó (mismo criterio que el dominio).
Valor = str | int | float | bool | None


def _error_lectura(nombre: str, motivo: str) -> ValueError:
    """Construye el error llano de fuente para un archivo ilegible.

    Args:
        nombre: nombre del archivo que se intentó leer.
        motivo: explicación breve en lenguaje llano.

    Returns:
        ValueError listo para mostrar a la persona usuaria.
    """
    return ValueError(f"No se ha podido leer el archivo «{nombre}»: {motivo}")


def _nombres_unicos(cabeceras: list[Any]) -> list[str]:
    """Normaliza solo los nombres de columna, sin tocar los datos.

    Un nombre vacío pasa a «columna N» (su posición, desde 1) y un nombre
    repetido pasa a «nombre (2)», «nombre (3)»… para no perder ninguna
    columna. El resto de nombres se conserva tal cual.

    Args:
        cabeceras: valores de la fila de cabecera, tal cual llegaron.

    Returns:
        Lista de nombres únicos, en el mismo orden.
    """
    nombres: list[str] = []
    usados: set[str] = set()
    for posicion, cabecera in enumerate(cabeceras, start=1):
        if isinstance(cabecera, (datetime, date, time)):
            nombre = cabecera.isoformat()
        elif cabecera is None:
            nombre = ""
        elif isinstance(cabecera, str):
            nombre = cabecera
        else:
            nombre = str(cabecera)
        if not nombre.strip():
            nombre = f"columna {posicion}"
        if nombre in usados:
            sufijo = 2
            while f"{nombre} ({sufijo})" in usados:
                sufijo += 1
            nombre = f"{nombre} ({sufijo})"
        usados.add(nombre)
        nombres.append(nombre)
    return nombres


def _valor_json(valor: Any) -> Valor:
    """Deja un valor JSON como valor de celda en bruto.

    Args:
        valor: valor leído de un objeto JSON.

    Returns:
        El valor tal cual si es escalar; un objeto o lista anidados se
        conservan como texto JSON para no perder la información.
    """
    if valor is None or isinstance(valor, (str, int, float, bool)):
        return valor
    return json.dumps(valor, ensure_ascii=False)


def _valor_xlsx(valor: Any, formato: str = "") -> Valor:
    """Deja un valor de celda XLSX como valor en bruto.

    Args:
        valor: valor leído con openpyxl.
        formato: formato numérico de la celda; distingue una fecha sin hora
            (que Excel guarda como medianoche) de una fecha con hora.

    Returns:
        Fechas y horas como texto ISO; el resto, tal cual.
    """
    if isinstance(valor, datetime):
        formato_limpio = re.sub(r'"[^"]*"|\[[^\]]*\]', "", formato or "").lower()
        sin_hora = valor.time() == time(0, 0) and not re.search(r"[hs]", formato_limpio)
        return valor.date().isoformat() if sin_hora else valor.isoformat()
    if isinstance(valor, (date, time)):
        return valor.isoformat()
    if valor is None or isinstance(valor, (str, int, float, bool)):
        return valor
    return str(valor)


def _delimitador_csv(texto: str) -> str:
    """Detecta el separador de campos mirando la primera línea con contenido.

    Excel en español guarda el CSV con punto y coma (la coma es el decimal),
    así que contar solo comas rechazaría el archivo más común. Se cuentan
    coma, punto y coma y tabulador fuera de comillas en la cabecera y gana
    el más frecuente; en empate, la coma.

    Args:
        texto: contenido CSV ya decodificado.

    Returns:
        El separador detectado: ",", ";" o tabulador.
    """
    for linea in texto.splitlines():
        if not linea.strip():
            continue
        conteo = {",": 0, ";": 0, "\t": 0}
        en_comillas = False
        for caracter in linea:
            if caracter == '"':
                en_comillas = not en_comillas
            elif not en_comillas and caracter in conteo:
                conteo[caracter] += 1
        mejor = max(conteo, key=lambda sep: conteo[sep])
        return mejor if conteo[mejor] > conteo[","] else ","
    return ","


def _filas_csv(nombre: str, texto: str, delimitador: str = ",") -> list[list[str]]:
    """Parte el texto CSV en filas de campos tal cual vienen.

    Solo se quita un espacio tras cada coma, que es formato; el resto de
    espacios (al principio de la primera columna, dobles, al final o dentro
    de comillas) se conserva tal cual, porque la llegada es en bruto y
    recortarlos es trabajo del lienzo. No se usa ``skipinitialspace`` del
    módulo csv porque también recorta el espacio inicial de la primera
    columna, que sí es dato.

    Args:
        nombre: nombre del archivo, para los mensajes de error.
        texto: contenido CSV ya decodificado.

    Returns:
        Filas de campos; una línea en blanco sale como lista vacía.

    Raises:
        ValueError: si una comilla queda sin cerrar.
    """
    filas: list[list[str]] = []
    indice = 0
    total = len(texto)
    while indice < total:
        if texto[indice] in "\r\n":
            # Línea en blanco: no es una fila de datos.
            indice += 2 if texto[indice : indice + 2] == "\r\n" else 1
            filas.append([])
            continue
        campos: list[str] = []
        while True:
            if campos and indice < total and texto[indice] == " ":
                indice += 1  # el espacio tras la coma es formato
            if indice < total and texto[indice] == '"':
                indice += 1
                partes: list[str] = []
                while True:
                    if indice >= total:
                        raise _error_lectura(
                            nombre,
                            "el CSV está mal formado (una comilla queda sin cerrar). "
                            "Corrige el archivo y vuelve a subirlo.",
                        )
                    if texto[indice] == '"':
                        if texto[indice + 1 : indice + 2] == '"':
                            partes.append('"')
                            indice += 2
                        else:
                            indice += 1
                            break
                    else:
                        partes.append(texto[indice])
                        indice += 1
                campo = "".join(partes)
                # Lo que siga tras la comilla de cierre se conserva tal cual.
                inicio = indice
                while indice < total and texto[indice] not in delimitador + "\r\n":
                    indice += 1
                campo += texto[inicio:indice]
            else:
                inicio = indice
                while indice < total and texto[indice] not in delimitador + "\r\n":
                    indice += 1
                campo = texto[inicio:indice]
            campos.append(campo)
            if indice < total and texto[indice] == delimitador:
                indice += 1
                if indice >= total or texto[indice] in "\r\n":
                    campos.append("")
                    break
                continue
            break
        if texto[indice : indice + 2] == "\r\n":
            indice += 2
        elif indice < total and texto[indice] in "\r\n":
            indice += 1
        filas.append(campos)
    return filas


def _leer_csv(nombre: str, contenido: bytes) -> tuple[list[str], list[dict]]:
    """Lee un CSV en bruto: valores tal cual, sin limpiar nada.

    Args:
        nombre: nombre del archivo, para los mensajes de error.
        contenido: bytes del archivo.

    Returns:
        Par (columnas, filas); cada fila es un dict con todas las columnas
        (None en los campos que faltan).

    Raises:
        ValueError: si el archivo está vacío, no es texto UTF-8, el CSV está
            mal formado o una fila tiene más campos que la cabecera.
    """
    # Excel guarda «Texto Unicode» en UTF-16 con tabuladores: se acepta
    # por su marca de orden de bytes, sin tocar los valores.
    if contenido[:2] in (b"\xff\xfe", b"\xfe\xff"):
        try:
            texto = contenido.decode("utf-16")
        except UnicodeDecodeError:
            raise _error_lectura(
                nombre,
                "no es un archivo de texto válido. Guárdalo como CSV UTF-8 y vuelve a subirlo.",
            ) from None
    else:
        try:
            texto = contenido.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise _error_lectura(
                nombre,
                "no es un archivo de texto en UTF-8. Guárdalo como CSV UTF-8 y vuelve a subirlo.",
            ) from None
    # Las líneas en blanco no son filas de datos; una fila de campos vacíos
    # (,,,,,,) sí se conserva tal cual.
    filas_crudas = [
        fila for fila in _filas_csv(nombre, texto, _delimitador_csv(texto)) if fila != []
    ]
    if not filas_crudas:
        raise _error_lectura(nombre, "está vacío, no tiene ni cabecera.")
    columnas = _nombres_unicos(list(filas_crudas[0]))
    filas: list[dict] = []
    for numero, campos in enumerate(filas_crudas[1:], start=2):
        if len(campos) > len(columnas):
            raise _error_lectura(
                nombre,
                f"la fila {numero} tiene {len(campos)} campos y la cabecera "
                f"solo {len(columnas)}. Revisa esa fila y vuelve a subirlo.",
            )
        completos: list[Valor] = list(campos) + [None] * (len(columnas) - len(campos))
        filas.append(dict(zip(columnas, completos, strict=True)))
    return columnas, filas


def _leer_json(nombre: str, contenido: bytes) -> tuple[list[str], list[dict]]:
    """Lee un JSON en bruto: lista de objetos, valores tal cual.

    Args:
        nombre: nombre del archivo, para los mensajes de error.
        contenido: bytes del archivo.

    Returns:
        Par (columnas, filas); las columnas son la unión de claves en orden
        de aparición y cada fila lleva todas las columnas (None si falta).

    Raises:
        ValueError: si no es JSON válido o no es una lista de objetos.
    """

    def _constante_no_valida(constante: str) -> None:
        raise ValueError(constante)

    try:
        datos = json.loads(contenido.decode("utf-8-sig"), parse_constant=_constante_no_valida)
    except RecursionError:
        raise _error_lectura(
            nombre,
            "está anidado demasiado profundo para leerlo. "
            "Simplifica el archivo y vuelve a subirlo.",
        ) from None
    except (UnicodeDecodeError, ValueError):
        raise _error_lectura(
            nombre, "no es un JSON válido. Revisa el archivo y vuelve a subirlo."
        ) from None

    # Caracteres que no se pueden guardar como texto (surrogates sueltos):
    # error llano de fuente, no el mensaje técnico de la codificación.
    def _texto_guardable(valor: object) -> bool:
        if isinstance(valor, str):
            try:
                valor.encode("utf-8")
            except UnicodeEncodeError:
                return False
        elif isinstance(valor, list):
            return all(_texto_guardable(v) for v in valor)
        elif isinstance(valor, dict):
            return all(
                _texto_guardable(clave) and _texto_guardable(v) for clave, v in valor.items()
            )
        return True

    if not _texto_guardable(datos):
        raise _error_lectura(
            nombre,
            "lleva caracteres que no se pueden guardar como texto. "
            "Revisa el archivo y vuelve a subirlo.",
        )
    if not isinstance(datos, list) or any(not isinstance(fila, dict) for fila in datos):
        raise _error_lectura(
            nombre,
            'debe ser una lista de objetos, por ejemplo [{"nombre": "Ana", "importe": 10}].',
        )
    claves: list[str] = []
    for fila in datos:
        for clave in fila:
            if clave not in claves:
                claves.append(clave)
    columnas = _nombres_unicos(claves)
    renombre = dict(zip(claves, columnas, strict=True))
    filas = [{renombre[clave]: _valor_json(fila.get(clave)) for clave in claves} for fila in datos]
    return columnas, filas


def _contar_formulas_xlsx(contenido: bytes) -> int:
    """Cuenta las celdas con fórmula de la primera hoja de un XLSX.

    Se lee el XML de la hoja dentro del zip en vez de reabrir el libro
    entero con openpyxl: en un libro de 50.000 filas la segunda pasada
    costaba casi tanto como la lectura. Ante cualquier duda devuelve 0
    (sin aviso), como hacía la pasada anterior si fallaba.

    Args:
        contenido: bytes del XLSX tal cual se subió.

    Returns:
        Número de celdas con fórmula en la primera hoja.
    """
    try:
        with zipfile.ZipFile(io.BytesIO(contenido)) as paquete:
            libro = ET.fromstring(paquete.read("xl/workbook.xml"))
            espacio = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
            hoja = libro.find(".//m:sheets/m:sheet", espacio)
            if hoja is None:
                return 0
            relacion = hoja.get(
                "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
            )
            relaciones = ET.fromstring(paquete.read("xl/_rels/workbook.xml.rels"))
            destino = None
            for entrada in relaciones:
                if entrada.get("Id") == relacion:
                    destino = entrada.get("Target") or ""
                    break
            if not destino:
                return 0
            ruta = destino.lstrip("/")
            if not ruta.startswith("xl/"):
                ruta = "xl/" + ruta
            xml_hoja = paquete.read(ruta)
    except Exception:
        return 0
    return xml_hoja.count(b"<f>") + xml_hoja.count(b"<f ")


def _leer_xlsx(nombre: str, contenido: bytes) -> tuple[list[str], list[dict], list[str]]:
    """Lee la primera hoja de un XLSX en bruto, valores tal cual.

    Args:
        nombre: nombre del archivo, para los mensajes de error.
        contenido: bytes del archivo.

    Returns:
        Par (columnas, filas); la primera fila es la cabecera y las fechas
        llegan como texto ISO.

    Raises:
        ValueError: si el archivo no es un XLSX legible o la hoja está vacía.
    """
    from openpyxl import load_workbook

    avisos: list[str] = []
    try:
        libro = load_workbook(io.BytesIO(contenido), read_only=True, data_only=True)
        if len(libro.worksheets) > 1:
            otras = ", ".join(f"«{hoja.title}»" for hoja in libro.worksheets[1:])
            avisos.append(
                f"El libro tiene {len(libro.worksheets)} hojas y solo se ha "
                f"leído la primera, «{libro.worksheets[0].title}». Las demás "
                f"({otras}) no se han cargado: sube cada hoja por separado "
                "si las necesitas."
            )
        hoja = libro.worksheets[0]
        # Una celda en la esquina (XFD1048576) haría iterar la hoja
        # entera: se rechaza por dimensión antes de leer, en llano.
        if (hoja.max_row or 0) > 2_000_001 or (hoja.max_column or 0) > 1000:
            libro.close()
            raise _error_lectura(
                nombre,
                f"la primera hoja llega hasta la fila {hoja.max_row} y la "
                f"columna {hoja.max_column}, más allá del máximo "
                "(2.000.000 de filas y 1000 columnas). Suele ser una celda "
                "perdida muy lejos: bórrala, guarda y vuelve a subirlo.",
            )
        filas_crudas = [
            [_valor_xlsx(celda.value, celda.number_format) for celda in fila]
            for fila in hoja.iter_rows()
        ]
        libro.close()
    except ValueError:
        raise
    except Exception:
        raise _error_lectura(
            nombre,
            "no parece un Excel (.xlsx) válido. Ábrelo en tu hoja de cálculo, "
            "guárdalo de nuevo como .xlsx y vuelve a subirlo.",
        ) from None
    # Las filas vacías del final son formato de la hoja, no datos; una fila
    # vacía entre datos se conserva tal cual.
    while filas_crudas and all(valor is None for valor in filas_crudas[-1]):
        filas_crudas.pop()
    if not filas_crudas:
        raise _error_lectura(nombre, "la primera hoja está vacía, no tiene ni cabecera.")
    columnas = _nombres_unicos(filas_crudas[0])
    filas = [
        {
            columna: campos[indice] if indice < len(campos) else None
            for indice, columna in enumerate(columnas)
        }
        for campos in filas_crudas[1:]
    ]
    # Celdas con fórmula: llega su último valor calculado o vacío si el
    # archivo nunca se calculó. Se avisa para que nada se pierda en silencio.
    formulas = _contar_formulas_xlsx(contenido)
    if formulas:
        avisos.append(
            f"Hay {formulas} {'celda' if formulas == 1 else 'celdas'} con "
            "fórmula: ha llegado su último valor calculado, o vacío si el "
            "archivo no se había calculado. La fórmula en sí no se carga."
        )
    return columnas, filas, avisos


def leer_archivo(nombre: str, contenido: bytes) -> tuple[list[str], list[dict]]:
    """Lee un archivo CSV, JSON o XLSX en bruto, sin limpiar nada.

    Args:
        nombre: nombre del archivo; su extensión decide el formato.
        contenido: bytes del archivo tal cual se subió.

    Returns:
        Par (columnas, filas): nombres de columna únicos y filas como dicts
        con todas las columnas y los valores tal cual llegaron.

    Raises:
        ValueError: con texto llano si la extensión no se admite o el
            archivo está corrupto (error de fuente).
    """
    columnas, filas, _avisos = leer_archivo_con_avisos(nombre, contenido)
    return columnas, filas


def leer_archivo_con_avisos(
    nombre: str, contenido: bytes
) -> tuple[list[str], list[dict], list[str]]:
    """Como ``leer_archivo`` y además avisos de lo que no se ha cargado.

    Args:
        nombre: nombre del archivo; su extensión decide el formato.
        contenido: bytes del archivo tal cual se subió.

    Returns:
        Tupla (columnas, filas, avisos en lenguaje llano): por ejemplo,
        hojas extra de un XLSX que no se han leído o celdas con fórmula.

    Raises:
        ValueError: con texto llano si la extensión no se admite o el
            archivo está corrupto (error de fuente).
    """
    extension = Path(nombre).suffix.lower()
    avisos: list[str] = []
    if extension == ".csv":
        columnas, filas = _leer_csv(nombre, contenido)
    elif extension == ".json":
        columnas, filas = _leer_json(nombre, contenido)
    elif extension == ".xlsx":
        columnas, filas, avisos = _leer_xlsx(nombre, contenido)
    else:
        columnas, filas = [], []
    if columnas or filas:
        # Topes contra archivos desbocados (un XLSX de 29 KB puede traer
        # millones de filas descomprimidas): error llano, no cuelgue.
        if len(columnas) > 1000:
            raise _error_lectura(
                nombre,
                f"tiene {len(columnas)} columnas y el máximo es 1000. "
                "Quita las que no necesites y vuelve a subirlo.",
            )
        if len(filas) > 2_000_000:
            raise _error_lectura(
                nombre,
                f"tiene {len(filas)} filas y el máximo es 2.000.000. "
                "Divídelo en partes y vuelve a subirlo.",
            )
        return columnas, filas, avisos
    raise _error_lectura(
        nombre, "solo se admiten archivos CSV, JSON y XLSX. Sube uno de esos formatos."
    )


def _nombres_tabla(tabla: "Tabla") -> list[str]:
    """Devuelve los nombres de columna de una tabla del dominio.

    Args:
        tabla: tabla a exportar.

    Returns:
        Nombres de columna en orden.
    """
    nombres = getattr(tabla, "nombres", None)
    if callable(nombres):
        return list(nombres())
    return [columna.nombre for columna in tabla.columnas]


def _valor_texto(valor: Valor) -> str:
    """Convierte un valor de celda a texto para CSV, TSV y XML.

    Args:
        valor: valor de la celda.

    Returns:
        Texto tal cual; None como vacío y booleanos como «sí»/«no».
    """
    if valor is None:
        return ""
    if isinstance(valor, bool):
        return "sí" if valor else "no"
    return str(valor)


def _texto_xml_valido(texto: str) -> str:
    """Sustituye caracteres que XML 1.0 no admite (p. ej. NUL) por «�».

    Sin esto, descargar XML/ODS/XLSX con un carácter de control produce
    un archivo corrupto o un error. El dato en bruto no se toca: solo
    cambia su representación al escribir esos formatos.
    """
    return "".join(
        caracter if caracter in "\t\n\r" or ord(caracter) >= 0x20 else "\ufffd"
        for caracter in texto
    )


def _texto_seguro_hoja(texto: str) -> str:
    """Neutraliza un texto que Excel/LibreOffice ejecutarían como fórmula.

    Una celda de texto que empieza por =, +, - o @ (o por tabulador o
    retorno) se ejecuta al abrir el CSV/TSV en una hoja de cálculo; con
    HYPERLINK o comandos externos es la inyección clásica al compartir el
    archivo. Se antepone un apóstrofo, que la hoja muestra como texto.

    Args:
        texto: valor de celda ya convertido a texto.

    Returns:
        El texto tal cual, o con apóstrofo inicial si parecía fórmula.
    """
    despojado = texto.lstrip(" \t\r\n")
    if despojado[:1] in ("=", "+", "-", "@", "|", "%"):
        return "'" + texto
    return texto


def _valor_csv_espanol(valor: Valor, tipo: str = "") -> str:
    """Valor de celda para el CSV español: decimal con coma.

    Los números salen con coma decimal (140.75 → «140,75»), también
    cuando el resultado los guarda como texto «100.25» en una columna
    de tipo número o entero: con separador punto y coma, Excel en
    español los lee como números. Un texto en columna de texto sale
    tal cual, porque no se limpia nada al escribir.

    Args:
        valor: valor de la celda.
        tipo: tipo de la columna en el esquema guardado.

    Returns:
        Texto listo para el CSV con separador punto y coma.
    """
    if isinstance(valor, float) and math.isfinite(valor):
        return repr(valor).replace(".", ",")
    if (
        isinstance(valor, str)
        and tipo in ("entero", "numero")
        and re.fullmatch(r"-?\d+\.\d+", valor.strip())
    ):
        return valor.strip().replace(".", ",")
    return _valor_texto(valor)


def escribir_csv(tabla: "Tabla") -> bytes:
    """Escribe una tabla como CSV español UTF-8 con BOM, listo para Excel.

    Separador punto y coma y coma decimal, como guarda Excel en
    español: así el archivo se abre en columnas sin asistente y los
    importes se leen como números. La lectura de ETLMaster detecta el
    separador, así que el archivo se puede volver a subir tal cual.

    Args:
        tabla: tabla a exportar.

    Returns:
        Bytes del CSV con cabecera y una fila por registro.
    """
    columnas = _nombres_tabla(tabla)
    tipos = {columna.nombre: columna.tipo for columna in tabla.columnas}
    salida = io.StringIO(newline="")
    escritor = csv.writer(salida, delimiter=";", lineterminator="\r\n")
    escritor.writerow([_texto_seguro_hoja(columna) for columna in columnas])
    for fila in tabla.filas:
        escritor.writerow(
            [
                _texto_seguro_hoja(_valor_csv_espanol(fila.get(columna), tipos.get(columna, "")))
                for columna in columnas
            ]
        )
    return salida.getvalue().encode("utf-8-sig")


def escribir_json(tabla: "Tabla") -> bytes:
    """Escribe una tabla como JSON: lista de objetos, valores tal cual.

    Un importe guardado como texto «20.00» sale como texto «20.00»; si el
    valor ya es un número (20.0), sale como número JSON (20.0) y los ceros
    finales no existen que conservar: no se convierte texto a número ni al
    revés.

    Args:
        tabla: tabla a exportar.

    Returns:
        Bytes del JSON en UTF-8, con sangría de 2 espacios.
    """
    columnas = _nombres_tabla(tabla)

    def _valor_json_salida(valor: Valor) -> Valor:
        if isinstance(valor, float) and not math.isfinite(valor):
            return str(valor)
        return valor

    datos = [
        {columna: _valor_json_salida(fila.get(columna)) for columna in columnas}
        for fila in tabla.filas
    ]
    return json.dumps(datos, ensure_ascii=False, indent=2, allow_nan=False).encode("utf-8")


def escribir_xlsx(tabla: "Tabla") -> bytes:
    """Escribe una tabla como XLSX con la cabecera en negrita.

    Args:
        tabla: tabla a exportar.

    Returns:
        Bytes del libro XLSX con una hoja «Datos».
    """
    from openpyxl import Workbook
    from openpyxl.styles import Font

    columnas = _nombres_tabla(tabla)
    if len(tabla.filas) > 5000:
        # Modo solo-escritura: la mitad de tiempo y memoria con tablas
        # grandes, a cambio de perder negrita y anchos de columna.
        from openpyxl.cell import WriteOnlyCell

        libro_grande = Workbook(write_only=True)
        hoja_grande = libro_grande.create_sheet("Datos")
        hoja_grande.append([_texto_xml_valido(columna) for columna in columnas])
        for fila in tabla.filas:
            celdas = []
            for columna in columnas:
                valor = fila.get(columna)
                if isinstance(valor, str):
                    valor = _texto_xml_valido(valor)
                if isinstance(valor, bool):
                    valor = "sí" if valor else "no"
                if isinstance(valor, str) and valor.startswith("="):
                    celda = WriteOnlyCell(hoja_grande, value=valor)
                    celda.data_type = "s"  # texto, no fórmula ejecutable
                    celdas.append(celda)
                else:
                    celdas.append(valor)
            hoja_grande.append(celdas)
        destino_grande = io.BytesIO()
        libro_grande.save(destino_grande)
        return destino_grande.getvalue()
    libro = Workbook()
    hoja = libro.active
    hoja.title = "Datos"
    hoja.append([_texto_xml_valido(columna) for columna in columnas])
    for celda in hoja[1]:
        celda.font = Font(bold=True)
    hoja.freeze_panes = "A2"
    for fila in tabla.filas:
        hoja.append(
            [
                ("sí" if valor else "no")
                if isinstance(valor, bool)
                else _texto_xml_valido(valor)
                if isinstance(valor, str)
                else valor
                for valor in (fila.get(columna) for columna in columnas)
            ]
        )
    # Un texto que empieza por «=» es dato, no fórmula: openpyxl lo marcaría
    # como fórmula ejecutable al abrirlo en Excel.
    for fila_hoja in hoja.iter_rows(min_row=1):
        for celda in fila_hoja:
            if isinstance(celda.value, str) and celda.value.startswith("="):
                celda.data_type = "s"
    for indice, columna in enumerate(columnas, start=1):
        hoja.column_dimensions[hoja.cell(row=1, column=indice).column_letter].width = min(
            max(len(columna) + 2, 12), 40
        )
    destino = io.BytesIO()
    libro.save(destino)
    return destino.getvalue()


def escribir_ods(tabla: "Tabla") -> bytes:
    """Escribe una tabla como ODS (OpenDocument, para LibreOffice Calc).

    Los valores salen fieles: el texto tal cual (un importe guardado como
    texto «20.00» sale como texto «20.00», sin convertirlo a número), los
    números como número, los booleanos como «sí»/«no» y None como celda
    vacía. El XML se genera directamente y se comprime con zipfile:
    construir el documento con odfpy tardaba ~33 s con 100.000 filas.

    Args:
        tabla: tabla a exportar.

    Returns:
        Bytes del libro ODS con una hoja «Datos» y la cabecera en la
        primera fila.
    """
    from xml.sax.saxutils import escape

    columnas = _nombres_tabla(tabla)
    partes = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        "<office:document-content"
        ' xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0"'
        ' xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0"'
        ' xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0"'
        ' office:version="1.2"><office:body><office:spreadsheet>'
        '<table:table table:name="Datos">',
        "<table:table-row>",
    ]
    for columna in columnas:
        partes.append(
            '<table:table-cell office:value-type="string"><text:p>'
            + escape(_texto_xml_valido(columna))
            + "</text:p></table:table-cell>"
        )
    partes.append("</table:table-row>")
    for fila in tabla.filas:
        partes.append("<table:table-row>")
        for columna in columnas:
            valor = fila.get(columna)
            if valor is None:
                partes.append("<table:table-cell/>")
            elif isinstance(valor, bool):
                partes.append(
                    '<table:table-cell office:value-type="string"><text:p>'
                    + ("sí" if valor else "no")
                    + "</text:p></table:table-cell>"
                )
            elif isinstance(valor, int) or (isinstance(valor, float) and math.isfinite(valor)):
                # Número de verdad: Calc puede sumar y ordenar por él. Un
                # float no finito (inf/nan) no es un número ODS válido y
                # sale como texto fiel, sin inventar un valor.
                partes.append(
                    f'<table:table-cell office:value-type="float" office:value="{valor}">'
                    f"<text:p>{valor}</text:p></table:table-cell>"
                )
            else:
                partes.append(
                    '<table:table-cell office:value-type="string"><text:p>'
                    + escape(_texto_xml_valido(_valor_texto(valor)))
                    + "</text:p></table:table-cell>"
                )
        partes.append("</table:table-row>")
    partes.append("</table:table></office:spreadsheet></office:body></office:document-content>")
    contenido = "".join(partes).encode("utf-8")
    manifiesto = (
        b'<?xml version="1.0" encoding="UTF-8"?>'
        b"<manifest:manifest"
        b' xmlns:manifest="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0">'
        b'<manifest:file-entry manifest:full-path="/"'
        b' manifest:media-type="application/vnd.oasis.opendocument.spreadsheet"/>'
        b'<manifest:file-entry manifest:full-path="content.xml"'
        b' manifest:media-type="text/xml"/>'
        b"</manifest:manifest>"
    )
    destino = io.BytesIO()
    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as libro:
        # El mimetype va primero y sin comprimir, como manda el formato.
        libro.writestr(
            zipfile.ZipInfo("mimetype"),
            "application/vnd.oasis.opendocument.spreadsheet",
            compress_type=zipfile.ZIP_STORED,
        )
        libro.writestr("content.xml", contenido)
        libro.writestr("META-INF/manifest.xml", manifiesto)
    return destino.getvalue()


def escribir_xml(tabla: "Tabla") -> bytes:
    """Escribe una tabla como XML UTF-8 con los nombres de columna exactos.

    Cada fila es un elemento ``fila`` y cada celda un elemento ``columna``
    con el nombre exacto en el atributo ``nombre`` (con espacios, acentos o
    lo que lleve, sin convertirlo en nombre de etiqueta). Los valores salen
    como texto fiel: un importe guardado como texto «20.00» sale «20.00»,
    los booleanos como «sí»/«no» y None como celda vacía. Los caracteres
    especiales (&, <, >, comillas) se escapan como manda XML.

    Args:
        tabla: tabla a exportar.

    Returns:
        Bytes del XML en UTF-8, con declaración y sangría de 2 espacios:
        ``<tabla><fila><columna nombre="...">valor</columna>…</fila></tabla>``.
    """
    columnas = _nombres_tabla(tabla)
    raiz = ET.Element("tabla")
    for fila in tabla.filas:
        elemento_fila = ET.SubElement(raiz, "fila")
        for columna in columnas:
            celda = ET.SubElement(elemento_fila, "columna", {"nombre": _texto_xml_valido(columna)})
            # None (y el texto vacío) salen como celda vacía, sin texto.
            celda.text = _texto_xml_valido(_valor_texto(fila.get(columna))) or None
    ET.indent(raiz, space="  ")
    return ET.tostring(raiz, encoding="utf-8", xml_declaration=True)


def escribir_tsv(tabla: "Tabla") -> bytes:
    """Escribe una tabla como TSV UTF-8: tabulador como separador.

    Los valores salen fieles: un importe guardado como texto «20.00» sale
    «20.00», los booleanos como «sí»/«no» y None como campo vacío. Solo se
    entrecomilla el campo que lo necesita (comillas mínimas de ``csv``):
    por ejemplo, un valor que lleva un tabulador dentro va entre comillas
    para no partirse en dos columnas.

    Args:
        tabla: tabla a exportar.

    Returns:
        Bytes del TSV en UTF-8 (sin BOM), con cabecera y una fila por
        registro.
    """
    columnas = _nombres_tabla(tabla)
    salida = io.StringIO(newline="")
    escritor = csv.writer(salida, delimiter="\t", lineterminator="\r\n")
    escritor.writerow([_texto_seguro_hoja(columna) for columna in columnas])
    for fila in tabla.filas:
        escritor.writerow(
            [_texto_seguro_hoja(_valor_texto(fila.get(columna))) for columna in columnas]
        )
    return salida.getvalue().encode("utf-8")


# ---------------------------------------------------------------------------
# Copia congelada en PDF (rediseño fase 9): escritor propio, sin dependencias.
# PDF 1.4 mínimo y correcto: fuentes base Helvetica (WinAnsi), tabla paginada
# con cabecera repetida y pie con número de página. El texto se codifica en
# cp1252, que cubre el español completo; lo que no quepa sale como «?».
# ---------------------------------------------------------------------------


def _numero_visible(valor: Valor, tipo: str = "") -> str:
    """Número en formato de negocio español para enseñar en papel.

    Miles con punto y decimal con coma; una columna «número» se lee
    como importe con dos decimales (320,50), igual que en el panel de
    datos y en los informes. Los enteros no llevan decimales.

    Args:
        valor: valor de la celda.
        tipo: tipo de la columna (entero, numero…).

    Returns:
        Texto listo para enseñar; vacío si no hay valor.
    """
    if valor is None or valor == "":
        return ""
    if isinstance(valor, bool):
        return "sí" if valor else "no"
    if isinstance(valor, int | float) and math.isfinite(float(valor)):
        decimales = 2 if tipo == "numero" else 0
        if isinstance(valor, float) and not float(valor).is_integer():
            texto = repr(float(valor))
            decimales = max(decimales, len(texto.split(".")[1]) if "." in texto else 0)
            decimales = min(decimales, 10)
        formato = f"{{:,.{decimales}f}}".format(float(valor))
        return formato.replace(",", "\0").replace(".", ",").replace("\0", ".")
    return str(valor)


def _texto_pdf(valor: Valor, tipo: str = "") -> str:
    """Texto de una celda para el PDF, con decimales en coma.

    Args:
        valor: valor de la celda.
        tipo: tipo de la columna.

    Returns:
        Texto visible; vacío para None.
    """
    if isinstance(valor, int | float) and not isinstance(valor, bool):
        return _numero_visible(valor, tipo)
    return _valor_texto(valor)


def _escapar_pdf(texto: str) -> bytes:
    """Escapa un texto para una cadena literal PDF en WinAnsi.

    Args:
        texto: texto visible.

    Returns:
        Bytes cp1252 con paréntesis y barra escapados.
    """
    limpio = "".join(
        caracter if caracter in "\t" or ord(caracter) >= 0x20 else "�" for caracter in texto
    )
    return (
        limpio.replace("\\", "\\\\")
        .replace("(", "\\(")
        .replace(")", "\\)")
        .encode("cp1252", errors="replace")
    )


def _partir_linea(texto: str, maximo: int) -> list[str]:
    """Parte un texto largo en líneas de como mucho ``maximo`` caracteres.

    Args:
        texto: texto a partir, por palabras si se puede.
        maximo: caracteres por línea.

    Returns:
        Líneas en orden; al menos una, aunque venga vacía.
    """
    palabras = texto.split()
    if not palabras:
        return [""]
    lineas: list[str] = []
    actual = ""
    for palabra in palabras:
        while len(palabra) > maximo:
            if actual:
                lineas.append(actual)
                actual = ""
            lineas.append(palabra[:maximo])
            palabra = palabra[maximo:]
        candidata = f"{actual} {palabra}".strip()
        if len(candidata) > maximo and actual:
            lineas.append(actual)
            actual = palabra
        else:
            actual = candidata
    if actual:
        lineas.append(actual)
    return lineas


def escribir_pdf(
    tabla: "Tabla",
    titulo: str = "Informe",
    origen: tuple[str, ...] = (),
    total: int | float | None = None,
) -> bytes:
    """Escribe una copia congelada de informe como PDF para entregar.

    Título, origen de las cifras (salida, fecha de los datos y fecha
    de la copia, sin rutas ni credenciales: eso lo compone quien
    llama) y la tabla paginada con la cabecera repetida en cada
    página y el total al final si lo hay. Decimales con coma, como
    en pantalla. Sin dependencias: PDF 1.4 con fuentes base.

    Args:
        tabla: tabla del informe ya calculada.
        titulo: nombre del informe.
        origen: líneas de origen de las cifras, en lenguaje llano.
        total: total general si la medida lo tiene; None si no.

    Returns:
        Bytes del PDF (empieza por ``%PDF-``).

    Raises:
        TypeError: si el título no es texto.
        ValueError: si el título viene vacío.
    """
    if not isinstance(titulo, str):
        raise TypeError(
            f"El título del PDF debe ser texto; se ha recibido {type(titulo).__name__}."
        )
    if not titulo.strip():
        raise ValueError("Pon un título a la copia en PDF.")
    columnas = list(tabla.columnas)
    nombres = [columna.nombre for columna in columnas]
    tipos = {columna.nombre: columna.tipo for columna in columnas}
    filas_texto = [
        [_texto_pdf(fila.get(nombre), tipos[nombre]) for nombre in nombres] for fila in tabla.filas
    ]

    # Geometría A4 vertical y anchos de columna según el contenido.
    ancho_pagina, alto_pagina, margen = 595.28, 841.89, 42.0
    ancho_util = ancho_pagina - 2 * margen
    if nombres:
        pesos = []
        for indice, nombre in enumerate(nombres):
            mayor = max([len(nombre)] + [len(fila[indice]) for fila in filas_texto])
            pesos.append(min(max(mayor, 6), 42))
        suma_pesos = sum(pesos)
        anchos = [ancho_util * peso / suma_pesos for peso in pesos]
    else:
        anchos = []

    def recortar(texto: str, ancho: float, tamano: float) -> str:
        """Recorta a lo que cabe en la columna, con «…» si se corta."""
        maximo = max(3, int(ancho / (tamano * 0.52)))
        return texto if len(texto) <= maximo else texto[: maximo - 1] + "…"

    # Páginas como listas de operaciones de dibujo (texto y líneas).
    paginas: list[bytes] = []
    operaciones: list[bytes] = []
    y = alto_pagina - margen

    def texto_en(x: float, yy: float, texto: str, fuente: str, tamano: float) -> None:
        operaciones.append(
            b"BT /"
            + fuente.encode()
            + b" "
            + f"{tamano:.1f}".encode()
            + b" Tf "
            + f"{x:.1f} {yy:.1f}".encode()
            + b" Td ("
            + _escapar_pdf(texto)
            + b") Tj ET"
        )

    def linea(x1: float, x2: float, yy: float, grosor: float = 0.6) -> None:
        operaciones.append(f"{grosor:.1f} w {x1:.1f} {yy:.1f} m {x2:.1f} {yy:.1f} l S".encode())

    def nueva_pagina() -> None:
        nonlocal operaciones, y
        paginas.append(b"\n".join(operaciones))
        operaciones = []
        y = alto_pagina - margen

    def cabecera_tabla() -> None:
        nonlocal y
        x = margen
        for indice, nombre in enumerate(nombres):
            texto_en(x + 3, y, recortar(nombre, anchos[indice] - 6, 9), "F2", 9)
            x += anchos[indice]
        y -= 5
        linea(margen, margen + ancho_util, y, 1.0)
        y -= 14

    for linea_titulo in _partir_linea(titulo.strip(), 58):
        texto_en(margen, y, linea_titulo, "F2", 16)
        y -= 21
    y -= 2
    for texto_origen in origen:
        for parte in _partir_linea(str(texto_origen), 104):
            texto_en(margen, y, parte, "F1", 9)
            y -= 12.5
    y -= 8
    if nombres:
        cabecera_tabla()
        for fila in filas_texto:
            if y < margen + 28:
                nueva_pagina()
                cabecera_tabla()
            x = margen
            for indice, valor in enumerate(fila):
                texto_en(x + 3, y, recortar(valor, anchos[indice] - 6, 9), "F1", 9)
                x += anchos[indice]
            y -= 5
            linea(margen, margen + ancho_util, y, 0.3)
            y -= 13
        if total is not None:
            if y < margen + 28:
                nueva_pagina()
                cabecera_tabla()
            tipo_total = tipos[nombres[-1]] if nombres else "numero"
            texto_en(margen + 3, y, "Total", "F2", 9)
            x_total = margen + sum(anchos[:-1]) + 3 if len(anchos) > 1 else margen + 60
            texto_en(x_total, y, _numero_visible(total, tipo_total), "F2", 9)
            y -= 5
            linea(margen, margen + ancho_util, y, 1.0)
            y -= 14
    else:
        texto_en(margen, y, "Este informe no tiene filas que enseñar.", "F1", 10)
        y -= 16
    paginas.append(b"\n".join(operaciones))

    # Objetos: catálogo, páginas, dos fuentes y, por página, página+contenido.
    objetos: list[bytes] = []
    total_paginas = len(paginas)
    ids_pagina = [5 + 2 * indice for indice in range(total_paginas)]
    objetos.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    hijos = " ".join(f"{id_pagina} 0 R" for id_pagina in ids_pagina)
    objetos.append(f"<< /Type /Pages /Kids [{hijos}] /Count {total_paginas} >>".encode())
    objetos.append(
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"
    )
    objetos.append(
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>"
    )
    for indice, contenido in enumerate(paginas):
        pie = (
            b"BT /F1 8 Tf "
            + f"{margen:.1f} {margen - 18:.1f}".encode()
            + b" Td ("
            + _escapar_pdf(f"Página {indice + 1} de {total_paginas}")
            + b") Tj ET"
        )
        flujo = contenido + b"\n" + pie
        objetos.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {ancho_pagina:.2f} {alto_pagina:.2f}] "
            f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> "
            f"/Contents {ids_pagina[indice] + 1} 0 R >>".encode()
        )
        objetos.append(
            b"<< /Length " + str(len(flujo)).encode() + b" >>\nstream\n" + flujo + b"\nendstream"
        )

    salida = bytearray(b"%PDF-1.4\n")
    desplazamientos: list[int] = []
    for numero, objeto in enumerate(objetos, start=1):
        desplazamientos.append(len(salida))
        salida += f"{numero} 0 obj\n".encode() + objeto + b"\nendobj\n"
    inicio_xref = len(salida)
    salida += f"xref\n0 {len(objetos) + 1}\n".encode()
    salida += b"0000000000 65535 f \n"
    for desplazamiento in desplazamientos:
        salida += f"{desplazamiento:010d} 00000 n \n".encode()
    salida += (
        f"trailer\n<< /Size {len(objetos) + 1} /Root 1 0 R >>\nstartxref\n{inicio_xref}\n%%EOF\n"
    ).encode()
    return bytes(salida)
