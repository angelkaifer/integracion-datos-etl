"""Datos CSV/Excel del detalle visible (F5 Grupo 5, D3 A).

Escritor puro: viste la foto de exportación G1 y las filas del
detalle completo ya leídas por el mismo camino que bajar al
detalle en pantalla (F3), sin recalcular ninguna cifra ni
redeclarar recorte o frescura por otro camino. Salen todas las
filas del recorte hasta el límite honesto declarado de 100.000:
al superarlo, el archivo declara cuántas salen, cuántas tiene el
recorte, cuántas quedan fuera y la suma del recorte entero frente
a la de lo exportado. Nunca se finge totalidad.

La declaración (recorte, procedencia/frescura, fecha, personales,
total/límite/suma) viaja dentro del propio archivo: en Excel, hoja
«Procedencia» junto a «Datos»; en CSV, líneas crudas que empiezan
por ``#`` antes de la cabecera (también con ``;`` o comillas dentro:
corrección QA 0.11.152 P6). Antes de los escritores vivos de
salidas (CSV español con BOM y coma decimal; XLSX con celdas
tipadas, que ya neutralizan la inyección de fórmula), cada valor
se normaliza contra el tipo de su columna como en pantalla: lo que
no encaja sale vacío y la duración escrita sale en minutos, celda
real operable en Excel (corrección QA 0.11.152 P7/P13). Una
ruta del equipo en una celda sale omitida como en la foto
(corrección P-A, QA entera 0.11.158).
"""
from typing import Any

from etlmaster.dashboard_exportacion import (
    sin_enlaces_ni_rutas,
    sin_rutas,
)
from etlmaster.dashboard_exportacion_pdf import _numero
from etlmaster.formatos import escribir_csv, escribir_xlsx
from etlmaster.tipos import TIPOS, Columna, Tabla, convertir, encaja

# Límite D3 A declarado en ventana y archivo: todas las filas del
# recorte hasta aquí; más allá se declara el corte, nunca se
# corta en silencio.
LIMITE_FILAS_DATOS = 100_000


def _miles(cantidad: Any) -> str:
    """Entero con separador de miles español: 100.000."""
    try:
        return f"{int(cantidad):,}".replace(",", ".")
    except (TypeError, ValueError):
        return str(cantidad if cantidad is not None else "")


def _suma_texto(detalle: dict, clave: str) -> str | None:
    valor = detalle.get(clave)
    if isinstance(valor, bool) or not isinstance(valor, int | float):
        return None
    texto = _numero(
        valor, 0 if float(valor).is_integer() else 2)
    if detalle.get("formato") == "moneda":
        texto += " €"
    elif detalle.get("formato") == "porcentaje":
        texto += " %"
    return texto


def lineas_declaracion_datos(
    foto: dict, titulo: str, detalle: dict
) -> list[str]:
    """Declaración entera del archivo, en llano y sin enlaces.

    La misma para CSV (líneas ``#``) y Excel (hoja
    «Procedencia»): una sola declaración, dos vestidos, como la
    foto G1 manda. Todo texto pasa por ``sin_enlaces_ni_rutas``:
    la declaración no lleva URLs ni rutas del equipo.
    """
    proyecto = (foto.get("proyecto") or {}).get("nombre") or ""
    panel = (foto.get("panel") or {}).get("nombre") or ""
    contexto = foto.get("contexto") or {}
    lineas = [f"Datos del detalle visible · {titulo}"]
    meta = " · ".join(parte for parte in (
        f"Proyecto «{proyecto}»" if proyecto else "",
        f"Panel «{panel}»" if panel else "",
        f"Exportado el {foto.get('exportada_texto')} "
        f"({foto.get('zona') or 'Europe/Madrid'})",
    ) if parte)
    if meta:
        lineas.append(meta)
    lineas.append(
        "Archivo local congelado: las filas son las del recorte "
        "puesto al exportar; no cambia aunque los datos cambien "
        "después y nadie se conecta a tu programa.")
    recorte = contexto.get("recorte_declarado") or []
    if recorte:
        lineas.append("Recorte puesto:")
        lineas.extend(f"- {linea}" for linea in recorte)
    alcance = foto.get("alcance") or {}
    if alcance.get("tipo_panel") == "mixto":
        lineas.append(
            "Panel mixto: estas filas son el detalle de la salida "
            "con el recorte declarado; las piezas manuales o de "
            "banco no van en los datos.")
    elif alcance.get("tipo_panel") not in (None, "arranque") \
            and alcance.get("declaracion"):
        lineas.append(str(alcance["declaracion"]))
    # Total, límite y suma: la verdad del detalle completo.
    total = detalle.get("total_filas")
    exportadas = detalle.get("exportadas")
    if exportadas is None:
        exportadas = len(detalle.get("filas") or [])
    limite = detalle.get("limite") or LIMITE_FILAS_DATOS
    if total is not None and exportadas < total:
        lineas.append(
            f"Filas: salen {_miles(exportadas)} de {_miles(total)} "
            f"filas del recorte, acotadas al límite declarado de "
            f"{_miles(limite)} filas; quedan fuera "
            f"{_miles(total - exportadas)} filas por ese límite. "
            "No es el recorte entero: no se finge totalidad. El "
            "porqué del límite está en «Qué promete ETLMaster», "
            "en Ajustes y ayuda.")
    elif total is not None:
        lineas.append(
            f"Filas: salen {_miles(exportadas)} de {_miles(total)} "
            "filas del recorte (todas las del recorte, dentro del "
            f"límite declarado de {_miles(limite)} filas).")
    if detalle.get("completo") is False:
        guardadas = detalle.get("filas_guardadas")
        total_salida = detalle.get("total_salida")
        lineas.append(
            "De la salida solo se guarda una muestra"
            + (f" de {_miles(guardadas)} filas" if guardadas is not None
               else "")
            + (f" de {_miles(total_salida)} filas reales"
               if total_salida is not None else "")
            + ": estas filas son todas las filtradas guardadas y "
            "el total real del recorte no se finge.")
    elif detalle.get("total_salida") is not None:
        fuera = detalle.get("filas_fuera_del_recorte")
        lineas.append(
            f"La salida entera tiene "
            f"{_miles(detalle['total_salida'])} filas"
            + (f"; el recorte puesto deja fuera {_miles(fuera)}."
               if fuera else "."))
    medida = detalle.get("medida_llana") or detalle.get("medida") \
        or "la medida"
    suma_total = _suma_texto(detalle, "suma_medida")
    if suma_total is not None and detalle.get("completo") is False:
        # Muestra (G3 p.6): la suma es de la muestra filtrada,
        # nunca se presenta como suma del recorte entero.
        lineas.append(
            f"Suma de {medida} sobre la muestra filtrada guardada: "
            f"{suma_total}. No es la suma del recorte entero.")
    elif suma_total is not None:
        lineas.append(
            f"Suma de {medida} sobre todas las filas filtradas "
            f"del recorte: {suma_total}.")
    suma_exportada = _suma_texto(detalle, "suma_exportada")
    if suma_exportada is not None and total is not None \
            and exportadas < total:
        lineas.append(
            f"Suma de {medida} sobre las {_miles(exportadas)} "
            f"filas exportadas: {suma_exportada} (la de arriba es "
            + ("la de la muestra filtrada guardada)."
               if detalle.get("completo") is False
               else "la del recorte entero)."))
    comparacion = foto.get("comparacion_foto")
    if comparacion:
        lineas.append(
            "Comparación puesta contra la foto histórica de "
            f"{comparacion.get('foto_tomada_texto')} "
            f"({comparacion.get('foto_periodo')}): estas filas "
            "son las de hoy con el recorte de hoy; la foto "
            "histórica no trae filas que exportar.")
        if comparacion.get("declaracion"):
            lineas.append(str(comparacion["declaracion"]))
    if foto.get("avisos_datos"):
        lineas.append("Antes de usar estos datos, ten en cuenta:")
        lineas.extend(f"- {aviso}" for aviso in foto["avisos_datos"])
        lineas.append(
            "Se exportó confirmando estos avisos; el archivo los "
            "lleva escritos.")
    personales = foto.get("personales") or {}
    if personales.get("incluidas"):
        lineas.append(
            "Datos personales incluidos porque se pidió "
            "expresamente: "
            + ", ".join(personales["incluidas"])
            + ". Quien reciba este archivo los verá.")
    elif personales.get("declaracion"):
        # La declaración de la foto dice «en la foto»; en el
        # archivo de datos se dice como lo lee quien lo recibe.
        lineas.append(str(personales["declaracion"]).replace(
            "no viajan en la foto", "no viajan en este archivo"))
    if personales.get("criterio"):
        lineas.append(str(personales["criterio"]))
    # Procedencia y frescura enteras por salida y fuente (F4).
    salidas = foto.get("salidas") or []
    if salidas:
        lineas.append("Procedencia y frescura:")
    for salida in salidas:
        lineas.append(f"Salida «{salida.get('salida')}»")
        if salida.get("periodo"):
            lineas.append(
                f"- Periodo de los datos: {salida['periodo']}.")
        if salida.get("frescura"):
            lineas.append(f"- Frescura: {salida['frescura']}")
        if salida.get("ejecutado_texto"):
            lineas.append(
                f"- Ejecutado el {salida['ejecutado_texto']}.")
        elif salida.get("estado_codigo") == "sin_ejecutar":
            lineas.append(
                "- Sin ejecutar: no hay cifras de hoy de esta "
                "salida.")
        for fuente in salida.get("fuentes") or []:
            texto = f"- Fuente «{fuente.get('nombre')}»"
            if fuente.get("de_donde"):
                texto += f" ({fuente['de_donde']})"
            if fuente.get("sin_cargar"):
                texto += ": aún sin cargar."
            elif fuente.get("llegada_texto"):
                texto += f": llegó el {fuente['llegada_texto']}."
            if fuente.get("tarde"):
                texto += " Llega tarde."
            if fuente.get("num_filas") is not None:
                texto += f" {_miles(fuente['num_filas'])} filas."
            lineas.append(texto)
        for aviso in salida.get("avisos") or []:
            lineas.append(f"- Aviso: {aviso}")
        if salida.get("procedencia"):
            lineas.append(f"- {salida['procedencia']}")
    lineas.append(
        "Columnas tipadas como en el detalle de pantalla: un "
        "valor que no encaja con el tipo de su columna sale "
        "vacío, como en pantalla, nunca cambiado en silencio. "
        "Un texto que parece fórmula sale como texto inerte. "
        "Una ruta del equipo escrita en una celda sale omitida "
        "como «[ruta del equipo omitida]», igual que en la "
        "foto, el PDF, el PNG y el HTML: el archivo no lleva "
        "dónde vive el dato en tu equipo.")
    if foto.get("declaracion_archivo_local"):
        lineas.append(str(foto["declaracion_archivo_local"]))
    limpias = []
    for linea in lineas:
        texto = str(sin_enlaces_ni_rutas(linea))
        # Una línea de declaración es una línea: saltos y controles
        # de un título o texto libre no rompen el archivo ni lo
        # hacen ilegible para Excel/CSV.
        texto = "".join(
            " " if caracter in "\r\n\t" else caracter
            for caracter in texto
            if caracter in "\r\n\t" or ord(caracter) >= 0x20)
        limpias.append(texto)
    return limpias


def _valor_detalle(valor: Any, tipo: str) -> Any:
    """Valor listo para el archivo según el tipo de su columna.

    Como en el detalle de pantalla y como promete la declaración
    (corrección QA 0.11.152 P7/P13): un valor que no encaja con el
    tipo sale vacío, nunca tal cual ni cambiado en silencio; la
    duración escrita («1 h 30 min», «7:30») y el entero/número/
    porcentaje escrito como texto salen como número (minutos en la
    duración), para que Excel los escriba celda operable —duración
    real ``[h]:mm``— y el CSV la duración como «1h 30min». Fecha,
    hora, sí/no, correo y dirección que encajan salen como hasta
    ahora; el texto, tal cual.
    """
    if valor is None or tipo == "texto":
        return valor
    if isinstance(valor, str) and not valor.strip():
        return None
    if not encaja(valor, tipo):
        return None
    if tipo in ("entero", "numero", "porcentaje", "duracion") \
            and isinstance(valor, str):
        try:
            return convertir(valor, tipo)
        except ValueError:
            return None
    if tipo == "entero" and isinstance(valor, float) \
            and valor.is_integer():
        return int(valor)
    return valor


def _tabla_detalle(detalle: dict) -> Tabla:
    """Tabla tipada del detalle: columnas en su orden, valores al tipo.

    Corrección P-A (QA entera 0.11.158): las filas del detalle
    completo no pasan por la foto, así que una ruta del equipo
    en texto libre salía entera en CSV/Excel aunque foto, PDF,
    PNG y HTML la omitían. Aquí cada valor de texto —y el
    nombre de columna— pasa por ``sin_rutas``, el mismo camino
    del contenido de la foto: la ruta sale omitida y la URL de
    la celda sigue como dato inerte. También con personales
    incluidos: incluir personas no incluye dónde vive el dato.
    Si dos nombres quedan iguales tras omitir, se numeran para
    no perder ninguna columna ni romper la exportación.
    """
    columnas = []
    originales = []
    usados: set[str] = set()
    for columna in detalle.get("columnas") or []:
        nombre = str(columna.get("nombre") or "")
        tipo = str(columna.get("tipo") or "texto")
        if tipo not in TIPOS:
            # Tipo no cerrado del perfil: sale como texto, que es
            # lo fiel; nunca explota ni se inventa conversión.
            tipo = "texto"
        nombre_salida = str(sin_rutas(nombre))
        if nombre_salida in usados:
            numero = 2
            while f"{nombre_salida} ({numero})" in usados:
                numero += 1
            nombre_salida = f"{nombre_salida} ({numero})"
        usados.add(nombre_salida)
        originales.append(nombre)
        columnas.append(Columna(nombre_salida, tipo))
    # Corrección 2 F8 G1: con 100.000 filas los valores se
    # repiten; valor tipado y sin_rutas se memoizan por valor
    # distinto y tipo dentro de esta llamada. Misma tabla.
    cache: dict[tuple, Any] = {}
    filas = []
    for fila in detalle.get("filas") or []:
        salida = {}
        for columna, original in zip(
                columnas, originales, strict=True):
            crudo = fila.get(original)
            clave_cache = None
            if isinstance(crudo, str | int | float | bool) \
                    or crudo is None:
                clave_cache = (
                    columna.tipo, type(crudo).__name__, crudo)
                if clave_cache in cache:
                    salida[columna.nombre] = cache[clave_cache]
                    continue
            valor = _valor_detalle(crudo, columna.tipo)
            if isinstance(valor, str):
                valor = str(sin_rutas(valor))
            if clave_cache is not None:
                cache[clave_cache] = valor
            salida[columna.nombre] = valor
        filas.append(salida)
    return Tabla(columnas, filas)


def escribir_csv_panel(foto: dict, titulo: str, detalle: dict) -> bytes:
    """CSV español del detalle completo, con declaración ``#``.

    Las líneas de declaración van crudas, empezando por ``#``,
    antes de la cabecera (corrección QA 0.11.152 P6: con ``;`` o
    comillas dentro, el escritor CSV las entrecomillaba y ya no
    empezaban por ``#``, que es lo que la ventana promete y lo que
    una herramienta que descarta comentarios reconoce). Tras ellas,
    la cabecera y las filas del escritor vivo de salidas: punto y
    coma, coma decimal, UTF-8 con BOM y fórmula inerte.
    """
    tabla = _tabla_detalle(detalle)
    cuerpo = escribir_csv(tabla).decode("utf-8-sig")
    declaracion = "".join(
        f"# {linea}\r\n"
        for linea in lineas_declaracion_datos(foto, titulo, detalle))
    return (declaracion + cuerpo).encode("utf-8-sig")


def escribir_xlsx_panel(foto: dict, titulo: str, detalle: dict) -> bytes:
    """Excel del detalle completo: «Datos» + «Procedencia».

    La hoja «Datos» va primera con la cabecera en la fila 1,
    lista para trabajar (celdas tipadas del escritor vivo); la
    declaración entera va en la hoja «Procedencia».
    """
    tabla = _tabla_detalle(detalle)
    return escribir_xlsx(
        tabla,
        lineas_procedencia=lineas_declaracion_datos(
            foto, titulo, detalle))
