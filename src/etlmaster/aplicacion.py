"""Casos de uso de ETLMaster: orquesta dominio, formatos y repositorio.

Reglas que este servicio hace cumplir:

- Llegada en bruto: subir una fuente guarda el archivo tal cual, todas las
  filas como vienen; la detección de tipos solo avisa, no limpia nada.
- Nada duplicado: una fuente con el mismo nombre o el mismo contenido
  (huella SHA-256) en el proyecto se rechaza con un texto llano.
- Historial conservado: recargar una fuente añade una carga nueva; por
  defecto se conservan todas y solo se purgan las antiguas si la retención
  configurable (``ETLMASTER_RETENCION_CARGAS``) pide un máximo por fuente.
- Muestra para preparar, resultado completo solo al ejecutar: construir
  el flujo trabaja con una muestra etiquetada de tamaño configurable
  (100 a 10.000 filas de cada fuente); el resultado completo existe
  solo tras ejecutar y queda guardado por paso. Panel, descarga,
  exportación a base de datos e informes leen ese resultado guardado,
  nunca re-ejecutan en silencio.
- Ejecución completa o parcial («hasta» un paso y sus ancestros, o
  «desde» un paso y sus descendientes reutilizando lo guardado al día
  de fuera del alcance): el alcance queda registrado y las ramas fuera
  de él conservan su estado, nunca quedan al día por arrastre.
- Vigencia por huella encadenada: cualquier cambio que afecte a un paso
  lo marca «cambios sin ejecutar»; mover o renombrar no invalida, y
  deshacer hasta el estado ejecutado devuelve el verde.
- El informe se calcula sobre el resultado guardado de su salida y
  exportar congela una copia con fecha y destino.
- La salida lleva solo filas buenas: las que traen algún valor que no
  encaja en el tipo de su columna no pasan, sin opción de incluirlas;
  se descargan aparte con su motivo o se corrigen en Trabajo. Ningún
  cálculo obvia valores presentando un total que no es el total.

Los errores de negocio son ``ValueError`` con texto llano; el transporte
los traduce a códigos HTTP (404 si el texto dice «no existe»).
"""

import base64
import binascii
import contextlib
import hashlib
import json
import math
import re
import threading
import time
import unicodedata
import uuid
from collections.abc import Callable
from copy import deepcopy
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from functools import wraps
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from etlmaster import banco as banco_mod
from etlmaster import bases_datos, fuentes_web
from etlmaster.asistencia import correcciones_error, deducir_desde_ejemplos, sugerir_siguiente
from etlmaster.banco_fase2 import codigo_r_fase2
from etlmaster.catalogo_fase2 import (
    PAQUETES_R_CERRADO,
    PLANTILLAS_GENERALES,
    PREGUNTAS_GUIADAS,
    PROBLEMAS_FASE2,
    buscar_catalogo,
    estado_cuarentena,
    filtros_catalogo,
    huella_codigo,
    metadatos_plantilla,
    plan_medicion_sesion_r,
)
from etlmaster.dashboard_arranque import (
    calcular_pieza_arranque,
    componer_arranque,
    detalle_registros,
    etiqueta_periodo_llana,
    filtros_para_pieza,
    interaccion_de_definicion,
    perfilar_salida,
    periodo_cerrado_para_foto,
    refrescar_filtro_periodo,
)
from etlmaster.dashboard_exportacion import (
    TEXTO_PERSONAL_OCULTO,
    columnas_personales,
    foto_sin_enlaces_ni_rutas,
    ocultar_valores_personales,
    sin_enlaces_ni_rutas,
    tapar_valores_personales_en_texto,
)
from etlmaster.dashboard_exportacion_datos import (
    LIMITE_FILAS_DATOS,
    escribir_csv_panel,
    escribir_xlsx_panel,
)
from etlmaster.dashboard_exportacion_html import escribir_html_panel
from etlmaster.dashboard_exportacion_pdf import escribir_pdf_panel
from etlmaster.dashboard_exportacion_png import escribir_png_panel
from etlmaster.dashboard_paneles import (
    MAX_PANELES_PROYECTO,
    MAX_VERSIONES_PANEL,
    PLANTILLAS_PANEL,
    definicion_desde_plantilla,
    definicion_para_otro_proyecto,
    definicion_por_defecto,
    duplicar_pieza,
    validar_definicion,
)
from etlmaster.dominio import (
    TIPOS_ARCHIVO,
    TIPOS_INFORME,
    CableBanco,
    Carga,
    ComponenteBanco,
    Conexion,
    CopiaInforme,
    Ejecucion,
    EjecucionProgramada,
    Fuente,
    Informe,
    Nodo,
    PiezaBanco,
    Programacion,
    Proyecto,
    ResultadoPaso,
    ResultadoPiezaBanco,
    Salida,
    Tabla,
)
from etlmaster.ejecucion import (
    FILAS_MUESTRA_ALMACEN,
    FILAS_MUESTRA_PREPARAR,
    MAX_BYTES_PASO_COMPLETO,
    MAX_BYTES_PROYECTO,
    MAX_FILAS_PASO_COMPLETO,
    componentes_y_huellas,
    etiqueta_muestra_preparar,
    motivo_cambio,
    numero_es,
    tamano_serializado,
    validar_tamano_muestra_preparar,
)
from etlmaster.estadistica import resumen_columna
from etlmaster.flujo import (
    ResultadoNodo,
    ancestros,
    descendientes,
    ejecutar_flujo,
    validar_flujo,
)
from etlmaster.formatos import (
    ClaveJsonDuplicadaError,
    cargar_json_sin_duplicadas,
    escribir_avro,
    escribir_csv,
    escribir_feather,
    escribir_html,
    escribir_json,
    escribir_jsonl,
    escribir_ods,
    escribir_orc,
    escribir_parquet,
    escribir_pdf,
    escribir_sqlite,
    escribir_tsv,
    escribir_xlsx,
    escribir_xml,
    escribir_yaml,
    leer_archivo_con_avisos,
)
from etlmaster.informes import (
    MEDIDAS_INFORME,
    MEDIDAS_NUMERICAS,
    NOMBRES_MEDIDA,
    calcular_informe,
)
from etlmaster.nodos import FilaError, accion_por_id, existe_accion
from etlmaster.panel_datos import (
    DatosPanel,
    consultar_panel,
    preparar_fuente,
    preparar_resultado,
)
from etlmaster.persistencia import MENSAJE_SIN_ESPACIO, ErrorEspacioDisco, es_error_espacio
from etlmaster.plantillas import (
    catalogo_contextualizadas,
    catalogo_plantillas,
    categorias_plantilla,
    plantilla_por_id,
)
from etlmaster.programacion import (
    Horario,
    etiqueta_hora_sistema,
    nombre_zona,
    proxima_ejecucion,
    texto_instante,
    zona_sistema,
)
from etlmaster.tipos import (
    Columna,
    ValorQueNoEncajaError,
    aviso_tipos,
    convertir,
    detectar_tipos,
    formatear_duracion,
    nombre_visible_tipo,
)

_MIMES = {
    "csv": "text/csv; charset=utf-8",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "ods": "application/vnd.oasis.opendocument.spreadsheet",
    "json": "application/json",
    "xml": "application/xml; charset=utf-8",
    "tsv": "text/tab-separated-values; charset=utf-8",
    "jsonl": "application/x-ndjson; charset=utf-8",
    "yaml": "application/yaml; charset=utf-8",
    "html": "text/html; charset=utf-8",
    "sqlite": "application/vnd.sqlite3",
    "avro": "application/vnd.apache.avro",
    "parquet": "application/vnd.apache.parquet",
    "feather": "application/vnd.apache.arrow.file",
    "orc": "application/vnd.apache.orc",
    "pdf": "application/pdf",
}

_ESCRITORES = {
    "csv": escribir_csv,
    "xlsx": escribir_xlsx,
    "ods": escribir_ods,
    "json": escribir_json,
    "xml": escribir_xml,
    "tsv": escribir_tsv,
    "jsonl": escribir_jsonl,
    "yaml": escribir_yaml,
    "html": escribir_html,
    "sqlite": escribir_sqlite,
    "avro": escribir_avro,
    "parquet": escribir_parquet,
    "feather": escribir_feather,
    "orc": escribir_orc,
}

# Lista llana de formatos de descarga para los mensajes de error.
_FORMATOS_SALIDA = (
    "CSV, XLSX, ODS, JSON, XML, TSV, JSONL, YAML, HTML, SQLite, Avro, Parquet, Feather u ORC"
)
# Formatos de salida de datos que el código sabe escribir de verdad
# (la matriz de docs/formatos-y-bases-de-datos.md se contrasta con
# esto en tests; el PDF es solo copia congelada de informe).
FORMATOS_SALIDA = tuple(_ESCRITORES)

NOMBRES_TIPO_INFORME = {
    "informe": "Informe",
    "estadistica": "Resumen estadístico",
    "r": "Mediana por grupo y atípicos (con R)",
    "pieza": "Resultado del banco",
}
NOMBRES_MEDIDA_EXTRA = {
    "resumen": "Resumen estadístico",
    "analisis_r": "Mediana por grupo y valores atípicos",
    "pieza": "Pieza de análisis",
}


def _firma_flujo(nodos: list, conexiones: list) -> str:
    """Firma de lo que afecta al resultado: tipos, acciones, parámetros y conexiones.

    Las posiciones y los nombres no entran: mover o renombrar un nodo no
    cambia ninguna fila, así que no hace falta re-ejecutar el flujo.

    Args:
        nodos: nodos del lienzo.
        conexiones: conexiones del lienzo.

    Returns:
        Huella hexadecimal de la parte ejecutable del flujo.
    """
    parte_nodos = sorted(
        (
            nodo.id,
            nodo.tipo,
            nodo.accion or "",
            nodo.fuente_id or "",
            nodo.padre_id or "",
            json.dumps(dict(nodo.parametros), sort_keys=True, ensure_ascii=False, default=str),
        )
        for nodo in nodos
    )
    parte_conexiones = sorted(
        (conexion.origen_id, conexion.destino_id, conexion.salida, conexion.puerto)
        for conexion in conexiones
    )
    texto = json.dumps([parte_nodos, parte_conexiones], ensure_ascii=False)
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def _coordenada(valor: Any) -> float:
    """Valida una coordenada del lienzo: número finito o cero si falta.

    Args:
        valor: coordenada tal cual llegó del transporte.

    Returns:
        La coordenada como float; 0.0 si no venía.

    Raises:
        ValueError: si no es un número o no es finito (NaN/infinito).
    """
    if valor is None:
        return 0.0
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        raise ValueError("La posición de un nodo en el lienzo debe ser un número.")
    numero = float(valor)
    if not math.isfinite(numero):
        raise ValueError("La posición de un nodo en el lienzo debe ser un número finito.")
    return numero


def _nuevo_id() -> str:
    """Genera un id nuevo en hexadecimal.

    Returns:
        Id único de 32 caracteres hexadecimales.
    """
    return uuid.uuid4().hex


def _columnas_a_dicts(columnas: Any) -> list[dict]:
    """Convierte columnas del dominio a dicts para el transporte.

    Args:
        columnas: iterable de Columna.

    Returns:
        Lista de {"nombre", "tipo"} en orden.
    """
    return [{"nombre": columna.nombre, "tipo": columna.tipo} for columna in columnas]


def _nombre_descarga(nombre: str, formato: str) -> str:
    """Construye un nombre de archivo de descarga seguro.

    Args:
        nombre: nombre visible de la salida o del informe.
        formato: extensión sin punto (csv, jsonl, parquet…).

    Returns:
        Nombre con la extensión puesta y sin caracteres de ruta.
    """
    limpio = re.sub(r'[\\/:*?"<>|]+', "-", nombre).strip(" .-")
    if not any(caracter.isalnum() for caracter in limpio):
        limpio = "descarga"
    if limpio.lower().endswith(f".{formato}"):
        return limpio
    return f"{limpio}.{formato}"


def _nombre_ascii_seguro(nombre: str) -> str:
    """Nombre de archivo ASCII seguro, legible en descargas.

    Corrección P-B (QA entera 0.11.158): con acentos, «·» o el
    marcador «•••» la descarga de la ventana caía en Chromium a
    «download» sin extensión. Se transliteran los acentos
    (á→a, ñ→n), «·» pasa a guion, el marcador de personal
    oculto queda «(dato personal oculto)» y todo símbolo fuera
    de letras, cifras, espacios y ``._-()`` sale como espacio.
    Solo lo usa el nombre compartido F5, por el mismo camino
    para previsto, real y registro: lo que la ventana anuncia
    es exactamente el archivo que baja, con su extensión.
    """
    texto = nombre.replace("·", " - ").replace("•", "")
    texto = unicodedata.normalize("NFKD", texto)
    texto = "".join(
        caracter for caracter in texto
        if not unicodedata.combining(caracter))
    texto = re.sub(r"[^A-Za-z0-9 ._\-()]+", " ", texto)
    texto = re.sub(r"(?:\s+-\s+)+", " - ", texto)
    texto = re.sub(r"\s+", " ", texto).strip(" .-")
    if not any(caracter.isalnum() for caracter in texto):
        return "Panel"
    return texto


def _nombre_copia_congelada(nombre: str, formato: str, ahora: datetime) -> str:
    """Nombre de descarga de una copia congelada, con su fecha.

    Sin fecha, la copia de cada mes se llamaba igual y al descargarla
    sobrescribía la del mes anterior en la carpeta de descargas,
    justo la copia que había que conservar. Fecha de negocio
    Europe/Madrid, como el resto de fechas de cierre.
    """
    fecha = ahora.astimezone(ZoneInfo("Europe/Madrid")).strftime("%Y-%m-%d")
    return _nombre_descarga(f"{nombre} {fecha}", formato)


def _tipo_archivo(nombre: str) -> str:
    """Extensión de un archivo subido; compuesta si es texto en .gz.

    «ventas.csv.gz» guarda «csv.gz» para que la fuente diga qué formato
    lleva dentro; el resto, su extensión sin punto en minúsculas.
    """
    bajo = nombre.lower()
    if bajo.endswith(".gz"):
        interior = Path(bajo[:-3]).suffix.lstrip(".")
        return f"{interior}.gz" if interior else "gz"
    return Path(bajo).suffix.lstrip(".")


_ETIQUETAS_EJECUCION = {
    "completada": "✓ Ejecutado",
    "completada_con_errores": "⚠ Ejecutado con errores",
    "detenida": "■ Ejecución detenida",
    "error": "✕ La ejecución falló",
    "ejecutando": "◐ Ejecutando…",
}


def _etiqueta_ejecucion(estado: str) -> str:
    """Etiqueta visible de un estado de ejecución, con icono y texto.

    Args:
        estado: estado guardado de la ejecución.

    Returns:
        Etiqueta en lenguaje llano; un estado desconocido se enseña tal
        cual, sin inventar un significado.
    """
    return _ETIQUETAS_EJECUCION.get(estado, estado)


# Claves que nunca viajan en un archivo .etlmaster: la conexión de una
# fuente de base de datos o API se exporta sin secreto y al importarla
# se vuelve a pedir. La comparación es por clave exacta o por tramo
# inequívoco («client_secret», «mi_token»): «clave_principal» de unir
# tablas y «pide_clave» de una API no son secretos y se conservan.
_CLAVES_SENSIBLES = {
    "clave",
    "clave_api",
    "clave_privada",
    "api_key",
    "apikey",
    "contrasena",
    "contraseña",
    "password",
    "passwd",
    "token",
    "access_token",
    "refresh_token",
    "secret",
    "secreto",
    "authorization",
    "autorizacion",
    "auth",
    "bearer",
    "credencial",
    "credenciales",
    "private_key",
}
_TRAMOS_SENSIBLES = {
    "contrasena",
    "contraseña",
    "password",
    "passwd",
    "pwd",
    "token",
    "secret",
    "secreto",
    "credencial",
    "credenciales",
    "key",
    "sig",
    "signature",
    "firma",
    "session",
    "sesion",
    "auth",
    "bearer",
    "authorization",
    "autorizacion",
}
# Pares de tramos que juntos son credencial aunque sueltos no lo sean:
# «claveApi» es la clave de la API, pero «clave_principal» no.
_PARES_SENSIBLES = {("clave", "api"), ("api", "clave"), ("clave", "privada")}


def _es_clave_sensible(clave: Any) -> bool:
    """Dice si una clave de detalle o parámetros guarda un secreto.

    Args:
        clave: clave tal cual viene en el diccionario.

    Returns:
        ``True`` si la clave es una credencial conocida o lleva un tramo
        inequívoco de credencial (token, secret, contraseña…).
    """
    if not isinstance(clave, str):
        return False
    limpia = clave.strip()
    normalizada = limpia.casefold()
    if normalizada in _CLAVES_SENSIBLES or normalizada == "pwd":
        return True
    # camelCase y siglas: «accessToken» → access+token, «claveAPI» →
    # clave+API, «APIKey» → API+Key. Sin separar, esas claves viajaban
    # en el archivo exportado con su secreto dentro.
    separada = re.sub(r"(?<=[a-záéíóúñ0-9])(?=[A-ZÁÉÍÓÚÑ])", "_", limpia)
    separada = re.sub(r"(?<=[A-ZÁÉÍÓÚÑ])(?=[A-ZÁÉÍÓÚÑ][a-záéíóúñ])", "_", separada)
    tramos = [t for t in re.split(r"[^0-9a-záéíóúñ]+", separada.casefold()) if t]
    if any(tramo in _TRAMOS_SENSIBLES for tramo in tramos):
        return True
    return any(par in _PARES_SENSIBLES for par in zip(tramos, tramos[1:], strict=False))


def _limpiar_direccion(texto: str) -> str:
    """Quita credenciales incrustadas en una dirección web.

    Args:
        texto: dirección tal cual está guardada en el detalle.

    Returns:
        La dirección sin usuario/contraseña incrustados y sin parámetros
        de consulta sensibles (``?api_key=…``); si no es una dirección
        http(s) con credenciales, vuelve tal cual.
    """
    from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

    if not texto.lower().startswith(("http://", "https://")):
        # Cadena de conexión («Server=x;accessToken=…;Database=y»): se
        # retiran los pares sensibles y se conserva el resto tal cual.
        if "=" in texto and ";" in texto:
            pares = texto.split(";")
            limpios = [
                par
                for par in pares
                if not ("=" in par and _es_clave_sensible(par.split("=", 1)[0].strip()))
            ]
            if len(limpios) != len(pares):
                return ";".join(limpios)
        return texto
    partes = urlparse(texto)
    servidor = partes.hostname or ""
    if partes.port:
        servidor = f"{servidor}:{partes.port}"
    consulta = [
        (clave, valor)
        for clave, valor in parse_qsl(partes.query, keep_blank_values=True)
        if not _es_clave_sensible(clave)
    ]
    return urlunparse(
        (partes.scheme, servidor, partes.path, partes.params, urlencode(consulta), "")
    )


def _sin_secretos(valor: Any) -> Any:
    """Copia un detalle o parámetros sin credenciales, lista para archivo.

    Args:
        valor: detalle de fuente o parámetros de paso/informe.

    Returns:
        Copia sin claves sensibles, con direcciones web limpias y los
        flotantes no finitos marcados para caber en JSON estricto.
    """
    if isinstance(valor, dict):
        return {
            clave: _sin_secretos(dato)
            for clave, dato in valor.items()
            if not _es_clave_sensible(clave)
        }
    if isinstance(valor, list | tuple):
        return [_sin_secretos(dato) for dato in valor]
    if isinstance(valor, str):
        return _limpiar_direccion(valor)
    if isinstance(valor, float) and not math.isfinite(valor):
        return {"__numero_no_finito__": str(valor)}
    return valor


def _de_donde_fuente(fuente: Fuente) -> str:
    """Origen concreto de una fuente en llano, lista blanca (F4 G2).

    Solo viaja este texto al panel de fuentes: nunca el ``detalle``
    crudo, así un campo futuro (usuario, servidor, ids, claves) no se
    filtra solo. La dirección web sale limpia de credenciales y de
    parámetros de consulta sensibles.
    """
    detalle = fuente.detalle or {}

    def _texto(clave: str) -> str:
        valor = detalle.get(clave)
        return str(valor).strip() if isinstance(valor, str | int) else ""

    if fuente.origen == "base_datos":
        tabla = _texto("tabla") or fuente.nombre
        base = _texto("base_datos")
        tipo = _texto("tipo_nombre")
        donde = f"la tabla «{tabla}»"
        if base:
            donde += f" de la base de datos «{base}»"
        if tipo:
            donde += f" ({tipo})"
        return donde
    if fuente.origen in ("api", "url"):
        direccion = _limpiar_direccion(_texto("direccion"))
        if direccion:
            return f"la dirección {direccion}"
        return "una API" if fuente.origen == "api" else "una dirección web"
    if fuente.origen == "sheets":
        titulo = _texto("titulo") or fuente.nombre
        pestana = _texto("pestana")
        donde = f"la hoja «{titulo}» de Sheets"
        if pestana:
            donde += f", pestaña «{pestana}»"
        return donde
    if fuente.origen == "foto":
        salida = _texto("salida_nombre")
        fecha = _texto("fecha_foto")
        try:
            fecha = datetime.fromisoformat(fecha).strftime("%d/%m/%Y")
        except ValueError:
            fecha = ""
        donde = "una foto fija"
        if salida:
            donde += f" de la salida «{salida}»"
        if fecha:
            donde += f" con fecha {fecha}"
        return donde
    hueco = _texto("hueco")
    if hueco:
        return f"el hueco «{hueco}» de la plantilla, aún por cargar"
    return f"el archivo «{fuente.nombre}»"


# F4 G3 (D1 A): cadencia declarada por fuente, «espero datos nuevos
# cada N días» (día=1, semana=7, mes=30 declarados, o N 1-365). Es
# negocio como datos guardado en detalle (sin migración); sin
# declaración no hay «tarde» y nunca se infiere en silencio.
CADENCIA_DIAS_MIN = 1
CADENCIA_DIAS_MAX = 365


def _cadencia_dias_valida(valor: Any) -> int | None:
    """Cadencia en días si es un entero 1-365; si no, ``None``.

    Un valor corrupto en ``detalle`` se trata como sin cadencia:
    nunca como un «tarde» inventado.
    """
    if isinstance(valor, bool) or not isinstance(valor, int):
        return None
    if CADENCIA_DIAS_MIN <= valor <= CADENCIA_DIAS_MAX:
        return valor
    return None


def _cadencia_dias_fuente(fuente: Fuente) -> int | None:
    """Cadencia declarada de la fuente, o ``None`` sin declarar."""
    if fuente.origen == "foto":
        return None
    return _cadencia_dias_valida((fuente.detalle or {}).get("cadencia_dias"))


def _cadencia_propuesta(cargas: list[Carga]) -> tuple[int, int] | None:
    """Propuesta de cadencia desde el historial, sin aplicarla.

    Mediana de los intervalos entre cargas (orden de llegada) en
    días, acotada 1-365. Solo con al menos 3 cargas y 2 intervalos
    positivos: con menos no hay patrón que proponer sin fingir. La
    persona la confirma en el detalle C o elige otra (D1 A).

    Returns:
        ``(dias_propuestos, num_cargas)`` o ``None`` sin propuesta.
    """
    if len(cargas) < 3:
        return None
    intervalos = sorted(
        (siguiente.fecha - anterior.fecha).total_seconds() / 86400
        for anterior, siguiente in zip(cargas, cargas[1:], strict=False)
        if siguiente.fecha > anterior.fecha
    )
    if len(intervalos) < 2:
        return None
    mitad = len(intervalos) // 2
    mediana = (
        intervalos[mitad]
        if len(intervalos) % 2
        else (intervalos[mitad - 1] + intervalos[mitad]) / 2
    )
    dias = max(CADENCIA_DIAS_MIN, min(CADENCIA_DIAS_MAX, round(mediana)))
    return dias, len(cargas)


def _valor_de_archivo(valor: Any) -> Any:
    """Recupera un valor leído de un archivo .etlmaster.

    Args:
        valor: valor tal cual viene del JSON importado.

    Returns:
        El valor con los flotantes no finitos marcados vueltos a número.
    """
    if isinstance(valor, dict):
        if set(valor) == {"__numero_no_finito__"}:
            try:
                return float(valor["__numero_no_finito__"])
            except (TypeError, ValueError):
                return valor
        return {clave: _valor_de_archivo(dato) for clave, dato in valor.items()}
    if isinstance(valor, list):
        return [_valor_de_archivo(dato) for dato in valor]
    return valor


def _valor_para_archivo(valor: Any) -> Any:
    """Prepara una fila en bruto para el JSON del archivo .etlmaster.

    Las filas viajan tal cual llegaron (llegada en bruto): no se quita
    ninguna columna aunque se llame «token»; solo se marcan los
    flotantes no finitos para que el JSON sea estricto.

    Args:
        valor: fila o valor de celda tal cual está guardado.

    Returns:
        Copia JSON-estricta del valor.
    """
    if isinstance(valor, dict):
        return {clave: _valor_para_archivo(dato) for clave, dato in valor.items()}
    if isinstance(valor, list | tuple):
        return [_valor_para_archivo(dato) for dato in valor]
    if isinstance(valor, float) and not math.isfinite(valor):
        return {"__numero_no_finito__": str(valor)}
    return valor


def _estado_datos(
    codigo: str = "actual",
    *,
    ejecutado_en: datetime | None = None,
    motivo: str = "",
    etiqueta: str | None = None,
) -> dict:
    """Estado de vigencia de los datos que enseña el panel.

    Args:
        codigo: actual, muestra, cambios_sin_ejecutar, sin_ejecutar,
            error o ejecutando.
        ejecutado_en: cuándo se produjo el resultado guardado que se
            está enseñando, si lo hay.
        motivo: explicación llana de por qué quedó antiguo o falló.

    Returns:
        Dict {codigo, etiqueta, ejecutado_en, cambios_sin_ejecutar,
        motivo}; la etiqueta lleva icono y texto, nunca solo color.
    """
    etiquetas = {
        "actual": "✓ Ejecutado y al día",
        "muestra": "◐ Muestra para preparar",
        "cambios_sin_ejecutar": "⚠ Cambios sin ejecutar",
        "sin_ejecutar": "○ Sin ejecutar todavía",
        "error": "✕ Error en la última ejecución",
        "ejecutando": "◐ Ejecutando…",
        "parcial": "◐ Parcial: no se completó para todos los valores",
        "informe_roto": "✕ Informe roto",
        "error_calculo": "✕ No se ha calculado",
        "sin_origen": "✕ Sin origen: la pieza ya no está en el banco",
        "desactualizada": "⚠ Desactualizada: vuelve a ejecutar la pieza",
        "sin_configurar": "○ Sin configurar",
    }
    return {
        "codigo": codigo,
        "etiqueta": etiqueta or etiquetas.get(codigo, etiquetas["actual"]),
        "ejecutado_en": ejecutado_en.isoformat() if ejecutado_en else None,
        "cambios_sin_ejecutar": codigo == "cambios_sin_ejecutar",
        "motivo": motivo,
    }


_MESES_ES = (
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
)


def _nombre_comprensible(nombre: str) -> str:
    """Nombre de salida o pieza en llano para enseñar (0.10.49).

    «ventas_limpias» se enseña «ventas limpias»: la procedencia de una
    tarjeta o de un PDF no lleva nombres técnicos con guiones bajos.
    Solo es presentación; el nombre guardado no cambia.

    Args:
        nombre: nombre guardado de la salida o de la pieza.

    Returns:
        El mismo nombre con guiones bajos como espacios.
    """
    limpio = " ".join(str(nombre or "").replace("_", " ").split())
    return limpio or str(nombre or "")


def _resumen_textual_pares(pares: list[tuple[str, Any]]) -> str:
    """Resumen en palabras de un gráfico, con sus cifras exactas.

    «Online 38 · Tienda 31»: las mismas cifras de la tabla exacta, en
    una frase que se puede leer, copiar o escuchar. Si hay muchos
    grupos se enseñan los doce primeros y cuántos quedan en la tabla,
    para que el resumen nunca parezca el total.

    Args:
        pares: lista de (etiqueta, valor) en el orden del gráfico.

    Returns:
        Frase con etiqueta y valor por grupo, o cadena vacía.
    """
    if not pares:
        return ""
    visibles = pares[:12]
    partes = [
        f"{etiqueta} "
        + (
            "— (sin valor)"
            if valor is None
            else banco_mod.formatear_numero_es(valor)
            if isinstance(valor, int | float) and not isinstance(valor, bool)
            else str(valor)
        )
        for etiqueta, valor in visibles
    ]
    if len(pares) > len(visibles):
        partes.append(f"y {len(pares) - len(visibles)} grupos más en la tabla exacta")
    return " · ".join(partes)


def _pares_resumen_grafico_banco(grafico: dict) -> list[tuple[str, Any]]:
    """Pares (etiqueta, valor) del resumen textual según el tipo.

    El par genérico (x, y) engaña en los tipos nuevos: en la
    pirámide la y del grupo izquierdo va con signo solo para
    dibujar, en el mapa de calor la y es el grupo y el número va en
    «valor», en apiladas/agrupadas falta la serie y en la curva ROC
    los puntos son fracciones sin etiqueta. Cada tipo resume con
    sus datos preparados, sin recalcular nada.

    Args:
        grafico: gráfico del banco tal como lo prepara la pieza.

    Returns:
        Pares en el orden del gráfico, listos para
        ``_resumen_textual_pares``.
    """
    tipo = str(grafico.get("tipo") or "")
    puntos = grafico.get("puntos") or []
    numero = banco_mod.formatear_numero_es
    if tipo in ("tarta", "rosquilla"):
        return [
            (f"{punto.get('x')} ({numero(punto.get('porcentaje'))} %)", punto.get("y"))
            for punto in puntos
        ]
    if tipo == "piramide":
        en_porcentaje = grafico.get("en") == "porcentaje"
        return [
            (
                f"{punto.get('x')} · {punto.get('grupo')}"
                + (f" ({numero(punto.get('porcentaje'))} %)" if en_porcentaje else ""),
                punto.get("valor"),
            )
            for punto in puntos
        ]
    if tipo == "mapa_calor":
        return [
            (f"{celda.get('x')} · {celda.get('y')}", celda.get("valor"))
            for celda in (grafico.get("celdas") or puntos)
        ]
    if tipo in ("barras_apiladas", "barras_agrupadas"):
        return [(f"{punto.get('x')} · {punto.get('serie')}", punto.get("y")) for punto in puntos]
    if tipo == "embudo":
        return [
            (
                f"{punto.get('x')} ({numero(punto.get('porcentaje_del_primero'))} %"
                " del primer paso)",
                punto.get("y"),
            )
            for punto in puntos
        ]
    if tipo == "cascada":
        return [
            (
                f"{punto.get('x')} (acumulado {numero(punto.get('acumulado'))})",
                punto.get("y"),
            )
            for punto in puntos
        ]
    if tipo == "violin":
        violines = grafico.get("violines") or []
        if violines:
            return [
                (f"{violin.get('grupo')} (mediana)", violin.get("mediana")) for violin in violines
            ]
    if tipo == "curva_roc":
        pares_roc: list[tuple[str, Any]] = []
        if grafico.get("auc") is not None:
            pares_roc.append(("AUC", grafico.get("auc")))
        if grafico.get("umbral") is not None:
            pares_roc.append(("umbral", grafico.get("umbral")))
        return pares_roc
    return [(str(punto.get("x")), punto.get("y")) for punto in puntos]


def _variacion_texto(actual: float, anterior: float) -> str:
    """Variación frente a la cifra anterior, concretando el porcentaje.

    Args:
        actual: cifra de ahora.
        anterior: cifra comparable del mes anterior.

    Returns:
        «+6 %» / «−3,5 %», o la explicación llana si partía de cero
        (sin porcentaje inventado).
    """
    if anterior == 0:
        return "sin porcentaje, porque partía de cero"
    porcentaje = (actual - anterior) / abs(anterior) * 100
    signo = "+" if porcentaje > 0 else "−" if porcentaje < 0 else ""
    texto = banco_mod.formatear_numero_es(round(abs(porcentaje), 1))
    return f"{signo}{texto} %"


def _alcance_completa() -> dict:
    """Alcance de una ejecución completa, en la forma del contrato.

    Returns:
        Dict {tipo, nodo_id, nodo_nombre, etiqueta} de la ejecución
        completa; también es lo que se expone para ejecuciones antiguas
        guardadas sin alcance.
    """
    return {
        "tipo": "completa",
        "nodo_id": None,
        "nodo_nombre": None,
        "etiqueta": "Ejecución completa",
    }


def _alcance_de_resumen(resumen: dict) -> dict:
    """Alcance guardado en el resumen de una ejecución, o la completa.

    Args:
        resumen: resumen guardado de la ejecución.

    Returns:
        El alcance tal cual se guardó; si la ejecución es antigua y no
        lo trae, el alcance completo.
    """
    alcance = resumen.get("alcance")
    if isinstance(alcance, dict) and alcance.get("tipo") in ("completa", "hasta", "desde"):
        return {
            "tipo": alcance["tipo"],
            "nodo_id": alcance.get("nodo_id"),
            "nodo_nombre": alcance.get("nodo_nombre"),
            "etiqueta": alcance.get("etiqueta") or "Ejecución completa",
        }
    return _alcance_completa()


def _aviso_errores_previos(errores_previos: int) -> str | None:
    """Aviso llano de filas que no han llegado hasta aquí.

    Args:
        errores_previos: filas con valores que no encajan en pasos
            anteriores, que no se ven en este panel.

    Returns:
        El aviso, o ``None`` si no hay ninguna.
    """
    if not errores_previos:
        return None
    return (
        f"Hay {errores_previos} "
        f"{_plural(errores_previos, 'fila', 'filas')} que no "
        f"{_plural(errores_previos, 'ha', 'han')} pasado hasta aquí por "
        "valores que no encajan en el tipo de su columna en pasos "
        "anteriores; este resultado lleva solo las filas buenas. "
        "Corrígelas en «3 · Trabajo»: si esos valores son intencionados, "
        "pon «Cambiar el tipo» a Texto justo después del paso donde se "
        "apartaron y volverán con las buenas."
    )


class ExportacionCanceladaError(ValueError):
    """Exportación cancelada por quien la pidió (F5 G6, P13).

    Se levanta en la puerta previa al registro D8 cuando el
    cliente ya se desconectó: no se registra la línea ni se
    devuelve archivo, porque nadie lo recibiría.
    """


class InformeRotoError(ValueError):
    """El informe ya no encaja con su salida: falta una columna o cambió.

    Es un estado propio del elemento, distinto de «cambios sin
    ejecutar»: el resto del dashboard sigue y el arreglo es editar el
    informe o corregir el flujo en Trabajo.
    """


def _diferencia_esquema(actual: tuple, guardado: tuple) -> str | None:
    """Diferencia llana entre el esquema actual y el del resultado guardado.

    Args:
        actual: columnas deducidas del flujo tal como está ahora.
        guardado: columnas del resultado guardado al ejecutar.

    Returns:
        Frase con lo que falta, sobra o cambió de tipo, o ``None`` si
        los dos esquemas coinciden (o falta alguno que comparar).
    """
    if not actual or not guardado:
        return None
    tipos_actual = {columna.nombre: columna.tipo for columna in actual}
    tipos_guardado = {columna.nombre: columna.tipo for columna in guardado}
    if tipos_actual == tipos_guardado and [c.nombre for c in actual] == [
        c.nombre for c in guardado
    ]:
        return None
    partes: list[str] = []
    nuevas = [nombre for nombre in tipos_actual if nombre not in tipos_guardado]
    desaparecidas = [nombre for nombre in tipos_guardado if nombre not in tipos_actual]
    cambiadas = [
        f"«{nombre}» pasa de {nombre_visible_tipo(tipos_guardado[nombre])} "
        f"a {nombre_visible_tipo(tipos_actual[nombre])}"
        for nombre in tipos_actual
        if nombre in tipos_guardado and tipos_actual[nombre] != tipos_guardado[nombre]
    ]
    if nuevas:
        partes.append(
            "el flujo ahora produce "
            + ", ".join(f"«{nombre}»" for nombre in nuevas)
            + ", que no está en el resultado guardado"
        )
    if desaparecidas:
        partes.append(
            "el resultado guardado trae "
            + ", ".join(f"«{nombre}»" for nombre in desaparecidas)
            + ", que el flujo ya no produce"
        )
    if cambiadas:
        partes.append("; ".join(cambiadas))
    if not partes:
        partes.append("el orden de las columnas ha cambiado")
    return "Las columnas han cambiado desde la última ejecución: " + "; ".join(partes) + "."


def _miles(cantidad: int) -> str:
    """Entero con separador de miles español: 100.000, no 100000."""
    return f"{int(cantidad):,}".replace(",", ".")


def _plural(cantidad: int, singular: str, plural: str) -> str:
    """Elige singular o plural según la cantidad, para textos llanos.

    Args:
        cantidad: número al que acompaña la palabra.
        singular: forma para 1.
        plural: forma para el resto.

    Returns:
        La forma que toca.
    """
    return singular if cantidad == 1 else plural


def _nombre_desde_direccion(direccion: str, por_defecto: str) -> str:
    """Nombre visible para una fuente web a partir de su dirección.

    Args:
        direccion: dirección http(s) de la fuente.
        por_defecto: nombre si la dirección no da uno claro.

    Returns:
        Último tramo de la ruta, o el servidor, o el nombre por defecto.
    """
    from urllib.parse import unquote, urlparse

    partes = urlparse(direccion)
    tramo = unquote(partes.path.rstrip("/").rsplit("/", 1)[-1])
    return tramo or partes.hostname or por_defecto


def _con_cerrojo(metodo):
    """Serializa una mutación del servicio con su cerrojo reentrante.

    Dos peticiones a la vez (dos pestañas, doble clic) leían el flujo,
    añadían su nodo y guardaban: la segunda pisaba el nodo de la
    primera y la fuente quedaba sin nodo en el lienzo. Con el cerrojo
    cada mutación termina antes de que empiece la siguiente.
    """

    @wraps(metodo)
    def envoltura(self, *args, **kwargs):
        with self._cerrojo:
            return metodo(self, *args, **kwargs)

    return envoltura


def _paso_accion(plantilla: dict, accion: str) -> dict | None:
    return next((p for p in plantilla["pasos"] if p["accion"] == accion), None)


# Variantes cuyo flujo es idéntico al de otra por construcción, con su
# motivo declarado: el barrido de variantes exige que ninguna quede
# idéntica sin estar aquí, y la nota viaja a la actividad del proyecto.
VARIANTES_IDENTICAS_DECLARADAS = {
    ("gen-volcar-otra-tabla", "mismo-nombre"): (
        "Con los huecos de esta plantilla las columnas ya se llaman "
        "igual en origen y destino, así que «mismo nombre» y "
        "«emparejar a mano» montan el mismo flujo; si tus columnas se "
        "llaman distinto, edita el mapeo en Trabajo."
    ),
}


def _aplicar_variante_plantilla(plantilla: dict, base_id: str, variante_id: str, ajuste) -> str:
    """Aplica la variante elegida a los pasos reales de la plantilla.

    La variante no es una etiqueta: cambia parámetros, acción o pasos
    del flujo, usando las columnas y medidas propias de la plantilla
    (también en las sectoriales: nada de columnas genéricas
    «importe»/«entidad» que el hueco sectorial no declara). El ajuste
    de columnas finales es aparte y añade «Seleccionar y renombrar
    columnas» al final si se nombran columnas, validando que existan
    en el flujo. Devuelve nota llana para actividad/guía.
    """

    def params(accion: str) -> dict | None:
        paso = _paso_accion(plantilla, accion)
        return paso["parametros"] if paso else None

    def paso_de(accion: str) -> dict | None:
        return _paso_accion(plantilla, accion)

    def quitar(accion: str) -> None:
        quitados = {
            p["clave"]: (p["entradas"][0] if p["entradas"] else None)
            for p in plantilla["pasos"]
            if p["accion"] == accion
        }
        plantilla["pasos"] = [p for p in plantilla["pasos"] if p["accion"] != accion]
        for paso in plantilla["pasos"]:
            paso["entradas"] = [quitados.get(e, e) for e in paso["entradas"]]
        if plantilla["salida"]["entrada"] in quitados:
            plantilla["salida"]["entrada"] = quitados[plantilla["salida"]["entrada"]]

    # Columnas que declaran los huecos, en orden: la variante sectorial
    # se construye con estas, no con nombres genéricos.
    columnas_huecos: list[tuple[str, str]] = []
    for fuente in plantilla["fuentes"]:
        for nombre, tipo in fuente["columnas"]:
            if nombre not in {c for c, _t in columnas_huecos}:
                columnas_huecos.append((nombre, tipo))

    def columna_de(tipos: tuple[str, ...], defecto: str = "") -> str:
        for nombre, tipo in columnas_huecos:
            if tipo in tipos:
                return nombre
        return defecto or (columnas_huecos[0][0] if columnas_huecos else "")

    def anadir_paso(accion: str, nombre: str, parametros: dict) -> None:
        clave = f"variante_{variante_id.replace('-', '_')}"
        existentes = {p["clave"] for p in plantilla["pasos"]}
        sufijo = 2
        while clave in existentes:
            clave = f"variante_{variante_id.replace('-', '_')}_{sufijo}"
            sufijo += 1
        plantilla["pasos"].append(
            {
                "clave": clave,
                "accion": accion,
                "nombre": nombre,
                "parametros": parametros,
                "entradas": [plantilla["salida"]["entrada"]],
            }
        )
        plantilla["salida"]["entrada"] = clave

    def reemplazar(paso: dict, accion: str, nombre: str, parametros: dict) -> None:
        paso["accion"] = accion
        paso["nombre"] = nombre
        paso["parametros"] = parametros

    v = variante_id
    nota_declarada = VARIANTES_IDENTICAS_DECLARADAS.get((base_id, v), "")
    if v == "__solo_ajuste__":
        pass  # sectorial ya contextualizada: solo ajuste de columnas
    elif base_id == "gen-juntar-dos-archivos":
        p = params("unir_tablas")
        if p is not None:
            p["modo"] = {
                "solo-coincidencias": "solo_coinciden",
                "todo-primer-archivo": "conservar_todas_principal",
                "lo-que-no-tiene-pareja": "solo_sin_coincidencia_principal",
            }[v]
            if p.get("conciliar") and v != "solo-coincidencias":
                # Conciliar ya trae todas con su estado: las otras
                # variantes filtran por ese estado tras conciliar.
                anadir_paso(
                    "filtrar",
                    "Solo las que no tienen pareja"
                    if v == "lo-que-no-tiene-pareja"
                    else "Todo lo del primer archivo",
                    {
                        "columna": p.get("columna_esta_en") or "está en",
                        "operador": "distinto" if v == "todo-primer-archivo" else "igual",
                        "valor": (
                            p.get("etiqueta_secundaria") or "secundaria"
                            if v == "todo-primer-archivo"
                            else p.get("etiqueta_principal") or "principal"
                        ),
                    },
                )
    elif base_id in {"gen-traer-datos-otra-lista", "sec-relacionar-externa"}:
        p = params("buscar_en_otra")
        if base_id == "sec-relacionar-externa" and v in {"cruzar-por-fecha", "cruzar-por-clave"}:
            if p is not None:
                if v == "cruzar-por-clave":
                    clave_texto = columna_de(("texto",), p.get("clave_principal", "fecha"))
                    # La serie externa declara fecha y valor: cruzar
                    # por clave usa la primera columna común que no
                    # sea la fecha si existe; si no, la fecha como
                    # clave declarada y se anota en el paso.
                    p["clave_principal"] = clave_texto
                    p["clave_secundaria"] = clave_texto
                    paso = paso_de("buscar_en_otra")
                    if paso is not None:
                        paso["nombre"] = "Cruzar por clave"
                else:
                    fecha = columna_de(("fecha", "fecha_hora"), "fecha")
                    p["clave_principal"] = fecha
                    p["clave_secundaria"] = fecha
        elif p is not None and v in {"dejar-hueco", "poner-cero", "apartar-sin-pareja"}:
            p["si_no_encuentra"] = {
                "dejar-hueco": "vacio",
                "poner-cero": "cero",
                "apartar-sin-pareja": "error",
            }[v]
    elif base_id == "gen-buscar-parecidos":
        p = params("buscar_parecidos")
        if p is not None:
            p["umbral"] = {
                "proponer-parecido": 85,
                "solo-parecidos-claros": 95,
                "revisar-dudosos": 70,
            }[v]
    elif base_id == "sec-sin-pareja":
        p = params("filas_sin_pareja")
        if p is not None:
            p["lado"] = "principal" if v == "principal-sin-pareja" else "secundaria"
    elif base_id == "sec-apilar-archivos":
        p = params("apilar")
        if p is not None:
            p["columna_origen"] = v == "apilar-con-origen"
        elif v == "apilar-sin-origen":
            # Sectorial sin paso de apilar (consolidar sedes agrupa
            # por sede): sin origen = el resumen junto, sin separar
            # por la primera columna de agrupación.
            agrupar = params("agrupar_resumir")
            if agrupar is not None and len(agrupar.get("agrupar") or []) > 1:
                agrupar["agrupar"] = list(agrupar["agrupar"])[1:]
        elif v == "apilar-con-origen":
            agrupar = params("agrupar_resumir")
            if agrupar is not None and agrupar.get("agrupar"):
                # Con origen: la primera columna de agrupación se
                # anota como origen y se ordena por ella.
                anadir_paso(
                    "ordenar",
                    "Ordenar por origen",
                    {"columna": agrupar["agrupar"][0], "direccion": "ascendente"},
                )
    elif base_id == "gen-volcar-otra-tabla":
        p = params("mapear")
        if p is not None and len(plantilla["fuentes"]) >= 2:
            origen = [nombre for nombre, _t in plantilla["fuentes"][0]["columnas"]]
            destino = [nombre for nombre, _t in plantilla["fuentes"][1]["columnas"]]
            if v == "mismo-nombre":
                p["asignaciones"] = [
                    {"campo_receptor": nombre, "origen": "campo", "valor": nombre}
                    for nombre in destino
                    if nombre in origen
                ]
            else:
                p["asignaciones"] = [
                    {
                        "campo_receptor": nombre,
                        "origen": "campo" if nombre in origen else "fijo",
                        "valor": nombre if nombre in origen else "",
                    }
                    for nombre in destino
                ]
    elif base_id == "gen-combinaciones-esperadas":
        if v == "todas-las-combinaciones":
            # Todas, marcando cuáles están: la generada lleva la
            # marca de presente; las que faltan se quedan sin marca.
            anadir_paso(
                "columna_valor_fijo",
                "Marcar combinación esperada",
                {"nueva_columna": "combinacion_esperada", "valor": "sí"},
            )
        elif v == "las-que-faltan":
            anadir_paso(
                "columna_valor_fijo",
                "Marcar que falta",
                {"nueva_columna": "falta", "valor": "sí"},
            )
    elif base_id == "gen-valor-vigente-fecha":
        p = params("valor_vigente_fecha")
        if p is not None:
            if v == "vigente-con-tope":
                p["antiguedad_maxima_dias"] = 365
            else:
                p.pop("antiguedad_maxima_dias", None)
    elif base_id == "gen-calendario":
        p = params("aplicar_calendario")
        if p is not None:
            if v == "excluir-no-laborables":
                p["modo"] = "excluir"
                p.pop("desplazar", None)
            elif v == "mover-al-laborable":
                p["modo"] = "marcar"
                p["desplazar"] = "siguiente"
            else:
                p["modo"] = "marcar"
                p.pop("desplazar", None)
    elif base_id == "sec-duplicados-calidad":
        if v == "solo-repetidos":
            quitar("quitar_filas_con_celdas_vacias")
            if paso_de("quitar_duplicados") is None:
                clave = columna_de(("email", "texto"))
                anadir_paso(
                    "quitar_duplicados",
                    "Quitar repetidos",
                    {"columnas": [clave]},
                )
        elif v == "solo-imposibles":
            quitar("quitar_duplicados")
            if paso_de("quitar_filas_con_celdas_vacias") is None:
                clave = columna_de(("email", "texto"))
                anadir_paso(
                    "quitar_filas_con_celdas_vacias",
                    "Apartar filas imposibles",
                    {"columnas": [clave]},
                )
        elif v == "repetidos-e-imposibles" and paso_de("quitar_filas_con_celdas_vacias") is None:
            clave = columna_de(("email", "texto"))
            # Antes de quitar repetidos: se inserta al principio
            # de la cadena si el primer paso es el de repetidos.
            primero = plantilla["pasos"][0] if plantilla["pasos"] else None
            if primero is not None and primero["accion"] == "quitar_duplicados":
                plantilla["pasos"].insert(
                    0,
                    {
                        "clave": "variante_imposibles",
                        "accion": "quitar_filas_con_celdas_vacias",
                        "nombre": "Apartar filas imposibles",
                        "parametros": {"columnas": [clave]},
                        "entradas": list(primero["entradas"]),
                    },
                )
                primero["entradas"] = ["variante_imposibles"]
            else:
                anadir_paso(
                    "quitar_filas_con_celdas_vacias",
                    "Apartar filas imposibles",
                    {"columnas": [clave]},
                )
    elif base_id == "sec-variantes-limpieza":
        texto = columna_de(("texto", "email"))
        if v == "cambiar-valores-concretos":
            anadir_paso(
                "modificar_unico_valor",
                "Cambiar valores concretos",
                {
                    "columna": texto,
                    "columna_referencia": texto,
                    "valor_referencia": "",
                    "valor_nuevo": "",
                    "cambios": [],
                },
            )
        elif v == "buscar-y-reemplazar":
            anadir_paso(
                "buscar_reemplazar",
                "Buscar y reemplazar texto",
                {"columna": texto, "buscar": "  ", "reemplazo": " "},
            )
        elif v == "unificar-escritura" and paso_de("quitar_acentos") is None:
            anadir_paso(
                "quitar_acentos",
                "Unificar acentos",
                {"columna": texto},
            )
    elif base_id == "sec-texto-a-numeros":
        p = params("cambiar_tipo")
        if p is not None:
            p["tipo_nuevo"] = {"a-numero": "numero", "a-fecha": "fecha", "a-si-no": "si_no"}[v]
    elif base_id == "gen-rellenar-huecos":
        p = params("rellenar_vacios")
        if p is not None:
            p["modo"] = {
                "valor-anterior": "anterior",
                "valor-fijo": "valor_fijo",
                "valor-siguiente": "siguiente",
            }[v]
            if v == "valor-fijo":
                p["valor"] = "sin dato"
    elif base_id == "gen-filtrar-filas":
        p = params("filtrar")
        if p is not None:
            p["conjuncion"] = "todas" if v == "cumplen-todas" else "alguna"
            if v == "cumplen-alguna" and not p.get("condiciones"):
                # Con una sola condición, «alguna» y «todas» serían lo
                # mismo: se añade la segunda condición con la primera
                # columna de texto del hueco para que la variante
                # signifique algo desde el principio.
                texto = columna_de(("texto", "email"))
                p["condiciones"] = [
                    {
                        "columna": p.get("columna") or columna_de(("numero", "entero")),
                        "operador": p.get("operador") or "mayor",
                        "valor": p.get("valor") or "0",
                    },
                    {"columna": texto, "operador": "no_vacio", "valor": ""},
                ]
    elif base_id == "sec-excepciones-reglas":
        if v == "marcar-excepciones":
            # Marcar y conservar: fuera el filtro que apartaba, entra
            # la columna que marca con el motivo.
            filtrar = paso_de("filtrar")
            columna = (filtrar or {}).get("parametros", {}).get("columna") or columna_de(("texto",))
            valor = (filtrar or {}).get("parametros", {}).get("valor") or ""
            quitar("filtrar")
            anadir_paso(
                "columna_segun_condicion",
                "Marcar excepciones",
                {
                    "nueva_columna": "excepcion",
                    "reglas": [
                        {
                            "columna": columna,
                            "operador": "distinto",
                            "valor": valor,
                            "resultado": "excepción: revisar",
                        }
                    ],
                    "valor_defecto": "correcta",
                },
            )
        elif v == "apartar-excepciones" and paso_de("filtrar") is None:
            anadir_paso(
                "filtrar",
                "Apartar excepciones",
                {
                    "columna": columna_de(("texto",)),
                    "operador": "distinto",
                    "valor": "",
                },
            )
    elif base_id == "sec-agrupar-total":
        p = params("agrupar_resumir")
        if p is not None:
            medida = {
                "total-por-grupo": "sumar",
                "media-por-grupo": "media",
                "contar-por-grupo": "contar",
                "porcentaje-del-total": "porcentaje_total",
            }[v]
            # Las medidas propias de la plantilla se conservan (campo
            # y nombre): solo cambia qué se calcula con cada una. Las
            # de conteo sin campo se quedan contando.
            for medida_actual in p.get("medidas") or []:
                if medida_actual.get("campo") and medida_actual.get("medida") != "contar":
                    medida_actual["medida"] = medida
            if not p.get("medidas"):
                p["medidas"] = [
                    {
                        "campo": columna_de(("numero", "entero")),
                        "medida": medida,
                        "nombre": "resultado",
                    }
                ]
            if v == "total-por-grupo" and paso_de("ordenar") is None and p.get("medidas"):
                # Sectoriales cuyo flujo ya suma (la variante
                # preseleccionada era otra): el total se ordena de
                # mayor a menor por su primera medida propia.
                anadir_paso(
                    "ordenar",
                    "Ordenar por el total",
                    {"columna": p["medidas"][0]["nombre"], "direccion": "descendente"},
                )
    elif base_id == "sec-repetir-por-grupo":
        p = params("agrupar_resumir")
        if p is not None and p.get("agrupar"):
            if v == "resultado-por-grupo":
                # Un resultado por grupo: una fila por grupo.
                p["agrupar"] = [p["agrupar"][0]]
            # resultado-junto: grupo y detalle en una tabla, tal cual.
            orden = params("ordenar")
            if orden is not None:
                orden["columna"] = p["agrupar"][0]
    elif base_id == "sec-serie-temporal":
        parte = params("sacar_parte_fecha")
        agrupar = params("agrupar_resumir")
        if v == "evolucion-por-trimestre":
            if parte is not None:
                parte["parte"] = "trimestre_anno"
                parte["nueva_columna"] = "trimestre"
            if agrupar is not None and agrupar.get("agrupar"):
                agrupar["agrupar"] = [
                    "trimestre" if c in ("mes", "trimestre") else c for c in agrupar["agrupar"]
                ]
        elif v in {"evolucion-mes-a-mes", "comparar-mes-anterior"}:
            if parte is not None:
                parte["parte"] = "mes_anno"
                parte["nueva_columna"] = "mes"
            if agrupar is not None and agrupar.get("agrupar"):
                agrupar["agrupar"] = [
                    "mes" if c in ("mes", "trimestre") else c for c in agrupar["agrupar"]
                ]
            if v == "comparar-mes-anterior" and agrupar is not None:
                # Variación contra el mes anterior sobre la primera
                # medida propia de la plantilla.
                medidas = agrupar.get("medidas") or []
                campo = medidas[0]["nombre"] if medidas else columna_de(("numero", "entero"))
                grupo = [c for c in (agrupar.get("agrupar") or []) if c != "mes"]
                anadir_paso(
                    "acumulado_media_movil",
                    "Comparar con el mes anterior",
                    {
                        "columnas_grupo": grupo,
                        "columna_fecha": "mes",
                        "columna_valor": campo,
                        "ventana_tipo": "filas",
                        "ventana_n": 2,
                    },
                )
    elif base_id == "gen-comparar-dos-archivos":
        p = params("historico_cambios")
        if p is not None:
            if v == "altas-y-bajas":
                p["si_desaparece"] = "cerrar"
            elif v == "solo-cambios-de-valor":
                p["si_desaparece"] = "mantener"
                anadir_paso(
                    "filtrar",
                    "Solo cambios de valor",
                    {
                        "condiciones": [
                            {"columna": "cambios", "operador": "distinto", "valor": "alta"},
                            {
                                "columna": "cambios",
                                "operador": "distinto",
                                "valor": "vuelve a aparecer",
                            },
                        ],
                        "conjuncion": "todas",
                    },
                )
            else:
                p["si_desaparece"] = "mantener"
    elif base_id == "gen-acumulado-media-movil":
        p = params("acumulado_media_movil")
        if p is not None:
            # La acción calcula acumulado y media; la variante decide
            # qué columnas se quedan al final.
            if v == "acumulado":
                p["ventana_n"] = 1
            elif v == "media-movil":
                p["ventana_n"] = 3
                anadir_paso(
                    "eliminar_columna",
                    "Quedarse con la media móvil",
                    {"columnas": [f"acumulado de {p.get('columna_valor') or 'importe'}"]},
                )
            elif v == "acumulado-y-media":
                p["ventana_n"] = 3
    elif base_id == "gen-ultima-fila-grupo":
        p = params("ultima_fila_grupo")
        if p is not None:
            p["modo"] = "ultima" if v == "ultima-de-cada-grupo" else "primera"
    elif base_id == "gen-ranking-n-primeros":
        p = params("ordenar")
        if v == "primeros-tal-cual":
            quitar("ordenar")
        elif p is not None:
            p["direccion"] = "descendente" if v == "mayores-primero" else "ascendente"
    elif base_id == "gen-columna-calculada":
        paso = paso_de("calculadora")
        numero = columna_de(("numero", "entero"))
        if paso is not None:
            if v == "segun-condicion":
                reemplazar(
                    paso,
                    "columna_segun_condicion",
                    "Columna según condición",
                    {
                        "nueva_columna": "segun_condicion",
                        "reglas": [
                            {
                                "columna": numero,
                                "operador": "mayor",
                                "valor": "0",
                                "resultado": "positivo",
                            }
                        ],
                        "valor_defecto": "cero o negativo",
                    },
                )
            elif v == "redondear-o-unidades":
                reemplazar(
                    paso,
                    "redondear",
                    "Redondear",
                    {"columnas": [numero], "decimales": 2},
                )
            else:
                paso["parametros"] = {
                    "nombre_nueva": f"{numero}_con_iva",
                    "expresion": f"[{numero}] * 1.21",
                }
    elif base_id == "sec-ratio-rendimiento":
        paso = paso_de("calculadora")
        numeros = [nombre for nombre, tipo in columnas_huecos if tipo in ("numero", "entero")]
        if paso is not None and len(numeros) >= 2:
            numerador, denominador = numeros[0], numeros[1]
            expresion = {
                "coste-por-unidad": f"[{numerador}] / [{denominador}]",
                "margen-por-unidad": f"([{numerador}] - [{denominador}]) / [{denominador}]",
                "rendimiento-porcentual": f"[{numerador}] / [{denominador}] * 100",
            }[v]
            paso["parametros"] = {"nombre_nueva": "ratio", "expresion": expresion}
    elif base_id == "sec-prorrateo-reparto":
        p = params("repartir_total")
        if p is not None:
            if v == "partes-iguales":
                # Peso 1 para todas: reparto a partes iguales de verdad.
                paso_reparto = paso_de("repartir_total")
                if paso_reparto is not None and paso_reparto["entradas"]:
                    plantilla["pasos"].insert(
                        plantilla["pasos"].index(paso_reparto),
                        {
                            "clave": "variante_peso_igual",
                            "accion": "columna_valor_fijo",
                            "nombre": "Peso igual para todas",
                            "parametros": {
                                "nueva_columna": "peso_igual",
                                "valor": "1",
                                "tipo": "numero",
                            },
                            "entradas": list(paso_reparto["entradas"]),
                        },
                    )
                    paso_reparto["entradas"] = ["variante_peso_igual"]
                p["columna_peso"] = "peso_igual"
            else:
                p["columna_peso"] = columna_de(("numero", "entero"), "peso")
    elif base_id == "sec-arqueo-parcial":
        if v == "solo-los-que-no-cuadran":
            anadir_paso(
                "filtrar",
                "Solo los que no cuadran",
                {
                    "columna": "estado del arqueo",
                    "operador": "distinto",
                    "valor": "cuadra",
                },
            )
        elif v == "diferencia-esperado-real":
            numeros = [nombre for nombre, tipo in columnas_huecos if tipo in ("numero", "entero")]
            if len(numeros) >= 2:
                anadir_paso(
                    "calculadora",
                    "Diferencia esperado–real",
                    {
                        "nombre_nueva": "diferencia esperado-real",
                        "expresion": f"[{numeros[1]}] - [{numeros[0]}]",
                    },
                )
        elif v == "cuanto-falta":
            numeros = [nombre for nombre, tipo in columnas_huecos if tipo in ("numero", "entero")]
            if len(numeros) >= 2:
                anadir_paso(
                    "calculadora",
                    "Cuánto falta",
                    {
                        "nombre_nueva": "cuanto_falta",
                        "expresion": f"[{numeros[0]}] - [{numeros[1]}]",
                    },
                )
    elif base_id == "sec-vencimientos-proximos":
        p = params("vencimientos_caducidades")
        if p is not None:
            if v == "orden-urgencia":
                p["ordenar_urgencia"] = True
                p["umbral_urgente"] = 7
                p["umbral_proximo"] = 30
            elif v == "solo-vencidos":
                p["ordenar_urgencia"] = True
                anadir_paso(
                    "filtrar",
                    "Solo vencidos",
                    {
                        "columna": "estado del vencimiento",
                        "operador": "igual",
                        "valor": "vencido",
                    },
                )
            elif v == "proximos-a-vencer":
                p["ordenar_urgencia"] = True
                p["umbral_proximo"] = 30
                anadir_paso(
                    "filtrar",
                    "Próximos a vencer",
                    {
                        "condiciones": [
                            {
                                "columna": "estado del vencimiento",
                                "operador": "igual",
                                "valor": "vence muy pronto",
                            },
                            {
                                "columna": "estado del vencimiento",
                                "operador": "igual",
                                "valor": "próximo",
                            },
                        ],
                        "conjuncion": "alguna",
                    },
                )
    elif base_id == "sec-solapes":
        p = params("detectar_solapes")
        if p is not None:
            p["modo"] = "todas" if v == "marcar-solapes" else "solo_conflictos"
    elif base_id == "gen-consumo-entre-lecturas":
        p = params("consumo_entre_lecturas")
        if p is not None:
            p["si_baja"] = {
                "consumo-normal": "error",
                "contador-cambiado": "reinicio",
                "contador-dio-la-vuelta": "vuelta",
            }[v]
    elif base_id == "sec-reponer-fabricar":
        if v == "que-fabricar-o-comprar":
            anadir_paso(
                "columna_valor_fijo",
                "Qué fabricar o comprar",
                {"nueva_columna": "decision", "valor": "fabricar o comprar"},
            )
        elif v == "coste-de-receta":
            numeros = [nombre for nombre, tipo in columnas_huecos if tipo in ("numero", "entero")]
            if len(numeros) >= 2:
                anadir_paso(
                    "calculadora",
                    "Coste de la receta",
                    {
                        "nombre_nueva": "coste_receta",
                        "expresion": f"[{numeros[0]}] * [{numeros[1]}]",
                    },
                )
        elif v == "que-reponer" and paso_de("filtrar") is None:
            # En la sectorial de food cost no hay stock: «qué reponer»
            # son los platos cuyo coste se dispara, con su columna.
            anadir_paso(
                "columna_segun_condicion",
                "Qué reponer o revisar",
                {
                    "nueva_columna": "revisar",
                    "reglas": [
                        {
                            "columna": ((params("agrupar_resumir") or {}).get("medidas") or [{}])[
                                0
                            ].get("nombre")
                            or columna_de(("numero", "entero")),
                            "operador": "mayor",
                            "valor": "0",
                            "resultado": "revisar",
                        }
                    ],
                    "valor_defecto": "correcto",
                },
            )
    elif base_id == "gen-girar-tabla":
        paso = paso_de("columnas_a_filas") or paso_de("filas_a_columnas")
        if paso is not None:
            if v == "filas-a-columnas":
                texto = columna_de(("texto",))
                numeros = [
                    nombre for nombre, tipo in columnas_huecos if tipo in ("numero", "entero")
                ]
                reemplazar(
                    paso,
                    "filas_a_columnas",
                    "Filas a columnas",
                    {
                        "agrupar": [texto],
                        "columna_clave": numeros[0] if numeros else texto,
                        "columna_valor": numeros[1] if len(numeros) > 1 else texto,
                        "medida": "sumar",
                    },
                )
            else:
                numeros = [
                    nombre for nombre, tipo in columnas_huecos if tipo in ("numero", "entero")
                ]
                reemplazar(
                    paso,
                    "columnas_a_filas",
                    "Columnas a filas",
                    {
                        "columnas": numeros,
                        "nombre_concepto": "mes",
                        "nombre_valor": "importe",
                    },
                )
    elif base_id == "gen-partir-unir-texto":
        paso = paso_de("dividir_columna") or paso_de("unir_columnas") or paso_de("parte_texto")
        texto = columna_de(("texto", "email"))
        if paso is not None:
            if v == "unir-columnas":
                otra = next(
                    (
                        nombre
                        for nombre, tipo in columnas_huecos
                        if nombre != texto and tipo in ("texto", "email")
                    ),
                    texto,
                )
                reemplazar(
                    paso,
                    "unir_columnas",
                    "Unir columnas",
                    {
                        "columnas": [texto, otra],
                        "separador": " ",
                        "nueva_columna": f"{texto}_completa",
                    },
                )
            elif v == "quedarse-con-parte":
                reemplazar(
                    paso,
                    "parte_texto",
                    "Quedarse con una parte",
                    {
                        "columna": texto,
                        "modo": "antes_de",
                        "separador": " ",
                        "nueva_columna": f"parte_de_{texto}",
                    },
                )
            else:
                reemplazar(
                    paso,
                    "dividir_columna",
                    "Partir una columna",
                    {
                        "columna": texto,
                        "separador": " ",
                        "nueva_columna_1": "nombre",
                        "nueva_columna_2": "apellidos",
                    },
                )
    elif base_id == "gen-calcular-fechas":
        paso = paso_de("calcular_fechas") or paso_de("sacar_parte_fecha")
        fecha = columna_de(("fecha", "fecha_hora"), "fecha")
        if paso is not None:
            if v == "dias-entre-fechas":
                reemplazar(
                    paso,
                    "calcular_fechas",
                    "Días entre fechas",
                    {
                        "columna": fecha,
                        "operacion": "dias_hasta_hoy",
                        "nueva_columna": "dias_desde",
                    },
                )
            elif v == "parte-de-la-fecha":
                reemplazar(
                    paso,
                    "sacar_parte_fecha",
                    "Sacar parte de la fecha",
                    {"columna": fecha, "parte": "mes_anno", "nueva_columna": "mes"},
                )
            else:
                reemplazar(
                    paso,
                    "calcular_fechas",
                    "Sumar o restar días",
                    {
                        "columna": fecha,
                        "operacion": "sumar_dias",
                        "cantidad": 30,
                        "nueva_columna": f"{fecha}_mas_30",
                    },
                )
    elif base_id == "sec-mes-nuevo-repetir":
        if v == "ver-que-cambio-al-repetir":
            texto = columna_de(("texto",))
            fecha = columna_de(("fecha", "fecha_hora"), "fecha")
            numero = columna_de(("numero", "entero"))
            resumen = paso_de("agrupar_resumir")
            if resumen is not None and resumen["entradas"]:
                plantilla["pasos"].insert(
                    plantilla["pasos"].index(resumen),
                    {
                        "clave": "variante_historico",
                        "accion": "historico_cambios",
                        "nombre": "Ver qué cambió al repetir",
                        "parametros": {
                            "columnas_clave": [texto],
                            "columnas_vigilar": [numero],
                            "columna_fecha": fecha,
                            "si_desaparece": "cerrar",
                        },
                        "entradas": list(resumen["entradas"]),
                    },
                )
                resumen["entradas"] = ["variante_historico"]
            else:
                anadir_paso(
                    "columna_valor_fijo",
                    "Ver qué cambió al repetir",
                    {"nueva_columna": "cambio", "valor": "revisar"},
                )
        elif v == "repetir-con-archivo-nuevo":
            anadir_paso(
                "columna_valor_fijo",
                "Archivo nuevo repetido",
                {"nueva_columna": "periodo", "valor": "nuevo"},
            )
    elif base_id == "sec-informe-direccion":
        # El informe preparado cambia con la variante: gráfico agrupa
        # y suma, texto cuenta filas, dashboard deja la media viva.
        informe = plantilla.get("informe")
        if isinstance(informe, dict):
            if v == "informe-en-texto":
                informe["nombre"] = "Informe en texto con cifras"
                informe["medida"] = "contar"
                informe["campo_medida"] = None
            elif v == "dashboard-que-se-refresca":
                informe["nombre"] = "Dashboard que se refresca"
                informe["medida"] = "media"
            else:
                informe["nombre"] = "Informe con gráfico"
                informe["medida"] = "sumar"
    elif base_id == "gen-descriptivos-frecuencias":
        p = params("agrupar_resumir")
        if p is not None:
            grupo = (p.get("agrupar") or [columna_de(("texto",))])[0]
            numero = columna_de(("numero", "entero"))
            if v == "cuantos-de-cada-valor":
                p["agrupar"] = [grupo]
                p["medidas"] = [
                    {"campo": None, "medida": "contar", "nombre": "cuantos"},
                    {"campo": numero, "medida": "porcentaje_total", "nombre": "porcentaje"},
                ]
            elif v == "valores-raros":
                p["agrupar"] = [grupo]
                p["medidas"] = [
                    {"campo": numero, "medida": "media", "nombre": "media"},
                    {"campo": numero, "medida": "percentil_75", "nombre": "percentil_75"},
                    {"campo": numero, "medida": "maximo", "nombre": "maximo"},
                ]
            else:
                p["agrupar"] = [grupo]
                p["medidas"] = [
                    {"campo": numero, "medida": "media", "nombre": "media"},
                    {"campo": numero, "medida": "mediana", "nombre": "mediana"},
                ]
    elif base_id == "gen-estadistica-comparada":
        # La pieza del banco cambia con la variante (ver
        # _crear_banco_plantilla); el flujo deja la base que esa
        # pieza necesita, con las columnas del hueco.
        p = params("agrupar_resumir")
        if p is not None:
            grupo = (p.get("agrupar") or [columna_de(("texto",))])[0]
            numero = columna_de(("numero", "entero"))
            if v == "dependen-dos-categorias":
                p["agrupar"] = [grupo]
                p["medidas"] = [{"campo": None, "medida": "contar", "nombre": "cuantos"}]
            elif v == "se-relacionan-dos-cantidades":
                p["agrupar"] = [grupo]
                p["medidas"] = [
                    {"campo": numero, "medida": "media", "nombre": "media"},
                    {"campo": numero, "medida": "contar", "nombre": "filas"},
                ]
            elif v == "cuanto-influye-una-en-otra":
                p["agrupar"] = [grupo]
                p["medidas"] = [
                    {"campo": numero, "medida": "sumar", "nombre": "total"},
                    {"campo": numero, "medida": "media", "nombre": "media"},
                ]
            else:
                p["agrupar"] = [grupo]
                p["medidas"] = [{"campo": numero, "medida": "media", "nombre": "media"}]
    # El informe preparado sigue a la variante: apunta a columnas que
    # la salida de esa variante sí trae, no a las de la preseleccionada.
    _informe_variante = {
        ("sec-apilar-archivos", "apilar-sin-origen"): (
            "Importe por entidad",
            ["entidad"],
            "sumar",
            "importe",
        ),
        ("sec-serie-temporal", "evolucion-por-trimestre"): (
            "Importe por trimestre",
            ["trimestre"],
            "sumar",
            "importe_total",
        ),
        ("gen-columna-calculada", "segun-condicion"): (
            "Total según condición por entidad",
            ["entidad"],
            "sumar",
            "segun_condicion",
        ),
        ("gen-columna-calculada", "redondear-o-unidades"): (
            "Importe por entidad",
            ["entidad"],
            "sumar",
            "importe",
        ),
        ("sec-solapes", "solo-parejas-que-se-pisan"): (
            "Solapes por entidad",
            ["entidad"],
            "contar",
            None,
        ),
        ("gen-girar-tabla", "filas-a-columnas"): ("Filas por entidad", ["entidad"], "contar", None),
        ("gen-partir-unir-texto", "unir-columnas"): (
            "Importe por entidad completa",
            ["entidad_completa"],
            "sumar",
            "importe",
        ),
        ("gen-partir-unir-texto", "quedarse-con-parte"): (
            "Importe por parte",
            ["parte_de_entidad"],
            "sumar",
            "importe",
        ),
        ("gen-hacer-grafico", "informe-en-texto"): (
            "Informe en texto con cifras",
            ["grupo"],
            "sumar",
            "importe_total",
        ),
        ("gen-hacer-grafico", "dashboard-que-se-refresca"): (
            "Dashboard que se refresca",
            ["grupo"],
            "sumar",
            "importe_total",
        ),
        ("gen-descriptivos-frecuencias", "cuantos-de-cada-valor"): (
            "Cuántos por grupo",
            ["grupo"],
            "sumar",
            "cuantos",
        ),
        ("gen-estadistica-comparada", "dependen-dos-categorias"): (
            "Cuántos por grupo",
            ["grupo"],
            "sumar",
            "cuantos",
        ),
        ("consolidar-sedes-analista", "apilar-sin-origen"): (
            "Importe por mes",
            ["mes"],
            "sumar",
            "importe_total",
        ),
    }.get((plantilla["id"], v)) or {
        ("sec-apilar-archivos", "apilar-sin-origen"): (
            "Importe por entidad",
            ["entidad"],
            "sumar",
            "importe",
        ),
    }.get((base_id, v))
    if _informe_variante and plantilla.get("informe"):
        nombre_i, agrupar_i, medida_i, campo_i = _informe_variante
        plantilla["informe"].update(
            nombre=nombre_i, agrupar=agrupar_i, medida=medida_i, campo_medida=campo_i
        )
    # Ajuste aparte: columnas finales (compatible con cualquier variante).
    columnas: list[str] = []
    if isinstance(ajuste, (list, tuple)):
        if not all(isinstance(c, str) for c in ajuste):
            raise ValueError(
                "Las columnas finales deben ser nombres de columna escritos, separados por comas."
            )
        columnas = [c.strip() for c in ajuste if c.strip()]
    elif isinstance(ajuste, str) and ajuste.strip():
        columnas = [c.strip() for c in ajuste.split(",") if c.strip()]
    elif isinstance(ajuste, dict):
        crudas = ajuste.get("columnas", [])
        if not isinstance(crudas, (list, tuple)) or not all(isinstance(c, str) for c in crudas):
            raise ValueError(
                "Las columnas finales deben ser nombres de columna escritos, separados por comas."
            )
        columnas = [c.strip() for c in crudas if c.strip()]
    elif ajuste is not None:
        raise ValueError(
            "Las columnas finales deben ser nombres de columna escritos, separados por comas."
        )
    nota = nota_declarada
    if ajuste not in (None, "", [], {}) and not columnas:
        raise ValueError(
            "Has pedido elegir columnas finales pero no has escrito "
            "ninguna. Escribe al menos una; no se ha creado nada."
        )
    if len(set(columnas)) != len(columnas):
        raise ValueError(
            "Las columnas finales están repetidas. Deja cada una una "
            "sola vez; no se ha creado nada."
        )
    if columnas:
        # Validar contra lo que el flujo produce: huecos, medidas y
        # columnas nuevas de los pasos. Una columna inventada no
        # crea un proyecto que rompe al ejecutar.
        conocidas = {nombre for nombre, _tipo in columnas_huecos}
        for paso in plantilla["pasos"]:
            parametros = paso.get("parametros") or {}
            for clave in (
                "nueva_columna",
                "nombre_nueva",
                "nueva_columna_1",
                "nueva_columna_2",
                "nombre_concepto",
                "nombre_valor",
            ):
                if isinstance(parametros.get(clave), str):
                    conocidas.add(parametros[clave])
            for medida in parametros.get("medidas") or []:
                if isinstance(medida, dict) and medida.get("nombre"):
                    conocidas.add(str(medida["nombre"]))
            for asignacion in parametros.get("asignaciones") or []:
                if isinstance(asignacion, dict) and asignacion.get("campo_receptor"):
                    conocidas.add(str(asignacion["campo_receptor"]))
            if paso["accion"] == "agrupar_resumir":
                conocidas.update(parametros.get("agrupar") or [])
        desconocidas = [c for c in columnas if c not in conocidas]
        if desconocidas:
            raise ValueError(
                "Esas columnas finales no salen de esta plantilla: "
                + ", ".join(desconocidas)
                + ". Elige columnas de las que trae el flujo; no se ha creado nada."
            )
        clave = "elegir_columnas_finales"
        plantilla["pasos"].append(
            {
                "clave": clave,
                "accion": "seleccionar_renombrar",
                "nombre": "Elegir columnas finales",
                "parametros": {"columnas": [{"origen": c, "destino": c} for c in columnas]},
                "entradas": [plantilla["salida"]["entrada"]],
            }
        )
        plantilla["salida"]["entrada"] = clave
        if plantilla.get("informe"):
            informe = plantilla["informe"]
            agrupar = [c for c in informe["agrupar"] if c in columnas] or columnas[:1]
            campo = informe.get("campo_medida")
            if campo not in columnas:
                resto = [c for c in columnas if c not in agrupar]
                if resto:
                    informe["medida"] = "sumar"
                    campo = resto[0]
                else:
                    informe["medida"] = "contar"
                    campo = None
            informe["agrupar"] = agrupar
            informe["campo_medida"] = campo
        nota = (
            (nota + " " if nota else "") + "Columnas finales elegidas: " + ", ".join(columnas) + "."
        )
    return nota


def _validar_respuestas_contextualizada(plantilla: dict, respuestas) -> dict:
    """Respuestas del asistente de preguntas, validadas en llano.

    Solo las contextualizadas tienen preguntas; responder a una
    plantilla sin preguntas o a una pregunta que no existe es un
    error claro, nunca se ignora en silencio. Vacío = sin responder
    (saltar preguntas crea el proyecto igual, sin castigo).
    """
    if respuestas is None:
        return {}
    if not isinstance(respuestas, dict):
        raise ValueError("Las respuestas a las preguntas deben venir como un diccionario.")
    limpias: dict = {}
    for clave, valor in respuestas.items():
        if valor is None or (isinstance(valor, str) and not valor.strip()):
            continue
        limpias[clave] = valor
    if not limpias:
        return {}
    if not plantilla.get("contextualizada"):
        raise ValueError(
            "Esta plantilla no tiene preguntas simples: no se pueden "
            "aplicar respuestas. Créala sin respuestas."
        )
    preguntas = {p["id"]: p for p in plantilla.get("preguntas") or []}
    desconocidas = [c for c in limpias if c not in preguntas]
    if desconocidas:
        raise ValueError(
            "Esas preguntas no son de esta plantilla: "
            + ", ".join(str(c) for c in desconocidas)
            + ". No se ha creado nada."
        )
    patron = plantilla.get("patron")
    salida: dict = {}
    for pregunta_id, valor in limpias.items():
        pregunta = preguntas[pregunta_id]
        tipo = pregunta["tipo"]
        if isinstance(valor, bool):
            raise ValueError(f"La respuesta a «{pregunta['texto']}» no se entiende.")
        if tipo == "opcion":
            texto = str(valor).strip()
            if texto not in pregunta["opciones"]:
                raise ValueError(
                    "Elige una de las opciones de «"
                    + pregunta["texto"]
                    + "»: "
                    + " o ".join(pregunta["opciones"])
                    + ". No se ha creado nada."
                )
            salida[pregunta_id] = texto
        elif tipo == "numero":
            try:
                numero = int(str(valor).strip())
            except ValueError:
                raise ValueError(
                    f"«{pregunta['texto']}» necesita un número entero. No se ha creado nada."
                ) from None
            limite = 365 if patron == "vencimientos" else 1000
            if not 1 <= numero <= limite:
                raise ValueError(
                    f"«{pregunta['texto']}» debe estar entre 1 y {limite}. No se ha creado nada."
                )
            salida[pregunta_id] = numero
        elif tipo == "archivo":
            texto = str(valor).strip()
            if len(texto) > 120 or any(c in texto for c in "/\\"):
                raise ValueError(
                    "Escribe solo el nombre del archivo (sin carpetas), "
                    "tal como se llama. No se ha creado nada."
                )
            salida[pregunta_id] = texto
        elif patron == "desdinamizar" and pregunta_id == "columna-clave":
            nombres = [n.strip() for n in str(valor).split(",") if n.strip()]
            if not nombres:
                raise ValueError(
                    "Escribe al menos una columna que pasar a filas, "
                    "separadas por comas. No se ha creado nada."
                )
            if len({n.casefold() for n in nombres}) != len(nombres):
                raise ValueError(
                    "Las columnas que pasan a filas están repetidas. "
                    "Deja cada una una sola vez; no se ha creado nada."
                )
            for nombre in nombres:
                if len(nombre) > 80 or any(c in nombre for c in "[]"):
                    raise ValueError(
                        f"«{nombre}» no vale como nombre de columna. No se ha creado nada."
                    )
                if nombre.casefold() == "entidad":
                    raise ValueError(
                        "La columna que identifica cada fila no pasa a "
                        "filas: escribe las columnas de valores (por "
                        "ejemplo, los meses). No se ha creado nada."
                    )
            salida[pregunta_id] = nombres
        else:  # columna
            texto = str(valor).strip()
            if len(texto) > 80 or any(c in texto for c in "[],"):
                raise ValueError(
                    "Escribe el nombre de una sola columna, tal cual "
                    "viene en tu archivo. No se ha creado nada."
                )
            salida[pregunta_id] = texto
    return salida


def _renombrar_columna_plantilla(plantilla: dict, viejo: str, nuevo: str) -> None:
    """Renombra una columna esperada en huecos, pasos e informe."""
    if viejo == nuevo:
        return
    existentes = {nombre for fuente in plantilla["fuentes"] for nombre, _tipo in fuente["columnas"]}
    if nuevo in existentes:
        raise ValueError(
            f"Ya hay una columna esperada llamada «{nuevo}» en esta "
            "plantilla. Elige el nombre tal cual viene en tu archivo; "
            "no se ha creado nada."
        )

    def transformar(valor):
        if isinstance(valor, str):
            if valor == viejo:
                return nuevo
            return valor.replace(f"[{viejo}]", f"[{nuevo}]")
        if isinstance(valor, list):
            return [transformar(v) for v in valor]
        if isinstance(valor, dict):
            return {c: transformar(v) for c, v in valor.items()}
        return valor

    for fuente in plantilla["fuentes"]:
        fuente["columnas"] = [
            (nuevo if nombre == viejo else nombre, tipo) for nombre, tipo in fuente["columnas"]
        ]
    for paso in plantilla["pasos"]:
        paso["parametros"] = transformar(paso["parametros"])
    if plantilla.get("informe"):
        plantilla["informe"] = transformar(plantilla["informe"])


def _aplicar_respuestas_contextualizada(plantilla: dict, respuestas: dict) -> list[str]:
    """Aplica las respuestas sobre el flujo ya montado con su variante.

    Cada respuesta cambia algo real: el archivo queda anotado en su
    hueco (se suelta después en Llegada), las columnas renombran la
    columna esperada y los pasos que la usan, el número ajusta su
    paso (días de aviso o cuántos en la lista) y el periodo queda
    anotado en la descripción del proyecto. Devuelve notas llanas
    de lo aplicado, para la actividad y la guía.
    """
    from etlmaster.registro_tareas import OBJETIVO_PREGUNTA_POR_PATRON

    patron = plantilla.get("patron")
    objetivos = OBJETIVO_PREGUNTA_POR_PATRON.get(patron, {})
    notas: list[str] = []
    for pregunta_id in ("columna-clave", "columna-medida"):
        if pregunta_id not in respuestas:
            continue
        valor = respuestas[pregunta_id]
        if patron == "desdinamizar" and pregunta_id == "columna-clave":
            nombres = list(valor)
            fuente = plantilla["fuentes"][0]
            identifica = fuente["columnas"][0]
            fuente["columnas"] = [identifica, *[(n, "numero") for n in nombres]]
            paso = _paso_accion(plantilla, "columnas_a_filas")
            if paso is not None:
                paso["parametros"]["columnas"] = nombres
            notas.append("columnas que pasan a filas: " + ", ".join(nombres))
        elif isinstance(valor, int):
            if patron == "vencimientos":
                paso = _paso_accion(plantilla, "vencimientos_caducidades")
                if paso is not None:
                    paso["parametros"]["umbral_proximo"] = valor
                    if int(paso["parametros"].get("umbral_urgente") or 7) > valor:
                        paso["parametros"]["umbral_urgente"] = valor
                notas.append(f"aviso de vencimiento desde {valor} días antes")
            elif patron == "ranking":
                paso = _paso_accion(plantilla, "tomar_muestra")
                if paso is not None:
                    paso["parametros"]["cantidad"] = valor
                notas.append(f"lista de primeros: {valor}")
        else:
            viejo = objetivos[pregunta_id]
            _renombrar_columna_plantilla(plantilla, viejo, valor)
            if patron == "apilar" and pregunta_id == "columna-clave":
                paso = _paso_accion(plantilla, "apilar")
                if paso is not None:
                    paso["parametros"]["nombre_columna_origen"] = valor
                    paso["parametros"]["columna_origen"] = True
            if patron == "deduplicar" and pregunta_id == "columna-clave":
                paso = _paso_accion(plantilla, "quitar_duplicados")
                if paso is not None:
                    paso["parametros"]["columnas"] = [valor]
            notas.append(f"columna «{valor}» en vez de «{viejo}»")
    if "archivo" in respuestas:
        plantilla["fuentes"][0]["nombre"] = respuestas["archivo"]
        notas.append(
            f"archivo anotado en su hueco: «{respuestas['archivo']}» "
            "(suéltalo en Llegada para cargar sus datos)"
        )
    if "periodo" in respuestas:
        plantilla["descripcion"] = (
            plantilla["descripcion"].rstrip()
            + f" Ritmo anotado al crearla: {respuestas['periodo']} "
            "(no programa nada solo)."
        )
        notas.append(f"ritmo anotado: {respuestas['periodo']}")
    if "apartar-errores" in respuestas:
        notas.append(
            "filas que no cumplan: apartadas para revisarlas"
            if respuestas["apartar-errores"].startswith("sí")
            else "filas que no cumplan: dentro, marcadas"
        )
    # Huecos al día con los nombres ya renombrados.
    profesion = (plantilla.get("tipos_negocio") or ["tu sector"])[0]
    for indice, fuente in enumerate(plantilla["fuentes"]):
        columnas = ", ".join(nombre for nombre, _tipo in fuente["columnas"])
        if indice == 0 and "archivo" in respuestas:
            fuente["hueco"] = (
                f"Suelta aquí «{respuestas['archivo']}» — CSV o Excel "
                f"con {columnas}. Aún sin cargar"
            )
        else:
            fuente["hueco"] = (
                f"Suelta aquí tu archivo de {profesion} para "
                f"«{plantilla['nombre']}» — CSV o Excel con {columnas}. "
                "Aún sin cargar"
            )
    return notas


def _filas_ejemplo_plantilla(columnas) -> list[dict]:
    """Filas ficticias coherentes para partir con un ejemplo.

    El mismo nombre de columna recibe los mismos valores en cada
    fuente, para que un cruce por esa columna empareje de verdad.
    """
    muestras = {
        "texto": ["Alfa", "Bravo", "Charlie", "Delta", "Eco", "Faro"],
        "entero": [1, 2, 3, 4, 5, 6],
        "numero": [120.5, 85.0, 240.75, 60.0, 310.2, 45.9],
        "porcentaje": [10.0, 20.0, 15.5, 5.0, 30.0, 12.5],
        "fecha": [
            "2026-01-05",
            "2026-01-12",
            "2026-02-03",
            "2026-02-18",
            "2026-03-02",
            "2026-03-15",
        ],
        "fecha_hora": [
            "2026-01-05T09:30:00",
            "2026-01-12T10:00:00",
            "2026-02-03T11:15:00",
            "2026-02-18T12:00:00",
            "2026-03-02T09:00:00",
            "2026-03-15T13:45:00",
        ],
        "hora": ["09:30", "10:00", "11:15", "12:00", "13:45", "16:20"],
        "si_no": [True, False, True, True, False, True],
        "email": [
            "ana@ejemplo.es",
            "luis@ejemplo.es",
            "marta@ejemplo.es",
            "pablo@ejemplo.es",
            "lucia@ejemplo.es",
            "diego@ejemplo.es",
        ],
        "url": ["https://ejemplo.es"] * 6,
        "duracion": [30, 45, 60, 90, 15, 120],
    }
    filas = []
    for indice in range(6):
        fila = {}
        for columna in columnas:
            nombre = columna.nombre.casefold()
            if any(clave in nombre for clave in ("cliente", "nombre", "proveedor")):
                fila[columna.nombre] = muestras["texto"][indice]
            elif any(clave in nombre for clave in ("importe", "precio", "total", "coste", "venta")):
                fila[columna.nombre] = muestras["numero"][indice]
            elif "fecha" in nombre:
                fila[columna.nombre] = muestras["fecha"][indice]
            elif any(clave in nombre for clave in ("cantidad", "unidades", "stock")):
                fila[columna.nombre] = muestras["entero"][indice]
            else:
                valores = muestras.get(columna.tipo, muestras["texto"])
                fila[columna.nombre] = valores[indice]
        filas.append(fila)
    return filas


def _crear_banco_plantilla(
    servicio, proyecto_id: str, salida, plantilla: dict, variante_id: str
) -> None:
    """Banco preparado para plantillas de análisis/informe, sin datos.

    Elegir tabla (la salida) + pieza según variante; nada se ejecuta al
    crear y sin R la pieza de contraste queda en espera, con el enlace
    oficial de la última versión de R y «Comprobar R» (sin instalación
    automática). El resto de plantillas no fuerza banco.
    """
    base = plantilla["id"]
    pieza_tipo = None
    parametros: dict = {}
    if base == "gen-descriptivos-frecuencias":
        pieza_tipo = "frecuencias" if variante_id == "cuantos-de-cada-valor" else "descriptivos"
        parametros = (
            {"columna_valor": "media"} if pieza_tipo == "descriptivos" else {"columna": "grupo"}
        )
    elif base == "gen-estadistica-comparada":
        pieza_tipo = {
            "comparar-dos-grupos": "comparar_grupos",
            "dependen-dos-categorias": "contingencia",
            "se-relacionan-dos-cantidades": "correlacion",
            "cuanto-influye-una-en-otra": "regresion",
        }[variante_id]
        parametros = {
            "comparar_grupos": {"columna_valor": "media", "columna_grupo": "grupo"},
            "contingencia": {"columna_filas": "grupo", "columna_columnas": "cuantos"},
            "correlacion": {"columna_x": "total", "columna_y": "media"},
            "regresion": {"columna_respuesta": "media", "columnas_predictoras": ["total"]},
        }[pieza_tipo]
    elif base == "gen-hacer-grafico" and variante_id == "informe-en-texto":
        # «En texto» no deja una pieza Gráfico preparada: resume cifras.
        pieza_tipo = "agrupar_resumir"
        parametros = {
            "agrupar_campos": ["grupo"],
            "medida": "sumar",
            "campo_medida": "importe_total",
        }
    elif base == "gen-hacer-grafico":
        pieza_tipo = "grafico"
        parametros = {
            "tipo_grafico": "barras",
            "columna_x": "grupo",
            "columna_y": "importe_total",
        }
    elif base in {"sec-informe-direccion", "sec-serie-temporal"}:
        pieza_tipo = "agrupar_resumir"
        parametros = {
            "agrupar_campos": ["entidad"],
            "medida": "sumar",
            "campo_medida": "importe_total",
        }
    if pieza_tipo is None:
        return
    elegir = PiezaBanco(
        id=_nuevo_id(),
        proyecto_id=proyecto_id,
        tipo="elegir_tabla",
        nombre=salida.nombre,
        parametros={"salida_id": salida.id},
        x=40.0,
        y=40.0,
    )
    pieza = PiezaBanco(
        id=_nuevo_id(),
        proyecto_id=proyecto_id,
        tipo=pieza_tipo,
        nombre=banco_mod.pieza_catalogo(pieza_tipo)["titulo"],
        parametros=parametros,
        x=340.0,
        y=40.0,
    )
    cable = CableBanco(
        id=_nuevo_id(),
        proyecto_id=proyecto_id,
        origen_id=elegir.id,
        destino_id=pieza.id,
        puerto_origen="tabla",
        puerto_destino="tabla",
    )
    servicio.repo.guardar_banco(proyecto_id, [elegir, pieza], [cable])


def _marcar_cuarentena(parametros: dict, codigo: str) -> dict:
    """Marca código importado sin aprobar, por huella exacta SHA-256."""
    if not codigo or not codigo.strip():
        return parametros
    salida = dict(parametros)
    salida["codigo_importado_sin_aprobar"] = True
    salida["huella_codigo_importado"] = huella_codigo(codigo)
    salida["huellas_codigo_aprobadas"] = []
    return salida


# F4 G5 (D3 A): foto histórica del panel. Retención de 13 meses de
# calendario desde la toma (automáticas y manuales por igual) y
# límites acotados y declarados, también en servidor: cuántas fotos
# por panel y cuánto puede pesar cada una. La foto guarda agregados,
# nunca las filas de detalle: su tamaño no crece con la salida.
RETENCION_MESES_FOTO_PANEL = 13
MAX_FOTOS_PANEL = 200
MAX_BYTES_FOTO_PANEL = 2_000_000
_MAX_ELEMENTOS_AGREGADO_FOTO = 500


def _sumar_meses(fecha: datetime, meses: int) -> datetime:
    """Fecha desplazada meses de calendario, día acotado al mes destino."""
    total = (fecha.year * 12 + fecha.month - 1) + meses
    ano, mes = divmod(total, 12)
    mes += 1
    ultimo_dia = 31 if mes == 12 else (
        datetime(ano, mes + 1, 1) - timedelta(days=1)).day
    return fecha.replace(year=ano, month=mes, day=min(fecha.day, ultimo_dia))


def _jsonable_foto(valor: Any) -> Any:
    """Valor listo para guardar en la foto: JSON sin tipos exóticos."""
    if isinstance(valor, dict):
        return {str(clave): _jsonable_foto(item) for clave, item in valor.items()}
    if isinstance(valor, list | tuple):
        return [_jsonable_foto(item) for item in valor]
    if isinstance(valor, datetime | date):
        return valor.isoformat()
    if isinstance(valor, float) and not math.isfinite(valor):
        return None
    if valor is None or isinstance(valor, str | int | float | bool):
        return valor
    return str(valor)


def _acotar_agregado_foto(valor: Any) -> tuple[Any, bool]:
    """Agregado de una pieza acotado para la foto, con declaración.

    Fuera las filas de detalle (``filas``/``registros`` a cualquier
    nivel): la foto guarda el agregado/resumen que la pieza enseña,
    no el millón de filas. Las listas largas (series/desgloses) se
    acotan a un máximo declarado. Devuelve (valor, se_acotó_algo).
    """
    if isinstance(valor, dict):
        acotado = False
        salida = {}
        for clave, item in valor.items():
            if clave in ("filas", "registros"):
                acotado = True
                continue
            nuevo, recortado = _acotar_agregado_foto(item)
            salida[clave] = nuevo
            acotado = acotado or recortado
        return salida, acotado
    if isinstance(valor, list):
        acotado = len(valor) > _MAX_ELEMENTOS_AGREGADO_FOTO
        salida = []
        for item in valor[:_MAX_ELEMENTOS_AGREGADO_FOTO]:
            nuevo, recortado = _acotar_agregado_foto(item)
            salida.append(nuevo)
            acotado = acotado or recortado
        return salida, acotado
    return valor, False


def _numero_llano_foto(valor: float, decimales: int = 0) -> str:
    """Número en formato español, como se lee en pantalla."""
    texto = f"{float(valor):,.{decimales}f}"
    return texto.replace(",", "X").replace(".", ",").replace("X", ".")


class Servicio:
    """Servicio de aplicación con repositorio y reloj inyectados."""

    def __init__(
        self,
        repo: Any,
        reloj: Callable[[], datetime] | None = None,
        retencion_cargas: int | None = None,
        motor_r: Any = None,
        extra_parquet: Any = None,
        zona_programar: Any = None,
        datos_dir: str | Path | None = None,
        modo_servidor: bool = False,
    ) -> None:
        """Guarda las dependencias inyectadas.

        Args:
            repo: repositorio que implementa el puerto ``Repositorio``.
            reloj: función que da la fecha y hora actual consciente de zona;
                por defecto, la hora UTC del servidor.
            retencion_cargas: cargas que se conservan por fuente; 0 conserva
                todas. Si no se pasa, se lee de la configuración
                (``ETLMASTER_RETENCION_CARGAS``, 0 por defecto).
            motor_r: motor que implementa el puerto ``MotorR``; si no se
                pasa, el real por ``Rscript`` con la configuración del
                entorno. El dashboard funciona perfecto sin R: solo los
                piezas del banco que contrastan con R lo necesitan.
            extra_parquet: extra opcional Parquet (detección e
                instalación guiada como R); si no se pasa, el real
                con la carpeta de datos de la configuración.
            zona_programar: zona horaria de «6 · Programar»; si no se
                pasa, la del sistema operativo del equipo donde
                corre ETLMaster, detectada en cada uso (0.10.62).
                Solo Programar: las fechas de negocio siguen en
                Europe/Madrid.
            datos_dir: carpeta de datos propia de este servicio. En
                modo servidor es la de la cuenta: token de Google,
                biblioteca de paquetes de R y temporales de R viven
                ahí y no se comparten con otras cuentas. Sin pasarla,
                la de la configuración como siempre.
            modo_servidor: True en el servicio multi-cliente; la
                instalación automática de R y de Parquet queda
                desactivada (solo quien administra el servidor puede
                instalarlos fuera de la aplicación).

        Raises:
            ValueError: si la retención es negativa.
        """
        self.repo = repo
        self.reloj = reloj or (lambda: datetime.now(UTC))
        self._zona_programar_inyectada = zona_programar
        self.datos_dir = Path(datos_dir).expanduser() if datos_dir else None
        self.modo_servidor = modo_servidor
        self.comprobar_cuota_carga = None
        # En modo servidor, el gestor deja aquí cómo revalidar en la
        # base de cuentas que la cuenta sigue activa. El programador
        # lo consulta antes de ejecutar: desactivar la cuenta desde
        # otro proceso (la CLI) no puede parar este hilo, así que sin
        # revalidar seguiría ejecutando sus programaciones.
        self.comprobar_cuenta_activa = None
        if motor_r is None:
            from etlmaster.config import obtener_config
            from etlmaster.r_externo import MotorRscript

            config_r = obtener_config()
            motor_r = MotorRscript(
                rscript_path=config_r.rscript,
                datos_dir=self.datos_dir or config_r.datos_dir or None,
                modo_servidor=modo_servidor,
            )
        self.motor_r = motor_r
        if extra_parquet is None:
            from etlmaster.config import obtener_config
            from etlmaster.extra_parquet import ExtraParquet

            extra_parquet = ExtraParquet(
                datos_dir=self.datos_dir or obtener_config().datos_dir or None
            )
        self.extra_parquet = extra_parquet
        if retencion_cargas is None:
            from etlmaster.config import obtener_config

            retencion_cargas = obtener_config().retencion_cargas
        if retencion_cargas < 0:
            raise ValueError(
                "La retención de cargas no puede ser negativa: "
                "0 conserva todas y N conserva las N más recientes."
            )
        self.retencion_cargas = retencion_cargas
        # Caché por carga: una carga es inmutable (recargar crea otra), así
        # que su tabla en bruto y su aviso de tipos se calculan una vez y
        # se reutilizan en cada ejecución, vista previa y dashboard.
        self._cache_cargas: dict[str, tuple[Tabla, dict]] = {}
        # Caché del panel por carga: las filas preparadas (error, búsqueda,
        # claves de orden) de una carga inmutable se calculan una vez; se
        # calienta al detallar la fuente, que es lo que la interfaz carga
        # antes de que se pidan los datos. Acotada por filas preparadas.
        self._cache_panel: dict[tuple, DatosPanel] = {}
        self._cerrojo = threading.RLock()
        # Ejecución en curso por proyecto: progreso y señal de detención.
        # La operación de ejecutar no depende de la interfaz (costura de
        # la programación automática futura); esto solo la observa.
        self._ejecuciones_en_curso: dict[str, dict] = {}
        # Último fallo en llano de una ejecución en segundo plano (p. ej.
        # disco lleno al guardar): sin esto el hilo moría y la interfaz
        # enseñaba el resumen anterior como si nada (0.9.8).
        self._errores_ejecucion: dict[str, str] = {}
        self._cerrojo_ejecucion = threading.Lock()
        # F4 G4 (D2 A): «Actualizar ahora» en curso por proyecto y
        # último resumen terminado, para que el sondeo del Dashboard
        # lea el final aunque el hilo ya haya acabado. La operación
        # también consta en _ejecuciones_en_curso desde el principio
        # (mismo registro y mismo Detener): así Ejecutar, Programar y
        # las mutaciones de fuentes la respetan sin tocar Programar.
        self._actualizaciones_en_curso: dict[str, dict] = {}
        self._ultima_actualizacion: dict[str, dict] = {}
        # Si la aplicación se cerró ejecutando, no finge seguir: las
        # ejecuciones «ejecutando» quedan detenidas y etiquetadas.
        if hasattr(self.repo, "cerrar_ejecuciones_interrumpidas"):
            self.repo.cerrar_ejecuciones_interrumpidas(self._ahora())
        # Igual con la programación automática (0.10.55): una vez que
        # quedó «en curso» al cerrar se cierra en llano, sin fingir.
        if hasattr(self.repo, "cerrar_ejecuciones_programadas_interrumpidas"):
            self.repo.cerrar_ejecuciones_programadas_interrumpidas(self._ahora())
        # Programador: hilo que revisa si toca alguna programación.
        # Solo corre con la aplicación en marcha (lo arranca el CLI);
        # no hay servicio en segundo plano fuera de este proceso.
        self.suspendido = False
        self._programador_revisando = False
        # Señala que no hay revisión en marcha: desactivar espera a
        # que acabe una revisión sin ejecución en vez de rechazar
        # con 409 por el mero hecho de estar revisando.
        self._revision_terminada = threading.Event()
        self._revision_terminada.set()
        self._cerrojo_estado_programador = threading.Lock()
        self._hilo_programador: threading.Thread | None = None
        self._detener_programador = threading.Event()
        self._cerrojo_programador = threading.Lock()

    def _purgar_cargas_antiguas(self, fuente_id: str) -> None:
        """Purga las cargas que excedan la retención configurada.

        Con retención 0 (por defecto) se conservan todas; con N se quedan
        las N más recientes y las antiguas se borran con sus filas.

        Args:
            fuente_id: id de la fuente cuyo historial se revisa.
        """
        if self.retencion_cargas <= 0:
            return
        cargas = self.repo.listar_cargas(fuente_id)
        excedentes = cargas[: -self.retencion_cargas] if len(cargas) > self.retencion_cargas else []
        for carga in excedentes:
            self.repo.borrar_carga(carga.id)

    # -- Ayudas internas --------------------------------------------------

    def _ahora(self) -> datetime:
        """Devuelve el instante actual según el reloj inyectado.

        Returns:
            Datetime consciente de zona en UTC.
        """
        ahora = self.reloj()
        if ahora.tzinfo is None:
            ahora = ahora.replace(tzinfo=UTC)
        return ahora.astimezone(UTC)

    def _proyecto_o_error(self, proyecto_id: str) -> Proyecto:
        """Obtiene un proyecto o falla con texto llano.

        Args:
            proyecto_id: id del proyecto.

        Returns:
            El proyecto.

        Raises:
            ValueError: si el proyecto no existe.
        """
        proyecto = self.repo.obtener_proyecto(proyecto_id)
        if proyecto is None:
            raise ValueError("Ese proyecto no existe. Vuelve a la lista de proyectos.")
        if proyecto.eliminado_en is not None:
            raise ValueError(
                "Ese proyecto está en la papelera. Restáuralo desde "
                "«1 · Proyectos» para seguir trabajando con él."
            )
        return proyecto

    def _fuente_o_error(self, proyecto_id: str, fuente_id: str) -> Fuente:
        """Obtiene una fuente del proyecto o falla con texto llano.

        Args:
            proyecto_id: id del proyecto dueño.
            fuente_id: id de la fuente.

        Returns:
            La fuente.

        Raises:
            ValueError: si la fuente no existe en ese proyecto.
        """
        fuente = self.repo.obtener_fuente(fuente_id)
        if fuente is None or fuente.proyecto_id != proyecto_id:
            raise ValueError("Esa fuente no existe en este proyecto.")
        return fuente

    def _salida_o_error(self, proyecto_id: str, salida_id: str) -> Salida:
        """Obtiene una salida del proyecto o falla con texto llano.

        Args:
            proyecto_id: id del proyecto dueño.
            salida_id: id de la salida.

        Returns:
            La salida, con su esquema guardado.

        Raises:
            ValueError: si la salida no existe en ese proyecto.
        """
        salida = self.repo.obtener_salida(salida_id)
        if salida is None or salida.proyecto_id != proyecto_id:
            raise ValueError("Esa salida no existe en este proyecto.")
        return salida

    def _informe_o_error(self, proyecto_id: str, informe_id: str) -> Informe:
        """Obtiene un informe del proyecto o falla con texto llano.

        Args:
            proyecto_id: id del proyecto dueño.
            informe_id: id del informe.

        Returns:
            El informe.

        Raises:
            ValueError: si el informe no existe en ese proyecto.
        """
        for informe in self.repo.listar_informes(proyecto_id):
            if informe.id == informe_id:
                return informe
        raise ValueError("Ese informe no existe en este proyecto.")

    # -- Nombre visible de una salida (0.10.40) ---------------------------
    # Si la persona no renombró el nodo Salida (sigue «Salida N»), la
    # salida se presenta con el nombre de su origen sin extensión; si
    # viene de una unión de varias fuentes, «nombre1 / nombre2» en orden
    # de llegada al flujo y sin duplicados. Si la renombró
    # (``nombre_propio``), ese nombre manda en todas partes. «Salida N»
    # solo queda si no hay origen conocido (sin conectar).
    # Fuentes que no son archivo: manda su nombre visible (la tabla en
    # una base de datos, el título en Sheets, el nombre sacado de la
    # dirección en web/API, el nombre de la foto o del ejemplo), al que
    # solo se le quita una extensión de archivo conocida si la lleva.

    @staticmethod
    def _nombre_origen_fuente(nombre: str) -> str:
        """Nombre de una fuente sin su extensión de archivo conocida.

        Args:
            nombre: nombre visible de la fuente (archivo, tabla, hoja…).

        Returns:
            El nombre sin carpeta ni extensión conocida; tal cual si no
            lleva ninguna (una tabla «clientes» o una hoja «Ventas»).
        """
        limpio = Path(str(nombre or "")).name.strip()
        minusculas = limpio.casefold()
        for extension in sorted(TIPOS_ARCHIVO, key=len, reverse=True):
            sufijo = "." + extension
            if minusculas.endswith(sufijo) and len(limpio) > len(sufijo):
                return limpio[: -len(sufijo)].strip() or limpio
        return limpio

    def _origenes_de_nodo(
        self, nodo_id: str, nodos: list, conexiones: list, fuentes: dict
    ) -> list[str]:
        """Nombres de origen que alimentan un nodo, en orden de llegada.

        Recorre el flujo hacia atrás siguiendo las entradas por su puerto
        (la principal primero, luego la secundaria de una unión y las
        siguientes al apilar), así el orden es el de llegada al flujo.

        Args:
            nodo_id: nodo del que se buscan los orígenes.
            nodos: nodos del lienzo.
            conexiones: conexiones del lienzo.
            fuentes: fuentes del proyecto por id.

        Returns:
            Nombres de origen sin extensión, sin duplicados.
        """
        por_id = {nodo.id: nodo for nodo in nodos}
        entradas: dict[str, list] = {}
        for orden, conexion in enumerate(conexiones):
            entradas.setdefault(conexion.destino_id, []).append((conexion.puerto, orden, conexion))
        for lista in entradas.values():
            lista.sort(key=lambda trio: (trio[0], trio[1]))
        nombres: list[str] = []
        vistos_nodo: set[str] = set()
        vistos_nombre: set[str] = set()

        def visitar(actual_id: str) -> None:
            if actual_id in vistos_nodo:
                return
            vistos_nodo.add(actual_id)
            nodo = por_id.get(actual_id)
            if nodo is None:
                return
            if nodo.tipo == "fuente":
                fuente = fuentes.get(nodo.fuente_id or "")
                crudo = fuente.nombre if fuente is not None else nodo.nombre
                nombre = self._nombre_origen_fuente(crudo)
                if nombre and nombre.casefold() not in vistos_nombre:
                    vistos_nombre.add(nombre.casefold())
                    nombres.append(nombre)
                return
            for _puerto, _orden, conexion in entradas.get(actual_id, []):
                visitar(conexion.origen_id)

        visitar(nodo_id)
        return nombres

    def _nombre_visible_nodo(self, nodo: Nodo, nodos: list, conexiones: list, fuentes: dict) -> str:
        """Nombre con el que se presenta un nodo salida en todas partes.

        Args:
            nodo: nodo salida.
            nodos: nodos del lienzo.
            conexiones: conexiones del lienzo.
            fuentes: fuentes del proyecto por id.

        Returns:
            El nombre puesto por la persona, o el de su origen (unido
            con « / » si son varios), o «Salida N» sin origen conocido.
        """
        if nodo.nombre_propio:
            return nodo.nombre
        origenes = self._origenes_de_nodo(nodo.id, nodos, conexiones, fuentes)
        return " / ".join(origenes) if origenes else nodo.nombre

    def _nombre_visible_salida(
        self,
        proyecto_id: str,
        salida: Salida,
        nodos: list | None = None,
        conexiones: list | None = None,
        fuentes: dict | None = None,
    ) -> str:
        """Nombre con el que se presenta una salida en todas partes.

        Args:
            proyecto_id: id del proyecto.
            salida: salida a nombrar.
            nodos: nodos ya cargados, si se tienen a mano.
            conexiones: conexiones ya cargadas, si se tienen a mano.
            fuentes: fuentes por id ya cargadas, si se tienen a mano.

        Returns:
            El nombre propio si la persona renombró la salida; si no, el
            de su origen sin extensión («nombre1 / nombre2» en una
            unión, sin duplicados); «Salida N» solo sin origen conocido.
        """
        if salida.nombre_propio:
            return salida.nombre
        if nodos is None or conexiones is None:
            nodos, conexiones = self.repo.cargar_flujo(proyecto_id)
        if fuentes is None:
            fuentes = {f.id: f for f in self.repo.listar_fuentes(proyecto_id)}
        origenes = self._origenes_de_nodo(salida.nodo_id, nodos, conexiones, fuentes)
        return " / ".join(origenes) if origenes else salida.nombre

    def _nombres_visibles_salidas(
        self, proyecto_id: str, salidas: list, nodos: list, conexiones: list
    ) -> dict[str, str]:
        """Nombres visibles de varias salidas cargando las fuentes una vez.

        Args:
            proyecto_id: id del proyecto.
            salidas: salidas a nombrar.
            nodos: nodos del lienzo.
            conexiones: conexiones del lienzo.

        Returns:
            Dict id de salida -> nombre visible.
        """
        fuentes = {f.id: f for f in self.repo.listar_fuentes(proyecto_id)}
        return {
            salida.id: self._nombre_visible_salida(proyecto_id, salida, nodos, conexiones, fuentes)
            for salida in salidas
        }

    def _detalle_fuente(self, fuente: Fuente) -> dict:
        """Construye el detalle visible de una fuente con su historial.

        Args:
            fuente: fuente a detallar.

        Returns:
            Dict con columnas, filas de la última carga, aviso de tipos y
            cargas de la más reciente a la más antigua.
        """
        cargas = self.repo.listar_cargas(fuente.id)
        ultima = cargas[-1] if cargas else None
        aviso: dict = {"total": 0, "detalle": [], "columnas": []}
        if ultima is not None:
            tabla, aviso = self._tabla_y_aviso_carga(fuente, ultima)
            # Calentar el panel: la interfaz ya ha cargado el proyecto
            # cuando se piden los datos, y así verlos va en centésimas.
            self._panel_fuente(fuente, ultima, tabla)
        return {
            "id": fuente.id,
            "nombre": fuente.nombre,
            "origen": fuente.origen,
            "detalle": fuente.detalle,
            "tipo_archivo": fuente.tipo_archivo,
            "huella_sha256": fuente.huella_sha256,
            "columnas": _columnas_a_dicts(fuente.columnas),
            "num_filas": ultima.num_filas if ultima else 0,
            # Hueco de plantilla aún sin archivo: Llegada lo dice en
            # llano («Te falta 1 archivo: X») con este dato real.
            "sin_cargar": ultima is None,
            "aviso": aviso,
            "cargas": [
                {
                    "id": carga.id,
                    "fecha": carga.fecha.isoformat(),
                    "num_filas": carga.num_filas,
                    "aviso_total": carga.aviso_total,
                }
                for carga in reversed(cargas)
            ],
        }

    def _tablas_fuente(
        self,
        proyecto_id: str,
        *,
        limite_muestra: int | None = None,
        solo_fuentes: set[str] | None = None,
    ) -> dict[str, Tabla]:
        """Carga la tabla en bruto de la última carga de cada fuente.

        Args:
            proyecto_id: id del proyecto.
            limite_muestra: si se da, solo las primeras filas de cada
                fuente (muestra para preparar el flujo).
            solo_fuentes: si se da, solo esas fuentes (0.9.8: ejecutar
                no lee 100.000 filas de una fuente cuyo paso ya está
                reutilizado y nadie va a recalcular).

        Returns:
            Dict fuente_id → Tabla con las columnas detectadas y las filas
            tal cual llegaron.
        """
        tablas: dict[str, Tabla] = {}
        for fuente in self.repo.listar_fuentes(proyecto_id):
            if solo_fuentes is not None and fuente.id not in solo_fuentes:
                continue
            ultima = self.repo.ultima_carga(fuente.id)
            if ultima is None:
                tablas[fuente.id] = Tabla(columnas=tuple(fuente.columnas), filas=())
            else:
                tabla = self._tabla_y_aviso_carga(fuente, ultima)[0]
                if limite_muestra is not None:
                    tabla = Tabla(tabla.columnas, tabla.filas[:limite_muestra])
                tablas[fuente.id] = tabla
        return tablas

    def _tabla_y_aviso_carga(self, fuente: Fuente, carga: Carga) -> tuple[Tabla, dict]:
        """Tabla en bruto y aviso de tipos de una carga, con caché.

        La carga es inmutable: recargar una fuente crea una carga nueva con
        otro id, así que la caché nunca sirve datos rancios. Se guardan las
        8 cargas más recientes como máximo.

        Args:
            fuente: fuente dueña de la carga (da las columnas detectadas).
            carga: carga cuyas filas se piden.

        Returns:
            Par (tabla en bruto con todas las columnas, aviso de tipos).
        """
        guardado = self._cache_cargas.get(carga.id)
        if guardado is not None:
            return guardado
        filas = self.repo.filas_de_carga(carga.id)
        nombres = [columna.nombre for columna in fuente.columnas]
        completas = tuple({nombre: fila.get(nombre) for nombre in nombres} for fila in filas)
        tabla = Tabla(columnas=tuple(fuente.columnas), filas=completas)
        aviso = aviso_tipos(nombres, filas)
        if len(self._cache_cargas) >= 8:
            self._cache_cargas.pop(next(iter(self._cache_cargas)))
        self._cache_cargas[carga.id] = (tabla, aviso)
        return tabla, aviso

    def _panel_fuente(self, fuente: Fuente, carga: Carga, tabla: Tabla) -> DatosPanel:
        """Filas del panel de una carga, preparadas una vez y cacheadas.

        La carga es inmutable y la clave lleva también las columnas con su
        tipo, así que la caché nunca sirve datos rancios tras recargar. Se
        conservan como mucho unas 300.000 filas preparadas entre todas las
        cargas, desalojando la más antigua; una sola carga mayor se queda
        igualmente, porque es la que se está mirando.

        Args:
            fuente: fuente dueña de la carga (da las columnas detectadas).
            carga: carga cuyas filas se preparan.
            tabla: tabla en bruto de la carga, de la caché de cargas.

        Returns:
            Conjunto del panel listo para consultar.
        """
        clave = (carga.id, tuple((c.nombre, c.tipo) for c in fuente.columnas))
        guardado = self._cache_panel.get(clave)
        if guardado is not None:
            return guardado
        datos = preparar_fuente(tuple(fuente.columnas), list(tabla.filas))
        with self._cerrojo:
            self._cache_panel[clave] = datos
            while (
                len(self._cache_panel) > 1
                and sum(len(conjunto.filas) for conjunto in self._cache_panel.values()) > 300_000
            ):
                self._cache_panel.pop(next(iter(self._cache_panel)))
        return datos

    def _ejecutar_muestra(
        self,
        proyecto_id: str,
        hasta_nodo_id: str | None = None,
        tamano_muestra: int = FILAS_MUESTRA_PREPARAR,
    ) -> dict:
        """Ejecuta con muestra para preparar: nunca es el resultado oficial.

        Args:
            proyecto_id: id del proyecto.
            hasta_nodo_id: si se da, ejecuta solo hasta ese nodo.
            tamano_muestra: primeras filas de cada fuente (100, 500,
                1.000, 5.000 o 10.000; defecto 1.000).

        Returns:
            Dict nodo_id → resultado sobre las primeras filas de cada
            fuente. No se guarda ni marca nada como ejecutado.

        Raises:
            ValueError: en llano si el tamaño de muestra no es válido.
        """
        tamano = validar_tamano_muestra_preparar(tamano_muestra)
        nodos, conexiones = self.repo.cargar_flujo(proyecto_id)
        return ejecutar_flujo(
            nodos,
            conexiones,
            self._tablas_fuente(proyecto_id, limite_muestra=tamano),
            hasta_nodo_id,
        )

    # -- Motor de ejecución ------------------------------------------------

    def _fecha_negocio(self) -> Any:
        """Fecha de hoy en Europe/Madrid para huellas que dependan de «hoy».

        Returns:
            Fecha de negocio actual según el reloj inyectado.
        """
        return self._ahora().astimezone(ZoneInfo("Europe/Madrid")).date()

    def _huellas_actuales(
        self, proyecto_id: str, nodos: list, conexiones: list
    ) -> dict[str, tuple[dict, str]]:
        """Componentes y huella actual de cada nodo del lienzo.

        Args:
            proyecto_id: id del proyecto.
            nodos: nodos del lienzo.
            conexiones: conexiones del lienzo.

        Returns:
            Dict nodo_id → (componentes, huella).
        """
        fuentes = {fuente.id: fuente for fuente in self.repo.listar_fuentes(proyecto_id)}
        cargas = {fuente_id: self.repo.ultima_carga(fuente_id) for fuente_id in fuentes}
        return componentes_y_huellas(nodos, conexiones, fuentes, cargas, self._fecha_negocio())

    @staticmethod
    def _ultimo_por_nodo(
        resultados: list[ResultadoPaso],
    ) -> tuple[dict[str, ResultadoPaso], dict[str, ResultadoPaso]]:
        """Último resultado completado y último intento por nodo.

        Args:
            resultados: resultados guardados, del más reciente al antiguo.

        Returns:
            Par (completados por nodo, intentos no completados por nodo).
        """
        completados: dict[str, ResultadoPaso] = {}
        intentos: dict[str, ResultadoPaso] = {}
        for resultado in resultados:
            if resultado.estado in ("completado", "parcial"):
                completados.setdefault(resultado.nodo_id, resultado)
            else:
                intentos.setdefault(resultado.nodo_id, resultado)
        return completados, intentos

    def _completados_vigentes(
        self,
        proyecto_id: str,
        nodos: list,
        conexiones: list,
        resultados: list[ResultadoPaso],
        huellas: dict | None = None,
    ) -> tuple[dict[str, ResultadoPaso], dict[str, ResultadoPaso]]:
        """Completados por nodo prefiriendo el de la huella vigente.

        Si el flujo vuelve a un estado ya ejecutado (quitar un paso que
        se había añadido), el resultado guardado de esa huella exacta
        es el vigente aunque otro posterior sea más reciente: es el
        mismo que la ejecución reutilizaría sin recalcular. Sin
        resultado de la huella actual, manda el último completado,
        que es el resultado anterior que se enseña como antiguo.

        Args:
            proyecto_id: id del proyecto.
            nodos: nodos del lienzo.
            conexiones: conexiones del lienzo.
            resultados: resultados guardados, del más reciente al antiguo.
            huellas: huellas actuales ya calculadas, si se tienen.

        Returns:
            Par (completados por nodo, intentos no completados por nodo).
        """
        completados, intentos = self._ultimo_por_nodo(resultados)
        if huellas is None:
            huellas = self._huellas_actuales(proyecto_id, nodos, conexiones)
        por_huella: dict[tuple[str, str], ResultadoPaso] = {}
        for resultado in resultados:
            if resultado.estado in ("completado", "parcial"):
                por_huella.setdefault((resultado.nodo_id, resultado.huella), resultado)
        for nodo in nodos:
            vigente = por_huella.get((nodo.id, huellas[nodo.id][1]))
            if vigente is not None:
                completados[nodo.id] = vigente
        return completados, intentos

    def _vigencia_nodos(
        self,
        proyecto_id: str,
        nodos: list,
        conexiones: list,
        resultados: list[ResultadoPaso] | None = None,
    ) -> dict[str, dict]:
        """Estado de vigencia de cada nodo frente a su resultado guardado.

        Args:
            proyecto_id: id del proyecto.
            nodos: nodos del lienzo.
            conexiones: conexiones del lienzo.
            resultados: resultados guardados ya cargados, si se tienen.

        Returns:
            Dict nodo_id → {codigo, etiqueta, ejecutado_en, motivo,
            filas_entrada, filas_salida, filas_error, completo} con los
            cinco estados: sin_ejecutar, ejecutando, actual,
            cambios_sin_ejecutar o error.
        """
        if resultados is None:
            resultados = self.repo.listar_resultados_paso(proyecto_id)
        huellas = self._huellas_actuales(proyecto_id, nodos, conexiones)
        completados, intentos = self._completados_vigentes(
            proyecto_id, nodos, conexiones, resultados, huellas
        )
        en_curso = self._ejecuciones_en_curso.get(proyecto_id)
        nodos_en_curso = set()
        if en_curso:
            nodos_en_curso = {
                paso["nodo_id"] for paso in en_curso["registro"] if paso["estado"] == "ejecutando"
            }
        vigencia: dict[str, dict] = {}
        for nodo in nodos:
            componentes, huella = huellas[nodo.id]
            guardado = completados.get(nodo.id)
            intento = intentos.get(nodo.id)
            base = {
                "filas_entrada": guardado.filas_entrada if guardado else None,
                "filas_salida": guardado.filas_salida if guardado else None,
                # El nodo Salida no menciona las que no pasaron (0.9.4);
                # en Trabajo los pasos sí enseñan sus errores.
                "filas_error": (
                    0 if nodo.tipo == "salida" else guardado.total_filas_error if guardado else None
                ),
                "completo": guardado.completo if guardado else None,
            }
            if nodo.id in nodos_en_curso:
                estado = _estado_datos("ejecutando")
            elif guardado is not None and guardado.huella == huella:
                if guardado.estado == "parcial":
                    motivo_parcial = next(
                        (aviso for aviso in guardado.avisos if aviso.startswith("Completado para")),
                        "La repetición no se completó para todos los valores.",
                    )
                    estado = _estado_datos(
                        "parcial",
                        ejecutado_en=guardado.creado_en,
                        motivo=motivo_parcial,
                    )
                else:
                    estado = _estado_datos("actual", ejecutado_en=guardado.creado_en)
            elif (
                intento is not None
                and intento.huella == huella
                and (guardado is None or intento.creado_en >= guardado.creado_en)
            ):
                motivo = intento.avisos[0] if intento.avisos else "Este paso falló."
                if intento.estado == "error":
                    estado = _estado_datos(
                        "error",
                        ejecutado_en=guardado.creado_en if guardado else intento.creado_en,
                        motivo=motivo,
                    )
                    if guardado is not None:
                        estado["motivo"] = (
                            f"{motivo} Se enseña el resultado anterior, de antes del fallo."
                        )
                elif guardado is not None:
                    # Omitido (detención o rama anterior) o sin conectar:
                    # no es un error del paso; su resultado anterior
                    # quedó antiguo y se etiqueta como tal.
                    estado = _estado_datos(
                        "cambios_sin_ejecutar",
                        ejecutado_en=guardado.creado_en,
                        motivo=motivo,
                    )
                else:
                    estado = _estado_datos("sin_ejecutar", motivo=motivo)
            elif guardado is not None:
                estado = _estado_datos(
                    "cambios_sin_ejecutar",
                    ejecutado_en=guardado.creado_en,
                    motivo=motivo_cambio(guardado.componentes, componentes),
                )
            elif intento is not None and intento.huella == huella:
                motivo = intento.avisos[0] if intento.avisos else "Este paso falló."
                if intento.estado == "error":
                    estado = _estado_datos("error", ejecutado_en=intento.creado_en, motivo=motivo)
                else:
                    estado = _estado_datos("sin_ejecutar", motivo=motivo)
            else:
                estado = _estado_datos("sin_ejecutar")
            vigencia[nodo.id] = {**estado, **base}
        # Los pasos de dentro no guardan resultado propio: su vigencia
        # es la de su caja, sin fingir filas propias.
        for nodo in nodos:
            if nodo.padre_id is not None and nodo.padre_id in vigencia:
                de_caja = vigencia[nodo.padre_id]
                vigencia[nodo.id] = {
                    **de_caja,
                    "filas_entrada": None,
                    "filas_salida": None,
                    "filas_error": None,
                    "completo": None,
                }
        return vigencia

    def _ultima_ejecucion_dict(self, proyecto_id: str) -> dict | None:
        """Última ejecución en dict para tarjeta y resumen, o ``None``.

        Args:
            proyecto_id: id del proyecto.

        Returns:
            Dict con fecha, estado, etiqueta, duración, filas y errores
            de las salidas y alcance (completa o parcial), o ``None`` si
            nunca se ejecutó.
        """
        en_curso = self._ejecuciones_en_curso.get(proyecto_id)
        if en_curso:
            alcance = en_curso.get("alcance") or _alcance_completa()
            if alcance["tipo"] == "completa":
                resumen = "Ejecutando la transformación…"
            else:
                resumen = f"Ejecutando {alcance['tipo']} «{alcance['nodo_nombre']}»…"
            return {
                "fecha": en_curso["iniciada_en"],
                "estado": "ejecutando",
                "etiqueta": "◐ Ejecutando…",
                "duracion_ms": None,
                "filas_salida": None,
                "filas_error": None,
                "resumen": resumen,
                "alcance": alcance,
            }
        ejecucion = self.repo.ultima_ejecucion(proyecto_id)
        if ejecucion is None:
            return None
        return {
            "fecha": (ejecucion.terminada_en or ejecucion.iniciada_en).isoformat(),
            "estado": ejecucion.estado,
            "etiqueta": _etiqueta_ejecucion(ejecucion.estado),
            "duracion_ms": ejecucion.duracion_ms,
            "filas_salida": ejecucion.resumen.get("filas_salida"),
            "filas_error": ejecucion.resumen.get("filas_error"),
            "resumen": ejecucion.resumen.get("texto", ""),
            "alcance": _alcance_de_resumen(ejecucion.resumen),
        }

    def estado_ejecucion(self, proyecto_id: str) -> dict:
        """Estado de ejecución del proyecto para la interfaz.

        Args:
            proyecto_id: id del proyecto.

        Returns:
            Dict con si está ejecutando, progreso por paso (el total es
            el tamaño del alcance en una parcial), resumen en una línea,
            registro en llano, vigencia por nodo, alcance y última
            ejecución.
        """
        self._proyecto_o_error(proyecto_id)
        nodos, conexiones = self.repo.cargar_flujo(proyecto_id)
        en_curso = self._ejecuciones_en_curso.get(proyecto_id)
        if en_curso:
            return {
                "ejecutando": True,
                "paso_actual": en_curso["paso_actual"],
                "pasos_total": en_curso["pasos_total"],
                "paso_nombre": en_curso["paso_nombre"],
                "resumen": en_curso["resumen"],
                "registro": list(en_curso["registro"]),
                "nodos": self._vigencia_nodos(proyecto_id, nodos, conexiones),
                "alcance": en_curso.get("alcance") or _alcance_completa(),
                "ultima_ejecucion": self._ultima_ejecucion_dict(proyecto_id),
            }
        ejecucion = self.repo.ultima_ejecucion(proyecto_id)
        fallo = self._errores_ejecucion.get(proyecto_id)
        return {
            "ejecutando": False,
            "paso_actual": 0,
            "pasos_total": 0,
            "paso_nombre": "",
            "resumen": fallo or (ejecucion.resumen.get("texto", "") if ejecucion else ""),
            "error": fallo,
            "registro": list(ejecucion.registro) if ejecucion else [],
            "nodos": self._vigencia_nodos(proyecto_id, nodos, conexiones),
            "alcance": (
                _alcance_de_resumen(ejecucion.resumen) if ejecucion else _alcance_completa()
            ),
            "ultima_ejecucion": self._ultima_ejecucion_dict(proyecto_id),
        }

    def _actividad_segura(self, proyecto_id: str, texto: str, fecha: datetime) -> None:
        """Registra actividad sin tumbar lo ya hecho si el disco se llenó.

        La actividad es un registro, no el dato: si guardar la línea
        falla por espacio, la descarga o ejecución ya completada vale
        igual y no se finge que falló.
        """
        try:
            self.repo.registrar_actividad(proyecto_id, texto, fecha)
        except Exception as error:
            if not es_error_espacio(error):
                raise

    def _comprobar_no_ejecutando(self, proyecto_id: str) -> None:
        """Bloquea cambios ejecutables mientras se ejecuta.

        Args:
            proyecto_id: id del proyecto.

        Raises:
            ValueError: si hay una ejecución en curso.
        """
        if proyecto_id in self._actualizaciones_en_curso:
            raise ValueError(
                "Se están actualizando las fuentes de esta salida: "
                "espera a que termine o detén la actualización para "
                "cambiar el flujo o las fuentes."
            )
        if proyecto_id in self._ejecuciones_en_curso:
            raise ValueError(
                "Se está ejecutando la transformación: espera a que termine "
                "o detén la ejecución para cambiar el flujo o las fuentes."
            )

    @staticmethod
    def _alcance_ejecucion(
        nodos: list,
        conexiones: list,
        hasta_nodo_id: str | None,
        desde_nodo_id: str | None,
    ) -> tuple[dict, set[str] | None]:
        """Alcance del contrato y sus ids, validado sin tocar resultados.

        Args:
            nodos: nodos del lienzo.
            conexiones: conexiones del lienzo.
            hasta_nodo_id: objetivo de la parcial «hasta», si la hay.
            desde_nodo_id: objetivo de la parcial «desde», si la hay.

        Returns:
            Par (alcance {tipo, nodo_id, nodo_nombre, etiqueta}, ids del
            alcance o ``None`` en la completa: todos).

        Raises:
            ValueError: en llano si se piden los dos alcances o el nodo
                objetivo no existe.
        """
        if hasta_nodo_id is not None and desde_nodo_id is not None:
            raise ValueError(
                "Elige un solo alcance: ejecutar hasta un paso o desde un "
                "paso, no los dos a la vez."
            )
        objetivo_id = hasta_nodo_id if hasta_nodo_id is not None else desde_nodo_id
        if objetivo_id is None:
            return _alcance_completa(), None
        objetivo = next((nodo for nodo in nodos if nodo.id == objetivo_id), None)
        if objetivo is None:
            raise ValueError("Ese nodo no existe en el lienzo de este proyecto.")
        if objetivo.padre_id is not None:
            # Dentro de una caja no hay ejecución parcial en esta
            # versión: el alcance es la caja entera.
            objetivo = next(nodo for nodo in nodos if nodo.id == objetivo.padre_id)
        tipo = "hasta" if hasta_nodo_id is not None else "desde"
        alcance = {
            "tipo": tipo,
            "nodo_id": objetivo.id,
            "nodo_nombre": objetivo.nombre,
            "etiqueta": f"Ejecución parcial {tipo} «{objetivo.nombre}»",
        }
        solo_nodos = (
            ancestros(objetivo.id, conexiones)
            if tipo == "hasta"
            else descendientes(objetivo.id, conexiones)
        )
        return alcance, solo_nodos

    def _plan_ejecucion(
        self,
        proyecto_id: str,
        hasta_nodo_id: str | None,
        desde_nodo_id: str | None,
    ) -> dict:
        """Alcance de una ejecución y resultados reutilizables, validado.

        Sin alcance es la transformación completa. «Hasta» un nodo es él
        y sus ancestros con datos completos. «Desde» un nodo es él y sus
        descendientes, alimentados por los resultados guardados vigentes
        y completos de las entradas directas que quedan fuera del
        alcance; si alguna de esas entradas no está ejecutada y al día
        (o su resultado guardado es solo un resumen), se rechaza en
        llano antes de ejecutar nada. Un nodo fuente como objetivo
        «desde» es válido (su rama entera) y un paso de acción sin
        entradas conectadas también: queda ``sin_conectar`` como en la
        completa, porque no hay entrada externa que exigir.

        Args:
            proyecto_id: id del proyecto.
            hasta_nodo_id: objetivo de la parcial «hasta», si la hay.
            desde_nodo_id: objetivo de la parcial «desde», si la hay.

        Returns:
            Dict con nodos, conexiones, huellas, alcance del contrato,
            ids del alcance (``None`` en la completa: todos) y
            reutilizables (vigentes completos del alcance más las
            entradas externas exigidas en «desde»).

        Raises:
            ValueError: en llano si se piden los dos alcances, el nodo
                objetivo no existe o una entrada externa de «desde» no
                está ejecutada y al día con resultado completo.
        """
        nodos, conexiones = self.repo.cargar_flujo(proyecto_id)
        alcance, solo_nodos = self._alcance_ejecucion(
            nodos, conexiones, hasta_nodo_id, desde_nodo_id
        )
        huellas = self._huellas_actuales(proyecto_id, nodos, conexiones)
        en_alcance = (
            solo_nodos
            if solo_nodos is not None
            else {nodo.id for nodo in nodos if nodo.padre_id is None}
        )
        # Reutilizar pasos vigentes con resultado completo guardado.
        # Primero solo metadatos (0.9.8): las filas de un reutilizable
        # solo se leen si un paso que sí se va a ejecutar las necesita
        # como entrada; re-ejecutar sin cambios no lee 100.000 filas
        # por paso para tirarlas.
        guardados: dict[str, Any] = {}
        for nodo in nodos:
            if nodo.id not in en_alcance:
                continue
            guardado = self.repo.resultado_por_huella(
                proyecto_id, nodo.id, huellas[nodo.id][1], incluir_filas=False
            )
            if guardado is not None and guardado.completo:
                guardados[nodo.id] = guardado
        ejecutaran = en_alcance - set(guardados)
        necesitan_filas: set[str] = set()
        for conexion in conexiones:
            if conexion.salida.startswith("entrada_") or conexion.salida == "salida_caja":
                continue
            if conexion.destino_id in ejecutaran and conexion.origen_id in guardados:
                necesitan_filas.add(conexion.origen_id)
        reutilizables: dict[str, ResultadoNodo] = {}
        for nodo_id, guardado in guardados.items():
            if nodo_id in necesitan_filas:
                entero = self.repo.resultado_por_huella(proyecto_id, nodo_id, guardado.huella)
                reutilizables[nodo_id] = self._resultado_nodo_desde_guardado(entero or guardado)
            else:
                reutilizables[nodo_id] = self._resultado_nodo_desde_guardado(
                    guardado, con_filas=False
                )
        if alcance["tipo"] == "desde":
            # Entradas directas desde fuera del alcance: sin su resultado
            # guardado vigente y entero no hay datos honestos que usar.
            for conexion in conexiones:
                if conexion.salida.startswith("entrada_") or conexion.salida == "salida_caja":
                    continue
                if conexion.destino_id not in en_alcance or conexion.origen_id in en_alcance:
                    continue
                if conexion.origen_id in reutilizables:
                    continue
                guardado = self.repo.resultado_por_huella(
                    proyecto_id, conexion.origen_id, huellas[conexion.origen_id][1]
                )
                if guardado is None or not guardado.completo:
                    raise ValueError(
                        f"Para ejecutar desde «{alcance['nodo_nombre']}» hace "
                        "falta que los pasos anteriores estén ejecutados y "
                        "al día. Ejecuta hasta aquí primero o la "
                        "transformación completa."
                    )
                reutilizables[conexion.origen_id] = self._resultado_nodo_desde_guardado(guardado)
        # Aviso de espacio (0.9.8): si el disco local va justo para
        # guardar resultados como los de la vez anterior, se avisa en
        # llano sin bloquear: la estimación puede fallar y ejecutar
        # sigue siendo decisión de la persona.
        aviso_espacio = None
        libre = (
            self.repo.espacio_libre_bytes() if hasattr(self.repo, "espacio_libre_bytes") else None
        )
        if libre is not None:
            estimado = sum(
                resultado.bytes_guardados
                for resultado in self.repo.listar_resultados_paso(proyecto_id)
                if resultado.estado in ("completado", "parcial")
            )
            if libre < max(16 * 1024 * 1024, estimado):
                aviso_espacio = (
                    "Queda poco espacio libre en el disco "
                    f"({max(0, libre) // (1024 * 1024)} MB): si la ejecución "
                    "no cabe al guardar, se dirá en llano y el resultado "
                    "anterior quedará intacto. Liberar espacio antes ayuda."
                )
        return {
            "nodos": nodos,
            "conexiones": conexiones,
            "huellas": huellas,
            "alcance": alcance,
            "solo_nodos": solo_nodos,
            "reutilizables": reutilizables,
            "aviso_espacio": aviso_espacio,
        }

    def _registro_en_curso(self, alcance: dict) -> dict[str, Any]:
        """Registro vivo de progreso de una ejecución que arranca.

        Args:
            alcance: alcance ya validado o el de la completa.

        Returns:
            Dict mutable que el hilo actualiza paso a paso.
        """
        return {
            "iniciada_en": self._ahora().isoformat(),
            "paso_actual": 0,
            "pasos_total": 0,
            "paso_nombre": "",
            "resumen": (
                "Ejecutando la transformación…"
                if alcance["tipo"] == "completa"
                else f"Ejecutando {alcance['tipo']} «{alcance['nodo_nombre']}»…"
            ),
            "registro": [],
            "alcance": alcance,
            "detener": threading.Event(),
        }

    def ejecutar_transformacion(
        self,
        proyecto_id: str,
        *,
        hasta_nodo_id: str | None = None,
        desde_nodo_id: str | None = None,
        _registro_previo: dict | None = None,
        _desde_actualizacion: bool = False,
        _desde_programacion: bool = False,
    ) -> dict:
        """Ejecuta la transformación (completa o parcial) y guarda resultados.

        Operación de aplicación invocable sin interfaz (la programación
        automática futura la llamará igual): ejecuta cada paso del
        alcance con los datos completos, guarda el resultado por paso
        con su huella y deja registro en llano con el alcance. Reutiliza
        los pasos cuyo resultado guardado ya está al día. Una rama que
        falla no pisa su resultado anterior ni bloquea las demás, y las
        ramas fuera del alcance conservan su estado.

        Args:
            proyecto_id: id del proyecto.
            hasta_nodo_id: parcial «hasta» ese nodo y sus ancestros.
            desde_nodo_id: parcial «desde» ese nodo y sus descendientes,
                reutilizando lo guardado al día de fuera del alcance.

        Returns:
            Dict con la ejecución (estado, resumen, registro, alcance) y
            la vigencia por nodo tras ejecutar.

        Raises:
            ValueError: si el proyecto no existe, ya se está ejecutando,
                el flujo no es válido, se piden los dos alcances, el
                nodo objetivo no existe o una entrada externa de
                «desde» no está ejecutada y al día.
        """
        # Con registro previo (hilo de iniciar_ejecucion) la ejecución
        # ya consta en curso desde antes de lanzar el hilo: se adopta
        # ese registro y se retira al terminar, falle donde falle.
        registro_en_curso = _registro_previo
        try:
            self._proyecto_o_error(proyecto_id)
            # F4 G4: mientras «Actualizar ahora» trae fuentes, ninguna
            # otra ejecución (Trabajo o Programar, sin tocarla) calcula
            # con datos a medias; la propia actualización sí encadena
            # su reejecución al final, declarada como tal.
            if not _desde_actualizacion and (
                proyecto_id in self._actualizaciones_en_curso
            ):
                raise ValueError(
                    "Se están actualizando las fuentes de esta salida: "
                    "espera a que termine o detén la actualización "
                    "antes de ejecutar."
                )
            # El alcance (sin tocar resultados) se valida antes de abrir
            # la ejecución: un rechazo en llano no deja registro. Después
            # se registra la ejecución en curso y solo entonces se cargan
            # los reutilizables, para que el lienzo no cambie bajo el plan.
            nodos, conexiones = self.repo.cargar_flujo(proyecto_id)
            alcance, _solo_nodos = self._alcance_ejecucion(
                nodos, conexiones, hasta_nodo_id, desde_nodo_id
            )
            with self._cerrojo_ejecucion:
                if registro_en_curso is None:
                    if proyecto_id in self._ejecuciones_en_curso:
                        raise ValueError(
                            "Ya se está ejecutando la transformación de este proyecto."
                        )
                    registro_en_curso = self._registro_en_curso(alcance)
                    self._ejecuciones_en_curso[proyecto_id] = registro_en_curso
                else:
                    registro_en_curso["alcance"] = alcance
                    registro_en_curso["resumen"] = self._registro_en_curso(alcance)["resumen"]
            plan = self._plan_ejecucion(proyecto_id, hasta_nodo_id, desde_nodo_id)
            resultado = self._ejecutar_transformacion_interna(
                proyecto_id, registro_en_curso, plan)
            # F4 G5: tras ejecutar se comprueba la foto de cierre
            # (perezosa, idempotente, fecha real declarada). Solo
            # ejecución completa terminada y nunca desde Programar:
            # su módulo y su comportamiento no se tocan en F4.
            ejecucion = resultado.get("ejecucion") or {}
            if not _desde_programacion \
                    and alcance.get("tipo") == "completa" \
                    and ejecucion.get("estado") == "completada":
                try:
                    creadas = self.comprobar_fotos_cierre(proyecto_id)
                except Exception:
                    creadas = []
                if creadas:
                    resultado["fotos_historicas_creadas"] = creadas
            return resultado
        finally:
            if registro_en_curso is not None:
                with self._cerrojo_ejecucion:
                    if self._ejecuciones_en_curso.get(proyecto_id) is registro_en_curso:
                        self._ejecuciones_en_curso.pop(proyecto_id, None)

    def iniciar_ejecucion(
        self,
        proyecto_id: str,
        *,
        hasta_nodo_id: str | None = None,
        desde_nodo_id: str | None = None,
    ) -> dict:
        """Inicia la ejecución en segundo plano y devuelve su estado.

        Args:
            proyecto_id: id del proyecto.
            hasta_nodo_id: parcial «hasta» ese nodo y sus ancestros.
            desde_nodo_id: parcial «desde» ese nodo y sus descendientes.

        Returns:
            Estado de ejecución con progreso inicial y alcance.

        Raises:
            ValueError: si ya se está ejecutando, se piden los dos
                alcances, el nodo objetivo no existe o una entrada
                externa de «desde» no está ejecutada y al día. El
                alcance parcial se valida antes de lanzar el hilo para
                que el rechazo llegue en llano a quien lo pidió, no se
                pierda en segundo plano.
        """
        self._proyecto_o_error(proyecto_id)
        if proyecto_id in self._actualizaciones_en_curso:
            raise ValueError(
                "Se están actualizando las fuentes de esta salida: "
                "espera a que termine o detén la actualización "
                "antes de ejecutar."
            )
        alcance = _alcance_completa()
        if hasta_nodo_id is not None or desde_nodo_id is not None:
            alcance = self._plan_ejecucion(proyecto_id, hasta_nodo_id, desde_nodo_id)["alcance"]
        # La ejecución consta en curso ANTES de lanzar el hilo, en el
        # mismo cerrojo que comprueba el duplicado. Antes se esperaba
        # hasta 1 s a que el hilo se registrara y bajo carga ese plazo
        # vencía: se devolvía el estado anterior con «ejecutando»
        # falso y quien consultaba creía que ya había terminado
        # (test de disco lleno inestable en QA 0.10.2).
        with self._cerrojo_ejecucion:
            if proyecto_id in self._ejecuciones_en_curso:
                raise ValueError("Ya se está ejecutando la transformación de este proyecto.")
            registro_en_curso = self._registro_en_curso(alcance)
            self._ejecuciones_en_curso[proyecto_id] = registro_en_curso
            self._errores_ejecucion.pop(proyecto_id, None)

        def trabajar() -> None:
            try:
                self.ejecutar_transformacion(
                    proyecto_id,
                    hasta_nodo_id=hasta_nodo_id,
                    desde_nodo_id=desde_nodo_id,
                    _registro_previo=registro_en_curso,
                )
            except ValueError as fallo:
                self._errores_ejecucion[proyecto_id] = str(fallo)
            except Exception as fallo:  # disco lleno y demás: en llano, nunca en silencio
                self._errores_ejecucion[proyecto_id] = (
                    MENSAJE_SIN_ESPACIO
                    if es_error_espacio(fallo)
                    else "Algo ha fallado al ejecutar y no se ha guardado "
                    "el resultado nuevo; el anterior sigue ahí. Inténtalo de nuevo."
                )

        hilo = threading.Thread(target=trabajar, name=f"ejecucion-{proyecto_id}", daemon=True)
        hilo.start()
        return self.estado_ejecucion(proyecto_id)

    def detener_ejecucion(self, proyecto_id: str) -> dict:
        """Pide detener la ejecución en curso entre pasos.

        El paso que esté trabajando termina; los que faltan quedan
        omitidos y sus salidas conservan el resultado anterior marcado
        como antiguo. Nunca se presenta un resultado a medias como bueno.

        Args:
            proyecto_id: id del proyecto.

        Returns:
            Estado de ejecución tras pedir la detención.
        """
        self._proyecto_o_error(proyecto_id)
        en_curso = self._ejecuciones_en_curso.get(proyecto_id)
        if en_curso:
            en_curso["detener"].set()
            en_curso["resumen"] = "Deteniendo tras el paso en curso…"
        return self.estado_ejecucion(proyecto_id)

    # -- Programación automática (0.10.55) ------------------------------
    # Pestaña «6 · Programar», después de Informes. Una programación
    # repite la ejecución completa del proyecto a su hora del
    # sistema (0.10.62: la zona del equipo donde corre ETLMaster,
    # detectada en el servidor y declarada en la pestaña),
    # igual que pulsar «Ejecutar transformación»: recalcula las
    # salidas guardadas y no envía nada fuera ni exporta a ningún
    # sitio, así que respeta los permisos ya dados y no pide ninguno
    # nuevo. Solo funciona con la aplicación en marcha: el hilo
    # programador vive en este proceso y la pestaña lo declara. Lo
    # que tocaba con la aplicación cerrada queda en el historial como
    # omitido con su motivo, nunca se finge que se ejecutó.

    def _zona_programar(self):
        """Zona de Programar: la inyectada o la del sistema, al momento."""
        return self._zona_programar_inyectada or zona_sistema()

    def _programacion_o_error(self, proyecto_id: str, programacion_id: str) -> Programacion:
        """Obtiene una programación del proyecto o falla en llano.

        Args:
            proyecto_id: id del proyecto dueño.
            programacion_id: id de la programación.

        Returns:
            La programación.

        Raises:
            ValueError: si no existe en ese proyecto.
        """
        for programacion in self.repo.listar_programaciones(proyecto_id):
            if programacion.id == programacion_id:
                return programacion
        raise ValueError("Esa programación no existe en este proyecto.")

    @staticmethod
    def _etiqueta_ejecucion_programada(estado: str) -> str:
        """Estado del historial en palabras, nunca solo color o icono."""
        return {
            "en_curso": "En curso",
            "terminada": "✓ Terminada",
            "terminada_con_errores": "⚠ Terminada con errores",
            "con_error": "✕ No se pudo ejecutar",
            "omitida": "○ No se ejecutó",
        }.get(estado, estado)

    def _ejecucion_programada_dict(self, ejecucion: EjecucionProgramada, zona=None) -> dict:
        """Una vez del historial lista para la interfaz, en llano."""
        return {
            "id": ejecucion.id,
            "programacion_id": ejecucion.programacion_id,
            "origen": ejecucion.origen,
            "origen_texto": (
                "Prueba con «Ejecutar ahora»" if ejecucion.origen == "ahora" else "Por horario"
            ),
            "prevista_para": ejecucion.prevista_para.isoformat(),
            "prevista_texto": texto_instante(
                ejecucion.prevista_para, zona or self._zona_programar()
            ),
            "estado": ejecucion.estado,
            "etiqueta": self._etiqueta_ejecucion_programada(ejecucion.estado),
            "iniciada_en": ejecucion.iniciada_en.isoformat() if ejecucion.iniciada_en else None,
            "terminada_en": (
                ejecucion.terminada_en.isoformat() if ejecucion.terminada_en else None
            ),
            "resumen": ejecucion.resumen,
            "error": ejecucion.error,
        }

    def _programacion_dict(self, programacion: Programacion) -> dict:
        """Una programación lista para la interfaz, con su historial."""
        zona = self._zona_programar()
        horario = programacion.horario
        historial = self.repo.listar_ejecuciones_programadas(programacion.id, limite=20)
        return {
            "id": programacion.id,
            "proyecto_id": programacion.proyecto_id,
            "nombre": programacion.nombre,
            "frecuencia": horario.frecuencia,
            "hora": horario.hora_texto,
            "dia_semana": horario.dia_semana,
            "dia_mes": horario.dia_mes,
            "descripcion": horario.descripcion(zona),
            "activa": programacion.activa,
            "estado_texto": "Activa" if programacion.activa else "Pausada",
            "proxima_en": programacion.proxima_en.isoformat() if programacion.proxima_en else None,
            "proxima_texto": (
                texto_instante(programacion.proxima_en, zona)
                if programacion.activa and programacion.proxima_en
                else "Pausada: no se ejecutará hasta que la actives"
            ),
            "ultima_texto": (
                texto_instante(programacion.ultima_en, zona) if programacion.ultima_en else None
            ),
            "historial": [self._ejecucion_programada_dict(e, zona) for e in historial],
        }

    def listar_programaciones(self, proyecto_id: str) -> dict:
        """Programaciones del proyecto con historial y límite declarado.

        Args:
            proyecto_id: id del proyecto activo.

        Returns:
            Dict con las programaciones, la zona del sistema
            detectada y los textos de límite que la pestaña enseña
            tal cual (solo con la app en marcha, hora del sistema,
            sin enviar datos fuera).
        """
        self._proyecto_o_error(proyecto_id)
        zona = self._zona_programar()
        return {
            "zona_horaria": nombre_zona(zona),
            "etiqueta_hora": etiqueta_hora_sistema(zona),
            "programaciones": [
                self._programacion_dict(p) for p in self.repo.listar_programaciones(proyecto_id)
            ],
            "limite": (
                "Solo se ejecuta con ETLMaster en marcha en este equipo: "
                "si cierras la aplicación, a su hora no se ejecutará y "
                "quedará apuntado en el historial como no ejecutado. "
                "No hay ningún servicio en segundo plano fuera de la "
                "aplicación."
            ),
            "que_hace": (
                "Cada vez ejecuta el proyecto entero, como al pulsar "
                "«Ejecutar transformación» en Trabajo: recalcula las "
                "salidas guardadas con los datos ya cargados. No envía "
                "nada fuera, no exporta a ningún sitio y no recarga "
                "fuentes: para datos nuevos, cárgalos en «2 · Llegada "
                "de datos»."
            ),
        }

    @staticmethod
    def _horario_desde_datos(datos: dict) -> Horario:
        """Horario desde lo que manda la interfaz, con errores en llano.

        Args:
            datos: frecuencia, hora «HH:MM», dia_semana y dia_mes.

        Returns:
            El horario validado.

        Raises:
            ValueError: si la hora no es «HH:MM» o falta el día que
                pide la frecuencia.
        """
        hora_texto = str(datos.get("hora") or "").strip()
        partes = hora_texto.split(":")
        try:
            hora, minuto = int(partes[0]), int(partes[1])
            if len(partes) != 2:
                raise ValueError
        except (ValueError, IndexError):
            raise ValueError(
                "Elige la hora como HH:MM, por ejemplo 07:30, en hora del sistema de este equipo."
            ) from None
        return Horario(
            frecuencia=str(datos.get("frecuencia") or ""),
            hora=hora,
            minuto=minuto,
            dia_semana=datos.get("dia_semana"),
            dia_mes=datos.get("dia_mes"),
        )

    def crear_programacion(self, proyecto_id: str, datos: dict) -> dict:
        """Crea una programación activa con su próxima vez calculada.

        Args:
            proyecto_id: id del proyecto activo.
            datos: nombre, frecuencia, hora, dia_semana y dia_mes.

        Returns:
            La programación creada, lista para la interfaz.
        """
        self._proyecto_o_error(proyecto_id)
        ahora = self._ahora()
        horario = self._horario_desde_datos(datos)
        programacion = Programacion(
            id=_nuevo_id(),
            proyecto_id=proyecto_id,
            nombre=str(datos.get("nombre") or ""),
            horario=horario,
            activa=True,
            creada_en=ahora,
            proxima_en=proxima_ejecucion(horario, ahora, self._zona_programar()),
        )
        self.repo.guardar_programacion(programacion)
        self._actividad_segura(
            proyecto_id,
            f"Programación creada: «{programacion.nombre}», "
            f"{horario.descripcion(self._zona_programar())}.",
            ahora,
        )
        return self._programacion_dict(programacion)

    def editar_programacion(self, proyecto_id: str, programacion_id: str, datos: dict) -> dict:
        """Edita nombre u horario; la próxima vez se recalcula desde ahora.

        Args:
            proyecto_id: id del proyecto activo.
            programacion_id: id de la programación.
            datos: nombre, frecuencia, hora, dia_semana y dia_mes.

        Returns:
            La programación editada, lista para la interfaz.
        """
        self._proyecto_o_error(proyecto_id)
        actual = self._programacion_o_error(proyecto_id, programacion_id)
        ahora = self._ahora()
        horario = self._horario_desde_datos(datos)
        editada = Programacion(
            id=actual.id,
            proyecto_id=proyecto_id,
            nombre=str(datos.get("nombre") or actual.nombre),
            horario=horario,
            activa=actual.activa,
            creada_en=actual.creada_en,
            proxima_en=(
                proxima_ejecucion(horario, ahora, self._zona_programar()) if actual.activa else None
            ),
            ultima_en=actual.ultima_en,
        )
        self.repo.guardar_programacion(editada)
        return self._programacion_dict(editada)

    def activar_programacion(self, proyecto_id: str, programacion_id: str, activa: bool) -> dict:
        """Activa o pausa una programación.

        Al activar, la próxima vez se calcula desde ahora: lo que
        tocaba mientras estaba pausada no se ejecuta de golpe ni
        queda como omitido, porque pausar fue decisión de la persona.

        Args:
            proyecto_id: id del proyecto activo.
            programacion_id: id de la programación.
            activa: True para activar, False para pausar.

        Returns:
            La programación actualizada, lista para la interfaz.
        """
        self._proyecto_o_error(proyecto_id)
        actual = self._programacion_o_error(proyecto_id, programacion_id)
        ahora = self._ahora()
        actualizada = Programacion(
            id=actual.id,
            proyecto_id=proyecto_id,
            nombre=actual.nombre,
            horario=actual.horario,
            activa=bool(activa),
            creada_en=actual.creada_en,
            proxima_en=(
                proxima_ejecucion(actual.horario, ahora, self._zona_programar()) if activa else None
            ),
            ultima_en=actual.ultima_en,
        )
        self.repo.guardar_programacion(actualizada)
        return self._programacion_dict(actualizada)

    def borrar_programacion(self, proyecto_id: str, programacion_id: str) -> dict:
        """Borra una programación y su historial; el proyecto no se toca.

        Args:
            proyecto_id: id del proyecto activo.
            programacion_id: id de la programación.

        Returns:
            Confirmación en llano.
        """
        self._proyecto_o_error(proyecto_id)
        actual = self._programacion_o_error(proyecto_id, programacion_id)
        self.repo.borrar_programacion(programacion_id)
        return {"ok": True, "mensaje": f"Programación «{actual.nombre}» eliminada."}

    def _guardar_programacion_tras_tocar(
        self, programacion: Programacion, prevista: datetime, ahora: datetime
    ) -> None:
        """Avanza la próxima vez tras tocar, sin perder el ritmo.

        La próxima se calcula desde la hora prevista (no desde que
        terminó), así una ejecución larga no desplaza el horario; si
        aun así quedara en el pasado (app cerrada varios días), se
        salta a la primera futura y las veces intermedias no se
        ejecutan de golpe: la omitida ya consta en el historial.

        Si durante la ejecución la persona pausó, editó o borró la
        programación, manda lo que hizo ella: guardar con los datos
        de antes la resucitaba activa, pisaba la edición o recreaba
        la borrada. Solo se anota la última vez sobre lo que haya.
        """
        actual = next(
            (
                guardada
                for guardada in self.repo.listar_programaciones(programacion.proyecto_id)
                if guardada.id == programacion.id
            ),
            None,
        )
        if actual is None:
            return
        if (actual.nombre, actual.horario, actual.activa, actual.proxima_en) != (
            programacion.nombre,
            programacion.horario,
            programacion.activa,
            programacion.proxima_en,
        ):
            self.repo.guardar_programacion(
                Programacion(
                    id=actual.id,
                    proyecto_id=actual.proyecto_id,
                    nombre=actual.nombre,
                    horario=actual.horario,
                    activa=actual.activa,
                    creada_en=actual.creada_en,
                    proxima_en=actual.proxima_en,
                    ultima_en=prevista,
                )
            )
            return
        proxima = proxima_ejecucion(programacion.horario, prevista, self._zona_programar())
        if proxima <= ahora:
            proxima = proxima_ejecucion(programacion.horario, ahora, self._zona_programar())
        self.repo.guardar_programacion(
            Programacion(
                id=programacion.id,
                proyecto_id=programacion.proyecto_id,
                nombre=programacion.nombre,
                horario=programacion.horario,
                activa=programacion.activa,
                creada_en=programacion.creada_en,
                proxima_en=proxima if programacion.activa else None,
                ultima_en=prevista,
            )
        )

    def _ejecutar_programacion(
        self,
        programacion: Programacion,
        prevista: datetime,
        origen: str,
        *,
        vez_previa: EjecucionProgramada | None = None,
        registro_previo: dict | None = None,
    ) -> EjecucionProgramada:
        """Ejecuta una vez y deja el resultado en el historial.

        Reutiliza ``ejecutar_transformacion`` tal cual: misma
        ejecución completa que la manual, con sus salidas guardadas y
        sin enviar nada fuera. Si el proyecto ya se está ejecutando o
        está archivado, la vez queda omitida con su motivo en llano.

        Args:
            programacion: programación que toca o se prueba.
            prevista: instante en que tocaba (o ahora, en la prueba).
            origen: programada o ahora.

        Returns:
            La vez del historial ya cerrada con su resultado.
        """
        proyecto = self.repo.obtener_proyecto(programacion.proyecto_id)
        motivo_omitida = None
        if proyecto is None or proyecto.eliminado_en is not None:
            motivo_omitida = (
                "No se ejecutó: el proyecto está en la papelera. "
                "Restáuralo desde «1 · Proyectos» si quieres que vuelva "
                "a ejecutarse."
            )
        elif proyecto.archivado:
            motivo_omitida = (
                "No se ejecutó: el proyecto está archivado. "
                "Desarchívalo desde «1 · Proyectos» si quieres que "
                "vuelva a ejecutarse."
            )
        elif registro_previo is None and programacion.proyecto_id in self._ejecuciones_en_curso:
            motivo_omitida = (
                "No se ejecutó: el proyecto ya se estaba ejecutando en "
                "ese momento. La próxima vez por horario sigue en pie."
            )
        if motivo_omitida is not None:
            # Si la prueba ya constaba en curso (vez_previa), se cierra
            # ESA vez como omitida, no se crea otra: crear una nueva
            # dejaba la primera en_curso para siempre. Y el registro
            # en curso que reservó ejecutar_programacion_ahora se
            # libera aquí, porque ejecutar_transformacion (que es
            # quien lo libera en el camino normal) no llega a correr;
            # sin esto el proyecto quedaba bloqueado tras desarchivar.
            if registro_previo is not None:
                with self._cerrojo_ejecucion:
                    if self._ejecuciones_en_curso.get(programacion.proyecto_id) is registro_previo:
                        self._ejecuciones_en_curso.pop(programacion.proyecto_id, None)
            vez = EjecucionProgramada(
                id=vez_previa.id if vez_previa is not None else _nuevo_id(),
                programacion_id=programacion.id,
                proyecto_id=programacion.proyecto_id,
                origen=origen,
                prevista_para=prevista,
                estado="omitida",
                error=motivo_omitida,
            )
            self.repo.guardar_ejecucion_programada(vez)
            return vez
        vez = vez_previa or EjecucionProgramada(
            id=_nuevo_id(),
            programacion_id=programacion.id,
            proyecto_id=programacion.proyecto_id,
            origen=origen,
            prevista_para=prevista,
            estado="en_curso",
            iniciada_en=self._ahora(),
        )
        if vez_previa is None:
            self.repo.guardar_ejecucion_programada(vez)
        try:
            if registro_previo is None:
                resultado = self.ejecutar_transformacion(
                    programacion.proyecto_id, _desde_programacion=True)
            else:
                resultado = self.ejecutar_transformacion(
                    programacion.proyecto_id, _registro_previo=registro_previo,
                    _desde_programacion=True,
                )
        except ValueError as fallo:
            cerrada = EjecucionProgramada(
                id=vez.id,
                programacion_id=vez.programacion_id,
                proyecto_id=vez.proyecto_id,
                origen=origen,
                prevista_para=prevista,
                estado="con_error",
                iniciada_en=vez.iniciada_en,
                terminada_en=self._ahora(),
                error=str(fallo) or "No se ha podido ejecutar el proyecto.",
            )
        except Exception as fallo:  # disco lleno y demás: en llano, nunca en silencio
            cerrada = EjecucionProgramada(
                id=vez.id,
                programacion_id=vez.programacion_id,
                proyecto_id=vez.proyecto_id,
                origen=origen,
                prevista_para=prevista,
                estado="con_error",
                iniciada_en=vez.iniciada_en,
                terminada_en=self._ahora(),
                error=(
                    MENSAJE_SIN_ESPACIO
                    if es_error_espacio(fallo)
                    else "Algo ha fallado al ejecutar y no se ha guardado "
                    "el resultado nuevo; el anterior sigue ahí."
                ),
            )
        else:
            estado_ejecucion = resultado.get("ejecucion", {}).get("estado", "")
            cerrada = EjecucionProgramada(
                id=vez.id,
                programacion_id=vez.programacion_id,
                proyecto_id=vez.proyecto_id,
                origen=origen,
                prevista_para=prevista,
                estado=(
                    "terminada" if estado_ejecucion == "completada" else "terminada_con_errores"
                ),
                iniciada_en=vez.iniciada_en,
                terminada_en=self._ahora(),
                resumen=resultado.get("resumen", ""),
            )
        self.repo.guardar_ejecucion_programada(cerrada)
        return cerrada

    def ejecutar_programacion_ahora(self, proyecto_id: str, programacion_id: str) -> dict:
        """Prueba una programación ya, sin mover su próxima por horario.

        Corre en segundo plano como la ejecución manual y queda en el
        historial como prueba, para que la persona compruebe que
        funciona antes de fiarse del horario.

        Args:
            proyecto_id: id del proyecto activo.
            programacion_id: id de la programación.

        Returns:
            La programación con la prueba en curso en su historial.

        Raises:
            ValueError: si el proyecto ya se está ejecutando.
        """
        self._proyecto_o_error(proyecto_id)
        programacion = self._programacion_o_error(proyecto_id, programacion_id)
        ahora = self._ahora()
        # La prueba consta en curso ANTES de lanzar el hilo, como la
        # ejecución manual: si no, la respuesta volvía con el
        # historial vacío y una revisión por horario en ese hueco
        # chocaba con la prueba y quedaba «con error» en vez de
        # omitida con su motivo.
        with self._cerrojo_ejecucion:
            if proyecto_id in self._ejecuciones_en_curso:
                raise ValueError(
                    "Ya se está ejecutando la transformación de este "
                    "proyecto: espera a que termine para probar la "
                    "programación."
                )
            registro_en_curso = self._registro_en_curso(_alcance_completa())
            self._ejecuciones_en_curso[proyecto_id] = registro_en_curso
        vez = EjecucionProgramada(
            id=_nuevo_id(),
            programacion_id=programacion.id,
            proyecto_id=proyecto_id,
            origen="ahora",
            prevista_para=ahora,
            estado="en_curso",
            iniciada_en=ahora,
        )

        def trabajar() -> None:
            try:
                self._ejecutar_programacion(
                    programacion,
                    ahora,
                    "ahora",
                    vez_previa=vez,
                    registro_previo=registro_en_curso,
                )
            finally:
                # Red de seguridad: pase lo que pase en el hilo, el
                # proyecto no queda bloqueado como «en curso».
                with self._cerrojo_ejecucion:
                    if self._ejecuciones_en_curso.get(proyecto_id) is registro_en_curso:
                        self._ejecuciones_en_curso.pop(proyecto_id, None)

        hilo = threading.Thread(
            target=trabajar, name=f"programacion-{programacion_id}", daemon=True
        )
        try:
            self.repo.guardar_ejecucion_programada(vez)
            hilo.start()
        except Exception:
            # Si guardar la vez o arrancar el hilo falla, el proyecto
            # no queda bloqueado como «en curso» para siempre ni la
            # vez abierta: se libera y se cierra con error.
            with self._cerrojo_ejecucion:
                if self._ejecuciones_en_curso.get(proyecto_id) is registro_en_curso:
                    self._ejecuciones_en_curso.pop(proyecto_id, None)
            vez_cerrada = replace(
                vez,
                estado="con_error",
                terminada_en=self._ahora(),
                error="No se ha podido arrancar la prueba de la programación.",
            )
            with contextlib.suppress(Exception):
                self.repo.guardar_ejecucion_programada(vez_cerrada)
            raise ValueError(
                "No se ha podido arrancar la prueba de la programación; "
                "el proyecto no queda bloqueado. Inténtalo de nuevo."
            ) from None
        return self._programacion_dict(programacion)

    def _veces_que_tocaba(
        self, programacion: Programacion, prevista: datetime, ahora: datetime
    ) -> int:
        """Cuántas veces tocaba entre la prevista y ahora, con tope."""
        veces = 1
        siguiente = prevista
        while veces < 10_000:
            siguiente = proxima_ejecucion(programacion.horario, siguiente, self._zona_programar())
            if siguiente > ahora:
                break
            veces += 1
        return veces

    def _cuenta_activa_para_programador(self) -> bool:
        """Si la cuenta sigue activa en la base de cuentas (servidor).

        En local no hay cuenta y siempre vale. Si la comprobación
        falla (base de cuentas ilegible), no se ejecuta nada en esta
        revisión y la siguiente lo reintenta: ejecutar a ciegas una
        cuenta quizá desactivada es peor que esperar unos segundos.
        """
        comprobar = getattr(self, "comprobar_cuenta_activa", None)
        if comprobar is None:
            return True
        try:
            return bool(comprobar())
        except Exception:
            return False

    def revisar_programaciones(
        self, ahora: datetime | None = None, *, al_arrancar: bool = False
    ) -> list[dict]:
        # Exclusión con restaurar/desactivar: marcar «revisando» y
        # mirar «suspendido» es atómico; quien restaura/desactiva
        # comprueba «revisando» y suspende con el mismo cerrojo, así
        # no hay hueco entre comprobar y arrancar una ejecución.
        with self._cerrojo_estado_programador:
            if getattr(self, "suspendido", False) or self._programador_revisando:
                return []
            self._programador_revisando = True
            self._revision_terminada.clear()
        try:
            return self._revisar_programaciones(ahora, al_arrancar=al_arrancar)
        finally:
            with self._cerrojo_estado_programador:
                self._programador_revisando = False
            self._revision_terminada.set()

    def _revisar_programaciones(
        self, ahora: datetime | None = None, *, al_arrancar: bool = False
    ) -> list[dict]:
        """Ejecuta lo que toca ahora; al arrancar, apunta lo omitido.

        Con la aplicación en marcha el programador llama aquí cada
        pocos segundos y lo vencido se ejecuta. En la primera
        revisión tras arrancar, lo que venció hace más de dos minutos
        (la aplicación estaba cerrada) no se ejecuta de golpe: queda
        omitido en el historial con su motivo y la próxima vez se
        recalcula. Dos minutos de margen cubren un reinicio rápido.

        Args:
            ahora: instante de la revisión; por defecto, el reloj.
            al_arrancar: True solo en la primera revisión del proceso.

        Returns:
            Las veces cerradas en esta revisión, en llano.
        """
        if getattr(self, "suspendido", False):
            return []
        if not self._cuenta_activa_para_programador():
            return []
        ahora = ahora or self._ahora()
        if ahora.tzinfo is None:
            ahora = ahora.replace(tzinfo=UTC)
        cerradas: list[dict] = []
        if not hasattr(self.repo, "listar_programaciones_activas"):
            return cerradas
        for programacion in self.repo.listar_programaciones_activas():
            if getattr(self, "suspendido", False):
                break
            # La lista es una foto del principio de la revisión: si
            # mientras se ejecutaba otra la persona pausó, borró o
            # editó esta, manda lo que hizo ella y no se ejecuta la
            # versión de la foto.
            vigente = next(
                (
                    guardada
                    for guardada in self.repo.listar_programaciones(programacion.proyecto_id)
                    if guardada.id == programacion.id
                ),
                None,
            )
            if vigente is None or not vigente.activa:
                continue
            if (vigente.nombre, vigente.horario, vigente.proxima_en) != (
                programacion.nombre,
                programacion.horario,
                programacion.proxima_en,
            ):
                continue
            # Revalidar también entre programaciones: desactivar la
            # cuenta (panel o CLI en otro proceso) mientras se
            # ejecutaba la anterior para las siguientes, sin tocar su
            # próxima vez ni inventar historial. Al reactivarla, la
            # revisión siguiente vuelve a ejecutar lo que toque.
            if not self._cuenta_activa_para_programador():
                break
            programacion = vigente
            prevista = programacion.proxima_en
            vez_cerrada = False
            try:
                if prevista is None:
                    # Activa sin próxima (dato antiguo o editado a mano):
                    # se le calcula la primera futura, sin ejecutar nada.
                    self.repo.guardar_programacion(
                        Programacion(
                            id=programacion.id,
                            proyecto_id=programacion.proyecto_id,
                            nombre=programacion.nombre,
                            horario=programacion.horario,
                            activa=True,
                            creada_en=programacion.creada_en,
                            proxima_en=proxima_ejecucion(
                                programacion.horario, ahora, self._zona_programar()
                            ),
                            ultima_en=programacion.ultima_en,
                        )
                    )
                    continue
                if prevista > ahora:
                    continue
                veces = self._veces_que_tocaba(programacion, prevista, ahora)
                if al_arrancar and prevista < ahora - timedelta(minutes=2):
                    nota_veces = (
                        f" Tocaba {veces} veces en ese tiempo y ninguna se ha ejecutado de golpe."
                        if veces > 1
                        else ""
                    )
                    vez = EjecucionProgramada(
                        id=_nuevo_id(),
                        programacion_id=programacion.id,
                        proyecto_id=programacion.proyecto_id,
                        origen="programada",
                        prevista_para=prevista,
                        estado="omitida",
                        error=(
                            "No se ejecutó: tocaba el "
                            f"{texto_instante(prevista, self._zona_programar())} y ETLMaster "
                            "no estaba en marcha. Solo se ejecuta con la "
                            f"aplicación abierta en este equipo.{nota_veces}"
                        ),
                    )
                    self.repo.guardar_ejecucion_programada(vez)
                    vez_cerrada = True
                    cerradas.append(self._ejecucion_programada_dict(vez))
                else:
                    vez = self._ejecutar_programacion(programacion, prevista, "programada")
                    if veces > 1 and vez.estado in ("terminada", "terminada_con_errores"):
                        # Se ejecuta una vez, no N de golpe: las demás
                        # veces constan como omitidas en el resumen.
                        vez = EjecucionProgramada(
                            id=vez.id,
                            programacion_id=vez.programacion_id,
                            proyecto_id=vez.proyecto_id,
                            origen=vez.origen,
                            prevista_para=vez.prevista_para,
                            estado=vez.estado,
                            iniciada_en=vez.iniciada_en,
                            terminada_en=vez.terminada_en,
                            resumen=(
                                f"{vez.resumen} Tocaba {veces} veces desde la "
                                "última revisión: se ha ejecutado una y las "
                                "demás han quedado omitidas."
                            ).strip(),
                            error=vez.error,
                        )
                        self.repo.guardar_ejecucion_programada(vez)
                    vez_cerrada = True
                    cerradas.append(self._ejecucion_programada_dict(vez))
                self._guardar_programacion_tras_tocar(programacion, prevista, ahora)
            except Exception:
                # Un fallo inesperado en una programación no puede
                # tumbar la revisión ni dejar sin ejecutar a las demás
                # en cada pasada: consta con error, avanza su próxima
                # vez y se sigue con la siguiente.
                # Si la vez ya se cerró y guardó, un fallo después
                # (p. ej. al avanzar la próxima) no inventa otra vez
                # «con_error» falsa para la misma prevista.
                if prevista is not None and prevista <= ahora and not vez_cerrada:
                    with contextlib.suppress(Exception):
                        vez = EjecucionProgramada(
                            id=_nuevo_id(),
                            programacion_id=programacion.id,
                            proyecto_id=programacion.proyecto_id,
                            origen="programada",
                            prevista_para=prevista,
                            estado="con_error",
                            terminada_en=ahora,
                            error=(
                                "Algo ha fallado al revisar esta programación "
                                "y esta vez no se ha ejecutado. La próxima "
                                "vez por horario sigue en pie."
                            ),
                        )
                        self.repo.guardar_ejecucion_programada(vez)
                        cerradas.append(self._ejecucion_programada_dict(vez))
                    with contextlib.suppress(Exception):
                        self._guardar_programacion_tras_tocar(programacion, prevista, ahora)
        return cerradas

    def iniciar_programador(self, intervalo_segundos: float = 20.0) -> None:
        """Arranca el hilo que revisa si toca alguna programación.

        Lo llama el arranque de la aplicación (CLI), no los tests:
        mientras el proceso vive, cada pocos segundos se ejecuta lo
        que toque. Al parar el proceso, deja de ejecutarse, y eso es
        exactamente el límite que declara la pestaña.

        Args:
            intervalo_segundos: cada cuánto se revisa.
        """
        with self._cerrojo_programador:
            if self._hilo_programador is not None and self._hilo_programador.is_alive():
                return
            self._detener_programador.clear()

            def bucle() -> None:
                primera = True
                while not self._detener_programador.is_set():
                    # Una revisión que falla no tumba la aplicación:
                    # la siguiente lo reintenta y cada vez que toca
                    # queda en su historial.
                    with contextlib.suppress(Exception):
                        self.revisar_programaciones(al_arrancar=primera)
                    primera = False
                    self._detener_programador.wait(intervalo_segundos)

            self._hilo_programador = threading.Thread(
                target=bucle, name="programador-etlmaster", daemon=True
            )
            self._hilo_programador.start()

    def detener_programador(self) -> None:
        """Para el hilo programador (cierre ordenado y tests)."""
        self._detener_programador.set()
        hilo = self._hilo_programador
        if hilo is not None and hilo.is_alive() and hilo is not threading.current_thread():
            hilo.join(timeout=5)

    def _ejecutar_transformacion_interna(
        self, proyecto_id: str, en_curso: dict, plan: dict
    ) -> dict:
        """Ejecuta el alcance, guarda con presupuesto y registra en llano.

        Solo se guardan resultados de los nodos del alcance: en una
        parcial, las demás ramas conservan su resultado y su estado
        (cambios sin ejecutar si lo estaban, nunca al día por arrastre).
        El resumen cuenta las salidas realmente al día tras ejecutar,
        incluidas las que ya lo estaban fuera del alcance.

        Args:
            proyecto_id: id del proyecto.
            en_curso: registro vivo de progreso y señal de detención.
            plan: alcance validado de ``_plan_ejecucion``.

        Returns:
            Dict con la ejecución guardada (con su alcance) y la vigencia
            por nodo.
        """
        nodos = plan["nodos"]
        conexiones = plan["conexiones"]
        huellas = plan["huellas"]
        alcance = plan["alcance"]
        solo_nodos = plan["solo_nodos"]
        reutilizables = plan["reutilizables"]
        nodos_alcance = [
            nodo
            for nodo in nodos
            if nodo.padre_id is None and (solo_nodos is None or nodo.id in solo_nodos)
        ]
        hay_fuera = len(nodos_alcance) < len([nodo for nodo in nodos if nodo.padre_id is None])
        salidas = self.repo.listar_salidas(proyecto_id)
        salida_por_nodo = {salida.nodo_id: salida for salida in salidas}
        # Vigencia y conteos guardados de antes, para contar con honestidad
        # las salidas al día fuera del alcance tras la parcial.
        resultados_previos = self.repo.listar_resultados_paso(proyecto_id)
        vigencia_previa = self._vigencia_nodos(proyecto_id, nodos, conexiones, resultados_previos)
        completados_previos, _intentos = self._ultimo_por_nodo(resultados_previos)
        registro: list[dict] = en_curso["registro"]
        if plan.get("aviso_espacio"):
            registro.append(
                {
                    "nodo_id": "",
                    "nombre": "Espacio en disco",
                    "estado": "aviso",
                    "texto": f"⚠ {plan['aviso_espacio']}",
                }
            )

        def al_empezar(nodo: Nodo, paso: int, total: int) -> None:
            en_curso["paso_actual"] = paso
            en_curso["pasos_total"] = total
            en_curso["paso_nombre"] = nodo.nombre
            en_curso["resumen"] = f"Ejecutando paso {paso} de {total}: «{nodo.nombre}»…"
            registro.append(
                {
                    "nodo_id": nodo.id,
                    "nombre": nodo.nombre,
                    "estado": "ejecutando",
                    "texto": f"Ejecutando «{nodo.nombre}»…",
                }
            )

        def al_terminar(nodo: Nodo, resultado: ResultadoNodo, paso: int, total: int) -> None:
            texto = self._texto_paso(nodo, resultado)
            for entrada in registro:
                if entrada["nodo_id"] == nodo.id and entrada["estado"] == "ejecutando":
                    entrada["estado"] = resultado.estado
                    entrada["texto"] = texto
                    entrada["filas_entrada"] = resultado.filas_entrada
                    entrada["filas_salida"] = resultado.num_filas_salida
                    entrada["filas_error"] = resultado.num_filas_error
                    entrada["duracion_ms"] = resultado.duracion_ms
                    break

        iniciada = self._ahora()
        inicio_mono = time.perf_counter()
        # Solo se leen las fuentes cuyo nodo se va a ejecutar de verdad:
        # una fuente reutilizada ya trae su resultado guardado.
        fuentes_necesarias = {
            nodo.fuente_id
            for nodo in nodos_alcance
            if nodo.tipo == "fuente" and nodo.id not in reutilizables and nodo.fuente_id
        }
        resultados = ejecutar_flujo(
            nodos,
            conexiones,
            self._tablas_fuente(proyecto_id, solo_fuentes=fuentes_necesarias),
            solo_nodos=solo_nodos,
            reutilizables=reutilizables,
            al_empezar_paso=al_empezar,
            al_terminar_paso=al_terminar,
            debe_detener=en_curso["detener"].is_set,
        )
        duracion_ms = int((time.perf_counter() - inicio_mono) * 1000)
        terminada = self._ahora()
        detenido = en_curso["detener"].is_set() and any(
            resultado.estado == "omitido" and "detenida" in resultado.motivo
            for resultado in resultados.values()
        )
        fallos = [n for n in nodos_alcance if resultados[n.id].estado == "error"]
        parciales = [n for n in nodos_alcance if resultados[n.id].estado == "parcial"]
        omitidos = [n for n in nodos_alcance if resultados[n.id].estado == "omitido"]
        sin_conectar = [n for n in nodos_alcance if resultados[n.id].estado == "sin_conectar"]
        # Salidas completadas en esta pasada y salidas realmente al día
        # tras ella: una salida fuera del alcance que ya estaba al día
        # sigue al día, y una del alcance que no se completó solo sigue
        # al día si su resultado guardado ya era el vigente.
        salidas_completadas = [
            salida
            for salida in salidas
            if resultados.get(salida.nodo_id) is not None
            and resultados[salida.nodo_id].estado in ("completado", "parcial")
        ]
        salidas_ok = [
            salida
            for salida in salidas
            if salida in salidas_completadas
            or vigencia_previa.get(salida.nodo_id, {}).get("codigo") in ("actual", "parcial")
        ]

        def filas_de(salida: Salida) -> tuple[int, int]:
            """Filas buenas y en error de una salida al día, tras ejecutar."""
            resultado = resultados.get(salida.nodo_id)
            if resultado is not None and resultado.estado in ("completado", "parcial"):
                return resultado.num_filas_salida, resultado.num_filas_error
            guardado = completados_previos.get(salida.nodo_id)
            if guardado is not None:
                return guardado.filas_salida, guardado.total_filas_error
            return 0, 0

        filas_salida = sum(filas_de(salida)[0] for salida in salidas_ok)
        filas_error = sum(filas_de(salida)[1] for salida in salidas_ok)
        parcial = alcance["tipo"] != "completa"
        coletilla = " Las demás ramas no se han ejecutado." if parcial and hay_fuera else ""
        if detenido:
            estado_ejecucion = "detenida"
            if parcial:
                texto_resumen = (
                    f"Ejecución parcial {alcance['tipo']} «{alcance['nodo_nombre']}» "
                    "detenida: los pasos terminados quedaron guardados y el "
                    "resto del alcance conserva su resultado anterior." + coletilla
                )
            else:
                texto_resumen = (
                    "Ejecución detenida: los pasos terminados quedaron guardados "
                    "y el resto conserva su resultado anterior."
                )
        elif fallos or omitidos or sin_conectar or parciales:
            estado_ejecucion = "completada_con_errores"
            partes = []
            if fallos:
                partes.append(
                    f"{len(fallos)} {_plural(len(fallos), 'paso con error', 'pasos con error')}"
                )
            if omitidos:
                partes.append(
                    f"{len(omitidos)} {_plural(len(omitidos), 'paso omitido', 'pasos omitidos')}"
                )
            if sin_conectar:
                partes.append(
                    f"{len(sin_conectar)} "
                    f"{_plural(len(sin_conectar), 'paso sin conectar', 'pasos sin conectar')}"
                )
            if parciales:
                partes.append(
                    f"{len(parciales)} "
                    f"{_plural(len(parciales), 'repetición parcial', 'repeticiones parciales')}"
                )
            cabecera = (
                f"Ejecución parcial {alcance['tipo']} «{alcance['nodo_nombre']}» "
                "terminada con avisos: "
                if parcial
                else "Ejecución terminada con avisos: "
            )
            texto_resumen = (
                cabecera
                + ", ".join(partes)
                + f". Salidas al día: {len(salidas_ok)} de {len(salidas)}."
                + coletilla
            )
        else:
            estado_ejecucion = "completada"
            if parcial:
                texto_resumen = (
                    f"✓ Ejecutado {alcance['tipo']} «{alcance['nodo_nombre']}»: "
                    f"{_miles(filas_salida)} {_plural(filas_salida, 'fila', 'filas')} en "
                    f"{len(salidas_ok)} "
                    f"{_plural(len(salidas_ok), 'salida al día', 'salidas al día')} "
                    f"de {len(salidas)}" + "." + coletilla
                )
            else:
                texto_resumen = (
                    f"✓ Ejecutado: {_miles(filas_salida)} "
                    f"{_plural(filas_salida, 'fila', 'filas')} en "
                    f"{len(salidas_ok)} {_plural(len(salidas_ok), 'salida', 'salidas')}" + "."
                )
        ejecucion_id = _nuevo_id()
        guardados = self._preparar_resultados_guardados(
            proyecto_id,
            ejecucion_id,
            nodos_alcance,
            resultados,
            huellas,
            salida_por_nodo,
            terminada,
        )
        ejecucion = Ejecucion(
            id=ejecucion_id,
            proyecto_id=proyecto_id,
            estado=estado_ejecucion,
            iniciada_en=iniciada,
            terminada_en=terminada,
            duracion_ms=duracion_ms,
            resumen={
                "texto": texto_resumen,
                "filas_salida": filas_salida,
                "filas_error": filas_error,
                "salidas_al_dia": len(salidas_ok),
                "salidas_total": len(salidas),
                "pasos_error": len(fallos),
                "pasos_omitidos": len(omitidos),
                "pasos_sin_conectar": len(sin_conectar),
                "pasos_parciales": len(parciales),
                "alcance": alcance,
            },
            registro=tuple(registro),
        )
        self.repo.guardar_ejecucion(ejecucion, guardados)
        # Esquema guardado de cada salida completada en esta pasada,
        # desde su resultado; las demás conservan el suyo.
        if salidas_completadas:
            self.repo.guardar_salidas(
                proyecto_id,
                [
                    Salida(
                        id=salida.id,
                        proyecto_id=salida.proyecto_id,
                        nodo_id=salida.nodo_id,
                        nombre=salida.nombre,
                        nombre_propio=salida.nombre_propio,
                        esquema=(
                            tuple(resultados[salida.nodo_id].tabla.columnas)
                            if salida in salidas_completadas
                            else tuple(salida.esquema)
                        ),
                    )
                    for salida in salidas
                ],
            )
        self._actividad_segura(proyecto_id, texto_resumen, terminada)
        return {
            "ejecucion": {
                "fecha": terminada.isoformat(),
                "estado": estado_ejecucion,
                "etiqueta": {
                    "completada": "✓ Ejecutado",
                    "completada_con_errores": "⚠ Ejecutado con errores",
                    "detenida": "■ Ejecución detenida",
                }.get(estado_ejecucion, estado_ejecucion),
                "duracion_ms": duracion_ms,
                "filas_salida": filas_salida,
                "filas_error": filas_error,
                "resumen": texto_resumen,
                "alcance": alcance,
            },
            "resumen": texto_resumen,
            "registro": list(registro),
            "alcance": alcance,
            "nodos": self._vigencia_nodos(proyecto_id, nodos, conexiones),
        }

    @staticmethod
    def _texto_paso(nodo: Nodo, resultado: ResultadoNodo) -> str:
        """Línea en llano de un paso para el registro de ejecución.

        Args:
            nodo: nodo ejecutado.
            resultado: su resultado con estado y conteos.

        Returns:
            Texto como «✓ «Limpiar» — entraron 100, salieron 98, 2 en error».
        """
        if resultado.estado == "error":
            return f"✕ {resultado.motivo or f'«{nodo.nombre}» falló.'}"
        if resultado.estado == "sin_conectar":
            return f"○ «{nodo.nombre}» sin conectar: no se ejecutó."
        if resultado.estado == "omitido":
            return f"○ {resultado.motivo or f'«{nodo.nombre}» no se ejecutó.'}"
        if resultado.estado == "parcial":
            return (
                f"◐ «{nodo.nombre}» parcial — salieron "
                f"{resultado.num_filas_salida}. {resultado.motivo}"
            )
        salieron = resultado.num_filas_salida
        errores = resultado.num_filas_error
        texto = f"✓ «{nodo.nombre}» — entraron {resultado.filas_entrada}, salieron {salieron}"
        if errores:
            texto += f", {errores} en error"
        if resultado.descartadas:
            texto += f", {resultado.descartadas} descartadas"
        if resultado.reutilizado:
            texto += " (ya estaba al día, sin recalcular)"
        return texto + "."

    def _preparar_resultados_guardados(
        self,
        proyecto_id: str,
        ejecucion_id: str,
        nodos: list,
        resultados: dict,
        huellas: dict[str, tuple[dict, str]],
        salida_por_nodo: dict,
        fecha: datetime,
    ) -> list[ResultadoPaso]:
        """Aplica el presupuesto del almacén a los resultados de ejecutar.

        Salidas siempre enteras; pasos intermedios enteros hasta 200.000
        filas y 32 MiB, y el proyecto hasta 512 MiB con prioridad a las
        salidas. Por encima: conteos exactos y muestra de 1.000 filas
        etiquetada como resumen, nunca un recorte en silencio.

        Args:
            proyecto_id: id del proyecto.
            ejecucion_id: id de la ejecución.
            nodos: nodos en orden del lienzo.
            resultados: resultado por nodo.
            huellas: componentes y huella por nodo.
            salida_por_nodo: salida por id de nodo salida.
            fecha: cuándo terminó la ejecución.

        Returns:
            Resultados listos para guardar.
        """
        preparados: dict[str, dict] = {}
        for nodo in nodos:
            resultado = resultados[nodo.id]
            if resultado.reutilizado and resultado.estado in ("completado", "parcial"):
                # Ya está guardado y al día: ni copiar ni serializar sus
                # filas otra vez (0.9.8); guardar_ejecucion lo salta.
                preparados[nodo.id] = {
                    "nodo": nodo,
                    "resultado": resultado,
                    "filas": [],
                    "filas_error": [],
                    "bytes": 0,
                    "completo": True,
                }
                continue
            filas = [dict(fila) for fila in resultado.tabla.filas]
            filas_error = [
                {
                    "fila": dict(error.fila),
                    "columnas_malas": list(error.columnas_malas),
                    "motivo": error.motivo,
                }
                for error in resultado.filas_error
            ]
            preparados[nodo.id] = {
                "nodo": nodo,
                "resultado": resultado,
                "filas": filas,
                "filas_error": filas_error,
                "bytes": tamano_serializado(filas, filas_error),
                "completo": True,
            }
        # Presupuesto por paso (las salidas van enteras siempre).
        for nodo in nodos:
            datos = preparados[nodo.id]
            if nodo.tipo == "salida" or datos["resultado"].estado not in (
                "completado",
                "parcial",
            ):
                continue
            total_filas = len(datos["filas"]) + len(datos["filas_error"])
            if total_filas > MAX_FILAS_PASO_COMPLETO or datos["bytes"] > MAX_BYTES_PASO_COMPLETO:
                datos["completo"] = False
        # Presupuesto del proyecto: salidas primero, luego el resto.
        orden_presupuesto = [n for n in nodos if n.tipo == "salida"] + [
            n for n in nodos if n.tipo != "salida"
        ]
        gastado = 0
        for nodo in orden_presupuesto:
            datos = preparados[nodo.id]
            if datos["resultado"].estado not in ("completado", "parcial"):
                continue
            if nodo.tipo != "salida" and gastado + datos["bytes"] > MAX_BYTES_PROYECTO:
                datos["completo"] = False
            if datos["completo"]:
                gastado += datos["bytes"]
        guardados: list[ResultadoPaso] = []
        for nodo in nodos:
            datos = preparados[nodo.id]
            resultado = datos["resultado"]
            completo = datos["completo"] and resultado.estado in (
                "completado",
                "parcial",
            )
            filas_guardadas = datos["filas"] if completo else datos["filas"][:FILAS_MUESTRA_ALMACEN]
            errores_guardados = (
                datos["filas_error"] if completo else datos["filas_error"][:FILAS_MUESTRA_ALMACEN]
            )
            avisos = list(resultado.avisos)
            if resultado.estado in ("completado", "parcial") and not completo:
                avisos.append(
                    "Este paso es muy grande: se guardan los conteos exactos "
                    f"y una muestra de {FILAS_MUESTRA_ALMACEN} filas. La "
                    "salida sí se guarda entera."
                )
            componentes, huella = huellas[nodo.id]
            salida = salida_por_nodo.get(nodo.id)
            guardados.append(
                ResultadoPaso(
                    id=_nuevo_id(),
                    proyecto_id=proyecto_id,
                    ejecucion_id=ejecucion_id,
                    nodo_id=nodo.id,
                    salida_id=salida.id if salida else None,
                    huella=huella,
                    componentes=componentes,
                    estado=resultado.estado,
                    columnas=tuple(resultado.tabla.columnas),
                    creado_en=fecha,
                    filas=tuple(filas_guardadas),
                    filas_error=tuple(errores_guardados),
                    filas_entrada=resultado.filas_entrada,
                    filas_salida=resultado.num_filas_salida,
                    total_filas_error=resultado.num_filas_error,
                    errores_previos=resultado.errores_previos,
                    descartadas=resultado.descartadas,
                    avisos=tuple(avisos),
                    completo=completo,
                    # Completo: el tamaño ya se calculó para el
                    # presupuesto; no serializar 100.000 filas otra vez.
                    bytes_guardados=(
                        datos["bytes"]
                        if completo
                        else tamano_serializado(filas_guardadas, errores_guardados)
                    ),
                    duracion_ms=resultado.duracion_ms,
                    reutilizado=resultado.reutilizado,
                )
            )
        return guardados

    @staticmethod
    def _resultado_nodo_desde_guardado(
        guardado: ResultadoPaso, *, con_filas: bool = True
    ) -> ResultadoNodo:
        """Reconstruye el resultado de un nodo desde el almacén.

        Args:
            guardado: resultado guardado, con filas o solo metadatos.
            con_filas: si es ``False``, el resultado lleva los conteos
                exactos guardados sin cargar las filas (nadie aguas
                abajo las necesita en esta pasada).

        Returns:
            ResultadoNodo equivalente al de ejecutar, sin recalcular.
        """
        tabla = Tabla(
            columnas=tuple(guardado.columnas),
            filas=tuple(dict(fila) for fila in guardado.filas) if con_filas else (),
        )
        filas_error = (
            tuple(
                FilaError(
                    fila=dict(error["fila"]),
                    columnas_malas=tuple(error.get("columnas_malas") or ()),
                    motivo=str(error.get("motivo") or ""),
                )
                for error in guardado.filas_error
            )
            if con_filas
            else ()
        )
        return ResultadoNodo(
            tabla,
            filas_error,
            tuple(guardado.avisos),
            guardado.descartadas,
            guardado.nodo_id,
            guardado.errores_previos,
            estado=guardado.estado
            if guardado.estado in ("completado", "parcial")
            else "completado",
            motivo=next(
                (aviso for aviso in guardado.avisos if aviso.startswith("Completado para")),
                "",
            ),
            filas_entrada=guardado.filas_entrada,
            duracion_ms=guardado.duracion_ms,
            reutilizado=True,
            filas_salida_guardadas=None if con_filas else guardado.filas_salida,
            filas_error_guardadas=None if con_filas else guardado.total_filas_error,
        )

    def _guardado_y_vigencia(
        self, proyecto_id: str, nodo_id: str, *, con_filas: bool = True
    ) -> tuple[ResultadoPaso | None, dict]:
        """Último resultado completado guardado de un nodo y su vigencia.

        Args:
            proyecto_id: id del proyecto.
            nodo_id: id del nodo.
            con_filas: si se cargan las filas guardadas.

        Returns:
            Par (resultado guardado o ``None``, vigencia del nodo).
        """
        nodos, conexiones = self.repo.cargar_flujo(proyecto_id)
        resultados = self.repo.listar_resultados_paso(proyecto_id)
        vigencia = self._vigencia_nodos(proyecto_id, nodos, conexiones, resultados)
        completados, _intentos = self._completados_vigentes(
            proyecto_id, nodos, conexiones, resultados
        )
        guardado = completados.get(nodo_id)
        if guardado is not None and con_filas:
            guardado = (
                self.repo.resultado_por_huella(proyecto_id, nodo_id, guardado.huella) or guardado
            )
        return guardado, vigencia.get(nodo_id, _estado_datos("sin_ejecutar"))

    def _exigir_salida_al_dia(self, proyecto_id: str, salida: Salida) -> ResultadoPaso:
        """Exige resultado guardado al día para guardar en base de datos.

        Args:
            proyecto_id: id del proyecto.
            salida: salida que se quiere guardar fuera.

        Returns:
            El resultado guardado vigente, entero.

        Raises:
            ValueError: en llano, si nunca se ejecutó, hay cambios sin
                ejecutar o la última ejecución falló: no se guarda en
                una base de datos creyendo que es lo nuevo.
        """
        guardado, vigencia = self._guardado_y_vigencia(proyecto_id, salida.nodo_id)
        nombre_visible = self._nombre_visible_salida(proyecto_id, salida)
        if vigencia["codigo"] == "actual" and guardado is not None:
            return guardado
        if vigencia["codigo"] == "parcial":
            raise ValueError(
                f"La salida «{nombre_visible}» está parcial "
                f"({vigencia.get('motivo') or 'no se completó para todos los valores'}): "
                "no se guarda en la base de datos un resultado a medias. "
                "Corrige el valor que falla en «3 · Trabajo» y vuelve a ejecutar."
            )
        if vigencia["codigo"] == "sin_ejecutar":
            raise ValueError(
                f"La salida «{nombre_visible}» todavía no tiene resultado: "
                "pulsa «▶ Ejecutar transformación» en «3 · Trabajo» y "
                "después guarda en la base de datos."
            )
        if vigencia["codigo"] == "error":
            raise ValueError(
                f"La salida «{nombre_visible}» no se puede guardar en la "
                "base de datos: la última ejecución falló en su camino. "
                "Corrige el paso en «3 · Trabajo», vuelve a ejecutar y "
                "después guarda."
            )
        raise ValueError(
            f"La salida «{nombre_visible}» tiene cambios sin ejecutar "
            f"({vigencia.get('motivo') or 'cambió el flujo'}): pulsa "
            "«▶ Ejecutar transformación» en «3 · Trabajo» para guardar "
            "en la base de datos el resultado nuevo, no el anterior."
        )

    def liberar_espacio_resultados(self, proyecto_id: str) -> dict:
        """Borra los resultados guardados del proyecto, no el registro.

        Args:
            proyecto_id: id del proyecto.

        Returns:
            Dict con los bytes liberados y el texto en llano.
        """
        self._proyecto_o_error(proyecto_id)
        self._comprobar_no_ejecutando(proyecto_id)
        liberados = self.repo.liberar_resultados(proyecto_id)
        return {
            "bytes_liberados": liberados,
            "mensaje": (
                "Resultados guardados borrados: el proyecto queda «sin "
                "ejecutar todavía» y el registro de ejecuciones se conserva."
            ),
        }

    @staticmethod
    def _validar_paginacion(limite: int, desde: int) -> None:
        """Comprueba que la paginación pedida tiene sentido.

        Args:
            limite: máximo de filas a devolver.
            desde: primera fila a devolver, desde 0.

        Raises:
            ValueError: si el límite es menor que 1 o el desde es negativo.
        """
        if limite < 1:
            raise ValueError("El número de filas a ver debe ser al menos 1.")
        if desde < 0:
            raise ValueError("La primera fila a ver no puede ser negativa.")

    # -- Proyectos --------------------------------------------------------

    @_con_cerrojo
    def _nombre_proyecto_limpio(self, nombre: str) -> str:
        """Valida y limpia el nombre de un proyecto.

        Args:
            nombre: nombre escrito por el usuario.

        Returns:
            Nombre con los espacios normalizados.

        Raises:
            ValueError: si viene vacío o es demasiado largo.
        """
        limpio = " ".join((nombre or "").split())
        if not limpio:
            raise ValueError("Pon un nombre al proyecto para poder crearlo.")
        if len(limpio) > 200:
            raise ValueError("El nombre del proyecto es demasiado largo: máximo 200 caracteres.")
        return limpio

    def _resumen_proyecto(self, proyecto: Proyecto) -> dict:
        """Resumen de tarjeta de un proyecto para «1 · Proyectos».

        Args:
            proyecto: proyecto a resumir.

        Returns:
            Dict con conteos, fuentes, salida principal, avisos, última
            actividad y la última ejecución con su resultado (``None``
            si nunca se ejecutó: no se inventan valores).
        """
        fuentes = self.repo.listar_fuentes(proyecto.id)
        nodos, conexiones = self.repo.cargar_flujo(proyecto.id)
        salidas = self.repo.listar_salidas(proyecto.id)
        visibles = self._nombres_visibles_salidas(proyecto.id, salidas, nodos, conexiones)
        informes = self.repo.listar_informes(proyecto.id)
        avisos = 0
        sin_cargar: list[str] = []
        ids_sin_cargar: set[str] = set()
        for fuente in fuentes:
            ultima = self.repo.ultima_carga(fuente.id)
            if ultima is not None:
                avisos += ultima.aviso_total
            else:
                # Hueco de plantilla o fuente registrada sin archivo:
                # es lo que falta para repetir, con su nombre real.
                sin_cargar.append(fuente.nombre)
                ids_sin_cargar.add(fuente.id)
        actividad = self.repo.listar_actividad(proyecto.id, limite=1)
        ultima_actividad = actividad[0]["fecha"] if actividad else proyecto.creado_en
        return {
            "id": proyecto.id,
            "nombre": proyecto.nombre,
            "descripcion": proyecto.descripcion,
            "creado_en": proyecto.creado_en.isoformat(),
            "archivado": proyecto.archivado,
            "eliminado_en": (proyecto.eliminado_en.isoformat() if proyecto.eliminado_en else None),
            "num_fuentes": len(fuentes),
            "num_pasos": sum(1 for nodo in nodos if nodo.tipo == "accion"),
            "num_nodos": len(nodos),
            "num_salidas": len(salidas),
            "num_informes": len(informes),
            "fuentes": [
                {
                    "nombre": f.nombre,
                    "origen": f.origen,
                    "tipo_archivo": f.tipo_archivo,
                    "sin_cargar": f.id in ids_sin_cargar,
                }
                for f in fuentes
            ],
            # Progreso real hacia repetir: archivos que aún no han
            # llegado a sus huecos. Vacío = nada pendiente de cargar.
            "archivos_que_faltan": sin_cargar,
            # El ejemplo se etiqueta como ejemplo (datos ficticios):
            # nace con ese nombre y descripción; si la persona lo
            # renombra y cambia la descripción, deja de etiquetarse.
            "es_ejemplo": proyecto.nombre.startswith("Ejemplo:")
            or proyecto.descripcion.startswith("Datos ficticios"),
            "salidas_nombres": [visibles[salida.id] for salida in salidas],
            "salida_principal": visibles[salidas[0].id] if len(salidas) == 1 else None,
            "avisos_total": avisos,
            "ultima_actividad": ultima_actividad.isoformat(),
            "ultima_ejecucion": self._ultima_ejecucion_dict(proyecto.id),
        }

    def _purgar_papelera_caducada(self) -> None:
        """Borra del todo lo que lleva más de 30 días en la papelera."""
        limite = self._ahora() - timedelta(days=30)
        for proyecto in self.repo.listar_proyectos():
            if proyecto.eliminado_en is not None and proyecto.eliminado_en < limite:
                self.repo.borrar_proyecto(proyecto.id)

    def crear_proyecto(self, nombre: str, descripcion: str = "") -> dict:
        """Crea un proyecto vacío.

        Args:
            nombre: nombre visible del proyecto.
            descripcion: descripción breve opcional de una línea.

        Returns:
            Resumen del proyecto con sus conteos a cero.

        Raises:
            ValueError: si el nombre viene vacío.
        """
        proyecto = Proyecto(
            id=_nuevo_id(),
            nombre=self._nombre_proyecto_limpio(nombre),
            creado_en=self._ahora(),
            descripcion=descripcion or "",
        )
        self.repo.guardar_proyecto(proyecto)
        self.repo.registrar_actividad(
            proyecto.id, f"Proyecto «{proyecto.nombre}» creado.", self._ahora()
        )
        return self._resumen_proyecto(proyecto)

    def crear_proyecto_ejemplo(self) -> dict:
        """Crea el proyecto de ejemplo guiado, solo bajo demanda.

        Nada se precarga al abrir la app: el ejemplo nace cuando el
        usuario pulsa «Probar con un ejemplo» y lleva datos ficticios con
        pasos hechos (quitar repetidos y una salida) para aprender el
        recorrido sin tocar datos reales.

        Returns:
            Resumen del proyecto de ejemplo creado.
        """
        resumen = self.crear_proyecto(
            "Ejemplo: ventas del mes",
            "Datos ficticios para aprender el recorrido; puedes borrarlo cuando quieras.",
        )
        proyecto_id = resumen["id"]
        ruta = Path(__file__).parent / "examples" / "ventas_sucias.csv"
        fuente = self.subir_fuente(proyecto_id, "ventas_sucias.csv", ruta.read_bytes())
        nodos, conexiones = self.repo.cargar_flujo(proyecto_id)
        nodo_fuente = next(n for n in nodos if n.tipo == "fuente")
        nodo_paso = Nodo(
            id=_nuevo_id(),
            proyecto_id=proyecto_id,
            tipo="accion",
            accion="quitar_duplicados",
            fuente_id=None,
            nombre="Quitar repetidos",
            parametros={},
            x=340.0,
            y=40.0,
        )
        nodo_salida = Nodo(
            id=_nuevo_id(),
            proyecto_id=proyecto_id,
            tipo="salida",
            accion=None,
            fuente_id=None,
            nombre="Ventas limpias",
            parametros={},
            x=640.0,
            y=40.0,
        )
        conexiones = [
            Conexion(
                id=_nuevo_id(),
                proyecto_id=proyecto_id,
                origen_id=nodo_fuente.id,
                destino_id=nodo_paso.id,
                salida="correcta",
                puerto=0,
            ),
            Conexion(
                id=_nuevo_id(),
                proyecto_id=proyecto_id,
                origen_id=nodo_paso.id,
                destino_id=nodo_salida.id,
                salida="correcta",
                puerto=0,
            ),
        ]
        self.guardar_flujo(
            proyecto_id,
            [
                {
                    "id": n.id,
                    "tipo": n.tipo,
                    "accion": n.accion,
                    "fuente_id": n.fuente_id,
                    "nombre": n.nombre,
                    "parametros": dict(n.parametros),
                    "x": n.x,
                    "y": n.y,
                }
                for n in [*nodos, nodo_paso, nodo_salida]
            ],
            [
                {
                    "id": c.id,
                    "origen_id": c.origen_id,
                    "destino_id": c.destino_id,
                    "salida": c.salida,
                    "puerto": c.puerto,
                }
                for c in conexiones
            ],
        )
        self.repo.registrar_actividad(
            proyecto_id,
            f"Ejemplo creado con la fuente «{fuente['nombre']}» y dos pasos hechos.",
            self._ahora(),
        )
        proyecto = self.repo.obtener_proyecto(proyecto_id)
        assert proyecto is not None
        return self._resumen_proyecto(proyecto)

    def listar_proyectos(self) -> list[dict]:
        """Lista los proyectos con su resumen de tarjeta.

        Incluye archivados y papelera con sus marcas; la interfaz los
        separa en secciones. Antes de listar se purga la papelera
        caducada (más de 30 días).

        Returns:
            Resúmenes ordenados por actividad reciente.
        """
        self._purgar_papelera_caducada()
        resumenes = [self._resumen_proyecto(p) for p in self.repo.listar_proyectos()]
        resumenes.sort(key=lambda r: r["ultima_actividad"], reverse=True)
        return resumenes

    @_con_cerrojo
    def renombrar_proyecto(self, proyecto_id: str, nombre: str, descripcion: str = "") -> dict:
        """Renombra un proyecto y actualiza su descripción.

        Args:
            proyecto_id: id del proyecto.
            nombre: nombre nuevo.
            descripcion: descripción breve nueva.

        Returns:
            Resumen actualizado.

        Raises:
            ValueError: si el proyecto no existe o el nombre viene vacío.
        """
        proyecto = self._proyecto_o_error(proyecto_id)
        proyecto.nombre = self._nombre_proyecto_limpio(nombre)
        proyecto.descripcion = descripcion or ""
        self.repo.guardar_proyecto(proyecto)
        self.repo.registrar_actividad(
            proyecto.id, f"Proyecto renombrado a «{proyecto.nombre}».", self._ahora()
        )
        return self._resumen_proyecto(proyecto)

    @_con_cerrojo
    def duplicar_proyecto(self, proyecto_id: str, con_datos: bool = True) -> dict:
        """Duplica un proyecto como «Nombre (copia)».

        Nunca se copian credenciales (no se guardan) ni la programación
        (aún no existe). Sin datos, las fuentes quedan registradas sin
        cargas: el lienzo conserva su forma y cada fuente se recarga
        cuando toque.

        Args:
            proyecto_id: id del proyecto a duplicar.
            con_datos: si se copian también las cargas con sus filas.

        Returns:
            Resumen del proyecto copia.

        Raises:
            ValueError: si el proyecto no existe.
        """
        original = self._proyecto_o_error(proyecto_id)
        copia = Proyecto(
            id=_nuevo_id(),
            nombre=f"{original.nombre} (copia)"[:200],
            creado_en=self._ahora(),
            descripcion=original.descripcion,
        )
        self.repo.guardar_proyecto(copia)
        mapa_fuentes: dict[str, str] = {}
        for fuente in self.repo.listar_fuentes(proyecto_id):
            nueva = Fuente(
                id=_nuevo_id(),
                proyecto_id=copia.id,
                nombre=fuente.nombre,
                tipo_archivo=fuente.tipo_archivo,
                huella_sha256=fuente.huella_sha256,
                columnas=fuente.columnas,
                creado_en=fuente.creado_en,
                origen=fuente.origen,
                identidad=fuente.identidad,
                detalle=dict(fuente.detalle),
            )
            mapa_fuentes[fuente.id] = nueva.id
            self.repo.guardar_fuente(nueva)
            if con_datos:
                for carga in self.repo.listar_cargas(fuente.id):
                    self.repo.guardar_carga(
                        Carga(
                            id=_nuevo_id(),
                            fuente_id=nueva.id,
                            fecha=carga.fecha,
                            num_filas=carga.num_filas,
                            aviso_total=carga.aviso_total,
                        ),
                        self.repo.filas_de_carga(carga.id),
                    )
        nodos, conexiones = self.repo.cargar_flujo(proyecto_id)
        mapa_nodos = {nodo.id: _nuevo_id() for nodo in nodos}
        nodos_copia = []
        for nodo in nodos:
            nodos_copia.append(
                Nodo(
                    id=mapa_nodos[nodo.id],
                    proyecto_id=copia.id,
                    tipo=nodo.tipo,
                    accion=nodo.accion,
                    fuente_id=mapa_fuentes.get(nodo.fuente_id) if nodo.fuente_id else None,
                    nombre=nodo.nombre,
                    parametros=dict(nodo.parametros),
                    x=nodo.x,
                    y=nodo.y,
                    padre_id=mapa_nodos.get(nodo.padre_id) if nodo.padre_id else None,
                    nombre_propio=nodo.nombre_propio,
                )
            )
        conexiones_copia = [
            Conexion(
                id=_nuevo_id(),
                proyecto_id=copia.id,
                origen_id=mapa_nodos[conexion.origen_id],
                destino_id=mapa_nodos[conexion.destino_id],
                salida=conexion.salida,
                puerto=conexion.puerto,
            )
            for conexion in conexiones
        ]
        self.repo.guardar_flujo(copia.id, nodos_copia, conexiones_copia)
        mapa_salidas: dict[str, str] = {}
        salidas_copia = []
        for salida in self.repo.listar_salidas(proyecto_id):
            nuevo_id = _nuevo_id()
            mapa_salidas[salida.id] = nuevo_id
            salidas_copia.append(
                Salida(
                    id=nuevo_id,
                    proyecto_id=copia.id,
                    nodo_id=mapa_nodos.get(salida.nodo_id, salida.nodo_id),
                    nombre=salida.nombre,
                    nombre_propio=salida.nombre_propio,
                    esquema=salida.esquema,
                )
            )
        self.repo.guardar_salidas(copia.id, salidas_copia)
        for informe in self.repo.listar_informes(proyecto_id):
            if informe.tipo == "pieza":
                continue  # se duplica tras el banco, con su pieza remapeada
            if informe.salida_id not in mapa_salidas:
                continue
            self.repo.guardar_informe(
                Informe(
                    id=_nuevo_id(),
                    proyecto_id=copia.id,
                    salida_id=mapa_salidas[informe.salida_id],
                    nombre=informe.nombre,
                    agrupar=informe.agrupar,
                    medida=informe.medida,
                    campo_medida=informe.campo_medida,
                    creado_en=informe.creado_en,
                    tipo=informe.tipo,
                    parametros=dict(informe.parametros),
                )
            )
        # Banco de construcción: piezas, cables y componentes propios se
        # duplican con ids nuevos y las salidas remapeadas.
        piezas_banco, cables_banco = self.repo.cargar_banco(proyecto_id)
        mapa_piezas = {pieza.id: _nuevo_id() for pieza in piezas_banco}
        piezas_copia = []
        for pieza in piezas_banco:
            parametros = dict(pieza.parametros)
            if pieza.tipo == "elegir_tabla":
                parametros["salida_id"] = mapa_salidas.get(
                    str(parametros.get("salida_id") or ""), ""
                )
            huecos = parametros.get("huecos")
            if isinstance(huecos, list):
                parametros["huecos"] = [
                    {
                        **hueco,
                        "origen_id": mapa_piezas.get(str(hueco.get("origen_id") or ""), ""),
                    }
                    if isinstance(hueco, dict)
                    else hueco
                    for hueco in huecos
                ]
            piezas_copia.append(
                PiezaBanco(
                    id=mapa_piezas[pieza.id],
                    proyecto_id=copia.id,
                    tipo=pieza.tipo,
                    nombre=pieza.nombre,
                    parametros=parametros,
                    x=pieza.x,
                    y=pieza.y,
                )
            )
        cables_copia = [
            CableBanco(
                id=_nuevo_id(),
                proyecto_id=copia.id,
                origen_id=mapa_piezas[cable.origen_id],
                destino_id=mapa_piezas[cable.destino_id],
                puerto_origen=cable.puerto_origen,
                puerto_destino=cable.puerto_destino,
            )
            for cable in cables_banco
            if cable.origen_id in mapa_piezas and cable.destino_id in mapa_piezas
        ]
        if piezas_copia or cables_copia:
            self.repo.guardar_banco(copia.id, piezas_copia, cables_copia)
        for componente in self.repo.listar_componentes_banco(proyecto_id):
            definicion = json.loads(json.dumps(componente.definicion))
            for dato in definicion.get("piezas") or []:
                if isinstance(dato, dict) and dato.get("tipo") == "elegir_tabla":
                    parametros = dato.setdefault("parametros", {})
                    parametros["salida_id"] = mapa_salidas.get(
                        str(parametros.get("salida_id") or ""), ""
                    )
            self.repo.guardar_componente_banco(
                ComponenteBanco(
                    id=_nuevo_id(),
                    proyecto_id=copia.id,
                    nombre=componente.nombre,
                    definicion=definicion,
                    creado_en=componente.creado_en,
                )
            )
        # Tarjetas del banco: vinculadas a la pieza copiada; si la
        # pieza ya no estaba, la tarjeta sigue marcada sin origen.
        for informe in self.repo.listar_informes(proyecto_id):
            if informe.tipo != "pieza":
                continue
            self.repo.guardar_informe(
                Informe(
                    id=_nuevo_id(),
                    proyecto_id=copia.id,
                    salida_id=None,
                    nombre=informe.nombre,
                    agrupar=(),
                    medida="pieza",
                    campo_medida=None,
                    creado_en=informe.creado_en,
                    tipo="pieza",
                    parametros=dict(informe.parametros),
                    pieza_id=mapa_piezas.get(informe.pieza_id or "", informe.pieza_id),
                )
            )
        self.repo.registrar_actividad(
            copia.id,
            f"Proyecto duplicado desde «{original.nombre}»"
            + (" con sus datos cargados." if con_datos else " solo con los pasos, sin datos."),
            self._ahora(),
        )
        return self._resumen_proyecto(copia)

    @_con_cerrojo
    def archivar_proyecto(self, proyecto_id: str, archivado: bool) -> dict:
        """Archiva o desarchiva un proyecto (reversible, sin borrar nada).

        Args:
            proyecto_id: id del proyecto.
            archivado: ``True`` para archivar, ``False`` para desarchivar.

        Returns:
            Resumen actualizado.

        Raises:
            ValueError: si el proyecto no existe.
        """
        proyecto = self._proyecto_o_error(proyecto_id)
        proyecto.archivado = bool(archivado)
        self.repo.guardar_proyecto(proyecto)
        self.repo.registrar_actividad(
            proyecto.id,
            "Proyecto archivado." if archivado else "Proyecto desarchivado.",
            self._ahora(),
        )
        return self._resumen_proyecto(proyecto)

    @_con_cerrojo
    def borrar_proyecto(self, proyecto_id: str) -> dict:
        """Mueve un proyecto a la papelera (recuperable 30 días).

        Args:
            proyecto_id: id del proyecto.

        Returns:
            Resumen con la fecha de papelera.

        Raises:
            ValueError: si el proyecto no existe.
        """
        proyecto = self._proyecto_o_error(proyecto_id)
        proyecto.eliminado_en = self._ahora()
        self.repo.guardar_proyecto(proyecto)
        return self._resumen_proyecto(proyecto)

    @_con_cerrojo
    def restaurar_proyecto(self, proyecto_id: str) -> dict:
        """Saca un proyecto de la papelera.

        Args:
            proyecto_id: id del proyecto.

        Returns:
            Resumen actualizado.

        Raises:
            ValueError: si el proyecto no existe o no está en la papelera.
        """
        proyecto = self.repo.obtener_proyecto(proyecto_id)
        if proyecto is None:
            raise ValueError("Ese proyecto no existe. Vuelve a la lista de proyectos.")
        if proyecto.eliminado_en is None:
            raise ValueError("Ese proyecto no está en la papelera.")
        proyecto.eliminado_en = None
        self.repo.guardar_proyecto(proyecto)
        self.repo.registrar_actividad(
            proyecto.id, "Proyecto restaurado desde la papelera.", self._ahora()
        )
        return self._resumen_proyecto(proyecto)

    @_con_cerrojo
    def purgar_proyecto(self, proyecto_id: str) -> None:
        """Borra del todo un proyecto que está en la papelera.

        Args:
            proyecto_id: id del proyecto.

        Raises:
            ValueError: si el proyecto no existe o no está en la papelera.
        """
        proyecto = self.repo.obtener_proyecto(proyecto_id)
        if proyecto is None:
            raise ValueError("Ese proyecto no existe. Vuelve a la lista de proyectos.")
        if proyecto.eliminado_en is None:
            raise ValueError(
                "Solo se borra del todo desde la papelera. "
                "Primero elimina el proyecto y luego bórralo de la papelera."
            )
        self.repo.borrar_proyecto(proyecto_id)

    def detalle_proyecto(self, proyecto_id: str) -> dict:
        """Devuelve el proyecto con sus fuentes y el total de avisos.

        Args:
            proyecto_id: id del proyecto.

        Returns:
            Dict {id, nombre, descripcion, creado_en, avisos_total,
            fuentes}, donde avisos_total suma los avisos de la última
            carga de cada fuente.

        Raises:
            ValueError: si el proyecto no existe.
        """
        proyecto = self._proyecto_o_error(proyecto_id)
        fuentes = self.repo.listar_fuentes(proyecto_id)
        avisos_total = 0
        for fuente in fuentes:
            ultima = self.repo.ultima_carga(fuente.id)
            if ultima is not None:
                avisos_total += ultima.aviso_total
        return {
            "id": proyecto.id,
            "nombre": proyecto.nombre,
            "descripcion": proyecto.descripcion,
            "creado_en": proyecto.creado_en.isoformat(),
            "avisos_total": avisos_total,
            "fuentes": [self._detalle_fuente(fuente) for fuente in fuentes],
        }

    # -- Historial, exportar/importar y plantillas -------------------------

    def historial_proyecto(self, proyecto_id: str) -> dict:
        """Historial del proyecto en llano: ejecuciones, cargas y actividad.

        Solo hechos guardados: un proyecto antiguo sin registros devuelve
        las listas con lo que haya, aunque vayan vacías; nada se inventa.

        Args:
            proyecto_id: id del proyecto.

        Returns:
            Dict {ejecuciones, cargas, actividad}, cada lista de lo más
            reciente a lo más antiguo y con 100 entradas como máximo.

        Raises:
            ValueError: si el proyecto no existe o está en la papelera.
        """
        self._proyecto_o_error(proyecto_id)
        ejecuciones = [
            {
                "fecha": (ejecucion.terminada_en or ejecucion.iniciada_en).isoformat(),
                "estado": ejecucion.estado,
                "etiqueta": _etiqueta_ejecucion(ejecucion.estado),
                "alcance": _alcance_de_resumen(ejecucion.resumen),
                "resumen": ejecucion.resumen.get("texto", ""),
                "filas_salida": ejecucion.resumen.get("filas_salida"),
                "filas_error": ejecucion.resumen.get("filas_error"),
                "duracion_ms": ejecucion.duracion_ms,
            }
            for ejecucion in self.repo.listar_ejecuciones(proyecto_id, limite=100)
        ]
        cargas = []
        secuencia = 0
        for fuente in self.repo.listar_fuentes(proyecto_id):
            for carga in self.repo.listar_cargas(fuente.id):
                secuencia += 1
                cargas.append(
                    {
                        "fecha": carga.fecha.isoformat(),
                        "fuente": fuente.nombre,
                        "num_filas": carga.num_filas,
                        "aviso_total": carga.aviso_total,
                        # Desempate por llegada: dos cargas en el mismo
                        # segundo salen la última primero, no al revés.
                        "_orden": (carga.fecha, secuencia),
                    }
                )
        cargas.sort(key=lambda carga: carga["_orden"], reverse=True)
        for carga in cargas:
            del carga["_orden"]
        # La ejecución ya va como entrada propia con su detalle: la
        # actividad gemela (misma fecha y mismo texto) no se repite.
        gemelas = {(e["fecha"], e["resumen"]) for e in ejecuciones if e["resumen"]}
        actividad = [
            {"fecha": hecho["fecha"].isoformat(), "texto": hecho["texto"]}
            for hecho in self.repo.listar_actividad(proyecto_id, limite=100)
            if (hecho["fecha"].isoformat(), hecho["texto"]) not in gemelas
        ]
        return {
            "ejecuciones": ejecuciones,
            "cargas": cargas[:100],
            "actividad": actividad,
        }

    @_con_cerrojo
    def exportar_proyecto(
        self, proyecto_id: str, con_datos: bool = False
    ) -> tuple[bytes, str, str]:
        """Exporta el proyecto como archivo .etlmaster (JSON).

        Por defecto viajan solo los pasos: fuentes registradas con sus
        columnas, lienzo, salidas e informes, sin filas. Con datos viaja
        también el historial de cargas con sus filas en bruto. Nunca
        viajan credenciales: el detalle de cada fuente va sin contraseñas
        ni claves, y tampoco viajan resultados ejecutados ni historial.

        Args:
            proyecto_id: id del proyecto a exportar.
            con_datos: si viajan también las cargas con sus filas.

        Returns:
            Tupla (bytes JSON, nombre de descarga con fecha, tipo MIME).

        Raises:
            ValueError: si el proyecto no existe o está en la papelera.
        """
        proyecto = self._proyecto_o_error(proyecto_id)
        ahora = self._ahora()
        fuentes = self.repo.listar_fuentes(proyecto_id)
        clave_fuente = {fuente.id: f"f{indice + 1}" for indice, fuente in enumerate(fuentes)}
        fuentes_archivo = []
        for fuente in fuentes:
            entrada: dict[str, Any] = {
                "clave": clave_fuente[fuente.id],
                "nombre": fuente.nombre,
                "tipo_archivo": fuente.tipo_archivo,
                "origen": fuente.origen,
                "columnas": _columnas_a_dicts(fuente.columnas),
                "detalle": _sin_secretos(dict(fuente.detalle)),
            }
            if con_datos:
                entrada["cargas"] = [
                    {
                        "fecha": carga.fecha.isoformat(),
                        "num_filas": carga.num_filas,
                        "aviso_total": carga.aviso_total,
                        "filas": [
                            _valor_para_archivo(fila) for fila in self.repo.filas_de_carga(carga.id)
                        ],
                    }
                    for carga in self.repo.listar_cargas(fuente.id)
                ]
            fuentes_archivo.append(entrada)
        nodos, conexiones = self.repo.cargar_flujo(proyecto_id)
        clave_nodo = {nodo.id: f"n{indice + 1}" for indice, nodo in enumerate(nodos)}
        nodos_archivo = [
            {
                "clave": clave_nodo[nodo.id],
                "tipo": nodo.tipo,
                "accion": nodo.accion,
                "fuente_clave": clave_fuente.get(nodo.fuente_id) if nodo.fuente_id else None,
                "nombre": nodo.nombre,
                "nombre_propio": nodo.nombre_propio,
                "parametros": _sin_secretos(dict(nodo.parametros)),
                "x": nodo.x,
                "y": nodo.y,
                "padre_clave": clave_nodo.get(nodo.padre_id) if nodo.padre_id else None,
            }
            for nodo in nodos
        ]
        conexiones_archivo = [
            {
                "origen_clave": clave_nodo[conexion.origen_id],
                "destino_clave": clave_nodo[conexion.destino_id],
                "salida": conexion.salida,
                "puerto": conexion.puerto,
            }
            for conexion in conexiones
            if conexion.origen_id in clave_nodo and conexion.destino_id in clave_nodo
        ]
        salidas = [
            salida
            for salida in self.repo.listar_salidas(proyecto_id)
            if salida.nodo_id in clave_nodo
        ]
        clave_salida = {salida.id: f"s{indice + 1}" for indice, salida in enumerate(salidas)}
        salidas_archivo = [
            {
                "clave": clave_salida[salida.id],
                "nodo_clave": clave_nodo[salida.nodo_id],
                "nombre": salida.nombre,
                "nombre_propio": salida.nombre_propio,
                "esquema": _columnas_a_dicts(salida.esquema),
            }
            for salida in salidas
        ]
        # Fotos congeladas: su detalle apunta a la salida por id de
        # este equipo; en el archivo viaja por clave, como el resto,
        # o al importar la foto quedaba huérfana y el histórico de la
        # salida importada salía vacío aunque la foto viajara.
        for entrada in fuentes_archivo:
            detalle = entrada.get("detalle") or {}
            if entrada.get("origen") == "foto" and detalle.get("salida_id"):
                detalle = dict(detalle)
                detalle["salida_clave"] = clave_salida.get(str(detalle.pop("salida_id")))
                entrada["detalle"] = detalle
        # Banco de construcción (0.10.42): viaja declarativo, sin código
        # libre y sin resultados. Las salidas referenciadas viajan por
        # clave, como los informes. Las tarjetas enviadas desde el
        # banco (0.10.43) viajan vinculadas a su pieza por clave; una
        # tarjeta sin origen viaja con su nombre guardado y sin clave.
        piezas_banco, cables_banco = self.repo.cargar_banco(proyecto_id)
        componentes_banco = self.repo.listar_componentes_banco(proyecto_id)
        clave_pieza = {pieza.id: f"p{indice + 1}" for indice, pieza in enumerate(piezas_banco)}
        informes_proyecto = self.repo.listar_informes(proyecto_id)
        informes_archivo = [
            {
                "salida_clave": clave_salida[informe.salida_id or ""],
                "nombre": informe.nombre,
                "agrupar": list(informe.agrupar),
                "medida": informe.medida,
                "campo_medida": informe.campo_medida,
                "tipo": informe.tipo,
                "parametros": _sin_secretos(dict(informe.parametros)),
            }
            for informe in informes_proyecto
            if informe.tipo != "pieza" and informe.salida_id in clave_salida
        ] + [
            {
                "pieza_clave": clave_pieza.get(informe.pieza_id or ""),
                "nombre": informe.nombre,
                "agrupar": [],
                "medida": "pieza",
                "campo_medida": None,
                "tipo": "pieza",
                "parametros": _sin_secretos(dict(informe.parametros)),
            }
            for informe in informes_proyecto
            if informe.tipo == "pieza"
        ]
        hay_tarjetas_pieza = any(informe.tipo == "pieza" for informe in informes_proyecto)

        def parametros_a_archivo(tipo: str, parametros: dict, mapa_claves: dict) -> dict:
            salida = _sin_secretos(dict(parametros))
            if tipo == "elegir_tabla":
                salida_id = str(salida.pop("salida_id", "") or "")
                salida["salida_clave"] = clave_salida.get(salida_id)
            huecos = salida.get("huecos")
            if isinstance(huecos, list):
                salida["huecos"] = [
                    {
                        **hueco,
                        "origen_clave": mapa_claves.get(str(hueco.get("origen_id") or "")),
                    }
                    if isinstance(hueco, dict)
                    else hueco
                    for hueco in huecos
                ]
                for hueco in salida["huecos"]:
                    if isinstance(hueco, dict):
                        hueco.pop("origen_id", None)
            return salida

        banco_archivo = {
            "piezas": [
                {
                    "clave": clave_pieza[pieza.id],
                    "tipo": pieza.tipo,
                    "nombre": pieza.nombre,
                    "parametros": parametros_a_archivo(pieza.tipo, pieza.parametros, clave_pieza),
                    "x": pieza.x,
                    "y": pieza.y,
                }
                for pieza in piezas_banco
            ],
            "cables": [
                {
                    "origen_clave": clave_pieza[cable.origen_id],
                    "destino_clave": clave_pieza[cable.destino_id],
                    "puerto_origen": cable.puerto_origen,
                    "puerto_destino": cable.puerto_destino,
                }
                for cable in cables_banco
                if cable.origen_id in clave_pieza and cable.destino_id in clave_pieza
            ],
            "componentes": [
                {
                    "nombre": componente.nombre,
                    "piezas": [
                        {
                            "clave": dato.get("clave"),
                            "tipo": dato.get("tipo"),
                            "nombre": dato.get("nombre"),
                            "parametros": parametros_a_archivo(
                                str(dato.get("tipo") or ""),
                                dict(dato.get("parametros") or {}),
                                {
                                    str(item.get("clave") or ""): item.get("clave")
                                    for item in componente.definicion.get("piezas") or []
                                    if isinstance(item, dict)
                                },
                            ),
                            "x": dato.get("x"),
                            "y": dato.get("y"),
                        }
                        for dato in componente.definicion.get("piezas") or []
                        if isinstance(dato, dict)
                    ],
                    "cables": [
                        dict(dato)
                        for dato in componente.definicion.get("cables") or []
                        if isinstance(dato, dict)
                    ],
                }
                for componente in componentes_banco
            ],
        }
        hay_banco = bool(piezas_banco or componentes_banco)
        # Programaciones: viajan como horario en llano, sin historial.
        # Al importar entran pausadas: una copia no empieza a
        # ejecutarse sola en otro equipo sin que nadie lo active.
        programaciones_archivo = [
            {
                "nombre": programacion.nombre,
                "frecuencia": programacion.horario.frecuencia,
                "hora": programacion.horario.hora_texto,
                "dia_semana": programacion.horario.dia_semana,
                "dia_mes": programacion.horario.dia_mes,
            }
            for programacion in self.repo.listar_programaciones(proyecto_id)
        ]
        datos = {
            "formato": "etlmaster-proyecto",
            # Versión 4 solo si hay tarjetas del banco en el dashboard;
            # versión 3 solo si hay banco de construcción; versión 2
            # solo si hay cajas; si no, sigue la 1, que las versiones
            # anteriores leen tal cual. Con tarjeta, banco o caja, una
            # versión antigua falla en llano en vez de importar a
            # medias en silencio.
            "version": 5
            if programaciones_archivo
            else 4
            if hay_tarjetas_pieza
            else 3
            if hay_banco
            else 2
            if any(nodo.tipo == "repetir" for nodo in nodos)
            else 1,
            "exportado_en": ahora.isoformat(),
            "con_datos": bool(con_datos),
            "proyecto": {"nombre": proyecto.nombre, "descripcion": proyecto.descripcion},
            "fuentes": fuentes_archivo,
            "nodos": nodos_archivo,
            "conexiones": conexiones_archivo,
            "salidas": salidas_archivo,
            "informes": informes_archivo,
        }
        if hay_banco:
            datos["banco"] = banco_archivo
        if programaciones_archivo:
            datos["programaciones"] = programaciones_archivo
        contenido = json.dumps(datos, ensure_ascii=False, indent=2, allow_nan=False).encode("utf-8")
        fecha = ahora.astimezone(ZoneInfo("Europe/Madrid")).strftime("%Y-%m-%d")
        nombre = _nombre_descarga(f"{proyecto.nombre} {fecha}", "etlmaster")
        self.repo.registrar_actividad(
            proyecto_id,
            "Proyecto exportado a un archivo .etlmaster "
            + ("con los datos cargados." if con_datos else "solo con los pasos, sin datos."),
            ahora,
        )
        return contenido, nombre, "application/json; charset=utf-8"

    @staticmethod
    def _lista_de_archivo(datos: dict, clave: str, papel: str) -> list:
        """Lista de una sección del archivo importado, validada en llano.

        Args:
            datos: contenido JSON del archivo.
            clave: sección pedida (fuentes, nodos…).
            papel: cómo llamar a la sección en el error.

        Returns:
            La lista; vacía si la sección no viene.

        Raises:
            ValueError: si la sección viene pero no es una lista.
        """
        valor = datos.get(clave, [])
        if not isinstance(valor, list):
            raise ValueError(
                f"Ese archivo trae {papel} con una forma que no encaja. No se ha importado nada."
            )
        return valor

    @staticmethod
    def _columnas_de_archivo(crudas: Any, papel: str) -> tuple[Columna, ...]:
        """Columnas de una fuente o esquema del archivo, validadas.

        Args:
            crudas: lista de {nombre, tipo} tal cual viene.
            papel: de qué son las columnas, para el error en llano.

        Returns:
            Tupla de Columna sin nombres repetidos.

        Raises:
            ValueError: si alguna columna no encaja o se repite.
        """
        if crudas is None:
            return ()
        if not isinstance(crudas, list):
            raise ValueError(
                f"Ese archivo trae las columnas de {papel} con una forma "
                "que no encaja. No se ha importado nada."
            )
        columnas: list[Columna] = []
        vistos: set[str] = set()
        for cruda in crudas:
            if not isinstance(cruda, dict):
                raise ValueError(
                    f"Ese archivo trae una columna de {papel} que no se "
                    "entiende. No se ha importado nada."
                )
            try:
                columna = Columna(cruda.get("nombre"), cruda.get("tipo"))
            except (TypeError, ValueError):
                raise ValueError(
                    f"Ese archivo trae una columna de {papel} con nombre o "
                    "tipo que no encaja. No se ha importado nada."
                ) from None
            if columna.nombre.casefold() in vistos:
                raise ValueError(
                    f"Ese archivo trae dos columnas llamadas «{columna.nombre}» "
                    f"en {papel}. No se ha importado nada."
                )
            vistos.add(columna.nombre.casefold())
            columnas.append(columna)
        return tuple(columnas)

    @staticmethod
    def _fecha_de_archivo(cruda: Any, papel: str, ahora: datetime) -> datetime:
        """Fecha de una carga del archivo, o el momento de importar.

        Args:
            cruda: fecha ISO tal cual viene, o ``None`` si no viene.
            papel: de qué es la fecha, para el error en llano.
            ahora: instante de la importación, si la fecha no viene.

        Returns:
            Datetime consciente de zona en UTC.

        Raises:
            ValueError: si la fecha viene pero no se entiende.
        """
        if cruda is None:
            return ahora
        if not isinstance(cruda, str):
            raise ValueError(
                f"Ese archivo trae {papel} con una fecha que no se "
                "entiende. No se ha importado nada."
            )
        try:
            fecha = datetime.fromisoformat(cruda.replace("Z", "+00:00"))
        except ValueError:
            raise ValueError(
                f"Ese archivo trae {papel} con una fecha que no se "
                "entiende. No se ha importado nada."
            ) from None
        if fecha.tzinfo is None:
            fecha = fecha.replace(tzinfo=UTC)
        return fecha.astimezone(UTC)

    @staticmethod
    def _entero_de_archivo(crudo: Any, papel: str) -> int:
        """Entero no negativo del archivo (avisos de una carga).

        Args:
            crudo: valor tal cual viene, o ``None`` si no viene.
            papel: qué cuenta el número, para el error en llano.

        Returns:
            El entero; 0 si no viene.

        Raises:
            ValueError: si viene pero no es un entero no negativo.
        """
        if crudo is None:
            return 0
        if isinstance(crudo, bool) or not isinstance(crudo, int) or crudo < 0:
            raise ValueError(
                f"Ese archivo trae {papel} con un número que no encaja. No se ha importado nada."
            )
        return crudo

    def _nombre_importado_libre(self, nombre: str) -> tuple[str, bool]:
        """Nombre con el que entrará un proyecto importado, sin pisar.

        Args:
            nombre: nombre que trae el archivo.

        Returns:
            Par (nombre final, si el original ya estaba): si ya hay un
            proyecto con ese nombre entra como «Nombre (importado)» y
            numerado si hace falta; nunca sobrescribe.
        """
        ocupados = {proyecto.nombre.casefold() for proyecto in self.repo.listar_proyectos()}
        if nombre.casefold() not in ocupados:
            return nombre, False
        numero = 1
        while True:
            sufijo = " (importado)" if numero == 1 else f" (importado {numero})"
            candidato = f"{nombre[: 200 - len(sufijo)]}{sufijo}"
            if candidato.casefold() not in ocupados:
                return candidato, True
            numero += 1

    def _analizar_archivo_proyecto(self, contenido: bytes) -> dict:
        """Lee y valida entero un archivo .etlmaster, sin guardar nada.

        Todo o nada: se construyen en memoria el proyecto y todas sus
        piezas con ids nuevos ya remapeados; si algo no encaja (forma,
        referencias, un paso que esta versión no conoce) se falla en
        llano antes de tocar el repositorio. Los pasos retirados
        conocidos entran tal cual o convertidos por la migración, con
        aviso. Las credenciales que un archivo pudiera traer se quitan
        al entrar, igual que no salen al exportar.

        Args:
            contenido: bytes del archivo subido.

        Returns:
            Dict con las piezas listas para guardar y los avisos en
            llano de la revisión.

        Raises:
            ValueError: en lenguaje llano si el archivo no es un proyecto
                exportado válido; no se ha creado nada.
        """
        try:
            texto = contenido.decode("utf-8-sig")
            # Sin claves repetidas: con json.loads a secas, un archivo
            # artesanal con «nombre» dos veces se quedaba con el último
            # y el otro valor se perdía sin aviso (mismo control que la
            # llegada de datos, 0.11.13).
            datos = cargar_json_sin_duplicadas(texto)
        except ClaveJsonDuplicadaError as fallo:
            raise ValueError(
                f"Ese archivo trae la clave «{fallo.clave}» repetida y un "
                "valor taparía al otro. Deja una sola en el archivo y "
                "vuelve a subirlo. No se ha importado nada."
            ) from None
        except RecursionError:
            raise ValueError(
                "Ese archivo está anidado demasiado profundo para leerlo. No se ha importado nada."
            ) from None
        except (UnicodeDecodeError, ValueError, AttributeError):
            raise ValueError(
                "Ese archivo no es un proyecto de ETLMaster (.etlmaster): "
                "exporta un proyecto y sube ese archivo. No se ha importado nada."
            ) from None
        if not isinstance(datos, dict) or datos.get("formato") != "etlmaster-proyecto":
            raise ValueError(
                "Ese archivo no es un proyecto de ETLMaster (.etlmaster): "
                "exporta un proyecto y sube ese archivo. No se ha importado nada."
            )
        version = datos.get("version")
        if version not in (1, 2, 3, 4, 5):
            raise ValueError(
                "Ese archivo es de otra versión del formato de proyecto y "
                "esta versión de ETLMaster no sabe leerlo. No se ha importado nada."
            )
        con_datos = datos.get("con_datos", False)
        if not isinstance(con_datos, bool):
            raise ValueError(
                "Ese archivo no dice bien si lleva datos o solo los pasos. No se ha importado nada."
            )
        datos_proyecto = datos.get("proyecto")
        if not isinstance(datos_proyecto, dict):
            raise ValueError("Ese archivo no trae el nombre del proyecto. No se ha importado nada.")
        nombre = self._nombre_proyecto_limpio(str(datos_proyecto.get("nombre") or ""))
        descripcion = datos_proyecto.get("descripcion") or ""
        if not isinstance(descripcion, str):
            raise ValueError(
                "Ese archivo trae la descripción del proyecto con una forma "
                "que no encaja. No se ha importado nada."
            )
        ahora = self._ahora()
        nombre_final, nombre_repetido = self._nombre_importado_libre(nombre)
        proyecto = Proyecto(
            id=_nuevo_id(), nombre=nombre_final, creado_en=ahora, descripcion=descripcion
        )

        fuentes: list[tuple[Fuente, list[tuple[Carga, list[dict]]]]] = []
        por_clave_fuente: dict[str, Fuente] = {}
        nombres_fuente: set[str] = set()
        total_filas = 0
        for cruda in self._lista_de_archivo(datos, "fuentes", "las fuentes"):
            if not isinstance(cruda, dict):
                raise ValueError(
                    "Ese archivo trae una fuente que no se entiende. No se ha importado nada."
                )
            clave = cruda.get("clave")
            nombre_fuente = cruda.get("nombre")
            if not isinstance(clave, str) or not clave or clave in por_clave_fuente:
                raise ValueError(
                    "Ese archivo trae fuentes con claves repetidas o vacías. "
                    "No se ha importado nada."
                )
            if not isinstance(nombre_fuente, str) or not nombre_fuente.strip():
                raise ValueError("Ese archivo trae una fuente sin nombre. No se ha importado nada.")
            if nombre_fuente.casefold() in nombres_fuente:
                raise ValueError(
                    f"Ese archivo trae dos fuentes llamadas «{nombre_fuente}». "
                    "No se ha importado nada."
                )
            nombres_fuente.add(nombre_fuente.casefold())
            columnas = self._columnas_de_archivo(
                cruda.get("columnas"), f"la fuente «{nombre_fuente}»"
            )
            detalle_crudo = cruda.get("detalle") or {}
            if not isinstance(detalle_crudo, dict):
                raise ValueError(
                    f"Ese archivo trae el detalle de la fuente «{nombre_fuente}» "
                    "con una forma que no encaja. No se ha importado nada."
                )
            detalle = _sin_secretos(detalle_crudo)
            origen = cruda.get("origen") or "archivo"
            fuente_id = _nuevo_id()
            cargas: list[tuple[Carga, list[dict]]] = []
            if con_datos:
                for carga_cruda in self._lista_de_archivo(cruda, "cargas", "las cargas"):
                    if not isinstance(carga_cruda, dict):
                        raise ValueError(
                            f"Ese archivo trae una carga de «{nombre_fuente}» que "
                            "no se entiende. No se ha importado nada."
                        )
                    filas_crudas = carga_cruda.get("filas") or []
                    if not isinstance(filas_crudas, list) or not all(
                        isinstance(fila, dict) for fila in filas_crudas
                    ):
                        raise ValueError(
                            f"Ese archivo trae filas de «{nombre_fuente}» con una "
                            "forma que no encaja. No se ha importado nada."
                        )
                    filas = [_valor_de_archivo(fila) for fila in filas_crudas]
                    total_filas += len(filas)
                    cargas.append(
                        (
                            Carga(
                                id=_nuevo_id(),
                                fuente_id=fuente_id,
                                fecha=self._fecha_de_archivo(
                                    carga_cruda.get("fecha"),
                                    f"una carga de «{nombre_fuente}»",
                                    ahora,
                                ),
                                num_filas=len(filas),
                                aviso_total=self._entero_de_archivo(
                                    carga_cruda.get("aviso_total"),
                                    f"los avisos de una carga de «{nombre_fuente}»",
                                ),
                            ),
                            filas,
                        )
                    )
            identidad = ""
            if origen in ("api", "url") and detalle.get("direccion"):
                identidad = f"{origen}|{str(detalle['direccion']).rstrip('/')}"
            elif origen == "sheets" and detalle.get("hoja_id"):
                identidad = f"sheets|{detalle['hoja_id']}|{detalle.get('pestana', '')}"
            elif origen == "base_datos" and detalle.get("tabla"):
                identidad = (
                    f"bd|{detalle.get('tipo', '')}|{detalle.get('servidor', '')}|"
                    f"{detalle.get('puerto') or ''}|{detalle.get('base_datos', '')}|"
                    f"{detalle['tabla']}"
                )
            filas_ultima = cargas[-1][1] if cargas else []
            huella = hashlib.sha256(
                repr((nombre_fuente, [c.nombre for c in columnas], filas_ultima)).encode(
                    "utf-8", "replace"
                )
            ).hexdigest()
            try:
                fuente = Fuente(
                    id=fuente_id,
                    proyecto_id=proyecto.id,
                    nombre=nombre_fuente,
                    tipo_archivo=str(cruda.get("tipo_archivo") or "csv"),
                    huella_sha256=huella,
                    columnas=columnas,
                    creado_en=ahora,
                    origen=str(origen),
                    identidad=identidad,
                    detalle=detalle,
                )
            except (TypeError, ValueError):
                raise ValueError(
                    f"Ese archivo trae la fuente «{nombre_fuente}» con un origen "
                    "o tipo que no encaja. No se ha importado nada."
                ) from None
            por_clave_fuente[clave] = fuente
            fuentes.append((fuente, cargas))

        nodos: list[Nodo] = []
        por_clave_nodo: dict[str, Nodo] = {}
        for crudo in self._lista_de_archivo(datos, "nodos", "los pasos del lienzo"):
            if not isinstance(crudo, dict):
                raise ValueError(
                    "Ese archivo trae un paso del lienzo que no se entiende. "
                    "No se ha importado nada."
                )
            clave = crudo.get("clave")
            if not isinstance(clave, str) or not clave or clave in por_clave_nodo:
                raise ValueError(
                    "Ese archivo trae pasos con claves repetidas o vacías. No se ha importado nada."
                )
            tipo = crudo.get("tipo")
            accion = crudo.get("accion")
            if tipo in ("accion", "repetir"):
                if not existe_accion(accion):
                    raise ValueError(
                        f"Ese archivo trae un paso que esta versión no conoce: "
                        f"«{accion}». Actualiza ETLMaster o quita ese paso del "
                        "proyecto de origen y vuelve a exportarlo. "
                        "No se ha importado nada."
                    )
            elif accion is not None:
                raise ValueError(
                    "Ese archivo trae un paso de fuente o salida con acción, "
                    "y eso no encaja. No se ha importado nada."
                )
            fuente_clave = crudo.get("fuente_clave")
            fuente_id = None
            if fuente_clave is not None:
                fuente_nodo = por_clave_fuente.get(str(fuente_clave))
                if fuente_nodo is None:
                    raise ValueError(
                        "Ese archivo trae un paso de fuente que apunta a una "
                        "fuente que no viene en el archivo. No se ha importado nada."
                    )
                fuente_id = fuente_nodo.id
            parametros = crudo.get("parametros") or {}
            if not isinstance(parametros, dict):
                raise ValueError(
                    "Ese archivo trae un paso con parámetros que no encajan. "
                    "No se ha importado nada."
                )
            try:
                nodo = Nodo(
                    id=_nuevo_id(),
                    proyecto_id=proyecto.id,
                    tipo=str(tipo or ""),
                    accion=accion,
                    fuente_id=fuente_id,
                    nombre=str(crudo.get("nombre") or ""),
                    parametros=_sin_secretos(parametros),
                    x=_coordenada(crudo.get("x")),
                    y=_coordenada(crudo.get("y")),
                    nombre_propio=(
                        bool(crudo["nombre_propio"])
                        if isinstance(crudo.get("nombre_propio"), bool)
                        else None
                    ),
                )
            except (TypeError, ValueError) as error:
                raise ValueError(
                    f"Ese archivo trae un paso que no encaja: {error} No se ha importado nada."
                ) from None
            por_clave_nodo[clave] = nodo
            nodos.append(nodo)
        # Padre de cada paso de dentro, resuelto con todas las claves.
        for crudo, nodo in zip(
            self._lista_de_archivo(datos, "nodos", "los pasos del lienzo"),
            nodos,
            strict=False,
        ):
            padre_clave = crudo.get("padre_clave") if isinstance(crudo, dict) else None
            if padre_clave is not None:
                padre = por_clave_nodo.get(str(padre_clave))
                if padre is None:
                    raise ValueError(
                        "Ese archivo trae un paso dentro de una caja que no "
                        "viene en el archivo. No se ha importado nada."
                    )
                nodo.padre_id = padre.id
        nodos, avisos_migracion = self._migrar_nodos(nodos)
        for nodo in nodos:
            if nodo.accion == "mi_codigo_python":
                codigo_imp = (nodo.parametros or {}).get("codigo")
                if isinstance(codigo_imp, str) and codigo_imp.strip():
                    nodo.parametros = _marcar_cuarentena(dict(nodo.parametros), codigo_imp)

        conexiones: list[Conexion] = []
        for cruda in self._lista_de_archivo(datos, "conexiones", "las conexiones"):
            if not isinstance(cruda, dict):
                raise ValueError(
                    "Ese archivo trae una conexión que no se entiende. No se ha importado nada."
                )
            origen_nodo = por_clave_nodo.get(str(cruda.get("origen_clave")))
            destino_nodo = por_clave_nodo.get(str(cruda.get("destino_clave")))
            if origen_nodo is None or destino_nodo is None:
                raise ValueError(
                    "Ese archivo trae una conexión que apunta a un paso que "
                    "no viene en el archivo. No se ha importado nada."
                )
            puerto = cruda.get("puerto") or 0
            if isinstance(puerto, bool) or not isinstance(puerto, int):
                raise ValueError(
                    "Ese archivo trae una conexión con un puerto que no "
                    "encaja. No se ha importado nada."
                )
            try:
                conexiones.append(
                    Conexion(
                        id=_nuevo_id(),
                        proyecto_id=proyecto.id,
                        origen_id=origen_nodo.id,
                        destino_id=destino_nodo.id,
                        salida=str(cruda.get("salida") or "correcta"),
                        puerto=puerto,
                    )
                )
            except (TypeError, ValueError) as error:
                raise ValueError(
                    f"Ese archivo trae una conexión que no encaja: {error} No se ha importado nada."
                ) from None
        try:
            validar_flujo(nodos, conexiones)
        except ValueError as error:
            raise ValueError(
                f"Ese archivo trae un flujo que no encaja: {error} No se ha importado nada."
            ) from None

        salidas: list[Salida] = []
        por_clave_salida: dict[str, Salida] = {}
        for cruda in self._lista_de_archivo(datos, "salidas", "las salidas"):
            if not isinstance(cruda, dict):
                raise ValueError(
                    "Ese archivo trae una salida que no se entiende. No se ha importado nada."
                )
            clave = cruda.get("clave")
            nodo_salida = por_clave_nodo.get(str(cruda.get("nodo_clave")))
            if not isinstance(clave, str) or not clave or clave in por_clave_salida:
                raise ValueError(
                    "Ese archivo trae salidas con claves repetidas o vacías. "
                    "No se ha importado nada."
                )
            if nodo_salida is None or nodo_salida.tipo != "salida":
                raise ValueError(
                    "Ese archivo trae una salida que no apunta a un paso de "
                    "salida del lienzo. No se ha importado nada."
                )
            try:
                salida = Salida(
                    id=_nuevo_id(),
                    proyecto_id=proyecto.id,
                    nodo_id=nodo_salida.id,
                    nombre=str(cruda.get("nombre") or nodo_salida.nombre),
                    nombre_propio=(
                        bool(cruda["nombre_propio"])
                        if isinstance(cruda.get("nombre_propio"), bool)
                        else nodo_salida.nombre_propio
                    ),
                    esquema=self._columnas_de_archivo(
                        cruda.get("esquema"), f"la salida «{nodo_salida.nombre}»"
                    ),
                    # Archivos de la 0.9.1/0.9.2 pueden traer
                    # «decision_apartadas» (incluso «incluir»): se ignora
                    # a propósito. La salida importada nace en rechazo
                    # automático, como todas; no se pierden las filas
                    # buenas ni el registro de las que no pasaron, que
                    # se descargan aparte con su motivo tras ejecutar.
                )
            except (TypeError, ValueError) as error:
                raise ValueError(
                    f"Ese archivo trae una salida que no encaja: {error} No se ha importado nada."
                ) from None
            por_clave_salida[clave] = salida
            salidas.append(salida)

        # Fotos congeladas: se reenganchan a la salida importada. Por
        # clave en archivos nuevos; en archivos antiguos, que traían
        # el id del equipo de origen, por el nombre de la salida que
        # la propia foto guarda.
        for fuente, _cargas in fuentes:
            if fuente.origen != "foto":
                continue
            detalle = dict(fuente.detalle)
            salida_clave = detalle.pop("salida_clave", None)
            destino = por_clave_salida.get(str(salida_clave)) if salida_clave else None
            if destino is None and detalle.get("salida_id"):
                nombre_salida = str(detalle.get("salida_nombre") or "")
                destino = next((s for s in salidas if s.nombre == nombre_salida), None)
            if destino is not None:
                detalle["salida_id"] = destino.id
                fuente.detalle = detalle

        informes: list[Informe] = []
        # Tarjetas del banco (versión 4): se resuelven tras leer el
        # banco, porque su fuente es una pieza, no una salida.
        tarjetas_crudas: list[dict] = []
        for crudo in self._lista_de_archivo(datos, "informes", "los informes"):
            if not isinstance(crudo, dict):
                raise ValueError(
                    "Ese archivo trae un informe que no se entiende. No se ha importado nada."
                )
            if str(crudo.get("tipo") or "informe") == "pieza":
                if version < 4:
                    raise ValueError(
                        "Ese archivo trae una tarjeta del banco pero dice "
                        "ser de una versión anterior del formato: no "
                        "encaja y no se ha importado nada."
                    )
                if crudo.get("salida_clave") is not None:
                    raise ValueError(
                        "Ese archivo trae una tarjeta del banco que "
                        "también apunta a una salida: cada tarjeta tiene "
                        "exactamente una fuente. No se ha importado nada."
                    )
                tarjetas_crudas.append(crudo)
                continue
            if crudo.get("pieza_clave") is not None:
                raise ValueError(
                    "Ese archivo trae un informe que también apunta a "
                    "una pieza del banco: cada tarjeta tiene exactamente "
                    "una fuente. No se ha importado nada."
                )
            salida_informe = por_clave_salida.get(str(crudo.get("salida_clave")))
            if salida_informe is None:
                raise ValueError(
                    "Ese archivo trae un informe que apunta a una salida que "
                    "no viene en el archivo. No se ha importado nada."
                )
            agrupar = crudo.get("agrupar") or []
            if not isinstance(agrupar, list) or not all(
                isinstance(campo, str) for campo in agrupar
            ):
                raise ValueError(
                    "Ese archivo trae un informe con la agrupación que no "
                    "encaja. No se ha importado nada."
                )
            parametros = crudo.get("parametros") or {}
            if not isinstance(parametros, dict):
                raise ValueError(
                    "Ese archivo trae un informe con parámetros que no "
                    "encajan. No se ha importado nada."
                )
            campo_medida = crudo.get("campo_medida")
            try:
                informes.append(
                    Informe(
                        id=_nuevo_id(),
                        proyecto_id=proyecto.id,
                        salida_id=salida_informe.id,
                        nombre=str(crudo.get("nombre") or ""),
                        agrupar=tuple(agrupar),
                        medida=str(crudo.get("medida") or "contar"),
                        campo_medida=str(campo_medida) if campo_medida else None,
                        creado_en=ahora,
                        tipo=str(crudo.get("tipo") or "informe"),
                        parametros=_sin_secretos(parametros),
                    )
                )
            except (TypeError, ValueError) as error:
                raise ValueError(
                    f"Ese archivo trae un informe que no encaja: {error} No se ha importado nada."
                ) from None

        # Banco de construcción (versión 3): declarativo, sin código
        # libre. Todo o nada igual que el resto: si una pieza, un cable
        # o una referencia no encaja, no se importa nada.
        banco_piezas: list[PiezaBanco] = []
        banco_cables: list[CableBanco] = []
        banco_componentes: list[ComponenteBanco] = []
        por_clave_pieza: dict[str, PiezaBanco] = {}
        banco_crudo = datos.get("banco")
        if banco_crudo is not None and version < 3:
            raise ValueError(
                "Ese archivo trae un banco de construcción pero dice ser de "
                "una versión anterior del formato: no encaja y no se ha "
                "importado nada."
            )
        if banco_crudo is not None:
            if not isinstance(banco_crudo, dict):
                raise ValueError(
                    "Ese archivo trae el banco de construcción con una forma "
                    "que no encaja. No se ha importado nada."
                )

            def parametros_de_archivo(
                tipo: str, crudos: Any, mapa_claves: dict, papel: str
            ) -> dict:
                if crudos is None:
                    crudos = {}
                if not isinstance(crudos, dict):
                    raise ValueError(
                        f"Ese archivo trae {papel} con parámetros que no "
                        "encajan. No se ha importado nada."
                    )
                parametros = _sin_secretos(dict(crudos))
                if tipo == "elegir_tabla":
                    salida_clave = parametros.pop("salida_clave", None)
                    if salida_clave is None:
                        parametros["salida_id"] = ""
                    else:
                        salida_destino = por_clave_salida.get(str(salida_clave))
                        if salida_destino is None:
                            raise ValueError(
                                f"Ese archivo trae {papel} que elige una salida "
                                "que no viene en el archivo. No se ha importado nada."
                            )
                        parametros["salida_id"] = salida_destino.id
                huecos = parametros.get("huecos")
                if isinstance(huecos, list):
                    nuevos_huecos = []
                    for hueco in huecos:
                        if not isinstance(hueco, dict):
                            nuevos_huecos.append(hueco)
                            continue
                        hueco = dict(hueco)
                        origen_clave = hueco.pop("origen_clave", None)
                        hueco["origen_id"] = (
                            mapa_claves.get(str(origen_clave), "")
                            if origen_clave is not None
                            else str(hueco.get("origen_id") or "")
                        )
                        nuevos_huecos.append(hueco)
                    parametros["huecos"] = nuevos_huecos
                return parametros

            piezas_crudas = self._lista_de_archivo(banco_crudo, "piezas", "las piezas del banco")
            por_clave_pieza: dict[str, PiezaBanco] = {}
            for cruda in piezas_crudas:
                if not isinstance(cruda, dict):
                    raise ValueError(
                        "Ese archivo trae una pieza del banco que no se "
                        "entiende. No se ha importado nada."
                    )
                clave = cruda.get("clave")
                if not isinstance(clave, str) or not clave or clave in por_clave_pieza:
                    raise ValueError(
                        "Ese archivo trae piezas del banco con claves repetidas "
                        "o vacías. No se ha importado nada."
                    )
                por_clave_pieza[clave] = PiezaBanco(
                    id=_nuevo_id(),
                    proyecto_id=proyecto.id,
                    tipo=str(cruda.get("tipo") or ""),
                    nombre=str(cruda.get("nombre") or ""),
                    parametros={},
                    x=_coordenada(cruda.get("x")),
                    y=_coordenada(cruda.get("y")),
                )
            mapa_claves_pieza = {clave: pieza.id for clave, pieza in por_clave_pieza.items()}
            for cruda in piezas_crudas:
                pieza = por_clave_pieza[str(cruda.get("clave"))]
                try:
                    pieza.parametros = parametros_de_archivo(
                        pieza.tipo,
                        cruda.get("parametros"),
                        mapa_claves_pieza,
                        f"la pieza «{pieza.nombre}»",
                    )
                except (TypeError, ValueError) as error:
                    if "No se ha importado" in str(error):
                        raise
                    raise ValueError(
                        f"Ese archivo trae una pieza del banco que no encaja: "
                        f"{error} No se ha importado nada."
                    ) from None
                codigo_imp = pieza.parametros.get("codigo_r_editado")
                if isinstance(codigo_imp, str) and codigo_imp.strip():
                    pieza.parametros = _marcar_cuarentena(pieza.parametros, codigo_imp)
                banco_piezas.append(pieza)
            for cruda in self._lista_de_archivo(banco_crudo, "cables", "los cables del banco"):
                if not isinstance(cruda, dict):
                    raise ValueError(
                        "Ese archivo trae un cable del banco que no se "
                        "entiende. No se ha importado nada."
                    )
                origen = por_clave_pieza.get(str(cruda.get("origen_clave")))
                destino = por_clave_pieza.get(str(cruda.get("destino_clave")))
                if origen is None or destino is None:
                    raise ValueError(
                        "Ese archivo trae un cable del banco que apunta a una "
                        "pieza que no viene en el archivo. No se ha importado nada."
                    )
                try:
                    banco_cables.append(
                        CableBanco(
                            id=_nuevo_id(),
                            proyecto_id=proyecto.id,
                            origen_id=origen.id,
                            destino_id=destino.id,
                            puerto_origen=str(cruda.get("puerto_origen") or "tabla"),
                            puerto_destino=str(cruda.get("puerto_destino") or "tabla"),
                        )
                    )
                except (TypeError, ValueError) as error:
                    raise ValueError(
                        f"Ese archivo trae un cable del banco que no encaja: "
                        f"{error} No se ha importado nada."
                    ) from None
            try:
                banco_mod.validar_grafo(banco_piezas, banco_cables)
            except ValueError as error:
                raise ValueError(
                    f"Ese archivo trae un banco de construcción que no encaja: "
                    f"{error} No se ha importado nada."
                ) from None
            for crudo in self._lista_de_archivo(
                banco_crudo, "componentes", "los componentes del banco"
            ):
                if not isinstance(crudo, dict):
                    raise ValueError(
                        "Ese archivo trae un componente del banco que no se "
                        "entiende. No se ha importado nada."
                    )
                piezas_componente = []
                claves_componente = {
                    str(dato.get("clave") or ""): str(dato.get("clave") or "")
                    for dato in crudo.get("piezas") or []
                    if isinstance(dato, dict)
                }
                for dato in crudo.get("piezas") or []:
                    if not isinstance(dato, dict):
                        raise ValueError(
                            "Ese archivo trae un componente del banco con una "
                            "pieza que no se entiende. No se ha importado nada."
                        )
                    piezas_componente.append(
                        {
                            "clave": dato.get("clave"),
                            "tipo": dato.get("tipo"),
                            "nombre": dato.get("nombre"),
                            "parametros": parametros_de_archivo(
                                str(dato.get("tipo") or ""),
                                dato.get("parametros"),
                                claves_componente,
                                "un componente del banco",
                            ),
                            "x": dato.get("x"),
                            "y": dato.get("y"),
                        }
                    )
                # Validar tipos de pieza del componente sin guardarlo.
                for dato in piezas_componente:
                    PiezaBanco(
                        id="componente",
                        proyecto_id=proyecto.id,
                        tipo=str(dato.get("tipo") or ""),
                        nombre=str(dato.get("nombre") or ""),
                        parametros=dict(dato.get("parametros") or {}),
                        x=_coordenada(dato.get("x")),
                        y=_coordenada(dato.get("y")),
                    )
                banco_componentes.append(
                    ComponenteBanco(
                        id=_nuevo_id(),
                        proyecto_id=proyecto.id,
                        nombre=str(crudo.get("nombre") or ""),
                        definicion={
                            "piezas": piezas_componente,
                            "cables": [
                                dict(dato)
                                for dato in crudo.get("cables") or []
                                if isinstance(dato, dict)
                            ],
                        },
                        creado_en=ahora,
                    )
                )

        # Tarjetas del banco ya con el banco leído: vinculadas a su
        # pieza importada, o marcadas sin origen si viajaban sin ella.
        piezas_con_tarjeta: set[str] = set()
        for crudo in tarjetas_crudas:
            parametros = crudo.get("parametros") or {}
            if not isinstance(parametros, dict):
                raise ValueError(
                    "Ese archivo trae una tarjeta del banco con "
                    "parámetros que no encajan. No se ha importado nada."
                )
            pieza_clave = crudo.get("pieza_clave")
            if pieza_clave is None:
                pieza_id = _nuevo_id()  # sin origen, con su nombre guardado
            else:
                pieza_destino = por_clave_pieza.get(str(pieza_clave))
                if pieza_destino is None:
                    raise ValueError(
                        "Ese archivo trae una tarjeta del banco que "
                        "apunta a una pieza que no viene en el archivo. "
                        "No se ha importado nada."
                    )
                pieza_id = pieza_destino.id
                if pieza_id in piezas_con_tarjeta:
                    raise ValueError(
                        "Ese archivo trae dos tarjetas para la misma "
                        "pieza del banco: cada pieza tiene una tarjeta. "
                        "No se ha importado nada."
                    )
                piezas_con_tarjeta.add(pieza_id)
            try:
                informes.append(
                    Informe(
                        id=_nuevo_id(),
                        proyecto_id=proyecto.id,
                        salida_id=None,
                        nombre=str(crudo.get("nombre") or ""),
                        agrupar=(),
                        medida="pieza",
                        campo_medida=None,
                        creado_en=ahora,
                        tipo="pieza",
                        parametros=_sin_secretos(parametros),
                        pieza_id=pieza_id,
                    )
                )
            except (TypeError, ValueError) as error:
                raise ValueError(
                    f"Ese archivo trae una tarjeta del banco que no "
                    f"encaja: {error} No se ha importado nada."
                ) from None

        programaciones: list[Programacion] = []
        for cruda in self._lista_de_archivo(datos, "programaciones", "las programaciones"):
            if not isinstance(cruda, dict):
                raise ValueError(
                    "Ese archivo trae una programación que no se entiende. No se ha importado nada."
                )
            try:
                horario = self._horario_desde_datos(cruda)
                programaciones.append(
                    Programacion(
                        id=_nuevo_id(),
                        proyecto_id=proyecto.id,
                        nombre=str(cruda.get("nombre") or ""),
                        horario=horario,
                        activa=False,
                        creada_en=ahora,
                        proxima_en=None,
                    )
                )
            except (TypeError, ValueError) as error:
                raise ValueError(
                    f"Ese archivo trae una programación que no encaja: {error} "
                    "No se ha importado nada."
                ) from None
        fuentes_sin_datos = [fuente.nombre for fuente, cargas in fuentes if not cargas]
        avisos: list[str] = []
        if con_datos and total_filas:
            avisos.append(
                f"El archivo lleva datos: {total_filas} "
                f"{_plural(total_filas, 'fila', 'filas')} en total. "
                "Se importarán tal cual llegaron."
            )
        elif con_datos:
            avisos.append("El archivo dice llevar datos, pero no lleva ninguna fila.")
        if fuentes_sin_datos:
            lista = ", ".join(f"«{nombre}»" for nombre in fuentes_sin_datos)
            avisos.append(
                f"Habrá que volver a cargar los datos de: {lista}. "
                "Quedan registradas con sus columnas, sin filas."
            )
        if any(fuente.origen in ("base_datos", "api") for fuente, _c in fuentes):
            avisos.append(
                "No viajan contraseñas ni claves: si una fuente era de base "
                "de datos o de una API, te pedirá la clave al volver a cargarla."
            )
        if nombre_repetido:
            avisos.append(
                f"Ya hay un proyecto llamado «{nombre}»: se importará como "
                f"«{nombre_final}», sin tocar el que ya tienes."
            )
        if programaciones:
            avisos.append(
                f"Trae {len(programaciones)} "
                f"{_plural(len(programaciones), 'programación', 'programaciones')}: "
                "entrará pausada y no se ejecutará hasta que la actives "
                "en «6 · Programar»."
                if len(programaciones) == 1
                else f"Trae {len(programaciones)} programaciones: entrarán "
                "pausadas y no se ejecutarán hasta que las actives en "
                "«6 · Programar»."
            )
        avisos.extend(avisos_migracion)
        avisos.append(
            "Al importarlo no se ejecutará nada: las salidas quedarán sin "
            "ejecutar hasta que pulses «▶ Ejecutar transformación»."
        )
        return {
            "nombre": nombre,
            "descripcion": descripcion,
            "nombre_final": nombre_final,
            "con_datos": con_datos,
            "proyecto": proyecto,
            "fuentes": fuentes,
            "nodos": nodos,
            "conexiones": conexiones,
            "salidas": salidas,
            "informes": informes,
            "banco_piezas": banco_piezas,
            "banco_cables": banco_cables,
            "banco_componentes": banco_componentes,
            "programaciones": programaciones,
            "total_filas": total_filas,
            "avisos": avisos,
        }

    def revisar_importacion(self, contenido: bytes) -> dict:
        """Revisa un archivo .etlmaster sin crear nada.

        Args:
            contenido: bytes del archivo subido.

        Returns:
            Dict {nombre, descripcion, con_datos, num_fuentes, num_pasos,
            num_salidas, num_informes, total_filas, fuentes, avisos} para
            la pantalla de revisión previa a importar.

        Raises:
            ValueError: en llano si el archivo no es un proyecto válido.
        """
        analisis = self._analizar_archivo_proyecto(contenido)
        return {
            "nombre": analisis["nombre"],
            "descripcion": analisis["descripcion"],
            "con_datos": analisis["con_datos"],
            "num_fuentes": len(analisis["fuentes"]),
            "num_pasos": sum(1 for nodo in analisis["nodos"] if nodo.tipo == "accion"),
            "num_salidas": len(analisis["salidas"]),
            "num_informes": len(analisis["informes"]),
            "num_piezas_banco": len(analisis.get("banco_piezas") or []),
            "num_programaciones": len(analisis.get("programaciones") or []),
            "total_filas": analisis["total_filas"],
            "fuentes": [fuente.nombre for fuente, _cargas in analisis["fuentes"]],
            "avisos": analisis["avisos"],
        }

    @_con_cerrojo
    def importar_proyecto(self, contenido: bytes) -> dict:
        """Importa un archivo .etlmaster como proyecto nuevo.

        Nunca sobrescribe (nombre repetido entra como «(importado)»),
        remapea todos los ids y no ejecuta nada: sin ejecuciones y con
        las salidas «sin ejecutar». Las fuentes sin datos quedan
        registradas sin cargas, como al duplicar solo los pasos. Todo o
        nada: la validación entera va antes de guardar.

        Args:
            contenido: bytes del archivo subido.

        Returns:
            Resumen de tarjeta del proyecto importado.

        Raises:
            ValueError: en llano si el archivo no es válido; no se crea
                nada.
        """
        analisis = self._analizar_archivo_proyecto(contenido)
        proyecto = analisis["proyecto"]
        try:
            self.repo.guardar_proyecto(proyecto)
            for fuente, cargas in analisis["fuentes"]:
                self.repo.guardar_fuente(fuente)
                for carga, filas in cargas:
                    self.repo.guardar_carga(carga, filas)
            self.repo.guardar_flujo(proyecto.id, analisis["nodos"], analisis["conexiones"])
            self.repo.guardar_salidas(proyecto.id, analisis["salidas"])
            for informe in analisis["informes"]:
                self.repo.guardar_informe(informe)
            if analisis.get("banco_piezas") or analisis.get("banco_cables"):
                self.repo.guardar_banco(
                    proyecto.id,
                    analisis["banco_piezas"],
                    analisis["banco_cables"],
                )
            for componente in analisis.get("banco_componentes") or []:
                self.repo.guardar_componente_banco(componente)
            for programacion in analisis.get("programaciones") or []:
                self.repo.guardar_programacion(programacion)
        except Exception:
            # Todo o nada también si falla al guardar: fuera lo a medias.
            with contextlib.suppress(Exception):
                self.repo.borrar_proyecto(proyecto.id)
            raise
        con_datos = analisis["con_datos"] and analisis["total_filas"] > 0
        self.repo.registrar_actividad(
            proyecto.id,
            "Proyecto importado desde un archivo .etlmaster "
            + ("con sus datos cargados." if con_datos else "solo con los pasos, sin datos.")
            + " No se ha ejecutado nada.",
            self._ahora(),
        )
        return self._resumen_proyecto(proyecto)

    def listar_plantillas(self) -> list[dict]:
        """Catálogo de plantillas por tipo de negocio, como datos.

        Returns:
            Lista con metadatos del asistente «¿Qué quieres resolver?»
            (sector, tipos de negocio, ritmo, para quién, qué necesita,
            qué obtiene, palabras clave), nombres visibles de pasos y
            huecos de fuente que espera cada plantilla. El catálogo vive
            en ``plantillas.py`` y crece añadiendo datos, sin tocar UI.

            Son las 64 de siempre (43 General + 21 sectoriales) y las
            304 sectoriales contextualizadas del registro de tareas,
            con sus preguntas simples y su mapeo de columnas. La
            interfaz oculta las contextualizadas en «Todos» sin
            búsqueda (Todos sigue en 64 tarjetas) y las enseña en su
            sector y al buscar con texto. Cada entrada lleva sus
            ``categorias`` de filtro ya fusionadas: la sectorial de
            sector compuesto aparece en las dos que nombra.
        """
        salida = []
        orden_general = {p["id"]: i for i, p in enumerate(PLANTILLAS_GENERALES)}
        catalogo = catalogo_plantillas() + catalogo_contextualizadas()
        for orden, plantilla in enumerate(catalogo):
            try:
                meta = metadatos_plantilla(plantilla["id"])
            except KeyError:
                meta = {}
            # La vista por defecto abre con las operaciones generales en
            # llano (inventario fase 2), no con las secundarias antiguas
            # «Preparar…»: nombre y textos salen de la base general.
            es_base_general = plantilla["id"] in orden_general
            salida.append(
                {
                    "id": plantilla["id"],
                    "nombre": meta.get("nombre", plantilla["nombre"])
                    if es_base_general
                    else plantilla["nombre"],
                    "sector": plantilla["sector"],
                    "categorias": categorias_plantilla(plantilla),
                    "contextualizada": bool(plantilla.get("contextualizada")),
                    "preguntas": plantilla.get("preguntas") or [],
                    "mapeo_columnas": plantilla.get("mapeo_columnas") or {},
                    "tipos_negocio": plantilla["tipos_negocio"],
                    "entornos": plantilla["entornos"],
                    "ritmo": plantilla["ritmo"],
                    "para_quien": meta.get("descripcion", plantilla["para_quien"])
                    if es_base_general
                    else plantilla["para_quien"],
                    "necesitas": meta.get("necesitas", plantilla["necesitas"])
                    if es_base_general
                    else plantilla["necesitas"],
                    "obtienes": meta.get("obtienes", plantilla["obtienes"])
                    if es_base_general
                    else plantilla["obtienes"],
                    "descripcion": meta.get("descripcion", plantilla["descripcion"])
                    if es_base_general
                    else plantilla["descripcion"],
                    "que_no_hace": plantilla["que_no_hace"],
                    "palabras_clave": plantilla["palabras_clave"],
                    "tarea_llano": plantilla.get("tarea_llano") or "",
                    "ejemplo_guiado": plantilla.get("ejemplo_guiado"),
                    "pasos": [paso["nombre"] for paso in plantilla["pasos"]],
                    "fuentes": [
                        {"nombre": fuente["nombre"], "hueco": fuente["hueco"]}
                        for fuente in plantilla["fuentes"]
                    ],
                    "salida": plantilla["salida"]["nombre"],
                    "tipo_catalogo": meta.get("tipo", "sector"),
                    "base_id": meta.get("base_id", plantilla["id"]),
                    "base_nombre": meta.get("base_nombre", plantilla["nombre"]),
                    "declaracion_base": (
                        f"Es {meta.get('base_nombre', '').lower()}, con los nombres de tu sector."
                        if meta.get("tipo") in ("sector", "sector_contextualizada")
                        else ""
                    ),
                    "variantes": meta.get("variantes", []),
                    "variante_preseleccionada": meta.get("variante_preseleccionada", ""),
                    "ajustes": meta.get("ajustes", []),
                    "ajuste_columnas": meta.get("ajuste_columnas"),
                    "selector_variantes": "visible",
                    "_orden": (
                        (0, orden_general[plantilla["id"]])
                        if es_base_general
                        else (1, orden)
                        if plantilla["sector"] == "General"
                        else (2, orden)
                        if not plantilla.get("contextualizada")
                        else (3, orden)
                    ),
                }
            )
        # General primero en Todos: operaciones en llano por inventario,
        # después el resto de General, las sectoriales y al final las
        # contextualizadas (ocultas en Todos sin búsqueda).
        salida.sort(key=lambda x: x.pop("_orden"))
        return salida

    def catalogo_fase2(self) -> dict:
        """54 problemas, 50 preguntas, filtros y paquetes R cerrados."""
        # Categorías ya fusionadas (sin «Academia y clínica» junto a
        # Academia/Clínica): Todos, General segunda y los sectores.
        sectores = sorted(
            {
                categoria
                for p in catalogo_plantillas() + catalogo_contextualizadas()
                for categoria in categorias_plantilla(p)
                if categoria != "General"
            }
        )
        return {
            "problemas": [dict(x) for x in PROBLEMAS_FASE2],
            "preguntas_guiadas": [dict(x) for x in PREGUNTAS_GUIADAS],
            "filtros": filtros_catalogo(sectores),
            "paquetes_r": [dict(x) for x in PAQUETES_R_CERRADO],
            "plan_medicion_sesion_r": plan_medicion_sesion_r(),
        }

    def buscar_plantillas(self, texto: str = "", sector: str = "") -> list[dict]:
        """Busca por operación/variante; General antes que sector en Todos."""
        return buscar_catalogo(texto, sector)

    @_con_cerrojo
    def crear_proyecto_desde_plantilla(
        self,
        plantilla_id: str,
        variante_id: str = "",
        ajuste_columnas=None,
        con_ejemplo: bool = False,
        respuestas=None,
    ) -> dict:
        """Crea un proyecto desde una plantilla, sin datos y sin ejecutar.

        Las fuentes quedan registradas como huecos con las columnas
        esperadas declaradas y sin cargas; los pasos vienen hechos y
        conectados según el grafo de la plantilla hasta la salida, con
        su informe preparado. Nada precargado con filas: cargar los
        archivos y ejecutar sigue siendo decisión de la persona.

        Args:
            plantilla_id: id de la plantilla elegida.
            respuestas: respuestas a las preguntas simples de una
                contextualizada (dict pregunta_id -> respuesta), o
                ``None``/vacío si se saltan: el proyecto se crea
                igual, sin castigo. Cada respuesta se aplica de
                verdad (archivo anotado en su hueco, columnas
                renombradas en huecos y pasos, número en su paso,
                periodo anotado, apartar errores cambia la variante
                entre apartar y marcar donde el flujo lo permite).

        Returns:
            Resumen de tarjeta del proyecto creado, con la guía de tres
            pasos y los huecos que esperan archivo.

        Raises:
            ValueError: si la plantilla no existe.
        """
        plantilla_original = plantilla_por_id(plantilla_id)
        if plantilla_original is None:
            raise ValueError("Esa plantilla no existe. Elige una de la lista de plantillas.")
        plantilla = deepcopy(plantilla_original)
        meta = metadatos_plantilla(plantilla_id)
        respuestas_limpias = _validar_respuestas_contextualizada(plantilla, respuestas)
        variante_elegida = variante_id or meta["variante_preseleccionada"]
        # Apartar errores (solo excepciones/reglas lo preguntan)
        # decide la variante de verdad: apartar o dejar dentro
        # marcadas. Manda sobre la preseleccionada, no sobre una
        # variante elegida a mano en el detalle.
        if "apartar-errores" in respuestas_limpias and not variante_id:
            variante_elegida = (
                "apartar-excepciones"
                if respuestas_limpias["apartar-errores"].startswith("sí")
                else "marcar-excepciones"
            )
        if variante_elegida not in {v["id"] for v in meta["variantes"]}:
            raise ValueError("Esa variante no existe para esta plantilla. Elige una de la lista.")
        # La sectorial antigua ya viene con su variante
        # preseleccionada en su flujo: no se reaplica. La
        # contextualizada hereda el flujo de su base general, así
        # que su variante preseleccionada se aplica siempre al
        # crear (también si es la elegida), igual que en la base
        # general o al elegir otra variante.
        nota_variante = ""
        if (
            plantilla.get("contextualizada")
            or plantilla_id == meta["base_id"]
            or variante_elegida != meta["variante_preseleccionada"]
        ):
            nota_variante = _aplicar_variante_plantilla(
                plantilla, meta["base_id"], variante_elegida, ajuste_columnas
            )
        elif ajuste_columnas:
            nota_variante = _aplicar_variante_plantilla(
                plantilla, meta["base_id"], "__solo_ajuste__", ajuste_columnas
            )
        notas_respuestas = (
            _aplicar_respuestas_contextualizada(plantilla, respuestas_limpias)
            if respuestas_limpias
            else []
        )
        ahora = self._ahora()
        proyecto = Proyecto(
            id=_nuevo_id(),
            nombre=(f"Ejemplo: {plantilla['nombre']}" if con_ejemplo else plantilla["nombre"]),
            creado_en=ahora,
            descripcion=(
                "Datos ficticios de ejemplo sobre la plantilla; "
                "puedes borrarlo cuando quieras. " + plantilla["descripcion"]
                if con_ejemplo
                else plantilla["descripcion"]
            ),
        )
        fuentes = []
        nodos = []
        nodo_por_clave: dict[str, Nodo] = {}
        for indice, definicion in enumerate(plantilla["fuentes"]):
            columnas = tuple(Columna(nombre, tipo) for nombre, tipo in definicion["columnas"])
            huella = hashlib.sha256(
                repr((definicion["nombre"], [c.nombre for c in columnas])).encode("utf-8")
            ).hexdigest()
            fuente = Fuente(
                id=_nuevo_id(),
                proyecto_id=proyecto.id,
                nombre=definicion["nombre"],
                tipo_archivo="csv",
                huella_sha256=huella,
                columnas=columnas,
                creado_en=ahora,
                origen="archivo",
                detalle={"plantilla": plantilla["id"], "hueco": definicion["hueco"]},
            )
            fuentes.append(fuente)
            nodo = Nodo(
                id=_nuevo_id(),
                proyecto_id=proyecto.id,
                tipo="fuente",
                accion=None,
                fuente_id=fuente.id,
                nombre=definicion["hueco"],
                parametros={},
                x=40.0,
                y=float(40 + indice * 220),
            )
            nodos.append(nodo)
            nodo_por_clave[definicion["clave"]] = nodo
        conexiones = []
        for indice, paso in enumerate(plantilla["pasos"]):
            nodo = Nodo(
                id=_nuevo_id(),
                proyecto_id=proyecto.id,
                tipo="accion",
                accion=paso["accion"],
                fuente_id=None,
                nombre=paso["nombre"],
                parametros=paso["parametros"],
                x=float(420 + indice * 300),
                y=140.0,
            )
            nodos.append(nodo)
            nodo_por_clave[paso["clave"]] = nodo
            for puerto, entrada in enumerate(paso["entradas"]):
                conexiones.append(
                    Conexion(
                        id=_nuevo_id(),
                        proyecto_id=proyecto.id,
                        origen_id=nodo_por_clave[entrada].id,
                        destino_id=nodo.id,
                        salida="correcta",
                        puerto=puerto,
                    )
                )
        nodo_salida = Nodo(
            id=_nuevo_id(),
            proyecto_id=proyecto.id,
            tipo="salida",
            accion=None,
            fuente_id=None,
            nombre=plantilla["salida"]["nombre"],
            parametros={},
            nombre_propio=True,
            x=float(420 + len(plantilla["pasos"]) * 300),
            y=140.0,
        )
        nodos.append(nodo_salida)
        conexiones.append(
            Conexion(
                id=_nuevo_id(),
                proyecto_id=proyecto.id,
                origen_id=nodo_por_clave[plantilla["salida"]["entrada"]].id,
                destino_id=nodo_salida.id,
                salida="correcta",
                puerto=0,
            )
        )
        validar_flujo(nodos, conexiones)
        salida = Salida(
            id=_nuevo_id(),
            proyecto_id=proyecto.id,
            nodo_id=nodo_salida.id,
            nombre=plantilla["salida"]["nombre"],
            nombre_propio=True,
            esquema=(),
        )
        # Atómico: si guardar falla a mitad (disco lleno), el proyecto
        # recién creado se retira entero; no queda una tarjeta a
        # medias sin flujo ni salida en la lista.
        try:
            self.repo.guardar_proyecto(proyecto)
            for fuente in fuentes:
                self.repo.guardar_fuente(fuente)
                if con_ejemplo:
                    filas_ejemplo = _filas_ejemplo_plantilla(fuente.columnas)
                    self.repo.guardar_carga(
                        Carga(
                            id=_nuevo_id(),
                            fuente_id=fuente.id,
                            fecha=ahora,
                            num_filas=len(filas_ejemplo),
                            aviso_total=0,
                        ),
                        filas_ejemplo,
                    )
            self.repo.guardar_flujo(proyecto.id, nodos, conexiones)
            self.repo.guardar_salidas(proyecto.id, [salida])
            if plantilla.get("informe"):
                definicion_informe = plantilla["informe"]
                self.repo.guardar_informe(
                    Informe(
                        id=_nuevo_id(),
                        proyecto_id=proyecto.id,
                        salida_id=salida.id,
                        nombre=definicion_informe["nombre"],
                        agrupar=tuple(definicion_informe["agrupar"]),
                        medida=definicion_informe["medida"],
                        campo_medida=definicion_informe["campo_medida"],
                        creado_en=ahora,
                        parametros=(
                            {"orden": definicion_informe["orden"]}
                            if definicion_informe.get("orden")
                            else None
                        ),
                    )
                )
            _crear_banco_plantilla(self, proyecto.id, salida, plantilla, variante_elegida)
        except Exception:
            with contextlib.suppress(Exception):
                self.repo.borrar_proyecto(proyecto.id)
            raise
        huecos = [fuente.detalle["hueco"] for fuente in fuentes]
        self._actividad_segura(
            proyecto.id,
            f"Proyecto creado desde la plantilla «{plantilla['nombre']}» "
            f"(base «{meta['base_nombre']}», variante «{variante_elegida}»). "
            + (nota_variante + " " if nota_variante else "")
            + (
                "Respuestas aplicadas: " + "; ".join(notas_respuestas) + ". "
                if notas_respuestas
                else ""
            )
            + "Guía: 1) proyecto creado; 2) suelta tus archivos en los huecos "
            f"({'; '.join(huecos)}); 3) ejecuta y mira tu informe. "
            "Sin datos precargados.",
            ahora,
        )
        resumen = self._resumen_proyecto(proyecto)
        resumen["base_id"] = meta["base_id"]
        resumen["variante_id"] = variante_elegida
        resumen["guia_plantilla"] = [
            "Proyecto creado con el flujo ya montado.",
            (
                "Lleva datos ficticios de ejemplo: ejecútalo y mira el "
                "resultado; luego suelta tus archivos en los huecos de "
                "Llegada: " + "; ".join(huecos)
                if con_ejemplo
                else "Suelta tus archivos en los huecos de Llegada: " + "; ".join(huecos)
            ),
            "Ejecuta la transformación y mira tu informe en Informes.",
        ]
        resumen["con_ejemplo"] = con_ejemplo
        resumen["respuestas_aplicadas"] = notas_respuestas
        return resumen

    # -- Fuentes: llegada en bruto ----------------------------------------

    @_con_cerrojo
    def _guardar_fuente_nueva(
        self, fuente: Fuente, carga: Carga, filas: list, texto_actividad: str
    ) -> None:
        """Guarda fuente, carga y nodo sin dejar nada a medias.

        Si guardar falla a mitad (disco lleno, 0.9.8), la fuente recién
        creada se retira: no queda una tarjeta huérfana sin datos ni un
        nodo apuntando a nada. Lo que ya había no se toca.
        """
        proyecto_id = fuente.proyecto_id
        try:
            self.repo.guardar_fuente(fuente)
            self.repo.guardar_carga(carga, filas)
            self._purgar_cargas_antiguas(fuente.id)
            nodos, conexiones = self.repo.cargar_flujo(proyecto_id)
            # Primer hueco de la rejilla que no pise ningún nodo: una
            # foto guardada desde Salida no debe caer encima de la salida.
            hueco = 0
            while any(
                abs(nodo.x - (40 + (hueco % 4) * 260)) < 230
                and abs(nodo.y - (40 + (hueco // 4) * 170)) < 150
                for nodo in nodos
            ):
                hueco += 1
            nodo = Nodo(
                id=_nuevo_id(),
                proyecto_id=proyecto_id,
                tipo="fuente",
                accion=None,
                fuente_id=fuente.id,
                nombre=fuente.nombre,
                parametros={},
                x=float(40 + (hueco % 4) * 260),
                y=float(40 + (hueco // 4) * 170),
            )
            self.repo.guardar_flujo(proyecto_id, [*nodos, nodo], conexiones)
        except Exception as error:
            with contextlib.suppress(Exception):
                self.repo.borrar_fuente(fuente.id)
            if es_error_espacio(error):
                raise ErrorEspacioDisco(MENSAJE_SIN_ESPACIO) from None
            raise
        self._actividad_segura(proyecto_id, texto_actividad, fuente.creado_en)

    @_con_cerrojo
    def subir_fuente(
        self,
        proyecto_id: str,
        nombre_archivo: str,
        contenido: bytes,
        opciones: dict | None = None,
    ) -> dict:
        """Sube un archivo como fuente nueva, tal cual viene.

        Guarda fuente, carga y filas en bruto, detecta tipos solo para
        avisar y crea el nodo fuente en el lienzo en una posición libre en
        cascada.

        Args:
            proyecto_id: id del proyecto.
            nombre_archivo: nombre del archivo subido.
            contenido: bytes del archivo tal cual.
            opciones: elección ya hecha si el archivo trae varias tablas
                posibles (archivo_zip, tabla_sqlite, clave_json,
                separador_csv o columnas_ancho_fijo); ver
                formatos.leer_archivo_con_avisos.

        Returns:
            Detalle de la fuente creada.

        Raises:
            ValueError: si el proyecto no existe, ya hay una fuente con ese
                nombre o con el mismo contenido, o el archivo está corrupto.
            EleccionNecesariaError: si hay que elegir tabla/archivo/columnas.
        """
        self._proyecto_o_error(proyecto_id)
        # Como recargar y registrar: ni durante una ejecución (el
        # lienzo cambiaría bajo el cálculo) ni en paralelo con otra
        # subida (el control de duplicados se leía sin cerrojo).
        self._comprobar_no_ejecutando(proyecto_id)
        nombre = Path(nombre_archivo or "archivo").name.strip() or "archivo"
        huella = hashlib.sha256(contenido).hexdigest()
        existentes = self.repo.listar_fuentes(proyecto_id)
        for fuente in existentes:
            if fuente.nombre.casefold() == nombre.casefold():
                raise ValueError(
                    f"Ya hay una fuente con ese nombre en este proyecto: «{fuente.nombre}». "
                    "Si quieres actualizarla con este archivo, usa «Volver a cargar» "
                    "en su tarjeta; si es un archivo distinto, cámbiale el nombre y "
                    "vuelve a intentarlo. No se ha subido nada."
                )
        for fuente in existentes:
            if fuente.origen == "archivo" and fuente.huella_sha256 == huella:
                raise ValueError(
                    "Ese archivo tiene el mismo contenido que la fuente "
                    f"«{fuente.nombre}» de este proyecto, aunque se llame "
                    f"«{nombre}»: renombrarlo no lo convierte en una fuente nueva "
                    "y no se permite la misma fuente dos veces. Si quieres "
                    "actualizarla, usa «Volver a cargar» en la tarjeta de "
                    f"«{fuente.nombre}»; si la quieres como fuente aparte, "
                    "elimina primero la que ya está. No se ha subido nada."
                )
        columnas_nombres, filas, avisos_archivo = leer_archivo_con_avisos(
            nombre, contenido, opciones
        )
        columnas = tuple(detectar_tipos(columnas_nombres, filas))
        aviso = aviso_tipos(columnas_nombres, filas)
        ahora = self._ahora()
        fuente = Fuente(
            id=_nuevo_id(),
            proyecto_id=proyecto_id,
            nombre=nombre,
            tipo_archivo=_tipo_archivo(nombre),
            huella_sha256=huella,
            columnas=columnas,
            creado_en=ahora,
        )
        carga = Carga(
            id=_nuevo_id(),
            fuente_id=fuente.id,
            fecha=ahora,
            num_filas=len(filas),
            aviso_total=int(aviso["total"]),
        )
        self._guardar_fuente_nueva(
            fuente,
            carga,
            filas,
            f"Fuente «{nombre}» subida con {_miles(len(filas))} "
            f"{_plural(len(filas), 'fila', 'filas')} tal cual.",
        )
        detalle = self._detalle_fuente(fuente)
        if avisos_archivo:
            detalle["avisos_archivo"] = avisos_archivo
        return detalle

    @_con_cerrojo
    def _registrar_fuente(
        self,
        proyecto_id: str,
        nombre: str,
        tipo_archivo: str,
        origen: str,
        identidad: str,
        detalle: dict,
        columnas_nombres: list,
        filas: list,
        mensaje_duplicado: str,
    ) -> dict:
        """Registra una fuente externa cargada en bruto, con su historial.

        Args:
            proyecto_id: id del proyecto.
            nombre: nombre visible de la fuente.
            tipo_archivo: marca del origen (base_datos, api, url, sheets).
            origen: origen de los datos.
            identidad: clave de duplicados del origen, sin secretos.
            detalle: datos no secretos de la conexión.
            columnas_nombres: nombres de columna tal cual llegaron.
            filas: filas en bruto, tal cual llegaron.
            mensaje_duplicado: texto llano si la identidad ya existe.

        Returns:
            Detalle de la fuente creada.

        Raises:
            ValueError: si ya hay una fuente con esa identidad.
        """
        self._proyecto_o_error(proyecto_id)
        self._comprobar_no_ejecutando(proyecto_id)
        if self.comprobar_cuota_carga is not None:
            # Tamaño real que ocupará la carga, antes de guardarla:
            # comprobar 1 byte dejaba traer datos sin límite de cuota.
            estimado = len(json.dumps(filas, ensure_ascii=False, default=str).encode("utf-8"))
            self.comprobar_cuota_carga(estimado)
        for fuente in self.repo.listar_fuentes(proyecto_id):
            if identidad and fuente.identidad.casefold() == identidad.casefold():
                raise ValueError(mensaje_duplicado)
        columnas = tuple(detectar_tipos(columnas_nombres, filas))
        aviso = aviso_tipos(columnas_nombres, filas)
        ahora = self._ahora()
        huella = hashlib.sha256(
            repr((columnas_nombres, filas)).encode("utf-8", "replace")
        ).hexdigest()
        fuente = Fuente(
            id=_nuevo_id(),
            proyecto_id=proyecto_id,
            nombre=nombre,
            tipo_archivo=tipo_archivo,
            huella_sha256=huella,
            columnas=columnas,
            creado_en=ahora,
            origen=origen,
            identidad=identidad,
            detalle=detalle,
        )
        carga = Carga(
            id=_nuevo_id(),
            fuente_id=fuente.id,
            fecha=ahora,
            num_filas=len(filas),
            aviso_total=int(aviso["total"]),
        )
        self._guardar_fuente_nueva(
            fuente,
            carga,
            filas,
            f"Fuente «{nombre}» cargada con {_miles(len(filas))} "
            f"{_plural(len(filas), 'fila', 'filas')} tal cual.",
        )
        return self._detalle_fuente(fuente)

    # -- Fuentes: base de datos -------------------------------------------

    def tipos_base_datos(self) -> dict:
        """Catálogo de tipos de base de datos para la tarjeta de llegada.

        Returns:
            Dict {"tipos": [...]} con id, nombre, puerto, servidor, archivo.
        """
        return {"tipos": [dict(tipo) for tipo in bases_datos.TIPOS_BD]}

    def _validar_bd_en_servidor(self, datos: dict) -> str | None:
        """En servidor, una cuenta no toca archivos ni BD internas.

        Sin esto, una cuenta usuaria podía cargar/exportar sobre
        ``cuentas.db`` del servidor (huellas y roles) o sobre la
        base de otra cuenta: apropiación total de administración.
        Los archivos SQLite/Access se suben por Llegada; las bases
        de servidor solo a destinos públicos, como las fuentes web.

        Returns:
            La IP pública validada a la que hay que conectar tal cual
            (sin volver a resolver el nombre: DNS rebinding con TTL 0
            daría una IP interna en la segunda resolución), o None
            fuera del modo servidor / sin servidor que validar.
        """
        if not self.modo_servidor:
            return None
        tipo = bases_datos.tipo_bd(datos.get("tipo") or "")
        if tipo.get("archivo"):
            raise ValueError(
                "En el servicio web no se conecta a archivos de base "
                "de datos del servidor. Sube el archivo por Llegada "
                "como fuente; no se ha tocado nada."
            )
        servidor = str(datos.get("servidor") or "").strip()
        if not servidor:
            return None
        puerto = datos.get("puerto") or tipo.get("puerto")
        if isinstance(puerto, bool) or not isinstance(puerto, int) or not 1 <= puerto <= 65535:
            # El puerto lo rechaza en llano construir_url_bd antes de
            # conectar; aquí no hay nada que fijar todavía.
            return None
        from etlmaster.fuentes_web import ips_publicas_fijadas

        return ips_publicas_fijadas(servidor, puerto)[0]

    def probar_base_datos(self, datos: dict) -> dict:
        """Prueba una conexión y lista sus tablas, sin guardar nada.

        La contraseña solo se usa para conectar: no se guarda ni se
        devuelve.

        Args:
            datos: {tipo, servidor, puerto, base_datos, usuario,
                contrasena}.

        Returns:
            Dict {ok, mensaje, tablas}.

        Raises:
            ValueError: con el motivo llano si no se puede conectar.
        """
        direccion_fijada = self._validar_bd_en_servidor(datos)
        tablas = bases_datos.probar_conexion(
            datos.get("tipo") or "",
            datos.get("servidor"),
            datos.get("puerto"),
            datos.get("base_datos"),
            datos.get("usuario"),
            datos.get("contrasena"),
            direccion_fijada=direccion_fijada,
        )
        tipo = bases_datos.tipo_bd(datos.get("tipo") or "")
        return {
            "ok": True,
            "mensaje": f"Conexión correcta con {tipo['nombre']}: "
            f"{len(tablas)} {_plural(len(tablas), 'tabla', 'tablas')}.",
            "tablas": tablas,
        }

    def cargar_base_datos(self, proyecto_id: str, datos: dict) -> dict:
        """Carga una tabla de base de datos en bruto como fuente nueva.

        Args:
            proyecto_id: id del proyecto.
            datos: {tipo, servidor, puerto, base_datos, usuario,
                contrasena, tabla}. La contraseña no se guarda.

        Returns:
            Detalle de la fuente creada.

        Raises:
            ValueError: si falta la tabla, la conexión falla o esa misma
                conexión y tabla ya están en el proyecto.
        """
        direccion_fijada = self._validar_bd_en_servidor(datos)
        tabla = (datos.get("tabla") or "").strip()
        if not tabla:
            raise ValueError("Elige primero una tabla de la lista para cargarla.")
        tipo = bases_datos.tipo_bd(datos.get("tipo") or "")
        servidor = (datos.get("servidor") or "").strip()
        puerto = datos.get("puerto") or tipo["puerto"]
        base = (datos.get("base_datos") or "").strip()
        identidad = f"bd|{tipo['id']}|{servidor}|{puerto or ''}|{base}|{tabla}"
        columnas_nombres, filas = bases_datos.leer_tabla_bd(
            tipo["id"],
            servidor or None,
            datos.get("puerto"),
            base or None,
            datos.get("usuario"),
            datos.get("contrasena"),
            tabla,
            direccion_fijada=direccion_fijada,
        )
        detalle = {
            "tipo": tipo["id"],
            "tipo_nombre": tipo["nombre"],
            "servidor": servidor,
            "puerto": puerto,
            "base_datos": base,
            "usuario": datos.get("usuario") or "",
            "tabla": tabla,
        }
        return self._registrar_fuente(
            proyecto_id,
            tabla,
            "base_datos",
            "base_datos",
            identidad,
            detalle,
            columnas_nombres,
            filas,
            f"Esa tabla ya está en este proyecto: «{tabla}» de {tipo['nombre']}. "
            "No hace falta traerla otra vez: usa la que ya está. No se ha traído nada.",
        )

    # -- Fuentes: API web y dirección web de un archivo -------------------

    def _clave_api(self, pide_clave: bool, direccion: str = "") -> str | None:
        """Devuelve la clave de API del entorno si el servicio la pide.

        La clave es global del servidor, así que solo viaja a destinos
        autorizados por administración
        (``ETLMASTER_FUENTE_API_DESTINOS``). En modo servidor esa lista
        es obligatoria: sin ella, ninguna cuenta puede hacer que la
        clave viaje a la dirección que escriba. En local de una sola
        persona, sin lista, manda quien escribió la dirección en su
        propio equipo (diseño declarado); con lista, se respeta igual.

        Args:
            pide_clave: si el usuario marcó que el servicio pide clave.
            direccion: destino al que viajaría la clave.

        Returns:
            La clave de ``ETLMASTER_FUENTE_API_CLAVE`` o None.

        Raises:
            ValueError: si pide clave y no está puesta en el .env, o
                el destino no está autorizado para recibirla.
        """
        if not pide_clave:
            return None
        from etlmaster.config import obtener_config

        config = obtener_config()
        clave = config.fuente_api_clave
        if not clave:
            raise ValueError(
                "Este servicio pide clave y aún no está puesta en la "
                "configuración de ETLMaster en este equipo. Pide a quien "
                "instaló la aplicación que la ponga (variable "
                "ETLMASTER_FUENTE_API_CLAVE en el archivo .env) y vuelve a "
                "intentarlo. La clave nunca se guarda en la base de datos."
            )
        destinos = getattr(config, "fuente_api_destinos", "") or ""
        if self.modo_servidor and not destinos.strip():
            raise ValueError(
                "En el servicio web la clave de API solo se envía a "
                "destinos autorizados por quien administra el servidor "
                "(variable ETLMASTER_FUENTE_API_DESTINOS en el .env) y "
                "todavía no hay ninguno. No se ha enviado la clave a "
                "ningún sitio."
            )
        if destinos.strip() and not fuentes_web.destino_autorizado(direccion, destinos):
            raise ValueError(
                "Ese destino no está autorizado para recibir la clave de "
                "API de ETLMaster, así que no se ha enviado. Si es un "
                "servicio legítimo, pide a quien administra el servidor "
                "que lo añada a ETLMASTER_FUENTE_API_DESTINOS."
            )
        return clave

    def vista_previa_api(self, direccion: str, pide_clave: bool = False) -> dict:
        """Vista previa de lo que devuelve una API web, sin guardar nada.

        Args:
            direccion: dirección del servicio.
            pide_clave: si el servicio pide contraseña o clave.

        Returns:
            Dict {columnas, filas, total, nota_clave}.

        Raises:
            ValueError: con el motivo llano si no se puede leer.
        """
        direccion = fuentes_web.validar_direccion(direccion)
        columnas_nombres, filas = fuentes_web.leer_api(
            direccion,
            self._clave_api(pide_clave, direccion),
            bloquear_internas=self.modo_servidor,
        )
        columnas = detectar_tipos(columnas_nombres, filas)
        return {
            "columnas": _columnas_a_dicts(columnas),
            "filas": filas[:15],
            "total": len(filas),
            "nota_clave": (
                "La clave se lee de la configuración de ETLMaster en este "
                "equipo; nunca se guarda en la base de datos."
                if pide_clave
                else ""
            ),
        }

    def cargar_api(self, proyecto_id: str, direccion: str, pide_clave: bool = False) -> dict:
        """Carga una API web en bruto como fuente nueva.

        Args:
            proyecto_id: id del proyecto.
            direccion: dirección del servicio.
            pide_clave: si el servicio pide contraseña o clave.

        Returns:
            Detalle de la fuente creada.

        Raises:
            ValueError: si la dirección ya está en el proyecto o no se
                puede leer.
        """
        direccion = fuentes_web.validar_direccion(direccion)
        columnas_nombres, filas = fuentes_web.leer_api(
            direccion,
            self._clave_api(pide_clave, direccion),
            bloquear_internas=self.modo_servidor,
        )
        nombre = _nombre_desde_direccion(direccion, "API web")
        return self._registrar_fuente(
            proyecto_id,
            nombre,
            "api",
            "api",
            f"api|{direccion.rstrip('/')}",
            {"direccion": direccion, "pide_clave": bool(pide_clave)},
            columnas_nombres,
            filas,
            "Esa dirección ya está en este proyecto. No hace falta traerla otra vez: "
            "usa la fuente que ya está. No se ha traído nada.",
        )

    def cargar_url(self, proyecto_id: str, direccion: str) -> dict:
        """Carga el archivo de una dirección web en bruto como fuente nueva.

        Args:
            proyecto_id: id del proyecto.
            direccion: enlace directo a un archivo de texto publicado
                (CSV, TSV, texto, JSON, JSONL, XML, YAML, HTML o .gz).

        Returns:
            Detalle de la fuente creada.

        Raises:
            ValueError: si la dirección ya está en el proyecto o el archivo
                no se puede leer.
        """
        direccion = fuentes_web.validar_direccion(direccion)
        columnas_nombres, filas, formato = fuentes_web.leer_archivo_url(
            direccion, bloquear_internas=self.modo_servidor
        )
        nombre = _nombre_desde_direccion(direccion, "Archivo web")
        return self._registrar_fuente(
            proyecto_id,
            nombre,
            "url",
            "url",
            f"url|{direccion.rstrip('/')}",
            {"direccion": direccion, "formato": formato},
            columnas_nombres,
            filas,
            "Esa dirección web ya está en este proyecto. No hace falta traerla otra vez: "
            "usa la fuente que ya está. No se ha traído nada.",
        )

    # -- Fuentes: Google Sheets -------------------------------------------

    def _google(self) -> Any:
        """Cliente OAuth de Google según la configuración del entorno.

        Returns:
            Instancia de GoogleOAuth (configurada o no).
        """
        if getattr(self, "_google_cliente", None) is None:
            from pathlib import Path as _Ruta

            from etlmaster.config import obtener_config
            from etlmaster.google_oauth import GoogleOAuth

            config = obtener_config()
            # En modo servidor cada cuenta guarda su token en su
            # carpeta; la ruta global del .env no se comparte.
            if self.datos_dir is not None:
                ruta = self.datos_dir / "google_token.json"
            elif config.google_token_path:
                ruta = _Ruta(config.google_token_path).expanduser()
            else:
                ruta = _Ruta.home() / ".etlmaster" / "google_token.json"
            redireccion = config.google_redirect_uri.strip()
            if self.modo_servidor and not redireccion:
                redireccion = ""
            self._google_cliente = GoogleOAuth(
                config.google_client_id,
                config.google_client_secret,
                ruta,
                redirect_uri=redireccion or None,
                exigir_redireccion=self.modo_servidor,
            )
        return self._google_cliente

    def google_estado(self) -> dict:
        """Estado de la conexión con Google para la tarjeta de Sheets.

        Returns:
            Dict {configurado, conectado, correo}.
        """
        google = self._google()
        estado = google.estado()
        return {
            "configurado": bool(google.configurado),
            "conectado": bool(estado.get("conectado")),
            "correo": estado.get("correo") or "",
        }

    def google_url_login(self) -> str:
        """Dirección de Google para conectar la cuenta.

        Returns:
            URL de autorización OAuth.

        Raises:
            ValueError: si faltan las credenciales en el .env.
        """
        google = self._google()
        if not google.configurado:
            raise ValueError(
                "Google Sheets todavía no está preparado en este equipo: "
                "falta conectar ETLMaster con Google una primera vez. "
                "Quien instaló la aplicación puede prepararlo siguiendo "
                "la guía de instalación (credenciales de Google en el "
                "archivo .env)."
            )
        return google.url_login()

    def google_callback(self, code: str, state: str) -> dict:
        """Completa la conexión con Google tras autorizar en su página.

        Args:
            code: código de autorización de Google.
            state: estado anti-CSRF devuelto por Google.

        Returns:
            Dict {conectado, correo}.

        Raises:
            ValueError: con el detalle llano si Google rechaza.
        """
        correo = self._google().intercambiar_codigo(code, state)
        return {"conectado": True, "correo": correo}

    def google_desconectar(self) -> dict:
        """Desconecta la cuenta de Google y borra el token guardado.

        Returns:
            Dict {conectado: False}.
        """
        self._google().desconectar()
        return {"conectado": False}

    def google_hojas(self) -> dict:
        """Hojas de cálculo de la cuenta conectada («Mis hojas»).

        Returns:
            Dict {"hojas": [{id, titulo}]}.

        Raises:
            ValueError: si no hay cuenta conectada.
        """
        return {"hojas": self._google().listar_hojas()}

    def google_pestanas(self, hoja_id: str) -> dict:
        """Pestañas de una hoja, con su título real.

        Args:
            hoja_id: id de la hoja o su dirección.

        Returns:
            Dict {titulo, pestanas}.

        Raises:
            ValueError: si no hay cuenta conectada o la hoja no existe.
        """
        from etlmaster.google_oauth import extraer_id_hoja

        return self._google().pestanas(extraer_id_hoja(hoja_id))

    def cargar_sheets(
        self,
        proyecto_id: str,
        hoja_id: str = "",
        direccion: str = "",
        pestana: str = "",
    ) -> dict:
        """Carga una pestaña de Google Sheets en bruto como fuente nueva.

        El nombre guardado es el título real de la hoja.

        Args:
            proyecto_id: id del proyecto.
            hoja_id: id de la hoja elegida en «Mis hojas».
            direccion: dirección pegada de la hoja, si no se eligió.
            pestana: pestaña a cargar.

        Returns:
            Detalle de la fuente creada.

        Raises:
            ValueError: si falta hoja o pestaña, o esa hoja y pestaña ya
                están en el proyecto.
        """
        from etlmaster.google_oauth import extraer_id_hoja

        if not pestana.strip():
            raise ValueError("Elige primero una pestaña de la hoja para cargarla.")
        id_hoja = extraer_id_hoja(hoja_id or direccion)
        google = self._google()
        info = google.pestanas(id_hoja)
        titulo = info.get("titulo") or "Hoja de Google"
        columnas_nombres, filas = google.leer_hoja(id_hoja, pestana)
        return self._registrar_fuente(
            proyecto_id,
            titulo,
            "sheets",
            "sheets",
            f"sheets|{id_hoja}|{pestana}",
            {"hoja_id": id_hoja, "titulo": titulo, "pestana": pestana},
            columnas_nombres,
            filas,
            f"Esa hoja y pestaña ya están en este proyecto: «{titulo}» · {pestana}. "
            "No hace falta traerla otra vez: usa la que ya está. No se ha traído nada.",
        )

    @_con_cerrojo
    def recargar_fuente(
        self,
        proyecto_id: str,
        fuente_id: str,
        nombre_archivo: str,
        contenido: bytes,
        opciones: dict | None = None,
    ) -> dict:
        """Vuelve a cargar una fuente añadiendo una carga a su historial.

        La carga anterior se conserva; la fuente actualiza huella, tipo de
        archivo y columnas detectadas si el archivo nuevo trae otros.

        Args:
            proyecto_id: id del proyecto.
            fuente_id: id de la fuente a recargar.
            nombre_archivo: nombre del archivo nuevo.
            contenido: bytes del archivo tal cual.
            opciones: elección ya hecha si el archivo trae varias tablas
                posibles; ver formatos.leer_archivo_con_avisos.

        Returns:
            Detalle de la fuente con su historial completo.

        Raises:
            ValueError: si la fuente no existe, el contenido coincide con
                otra fuente o el archivo está corrupto. Si es idéntico a la
                última carga (también renombrado) se carga igual y queda
                constancia en el historial, con aviso de que no ha cambiado.
        """
        self._comprobar_no_ejecutando(proyecto_id)
        fuente = self._fuente_o_error(proyecto_id, fuente_id)
        if fuente.origen == "foto":
            raise ValueError(
                "Una copia fija de hoy no se puede volver a cargar ni cambiar: "
                "es el cierre tal como quedó. Guarda otra foto desde la "
                "salida si quieres una nueva; no se ha cambiado nada."
            )
        nombre = Path(nombre_archivo or fuente.nombre).name.strip() or fuente.nombre
        huella = hashlib.sha256(contenido).hexdigest()
        identico = huella == fuente.huella_sha256
        for otra in self.repo.listar_fuentes(proyecto_id):
            if otra.id != fuente.id and otra.huella_sha256 == huella:
                raise ValueError(
                    "Ese archivo tiene el mismo contenido que la fuente "
                    f"«{otra.nombre}» de este proyecto, aunque se llame "
                    f"«{nombre}»: renombrarlo no lo convierte en otra fuente. "
                    f"Usa «Volver a cargar» en la tarjeta de «{otra.nombre}» "
                    "si quieres actualizarla. No se ha cambiado nada."
                )
        columnas_nombres, filas, avisos_archivo = leer_archivo_con_avisos(
            nombre, contenido, opciones
        )
        columnas = tuple(detectar_tipos(columnas_nombres, filas))
        aviso = aviso_tipos(columnas_nombres, filas)
        ahora = self._ahora()
        excepciones = self._excepciones_mes_nuevo(
            fuente, columnas_nombres, filas, int(aviso["total"])
        )
        actualizada = Fuente(
            id=fuente.id,
            proyecto_id=proyecto_id,
            nombre=fuente.nombre,
            tipo_archivo=_tipo_archivo(nombre),
            huella_sha256=huella,
            columnas=columnas,
            creado_en=fuente.creado_en,
            origen=fuente.origen,
            identidad=fuente.identidad,
            detalle={
                **dict(fuente.detalle),
                # F4 G1 punto 8: la procedencia declara la recarga
                # idéntica solo mientras sea la última carga.
                **({"recarga_identica_en": ahora.isoformat()} if identico else {}),
            },
        )
        carga = Carga(
            id=_nuevo_id(),
            fuente_id=fuente.id,
            fecha=ahora,
            num_filas=len(filas),
            aviso_total=int(aviso["total"]),
        )
        # Atómica: primero la carga y después la fuente; si algo
        # falla, ni la fuente queda actualizada sin su carga ni la
        # carga queda en el historial sin la fuente que la describe.
        self.repo.guardar_carga(carga, filas)
        try:
            self.repo.guardar_fuente(actualizada)
        except Exception:
            with contextlib.suppress(Exception):
                self.repo.borrar_carga(carga.id)
            raise
        self._purgar_cargas_antiguas(fuente.id)
        self._actividad_segura(
            proyecto_id,
            f"Fuente «{fuente.nombre}» vuelta a cargar con {len(filas)} "
            f"{_plural(len(filas), 'fila', 'filas')}; el historial se conserva.",
            ahora,
        )
        detalle = self._detalle_fuente(actualizada)
        if identico:
            detalle["aviso_recarga"] = (
                "El archivo es idéntico a la última carga de "
                f"«{fuente.nombre}» (aunque se llame «{nombre}»): se ha "
                "vuelto a cargar y queda registrada en el historial, pero "
                "los datos no han cambiado."
            )
        if avisos_archivo:
            detalle["avisos_archivo"] = avisos_archivo
        if excepciones is not None:
            detalle["excepciones_mes_nuevo"] = excepciones
        aviso_esquema = self._aviso_esquema_recarga(
            [columna.nombre for columna in fuente.columnas], columnas_nombres)
        if aviso_esquema:
            detalle["aviso_esquema"] = aviso_esquema
        return detalle

    @classmethod
    def _aviso_esquema_recarga(
        cls, antes: list, columnas_nombres: list
    ) -> str | None:
        """Aviso llano si las columnas cambiaron al recargar, o None.

        Misma vara en Llegada («Volver a cargar») y en «Actualizar
        ahora» (F4 G4 p9): forma del nombre, solo orden, o columnas
        nuevas/ausentes, sin tragar el cambio en silencio.
        """
        misma_forma = cls._columnas_mismo_nombre_otra_forma(
            antes, columnas_nombres)
        solo_forma = bool(misma_forma) and len(misma_forma) == len(
            [c for c in columnas_nombres if c not in antes]
        ) == len([c for c in antes if c not in columnas_nombres])
        if antes != columnas_nombres and solo_forma:
            parejas = ", ".join(
                f"«{par['antes']}» ahora viene como «{par['ahora']}»"
                for par in misma_forma
            )
            return (
                "Solo ha cambiado la forma de los nombres de columna ("
                + parejas
                + "): son las mismas columnas, pero los pasos buscan el "
                "nombre exacto; renómbralas en Trabajo al nombre de "
                "antes o reexporta con las cabeceras de siempre."
            )
        if antes != columnas_nombres and set(antes) == set(columnas_nombres):
            # Solo cambia el orden (típico al reexportar el Excel del
            # mes): las columnas son las mismas y el lienzo trabaja por
            # nombre, así que no hay nada que revisar.
            return (
                "Solo ha cambiado el orden de las columnas (ahora: "
                f"{', '.join(columnas_nombres)}): son las mismas de la "
                "carga anterior y no rompe nada, porque los pasos "
                "trabajan por nombre de columna."
            )
        if antes != columnas_nombres:
            return (
                "Ojo: las columnas han cambiado respecto a la carga "
                f"anterior (antes: {', '.join(antes) or 'ninguna'}; ahora: "
                f"{', '.join(columnas_nombres) or 'ninguna'}). Revisa el "
                "lienzo y los informes que usaban las columnas de antes."
            )
        return None

    @staticmethod
    def _forma_nombre_columna(nombre: str) -> str:
        """Nombre de columna reducido a su forma: sin espacios de los
        extremos ni repetidos, en minúsculas y sin acentos. Sirve
        para reconocer «IMPORTE», « Importe » e «importe» como el
        mismo nombre con otra forma, sin renombrar nada."""
        limpio = " ".join(str(nombre).split()).casefold()
        descompuesto = unicodedata.normalize("NFD", limpio)
        return "".join(c for c in descompuesto if not unicodedata.combining(c))

    @classmethod
    def _columnas_mismo_nombre_otra_forma(cls, antes: list, ahora: list) -> list[dict]:
        """Pares antes/ahora que solo difieren en la forma del nombre."""
        nuevas = [c for c in ahora if c not in antes]
        ausentes = [c for c in antes if c not in ahora]
        pares = []
        usadas = set()
        for ausente in ausentes:
            for nueva in nuevas:
                if nueva in usadas:
                    continue
                if cls._forma_nombre_columna(ausente) == cls._forma_nombre_columna(nueva):
                    pares.append({"antes": ausente, "ahora": nueva})
                    usadas.add(nueva)
                    break
        return pares

    def _excepciones_mes_nuevo(
        self, fuente: Fuente, columnas_nombres: list, filas: list, aviso_total: int
    ) -> dict | None:
        """Lo que trae de nuevo el archivo del mes siguiente, en llano.

        Compara con la carga anterior (que se conserva en el historial,
        intacta): columnas nuevas y ausentes, valores nuevos y valores
        que dejan de venir en columnas de texto con pocos valores
        (sede, estado, canal…; en columnas con muchos valores distintos
        sería ruido), filas antes/ahora y valores que no encajan con
        el tipo de su columna. Que un grupo deje de venir (la sede que
        cierra, el profesional que se va) se avisa igual que uno nuevo:
        en silencio, el resumen del mes parecería una caída sin causa.
        Nada se corrige ni se descarta aquí: la llegada es en bruto y
        cada excepción dice qué hacer en Trabajo. Si no hay carga
        anterior o no hay ninguna excepción, ``None``.

        Returns:
            Dict con columnas_nuevas, columnas_ausentes,
            valores_nuevos, valores_ausentes, filas_antes, filas_ahora,
            valores_no_encajan, que_hacer y resumen, o ``None``.
        """
        ultima = self.repo.ultima_carga(fuente.id)
        if ultima is None:
            return None
        filas_antes = self.repo.filas_de_carga(ultima.id)
        antes = [columna.nombre for columna in fuente.columnas]
        columnas_nuevas = [c for c in columnas_nombres if c not in antes]
        columnas_ausentes = [c for c in antes if c not in columnas_nombres]
        columnas_reordenadas = antes != columnas_nombres and set(antes) == set(columnas_nombres)
        # Mismo nombre con otra forma («IMPORTE», « Importe »): no es
        # una columna nueva ni una que deja de venir, pero los pasos
        # buscan el nombre exacto, así que se avisa aparte y en llano.
        misma_forma = self._columnas_mismo_nombre_otra_forma(antes, columnas_nombres)
        if misma_forma:
            columnas_nuevas = [
                c for c in columnas_nuevas if c not in {p["ahora"] for p in misma_forma}
            ]
            columnas_ausentes = [
                c for c in columnas_ausentes if c not in {p["antes"] for p in misma_forma}
            ]
        tipos_antes = {c.nombre: c.tipo for c in fuente.columnas}
        valores_nuevos = []
        valores_ausentes = []
        for columna in columnas_nombres:
            if columna not in antes or tipos_antes.get(columna) != "texto":
                continue
            previos = {
                str(fila.get(columna)).strip()
                for fila in filas_antes
                if fila.get(columna) is not None and str(fila.get(columna)).strip()
            }
            if not previos or len(previos) > 30:
                continue
            actuales = {
                str(fila.get(columna)).strip()
                for fila in filas
                if fila.get(columna) is not None and str(fila.get(columna)).strip()
            }
            nuevos = sorted(actuales - previos)
            if nuevos:
                valores_nuevos.append(
                    {"columna": columna, "valores": nuevos[:5], "total": len(nuevos)}
                )
            ausentes = sorted(previos - actuales)
            if ausentes:
                valores_ausentes.append(
                    {"columna": columna, "valores": ausentes[:5], "total": len(ausentes)}
                )
        if not (
            columnas_nuevas
            or columnas_ausentes
            or misma_forma
            or columnas_reordenadas
            or valores_nuevos
            or valores_ausentes
            or aviso_total
        ):
            return None
        que_hacer = []
        if columnas_reordenadas:
            que_hacer.append(
                "Solo ha cambiado el orden de las columnas (ahora: "
                + ", ".join(columnas_nombres)
                + "): son las mismas y no rompe nada, porque los pasos "
                "trabajan por nombre de columna."
            )
        if misma_forma:
            parejas = ", ".join(
                f"«{par['antes']}» ahora viene como «{par['ahora']}»" for par in misma_forma
            )
            que_hacer.append(
                "Columnas con el mismo nombre y otra forma ("
                + parejas
                + "): son las mismas columnas, cargadas tal cual, pero "
                "los pasos buscan el nombre exacto, así que renómbralas "
                "en Trabajo al nombre de antes o reexporta el archivo "
                "con las cabeceras de siempre."
            )
        if columnas_nuevas:
            que_hacer.append(
                "Columnas nuevas ("
                + ", ".join(columnas_nuevas)
                + "): ya están cargadas tal cual; úsalas en Trabajo si te sirven "
                "o déjalas, no rompen lo guardado."
            )
        if columnas_ausentes:
            que_hacer.append(
                "Columnas que ya no vienen ("
                + ", ".join(columnas_ausentes)
                + "): revisa en Trabajo los pasos e informes que las usaban; "
                "lo guardado de meses anteriores no se toca."
            )
        for grupo in valores_nuevos:
            que_hacer.append(
                f"Valores nuevos en «{grupo['columna']}»: "
                + ", ".join(grupo["valores"])
                + ("…" if grupo["total"] > len(grupo["valores"]) else "")
                + ". Entran como un grupo más; si es el mismo con otro nombre, "
                "unifícalo en Trabajo con «Buscar y reemplazar»."
            )
        for grupo in valores_ausentes:
            que_hacer.append(
                f"Valores que dejan de venir en «{grupo['columna']}»: "
                + ", ".join(grupo["valores"])
                + ("…" if grupo["total"] > len(grupo["valores"]) else "")
                + ". Este mes no traen filas; si es un cierre o una baja, "
                "no hay nada que corregir, y lo guardado de meses "
                "anteriores no se toca."
            )
        if aviso_total:
            que_hacer.append(
                f"{aviso_total} valor(es) no encajan con el tipo de su columna: "
                "quedan cargados tal cual, con todas sus filas, y se corrigen "
                "en Trabajo. Si una salida con tipos los rechaza, verás el aviso "
                "pequeño con Deshacer u Omitir, y tras Omitir no queda rastro."
            )
        resumen = (
            f"Mes nuevo frente a la carga anterior: {len(filas_antes)} → "
            f"{len(filas)} filas. " + " ".join(que_hacer)
        )
        return {
            "columnas_nuevas": columnas_nuevas,
            "columnas_ausentes": columnas_ausentes,
            "columnas_reordenadas": columnas_reordenadas,
            "columnas_mismo_nombre_otra_forma": misma_forma,
            "valores_nuevos": valores_nuevos,
            "valores_ausentes": valores_ausentes,
            "filas_antes": len(filas_antes),
            "filas_ahora": len(filas),
            "valores_no_encajan": aviso_total,
            "que_hacer": que_hacer,
            "resumen": resumen,
        }

    @_con_cerrojo
    def borrar_fuente(self, proyecto_id: str, fuente_id: str) -> None:
        """Borra una fuente, su historial y su nodo del lienzo.

        Args:
            proyecto_id: id del proyecto.
            fuente_id: id de la fuente.

        Raises:
            ValueError: si la fuente no existe en ese proyecto.
        """
        self._comprobar_no_ejecutando(proyecto_id)
        fuente = self._fuente_o_error(proyecto_id, fuente_id)
        nodos, conexiones = self.repo.cargar_flujo(proyecto_id)
        ids_borrados = {nodo.id for nodo in nodos if nodo.fuente_id == fuente_id}
        if ids_borrados:
            nodos_restantes = [nodo for nodo in nodos if nodo.id not in ids_borrados]
            conexiones_restantes = [
                conexion
                for conexion in conexiones
                if conexion.origen_id not in ids_borrados
                and conexion.destino_id not in ids_borrados
            ]
            self.repo.guardar_flujo(proyecto_id, nodos_restantes, conexiones_restantes)
        self.repo.borrar_fuente(fuente_id)
        self.repo.registrar_actividad(
            proyecto_id, f"Fuente «{fuente.nombre}» eliminada.", self._ahora()
        )

    def filas_fuente(
        self,
        proyecto_id: str,
        fuente_id: str,
        limite: int = 100,
        desde: int = 0,
        buscar: str = "",
        solo_errores: bool = False,
        ordenar: str = "",
        direccion: str = "asc",
        columna_total: str = "",
    ) -> dict:
        """Panel de datos de una fuente: todas sus filas en bruto.

        Nada se limpia: el conjunto son todas las filas de la última carga
        en orden original, y una fila es de error si algún valor no encaja
        con el tipo detectado de su columna. Buscar, solo_errores, ordenar
        y los totales se resuelven en servidor sobre el conjunto completo
        (ver ``panel_datos.consultar_panel``); las filas preparadas de la
        carga inmutable van cacheadas, así que repetir la consulta con
        100.000 filas va en centésimas.

        Args:
            proyecto_id: id del proyecto.
            fuente_id: id de la fuente.
            limite: máximo de filas de la página.
            desde: primera fila de la página, desde 0.
            buscar: texto a buscar en cualquier columna, sin acentos.
            solo_errores: si solo se enseñan las filas que no encajan.
            ordenar: columna por la que ordenar; vacío, orden original.
            direccion: ``asc`` o ``desc``.
            columna_total: columna de los totales; vacío, sin totales.

        Returns:
            Dict del panel con nombre, origen, estado_datos, columnas con
            con_aviso, filas y filas_panel de la página, totales de filas
            y de errores (tras buscar y generales), desde real, mostrando,
            pagina, paginas, totales, avisos_totales y avisos.

        Raises:
            ValueError: si la fuente no existe o algún parámetro no vale,
                en lenguaje llano.
        """
        fuente = self._fuente_o_error(proyecto_id, fuente_id)
        self._validar_paginacion(limite, desde)
        ultima = self.repo.ultima_carga(fuente_id)
        if ultima is None:
            datos = preparar_fuente(tuple(fuente.columnas), [])
            origen = "Fuente en bruto · todavía sin cargas"
        else:
            tabla = self._tabla_y_aviso_carga(fuente, ultima)[0]
            datos = self._panel_fuente(fuente, ultima, tabla)
            origenes = {
                "archivo": "archivo",
                "base_datos": "base de datos",
                "api": "API web",
                "url": "dirección web",
                "sheets": "Google Sheets",
            }
            origen = (
                f"Fuente en bruto ({origenes.get(fuente.origen, fuente.origen)}) · última carga"
            )
        panel = consultar_panel(
            datos,
            limite=limite,
            desde=desde,
            buscar=buscar,
            solo_errores=solo_errores,
            ordenar=ordenar,
            direccion=direccion,
            columna_total=columna_total,
        )
        return {
            "nombre": fuente.nombre,
            "origen": origen,
            "estado_datos": _estado_datos(etiqueta="✓ Datos en bruto de la última carga"),
            **panel,
            "avisos": [],
        }

    # -- Flujo ------------------------------------------------------------

    @staticmethod
    def _nodo_desde_dato(proyecto_id: str, dato: Any) -> Nodo:
        """Convierte un nodo del transporte (dict) o del dominio a Nodo.

        Args:
            proyecto_id: id del proyecto dueño del flujo.
            dato: Nodo o dict {id, tipo, accion, fuente_id, nombre,
                parametros, x, y}.

        Returns:
            Nodo del dominio con el proyecto correcto.

        Raises:
            ValueError: si el dato no tiene la forma esperada.
        """
        if isinstance(dato, Nodo):
            if dato.proyecto_id == proyecto_id:
                return dato
            dato = {
                "id": dato.id,
                "tipo": dato.tipo,
                "accion": dato.accion,
                "fuente_id": dato.fuente_id,
                "nombre": dato.nombre,
                "parametros": dict(dato.parametros),
                "x": dato.x,
                "y": dato.y,
                "padre_id": dato.padre_id,
                "nombre_propio": dato.nombre_propio,
            }
        if not isinstance(dato, dict):
            raise ValueError("Cada nodo del lienzo debe venir como un objeto con su tipo.")
        parametros = dato.get("parametros") or {}
        if not isinstance(parametros, dict):
            raise ValueError("Los parámetros de un nodo deben venir como un objeto.")
        return Nodo(
            id=str(dato.get("id") or _nuevo_id()),
            proyecto_id=proyecto_id,
            tipo=dato.get("tipo"),
            accion=dato.get("accion"),
            fuente_id=dato.get("fuente_id"),
            nombre=dato.get("nombre") or "",
            parametros=dict(parametros),
            x=_coordenada(dato.get("x")),
            y=_coordenada(dato.get("y")),
            padre_id=dato.get("padre_id"),
            nombre_propio=(
                bool(dato["nombre_propio"]) if isinstance(dato.get("nombre_propio"), bool) else None
            ),
        )

    @staticmethod
    def _conexion_desde_dato(proyecto_id: str, dato: Any) -> Conexion:
        """Convierte una conexión del transporte (dict) o del dominio.

        Args:
            proyecto_id: id del proyecto dueño del flujo.
            dato: Conexion o dict {id, origen_id, destino_id, salida, puerto}.

        Returns:
            Conexion del dominio con el proyecto correcto.

        Raises:
            ValueError: si el dato no tiene la forma esperada.
        """
        if isinstance(dato, Conexion):
            if dato.proyecto_id == proyecto_id:
                return dato
            dato = {
                "id": dato.id,
                "origen_id": dato.origen_id,
                "destino_id": dato.destino_id,
                "salida": dato.salida,
                "puerto": dato.puerto,
            }
        if not isinstance(dato, dict):
            raise ValueError("Cada conexión del lienzo debe venir como un objeto.")
        puerto = dato.get("puerto") or 0
        if isinstance(puerto, bool) or not isinstance(puerto, int):
            raise ValueError("El puerto de una conexión debe ser un número entero.")
        return Conexion(
            id=str(dato.get("id") or _nuevo_id()),
            proyecto_id=proyecto_id,
            origen_id=dato.get("origen_id"),
            destino_id=dato.get("destino_id"),
            salida=dato.get("salida") or "correcta",
            puerto=puerto,
        )

    @staticmethod
    def _migrar_nodos(nodos: list) -> tuple[list, list[str]]:
        """Convierte pasos antiguos a su equivalente del menú actual.

        Equivalencia o visibilidad, nunca cambio silencioso: las fusiones
        se convierten con aviso y los pasos retirados quedan marcados
        pero ejecutables. No escribe nada; guardar el lienzo persiste la
        conversión.

        Args:
            nodos: nodos del lienzo tal cual están guardados o llegan.

        Returns:
            Par (nodos convertidos, avisos en lenguaje llano).
        """
        from etlmaster import nodos as catalogo

        migrar = getattr(catalogo, "migrar_accion", None)
        if migrar is None:
            return nodos, []
        convertidos: list = []
        avisos: list[str] = []
        for nodo in nodos:
            if nodo.tipo != "accion" or not nodo.accion:
                convertidos.append(nodo)
                continue
            accion, parametros, aviso = migrar(nodo.accion, dict(nodo.parametros))
            if aviso:
                avisos.append(f"«{nodo.nombre}»: {aviso}")
            if accion != nodo.accion or parametros != dict(nodo.parametros):
                nodo = Nodo(
                    id=nodo.id,
                    proyecto_id=nodo.proyecto_id,
                    tipo=nodo.tipo,
                    accion=accion,
                    fuente_id=nodo.fuente_id,
                    nombre=nodo.nombre,
                    parametros=parametros,
                    x=nodo.x,
                    y=nodo.y,
                    padre_id=nodo.padre_id,
                    nombre_propio=nodo.nombre_propio,
                )
            convertidos.append(nodo)
        return convertidos, avisos

    @staticmethod
    def _es_retirada(accion: str | None) -> bool:
        """Dice si una acción es un paso retirado del menú.

        Args:
            accion: id de la acción o ``None``.

        Returns:
            ``True`` si sigue ejecutable pero ya no está en el menú.
        """
        if not accion or not existe_accion(accion):
            return False
        return bool(accion_por_id(accion).get("retirada"))

    def obtener_flujo(self, proyecto_id: str) -> dict:
        """Devuelve el lienzo guardado del proyecto.

        Args:
            proyecto_id: id del proyecto.

        Returns:
            Dict {nodos, conexiones} listo para el transporte.

        Raises:
            ValueError: si el proyecto no existe.
        """
        self._proyecto_o_error(proyecto_id)
        nodos, conexiones = self.repo.cargar_flujo(proyecto_id)
        nodos, avisos_migracion = self._migrar_nodos(nodos)
        for nodo in nodos:
            if nodo.accion == "mi_codigo_python":
                codigo_imp = (nodo.parametros or {}).get("codigo")
                if isinstance(codigo_imp, str) and codigo_imp.strip():
                    nodo.parametros = _marcar_cuarentena(dict(nodo.parametros), codigo_imp)
        fuentes = {f.id: f for f in self.repo.listar_fuentes(proyecto_id)}
        return {
            "ejecucion": self.estado_ejecucion(proyecto_id),
            "sugerencia_repetir": self._sugerencia_repetir(nodos, list(fuentes.values())),
            "avisos_migracion": avisos_migracion,
            "nodos": [
                {
                    "id": nodo.id,
                    "tipo": nodo.tipo,
                    "accion": nodo.accion,
                    "fuente_id": nodo.fuente_id,
                    "nombre": nodo.nombre,
                    "nombre_propio": nodo.nombre_propio,
                    "nombre_visible": (
                        self._nombre_visible_nodo(nodo, nodos, conexiones, fuentes)
                        if nodo.tipo == "salida"
                        else nodo.nombre
                    ),
                    "parametros": dict(nodo.parametros),
                    "x": nodo.x,
                    "y": nodo.y,
                    "padre_id": nodo.padre_id,
                    "retirada": self._es_retirada(nodo.accion),
                }
                for nodo in nodos
            ],
            "conexiones": [
                {
                    "id": conexion.id,
                    "origen_id": conexion.origen_id,
                    "destino_id": conexion.destino_id,
                    "salida": conexion.salida,
                    "puerto": conexion.puerto,
                }
                for conexion in conexiones
            ],
        }

    def _sugerencia_repetir(self, nodos: list, fuentes: list) -> dict | None:
        """Propuesta descubrible de «Repetir pasos por cada…» por sede/grupo.

        Si una fuente trae columna sede, grupo, centro, delegación o
        sucursal y todavía no hay caja que repita por ella, se propone
        en el lienzo (sin crear nada): los pasos de dentro se harían
        igual por cada valor y la salida juntada llevaría la columna
        como procedencia de cada fila. Con carga, se cuentan los
        valores distintos reales; sin carga, no se inventa ninguno.

        Returns:
            Dict {columna, fuente, valores, ejemplos} o ``None``.
        """
        candidatas = {"sede", "grupo", "centro", "delegacion", "sucursal"}
        ya_repite = {
            str(nodo.parametros.get("columna") or "").strip().lower()
            for nodo in nodos
            if nodo.tipo == "repetir"
        }
        for fuente in fuentes:
            for columna in fuente.columnas:
                clave = (
                    columna.nombre.strip()
                    .lower()
                    .replace("ó", "o")
                    .replace("á", "a")
                    .replace("é", "e")
                    .replace("í", "i")
                    .replace("ú", "u")
                )
                if clave not in candidatas or clave in ya_repite:
                    continue
                valores = None
                ejemplos: list[str] = []
                ultima = self.repo.ultima_carga(fuente.id)
                if ultima is not None:
                    vistos: dict[str, str] = {}
                    for fila in self.repo.filas_de_carga(ultima.id):
                        valor = fila.get(columna.nombre)
                        if valor is None or str(valor).strip() == "":
                            continue
                        vistos.setdefault(str(valor).strip().lower(), str(valor).strip())
                    valores = len(vistos)
                    ejemplos = list(vistos.values())[:4]
                    if valores < 2:
                        continue
                return {
                    "columna": columna.nombre,
                    "fuente": fuente.nombre,
                    "valores": valores,
                    "ejemplos": ejemplos,
                }
        return None

    @_con_cerrojo
    def guardar_flujo(self, proyecto_id: str, nodos: list, conexiones: list) -> dict:
        """Valida y guarda el lienzo sin ejecutar la transformación.

        Guardar no ejecuta: el esquema de cada salida se deduce de la
        muestra de preparación (o se conserva el anterior si el paso aún
        no puede trabajar) y la vigencia se deriva de la huella. Mover o
        renombrar no marca cambios sin ejecutar.

        Args:
            proyecto_id: id del proyecto.
            nodos: nodos del lienzo, como dicts del transporte u objetos.
            conexiones: conexiones del lienzo, como dicts u objetos.

        Returns:
            Dict {"ok": True} con el flujo guardado.

        Raises:
            ValueError: si el proyecto no existe o el flujo no es válido.
        """
        self._proyecto_o_error(proyecto_id)
        nodos_dominio = [self._nodo_desde_dato(proyecto_id, dato) for dato in nodos]
        # Aislamiento por proyecto: un nodo no puede apuntar a la
        # fuente de otro proyecto (quedaría roto y, en un servicio
        # multi-cliente, sería la puerta a datos ajenos).
        fuentes_propias = {fuente.id for fuente in self.repo.listar_fuentes(proyecto_id)}
        for nodo in nodos_dominio:
            if nodo.fuente_id and nodo.fuente_id not in fuentes_propias:
                raise ValueError(
                    "Ese nodo apunta a una fuente que no es de este "
                    "proyecto. Vuelve a cargar el lienzo y repite el "
                    "cambio; no se ha guardado nada."
                )
        nodos_dominio, _avisos = self._migrar_nodos(nodos_dominio)
        conexiones_dominio = [self._conexion_desde_dato(proyecto_id, dato) for dato in conexiones]
        validar_flujo(nodos_dominio, conexiones_dominio)
        # Si solo han cambiado posiciones o nombres (arrastrar un nodo
        # guarda el lienzo), el resultado es el mismo: no se re-ejecuta el
        # flujo entero y cada salida conserva su esquema guardado.
        nodos_antes, conexiones_antes = self.repo.cargar_flujo(proyecto_id)
        # Compatibilidad: un cliente que no manda la marca de nombre
        # propio no la pierde ni la inventa. Si el nombre cambió respecto
        # a lo guardado, la persona renombró (propio, aunque escriba otro
        # «Salida N»); si no cambió, se conserva la marca anterior.
        sin_marca = {
            str(dato.get("id"))
            for dato in nodos
            if isinstance(dato, dict) and not isinstance(dato.get("nombre_propio"), bool)
        }
        antes_por_id = {nodo.id: nodo for nodo in nodos_antes}
        for nodo in nodos_dominio:
            anterior_nodo = antes_por_id.get(nodo.id)
            if nodo.id in sin_marca and anterior_nodo is not None:
                nodo.nombre_propio = (
                    True if nodo.nombre != anterior_nodo.nombre else anterior_nodo.nombre_propio
                )
        sin_cambios = _firma_flujo(nodos_antes, conexiones_antes) == _firma_flujo(
            nodos_dominio, conexiones_dominio
        )
        if not sin_cambios:
            self._comprobar_no_ejecutando(proyecto_id)
        try:
            self.repo.guardar_flujo(proyecto_id, nodos_dominio, conexiones_dominio)
        except Exception as error:
            if type(error).__name__ == "IntegrityError":
                raise ValueError(
                    "Algún nodo o conexión choca con otro ya guardado. "
                    "Vuelve a cargar el lienzo y repite el cambio."
                ) from None
            raise
        salidas_anteriores = {
            salida.nodo_id: salida for salida in self.repo.listar_salidas(proyecto_id)
        }
        if sin_cambios and salidas_anteriores:
            resultados = {}
        else:
            try:
                # Solo muestra para deducir el esquema: guardar el lienzo
                # nunca produce el resultado oficial ni lo marca al día.
                resultados = ejecutar_flujo(
                    nodos_dominio,
                    conexiones_dominio,
                    self._tablas_fuente(proyecto_id, limite_muestra=FILAS_MUESTRA_PREPARAR),
                )
            except Exception:  # una salida que no se puede ejecutar conserva su esquema
                resultados = {}
        salidas = []
        for nodo in nodos_dominio:
            if nodo.tipo != "salida":
                continue
            anterior = salidas_anteriores.get(nodo.id)
            resultado = resultados.get(nodo.id)
            if resultado is not None and resultado.estado in ("completado", "parcial"):
                esquema = tuple(resultado.tabla.columnas)
            elif anterior is not None:
                esquema = tuple(anterior.esquema)
            else:
                esquema = ()
            salidas.append(
                Salida(
                    id=anterior.id if anterior else _nuevo_id(),
                    proyecto_id=proyecto_id,
                    nodo_id=nodo.id,
                    nombre=nodo.nombre,
                    nombre_propio=nodo.nombre_propio,
                    esquema=esquema,
                )
            )
        self.repo.guardar_salidas(proyecto_id, salidas)
        return {"ok": True, **self.obtener_flujo(proyecto_id)}

    @staticmethod
    def _origen_nodo(nodo: Nodo, nodos: list, conexiones: list) -> tuple[str, str]:
        """Nombre y origen llanos de un nodo para la cabecera del panel.

        Args:
            nodo: nodo cuyo panel se enseña.
            nodos: nodos del lienzo.
            conexiones: conexiones del lienzo.

        Returns:
            Par (nombre, origen): en una acción, después de qué entradas
            viene y qué acción es; en una fuente, sus datos en bruto; en
            una salida, el resultado y de qué nodo viene.
        """
        por_id = {n.id: n for n in nodos}
        predecesores = [
            por_id[conexion.origen_id].nombre
            for conexion in sorted(conexiones, key=lambda c: c.puerto)
            if conexion.destino_id == nodo.id
            and conexion.origen_id in por_id
            and not conexion.salida.startswith("entrada_")
            and conexion.salida != "salida_caja"
        ]
        if len(predecesores) > 1:
            lista = ", ".join(f"«{nombre}»" for nombre in predecesores[:-1])
            lista += f" y «{predecesores[-1]}»"
        elif predecesores:
            lista = f"«{predecesores[0]}»"
        else:
            lista = ""
        if nodo.tipo == "fuente":
            return nodo.nombre, f"Datos en bruto de la fuente «{nodo.nombre}»"
        if nodo.tipo == "salida":
            origen = "Resultado de la salida"
            if lista:
                origen += f" · viene de {lista}"
            return nodo.nombre, origen
        if nodo.tipo == "repetir":
            columna = str(nodo.parametros.get("columna") or "").strip()
            origen = "Pasos repetidos por cada valor"
            if columna:
                origen += f" de «{columna}»"
            if lista:
                origen += f" · viene de {lista}"
            return nodo.nombre, origen
        accion = (
            accion_por_id(nodo.accion)["nombre"]
            if nodo.accion and existe_accion(nodo.accion)
            else (nodo.accion or "Acción")
        )
        nombre = nodo.nombre or accion
        if lista:
            return nombre, f"Después de {lista} · {accion}"
        return nombre, accion

    def vista_previa(
        self,
        proyecto_id: str,
        nodo_id: str,
        limite: int = 15,
        desde: int = 0,
        buscar: str = "",
        solo_errores: bool = False,
        ordenar: str = "",
        direccion: str = "asc",
        columna_total: str = "",
        modo: str = "resultado",
        tamano_muestra: int = FILAS_MUESTRA_PREPARAR,
    ) -> dict:
        """Panel de datos de un nodo: resultado guardado o muestra.

        Con resultado guardado se enseña ese, entero, etiquetado al día
        o con cambios sin ejecutar; ``modo="muestra"`` enseña la muestra
        de preparación de la configuración actual, etiquetada con su
        tamaño. Sin ejecutar nunca, se enseña la muestra. La muestra
        nunca se guarda ni marca nada como ejecutado, sea cual sea su
        tamaño.

        El conjunto son las filas buenas y las de error propias del nodo
        juntas (buenas 1..N y errores a continuación). Las apartadas en
        nodos anteriores no se ven aquí: se cuentan solo en el aviso, y
        ``total_filas_error`` es únicamente de los errores propios visibles
        tras buscar, como ya era antes del panel.

        Args:
            proyecto_id: id del proyecto.
            nodo_id: id del nodo a previsualizar.
            limite: máximo de filas de la página.
            desde: primera fila de la página, desde 0.
            buscar: texto a buscar en cualquier columna, sin acentos.
            solo_errores: si solo se enseñan las filas de error.
            ordenar: columna por la que ordenar; vacío, orden de número.
            direccion: ``asc`` o ``desc``.
            columna_total: columna de los totales; vacío, sin totales.
            modo: ``resultado`` (guardado, por defecto) o ``muestra``.
            tamano_muestra: primeras filas de cada fuente en la muestra
                (100, 500, 1.000, 5.000 o 10.000; defecto 1.000). Se
                valida siempre, también en modo resultado.

        Returns:
            Dict del panel con nombre, origen, estado_datos y la consulta
            resuelta, más los campos de siempre: filas_error (como mucho
            50, tras buscar), avisos, descartadas, sugerencias y
            correcciones. Si es muestra, ``muestra`` trae {tamano,
            etiqueta} y estado_datos su tamaño; si no, ``muestra`` es
            ``None``.

        Raises:
            ValueError: si el proyecto o el nodo no existen, el nodo no se
                puede ejecutar con sus parámetros, el tamaño de muestra
                no es válido o algún parámetro del panel no vale, en
                lenguaje llano.
        """
        self._proyecto_o_error(proyecto_id)
        tamano = validar_tamano_muestra_preparar(tamano_muestra)
        self._validar_paginacion(limite, desde)
        nodos, conexiones = self.repo.cargar_flujo(proyecto_id)
        nodo = next((n for n in nodos if n.id == nodo_id), None)
        if nodo is None:
            raise ValueError("Ese nodo no existe en el lienzo de este proyecto.")
        # Un paso de dentro de una caja no guarda resultado propio: el
        # panel enseña el resultado juntado de su caja, dicho en llano.
        id_efectivo = nodo.padre_id or nodo_id
        guardado, vigencia = self._guardado_y_vigencia(proyecto_id, id_efectivo)
        es_muestra = modo == "muestra" or guardado is None
        avisos_extra: list[str] = []
        if nodo.padre_id is not None:
            caja = next((n for n in nodos if n.id == nodo.padre_id), None)
            avisos_extra.append(
                f"«{nodo.nombre}» vive dentro de «{caja.nombre if caja else 'la caja'}»: "
                "se enseña el resultado juntado de la caja, valor a valor."
            )
        if es_muestra:
            resultado = self._ejecutar_muestra(
                proyecto_id, hasta_nodo_id=id_efectivo, tamano_muestra=tamano
            )[id_efectivo]
            etiqueta = etiqueta_muestra_preparar(tamano)
            estado = {**_estado_datos("muestra", etiqueta=etiqueta), "tamano_muestra": tamano}
            avisos_extra.append(
                f"Muestra para preparar: primeras {numero_es(tamano)} "
                "filas de cada fuente. El resultado completo existe solo "
                "tras «▶ Ejecutar transformación»."
            )
            if vigencia["codigo"] == "cambios_sin_ejecutar":
                avisos_extra.append(
                    "Hay cambios sin ejecutar: esta muestra ya los incluye, "
                    "pero el resultado guardado sigue siendo el anterior."
                )
        else:
            resultado = self._resultado_nodo_desde_guardado(guardado)
            estado = {
                **{
                    clave: vigencia[clave]
                    for clave in (
                        "codigo",
                        "etiqueta",
                        "ejecutado_en",
                        "cambios_sin_ejecutar",
                        "motivo",
                    )
                },
                "tamano_muestra": None,
            }
            if not guardado.completo:
                avisos_extra.append(
                    "Este paso es muy grande: se guardaron los conteos "
                    f"exactos y una muestra de {FILAS_MUESTRA_ALMACEN} "
                    "filas. La salida sí está entera."
                )
        datos = preparar_resultado(
            tuple(resultado.tabla.columnas),
            list(resultado.tabla.filas),
            [(error.fila, error.columnas_malas, error.motivo) for error in resultado.filas_error],
        )
        panel = consultar_panel(
            datos,
            limite=limite,
            desde=desde,
            buscar=buscar,
            solo_errores=solo_errores,
            ordenar=ordenar,
            direccion=direccion,
            columna_total=columna_total,
        )
        nombre, origen = self._origen_nodo(nodo, nodos, conexiones)
        aviso_previos = _aviso_errores_previos(resultado.errores_previos)
        return {
            "nombre": nombre,
            "origen": origen,
            "estado_datos": estado,
            "muestra": (
                {"tamano": tamano, "etiqueta": etiqueta_muestra_preparar(tamano)}
                if es_muestra
                else None
            ),
            **panel,
            "avisos": avisos_extra
            + list(resultado.avisos)
            + ([aviso_previos] if aviso_previos else []),
            "descartadas": resultado.descartadas,
            "sugerencias": (
                []
                if not es_muestra and vigencia["codigo"] != "actual"
                else sugerir_siguiente(
                    resultado.tabla,
                    resultado.filas_error,
                    accion=nodo.accion,
                    tipo_nodo=nodo.tipo,
                    es_hoja=not any(
                        c.origen_id == id_efectivo
                        and not c.salida.startswith("entrada_")
                        and c.salida != "salida_caja"
                        for c in conexiones
                    ),
                )
            ),
            "correcciones": (
                []
                if not es_muestra and vigencia["codigo"] != "actual"
                else correcciones_error(resultado.tabla, resultado.filas_error)
            ),
        }

    def previa_impacto(
        self,
        proyecto_id: str,
        accion: str,
        parametros: dict,
        entradas: list,
        tamano_muestra: int = FILAS_MUESTRA_PREPARAR,
    ) -> dict:
        """Previa del impacto de un paso antes de guardarlo.

        Se calcula sobre la muestra de preparación (primeras filas de
        cada fuente, del tamaño elegido) y se etiqueta como muestra:
        nunca guarda el nodo, nunca ejecuta la transformación ni marca
        nada como ejecutado.

        Args:
            proyecto_id: id del proyecto.
            accion: id de la acción que se está configurando.
            parametros: parámetros tal cual están en el diálogo.
            entradas: ids de los nodos origen, en orden de puerto.
            tamano_muestra: primeras filas de cada fuente (100, 500,
                1.000, 5.000 o 10.000; defecto 1.000).

        Returns:
            Dict con filas antes/después, errores, descartadas, avisos,
            columnas resultantes, si es muestra, su tamaño y hasta 5
            filas de ejemplo antes/después.

        Raises:
            ValueError: si el proyecto o la acción no existen, el tamaño
                de muestra no es válido o los parámetros no encajan, en
                lenguaje llano.
        """
        from etlmaster.nodos import ejecutar_accion, tabla_errores_con_motivo

        self._proyecto_o_error(proyecto_id)
        tamano = validar_tamano_muestra_preparar(tamano_muestra)
        if not existe_accion(accion):
            raise ValueError(f"La acción «{accion}» no existe en el menú.")
        if not isinstance(parametros, dict):
            raise ValueError("Los parámetros del paso deben venir como un objeto.")
        nodos, conexiones = self.repo.cargar_flujo(proyecto_id)
        nodos, _avisos = self._migrar_nodos(nodos)
        resultados = ejecutar_flujo(
            nodos,
            conexiones,
            self._tablas_fuente(proyecto_id, limite_muestra=tamano),
        )
        por_id = {nodo.id: nodo for nodo in nodos}
        tablas: list = []
        for entrada_id in entradas or []:
            nodo = por_id.get(str(entrada_id))
            resultado = resultados.get(str(entrada_id))
            if (
                nodo is None
                or resultado is None
                or resultado.estado not in ("completado", "parcial")
            ):
                raise ValueError(
                    "Conecta este paso a una tabla que ya funcione para ver la previa."
                )
            # «Ver filas con errores» recibe la salida de error con
            # su motivo, no las filas buenas: la previa enseña eso.
            if accion == "ver_filas_con_errores":
                tablas.append(
                    tabla_errores_con_motivo(resultado.tabla.columnas, resultado.filas_error)
                )
            else:
                tablas.append(resultado.tabla)
        accion_info = accion_por_id(accion)
        if len(tablas) < int(accion_info["num_entradas"]):
            raise ValueError("Conecta este paso para ver la previa del impacto.")
        resultado = ejecutar_accion(accion, dict(parametros), tablas)
        filas_antes = sum(len(tabla.filas) for tabla in tablas)
        ejemplo = []
        if tablas:
            # La previa se lee en llano: una duración sale «7:30», no
            # sus minutos guardados (450), igual que en el panel.
            def _legible(fila: dict, columnas: Any) -> dict:
                tipos = {columna.nombre: columna.tipo for columna in columnas}
                return {
                    nombre: (
                        formatear_duracion(valor)
                        if tipos.get(nombre) == "duracion"
                        and isinstance(valor, int | float)
                        and not isinstance(valor, bool)
                        else valor
                    )
                    for nombre, valor in fila.items()
                }

            for antes, despues in zip(tablas[0].filas[:5], resultado.tabla.filas[:5], strict=False):
                ejemplo.append(
                    {
                        "antes": _legible(dict(antes), tablas[0].columnas),
                        "despues": _legible(dict(despues), resultado.tabla.columnas),
                    }
                )
        return {
            "filas_antes": filas_antes,
            "filas_despues": len(resultado.tabla.filas),
            "filas_error": len(resultado.filas_error),
            "descartadas": resultado.descartadas,
            "avisos": list(resultado.avisos),
            "columnas_despues": [columna.nombre for columna in resultado.tabla.columnas],
            "muestra": True,
            "tamano_muestra": tamano,
            "total_muestra": filas_antes,
            "ejemplo": ejemplo,
        }

    def deducir_ejemplos(
        self, proyecto_id: str, entrada_nodo_id: str, ejemplos: list, nueva_columna: str
    ) -> dict:
        """Deduce una columna desde ejemplos sin guardar ningún nodo.

        Args:
            proyecto_id: id del proyecto.
            entrada_nodo_id: nodo cuyas filas buenas alimentan los ejemplos.
            ejemplos: lista de {"fila": índice desde 0, "valor": texto}.
            nueva_columna: nombre pensado para la columna nueva.

        Returns:
            Dict {"deduccion": dict o None, "descripcion": texto o None,
            "motivo": texto si no se pudo deducir}.

        Raises:
            ValueError: si el proyecto o el nodo no existen, el nombre
                viene vacío o la columna ya existe.
        """
        self._proyecto_o_error(proyecto_id)
        nombre = (nueva_columna or "").strip()
        if not nombre:
            raise ValueError("Pon un nombre a la columna nueva antes de deducir.")
        nodos, _conexiones = self.repo.cargar_flujo(proyecto_id)
        if entrada_nodo_id not in {nodo.id for nodo in nodos}:
            raise ValueError("Ese nodo no existe en el lienzo de este proyecto.")
        resultado = self._ejecutar_muestra(proyecto_id, hasta_nodo_id=entrada_nodo_id)[
            entrada_nodo_id
        ]
        if resultado.tabla.columna(nombre) is not None:
            raise ValueError(f"Ya hay una columna llamada «{nombre}». Elige otro nombre.")
        deduccion = deducir_desde_ejemplos(
            resultado.tabla.nombres(), list(resultado.tabla.filas), list(ejemplos or [])
        )
        if deduccion is None:
            return {
                "deduccion": None,
                "descripcion": None,
                "motivo": "Con esos ejemplos no he podido deducir la transformación: "
                "prueba con otros ejemplos, por ejemplo escribiendo el valor "
                "completo de otra columna.",
            }
        return {
            "deduccion": deduccion,
            "descripcion": deduccion["descripcion"],
            "motivo": None,
        }

    # -- Salidas ----------------------------------------------------------

    @staticmethod
    def _nodos_apartadas(
        nodo_salida_id: str, nodos: list, conexiones: list, completados: dict
    ) -> list[tuple]:
        """Pasos del camino cuyas filas apartadas no llegaron a la salida.

        Una fila apartada vive en el resultado guardado del paso que la
        apartó. Se recogen los pasos que alimentan la salida por su
        salida correcta (si la salida recoge la de error, esas filas
        son la propia salida, no apartadas). Cada paso cuenta una sola
        vez aunque alimente dos ramas que luego se unen. Las apartadas
        que un «Cambiar el tipo» posterior ha recibido para rescatarlas
        no cuentan en su paso de origen: las que sigan sin encajar ya
        viven en la salida de error del propio «Cambiar el tipo», y
        contar las dos sería contar doble las rescatadas (QA 0.9.5).
        Igual con «Apilar»: lleva las apartadas de cada entrada a su
        propia salida de error, así que las entradas no cuentan en su
        origen; si un «Cambiar el tipo» tras la junta las rescata, no
        falta ninguna y no hay aviso (QA 0.10.1: el aviso decía «1 fila
        no ha pasado» con la rescatada ya en la salida).

        Args:
            nodo_salida_id: nodo salida del que se parte.
            nodos: nodos del lienzo.
            conexiones: conexiones del lienzo.
            completados: último resultado completado por nodo.

        Returns:
            Lista de (nodo, resultado guardado) con apartadas, en orden
            de cercanía a la salida.
        """
        nodo_por_id = {nodo.id: nodo for nodo in nodos}
        entradas: dict[str, list] = {}
        for conexion in conexiones:
            entradas.setdefault(conexion.destino_id, []).append(conexion)
        recogidos: list[tuple] = []
        ids_recogidos: set[str] = set()
        visitados = {nodo_salida_id}
        pendientes = [nodo_salida_id]
        while pendientes:
            actual = pendientes.pop(0)
            destino = nodo_por_id.get(actual)
            for conexion in entradas.get(actual, []):
                origen_id = conexion.origen_id
                # «Cambiar el tipo» sobre la rama buena recibe las
                # apartadas de su predecesor: ya no cuentan en origen.
                # «Apilar» las lleva a su propia salida de error: tampoco
                # cuentan en la entrada, cuentan en la junta (o se
                # rescatan después y no falta ninguna).
                rescata = (
                    destino is not None
                    and destino.accion in ("cambiar_tipo", "apilar")
                    and conexion.salida == "correcta"
                )
                if conexion.salida == "correcta" and not rescata and origen_id not in ids_recogidos:
                    guardado = completados.get(origen_id)
                    nodo = nodo_por_id.get(origen_id)
                    if guardado is not None and nodo is not None and guardado.total_filas_error:
                        recogidos.append((nodo, guardado))
                        ids_recogidos.add(origen_id)
                if origen_id not in visitados:
                    visitados.add(origen_id)
                    pendientes.append(origen_id)
        return recogidos

    @classmethod
    def _conteo_apartadas(
        cls, nodo_salida_id: str, nodos: list, conexiones: list, completados: dict
    ) -> tuple[int, int]:
        """Apartadas exactas del camino y cuántas se pueden descargar.

        Los pasos intermedios muy grandes guardan solo una muestra de
        sus filas (conteos exactos, filas recortadas con aviso): la
        descarga aparte lleva las guardadas y se dice cuántas son.

        Args:
            nodo_salida_id: nodo salida del que se parte.
            nodos: nodos del lienzo.
            conexiones: conexiones del lienzo.
            completados: último resultado completado por nodo.

        Returns:
            Par (apartadas exactas, apartadas guardadas descargables).
        """
        total = 0
        descargables = 0
        for _nodo, guardado in cls._nodos_apartadas(nodo_salida_id, nodos, conexiones, completados):
            total += guardado.total_filas_error
            descargables += (
                guardado.total_filas_error
                if guardado.completo
                else min(guardado.total_filas_error, FILAS_MUESTRA_ALMACEN)
            )
        return total, descargables

    def _filas_apartadas_guardadas(
        self,
        proyecto_id: str,
        nodo_salida_id: str,
        nodos: list,
        conexiones: list,
        completados: dict,
    ) -> list[dict]:
        """Filas que no encajan guardadas en el camino, con su motivo.

        Args:
            proyecto_id: id del proyecto.
            nodo_salida_id: nodo salida del que se parte.
            nodos: nodos del lienzo.
            conexiones: conexiones del lienzo.
            completados: último resultado completado por nodo.

        Returns:
            Lista de dicts {fila, columnas_malas, motivo, paso, tipos}
            en orden de cercanía a la salida. En pasos muy grandes puede
            ser solo la muestra guardada; el conteo exacto va aparte.
        """
        filas: list[dict] = []
        for nodo, paso in self._nodos_apartadas(nodo_salida_id, nodos, conexiones, completados):
            con_filas = self.repo.resultado_por_huella(proyecto_id, nodo.id, paso.huella) or paso
            tipos = {columna.nombre: columna.tipo for columna in paso.columnas}
            for error in con_filas.filas_error:
                filas.append(
                    {
                        "fila": dict(error.get("fila") or {}),
                        "columnas_malas": tuple(error.get("columnas_malas") or ()),
                        "motivo": str(error.get("motivo") or ""),
                        "paso": nodo.nombre,
                        "accion": nodo.accion,
                        "tipos": tipos,
                    }
                )
        return filas

    @staticmethod
    def _informe_no_encajan(apartadas: list[dict], exactas: int, origen: str) -> dict | None:
        """Informe llano de valores que no encajan, por columna.

        Args:
            apartadas: filas guardadas con columnas_malas y tipos.
            exactas: filas exactas que no encajan (puede superar a las
                guardadas si un paso muy grande guarda muestra).
            origen: ``muestra`` al conectar o ``ejecucion`` tras ejecutar.

        Returns:
            Dict {filas, filas_guardadas, origen, columnas} o ``None``
            si no hay ninguna. Cada columna trae su tipo, cuántas
            filas guardadas la traen mal y hasta tres ejemplos.
        """
        if not exactas:
            return None
        por_columna: dict[str, dict] = {}
        for apartada in apartadas:
            malas = list(apartada["columnas_malas"])
            if not malas:
                continue
            # Cada fila cuenta una vez, en su primera columna mala: el
            # detalle suma el titular. Si además trae otra columna mala
            # (solapada), se dice en llano sin contar doble (QA 0.9.6:
            # «presupuesto: 2 filas» sumaba 11 sobre un titular de 9).
            columna = malas[0]
            # Tipado y motivo propio del paso son cosas distintas: un
            # NIE que incumple la regla NIF no es «un valor que no es
            # texto» (QA 0.10.6) y un conflicto del histórico tampoco
            # (QA 0.10.10: «no son texto: Leon»). Solo es tipado el
            # motivo de partición por tipo (o sin motivo); el resto se
            # explica con su motivo real, en llano y por separado.
            motivo = str(apartada.get("motivo") or "")
            if apartada.get("accion") == "comprobar_calidad":
                clase = "calidad"
            elif not motivo or motivo.startswith("Hay valores que no encajan"):
                clase = "tipado"
            else:
                clase = "motivo"
            entrada = por_columna.setdefault(
                (columna, clase),
                {
                    "columna": columna,
                    "tipo": apartada.get("tipos", {}).get(columna, "texto"),
                    "clase": clase,
                    "motivo": motivo[:160] if clase != "tipado" else "",
                    "filas": 0,
                    "solapadas": 0,
                    "ejemplos": [],
                },
            )
            entrada["filas"] += 1
            if len(malas) > 1:
                entrada["solapadas"] += 1
            ejemplo = apartada["fila"].get(columna)
            texto = "" if ejemplo is None else str(ejemplo)[:60]
            if texto and texto not in entrada["ejemplos"] and len(entrada["ejemplos"]) < 3:
                entrada["ejemplos"].append(texto)
        return {
            "filas": exactas,
            "filas_guardadas": len(apartadas),
            "origen": origen,
            "columnas": list(por_columna.values()),
        }

    def _contexto_salida(self, proyecto_id: str) -> tuple[list, list, dict]:
        """Nodos, conexiones y completados vigentes para una salida.

        Args:
            proyecto_id: id del proyecto.

        Returns:
            Tupla (nodos, conexiones, completados vigentes).
        """
        nodos, conexiones = self.repo.cargar_flujo(proyecto_id)
        completados, _intentos = self._completados_vigentes(
            proyecto_id, nodos, conexiones, self.repo.listar_resultados_paso(proyecto_id)
        )
        return nodos, conexiones, completados

    def informe_no_encajan_salida(self, proyecto_id: str, salida_id: str) -> dict:
        """Informe de valores que no encajan camino de una salida.

        Al conectar aún no hay resultado oficial: se mira la muestra de
        preparación y se dice que es muestra. Si la salida ya se
        ejecutó y está al día, mandan los números reales guardados.

        Args:
            proyecto_id: id del proyecto.
            salida_id: id de la salida.

        Returns:
            Dict {salida_id, nombre, informe} con el informe o ``None``
            si todo encaja. Sin claves de decisión: las filas que no
            encajan no pasan a la salida, sin elección que registrar.

        Raises:
            ValueError: si la salida no existe.
        """
        salida = self._salida_o_error(proyecto_id, salida_id)
        nodos, conexiones, completados = self._contexto_salida(proyecto_id)
        guardado, vigencia = self._guardado_y_vigencia(proyecto_id, salida.nodo_id)
        if guardado is not None and vigencia["codigo"] in ("actual", "parcial"):
            exactas, _guardadas = self._conteo_apartadas(
                salida.nodo_id, nodos, conexiones, completados
            )
            apartadas = self._filas_apartadas_guardadas(
                proyecto_id, salida.nodo_id, nodos, conexiones, completados
            )
            informe = self._informe_no_encajan(apartadas, exactas, "ejecucion")
        else:
            informe = self._informe_no_encajan_muestra(proyecto_id, salida, nodos, conexiones)
        return {
            "salida_id": salida.id,
            "nombre": self._nombre_visible_salida(proyecto_id, salida, nodos, conexiones),
            "informe": informe,
        }

    def _informe_no_encajan_muestra(
        self, proyecto_id: str, salida: Salida, nodos: list, conexiones: list
    ) -> dict | None:
        """Informe sobre la muestra de preparación, etiquetado como tal.

        Args:
            proyecto_id: id del proyecto.
            salida: salida destino.
            nodos: nodos del lienzo.
            conexiones: conexiones del lienzo.

        Returns:
            Informe con origen ``muestra`` o ``None`` si en la muestra
            todo encaja o la muestra no se puede calcular.
        """
        try:
            resultados = self._ejecutar_muestra(proyecto_id, hasta_nodo_id=salida.nodo_id)
        except Exception:
            return None
        nodo_por_id = {nodo.id: nodo for nodo in nodos}
        entradas: dict[str, list] = {}
        for conexion in conexiones:
            entradas.setdefault(conexion.destino_id, []).append(conexion)
        apartadas: list[dict] = []
        visitados = {salida.nodo_id}
        pendientes = [salida.nodo_id]
        recogidos: set[str] = set()
        while pendientes:
            actual = pendientes.pop(0)
            destino = nodo_por_id.get(actual)
            for conexion in entradas.get(actual, []):
                origen_id = conexion.origen_id
                # Como en ejecución: las apartadas que un «Cambiar el
                # tipo» recibe para rescatar, o que «Apilar» lleva a su
                # salida de error, no cuentan en su origen.
                rescata = (
                    destino is not None
                    and destino.accion in ("cambiar_tipo", "apilar")
                    and conexion.salida == "correcta"
                )
                if conexion.salida == "correcta" and not rescata and origen_id not in recogidos:
                    resultado = resultados.get(origen_id)
                    nodo = nodo_por_id.get(origen_id)
                    if resultado is not None and nodo is not None and resultado.filas_error:
                        tipos = {
                            columna.nombre: columna.tipo for columna in resultado.tabla.columnas
                        }
                        for error in resultado.filas_error:
                            apartadas.append(
                                {
                                    "fila": error.fila,
                                    "columnas_malas": error.columnas_malas,
                                    "motivo": error.motivo,
                                    "paso": nodo.nombre,
                                    "accion": nodo.accion,
                                    "tipos": tipos,
                                }
                            )
                        recogidos.add(origen_id)
                if origen_id not in visitados:
                    visitados.add(origen_id)
                    pendientes.append(origen_id)
        return self._informe_no_encajan(apartadas, len(apartadas), "muestra")

    def listar_salidas(self, proyecto_id: str, resultados: dict | None = None) -> list[dict]:
        """Lista las salidas con su resultado guardado y su vigencia.

        Nunca ejecuta: sin ejecutar todavía, la salida enseña 0 filas y
        su estado; con cambios sin ejecutar enseña el resultado anterior
        etiquetado como antiguo.

        Args:
            proyecto_id: id del proyecto.
            resultados: compatibilidad interna; ya no se usa porque el
                resultado sale del almacén, no de re-ejecutar.

        Returns:
            Lista de dicts {id, nodo_id, nombre, nombre_guardado,
            nombre_propio, esquema, num_filas, avisos, estado_datos}:
            ``nombre`` es el visible (el propio si renombró; si no, el
            de su origen sin extensión). Sin mención a filas que no han
            pasado: tras el aviso de 10 s no queda rastro (0.9.4).

        Raises:
            ValueError: si el proyecto no existe.
        """
        self._proyecto_o_error(proyecto_id)
        salidas = self.repo.listar_salidas(proyecto_id)
        nodos, conexiones = self.repo.cargar_flujo(proyecto_id)
        resultados_guardados = self.repo.listar_resultados_paso(proyecto_id)
        vigencia = self._vigencia_nodos(proyecto_id, nodos, conexiones, resultados_guardados)
        completados, _intentos = self._completados_vigentes(
            proyecto_id, nodos, conexiones, resultados_guardados
        )
        visibles = self._nombres_visibles_salidas(proyecto_id, salidas, nodos, conexiones)
        listado = []
        for salida in salidas:
            guardado = completados.get(salida.nodo_id)
            # Sin cargar las filas (QA entera 0.11.101, 100k): el
            # listado solo usa metadatos (columnas, avisos, conteos);
            # cargar 100.000 filas JSON aquí y otra vez en el
            # arranque duplicaba la espera de la primera pantalla.
            estado = vigencia.get(salida.nodo_id, _estado_datos("sin_ejecutar"))
            esquema = tuple(salida.esquema)
            if not esquema and guardado is not None:
                esquema = tuple(guardado.columnas)
            # Sin rastro en la tarjeta (0.9.4): los avisos del paso que
            # apartó filas («han ido a la salida de error») no se
            # enseñan en Salida; el aviso de 10 s es la única mención.
            # El de recuperadas (0.9.5) vive en el paso de Trabajo.
            avisos = [
                aviso
                for aviso in (guardado.avisos if guardado else [])
                if "salida de error" not in aviso and "Ha recuperado" not in aviso
            ]
            if estado["codigo"] == "sin_ejecutar":
                avisos.append(
                    "Todavía sin ejecutar. Cuando quieras el resultado, "
                    "pulsa «▶ Ejecutar transformación» en «3 · Trabajo»."
                )
            elif estado["codigo"] in ("cambios_sin_ejecutar", "error"):
                avisos.append(
                    "Esto es el resultado anterior: "
                    + (estado.get("motivo") or "hay cambios sin ejecutar.")
                )
            diferencia = (
                _diferencia_esquema(tuple(salida.esquema), tuple(guardado.columnas))
                if guardado is not None
                else None
            )
            if diferencia:
                avisos.append(
                    diferencia + " Puedes descargar el resultado guardado tal cual; "
                    "ejecuta la transformación cuando quieras las "
                    "columnas nuevas."
                )
            listado.append(
                {
                    "id": salida.id,
                    "nodo_id": salida.nodo_id,
                    "nombre": visibles[salida.id],
                    "nombre_guardado": salida.nombre,
                    "nombre_propio": salida.nombre_propio,
                    "esquema": _columnas_a_dicts(esquema),
                    "esquema_guardado": _columnas_a_dicts(
                        tuple(guardado.columnas) if guardado is not None else ()
                    ),
                    "num_filas": guardado.filas_salida if guardado else 0,
                    "filas_buenas": guardado.filas_salida if guardado else 0,
                    "esquema_cambiado": bool(diferencia),
                    "aviso_esquema": diferencia,
                    "historico_fotos": self._historico_fotos(proyecto_id, salida.id),
                    "avisos": avisos,
                    "estado_datos": {
                        clave: estado[clave]
                        for clave in (
                            "codigo",
                            "etiqueta",
                            "ejecutado_en",
                            "cambios_sin_ejecutar",
                            "motivo",
                        )
                    },
                }
            )
        return listado

    def _historico_fotos(self, proyecto_id: str, salida_id: str) -> list[dict]:
        """Foto congelada por mes de una salida, con su comparación.

        Todas las fotos guardadas de la salida, de la más antigua a la
        más reciente, sin perder ninguna: fecha, filas y totales de las
        columnas numéricas, cada una con la diferencia frente a la foto
        anterior, su variación en % y el acumulado de los cierres
        guardados. Las cuentas salen de los totales guardados con cada
        foto al congelarla (con 100.000 filas, recargarlas para sumar
        costaba más de un segundo por foto en cada visita a Salida);
        las fotos antiguas sin totales guardados se suman desde sus
        filas congeladas, como antes. Si un total no se puede sumar,
        no se presenta. El % no se
        presenta sin foto anterior o si la anterior sumaba cero: no hay
        base honesta para calcularlo. Dos fotos con la misma fecha son
        una corrección de ese cierre, no dos meses: se marcan con
        ``misma_fecha_que_anterior`` para que la comparación no se lea
        como evolución mensual (certificación corregida en obra, factura
        de energía refacturada, prima regularizada).

        Returns:
            Lista de {nombre, fecha, filas, diferencia_filas,
            misma_fecha_que_anterior, totales} donde totales es
            [{columna, total, diferencia, diferencia_pct, acumulado}].
        """
        fotos = [
            fuente
            for fuente in self.repo.listar_fuentes(proyecto_id)
            if fuente.origen == "foto" and fuente.detalle.get("salida_id") == salida_id
        ]
        fotos.sort(key=lambda f: (str(f.detalle.get("fecha_foto") or ""), f.creado_en))
        historico = []
        totales_antes: dict[str, float] = {}
        acumulados: dict[str, float] = {}
        filas_antes = None
        fecha_antes = None
        for foto in fotos:
            columna_fecha = foto.detalle.get("columna_fecha")
            guardados = foto.detalle.get("totales_foto")
            if isinstance(guardados, dict):
                # Camino rápido: totales y filas guardados al congelar.
                totales_por_columna = guardados
                num_filas = int(foto.detalle.get("num_filas") or 0)
            else:
                carga = self.repo.ultima_carga(foto.id)
                filas = self.repo.filas_de_carga(carga.id) if carga else []
                totales_por_columna = {
                    columna.nombre: self._suma_columna(filas, columna.nombre, columna.tipo)
                    for columna in foto.columnas
                    if columna.nombre != columna_fecha
                    and columna.tipo in ("entero", "numero", "porcentaje", "duracion")
                }
                num_filas = len(filas)
            totales = []
            for columna in foto.columnas:
                if columna.nombre == columna_fecha:
                    continue
                if columna.tipo not in ("entero", "numero", "porcentaje", "duracion"):
                    continue
                total = totales_por_columna.get(columna.nombre)
                if total is None:
                    continue
                total = float(total)
                antes = totales_antes.get(columna.nombre)
                acumulados[columna.nombre] = round(acumulados.get(columna.nombre, 0) + total, 10)
                totales.append(
                    {
                        "columna": columna.nombre,
                        "total": total,
                        "diferencia": (round(total - antes, 10) if antes is not None else None),
                        "diferencia_pct": (
                            round((total - antes) / abs(antes) * 100, 2) if antes else None
                        ),
                        "acumulado": acumulados[columna.nombre],
                    }
                )
                totales_antes[columna.nombre] = total
            fecha_foto = foto.detalle.get("fecha_foto")
            historico.append(
                {
                    "nombre": foto.nombre,
                    "fecha": fecha_foto,
                    "misma_fecha_que_anterior": bool(fecha_foto and fecha_foto == fecha_antes),
                    "filas": num_filas,
                    "diferencia_filas": (
                        num_filas - filas_antes if filas_antes is not None else None
                    ),
                    "totales": totales,
                }
            )
            filas_antes = num_filas
            fecha_antes = fecha_foto
        return historico

    def _resultado_salida(self, proyecto_id: str, salida: Salida) -> ResultadoNodo:
        """Resultado guardado de una salida, sin re-ejecutar en silencio.

        Args:
            proyecto_id: id del proyecto.
            salida: salida cuyo resultado se pide.

        Returns:
            Resultado guardado entero (las salidas siempre van enteras).

        Raises:
            ValueError: si la salida nunca se ejecutó, en llano.
        """
        guardado, vigencia = self._guardado_y_vigencia(proyecto_id, salida.nodo_id)
        if guardado is None:
            raise ValueError(
                f"La salida «{self._nombre_visible_salida(proyecto_id, salida)}» "
                "todavía no tiene resultado: "
                "pulsa «▶ Ejecutar transformación» en «3 · Trabajo»."
            )
        return self._resultado_nodo_desde_guardado(guardado)

    def _tabla_salida(self, proyecto_id: str, salida: Salida) -> Tabla:
        """Tabla del resultado guardado de una salida.

        Args:
            proyecto_id: id del proyecto.
            salida: salida cuyo resultado se pide.

        Returns:
            Tabla guardada al ejecutar.

        Raises:
            ValueError: si la salida nunca se ejecutó.
        """
        return self._resultado_salida(proyecto_id, salida).tabla

    def resultado_salida(
        self,
        proyecto_id: str,
        salida_id: str,
        limite: int = 100,
        desde: int = 0,
        buscar: str = "",
        solo_errores: bool = False,
        ordenar: str = "",
        direccion: str = "asc",
        columna_total: str = "",
    ) -> dict:
        """Panel de datos de una salida: solo las filas que lleva.

        Sin mención a las que no pasaron (0.9.4): el conteo es el de
        la salida y esas filas se corrigen en «3 · Trabajo».

        Args:
            proyecto_id: id del proyecto.
            salida_id: id de la salida.
            limite: máximo de filas de la página.
            desde: primera fila de la página, desde 0.
            buscar: texto a buscar en cualquier columna, sin acentos.
            solo_errores: si solo se enseñan las filas de error.
            ordenar: columna por la que ordenar; vacío, orden de número.
            direccion: ``asc`` o ``desc``.
            columna_total: columna de los totales; vacío, sin totales.

        Returns:
            Dict del panel con nombre, origen, estado_datos, la consulta
            resuelta y avisos.

        Raises:
            ValueError: si la salida no existe o algún parámetro no vale,
                en lenguaje llano.
        """
        salida = self._salida_o_error(proyecto_id, salida_id)
        self._validar_paginacion(limite, desde)
        guardado, vigencia = self._guardado_y_vigencia(proyecto_id, salida.nodo_id)
        if guardado is None:
            # Nunca ejecutada: estado vacío útil, sin inventar filas ni
            # alimentar la salida con la muestra de preparación.
            datos = preparar_resultado(tuple(salida.esquema), [], [])
            panel = consultar_panel(
                datos,
                limite=limite,
                desde=desde,
                buscar=buscar,
                solo_errores=solo_errores,
                ordenar=ordenar,
                direccion=direccion,
                columna_total=columna_total,
            )
            nodos, conexiones = self.repo.cargar_flujo(proyecto_id)
            nodo_salida = next((n for n in nodos if n.id == salida.nodo_id), None)
            origen = (
                self._origen_nodo(nodo_salida, nodos, conexiones)[1]
                if nodo_salida is not None
                else "Resultado de la salida"
            )
            return {
                "nombre": self._nombre_visible_salida(proyecto_id, salida, nodos, conexiones),
                "origen": origen,
                "estado_datos": _estado_datos(
                    "sin_ejecutar",
                    motivo=(
                        vigencia.get("motivo")
                        or "Pulsa «▶ Ejecutar transformación» en «3 · Trabajo»."
                    ),
                ),
                **panel,
                "avisos": [
                    "Esta salida todavía no tiene resultado. Ve a "
                    "«3 · Trabajo» y pulsa «▶ Ejecutar transformación»."
                ],
            }
        resultado = self._resultado_nodo_desde_guardado(guardado)
        # El panel de la salida enseña solo las filas que lleva la
        # salida: si entraron 7 y pasaron 5, dice 5 y no menciona las
        # que no pasaron (0.9.4). Esas viven en «3 · Trabajo».
        datos = preparar_resultado(
            tuple(resultado.tabla.columnas),
            list(resultado.tabla.filas),
            [],
        )
        panel = consultar_panel(
            datos,
            limite=limite,
            desde=desde,
            buscar=buscar,
            solo_errores=solo_errores,
            ordenar=ordenar,
            direccion=direccion,
            columna_total=columna_total,
        )
        nodos, conexiones = self.repo.cargar_flujo(proyecto_id)
        nodo_salida = next((n for n in nodos if n.id == salida.nodo_id), None)
        if nodo_salida is not None:
            _nombre, origen = self._origen_nodo(nodo_salida, nodos, conexiones)
        else:
            origen = "Resultado de la salida"
        return {
            "nombre": self._nombre_visible_salida(proyecto_id, salida, nodos, conexiones),
            "origen": origen,
            "estado_datos": {
                clave: vigencia[clave]
                for clave in (
                    "codigo",
                    "etiqueta",
                    "ejecutado_en",
                    "cambios_sin_ejecutar",
                    "motivo",
                )
            },
            **panel,
            "avisos": [
                aviso
                for aviso in resultado.avisos
                if "salida de error" not in aviso and "Ha recuperado" not in aviso
            ],
        }

    def descargar_salida(
        self,
        proyecto_id: str,
        salida_id: str,
        formato: str,
        *,
        confirmar_antiguo: bool = False,
    ) -> tuple[bytes, str, str]:
        """Descarga el resultado guardado de una salida como archivo.

        Al día descarga sin más. Con cambios sin ejecutar solo descarga
        el resultado anterior si se confirma expresamente, y el nombre
        del archivo lleva su fecha para que no se confunda con lo nuevo.
        Nunca ejecutada no descarga nada. El nombre lleva siempre la
        fecha de la ejecución (Europe/Madrid): la descarga de cada mes
        no sobrescribe la del mes anterior en descargas.

        Args:
            proyecto_id: id del proyecto.
            salida_id: id de la salida.
            formato: csv, xlsx, ods, json, xml, tsv, jsonl, yaml, html,
                sqlite, avro, parquet, feather u orc.
            confirmar_antiguo: ``True`` solo si el usuario aceptó
                descargar el resultado anterior sabiendo su fecha.

        Returns:
            Tupla (bytes, nombre de archivo, tipo MIME).

        Raises:
            ValueError: si la salida no existe, el formato no se admite
                o falta ejecutar/confirmar, en llano.
        """
        salida = self._salida_o_error(proyecto_id, salida_id)
        nombre_visible = self._nombre_visible_salida(proyecto_id, salida)
        formato = (formato or "").lower()
        if formato not in _ESCRITORES:
            raise ValueError(f"Solo puedes descargar la salida como {_FORMATOS_SALIDA}.")
        guardado, vigencia = self._guardado_y_vigencia(proyecto_id, salida.nodo_id)
        if guardado is None:
            raise ValueError(
                f"La salida «{nombre_visible}» todavía no tiene resultado "
                "que descargar: pulsa «▶ Ejecutar transformación» en "
                "«3 · Trabajo»."
            )
        fecha_ejecucion = guardado.creado_en.astimezone(ZoneInfo("Europe/Madrid")).strftime(
            "%Y-%m-%d"
        )
        nombre = f"{nombre_visible} {fecha_ejecucion}"
        constancia_antiguo = ""
        diferencia = _diferencia_esquema(tuple(salida.esquema), tuple(guardado.columnas))
        if vigencia["codigo"] != "actual":
            fecha = guardado.creado_en.astimezone(ZoneInfo("Europe/Madrid"))
            if not confirmar_antiguo:
                raise ValueError(
                    f"La salida «{nombre_visible}» tiene cambios sin "
                    f"ejecutar: lo guardado es del {fecha.strftime('%d/%m/%Y a las %H:%M')}. "
                    + (f"{diferencia} " if diferencia else "")
                    + "Ejecuta la transformación para descargar lo nuevo, o "
                    "confirma que quieres el resultado anterior con su fecha."
                )
            nombre = f"{nombre_visible} (resultado del {fecha.strftime('%Y-%m-%d %H-%M')})"
            constancia_antiguo = (
                f" Era el resultado anterior, del {fecha.strftime('%d/%m/%Y a las %H:%M')}, "
                "descargado tras confirmarlo expresamente."
                + (f" {diferencia}" if diferencia else "")
            )
        # La descarga lleva el resultado guardado entero: si el guardado
        # de la salida viniera recortado, se recarga por huella.
        guardado_entero = (
            self.repo.resultado_por_huella(proyecto_id, salida.nodo_id, guardado.huella) or guardado
        )
        # La salida es siempre el resultado guardado limpio: solo filas
        # buenas, sin excepción.
        tabla = self._resultado_nodo_desde_guardado(guardado_entero).tabla
        contenido = _ESCRITORES[formato](tabla)
        num_filas = len(tabla.filas)
        self._actividad_segura(
            proyecto_id,
            f"Salida «{nombre_visible}» descargada en {formato.upper()} con "
            f"{num_filas} {_plural(num_filas, 'fila', 'filas')}." + constancia_antiguo,
            self._ahora(),
        )
        return (
            contenido,
            _nombre_descarga(nombre, formato),
            _MIMES[formato],
        )

    @_con_cerrojo
    def guardar_foto_salida(
        self,
        proyecto_id: str,
        salida_id: str,
        nombre: str = "",
        fecha_foto: str = "",
        *,
        confirmar_antiguo: bool = False,
    ) -> dict:
        """Guarda una foto congelada del resultado de una salida.

        La foto queda como fuente inmutable del proyecto, con su nodo en
        el lienzo, para apilarla con fotos de otros cierres, cruzarla o
        meterla en «Histórico de cambios». Cada fila lleva además la
        columna «fecha de la foto». Reejecutar el origen después no la
        toca y no se puede volver a cargar encima.

        Args:
            proyecto_id: id del proyecto.
            salida_id: id de la salida cuyo resultado se congela.
            nombre: nombre visible; vacío, «salida · foto fecha».
            fecha_foto: fecha del cierre en ISO (aaaa-mm-dd) o
                dd/mm/aaaa; vacía, hoy en Europe/Madrid.
            confirmar_antiguo: ``True`` solo si se acepta congelar el
                resultado anterior habiendo cambios sin ejecutar.

        Returns:
            Detalle de la fuente foto creada, con ``mensaje`` y, si ya
            había otra foto de esta salida, ``comparacion`` con filas,
            columnas y totales numéricos frente a la anterior.

        Raises:
            ValueError: si la salida no existe, no se ha ejecutado, hay
                cambios sin ejecutar sin confirmar, la fecha no vale o
                ya hay una foto igual o con ese nombre, en llano.
        """
        self._proyecto_o_error(proyecto_id)
        self._comprobar_no_ejecutando(proyecto_id)
        salida = self._salida_o_error(proyecto_id, salida_id)
        nombre_visible = self._nombre_visible_salida(proyecto_id, salida)
        guardado, vigencia = self._guardado_y_vigencia(proyecto_id, salida.nodo_id)
        if guardado is None:
            raise ValueError(
                f"La salida «{nombre_visible}» todavía no tiene resultado: "
                "pulsa «▶ Ejecutar transformación» en «3 · Trabajo» y "
                "después guarda la foto. No se ha guardado nada."
            )
        if vigencia["codigo"] != "actual" and not confirmar_antiguo:
            fecha = guardado.creado_en.astimezone(ZoneInfo("Europe/Madrid"))
            raise ValueError(
                f"La salida «{nombre_visible}» tiene cambios sin ejecutar: "
                f"lo guardado es del {fecha.strftime('%d/%m/%Y a las %H:%M')}. "
                "Ejecuta la transformación para congelar lo nuevo, o "
                "confirma que quieres la foto del resultado anterior."
            )
        ahora = self._ahora()
        fecha = self._fecha_foto(fecha_foto, ahora)
        nombre_limpio = " ".join((nombre or "").split()) or (
            f"{nombre_visible} · foto {fecha.strftime('%d/%m/%Y')}"
        )
        existentes = self.repo.listar_fuentes(proyecto_id)
        for fuente in existentes:
            if fuente.nombre.casefold() == nombre_limpio.casefold():
                raise ValueError(
                    f"Ya hay una fuente con ese nombre en este proyecto: "
                    f"«{fuente.nombre}». Ponle otro nombre a la foto; "
                    "no se ha guardado nada."
                )
        guardado_entero = (
            self.repo.resultado_por_huella(proyecto_id, salida.nodo_id, guardado.huella) or guardado
        )
        # Solo las filas que lleva la salida: las que no pasaron no se
        # mencionan ni entran en la foto (sin rastro, 0.9.4).
        tabla = self._resultado_nodo_desde_guardado(guardado_entero).tabla
        nombres = [columna.nombre for columna in tabla.columnas]
        columna_fecha = "fecha de la foto"
        sufijo = 2
        while columna_fecha in nombres:
            columna_fecha = f"fecha de la foto ({sufijo})"
            sufijo += 1
        columnas = (*tabla.columnas, Columna(nombre=columna_fecha, tipo="fecha"))
        filas = [{**fila, columna_fecha: fecha.isoformat()} for fila in tabla.filas]
        huella = hashlib.sha256(
            json.dumps(
                {
                    "columnas": [(c.nombre, c.tipo) for c in columnas],
                    "filas": filas,
                },
                ensure_ascii=False,
                sort_keys=True,
                default=str,
            ).encode("utf-8")
        ).hexdigest()
        for fuente in existentes:
            detalle = fuente.detalle
            if (
                fuente.origen == "foto"
                and detalle.get("salida_id") == salida.id
                and detalle.get("fecha_foto") == fecha.isoformat()
                and fuente.huella_sha256 == huella
            ):
                raise ValueError(
                    f"Ya hay una foto igual de «{nombre_visible}» con fecha "
                    f"{fecha.strftime('%d/%m/%Y')}: «{fuente.nombre}». "
                    "No hace falta guardarla otra vez."
                )
        anterior = self._foto_anterior(existentes, salida.id)
        fuente = Fuente(
            id=_nuevo_id(),
            proyecto_id=proyecto_id,
            nombre=nombre_limpio,
            tipo_archivo="foto",
            huella_sha256=huella,
            columnas=columnas,
            creado_en=ahora,
            origen="foto",
            identidad=f"foto|{salida.id}|{fecha.isoformat()}|{huella}",
            detalle={
                "foto": True,
                "salida_id": salida.id,
                "salida_nombre": nombre_visible,
                "fecha_foto": fecha.isoformat(),
                "guardada_en": ahora.isoformat(),
                "ejecutado_en": guardado.creado_en.isoformat(),
                "num_filas": len(filas),
                "columna_fecha": columna_fecha,
                # Totales numéricos de la foto, para que el histórico
                # no recargue todas las filas en cada visita a Salida.
                "totales_foto": {
                    columna.nombre: self._suma_columna(filas, columna.nombre, columna.tipo)
                    for columna in columnas
                    if columna.nombre != columna_fecha
                    and columna.tipo in ("entero", "numero", "porcentaje", "duracion")
                },
            },
        )
        carga = Carga(
            id=_nuevo_id(),
            fuente_id=fuente.id,
            fecha=ahora,
            num_filas=len(filas),
            aviso_total=0,
        )
        self._guardar_fuente_nueva(
            fuente,
            carga,
            filas,
            f"Copia fija de hoy «{nombre_limpio}» guardada desde la salida "
            f"«{nombre_visible}» con {len(filas)} "
            f"{_plural(len(filas), 'fila', 'filas')}.",
        )
        detalle = self._detalle_fuente(fuente)
        detalle["mensaje"] = (
            f"Copia fija de hoy «{nombre_limpio}» guardada con {len(filas)} "
            f"{_plural(len(filas), 'fila', 'filas')}. Queda como fuente "
            "en «2 · Llegada» y como nodo en el lienzo; no cambiará "
            "aunque vuelvas a ejecutar el origen."
        )
        if anterior is not None:
            detalle["comparacion"] = self._comparar_fotos(anterior, fuente, filas)
            detalle["mensaje"] += " " + detalle["comparacion"]["resumen"]
        return detalle

    @staticmethod
    def _fecha_foto(texto: str, ahora: datetime) -> date:
        """Fecha del cierre escrita por la persona, o hoy en España.

        Args:
            texto: fecha ISO o dd/mm/aaaa; vacía vale hoy.
            ahora: instante actual UTC.

        Returns:
            Fecha de la foto.

        Raises:
            ValueError: si el texto no es una fecha válida, en llano.
        """
        limpio = (texto or "").strip()
        if not limpio:
            return ahora.astimezone(ZoneInfo("Europe/Madrid")).date()
        for formato in ("%Y-%m-%d", "%d/%m/%Y"):
            try:
                return datetime.strptime(limpio, formato).date()
            except ValueError:
                continue
        raise ValueError(
            f"La fecha de la foto «{limpio}» no vale: escríbela como "
            "aaaa-mm-dd o dd/mm/aaaa, por ejemplo 2026-12-31."
        )

    def _foto_anterior(self, fuentes: list[Fuente], salida_id: str) -> Fuente | None:
        """Foto más reciente ya guardada de una salida, si la hay.

        Args:
            fuentes: fuentes del proyecto.
            salida_id: salida de la que se busca foto anterior.

        Returns:
            La foto anterior o ``None``.
        """
        fotos = [
            fuente
            for fuente in fuentes
            if fuente.origen == "foto" and fuente.detalle.get("salida_id") == salida_id
        ]
        return max(fotos, key=lambda fuente: fuente.creado_en) if fotos else None

    def _comparar_fotos(self, anterior: Fuente, nueva: Fuente, filas_nuevas: list[dict]) -> dict:
        """Compara la foto nueva con la anterior de la misma salida.

        Args:
            anterior: foto ya guardada.
            nueva: foto recién guardada.
            filas_nuevas: filas de la foto nueva, con fecha incluida.

        Returns:
            Dict con filas, columnas que aparecen/desaparecen, totales
            de las columnas numéricas comunes y resumen en llano.
        """
        carga = self.repo.ultima_carga(anterior.id)
        filas_antes = self.repo.filas_de_carga(carga.id) if carga else []
        columna_fecha_antes = anterior.detalle.get("columna_fecha")
        columna_fecha_nueva = nueva.detalle.get("columna_fecha")
        nombres_antes = [c.nombre for c in anterior.columnas if c.nombre != columna_fecha_antes]
        nombres_nuevos = [c.nombre for c in nueva.columnas if c.nombre != columna_fecha_nueva]
        tipos_antes = {c.nombre: c.tipo for c in anterior.columnas}
        totales = []
        for columna in nueva.columnas:
            if columna.nombre == columna_fecha_nueva:
                continue
            if columna.tipo not in ("entero", "numero", "porcentaje", "duracion"):
                continue
            if tipos_antes.get(columna.nombre) != columna.tipo:
                continue
            antes = self._suma_columna(filas_antes, columna.nombre, columna.tipo)
            ahora_total = self._suma_columna(filas_nuevas, columna.nombre, columna.tipo)
            if antes is None or ahora_total is None:
                continue
            totales.append(
                {
                    "columna": columna.nombre,
                    "antes": antes,
                    "ahora": ahora_total,
                    "diferencia": round(ahora_total - antes, 10),
                }
            )
        diferencia_filas = len(filas_nuevas) - len(filas_antes)
        partes = [
            f"Frente a la foto anterior «{anterior.nombre}»: "
            f"{len(filas_antes)} → {len(filas_nuevas)} filas"
            + (f" ({diferencia_filas:+d})." if diferencia_filas else " (las mismas).")
        ]
        for total in totales:
            partes.append(
                f"«{total['columna']}» suma {self._numero_foto(total['antes'])} → "
                f"{self._numero_foto(total['ahora'])} "
                f"({self._numero_foto(total['diferencia'], signo=True)})."
            )
        return {
            "foto_anterior": anterior.nombre,
            "fecha_anterior": anterior.detalle.get("fecha_foto"),
            "filas_antes": len(filas_antes),
            "filas_ahora": len(filas_nuevas),
            "diferencia_filas": diferencia_filas,
            "columnas_nuevas": [n for n in nombres_nuevos if n not in nombres_antes],
            "columnas_que_ya_no_estan": [n for n in nombres_antes if n not in nombres_nuevos],
            "totales": totales,
            "resumen": " ".join(partes),
        }

    @staticmethod
    def _numero_foto(valor: float, *, signo: bool = False) -> str:
        """Número en español para el resumen de comparación de fotos.

        Args:
            valor: cantidad a enseñar.
            signo: si se enseña el ``+`` en los positivos.

        Returns:
            Texto con coma decimal y sin ceros de relleno.
        """
        texto = f"{valor:+,.4f}" if signo else f"{valor:,.4f}"
        texto = texto.replace(",", " ").replace(".", ",").replace(" ", ".")
        texto = texto.rstrip("0").rstrip(",")
        return texto if texto not in ("", "-0", "+0") else "0"

    @staticmethod
    def _suma_columna(filas: list[dict], columna: str, tipo: str) -> float | None:
        """Suma una columna numérica; ``None`` si algún valor no encaja.

        Args:
            filas: filas de la foto.
            columna: columna a sumar.
            tipo: tipo de la columna.

        Returns:
            Suma redondeada a 10 decimales, o ``None`` si hay un valor
            que no encaja (no se presenta un total que no es el total).
        """
        total = 0.0
        for fila in filas:
            valor = fila.get(columna)
            if valor is None or valor == "":
                continue
            try:
                convertido = convertir(valor, tipo)
            except (TypeError, ValueError):
                return None
            if not isinstance(convertido, (int, float)) or isinstance(convertido, bool):
                return None
            total += float(convertido)
        return round(total, 10)

    @staticmethod
    def _conexion_exportacion(datos: dict, direccion_fijada: str | None = None) -> dict:
        """Extrae los campos de conexión de un cuerpo de exportación.

        Args:
            datos: cuerpo con conexión y, al exportar, tabla_destino,
                modo y clave.

        Returns:
            Dict solo con tipo, servidor, puerto, base_datos, usuario y
            contrasena (la contraseña solo viaja para conectar).
        """
        conexion = {
            campo: datos.get(campo)
            for campo in ("tipo", "servidor", "puerto", "base_datos", "usuario", "contrasena")
        }
        if direccion_fijada:
            # IP validada en servidor: conectar a ella sin re-resolver.
            conexion["direccion_fijada"] = direccion_fijada
        return conexion

    def probar_exportacion_bd(self, proyecto_id: str, salida_id: str, datos: dict) -> dict:
        """Prueba la conexión de destino de una salida, sin escribir nada.

        La contraseña solo se usa para conectar: no se guarda ni se
        devuelve, tampoco dentro de un mensaje de error.

        Args:
            proyecto_id: id del proyecto.
            salida_id: id de la salida que se quiere exportar.
            datos: {tipo, servidor, puerto, base_datos, usuario,
                contrasena}.

        Returns:
            Dict {ok, mensaje, tablas} con las tablas que ya hay en
            destino, para elegir una existente o poner una nueva.

        Raises:
            ValueError: si la salida no existe o no se puede conectar,
                con el motivo en lenguaje llano.
        """
        self._salida_o_error(proyecto_id, salida_id)
        try:
            return self.probar_base_datos(self._conexion_exportacion(datos))
        except ValueError as exc:
            raise ValueError(
                bases_datos.quitar_contrasena(str(exc), datos.get("contrasena"))
            ) from exc

    def _preparar_exportacion_bd(
        self, proyecto_id: str, salida_id: str, datos: dict
    ) -> tuple[Salida, str, str, list[str], tuple, Tabla]:
        """Valida lo común de previa y exportación a base de datos.

        Args:
            proyecto_id: id del proyecto.
            salida_id: id de la salida.
            datos: conexión más {tabla_destino, modo, clave}.

        Returns:
            Tupla (salida, modo, tabla_destino, clave, esquema, tabla)
            con la salida exigida al día.

        Raises:
            ValueError: en llano si algo no vale o la salida no está
                al día: en base de datos solo entra lo nuevo.
        """
        salida = self._salida_o_error(proyecto_id, salida_id)
        nombre_visible = self._nombre_visible_salida(proyecto_id, salida)
        modo = datos.get("modo") or ""
        if modo not in ("insertar", "actualizar"):
            raise ValueError("Elige si quieres insertar las filas o actualizar por clave.")
        tabla_destino = str(datos.get("tabla_destino") or "").strip()
        if not tabla_destino:
            raise ValueError("Pon el nombre de la tabla de destino: una de la lista o una nueva.")
        clave_cruda = datos.get("clave") or []
        if not isinstance(clave_cruda, list) or not all(
            isinstance(columna, str) for columna in clave_cruda
        ):
            raise ValueError("La clave debe ser una lista de columnas de la salida.")
        clave = [columna for columna in clave_cruda if columna]
        guardado = self._exigir_salida_al_dia(proyecto_id, salida)
        esquema = tuple(salida.esquema) or tuple(guardado.columnas)
        guardado_entero = (
            self.repo.resultado_por_huella(proyecto_id, salida.nodo_id, guardado.huella) or guardado
        )
        # Solo filas buenas: a la base de datos nunca llega un valor que
        # no encaja en el tipo de su columna.
        tabla = self._resultado_nodo_desde_guardado(guardado_entero).tabla
        if not esquema:
            esquema = tuple(tabla.columnas)
        if modo == "actualizar":
            if not clave:
                raise ValueError(
                    "Para actualizar, elige al menos una columna como clave: "
                    "es la que dice qué fila de destino corresponde a cada "
                    "fila de la salida."
                )
            nombres_esquema = [columna.nombre for columna in esquema]
            for columna_clave in clave:
                if columna_clave not in nombres_esquema:
                    raise ValueError(
                        f"La clave «{columna_clave}» no está en la salida "
                        f"«{nombre_visible}». Elige columnas de la salida."
                    )
        return salida, modo, tabla_destino, clave, esquema, tabla

    def previsualizar_exportacion_bd(self, proyecto_id: str, salida_id: str, datos: dict) -> dict:
        """Vista previa por números de exportar a BD, sin escribir nada.

        Enseña cuántas filas se insertarían, cuántas se actualizarían
        y cuántas se rechazarían por clave vacía o repetida, que no se
        borra ninguna fila en destino y que el lote es todo-o-nada.
        Reexportar actualizando por clave no duplica: las claves que
        ya están se actualizan. La contraseña solo se usa para mirar.

        Args:
            proyecto_id: id del proyecto.
            salida_id: id de la salida.
            datos: conexión más {tabla_destino, modo, clave}.

        Returns:
            Dict con el conteo, la tabla, el aviso de esquema si lo
            hay y el mensaje en llano.

        Raises:
            ValueError: en llano si algo no vale, la salida no está al
                día o no se puede conectar, sin la contraseña.
        """
        direccion_fijada = self._validar_bd_en_servidor(datos)
        salida, modo, tabla_destino, clave, esquema, tabla = self._preparar_exportacion_bd(
            proyecto_id, salida_id, datos
        )
        try:
            previa = bases_datos.previsualizar_tabla_bd(
                self._conexion_exportacion(datos, direccion_fijada),
                tabla_destino,
                _columnas_a_dicts(esquema),
                [dict(fila) for fila in tabla.filas],
                modo,
                clave,
            )
        except ValueError as exc:
            raise ValueError(
                bases_datos.quitar_contrasena(str(exc), datos.get("contrasena"))
            ) from exc
        guardado, _vigencia = self._guardado_y_vigencia(proyecto_id, salida.nodo_id)
        diferencia = (
            _diferencia_esquema(tuple(salida.esquema), tuple(guardado.columnas))
            if guardado is not None
            else None
        )
        insertarian = previa["insertarian"]
        actualizarian = previa["actualizarian"]
        rechazadas = previa["rechazadas"]
        mensaje = (
            f"Se insertarían {insertarian} {_plural(insertarian, 'fila', 'filas')} "
            f"y se actualizarían {actualizarian} en «{tabla_destino}»"
            + (
                f"; se rechazarían {rechazadas} por {previa['motivo_rechazo']} "
                "y no se escribiría nada hasta corregirlas en el lienzo"
                if rechazadas
                else ""
            )
            + ". No se borra ninguna fila en destino y el lote es "
            "todo-o-nada: si algo falla, no queda media escritura."
            + (
                " La tabla destino todavía no existe: se creará con el "
                "esquema guardado de la salida al exportar."
                if not previa["tabla_existe"]
                else ""
            )
            + (f" {diferencia}" if diferencia else "")
        )
        return {
            **previa,
            "aviso_esquema": diferencia,
            "mensaje": mensaje,
        }

    def exportar_salida_bd(self, proyecto_id: str, salida_id: str, datos: dict) -> dict:
        """Exporta el resultado de una salida a una tabla de base de datos.

        Si la tabla destino no existe, se crea con el esquema guardado
        de la salida; si existe, sus columnas se validan. Insertar añade
        filas; actualizar actualiza por la clave elegida e inserta las
        claves nuevas. La contraseña solo se usa para conectar.

        Args:
            proyecto_id: id del proyecto.
            salida_id: id de la salida a exportar.
            datos: conexión {tipo, servidor, puerto, base_datos,
                usuario, contrasena} más {tabla_destino, modo, clave},
                con modo insertar o actualizar y clave como lista de
                columnas del esquema (obligatoria al actualizar).

        Returns:
            Dict {insertadas, actualizadas, tabla, mensaje} con el
            conteo exacto y el resumen en lenguaje llano.

        Raises:
            ValueError: si la salida no existe, el modo o la clave no
                valen, falta la tabla destino o la escritura falla, con
                el motivo en lenguaje llano y sin la contraseña.
        """
        direccion_fijada = self._validar_bd_en_servidor(datos)
        salida, modo, tabla_destino, clave, esquema, tabla = self._preparar_exportacion_bd(
            proyecto_id, salida_id, datos
        )
        nombre_visible = self._nombre_visible_salida(proyecto_id, salida)
        resultado = bases_datos.escribir_tabla_bd(
            self._conexion_exportacion(datos, direccion_fijada),
            tabla_destino,
            _columnas_a_dicts(esquema),
            [dict(fila) for fila in tabla.filas],
            modo,
            clave,
        )
        insertadas = resultado["insertadas"]
        actualizadas = resultado["actualizadas"]
        mensaje = (
            f"{'Insertada' if insertadas == 1 else 'Insertadas'} {insertadas} "
            f"{_plural(insertadas, 'fila', 'filas')}, "
            f"{'actualizada' if actualizadas == 1 else 'actualizadas'} {actualizadas} "
            f"en «{tabla_destino}»."
        )
        tipo = bases_datos.tipo_bd(datos.get("tipo") or "")
        self.repo.registrar_actividad(
            proyecto_id,
            f"Salida «{nombre_visible}» exportada a la tabla «{tabla_destino}» "
            f"de {tipo['nombre']}: {mensaje}",
            self._ahora(),
        )
        return {
            "insertadas": insertadas,
            "actualizadas": actualizadas,
            "rechazadas": 0,
            "tabla": tabla_destino,
            "mensaje": mensaje,
        }

    # -- Informes ---------------------------------------------------------

    def _calculo_informe(
        self, proyecto_id: str, informe: Informe, resultados: dict | None = None
    ) -> dict:
        """Calcula ahora la tabla dinámica de un informe y sus avisos.

        Args:
            proyecto_id: id del proyecto.
            informe: informe a calcular.

        Returns:
            Dict con tabla, avisos, total (solo contar/sumar) y filas
            que entraron.

        Raises:
            ValueError: si la salida del informe no existe o el flujo no se
                puede ejecutar.
        """
        salida = self._salida_o_error(proyecto_id, informe.salida_id or "")
        nombre_visible = self._nombre_visible_salida(proyecto_id, salida)
        guardado, vigencia = self._guardado_y_vigencia(proyecto_id, salida.nodo_id)
        if guardado is None:
            raise ValueError(
                f"La salida «{nombre_visible}» todavía no tiene resultado: "
                "pulsa «▶ Ejecutar transformación» en «3 · Trabajo» y el "
                "informe se calculará sobre ese resultado."
            )
        resultado = self._resultado_nodo_desde_guardado(guardado)
        # Informe roto: la columna que agrupa o mide ya no está en el
        # resultado de la salida, o cambió a un tipo que la medida no
        # admite. Estado propio, distinto del ámbar de cambios sin
        # ejecutar (con cambios sin ejecutar se sigue calculando sobre
        # el resultado anterior, que sí trae la columna).
        tipos_resultado = {columna.nombre: columna.tipo for columna in resultado.tabla.columnas}
        campo_base = informe.parametros.get("campo_base") or None
        campos_necesarios = list(informe.agrupar)
        if informe.campo_medida:
            campos_necesarios.append(informe.campo_medida)
        if informe.medida in ("porcentaje", "media_ponderada") and campo_base:
            campos_necesarios.append(campo_base)
        faltantes = [campo for campo in campos_necesarios if campo not in tipos_resultado]
        if faltantes:
            raise InformeRotoError(
                "Este informe está roto: "
                + ", ".join(f"«{campo}»" for campo in faltantes)
                + f" ya no está en la salida «{nombre_visible}». Edita el "
                "informe para elegir otra columna, o corrige el flujo en "
                "«3 · Trabajo» y vuelve a ejecutar."
            )
        medida_numerica = informe.tipo in ("estadistica", "r") or (
            informe.tipo == "informe" and informe.medida in MEDIDAS_NUMERICAS
        )
        if (
            medida_numerica
            and informe.campo_medida
            and tipos_resultado.get(informe.campo_medida)
            not in ("entero", "numero", "porcentaje", "duracion")
        ):
            raise InformeRotoError(
                f"Este informe está roto: «{informe.campo_medida}» ahora es "
                f"de tipo {nombre_visible_tipo(tipos_resultado[informe.campo_medida])} "
                f"en la salida «{nombre_visible}» y ya no se puede medir "
                "como número. Edita el informe para elegir otra columna, "
                "o cambia el tipo en «3 · Trabajo» y vuelve a ejecutar."
            )
        if (
            informe.medida in ("porcentaje", "media_ponderada")
            and campo_base
            and tipos_resultado.get(campo_base)
            not in ("entero", "numero", "porcentaje", "duracion")
        ):
            raise InformeRotoError(
                f"Este informe está roto: «{campo_base}», la columna "
                f"respecto a la que se calcula el porcentaje, ahora es de "
                f"tipo {nombre_visible_tipo(tipos_resultado[campo_base])} "
                f"en la salida «{nombre_visible}» y ya no se puede usar "
                "como denominador. Edita el informe para elegir otra "
                "columna, o cambia el tipo en «3 · Trabajo» y vuelve a "
                "ejecutar."
            )
        # La tabla que resume el informe es el resultado guardado de la
        # salida, solo filas buenas. Si aun así trae un valor que no
        # encaja (p. ej. una salida que recoge la salida de error), el
        # cálculo se bloquea sin cifra en vez de obviarlo.
        guardado_entero = (
            self.repo.resultado_por_huella(proyecto_id, salida.nodo_id, guardado.huella) or guardado
        )
        resultado_tabla = self._resultado_nodo_desde_guardado(guardado_entero).tabla
        if informe.tipo == "estadistica":
            tabla, avisos_calculo = resumen_columna(resultado_tabla, informe.campo_medida or "")
            total = None
        elif informe.tipo == "r":
            # Si R falta o falla, el ValueError en lenguaje llano lo
            # recoge el detalle: solo falla este elemento del dashboard.
            tabla, avisos_calculo = self.motor_r.analizar(
                resultado_tabla, informe.agrupar[0], informe.campo_medida or ""
            )
            total = None
        else:
            tabla, avisos_calculo, total = calcular_informe(
                resultado_tabla,
                informe.agrupar,
                informe.medida,
                informe.campo_medida,
                campo_base,
                orden=(informe.parametros or {}).get("orden", "grupo"),
            )
        avisos = list(avisos_calculo)
        if vigencia["codigo"] == "cambios_sin_ejecutar":
            fecha = guardado.creado_en.astimezone(ZoneInfo("Europe/Madrid"))
            avisos.insert(
                0,
                f"⚠ Cambios sin ejecutar: este informe se calcula sobre "
                f"el resultado del {fecha.strftime('%d/%m/%Y a las %H:%M')}. "
                "Ejecuta la transformación para actualizarlo.",
            )
        elif vigencia["codigo"] == "error":
            avisos.insert(
                0,
                "✕ La última ejecución falló en el camino de esta salida: "
                "este informe se calcula sobre el resultado anterior.",
            )
        _nodos, conexiones = self.repo.cargar_flujo(proyecto_id)
        conexion = next(
            (item for item in conexiones if item.destino_id == salida.nodo_id),
            None,
        )
        # Sin rastro (0.9.4): el informe no menciona filas que no
        # pasaron a la salida. Solo si la salida recoge a propósito
        # la salida de error se dice qué resume, porque esas filas
        # son la propia salida elegida por el usuario.
        if conexion is not None and conexion.salida == "error":
            avisos.append(
                f"Esta salida recoge {len(resultado.tabla.filas)} "
                f"{_plural(len(resultado.tabla.filas), 'fila', 'filas')} que "
                "no pasaron en la salida de error; el informe resume esas filas."
            )
        return {
            "tabla": tabla,
            "avisos": avisos,
            "total": total,
            "filas_entrada": len(resultado_tabla.filas),
            "filas_buenas": len(resultado_tabla.filas),
            "filas_error": 0,
            "estado_datos": {
                clave: vigencia[clave]
                for clave in (
                    "codigo",
                    "etiqueta",
                    "ejecutado_en",
                    "cambios_sin_ejecutar",
                    "motivo",
                )
            },
            "salida_nombre": nombre_visible,
        }

    def resumen_informes(self, proyecto_id: str) -> list[dict]:
        """Resumen de los informes del proyecto para la etapa Salida.

        No calcula el dashboard ni toca R: solo lista cada informe con
        la salida de la que viene (con su nombre visible) y cuándo se
        actualizaron por última vez los datos de esa salida, si ya se
        ejecutó. La pestaña Informes sigue siendo el dashboard entero;
        esto es el resumen y acceso desde Salida.

        Args:
            proyecto_id: id del proyecto.

        Returns:
            Lista de dicts {id, nombre, tipo, tipo_nombre, salida_id,
            salida_nombre, creado_en, actualizado_en}.

        Raises:
            ValueError: si el proyecto no existe.
        """
        self._proyecto_o_error(proyecto_id)
        salidas = self.repo.listar_salidas(proyecto_id)
        nodos, conexiones = self.repo.cargar_flujo(proyecto_id)
        visibles = self._nombres_visibles_salidas(proyecto_id, salidas, nodos, conexiones)
        resultados = self.repo.listar_resultados_paso(proyecto_id)
        vigencia = self._vigencia_nodos(proyecto_id, nodos, conexiones, resultados)
        salida_por_id = {salida.id: salida for salida in salidas}
        resumen = []
        for informe in self.repo.listar_informes(proyecto_id):
            salida = salida_por_id.get(informe.salida_id or "")
            estado = vigencia.get(salida.nodo_id, {}) if salida is not None else {}
            resumen.append(
                {
                    "id": informe.id,
                    "nombre": informe.nombre,
                    "tipo": informe.tipo,
                    "tipo_nombre": NOMBRES_TIPO_INFORME[informe.tipo],
                    "salida_id": informe.salida_id,
                    "salida_nombre": visibles.get(informe.salida_id or "", ""),
                    # Tarjeta del banco: su procedencia es la pieza.
                    "pieza_id": informe.pieza_id,
                    "pieza_nombre": (
                        str(informe.parametros.get("pieza_nombre") or "")
                        if informe.tipo == "pieza"
                        else ""
                    ),
                    "creado_en": informe.creado_en.isoformat(),
                    "actualizado_en": estado.get("ejecutado_en"),
                }
            )
        return resumen

    # Filas que enseña una tarjeta de tabla en el dashboard; la copia
    # congelada lleva siempre la tabla entera.
    _FILAS_TARJETA_DASHBOARD = 200

    def _calculo_tarjeta_pieza(
        self,
        proyecto_id: str,
        informe: Informe,
        evaluacion: dict | None = None,
    ) -> dict:
        """Resultado vigente de una tarjeta enviada desde el banco.

        La tarjeta sabe de qué pieza viene y enseña su resultado tal
        cual se construyó, con procedencia y fecha. Al reejecutar con
        datos nuevos se actualiza sola (las piezas vivas recalculan y
        la cara manda su resultado guardado nuevo); si la pieza queda
        desactualizada se enseña lo último guardado etiquetado como
        antiguo con su fecha, nunca como actual, y si queda en error
        o sin configurar la tarjeta lo dice sin cifras. Comparar grupos
        o contingencia sin R enseña sus descriptivos y supuestos con el
        aviso de que no hay contraste. Sin R, el resto de tarjetas
        funciona perfecto.

        Args:
            proyecto_id: id del proyecto.
            informe: tarjeta de tipo ``pieza``.
            evaluacion: evaluación del banco ya calculada, si la hay
                (el dashboard evalúa una sola vez para todas).

        Returns:
            Dict con tabla entera, avisos, estado de datos con fecha,
            gráfico/texto/cifra/supuestos según la pieza, procedencia
            y si lo enseñado es antiguo o va sin contraste de R.
        """
        evaluacion = evaluacion or self._evaluar_banco(proyecto_id)
        pieza = next(
            (item for item in evaluacion["piezas"] if item.id == informe.pieza_id),
            None,
        )
        nombre_guardado = str(informe.parametros.get("pieza_nombre") or informe.nombre)
        tipo_guardado = str(informe.parametros.get("pieza_tipo") or "")
        catalogo = banco_mod.pieza_catalogo(pieza.tipo if pieza else tipo_guardado) or {}
        procedencia = {
            "pieza_id": informe.pieza_id,
            "pieza_nombre": pieza.nombre if pieza else nombre_guardado,
            "pieza_tipo": pieza.tipo if pieza else tipo_guardado,
            "pieza_titulo": catalogo.get("titulo", "Pieza del banco"),
            "sin_origen": pieza is None,
        }
        base: dict[str, Any] = {
            "tabla": Tabla((), []),
            "avisos": [],
            "total": None,
            "filas_entrada": 0,
            "grafico_banco": None,
            "tabla_coeficientes": None,
            "texto": None,
            "cifra": None,
            "supuestos": [],
            "procedencia": procedencia,
            "clase": str(catalogo.get("resultado_dashboard") or "tabla"),
            "antiguo": False,
            "sin_contraste_r": False,
            "resumen": "",
        }
        if pieza is None:
            aviso = (
                f"La pieza «{nombre_guardado}» ya no está en el banco de "
                "construcción, así que esta tarjeta queda sin origen y "
                "sin cifras. Quítala del dashboard si ya no la quieres; "
                "sus copias fijas de hoy se conservan con su fecha."
            )
            return {
                **base,
                "avisos": [aviso],
                "estado_datos": _estado_datos("sin_origen", motivo=aviso),
            }
        estado = evaluacion["estados"][pieza.id]
        aptitud = banco_mod.aptitud_dashboard(
            pieza, estado["codigo"], estado["resultado"], estado["motivo"]
        )
        fecha = estado.get("fecha_datos")
        resultado: dict | None = None
        avisos: list[str] = []
        if estado["codigo"] == "al_dia":
            resultado = estado["resultado"]
            estado_datos = _estado_datos("actual", ejecutado_en=fecha)
        elif aptitud["apto"] and aptitud["sin_contraste_r"]:
            # Sin R: descriptivos y supuestos actuales, sin
            # ninguna cifra inferencial inventada.
            resultado = estado["resultado"]
            avisos.append(estado["motivo"])
            estado_datos = _estado_datos(
                "error",
                ejecutado_en=fecha,
                motivo=estado["motivo"],
                etiqueta="⚠ Sin contraste: falta R",
            )
        elif estado["codigo"] == "desactualizada":
            guardado = estado["guardado"]
            if guardado is not None:
                resultado = guardado.datos
                base["antiguo"] = True
                fecha_texto = guardado.creado_en.astimezone(ZoneInfo("Europe/Madrid")).strftime(
                    "%d/%m/%Y a las %H:%M"
                )
                avisos.append(
                    "La pieza está desactualizada: esto es su último "
                    f"resultado guardado, del {fecha_texto}, y ya no es "
                    "el actual. Vuelve al banco en Salida, ejecútala y "
                    "la tarjeta se actualizará con la fecha nueva."
                )
            else:
                avisos.append(
                    "La pieza está desactualizada y todavía no tiene "
                    "resultado guardado que enseñar: " + estado["motivo"]
                )
            estado_datos = _estado_datos(
                "desactualizada", ejecutado_en=fecha, motivo=estado["motivo"]
            )
        elif estado["codigo"] == "sin_configurar":
            avisos.append(
                "La pieza está sin configurar, así que la tarjeta no "
                "enseña cifras: " + estado["motivo"]
            )
            estado_datos = _estado_datos(
                "sin_configurar", ejecutado_en=fecha, motivo=estado["motivo"]
            )
        else:  # error sin resultado enviable
            avisos.append(
                "La pieza tiene un error, así que la tarjeta no "
                "enseña cifras viejas como actuales: " + estado["motivo"]
            )
            estado_datos = _estado_datos("error", ejecutado_en=fecha, motivo=estado["motivo"])
        if resultado is None:
            return {**base, "avisos": avisos, "estado_datos": estado_datos}
        avisos.extend(resultado.get("avisos") or [])
        tabla = banco_mod.tabla_de_resultado(resultado)
        if base["clase"] == "texto":
            texto = str(resultado.get("texto") or "")
            # La copia congelada de un texto es su texto, en una tabla
            # de una columna; en el dashboard se enseña como texto.
            tabla = Tabla((Columna("texto", "texto"),), [{"texto": texto}] if texto else [])
        return {
            **base,
            "tabla": tabla or Tabla((), []),
            "avisos": avisos,
            "filas_entrada": int(resultado.get("filas_entrada") or 0),
            "grafico_banco": resultado.get("grafico"),
            "tabla_coeficientes": resultado.get("tabla_coeficientes"),
            "texto": resultado.get("texto"),
            "cifra": resultado.get("cifra"),
            "supuestos": list(resultado.get("supuestos") or []),
            "sin_contraste_r": bool(aptitud["sin_contraste_r"]),
            "resumen": str(resultado.get("resumen") or ""),
            "estado_datos": estado_datos,
        }

    def _detalle_tarjeta_pieza(
        self,
        proyecto_id: str,
        informe: Informe,
        evaluacion: dict | None = None,
    ) -> dict:
        """Detalle visible de una tarjeta del banco en el dashboard.

        Misma forma que el detalle de un informe, más la procedencia
        (pieza y construcción de la que viene), el gráfico/texto/cifra
        de la pieza y si lo enseñado es antiguo o va sin contraste.
        La tabla se enseña recortada con el conteo reconciliado; la
        copia congelada lleva la tabla entera.
        """
        calculo = self._calculo_tarjeta_pieza(proyecto_id, informe, evaluacion)
        tabla = calculo["tabla"]
        procedencia = calculo["procedencia"]
        avisos = list(calculo["avisos"])
        total_filas = len(tabla.filas)
        filas_visibles = list(tabla.filas[: self._FILAS_TARJETA_DASHBOARD])
        if total_filas > len(filas_visibles):
            avisos.append(
                f"Se enseñan las primeras {len(filas_visibles)} de "
                f"{total_filas} filas; la copia fija de hoy lleva la "
                "tabla entera."
            )
        estado_datos = calculo["estado_datos"]
        # Escaparate (0.10.49): procedencia en llano con proyecto,
        # resumen textual del gráfico con las cifras de la tabla
        # exacta y comparación con el mes anterior solo si hay copia
        # fija real de ese mes.
        proyecto = self.repo.obtener_proyecto(proyecto_id)
        nombre_proyecto = proyecto.nombre if proyecto else ""
        grafico_banco = calculo["grafico_banco"] or {}
        pares = _pares_resumen_grafico_banco(grafico_banco)
        resumen_texto = _resumen_textual_pares(pares) if pares else ""
        comparacion = None
        # Comparación con el mes anterior solo donde la tabla exacta
        # es categoría/valor comparable fila a fila: barras (también
        # horizontales), línea y área. En tarta/embudo/cascada o con
        # grupo, las filas no son la misma cifra y no se compara.
        if pares and grafico_banco.get("tipo") in (
            "barras",
            "barras_horizontales",
            "linea",
            "area",
        ):
            comparacion = self._comparacion_mes_anterior(
                informe.id,
                pares_actuales=pares,
                columnas_etiqueta=[str(grafico_banco.get("columna_x") or "")],
                columna_valor=str(grafico_banco.get("columna_y") or "") or None,
                cifra=f"«{_nombre_comprensible(str(grafico_banco.get('columna_y') or ''))}»",
            )
        return {
            "estado_datos": estado_datos,
            "resumen_texto": resumen_texto,
            "comparacion_mes_anterior": comparacion,
            "roto": estado_datos["codigo"] in ("sin_origen", "sin_configurar")
            or (estado_datos["codigo"] == "error" and not calculo["sin_contraste_r"]),
            "ejecutado_en": estado_datos.get("ejecutado_en"),
            "id": informe.id,
            "nombre": informe.nombre,
            "tipo": informe.tipo,
            "tipo_nombre": NOMBRES_TIPO_INFORME[informe.tipo],
            "salida_id": None,
            "salida_nombre": "",
            "pieza_id": informe.pieza_id,
            "pieza_nombre": procedencia["pieza_nombre"],
            "pieza_tipo": procedencia["pieza_tipo"],
            "pieza_titulo": procedencia["pieza_titulo"],
            "procedencia": procedencia,
            "procedencia_texto": (
                f"Viene de la pieza «{_nombre_comprensible(procedencia['pieza_nombre'])}» "
                f"({procedencia['pieza_titulo']}) del banco de "
                f"construcción en Salida, en tu proyecto «{nombre_proyecto}»."
            ),
            "clase_dashboard": calculo["clase"],
            "antiguo": calculo["antiguo"],
            "sin_contraste_r": calculo["sin_contraste_r"],
            "resumen": calculo["resumen"],
            "texto": calculo["texto"],
            "cifra": calculo["cifra"],
            "supuestos": calculo["supuestos"],
            "grafico_banco": calculo["grafico_banco"],
            "tabla_coeficientes": calculo["tabla_coeficientes"],
            "agrupar": [],
            "medida": informe.medida,
            "medida_nombre": NOMBRES_MEDIDA_EXTRA[informe.medida],
            "campo_medida": None,
            "campo_base": None,
            "tabla": {
                "columnas": _columnas_a_dicts(tabla.columnas),
                "filas": filas_visibles,
            },
            "total_filas_tabla": total_filas,
            "grafico": None,
            "total": None,
            "filas_entrada": calculo["filas_entrada"],
            "filas_error": 0,
            "avisos": avisos,
            "aviso": " ".join(avisos) if avisos else None,
            "copias": [
                {
                    "id": copia.id,
                    "fecha": copia.fecha.isoformat(),
                    "destino": copia.destino,
                    "formato": copia.formato,
                }
                for copia in self.repo.listar_copias(informe.id)
            ],
        }

    def _detalle_informe(
        self, proyecto_id: str, informe: Informe, resultados: dict | None = None
    ) -> dict:
        """Construye el detalle visible de un informe con su tabla dinámica.

        Args:
            proyecto_id: id del proyecto.
            informe: informe a detallar.

        Returns:
            Dict con la tabla calculada ahora, gráfico de barras si la
            medida es numérica, total si contar/sumar, avisos y copias
            congeladas con fecha y destino.
        """
        if informe.tipo == "pieza":
            evaluacion = resultados.get("evaluacion_banco") if resultados else None
            return self._detalle_tarjeta_pieza(proyecto_id, informe, evaluacion)
        salida = self.repo.obtener_salida(informe.salida_id)
        try:
            calculo = self._calculo_informe(proyecto_id, informe, resultados)
            tabla = calculo["tabla"]
            tabla_dict = {
                "columnas": _columnas_a_dicts(tabla.columnas),
                "filas": list(tabla.filas),
            }
            avisos = calculo["avisos"]
            total = calculo["total"]
            filas_entrada = calculo["filas_entrada"]
            filas_error = calculo["filas_error"]
            grafico = self._grafico_informe(informe, tabla)
            estado_datos = calculo.get("estado_datos") or _estado_datos("sin_ejecutar")
        except InformeRotoError as error:
            # Estado propio: no es «sin ejecutar» ni el ámbar de cambios
            # sin ejecutar, y no bloquea el resto del dashboard.
            tabla_dict = {"columnas": [], "filas": []}
            avisos = [str(error)]
            total = None
            filas_entrada = 0
            filas_error = 0
            grafico = None
            estado_datos = _estado_datos("informe_roto", motivo=str(error))
        except ValorQueNoEncajaError as error:
            # Cálculo bloqueado por valores que no encajan: el elemento
            # se ve con su error en llano y sin ninguna cifra; el resto
            # del dashboard sigue igual.
            tabla_dict = {"columnas": [], "filas": []}
            avisos = [str(error)]
            total = None
            filas_entrada = 0
            filas_error = 0
            grafico = None
            estado_datos = _estado_datos("error_calculo", motivo=str(error))
        except ValueError as error:
            tabla_dict = {"columnas": [], "filas": []}
            avisos = [str(error)]
            total = None
            filas_entrada = 0
            filas_error = 0
            grafico = None
            estado_datos = _estado_datos("sin_ejecutar", motivo=str(error))
        except Exception:
            # Un valor que desborda el cálculo (p. ej. un entero de 400
            # cifras) avisa en este informe, no bloquea el dashboard.
            tabla_dict = {"columnas": [], "filas": []}
            avisos = [
                "Este informe no se ha podido calcular con los datos "
                "actuales: algún valor es demasiado grande o no encaja. "
                "Revisa la salida o cambia la medida."
            ]
            total = None
            filas_entrada = 0
            filas_error = 0
            grafico = None
            estado_datos = _estado_datos("error")
        # Escaparate (0.10.49): resumen textual con las cifras exactas
        # del gráfico (o de la tabla si no hay gráfico), procedencia
        # en llano con proyecto y comparación con el mes anterior
        # solo contra la copia fija real de ese mes.
        proyecto = self.repo.obtener_proyecto(proyecto_id)
        nombre_proyecto = proyecto.nombre if proyecto else ""
        nombre_salida = self._nombre_visible_salida(proyecto_id, salida) if salida else ""
        pares: list[tuple[str, Any]] = []
        if grafico:
            pares = [
                (str(dato.get("etiqueta")), dato.get("valor"))
                for dato in grafico.get("datos") or []
            ]
        elif tabla_dict["columnas"] and len(tabla_dict["columnas"]) >= 2:
            columna_etiqueta = tabla_dict["columnas"][0]["nombre"]
            columna_valor_tabla = tabla_dict["columnas"][1]["nombre"]
            pares = [
                (str(fila.get(columna_etiqueta)), fila.get(columna_valor_tabla))
                for fila in tabla_dict["filas"]
                if isinstance(fila.get(columna_valor_tabla), int | float)
                and not isinstance(fila.get(columna_valor_tabla), bool)
            ]
        resumen_texto = _resumen_textual_pares(pares)
        medida_nombre = NOMBRES_MEDIDA.get(
            informe.medida, NOMBRES_MEDIDA_EXTRA.get(informe.medida, informe.medida)
        )
        if informe.tipo == "estadistica":
            cifra = f"el resumen de «{informe.campo_medida}»"
        elif informe.tipo == "r":
            cifra = f"la mediana de «{informe.campo_medida}»"
        elif total is not None and informe.medida in ("contar", "sumar"):
            cifra = (
                "las filas contadas"
                if informe.medida == "contar"
                else f"el total de «{informe.campo_medida}»"
            )
        else:
            cifra = f"{medida_nombre.lower()} de «{informe.campo_medida}»"
        comparacion = None
        if pares or total is not None:
            columna_valor = (
                grafico.get("columna")
                if grafico
                else (tabla_dict["columnas"][-1]["nombre"] if tabla_dict["columnas"] else None)
            )
            # El total solo es la suma de los grupos al contar o sumar;
            # en media, mediana o porcentaje el total general se
            # recalcula sobre todas las filas y sumando los grupos de
            # la copia daría otra cifra: ahí se compara grupo a grupo.
            comparacion = self._comparacion_mes_anterior(
                informe.id,
                pares_actuales=pares,
                columnas_etiqueta=(
                    [tabla_dict["columnas"][0]["nombre"]]
                    if informe.tipo == "estadistica" and tabla_dict["columnas"]
                    else list(informe.agrupar)
                ),
                columna_valor=columna_valor,
                cifra=cifra,
                total_actual=(
                    float(total)
                    if total is not None and informe.medida in ("contar", "sumar")
                    else None
                ),
            )
        return {
            "estado_datos": estado_datos,
            "resumen_texto": resumen_texto,
            "comparacion_mes_anterior": comparacion,
            "procedencia_texto": (
                f"Viene de tu salida «{_nombre_comprensible(nombre_salida)}» "
                f"del proyecto «{nombre_proyecto}»."
                if nombre_salida
                else f"Del proyecto «{nombre_proyecto}»."
            ),
            "roto": estado_datos["codigo"] == "informe_roto",
            "ejecutado_en": estado_datos.get("ejecutado_en"),
            "id": informe.id,
            "nombre": informe.nombre,
            "tipo": informe.tipo,
            "tipo_nombre": NOMBRES_TIPO_INFORME[informe.tipo],
            "salida_id": informe.salida_id,
            "salida_nombre": (self._nombre_visible_salida(proyecto_id, salida) if salida else ""),
            "agrupar": list(informe.agrupar),
            "medida": informe.medida,
            "medida_nombre": NOMBRES_MEDIDA.get(
                informe.medida, NOMBRES_MEDIDA_EXTRA.get(informe.medida, informe.medida)
            ),
            "campo_medida": informe.campo_medida,
            "campo_base": informe.parametros.get("campo_base") or None,
            "tabla": tabla_dict,
            "grafico": grafico,
            "total": total,
            "filas_entrada": filas_entrada,
            "filas_error": filas_error,
            "avisos": avisos,
            "aviso": " ".join(avisos) if avisos else None,
            "copias": [
                {
                    "id": copia.id,
                    "fecha": copia.fecha.isoformat(),
                    "destino": copia.destino,
                    "formato": copia.formato,
                }
                for copia in self.repo.listar_copias(informe.id)
            ],
        }

    @staticmethod
    def _grafico_informe(informe: Informe, tabla: Tabla) -> dict | None:
        """Datos del gráfico de barras que acompaña a la tabla del informe.

        Args:
            informe: informe calculado.
            tabla: tabla agrupada resultante.

        Returns:
            Dict {tipo, columna, datos} si la medida es numérica y hay
            grupos; ``None`` si el gráfico no aportaría (primer/último
            valor de texto, fechas o informe vacío). La tabla sigue siendo
            la fuente exacta de los números.
        """
        if not tabla.filas or not tabla.columnas:
            return None
        if informe.tipo == "estadistica":
            # Conceptos distintos en una misma columna: un gráfico de
            # barras mezclaría peras con manzanas; la tabla manda.
            return None
        # En el análisis con R se grafica la mediana por grupo (segunda
        # columna), no los atípicos de la última.
        columna_medida = tabla.columnas[1] if informe.tipo == "r" else tabla.columnas[-1]
        if columna_medida.tipo not in ("entero", "numero", "porcentaje", "duracion"):
            return None
        datos = []
        for fila in tabla.filas:
            valor = fila.get(columna_medida.nombre)
            if valor is not None and (
                isinstance(valor, bool) or not isinstance(valor, int | float)
            ):
                return None
            etiqueta = " · ".join(
                "sin valor"
                if fila.get(campo) is None or str(fila.get(campo)).strip() == ""
                else str(fila.get(campo))
                for campo in informe.agrupar
            )
            datos.append({"etiqueta": etiqueta, "valor": valor})
        return {
            "tipo": "barras",
            "columna": columna_medida.nombre,
            "tipo_columna": columna_medida.tipo,
            "datos": datos,
        }

    def _validar_definicion_informe(
        self,
        proyecto_id: str,
        nombre: str,
        salida_id: str,
        agrupar: list[str],
        medida: str,
        campo_medida: str | None = None,
        tipo: str = "informe",
        campo_base: str | None = None,
    ) -> tuple[Salida, str, tuple[str, ...], str | None, str, str | None]:
        """Valida nombre, salida, agrupación y medida de un elemento.

        Args:
            proyecto_id: id del proyecto.
            nombre: nombre visible del elemento.
            salida_id: salida de la que salen los datos.
            agrupar: campos de agrupación según el tipo (uno o más en
                informe, el campo de grupo en R, ninguno en estadística).
            medida: una de las medidas en informe; en estadística y
                R la fija el tipo y se ignora la recibida.
            campo_medida: campo medido; vacío solo al contar filas.
            tipo: ``informe``, ``estadistica`` o ``r``.
            campo_base: columna denominador, solo en «porcentaje».

        Returns:
            Tupla (salida, nombre limpio, campos de agrupación, campo de
            medida ya normalizado, medida final, campo base).

        Raises:
            ValueError: si algo no encaja, con el motivo en lenguaje llano.
        """
        salida = self._salida_o_error(proyecto_id, salida_id)
        nombre_visible = self._nombre_visible_salida(proyecto_id, salida)
        nombre_limpio = (nombre or "").strip()
        if not nombre_limpio:
            raise ValueError("Pon un nombre al informe para poder añadirlo.")
        if tipo == "pieza":
            raise ValueError(
                "Una tarjeta del banco no se crea desde aquí: construye "
                "la pieza en Salida y pulsa «Enviar a dashboard»."
            )
        if tipo not in TIPOS_INFORME:
            raise ValueError("El tipo de elemento debe ser «informe», «estadistica» o «r».")
        esquema = {columna.nombre: columna.tipo for columna in salida.esquema}
        if not esquema:
            # Sin ejecutar aún, el esquema sale de la muestra de
            # preparación: crear el informe no ejecuta la transformación.
            muestra = self._ejecutar_muestra(proyecto_id, hasta_nodo_id=salida.nodo_id).get(
                salida.nodo_id
            )
            esquema = {
                columna.nombre: columna.tipo
                for columna in (muestra.tabla.columnas if muestra else ())
            }
        if tipo in ("estadistica", "r"):
            salida_v, nombre_v, campos_v, campo_v, medida_v = (
                self._validar_definicion_estadistica_r(
                    salida,
                    nombre_limpio,
                    agrupar,
                    campo_medida,
                    tipo,
                    esquema,
                    nombre_visible,
                )
            )
            return salida_v, nombre_v, campos_v, campo_v, medida_v, None
        campos = tuple(campo for campo in (agrupar or []) if campo)
        if not campos:
            raise ValueError(
                "Elige al menos un campo para agrupar el informe; "
                "puedes elegir dos o más, sin máximo."
            )
        if len(set(campos)) != len(campos):
            raise ValueError("Los campos de agrupación no se pueden repetir.")
        for campo in campos:
            if campo not in esquema:
                raise ValueError(
                    f"El campo «{campo}» no está en la salida «{nombre_visible}». "
                    "Elige una columna de la salida."
                )
        if medida not in MEDIDAS_INFORME:
            lista = ", ".join(NOMBRES_MEDIDA[item].lower() for item in MEDIDAS_INFORME)
            raise ValueError(f"La medida del informe debe ser una de estas: {lista}.")
        if medida == "contar":
            return salida, nombre_limpio, campos, None, medida, None
        if not campo_medida:
            raise ValueError("Elige el campo que quieres medir en el informe.")
        if campo_medida not in esquema:
            raise ValueError(
                f"El campo «{campo_medida}» no está en la salida «{nombre_visible}». "
                "Elige una columna de la salida."
            )
        if medida in MEDIDAS_NUMERICAS and esquema[campo_medida] not in (
            "entero",
            "numero",
            "porcentaje",
            "duracion",
        ):
            verbo = {
                "sumar": "sumar",
                "media": "sacar la media de",
                "mediana": "sacar la mediana de",
                "percentil_25": "sacar el percentil 25 de",
                "percentil_75": "sacar el percentil 75 de",
                "percentil_90": "sacar el percentil 90 de",
                "media_ponderada": "sacar la media ponderada de",
                "porcentaje": "calcular el porcentaje de",
                "porcentaje_total": "calcular el porcentaje de",
            }[medida]
            raise ValueError(
                f"«{campo_medida}» es de tipo {nombre_visible_tipo(esquema[campo_medida])} "
                f"y no se puede {verbo}. Elige una columna de números "
                "o cambia su tipo en el lienzo."
            )
        base_final: str | None = None
        if medida in ("porcentaje", "media_ponderada"):
            if not campo_base:
                raise ValueError(
                    "Elige la columna respecto a la que quieres el "
                    "porcentaje: por ejemplo, coste como % de ventas."
                    if medida == "porcentaje"
                    else "Elige la columna que hace de peso en la media "
                    "ponderada: por ejemplo, precio medio según las "
                    "unidades vendidas."
                )
            if campo_base not in esquema:
                raise ValueError(
                    f"El campo «{campo_base}» no está en la salida "
                    f"«{nombre_visible}». Elige una columna de la salida."
                )
            if esquema[campo_base] not in ("entero", "numero", "porcentaje", "duracion"):
                raise ValueError(
                    f"«{campo_base}» es de tipo "
                    f"{nombre_visible_tipo(esquema[campo_base])} y no puede "
                    + (
                        "ser el denominador del porcentaje"
                        if medida == "porcentaje"
                        else "hacer de peso en la media ponderada"
                    )
                    + ". Elige una columna de números o cambia su tipo "
                    "en el lienzo."
                )
            base_final = campo_base
        return salida, nombre_limpio, campos, campo_medida, medida, base_final

    @staticmethod
    def _validar_definicion_estadistica_r(
        salida: Salida,
        nombre_limpio: str,
        agrupar: list[str],
        campo_medida: str | None,
        tipo: str,
        esquema: dict[str, str],
        nombre_visible: str,
    ) -> tuple[Salida, str, tuple[str, ...], str | None, str]:
        """Valida un resumen estadístico o un análisis con R.

        Args:
            salida: salida de la que salen los datos.
            nombre_limpio: nombre visible ya limpio.
            agrupar: en R, el campo de grupo; en estadística se ignora.
            campo_medida: columna numérica a resumir.
            tipo: ``estadistica`` o ``r``.
            esquema: columnas de la salida con su tipo.
            nombre_visible: nombre con el que se presenta la salida.

        Returns:
            Tupla (salida, nombre, campos, campo, medida final).

        Raises:
            ValueError: si falta el grupo, el campo no está o no es
                numérico, con el motivo en lenguaje llano.
        """
        campos: tuple[str, ...] = ()
        if tipo == "r":
            elegidos = tuple(campo for campo in (agrupar or []) if campo)
            if len(elegidos) != 1:
                raise ValueError(
                    "Elige el campo por el que quieres agrupar el análisis "
                    "con R: uno solo, por ejemplo el canal."
                )
            if elegidos[0] not in esquema:
                raise ValueError(
                    f"El campo «{elegidos[0]}» no está en la salida "
                    f"«{nombre_visible}». Elige una columna de la salida."
                )
            campos = elegidos
        if not campo_medida:
            raise ValueError("Elige la columna numérica que quieres resumir.")
        if campo_medida not in esquema:
            raise ValueError(
                f"El campo «{campo_medida}» no está en la salida «{nombre_visible}». "
                "Elige una columna de la salida."
            )
        if esquema[campo_medida] not in ("entero", "numero", "porcentaje", "duracion"):
            accion = "resumir estadísticamente" if tipo == "estadistica" else "analizar con R"
            raise ValueError(
                f"«{campo_medida}» es de tipo {nombre_visible_tipo(esquema[campo_medida])} "
                f"y no se puede {accion}. Elige una columna de números "
                "o cambia su tipo en el lienzo."
            )
        medida = "resumen" if tipo == "estadistica" else "analisis_r"
        return salida, nombre_limpio, campos, campo_medida, medida

    @_con_cerrojo
    def crear_informe(
        self,
        proyecto_id: str,
        nombre: str,
        salida_id: str,
        agrupar: list[str],
        medida: str,
        campo_medida: str | None = None,
        tipo: str = "informe",
        campo_base: str | None = None,
    ) -> dict:
        """Añade un elemento al dashboard sobre una salida.

        Args:
            proyecto_id: id del proyecto.
            nombre: nombre visible del elemento.
            salida_id: salida de la que salen los datos.
            agrupar: campos de agrupación según el tipo.
            medida: una de las medidas en informe; en estadística y
                R la fija el tipo.
            campo_medida: campo medido; vacío solo al contar filas.
            tipo: ``informe``, ``estadistica`` (resumen en Python, sin R)
                o ``r`` (análisis con R en tiempo de ejecución).

        Returns:
            Detalle del elemento con su tabla ya calculada. Si es de R y
            R falta, el detalle lleva el aviso y el resto sigue igual.

        Raises:
            ValueError: si la salida no existe, el nombre viene vacío, los
                campos no están en el esquema o la medida no vale.
        """
        self._proyecto_o_error(proyecto_id)
        (
            _salida,
            nombre_limpio,
            campos,
            campo,
            medida_final,
            base_final,
        ) = self._validar_definicion_informe(
            proyecto_id, nombre, salida_id, agrupar, medida, campo_medida, tipo, campo_base
        )
        informe = Informe(
            id=_nuevo_id(),
            proyecto_id=proyecto_id,
            salida_id=salida_id,
            nombre=nombre_limpio,
            agrupar=campos,
            medida=medida_final,
            campo_medida=campo,
            creado_en=self._ahora(),
            tipo=tipo,
            parametros={"campo_base": base_final} if base_final else {},
        )
        self.repo.guardar_informe(informe)
        self.repo.registrar_actividad(
            proyecto_id,
            f"{NOMBRES_TIPO_INFORME[tipo]} «{nombre_limpio}» añadido al dashboard.",
            self._ahora(),
        )
        return self._detalle_informe(proyecto_id, informe)

    @_con_cerrojo
    def editar_informe(
        self,
        proyecto_id: str,
        informe_id: str,
        nombre: str,
        salida_id: str,
        agrupar: list[str],
        medida: str,
        campo_medida: str | None = None,
        tipo: str = "informe",
        campo_base: str | None = None,
    ) -> dict:
        """Edita un elemento del dashboard conservando id y copias.

        Args:
            proyecto_id: id del proyecto.
            informe_id: id del elemento a editar.
            nombre: nombre visible nuevo.
            salida_id: salida de la que saldrán los datos.
            agrupar: campos de agrupación según el tipo.
            medida: una de las medidas en informe; en estadística y
                R la fija el tipo.
            campo_medida: campo medido; vacío solo al contar filas.
            tipo: ``informe``, ``estadistica`` o ``r``.

        Returns:
            Detalle del elemento ya recalculado.

        Raises:
            ValueError: si el elemento o la salida no existen o la nueva
                definición no encaja con el esquema.
        """
        anterior = self._informe_o_error(proyecto_id, informe_id)
        if anterior.tipo == "pieza":
            # La tarjeta del banco solo cambia de título desde aquí;
            # su contenido manda la pieza, que se edita en Salida.
            nombre_limpio = " ".join(str(nombre or "").split())[:200]
            if not nombre_limpio:
                raise ValueError("Pon un título a la tarjeta para poder guardarla.")
            tarjeta = Informe(
                id=anterior.id,
                proyecto_id=proyecto_id,
                salida_id=None,
                nombre=nombre_limpio,
                agrupar=(),
                medida="pieza",
                campo_medida=None,
                creado_en=anterior.creado_en,
                tipo="pieza",
                parametros=dict(anterior.parametros),
                pieza_id=anterior.pieza_id,
            )
            self.repo.guardar_informe(tarjeta)
            self.repo.registrar_actividad(
                proyecto_id,
                f"Tarjeta del banco renombrada a «{nombre_limpio}».",
                self._ahora(),
            )
            return self._detalle_tarjeta_pieza(proyecto_id, tarjeta)
        (
            _salida,
            nombre_limpio,
            campos,
            campo,
            medida_final,
            base_final,
        ) = self._validar_definicion_informe(
            proyecto_id, nombre, salida_id, agrupar, medida, campo_medida, tipo, campo_base
        )
        parametros = dict(anterior.parametros)
        if base_final:
            parametros["campo_base"] = base_final
        else:
            parametros.pop("campo_base", None)
        informe = Informe(
            id=anterior.id,
            proyecto_id=proyecto_id,
            salida_id=salida_id,
            nombre=nombre_limpio,
            agrupar=campos,
            medida=medida_final,
            campo_medida=campo,
            creado_en=anterior.creado_en,
            tipo=tipo,
            parametros=parametros,
        )
        self.repo.guardar_informe(informe)
        self.repo.registrar_actividad(
            proyecto_id,
            f"{NOMBRES_TIPO_INFORME[tipo]} «{nombre_limpio}» editado.",
            self._ahora(),
        )
        return self._detalle_informe(proyecto_id, informe)

    @_con_cerrojo
    def borrar_informe(self, proyecto_id: str, informe_id: str) -> None:
        """Quita un informe del dashboard conservando el registro de copias.

        Args:
            proyecto_id: id del proyecto.
            informe_id: id del informe.

        Raises:
            ValueError: si el informe no existe en ese proyecto.
        """
        informe = self._informe_o_error(proyecto_id, informe_id)
        self.repo.borrar_informe(informe_id)
        # Quitar la tarjeta no borra la pieza: sigue en el banco y se
        # puede volver a enviar cuando se quiera.
        texto = (
            f"Tarjeta «{informe.nombre}» quitada del dashboard; la "
            "pieza sigue en el banco de construcción."
            if informe.tipo == "pieza"
            else f"Informe «{informe.nombre}» eliminado."
        )
        self.repo.registrar_actividad(proyecto_id, texto, self._ahora())

    def _exportar_copia_tarjeta_pieza(
        self,
        proyecto_id: str,
        informe: Informe,
        formato: str,
        confirmar_antiguo: bool,
    ) -> tuple[bytes, str, str]:
        """Copia congelada de una tarjeta del banco, con procedencia.

        Congela la tabla entera de la pieza tal cual está ahora (en un
        gráfico, su tabla exacta; en un texto, su texto), con la
        pieza de la que viene y la fecha de los datos en el PDF. Si la
        pieza está desactualizada solo se congela lo antiguo
        confirmándolo sabiendo su fecha; sin origen, sin configurar o
        en error no hay copia que congelar. Comparar sin R congela sus
        descriptivos con el aviso de que no hay contraste.
        """
        calculo = self._calculo_tarjeta_pieza(proyecto_id, informe)
        codigo = calculo["estado_datos"]["codigo"]
        if codigo == "desactualizada" and not confirmar_antiguo:
            raise ValueError(
                "La tarjeta se calcula sobre un resultado anterior con "
                "cambios sin ejecutar: vuelve al banco en Salida, "
                "ejecuta la pieza para congelar lo nuevo, o confirma "
                "que quieres congelar el resultado anterior con su fecha."
            )
        if codigo not in ("actual", "desactualizada") and not calculo["sin_contraste_r"]:
            raise ValueError(
                calculo["avisos"][0]
                if calculo["avisos"]
                else "Esta tarjeta no tiene cifras que congelar ahora mismo."
            )
        tabla = calculo["tabla"]
        ahora = self._ahora()
        procedencia = calculo["procedencia"]
        copia = CopiaInforme(
            id=_nuevo_id(),
            informe_id=informe.id,
            fecha=ahora,
            destino=f"archivo {formato.upper()}",
            formato=formato,
            proyecto_id=proyecto_id,
            informe_nombre=informe.nombre,
        )
        try:
            if formato == "pdf":
                ejecutado_en = calculo["estado_datos"].get("ejecutado_en")
                fecha_datos = (
                    datetime.fromisoformat(ejecutado_en)
                    .astimezone(ZoneInfo("Europe/Madrid"))
                    .strftime("%d/%m/%Y a las %H:%M")
                    if ejecutado_en
                    else "sin fecha de ejecución"
                )
                proyecto_pdf = self.repo.obtener_proyecto(proyecto_id)
                origen = [
                    "Origen de estas cifras: pieza "
                    f"«{_nombre_comprensible(procedencia['pieza_nombre'])}» "
                    f"({procedencia['pieza_titulo']}) del banco de "
                    "construcción en Salida, en tu proyecto "
                    f"«{proyecto_pdf.nombre if proyecto_pdf else ''}», "
                    f"datos del {fecha_datos}.",
                    "Fecha de esta copia fija de hoy: "
                    + ahora.astimezone(ZoneInfo("Europe/Madrid")).strftime("%d/%m/%Y a las %H:%M")
                    + ". La tarjeta en la aplicación sigue siendo dinámica.",
                ]
                if calculo["antiguo"]:
                    origen.append(
                        "Aviso: al congelar, la pieza estaba "
                        "desactualizada; estas cifras son de su último "
                        "resultado guardado, con su fecha arriba."
                    )
                if calculo["sin_contraste_r"]:
                    origen.append(
                        "Aviso: sin R no hay contraste; se congelan "
                        "los descriptivos y los supuestos comprobados, "
                        "sin intervalo ni valores p. R es una "
                        "dependencia externa guiada, no incluida: en "
                        "la aplicación, cada aviso de que falta R "
                        "lleva el enlace oficial de CRAN para descargar "
                        "la última versión de R y el botón «Comprobar R»."
                    )
                origen.extend(calculo["supuestos"])
                origen.extend(f"Aviso: {aviso}" for aviso in calculo.get("avisos", []))
                contenido = escribir_pdf(
                    tabla, titulo=informe.nombre, origen=tuple(origen), total=None
                )
            else:
                contenido = _ESCRITORES[formato](tabla)
        except ValueError:
            raise
        except Exception:
            raise ValueError(
                "No se ha podido generar el archivo de la copia: algún "
                "valor de la tarjeta es demasiado grande para ese formato. "
                "Prueba con CSV o revisa los datos."
            ) from None
        self.repo.guardar_copia(copia, [dict(fila) for fila in tabla.filas])
        self.repo.registrar_actividad(
            proyecto_id,
            f"Copia de la tarjeta «{informe.nombre}» exportada como {copia.destino}.",
            ahora,
        )
        return (contenido, _nombre_copia_congelada(informe.nombre, formato, ahora), _MIMES[formato])

    def exportar_copia_informe(
        self,
        proyecto_id: str,
        informe_id: str,
        formato: str,
        *,
        confirmar_antiguo: bool = False,
    ) -> tuple[bytes, str, str]:
        """Exporta una copia congelada del informe a archivo.

        La tabla se calcula en este momento y queda guardada tal cual, con
        fecha y destino, aunque después cambien los datos o se edite el
        informe. El dashboard sigue dinámico.

        Args:
            proyecto_id: id del proyecto.
            informe_id: id del informe.
            formato: pdf o cualquiera de los de datos (csv, xlsx, ods,
                json, xml, tsv, jsonl, yaml, html, sqlite, avro,
                parquet, feather, orc). El PDF es la
                copia para entregar, con el origen de las cifras.
            confirmar_antiguo: ``True`` solo si se aceptó congelar el
                resultado anterior sabiendo su fecha.

        Returns:
            Tupla (bytes, nombre de archivo, tipo MIME).

        Raises:
            ValueError: si el informe no existe, está roto o el formato
                no se admite.
        """
        informe = self._informe_o_error(proyecto_id, informe_id)
        formato = (formato or "").lower()
        if formato not in _ESCRITORES and formato != "pdf":
            raise ValueError(
                f"La copia del informe se puede exportar como PDF o como {_FORMATOS_SALIDA}."
            )
        if informe.tipo == "pieza":
            return self._exportar_copia_tarjeta_pieza(
                proyecto_id, informe, formato, confirmar_antiguo
            )
        calculo = self._calculo_informe(proyecto_id, informe)
        if calculo["estado_datos"]["codigo"] != "actual" and not confirmar_antiguo:
            raise ValueError(
                "El informe se calcula sobre un resultado anterior con "
                "cambios sin ejecutar: ejecuta la transformación para "
                "congelar lo nuevo, o confirma que quieres congelar el "
                "resultado anterior con su fecha."
            )
        tabla = calculo["tabla"]
        ahora = self._ahora()
        salida = self._salida_o_error(proyecto_id, informe.salida_id or "")
        nombre_visible = self._nombre_visible_salida(proyecto_id, salida)
        guardado, _vigencia = self._guardado_y_vigencia(proyecto_id, salida.nodo_id)
        diferencia = (
            _diferencia_esquema(tuple(salida.esquema), tuple(guardado.columnas))
            if guardado is not None
            else None
        )
        copia = CopiaInforme(
            id=_nuevo_id(),
            informe_id=informe.id,
            fecha=ahora,
            destino=f"archivo {formato.upper()}",
            formato=formato,
            proyecto_id=proyecto_id,
            informe_nombre=informe.nombre,
        )
        # Primero los bytes: si el escritor falla, no queda copia
        # registrada de una exportación que no ocurrió.
        try:
            if formato == "pdf":
                ejecutado_en = calculo["estado_datos"].get("ejecutado_en")
                fecha_datos = (
                    datetime.fromisoformat(ejecutado_en)
                    .astimezone(ZoneInfo("Europe/Madrid"))
                    .strftime("%d/%m/%Y a las %H:%M")
                    if ejecutado_en
                    else "sin fecha de ejecución"
                )
                proyecto_pdf = self.repo.obtener_proyecto(proyecto_id)
                origen = [
                    "Origen de estas cifras: tu salida "
                    f"«{_nombre_comprensible(nombre_visible)}» del proyecto "
                    f"«{proyecto_pdf.nombre if proyecto_pdf else ''}», "
                    f"ejecución del {fecha_datos}.",
                    "Fecha de esta copia fija de hoy: "
                    + ahora.astimezone(ZoneInfo("Europe/Madrid")).strftime("%d/%m/%Y a las %H:%M")
                    + ". El informe en la aplicación sigue siendo dinámico.",
                    f"Resume {calculo['filas_entrada']} "
                    f"{_plural(calculo['filas_entrada'], 'fila', 'filas')} "
                    "de la salida.",
                ]
                if calculo["estado_datos"]["codigo"] != "actual":
                    origen.append(
                        "Aviso: al congelar había cambios sin ejecutar; "
                        "estas cifras son del resultado anterior, con su "
                        "fecha arriba."
                    )
                if diferencia:
                    origen.append(diferencia)
                # Los avisos del cálculo viajan en la copia: quien la
                # recibe ve también lo que la app avisó (grupo sin
                # denominador, ausentes…), no solo las cifras.
                origen.extend(f"Aviso: {aviso}" for aviso in calculo.get("avisos", []))
                contenido = escribir_pdf(
                    tabla, titulo=informe.nombre, origen=tuple(origen), total=calculo["total"]
                )
            else:
                contenido = _ESCRITORES[formato](tabla)
        except ValueError:
            raise  # error llano del escritor (p. ej. falta el extra parquet)
        except Exception:
            raise ValueError(
                "No se ha podido generar el archivo de la copia: algún "
                "valor del informe es demasiado grande para ese formato. "
                "Prueba con CSV o revisa los datos."
            ) from None
        self.repo.guardar_copia(copia, [dict(fila) for fila in tabla.filas])
        self.repo.registrar_actividad(
            proyecto_id,
            f"Copia del informe «{informe.nombre}» exportada como {copia.destino}."
            + (f" {diferencia}" if diferencia else ""),
            ahora,
        )
        return (contenido, _nombre_copia_congelada(informe.nombre, formato, ahora), _MIMES[formato])

    def probar_copia_informe_bd(self, proyecto_id: str, informe_id: str, datos: dict) -> dict:
        """Prueba la conexión destino de una copia, sin escribir nada.

        Args:
            proyecto_id: id del proyecto.
            informe_id: id del informe.
            datos: {tipo, servidor, puerto, base_datos, usuario,
                contrasena}; la contraseña solo se usa para conectar.

        Returns:
            Dict {ok, mensaje, tablas} con las tablas destino existentes.

        Raises:
            ValueError: si el informe no existe o no se puede conectar,
                con el motivo en lenguaje llano y sin la contraseña.
        """
        self._informe_o_error(proyecto_id, informe_id)
        try:
            return self.probar_base_datos(self._conexion_exportacion(datos))
        except ValueError as exc:
            raise ValueError(
                bases_datos.quitar_contrasena(str(exc), datos.get("contrasena"))
            ) from exc

    def exportar_copia_informe_bd(self, proyecto_id: str, informe_id: str, datos: dict) -> dict:
        """Congela una copia del informe escribiéndola en una base de datos.

        Reutiliza la exportación a BD de la salida: si la tabla destino no
        existe se crea con las columnas del informe; si existe, se insertan
        las filas o se actualizan por la clave elegida. Solo si la
        escritura termina bien se registra la copia congelada, con fecha y
        destino. La contraseña nunca se guarda ni se devuelve.

        Args:
            proyecto_id: id del proyecto.
            informe_id: id del informe.
            datos: conexión {tipo, servidor, puerto, base_datos, usuario,
                contrasena} más {tabla_destino, modo, clave}.

        Returns:
            Dict {insertadas, actualizadas, tabla, mensaje, copia} con el
            conteo exacto y la copia registrada.

        Raises:
            ValueError: si el informe no existe, el modo o la clave no
                valen, falta la tabla destino o la escritura falla, con el
                motivo en lenguaje llano y sin la contraseña.
        """
        direccion_fijada = self._validar_bd_en_servidor(datos)
        informe = self._informe_o_error(proyecto_id, informe_id)
        modo = datos.get("modo") or ""
        if modo not in ("insertar", "actualizar"):
            raise ValueError("Elige si quieres insertar las filas o actualizar por clave.")
        tabla_destino = str(datos.get("tabla_destino") or "").strip()
        if not tabla_destino:
            raise ValueError("Pon el nombre de la tabla de destino: una de la lista o una nueva.")
        clave_cruda = datos.get("clave") or []
        if not isinstance(clave_cruda, list) or not all(
            isinstance(columna, str) for columna in clave_cruda
        ):
            raise ValueError("La clave debe ser una lista de columnas del informe.")
        clave = [columna for columna in clave_cruda if columna]
        # En base de datos solo entra lo al día, igual que en Salida.
        if informe.tipo == "pieza":
            calculo_pieza = self._calculo_tarjeta_pieza(proyecto_id, informe)
            if (
                calculo_pieza["estado_datos"]["codigo"] != "actual"
                and not (calculo_pieza["sin_contraste_r"])
            ):
                raise ValueError(
                    calculo_pieza["avisos"][0]
                    if calculo_pieza["avisos"]
                    else "Esta tarjeta no está al día: vuelve al banco en "
                    "Salida y ejecuta la pieza antes de congelarla en "
                    "una base de datos."
                )
            tabla = calculo_pieza["tabla"]
        else:
            salida_informe = self._salida_o_error(proyecto_id, informe.salida_id or "")
            self._exigir_salida_al_dia(proyecto_id, salida_informe)
            tabla = self._calculo_informe(proyecto_id, informe)["tabla"]
        nombres = tabla.nombres()
        if modo == "actualizar":
            if not clave:
                raise ValueError(
                    "Para actualizar, elige al menos una columna como clave: "
                    "es la que dice qué fila de destino corresponde a cada "
                    "fila del informe."
                )
            for columna_clave in clave:
                if columna_clave not in nombres:
                    raise ValueError(
                        f"La clave «{columna_clave}» no está en el informe "
                        f"«{informe.nombre}». Elige columnas de su tabla."
                    )
        try:
            resultado = bases_datos.escribir_tabla_bd(
                self._conexion_exportacion(datos, direccion_fijada),
                tabla_destino,
                _columnas_a_dicts(tabla.columnas),
                [dict(fila) for fila in tabla.filas],
                modo,
                clave,
            )
        except ValueError as exc:
            raise ValueError(
                bases_datos.quitar_contrasena(str(exc), datos.get("contrasena"))
            ) from exc
        insertadas = resultado["insertadas"]
        actualizadas = resultado["actualizadas"]
        mensaje = (
            f"{'Insertada' if insertadas == 1 else 'Insertadas'} {insertadas} "
            f"{_plural(insertadas, 'fila', 'filas')}, "
            f"{'actualizada' if actualizadas == 1 else 'actualizadas'} {actualizadas} "
            f"en «{tabla_destino}»."
        )
        tipo = bases_datos.tipo_bd(datos.get("tipo") or "")
        ahora = self._ahora()
        copia = CopiaInforme(
            id=_nuevo_id(),
            informe_id=informe.id,
            fecha=ahora,
            destino=f"base de datos {tipo['nombre']} · tabla «{tabla_destino}»",
            formato="base_datos",
            proyecto_id=proyecto_id,
            informe_nombre=informe.nombre,
        )
        self.repo.guardar_copia(copia, [dict(fila) for fila in tabla.filas])
        self.repo.registrar_actividad(
            proyecto_id,
            f"Copia fija de hoy del informe «{informe.nombre}» "
            f"guardada en {copia.destino}: {mensaje}",
            ahora,
        )
        return {
            "insertadas": insertadas,
            "actualizadas": actualizadas,
            "tabla": tabla_destino,
            "mensaje": mensaje,
            "copia": {
                "id": copia.id,
                "fecha": copia.fecha.isoformat(),
                "destino": copia.destino,
                "formato": copia.formato,
            },
        }

    # -- Dashboard ----------------------------------------------------------

    # -- Banco de construcción de resultados (0.10.42) -------------------
    # Lienzo de piezas justo debajo de las salidas en la etapa Salida
    # (propuesta A aprobada por Angel): el banco construye paso a paso y
    # la sección Informes presenta lo que la persona envía con «Enviar
    # a dashboard» (0.10.43), una tarjeta vinculada por pieza. Grafo
    # propio con puertos tipados, cálculo en servidor,
    # resultado vivo en las piezas baratas y ejecución por pasos en la
    # cara (comparar grupos con R). Sin salidas, estado vacío en llano:
    # la app arranca vacía y aquí no se precarga nada.

    _ETIQUETAS_ESTADO_BANCO = {
        "sin_configurar": "Sin configurar",
        "al_dia": "Al día",
        "desactualizada": "Desactualizada",
        "error": "Error",
    }

    # R ausente no es un error que impida seguir (0.10.48): la pieza
    # comparar queda «en espera» en ámbar, con una frase y dos salidas;
    # el código interno sigue siendo error para aptitud y bloqueos, y
    # el resultado descriptivo sigue enviable sin contraste ni p.
    _FRASE_ESPERA_R = (
        "En espera: falta R (R no encontrado en este equipo); los "
        "descriptivos ya están y el resto funciona perfecto sin R; "
        "descarga la última versión de R desde el enlace oficial de "
        "CRAN de este aviso, instálala y pulsa «Comprobar R»."
    )

    @classmethod
    def _estado_banco_dict(cls, pieza: PiezaBanco, estado: dict) -> dict:
        """Estado presentado de una pieza, con la espera de R en ámbar.

        Args:
            pieza: pieza del banco.
            estado: estado evaluado (código, motivo y resultado).

        Returns:
            Dict {codigo, etiqueta, motivo, espera_r}: si comparar
            grupos solo falla por falta de R, etiqueta «En espera:
            falta R», motivo de una frase y ``espera_r`` verdadero.
        """
        resultado = estado.get("resultado") or {}
        espera_r = bool(estado["codigo"] == "error" and resultado.get("espera_r"))
        estado_resultado = str(resultado.get("estado") or "")
        etiqueta = cls._ETIQUETAS_ESTADO_BANCO[estado["codigo"]]
        if espera_r:
            etiqueta = "En espera: falta R"
        elif estado_resultado == "no_disponible_hasta_fijar":
            etiqueta = "No disponible hasta fijar el paquete"
        elif estado_resultado == "comodin_declarado":
            etiqueta = "Comodín declarado: Mi código R"
        elif "cuarentena" in str(estado["motivo"]).lower():
            etiqueta = "Código importado en cuarentena"
        return {
            "codigo": estado["codigo"],
            "etiqueta": etiqueta,
            "motivo": cls._FRASE_ESPERA_R if espera_r else estado["motivo"],
            "espera_r": espera_r,
            "estado_resultado": estado_resultado,
        }

    def _contexto_elegir_banco(
        self, proyecto_id: str, pieza: PiezaBanco, salidas: list[Salida]
    ) -> tuple[dict, str]:
        """Contexto y huella de origen de una pieza «Elegir tabla».

        La huella de origen es la del resultado guardado de la salida:
        si la salida se vuelve a ejecutar con datos nuevos, la huella
        cambia y lo que cuelga de la pieza queda desactualizado (la
        pieza cara) o se recalcula en vivo (las baratas).
        """
        salida_id = str(pieza.parametros.get("salida_id") or "")
        salida = next((item for item in salidas if item.id == salida_id), None)
        if salida is None:
            return {"salida_inexistente": True}, f"sin-salida:{salida_id}"
        nombre_visible = self._nombre_visible_salida(proyecto_id, salida)
        guardado, vigencia = self._guardado_y_vigencia(proyecto_id, salida.nodo_id)
        tabla = None
        huella_origen = f"sin-ejecutar:{salida.id}"
        if guardado is not None:
            guardado_entero = (
                self.repo.resultado_por_huella(proyecto_id, salida.nodo_id, guardado.huella)
                or guardado
            )
            tabla = self._resultado_nodo_desde_guardado(guardado_entero).tabla
            huella_origen = guardado.huella
        contexto = {
            "tabla_salida": tabla,
            "nombre_salida": nombre_visible,
            "salida_desactualizada": vigencia["codigo"] in ("cambios_sin_ejecutar", "error"),
            # Fecha de la ejecución que produjo la tabla: la tarjeta
            # del dashboard la enseña y se actualiza al reejecutar.
            "fecha_salida": guardado.creado_en if guardado is not None else None,
        }
        return contexto, huella_origen

    def _evaluar_banco(self, proyecto_id: str, ejecutar_ids: set[str] | None = None) -> dict:
        """Evalúa el banco entero: estados, huellas y resultados vigentes.

        Las piezas baratas se calculan en vivo en orden topológico; la
        cara (comparar grupos) solo se calcula si está en
        ``ejecutar_ids`` y, si no, manda su resultado guardado cuando la
        huella coincide o queda desactualizada. Un error queda aislado
        a su pieza: las demás ramas siguen al día.
        """
        piezas, cables = self.repo.cargar_banco(proyecto_id)
        orden = banco_mod.validar_grafo(piezas, cables)
        por_id = {pieza.id: pieza for pieza in piezas}
        salidas = self.repo.listar_salidas(proyecto_id)
        guardados = {
            resultado.pieza_id: resultado
            for resultado in self.repo.listar_resultados_banco(proyecto_id)
        }
        estados: dict[str, dict] = {}
        a_guardar: list[ResultadoPiezaBanco] = []
        for pieza_id in orden:
            pieza = por_id[pieza_id]
            entradas_cables = [cable for cable in cables if cable.destino_id == pieza_id]
            huellas_entrada = [estados[cable.origen_id]["huella"] for cable in entradas_cables]
            contexto: dict[str, Any] = {"motor_r": self.motor_r}
            huella_origen = ""
            if pieza.tipo == "elegir_tabla":
                contexto, huella_origen = self._contexto_elegir_banco(proyecto_id, pieza, salidas)
            huella = banco_mod.huella_pieza(pieza, huellas_entrada, huella_origen)
            guardado = guardados.get(pieza_id)
            faltante = banco_mod.configuracion_faltante(pieza, cables)
            if pieza.tipo == "elegir_tabla" and contexto.get("salida_inexistente"):
                faltante = (
                    "La salida que elegiste ya no está en el proyecto. Elige otra de tus salidas."
                )
            # Fecha de los datos que enseña la pieza: la ejecución de
            # la salida de origen, heredada por las piezas vivas; la
            # cara manda la de su propia ejecución guardada.
            fechas_entrada = [
                estados[cable.origen_id].get("fecha_datos")
                for cable in entradas_cables
                if estados[cable.origen_id].get("fecha_datos") is not None
            ]
            estado: dict[str, Any] = {
                "pieza": pieza,
                "huella": huella,
                "guardado": guardado,
                "resultado": None,
                "codigo": "sin_configurar",
                "motivo": faltante or "",
                "fecha_datos": contexto.get("fecha_salida")
                or (max(fechas_entrada) if fechas_entrada else None),
            }
            if faltante:
                estados[pieza_id] = estado
                continue
            # Una pieza en espera de R ya calculó su tabla descriptiva
            # (conteos, residuos, serie): la pieza siguiente que recibe
            # tabla puede construir sobre ella sin R, con aviso. Lo que
            # no se puede es inventar su contraste.
            avisos_origen_espera: list[str] = []
            bloqueante = None
            for cable in entradas_cables:
                estado_origen = estados[cable.origen_id]
                if estado_origen["codigo"] == "al_dia":
                    continue
                resultado_origen = estado_origen["resultado"] or {}
                if (
                    cable.puerto_destino == "tabla"
                    and resultado_origen.get("espera_r")
                    and banco_mod.tabla_de_resultado(resultado_origen) is not None
                ):
                    avisos_origen_espera.append(
                        f"Viene de «{por_id[cable.origen_id].nombre}», en "
                        "espera de R: se usa su tabla ya calculada, sin "
                        "contraste inventado."
                    )
                    continue
                bloqueante = cable
                break
            if bloqueante is not None:
                origen = por_id[bloqueante.origen_id]
                codigo_origen = estados[bloqueante.origen_id]["codigo"]
                estado["codigo"] = (
                    "sin_configurar" if codigo_origen == "sin_configurar" else "desactualizada"
                )
                origen_dict = self._estado_banco_dict(origen, estados[bloqueante.origen_id])
                estado["motivo"] = (
                    f"Espera a «{origen.nombre}», en espera de R: sin "
                    "contraste hasta que R esté o sigas sin esa pieza."
                    if origen_dict["espera_r"]
                    else f"Espera a «{origen.nombre}», que está "
                    f"{self._ETIQUETAS_ESTADO_BANCO[codigo_origen].lower()}: "
                    + (estados[bloqueante.origen_id]["motivo"] or "revisa esa pieza.")
                )
                estados[pieza_id] = estado
                continue
            entradas = [
                {
                    "cable": cable,
                    "origen_id": cable.origen_id,
                    "resultado": estados[cable.origen_id]["resultado"],
                }
                for cable in entradas_cables
            ]
            if pieza.tipo == "elegir_tabla" and contexto.get("tabla_salida") is None:
                estado["codigo"] = "desactualizada"
                estado["motivo"] = (
                    f"La salida «{contexto.get('nombre_salida') or pieza.nombre}» "
                    "todavía no tiene resultado guardado: pulsa «▶ Ejecutar "
                    "transformación» en «3 · Trabajo» y vuelve aquí. El banco "
                    "trabaja sobre salidas ya ejecutadas, nunca sobre una muestra."
                )
                estados[pieza_id] = estado
                continue
            vivo = banco_mod.es_vivo(pieza, tipos=banco_mod.tipos_de_entradas(entradas))
            if vivo or (ejecutar_ids is not None and pieza_id in ejecutar_ids):
                try:
                    resultado = banco_mod.ejecutar_pieza(pieza, entradas, contexto)
                except banco_mod.ErrorPiezaBanco as error:
                    estado["codigo"] = "error"
                    estado["motivo"] = str(error)
                    if error.datos is not None:
                        datos = dict(error.datos)
                        datos["error"] = str(error)
                        estado["resultado"] = datos
                    if not vivo:
                        estado["fecha_datos"] = self._ahora()
                        a_guardar.append(
                            ResultadoPiezaBanco(
                                id=_nuevo_id(),
                                proyecto_id=proyecto_id,
                                pieza_id=pieza_id,
                                huella=huella,
                                estado="error",
                                datos=estado["resultado"]
                                or {"error": str(error), "avisos": [], "supuestos": []},
                                creado_en=estado["fecha_datos"],
                            )
                        )
                except ValueError as error:
                    estado["codigo"] = "error"
                    estado["motivo"] = str(error)
                else:
                    if avisos_origen_espera:
                        resultado["avisos"] = [
                            *avisos_origen_espera,
                            *(resultado.get("avisos") or []),
                        ]
                    estado["codigo"] = "al_dia"
                    estado["motivo"] = ""
                    estado["resultado"] = resultado
                    if not vivo:
                        estado["fecha_datos"] = self._ahora()
                        a_guardar.append(
                            ResultadoPiezaBanco(
                                id=_nuevo_id(),
                                proyecto_id=proyecto_id,
                                pieza_id=pieza_id,
                                huella=huella,
                                estado="al_dia",
                                datos=resultado,
                                creado_en=estado["fecha_datos"],
                            )
                        )
            elif guardado is not None and guardado.huella == huella:
                estado["codigo"] = guardado.estado
                estado["resultado"] = guardado.datos
                estado["motivo"] = str(guardado.datos.get("error") or "")
                estado["fecha_datos"] = guardado.creado_en
            else:
                estado["codigo"] = "desactualizada"
                if guardado is not None:
                    # Fecha del resultado anterior guardado: se enseña
                    # etiquetado como antiguo, nunca como actual.
                    estado["fecha_datos"] = guardado.creado_en
                estado["motivo"] = (
                    "Cambió su entrada o su configuración desde la última "
                    "ejecución. Pulsa «Ejecutar hasta aquí» para recalcularla; "
                    "lo guardado anterior no se presenta como actual."
                    if guardado is not None
                    else "Todavía no se ha ejecutado. Pulsa «Ejecutar hasta "
                    "aquí» en esta pieza o «Ejecutar todo» en el banco."
                )
            estados[pieza_id] = estado
        if a_guardar:
            self.repo.guardar_resultados_banco(a_guardar)
            for resultado in a_guardar:
                estados[resultado.pieza_id]["guardado"] = resultado
        return {
            "piezas": piezas,
            "cables": cables,
            "orden": orden,
            "estados": estados,
            "salidas": salidas,
        }

    def _tarjetas_pieza(self, proyecto_id: str) -> dict[str, Informe]:
        """Tarjetas del dashboard vinculadas a piezas, por pieza.

        Una tarjeta por pieza: reenviar actualiza la suya, nunca crea
        otra. Las tarjetas cuya pieza ya no está siguen existiendo
        marcadas sin origen; aquí solo interesan las vinculadas a
        piezas presentes cuando se cruza con el banco.
        """
        return {
            informe.pieza_id: informe
            for informe in self.repo.listar_informes(proyecto_id)
            if informe.tipo == "pieza" and informe.pieza_id
        }

    @staticmethod
    def _dashboard_pieza_dict(
        evaluacion: dict, pieza: PiezaBanco, tarjetas: dict[str, Informe]
    ) -> dict:
        """Aptitud para el dashboard y tarjeta vinculada de una pieza.

        El criterio es ``banco_mod.aptitud_dashboard``: el botón de la
        interfaz, el servidor al enviar y los tests usan el mismo.
        """
        estado = evaluacion["estados"][pieza.id]
        aptitud = banco_mod.aptitud_dashboard(
            pieza, estado["codigo"], estado["resultado"], estado["motivo"]
        )
        tarjeta = tarjetas.get(pieza.id)
        return {
            **aptitud,
            "en_dashboard": (
                {"informe_id": tarjeta.id, "nombre": tarjeta.nombre}
                if tarjeta is not None
                else None
            ),
        }

    def _tipos_entrada_banco(self, evaluacion: dict, pieza_id: str) -> dict:
        """Tipos de columna de la tabla que llega a una pieza, si llega.

        El código R generado los lleva escritos para agrupar y
        comparar según el tipo, como la pieza; sin tabla conectada
        va «auto» y R solo funde lo que la forma declara.
        """
        for cable in evaluacion["cables"]:
            if cable.destino_id != pieza_id or cable.puerto_destino != "tabla":
                continue
            origen = evaluacion["estados"].get(cable.origen_id) or {}
            tabla = banco_mod.tabla_de_resultado(origen.get("resultado"))
            if tabla is not None:
                return {columna.nombre: columna.tipo for columna in tabla.columnas}
        return {}

    def _pieza_banco_a_dict(
        self,
        evaluacion: dict,
        pieza: PiezaBanco,
        tarjetas: dict[str, Informe] | None = None,
    ) -> dict:
        """Pieza del banco tal cual la pinta la interfaz, con su estado."""
        estado = evaluacion["estados"][pieza.id]
        resultado = estado["resultado"] or {}
        cables = evaluacion["cables"]
        columnas_entrada: list[dict] = []
        valores_grupo: list[str] = []
        campos_cifra: list[dict] = []
        for cable in cables:
            if cable.destino_id != pieza.id:
                continue
            origen_estado = evaluacion["estados"][cable.origen_id]
            origen_resultado = origen_estado["resultado"] or {}
            tabla = banco_mod.tabla_de_resultado(origen_resultado)
            if cable.puerto_destino == "tabla" and tabla is not None:
                columnas_entrada = _columnas_a_dicts(tabla.columnas)
                columna_grupo = str(pieza.parametros.get("columna_grupo") or "")
                if pieza.tipo in ("comparar_grupos", "descriptivos") and columna_grupo:
                    vistos: list[str] = []
                    for fila in tabla.filas:
                        etiqueta = banco_mod.etiqueta_grupo(fila.get(columna_grupo))
                        if etiqueta not in vistos and etiqueta != "sin valor":
                            vistos.append(etiqueta)
                        if len(vistos) >= 100:
                            break
                    valores_grupo = vistos
            if cable.puerto_destino == "cifra" and isinstance(origen_resultado.get("cifra"), dict):
                origen = next(item for item in evaluacion["piezas"] if item.id == cable.origen_id)
                campos_cifra.append(
                    {
                        "origen_id": cable.origen_id,
                        "nombre": origen.nombre,
                        "campos": [
                            campo
                            for campo, valor in origen_resultado["cifra"].items()
                            if valor is not None
                        ],
                    }
                )
        catalogo = banco_mod.pieza_catalogo(pieza.tipo) or {}
        return {
            "id": pieza.id,
            "tipo": pieza.tipo,
            "titulo": catalogo.get("titulo", pieza.tipo),
            "nombre": pieza.nombre,
            "parametros": pieza.parametros,
            "x": pieza.x,
            "y": pieza.y,
            "vivo": banco_mod.es_vivo(
                pieza,
                tipos={c["nombre"]: c["tipo"] for c in columnas_entrada},
            ),
            "codigo_tocado": banco_mod.es_codigo_tocado(
                pieza,
                tipos={c["nombre"]: c["tipo"] for c in columnas_entrada},
            ),
            "codigo_propio": pieza.tipo == "mi_codigo_r",
            "cuarentena": estado_cuarentena(
                banco_mod.codigo_r_editado_de(pieza),
                pieza.parametros.get("huellas_codigo_aprobadas") or [],
            )
            if pieza.parametros.get("codigo_importado_sin_aprobar")
            else None,
            "campos": catalogo.get("campos", []),
            "paquete": catalogo.get("paquete", ""),
            "estado_cobertura": catalogo.get("estado_cobertura", ""),
            "avisos_interpretacion": catalogo.get("avisos_interpretacion", []),
            "avanzado": bool(catalogo.get("avanzado")),
            "codigo_r_editable": bool(catalogo.get("codigo_r_editable")),
            "familia": catalogo.get("familia", ""),
            "semilla": banco_mod.semilla_de(pieza),
            "estado": self._estado_banco_dict(pieza, estado),
            "resumen": resultado.get("resumen") or self._estado_banco_dict(pieza, estado)["motivo"],
            "filas_entrada": resultado.get("filas_entrada"),
            "filas_salida": resultado.get("filas_salida"),
            "filas_usadas": resultado.get("filas_usadas"),
            "ausentes": resultado.get("ausentes"),
            "avisos": resultado.get("avisos") or [],
            "columnas_entrada": columnas_entrada,
            "valores_grupo": valores_grupo,
            "campos_cifra": campos_cifra,
            "dashboard": self._dashboard_pieza_dict(evaluacion, pieza, tarjetas or {}),
        }

    def obtener_banco(self, proyecto_id: str) -> dict:
        """Banco de construcción del proyecto, con estados al momento.

        Entrada: las salidas del proyecto ya ejecutadas. Sin salidas,
        el banco dice en llano que primero hacen falta salidas; no se
        precarga ninguna pieza ni ningún dato.

        Args:
            proyecto_id: id del proyecto.

        Returns:
            Dict {catalogo, salidas, piezas, cables, componentes,
            sin_salidas, mensaje_vacio}.

        Raises:
            ValueError: si el proyecto no existe.
        """
        self._proyecto_o_error(proyecto_id)
        evaluacion = self._evaluar_banco(proyecto_id)
        salidas = self.listar_salidas(proyecto_id)
        componentes = self.repo.listar_componentes_banco(proyecto_id)
        tarjetas = self._tarjetas_pieza(proyecto_id)
        return {
            "catalogo": [dict(pieza) for pieza in banco_mod.CATALOGO_PIEZAS],
            "salidas": [
                {
                    "id": salida["id"],
                    "nombre": salida["nombre"],
                    "esquema": salida["esquema"],
                    "num_filas": salida["num_filas"],
                    "estado_datos": salida["estado_datos"],
                }
                for salida in salidas
            ],
            "piezas": [
                self._pieza_banco_a_dict(evaluacion, pieza, tarjetas)
                for pieza in evaluacion["piezas"]
            ],
            "cables": [
                {
                    "id": cable.id,
                    "origen_id": cable.origen_id,
                    "destino_id": cable.destino_id,
                    "puerto_origen": cable.puerto_origen,
                    "puerto_destino": cable.puerto_destino,
                }
                for cable in evaluacion["cables"]
            ],
            "componentes": [
                {
                    "id": componente.id,
                    "nombre": componente.nombre,
                    "num_piezas": len(componente.definicion.get("piezas") or []),
                    "creado_en": componente.creado_en.isoformat(),
                }
                for componente in componentes
            ],
            "sin_salidas": not salidas,
            "mensaje_vacio": (
                "Primero hacen falta salidas: termina un flujo en un nodo "
                "Salida en «3 · Trabajo», ejecútalo y aquí construirás tu "
                "resultado paso a paso desde esas tablas limpias."
                if not salidas
                else ""
            ),
        }

    @_con_cerrojo
    def guardar_banco(self, proyecto_id: str, piezas: list, cables: list) -> dict:
        """Guarda el grafo del banco entero, validado en llano.

        Args:
            proyecto_id: id del proyecto.
            piezas: piezas tal cual llegan del transporte.
            cables: cables tal cual llegan del transporte.

        Returns:
            El banco ya evaluado, como ``obtener_banco``.

        Raises:
            ValueError: si el proyecto no existe o el grafo no encaja
                (puertos, ciclos, ids); no se guarda nada.
        """
        self._proyecto_o_error(proyecto_id)
        if not isinstance(piezas, list) or not isinstance(cables, list):
            raise ValueError("El banco ha llegado con una forma que no encaja.")
        piezas_dominio: list[PiezaBanco] = []
        for dato in piezas:
            if not isinstance(dato, dict):
                raise ValueError("Una pieza del banco no se entiende. No se ha guardado nada.")
            parametros = dato.get("parametros") or {}
            if (
                isinstance(parametros, dict)
                and isinstance(parametros.get("codigo_r_editado"), str)
                and len(parametros["codigo_r_editado"]) > banco_mod.MAX_CODIGO_R_EDITADO
            ):
                raise ValueError(
                    "El código R tocado de una pieza pasa de "
                    f"{banco_mod.MAX_CODIGO_R_EDITADO:,} caracteres. "
                    "Acórtalo o vuelve al código generado; no se ha guardado nada."
                )
            if not isinstance(parametros, dict):
                raise ValueError(
                    "Una pieza trae parámetros que no encajan. No se ha guardado nada."
                )
            parametros = dict(parametros)
            codigo = parametros.get("codigo_r_editado")
            if isinstance(codigo, str) and codigo:
                huella = huella_codigo(codigo)
                aprobar = parametros.pop("aprobar_codigo_huella", None)
                if aprobar == huella:
                    aprobadas = list(parametros.get("huellas_codigo_aprobadas") or [])
                    if huella not in aprobadas:
                        aprobadas.append(huella)
                    parametros["huellas_codigo_aprobadas"] = aprobadas
                    parametros["codigo_importado_sin_aprobar"] = False
                elif parametros.get("codigo_importado_sin_aprobar"):
                    # Si cambia el código importado, nueva huella en cuarentena.
                    parametros["huella_codigo_importado"] = huella
            try:
                piezas_dominio.append(
                    PiezaBanco(
                        id=str(dato.get("id") or ""),
                        proyecto_id=proyecto_id,
                        tipo=str(dato.get("tipo") or ""),
                        nombre=str(dato.get("nombre") or ""),
                        parametros=_sin_secretos(parametros),
                        x=_coordenada(dato.get("x")),
                        y=_coordenada(dato.get("y")),
                    )
                )
            except (TypeError, ValueError) as error:
                raise ValueError(
                    f"Una pieza del banco no encaja: {error} No se ha guardado nada."
                ) from None
        cables_dominio: list[CableBanco] = []
        for dato in cables:
            if not isinstance(dato, dict):
                raise ValueError("Un cable del banco no se entiende. No se ha guardado nada.")
            try:
                cables_dominio.append(
                    CableBanco(
                        id=str(dato.get("id") or ""),
                        proyecto_id=proyecto_id,
                        origen_id=str(dato.get("origen_id") or ""),
                        destino_id=str(dato.get("destino_id") or ""),
                        puerto_origen=str(dato.get("puerto_origen") or "tabla"),
                        puerto_destino=str(dato.get("puerto_destino") or "tabla"),
                    )
                )
            except (TypeError, ValueError) as error:
                raise ValueError(
                    f"Un cable del banco no encaja: {error} No se ha guardado nada."
                ) from None
        banco_mod.validar_grafo(piezas_dominio, cables_dominio)
        salidas_propias = {salida.id for salida in self.repo.listar_salidas(proyecto_id)}
        for pieza in piezas_dominio:
            if pieza.tipo == "elegir_tabla":
                salida_id = str(pieza.parametros.get("salida_id") or "")
                if salida_id and salida_id not in salidas_propias:
                    raise ValueError(
                        "Esa pieza apunta a una salida que no es de este "
                        "proyecto. Elige una salida de este proyecto; no "
                        "se ha guardado nada."
                    )
        # Borrar una pieza con tarjeta en el dashboard no es silencioso:
        # la tarjeta queda marcada sin origen y se avisa en llano.
        piezas_antes, _cables_antes = self.repo.cargar_banco(proyecto_id)
        ids_nuevos = {pieza.id for pieza in piezas_dominio}
        tarjetas = self._tarjetas_pieza(proyecto_id)
        avisos = [
            f"Has quitado la pieza «{pieza.nombre}»: su tarjeta "
            f"«{tarjetas[pieza.id].nombre}» queda en el dashboard "
            "marcada sin origen, sin cifras. Quítala desde Informes si "
            "ya no la quieres; sus copias fijas de hoy se conservan."
            for pieza in piezas_antes
            if pieza.id not in ids_nuevos and pieza.id in tarjetas
        ]
        self.repo.guardar_banco(proyecto_id, piezas_dominio, cables_dominio)
        for aviso in avisos:
            self.repo.registrar_actividad(proyecto_id, aviso, self._ahora())
        banco = self.obtener_banco(proyecto_id)
        banco["avisos"] = avisos
        return banco

    @_con_cerrojo
    def crear_pieza_desde_pregunta(
        self, proyecto_id: str, pregunta_id: str, salida_id: str = ""
    ) -> dict:
        """Crea piezas reales desde una pregunta guiada (forma híbrida).

        La pregunta en llano construye la pieza de verdad en el grafo;
        lista y lienzo enseñan el mismo grafo. Preguntas de plantilla
        devuelven la plantilla base sin crear pieza falsa. Comodines
        abren «Mi código R» con ejemplo comentado declarado.
        """
        self._proyecto_o_error(proyecto_id)
        pregunta = next((q for q in PREGUNTAS_GUIADAS if q["id"] == pregunta_id), None)
        if pregunta is None:
            raise ValueError("Esa pregunta guiada no existe. Elige una de la lista.")
        if pregunta["destino_tipo"] == "plantilla":
            banco = self.obtener_banco(proyecto_id)
            banco["pregunta"] = dict(pregunta)
            banco["plantilla_base_id"] = pregunta["plantilla_base_id"]
            return banco
        mapa = {
            1: "descriptivos",
            2: "frecuencias",
            3: "agrupar_resumir",
            4: "agrupar_resumir",
            6: "descriptivos",
            7: "grafico_investigacion",
            8: "comparar_grupos",
            9: "variante_anova",
            10: "variante_pareadas",
            11: "variante_una_muestra",
            12: "variante_tost",
            13: "variante_ancova",
            14: "variante_manova",
            15: "mixtos",
            16: "correlacion",
            17: "regresion",
            18: "variante_logistica",
            19: "variante_poisson",
            20: "mediacion",
            21: "clustering",
            22: "arbol_decision",
            23: "pca",
            24: "mide_bien",
            25: "contingencia",
            26: "variante_binomial",
            27: "variante_ab",
            28: "variante_mcnemar",
            29: "variante_intervalo_proporcion",
            30: "serie_temporal",
            31: "variante_arima",
            32: "supervivencia",
            34: "control_proceso",
            35: "benford",
            36: "muestra_auditoria",
            37: "variante_potencia",
            38: "meta_analisis",
            39: "mi_codigo_r",
            40: "grafico",
            41: "texto_huecos",
            42: "agrupar_resumir",
            43: "mi_codigo_r",
            44: "red_relaciones",
        }
        tipo = mapa[pregunta["numero"]]
        parametros: dict = {}
        if pregunta["numero"] == 4:
            parametros = {"medida": "porcentaje"}
        elif pregunta["numero"] == 7:
            parametros = {"tipo_investigacion": "histograma"}
        elif pregunta["numero"] == 39:
            parametros = {"codigo_r_editado": codigo_r_fase2("comodin_bayes", {})}
        elif pregunta["numero"] == 43:
            parametros = {"codigo_r_editado": codigo_r_fase2("comodin_mapa", {})}
        piezas, cables = self.repo.cargar_banco(proyecto_id)
        desplazamiento = max((pieza.x for pieza in piezas), default=0.0) + 280.0
        salidas = self.repo.listar_salidas(proyecto_id)
        salida = next((x for x in salidas if x.id == salida_id), salidas[0] if salidas else None)
        nuevas: list[PiezaBanco] = []
        nuevos_cables: list[CableBanco] = []
        origen_id = ""
        if salida is not None and tipo != "texto_huecos":
            elegir = PiezaBanco(
                id=_nuevo_id(),
                proyecto_id=proyecto_id,
                tipo="elegir_tabla",
                nombre=salida.nombre,
                parametros={"salida_id": salida.id},
                x=desplazamiento,
                y=40.0,
            )
            nuevas.append(elegir)
            origen_id = elegir.id
        pieza = PiezaBanco(
            id=_nuevo_id(),
            proyecto_id=proyecto_id,
            tipo=tipo,
            nombre=pregunta["pregunta"][:200],
            parametros=parametros,
            x=desplazamiento + (300.0 if origen_id else 0.0),
            y=40.0,
        )
        nuevas.append(pieza)
        if origen_id:
            nuevos_cables.append(
                CableBanco(
                    id=_nuevo_id(),
                    proyecto_id=proyecto_id,
                    origen_id=origen_id,
                    destino_id=pieza.id,
                    puerto_origen="tabla",
                    puerto_destino="tabla",
                )
            )
        banco_mod.validar_grafo(piezas + nuevas, cables + nuevos_cables)
        self.repo.guardar_banco(proyecto_id, piezas + nuevas, cables + nuevos_cables)
        banco = self.obtener_banco(proyecto_id)
        banco["pregunta"] = dict(pregunta)
        banco["pieza_creada_id"] = pieza.id
        return banco

    @_con_cerrojo
    def ejecutar_banco(self, proyecto_id: str, hasta_pieza_id: str | None = None) -> dict:
        """Ejecuta el banco entero o hasta una pieza, con sus ancestros.

        Las piezas baratas ya van en vivo; ejecutar es lo que calcula la
        pieza cara (comparar grupos con R) y guarda su resultado con su
        huella. Un fallo queda aislado a su pieza.

        Args:
            proyecto_id: id del proyecto.
            hasta_pieza_id: pieza destino de «Ejecutar hasta aquí», o
                ``None`` para ejecutar todo el banco.

        Returns:
            El banco evaluado más ``ejecucion`` con piezas ejecutadas,
            errores en llano y mensaje.

        Raises:
            ValueError: si el proyecto o la pieza no existen.
        """
        self._proyecto_o_error(proyecto_id)
        piezas, cables = self.repo.cargar_banco(proyecto_id)
        if hasta_pieza_id:
            if hasta_pieza_id not in {pieza.id for pieza in piezas}:
                raise ValueError("Esa pieza no existe en el banco de este proyecto.")
            alcance = banco_mod.ancestros(hasta_pieza_id, cables)
        else:
            alcance = {pieza.id for pieza in piezas}
        evaluacion = self._evaluar_banco(proyecto_id, ejecutar_ids=alcance)
        errores = [
            {
                "pieza_id": pieza.id,
                "nombre": pieza.nombre,
                "mensaje": self._estado_banco_dict(pieza, evaluacion["estados"][pieza.id])[
                    "motivo"
                ],
                "espera_r": self._estado_banco_dict(pieza, evaluacion["estados"][pieza.id])[
                    "espera_r"
                ],
            }
            for pieza in piezas
            if pieza.id in alcance and evaluacion["estados"][pieza.id]["codigo"] == "error"
        ]
        solo_espera_r = bool(errores) and all(e["espera_r"] for e in errores)
        banco = self.obtener_banco(proyecto_id)
        banco["ejecucion"] = {
            "hasta_pieza_id": hasta_pieza_id,
            "ejecutadas": [
                pieza_id
                for pieza_id in evaluacion["orden"]
                if pieza_id in alcance and evaluacion["estados"][pieza_id]["codigo"] == "al_dia"
            ],
            "errores": errores,
            "mensaje": (
                "Banco ejecutado hasta aquí."
                if hasta_pieza_id and not errores
                else "Banco ejecutado."
                if not errores
                else "Se ha ejecutado lo que se ha podido; una pieza "
                "espera a R y el resto sigue igual."
                if solo_espera_r
                else "Se ha ejecutado lo que se ha podido; revisa la pieza "
                "con error, el resto sigue igual."
            ),
        }
        return banco

    def inspeccionar_banco(
        self,
        proyecto_id: str,
        pieza_id: str | None = None,
        cable_id: str | None = None,
        limite: int = 50,
        desde: int = 0,
    ) -> dict:
        """«Datos que pasan aquí»: lo intermedio de una pieza o un cable.

        La cifra de filas es la de la salida real de esa pieza: titular,
        avisos y tabla paginada salen del mismo resultado. Si la pieza
        está desactualizada se enseña lo guardado anterior etiquetado
        como antiguo, nunca como actual.

        Args:
            proyecto_id: id del proyecto.
            pieza_id: pieza a inspeccionar.
            cable_id: cable a inspeccionar (manda sobre la pieza).
            limite: filas de la página.
            desde: primera fila de la página, desde 0.

        Returns:
            Dict con pieza, estado, tabla paginada o cifra/gráfico/texto
            según el puerto, avisos, supuestos y conteos reconciliados.

        Raises:
            ValueError: si el proyecto, la pieza o el cable no existen,
                o la paginación no vale.
        """
        self._proyecto_o_error(proyecto_id)
        self._validar_paginacion(limite, desde)
        evaluacion = self._evaluar_banco(proyecto_id)
        piezas = {pieza.id: pieza for pieza in evaluacion["piezas"]}
        puerto = None
        titulo = ""
        if cable_id:
            cable = next((item for item in evaluacion["cables"] if item.id == cable_id), None)
            if cable is None:
                raise ValueError("Ese cable no existe en el banco de este proyecto.")
            pieza_id = cable.origen_id
            puerto = cable.puerto_origen
            titulo = (
                f"Datos que pasan de «{piezas[cable.origen_id].nombre}» a "
                f"«{piezas[cable.destino_id].nombre}» ({puerto})"
            )
        if not pieza_id or pieza_id not in piezas:
            raise ValueError("Esa pieza no existe en el banco de este proyecto.")
        pieza = piezas[pieza_id]
        estado = evaluacion["estados"][pieza_id]
        resultado = estado["resultado"]
        antiguo = False
        if resultado is None and estado["guardado"] is not None:
            resultado = estado["guardado"].datos
            antiguo = True
        resultado = resultado or {}
        tabla = resultado.get("tabla") if isinstance(resultado.get("tabla"), dict) else None
        filas = list(tabla.get("filas") or []) if tabla else []
        pagina = filas[desde : desde + limite]
        avisos = list(resultado.get("avisos") or [])
        if antiguo:
            avisos.insert(
                0,
                "Esto es el resultado anterior guardado: la pieza está "
                "desactualizada y estas cifras ya no son las actuales.",
            )
        estado_dict = self._estado_banco_dict(pieza, estado)
        # «Sin configurar» es un estado neutro, no un aviso (0.10.54,
        # punto 11): su motivo ya va en el resumen y en la etiqueta,
        # sin caja ámbar de aviso al nacer la pieza.
        if estado["codigo"] not in ("al_dia", "sin_configurar") and estado_dict["motivo"]:
            avisos.insert(0, estado_dict["motivo"])
        return {
            "titulo": titulo or f"Datos que pasan aquí · {pieza.nombre}",
            "pieza_id": pieza.id,
            "nombre": pieza.nombre,
            "tipo": pieza.tipo,
            "puerto": puerto,
            "estado": estado_dict,
            "antiguo": antiguo,
            "resumen": resultado.get("resumen") or estado_dict["motivo"],
            "tabla": (
                {"columnas": tabla.get("columnas") or [], "filas": pagina}
                if tabla and puerto in (None, "tabla", "grafico")
                else None
            ),
            "total_filas_tabla": len(filas) if puerto in (None, "tabla", "grafico") else 0,
            "limite": limite,
            "desde": desde,
            "cifra": resultado.get("cifra") if puerto in (None, "cifra") else None,
            "tabla_coeficientes": (
                resultado.get("tabla_coeficientes") if puerto in (None, "tabla") else None
            ),
            "grafico": resultado.get("grafico") if puerto in (None, "grafico") else None,
            "texto": resultado.get("texto") if puerto in (None, "texto") else None,
            "avisos": avisos,
            "supuestos": resultado.get("supuestos") or [],
            "filas_entrada": resultado.get("filas_entrada"),
            "filas_salida": resultado.get("filas_salida"),
            "filas_usadas": resultado.get("filas_usadas"),
            "ausentes": resultado.get("ausentes"),
            "dashboard": self._dashboard_pieza_dict(
                evaluacion, pieza, self._tarjetas_pieza(proyecto_id)
            ),
            "codigo_tocado": banco_mod.es_codigo_tocado(
                pieza, tipos=self._tipos_entrada_banco(evaluacion, pieza_id)
            ),
            "codigo_propio": pieza.tipo == "mi_codigo_r",
            "codigo_r_editable": pieza.tipo in banco_mod.TIPOS_CODIGO_R_EDITABLE,
            "semilla": (
                resultado.get("semilla")
                if resultado.get("semilla") is not None
                else banco_mod.semilla_de(pieza)
            ),
        }

    def codigo_r_banco(self, proyecto_id: str, pieza_id: str) -> dict:
        """Código R de una pieza: vigente, generado y si está tocado.

        R es el lenguaje del banco: donde aplica, la persona experta
        ve y toca el código; deshacer y «volver al código generado»
        siempre están disponibles en la interfaz.

        Args:
            proyecto_id: id del proyecto.
            pieza_id: pieza cuyo código se enseña.

        Returns:
            Dict {pieza_id, nombre, codigo, codigo_generado, tocado,
            editable, semilla, limites, plantilla_version}.

        Raises:
            ValueError: si el proyecto o la pieza no existen.
        """
        self._proyecto_o_error(proyecto_id)
        piezas, _cables = self.repo.cargar_banco(proyecto_id)
        pieza = next((item for item in piezas if item.id == pieza_id), None)
        if pieza is None:
            raise ValueError("Esa pieza no existe en el banco de este proyecto.")
        nombre_salida = ""
        if pieza.tipo == "elegir_tabla":
            salida_id = str(pieza.parametros.get("salida_id") or "")
            salida = self.repo.obtener_salida(salida_id)
            if salida is not None and salida.proyecto_id == proyecto_id:
                nombre_salida = self._nombre_visible_salida(proyecto_id, salida)
        editable = pieza.tipo in banco_mod.TIPOS_CODIGO_R_EDITABLE
        # Tipos de la tabla que llega, para que el código generado
        # agrupe y compare según el tipo como la pieza. Si el banco
        # no se puede evaluar, el código se enseña igual en «auto».
        try:
            tipos = self._tipos_entrada_banco(self._evaluar_banco(proyecto_id), pieza_id)
        except Exception:
            tipos = {}
        return {
            "pieza_id": pieza.id,
            "nombre": pieza.nombre,
            "codigo": banco_mod.codigo_r_pieza(pieza, nombre_salida, tipos=tipos),
            "codigo_generado": banco_mod.codigo_r_generado(pieza, nombre_salida, tipos=tipos),
            "tocado": banco_mod.es_codigo_tocado(pieza, nombre_salida, tipos=tipos),
            "propio": pieza.tipo == "mi_codigo_r",
            "editable": editable,
            "semilla": banco_mod.semilla_de(pieza),
            "limites": (
                ("Paso avanzado · Mi código R. " if pieza.tipo == "mi_codigo_r" else "")
                + "Entra una tabla en «datos» y sale «resultado» (tabla, "
                "vector numérico con nombres o list(tabla = ..., "
                "cifra = ...)), sin archivos, red ni sistema. Solo se "
                "ejecuta cuando pulsas ejecutar. Frontera honesta: R no "
                "es una caja de arena absoluta; es tu R en tu equipo, "
                "con validación previa, entorno propio, límites de "
                "tiempo y memoria y, en Linux si bubblewrap puede, sin "
                "red y solo lectura. En Windows no hay bubblewrap: el "
                "aislamiento de red/archivos lo da la validación, no el "
                "sistema operativo. Revisa código que venga de otra "
                "persona antes de ejecutarlo."
                if editable
                else "Esta pieza enseña su código R, pero no se edita "
                "aquí: su salida no es una tabla o cifra del banco."
            ),
            "plantilla_version": banco_mod.VERSION_PLANTILLAS_R,
        }

    @_con_cerrojo
    def guardar_componente_banco(
        self, proyecto_id: str, nombre: str, hasta_pieza_id: str | None = None
    ) -> dict:
        """Guarda el trozo como componente propio con nombre.

        Sin pieza destino se guarda el banco entero; con ella, la pieza
        y todo lo que la alimenta. Queda en la paleta del proyecto para
        reutilizarlo («mi análisis mensual»).

        Args:
            proyecto_id: id del proyecto.
            nombre: nombre visible del componente.
            hasta_pieza_id: pieza final del trozo, o ``None``.

        Returns:
            El banco evaluado, con el componente ya en la paleta.

        Raises:
            ValueError: si el nombre está vacío, el banco está vacío o
                la pieza no existe.
        """
        self._proyecto_o_error(proyecto_id)
        nombre_limpio = " ".join(str(nombre or "").split())
        if not nombre_limpio:
            raise ValueError(
                "Ponle un nombre a tu conjunto de pasos, por ejemplo «mi análisis mensual»."
            )
        piezas, cables = self.repo.cargar_banco(proyecto_id)
        if not piezas:
            raise ValueError(
                "El banco está vacío: construye primero unas piezas y luego "
                "guarda el trozo como tu conjunto de pasos."
            )
        if hasta_pieza_id:
            if hasta_pieza_id not in {pieza.id for pieza in piezas}:
                raise ValueError("Esa pieza no existe en el banco de este proyecto.")
            alcance = banco_mod.ancestros(hasta_pieza_id, cables)
        else:
            alcance = {pieza.id for pieza in piezas}
        definicion = {
            "piezas": [
                {
                    "clave": pieza.id,
                    "tipo": pieza.tipo,
                    "nombre": pieza.nombre,
                    "parametros": _sin_secretos(pieza.parametros),
                    "x": pieza.x,
                    "y": pieza.y,
                }
                for pieza in piezas
                if pieza.id in alcance
            ],
            "cables": [
                {
                    "origen_clave": cable.origen_id,
                    "destino_clave": cable.destino_id,
                    "puerto_origen": cable.puerto_origen,
                    "puerto_destino": cable.puerto_destino,
                }
                for cable in cables
                if cable.origen_id in alcance and cable.destino_id in alcance
            ],
        }
        self.repo.guardar_componente_banco(
            ComponenteBanco(
                id=_nuevo_id(),
                proyecto_id=proyecto_id,
                nombre=nombre_limpio[:200],
                definicion=definicion,
                creado_en=self._ahora(),
            )
        )
        self.repo.registrar_actividad(
            proyecto_id,
            f"Componente del banco guardado: «{nombre_limpio[:200]}».",
            self._ahora(),
        )
        return self.obtener_banco(proyecto_id)

    @_con_cerrojo
    def insertar_componente_banco(self, proyecto_id: str, componente_id: str) -> dict:
        """Inserta una copia de un componente guardado en el lienzo.

        Las piezas entran con ids nuevos, desplazadas para no tapar lo
        que ya hay; una salida referenciada se conserva si sigue en el
        proyecto y, si no, la pieza queda sin configurar en llano.

        Args:
            proyecto_id: id del proyecto.
            componente_id: componente de la paleta a insertar.

        Returns:
            El banco evaluado con el trozo ya insertado.

        Raises:
            ValueError: si el proyecto o el componente no existen.
        """
        self._proyecto_o_error(proyecto_id)
        componente = next(
            (
                item
                for item in self.repo.listar_componentes_banco(proyecto_id)
                if item.id == componente_id
            ),
            None,
        )
        if componente is None:
            raise ValueError("Ese conjunto de pasos no existe en la paleta de este proyecto.")
        piezas, cables = self.repo.cargar_banco(proyecto_id)
        desplazamiento_x = max((pieza.x for pieza in piezas), default=0.0) + 260.0
        salidas_ids = {salida.id for salida in self.repo.listar_salidas(proyecto_id)}
        datos_piezas = [
            dato for dato in componente.definicion.get("piezas") or [] if isinstance(dato, dict)
        ]
        mapa = {str(dato.get("clave") or ""): _nuevo_id() for dato in datos_piezas}
        nuevas: list[PiezaBanco] = []
        for dato in datos_piezas:
            nuevo_id = mapa[str(dato.get("clave") or "")]
            parametros = dict(dato.get("parametros") or {})
            codigo_imp = parametros.get("codigo_r_editado")
            if isinstance(codigo_imp, str) and codigo_imp.strip():
                parametros = _marcar_cuarentena(parametros, codigo_imp)
            salida_valida = parametros.get("salida_id") in salidas_ids
            if dato.get("tipo") == "elegir_tabla" and not salida_valida:
                parametros["salida_id"] = ""
            huecos = parametros.get("huecos")
            if isinstance(huecos, list):
                parametros["huecos"] = [
                    {
                        **hueco,
                        "origen_id": mapa.get(str(hueco.get("origen_id") or ""), ""),
                    }
                    if isinstance(hueco, dict)
                    else hueco
                    for hueco in huecos
                ]
            nuevas.append(
                PiezaBanco(
                    id=nuevo_id,
                    proyecto_id=proyecto_id,
                    tipo=str(dato.get("tipo") or ""),
                    nombre=str(dato.get("nombre") or ""),
                    parametros=_sin_secretos(parametros),
                    x=_coordenada(dato.get("x")) + desplazamiento_x,
                    y=_coordenada(dato.get("y")),
                )
            )
        nuevos_cables = [
            CableBanco(
                id=_nuevo_id(),
                proyecto_id=proyecto_id,
                origen_id=mapa[str(dato.get("origen_clave") or "")],
                destino_id=mapa[str(dato.get("destino_clave") or "")],
                puerto_origen=str(dato.get("puerto_origen") or "tabla"),
                puerto_destino=str(dato.get("puerto_destino") or "tabla"),
            )
            for dato in componente.definicion.get("cables") or []
            if isinstance(dato, dict)
            and str(dato.get("origen_clave") or "") in mapa
            and str(dato.get("destino_clave") or "") in mapa
        ]
        todas_piezas = piezas + nuevas
        todos_cables = cables + nuevos_cables
        banco_mod.validar_grafo(todas_piezas, todos_cables)
        self.repo.guardar_banco(proyecto_id, todas_piezas, todos_cables)
        return self.obtener_banco(proyecto_id)

    @_con_cerrojo
    def borrar_componente_banco(self, proyecto_id: str, componente_id: str) -> dict:
        """Quita un componente de la paleta del proyecto.

        Args:
            proyecto_id: id del proyecto.
            componente_id: componente a borrar.

        Returns:
            El banco evaluado sin ese componente.

        Raises:
            ValueError: si el proyecto o el componente no existen.
        """
        self._proyecto_o_error(proyecto_id)
        if componente_id not in {
            item.id for item in self.repo.listar_componentes_banco(proyecto_id)
        }:
            raise ValueError("Ese conjunto de pasos no existe en la paleta de este proyecto.")
        self.repo.borrar_componente_banco(componente_id)
        return self.obtener_banco(proyecto_id)

    @_con_cerrojo
    def enviar_pieza_dashboard(
        self, proyecto_id: str, pieza_id: str, nombre: str | None = None
    ) -> dict:
        """Envía el resultado de una pieza al dashboard (Informes).

        Nada llega al dashboard solo: solo lo que la persona envía con
        este botón. Una tarjeta por pieza: reenviar la misma pieza
        actualiza su tarjeta (y su título si se escribe uno nuevo), no
        crea otra. Sin redirección automática: se devuelve el aviso en
        llano y la interfaz ofrece «Ir a Informes» como botón opcional.

        Args:
            proyecto_id: id del proyecto.
            pieza_id: pieza cuyo resultado se envía.
            nombre: título de la tarjeta; vacío conserva el de la
                tarjeta si ya existe o usa el nombre de la pieza.

        Returns:
            Dict {mensaje, creada, informe_id, pieza_id, tarjeta} con
            el detalle ya calculado de la tarjeta vinculada.

        Raises:
            ValueError: si el proyecto o la pieza no existen, o el
                resultado no es apto para el dashboard, con el motivo
                en llano (sin configurar, desactualizada, error, vacío).
        """
        self._proyecto_o_error(proyecto_id)
        evaluacion = self._evaluar_banco(proyecto_id)
        pieza = next((item for item in evaluacion["piezas"] if item.id == pieza_id), None)
        if pieza is None:
            raise ValueError("Esa pieza no existe en el banco de este proyecto.")
        estado = evaluacion["estados"][pieza.id]
        aptitud = banco_mod.aptitud_dashboard(
            pieza, estado["codigo"], estado["resultado"], estado["motivo"]
        )
        if not aptitud["apto"]:
            raise ValueError(aptitud["motivo"])
        nombre_limpio = " ".join(str(nombre or "").split())[:200]
        parametros = {"pieza_nombre": pieza.nombre, "pieza_tipo": pieza.tipo}
        existente = self._tarjetas_pieza(proyecto_id).get(pieza.id)
        if existente is not None:
            tarjeta = Informe(
                id=existente.id,
                proyecto_id=proyecto_id,
                salida_id=None,
                nombre=nombre_limpio or existente.nombre,
                agrupar=(),
                medida="pieza",
                campo_medida=None,
                creado_en=existente.creado_en,
                tipo="pieza",
                parametros=parametros,
                pieza_id=pieza.id,
            )
            creada = False
            mensaje = (
                f"Tarjeta actualizada en el dashboard: «{tarjeta.nombre}» "
                f"sigue vinculada a la pieza «{pieza.nombre}»."
            )
        else:
            tarjeta = Informe(
                id=_nuevo_id(),
                proyecto_id=proyecto_id,
                salida_id=None,
                nombre=nombre_limpio or pieza.nombre,
                agrupar=(),
                medida="pieza",
                campo_medida=None,
                creado_en=self._ahora(),
                tipo="pieza",
                parametros=parametros,
                pieza_id=pieza.id,
            )
            creada = True
            mensaje = (
                f"Enviado al dashboard: «{tarjeta.nombre}» ya está en "
                f"Informes, vinculado a la pieza «{pieza.nombre}»."
            )
        self.repo.guardar_informe(tarjeta)
        self.repo.registrar_actividad(proyecto_id, mensaje, self._ahora())
        return {
            "mensaje": mensaje,
            "creada": creada,
            "informe_id": tarjeta.id,
            "pieza_id": pieza.id,
            "tarjeta": self._detalle_tarjeta_pieza(proyecto_id, tarjeta, evaluacion),
        }

    def _comparacion_mes_anterior(
        self,
        informe_id: str,
        *,
        pares_actuales: list[tuple[str, Any]],
        columnas_etiqueta: list[str],
        columna_valor: str | None,
        cifra: str,
        total_actual: float | None = None,
    ) -> dict | None:
        """Comparación con el mes anterior solo con dato real comparable.

        La única fuente es la copia fija de hoy que la persona ya
        guardó de este mismo informe en el mes natural anterior
        (Europe/Madrid). Sin esa copia no hay comparación ni
        porcentaje: no se inventa un «+6 %». Si la copia existe pero
        sus columnas ya no coinciden, se dice que no es comparable en
        vez de comparar otra cosa. La frase concreta de qué cifra es
        la variación.

        Args:
            informe_id: id del informe o tarjeta.
            pares_actuales: (etiqueta, valor) de ahora, como el gráfico.
            columnas_etiqueta: columnas de la copia que forman la
                etiqueta de cada grupo.
            columna_valor: columna de la cifra en la copia.
            cifra: qué cifra se compara, en llano («la media de
                «importe»», «el total de «importe»»).
            total_actual: total de ahora si la medida lo tiene; se
                compara el total, no grupo a grupo.

        Returns:
            Dict {comparable, texto, fecha_copia, mes_texto} o ``None``
            si no hay copia fija del mes anterior.
        """
        ahora = self._ahora().astimezone(ZoneInfo("Europe/Madrid"))
        anio_ant = ahora.year - 1 if ahora.month == 1 else ahora.year
        mes_ant = 12 if ahora.month == 1 else ahora.month - 1
        candidatas = [
            (copia, datos)
            for copia, datos in self.repo.listar_copias_con_datos(informe_id)
            if copia.fecha.astimezone(ZoneInfo("Europe/Madrid")).year == anio_ant
            and copia.fecha.astimezone(ZoneInfo("Europe/Madrid")).month == mes_ant
        ]
        if not candidatas:
            return None
        copia, datos = candidatas[-1]
        fecha_copia = copia.fecha.astimezone(ZoneInfo("Europe/Madrid"))
        mes_texto = f"{_MESES_ES[mes_ant - 1]} de {anio_ant}"
        base = {
            "fecha_copia": copia.fecha.isoformat(),
            "mes_texto": mes_texto,
        }
        no_comparable = {
            **base,
            "comparable": False,
            "texto": (
                f"Hay una copia fija de {mes_texto} "
                f"({fecha_copia.strftime('%d/%m/%Y')}), pero no se puede "
                "comparar con lo de ahora porque cambiaron las columnas "
                "del informe. No se inventa ninguna variación."
            ),
        }
        if not datos or not columna_valor:
            return no_comparable
        if total_actual is not None:
            valores = [fila.get(columna_valor) for fila in datos]
            if not valores or any(
                isinstance(v, bool) or not isinstance(v, int | float) for v in valores
            ):
                return no_comparable
            anterior = float(sum(valores))
            actual = float(total_actual)
            return {
                **base,
                "comparable": True,
                "actual": actual,
                "anterior": anterior,
                "variacion": _variacion_texto(actual, anterior),
                "texto": (
                    f"Frente a {mes_texto} (copia fija del "
                    f"{fecha_copia.strftime('%d/%m/%Y')}): {cifra} pasa de "
                    f"{banco_mod.formatear_numero_es(anterior)} a "
                    f"{banco_mod.formatear_numero_es(actual)} "
                    f"({_variacion_texto(actual, anterior)})."
                ),
            }
        anteriores: dict[str, float] = {}
        for fila in datos:
            if any(columna not in fila for columna in columnas_etiqueta):
                return no_comparable
            valor = fila.get(columna_valor)
            if isinstance(valor, bool) or not isinstance(valor, int | float):
                continue
            etiqueta = " · ".join(
                "sin valor"
                if fila.get(columna) is None or str(fila.get(columna)).strip() == ""
                else str(fila.get(columna))
                for columna in columnas_etiqueta
            )
            anteriores[etiqueta] = float(valor)
        frases = []
        for etiqueta, valor in pares_actuales:
            if (
                etiqueta in anteriores
                and isinstance(valor, int | float)
                and not isinstance(valor, bool)
            ):
                anterior = anteriores[etiqueta]
                frases.append(
                    f"{cifra} de {etiqueta} pasa de "
                    f"{banco_mod.formatear_numero_es(anterior)} a "
                    f"{banco_mod.formatear_numero_es(float(valor))} "
                    f"({_variacion_texto(float(valor), anterior)})"
                )
        if not frases:
            return no_comparable
        return {
            **base,
            "comparable": True,
            "texto": (
                f"Frente a {mes_texto} (copia fija del "
                f"{fecha_copia.strftime('%d/%m/%Y')}): " + "; ".join(frases) + "."
            ),
        }

    def _mes_siguiente_texto(self) -> str:
        """Nombre del mes siguiente en Europe/Madrid, para el cierre.

        Returns:
            Mes en llano («enero») del mes que viene.
        """
        ahora = self._ahora().astimezone(ZoneInfo("Europe/Madrid"))
        return _MESES_ES[ahora.month % 12]

    def guardar_cierre(self, proyecto_id: str) -> dict:
        """Guarda el cierre de Informes con registro real (0.10.49).

        «Guardar y cerrar» no promete un aviso mensual (no hay
        mecanismo de aviso): deja el cierre registrado en la actividad
        del proyecto con su hora, y el proyecto ya está guardado en
        este equipo como siempre. Cerrar la aplicación después es
        cosa de la persona; nada se mueve de pestaña.

        Args:
            proyecto_id: id del proyecto.

        Returns:
            Dict {guardado_en, hora_texto, mes_siguiente, mensaje}.

        Raises:
            ValueError: si el proyecto no existe.
        """
        self._proyecto_o_error(proyecto_id)
        ahora = self._ahora()
        mes_siguiente = self._mes_siguiente_texto()
        self.repo.registrar_actividad(
            proyecto_id,
            "Cierre guardado desde Informes: el trabajo queda listo "
            f"para repetir con el archivo de {mes_siguiente}.",
            ahora,
        )
        hora = ahora.astimezone(ZoneInfo("Europe/Madrid")).strftime("%H:%M")
        return {
            "guardado_en": ahora.isoformat(),
            "hora_texto": hora,
            "mes_siguiente": mes_siguiente,
            "mensaje": (f"Guardado en tu equipo a las {hora} · puedes cerrar y seguir mañana."),
        }


    # -- Paneles del Dashboard (F1) --------------------------------------

    def _panel_dashboard_dict(self, panel: dict) -> dict:
        return {
            "id": panel["id"],
            "proyecto_id": panel["proyecto_id"],
            "nombre": panel["nombre"],
            "definicion": validar_definicion(panel["definicion"]),
            "orden": panel["orden"],
            "creado_en": panel["creado_en"].isoformat(),
            "actualizado_en": panel["actualizado_en"].isoformat(),
            "guardado": True,
        }

    def listar_paneles_dashboard(self, proyecto_id: str) -> list[dict]:
        """Paneles guardados del proyecto, en orden de pestaña."""
        self._proyecto_o_error(proyecto_id)
        return [
            self._panel_dashboard_dict(panel)
            for panel in self.repo.listar_paneles_dashboard(proyecto_id)
        ]

    def crear_panel_dashboard(
        self,
        proyecto_id: str,
        nombre: str | None = None,
        plantilla: str | None = None,
        definicion: dict | None = None,
    ) -> dict:
        """Crea un panel desde plantilla o con la composición dada."""
        self._proyecto_o_error(proyecto_id)
        existentes = self.repo.listar_paneles_dashboard(proyecto_id)
        if len(existentes) >= MAX_PANELES_PROYECTO:
            raise ValueError(
                f"Este proyecto ya tiene {MAX_PANELES_PROYECTO} paneles; "
                "borra uno antes de crear otro."
            )
        if plantilla:
            definicion = definicion_desde_plantilla(plantilla)
            nombre = nombre or PLANTILLAS_PANEL[plantilla]["nombre"]
        definicion = validar_definicion(definicion or {})
        nombre = (nombre or "Panel nuevo").strip()
        if not nombre or len(nombre) > 120:
            raise ValueError("Pon un nombre al panel, de hasta 120 caracteres.")
        ahora = datetime.now(UTC)
        panel = {
            "id": uuid.uuid4().hex,
            "proyecto_id": proyecto_id,
            "nombre": nombre,
            "definicion": definicion,
            "orden": max((p["orden"] for p in existentes), default=0) + 1,
            "creado_en": ahora,
            "actualizado_en": ahora,
        }
        self.repo.guardar_panel_dashboard(panel)
        return self._rellenar_piezas_arranque(
            [self._panel_dashboard_dict(panel)], proyecto_id
        )[0]

    def _panel_o_error(self, proyecto_id: str, panel_id: str) -> dict:
        panel = self.repo.obtener_panel_dashboard(panel_id)
        if panel is None or panel["proyecto_id"] != proyecto_id:
            raise ValueError("Ese panel no existe en este proyecto.")
        return panel

    def guardar_panel_dashboard(
        self,
        proyecto_id: str,
        panel_id: str,
        nombre: str | None = None,
        definicion: dict | None = None,
        motivo: str = "Guardado",
        permitir_mover_bloqueadas: bool = False,
    ) -> dict:
        """Autosave: guarda composición y foto anterior en el historial."""
        self._proyecto_o_error(proyecto_id)
        panel = self._panel_o_error(proyecto_id, panel_id)
        nueva = validar_definicion(definicion if definicion is not None else panel["definicion"])
        # Bloqueada manda también en servidor: un guardado (PUT o
        # inspector) no la mueve ni la redimensiona; hay que
        # desbloquearla primero, en un guardado aparte o en el mismo.
        anteriores = {
            pieza["id"]: pieza
            for pieza in validar_definicion(panel["definicion"])["piezas"]
        }
        ids_nuevos = {pieza["id"] for pieza in nueva["piezas"]}
        for antes in anteriores.values():
            if (
                not permitir_mover_bloqueadas
                and antes["bloqueada"]
                and antes["id"] not in ids_nuevos
            ):
                raise ValueError(
                    f"La pieza «{antes['titulo']}» está bloqueada: el servidor "
                    "no la borra. Desbloquéala primero."
                )
        for pieza in nueva["piezas"]:
            antes = anteriores.get(pieza["id"])
            if (
                not permitir_mover_bloqueadas
                and antes is not None
                and antes["bloqueada"]
                and pieza["bloqueada"]
                and pieza["posicion"] != antes["posicion"]
            ):
                raise ValueError(
                    f"La pieza «{antes['titulo']}» está bloqueada: el servidor "
                    "no la mueve ni la redimensiona. Desbloquéala primero."
                )
        if nombre is not None:
            nombre = nombre.strip()
            if not nombre or len(nombre) > 120:
                raise ValueError("Pon un nombre al panel, de hasta 120 caracteres.")
            panel["nombre"] = nombre
        anterior = validar_definicion(panel["definicion"])
        # Cambiar solo filtros/periodo/objetivo es memoria de la
        # persona, no una versión del panel: antes cada cambio
        # dejaba una versión «Recordar periodo, filtros y
        # objetivo» idéntica en piezas (QA entera T4).
        def _sin_estado_filtros(definicion: dict) -> dict:
            copia = deepcopy(definicion)
            for filtro in copia.get("filtros") or []:
                if isinstance(filtro.get("datos"), dict):
                    filtro["datos"].pop("seleccion", None)
            if isinstance(copia.get("arranque"), dict):
                copia["arranque"].pop("interaccion", None)
                # Los valores por defecto que añade la validación al
                # guardar la interacción no son un cambio de panel.
                if copia["arranque"] == {
                    "salida_id": None,
                    "primera_visita_hecha": False,
                    "descartadas": [],
                }:
                    copia.pop("arranque")
            return copia
        solo_filtros = (
            nueva != anterior
            and _sin_estado_filtros(nueva) == _sin_estado_filtros(anterior)
        )
        if nueva != anterior and not solo_filtros:
            versiones = self.repo.listar_versiones_panel_dashboard(panel_id)
            # Nunca dos versiones seguidas idénticas con motivos
            # distintos: si la última ya guarda esta composición,
            # no se duplica en el historial (T4).
            if not versiones or validar_definicion(
                versiones[0]["definicion"]
            ) != anterior:
                self.repo.guardar_version_panel_dashboard(
                    {
                        "id": uuid.uuid4().hex,
                        "panel_id": panel_id,
                        "definicion": anterior,
                        "motivo": (motivo or "Guardado")[:200],
                        "creada_en": datetime.now(UTC),
                    },
                    MAX_VERSIONES_PANEL,
                )
        panel["definicion"] = nueva
        panel["actualizado_en"] = datetime.now(UTC)
        self.repo.guardar_panel_dashboard(panel)
        # La respuesta lleva las cifras del arranque recalculadas:
        # adoptar la definición guardada (solo receta) dejaría la
        # pantalla con «undefined» hasta recargar.
        return self._rellenar_piezas_arranque(
            [self._panel_dashboard_dict(panel)], proyecto_id
        )[0]

    def duplicar_panel_dashboard(self, proyecto_id: str, panel_id: str) -> dict:
        """Copia el panel entero dentro del mismo proyecto."""
        panel = self._panel_o_error(proyecto_id, panel_id)
        return self.crear_panel_dashboard(
            proyecto_id,
            nombre=f"{panel['nombre']} (copia)"[:120],
            definicion=validar_definicion(panel["definicion"]),
        )

    def duplicar_pieza_dashboard(
        self, proyecto_id: str, panel_id: str, pieza_id: str
    ) -> dict:
        """Duplica una pieza del panel, debajo de la original."""
        panel = self._panel_o_error(proyecto_id, panel_id)
        return self.guardar_panel_dashboard(
            proyecto_id,
            panel_id,
            definicion=duplicar_pieza(validar_definicion(panel["definicion"]), pieza_id),
            motivo="Duplicar pieza",
        )

    def copiar_panel_a_proyecto(
        self, proyecto_id: str, panel_id: str, proyecto_destino_id: str
    ) -> dict:
        """Copia la composición a otro proyecto, sin cifras ajenas."""
        panel = self._panel_o_error(proyecto_id, panel_id)
        if proyecto_destino_id == proyecto_id:
            raise ValueError(
                "Elige otro proyecto: copiar al mismo degradaría sus piezas."
            )
        self._proyecto_o_error(proyecto_destino_id)
        return self.crear_panel_dashboard(
            proyecto_destino_id,
            # Nombre genérico: el del origen puede llevar cifras o
            # clientes dentro y no viaja a otro proyecto.
            nombre="Panel copiado",
            definicion=definicion_para_otro_proyecto(validar_definicion(panel["definicion"])),
        )

    def borrar_panel_dashboard(self, proyecto_id: str, panel_id: str) -> None:
        """Borra un panel; el último no se borra, se vacía editando."""
        self._panel_o_error(proyecto_id, panel_id)
        if len(self.repo.listar_paneles_dashboard(proyecto_id)) <= 1:
            raise ValueError(
                "Es el único panel del proyecto: crea otro antes de borrar este, "
                "o déjalo en blanco desde «Editar panel»."
            )
        self.repo.borrar_panel_dashboard(panel_id)

    def versiones_panel_dashboard(self, proyecto_id: str, panel_id: str) -> list[dict]:
        """Historial de versiones del panel, reciente primero."""
        self._panel_o_error(proyecto_id, panel_id)
        return [
            {
                "id": version["id"],
                "motivo": version["motivo"],
                "creada_en": version["creada_en"].isoformat(),
                "num_piezas": len(version["definicion"].get("piezas") or []),
            }
            for version in self.repo.listar_versiones_panel_dashboard(panel_id)
        ]

    def restaurar_version_panel_dashboard(
        self, proyecto_id: str, panel_id: str, version_id: str
    ) -> dict:
        """Vuelve a una versión anterior, guardando la actual antes."""
        self._panel_o_error(proyecto_id, panel_id)
        version = next(
            (
                v
                for v in self.repo.listar_versiones_panel_dashboard(panel_id)
                if v["id"] == version_id
            ),
            None,
        )
        if version is None:
            raise ValueError("Esa versión del panel no existe.")
        return self.guardar_panel_dashboard(
            proyecto_id,
            panel_id,
            definicion=version["definicion"],
            motivo="Antes de restaurar una versión",
            # Volver a una versión es la decisión explícita de la
            # persona: restaura también dónde estaba la bloqueada.
            permitir_mover_bloqueadas=True,
        )

    # -- Fotos históricas del panel (F4 G5, D3 A) -----------------------
    # Foto fechada e inmutable del panel: definición + agregados ya
    # calculados + procedencia/frescura de ese momento. Automática al
    # cerrar cada periodo de comparación (comprobación perezosa al
    # abrir el Dashboard, al ejecutar y al «Actualizar ahora», con su
    # fecha real de toma declarada: sin Programar ni fondo nuevo) y
    # manual con «Guardar foto de hoy» en el detalle C. Retención de
    # 13 meses. La cifra viva nunca se guarda como pintada: se sigue
    # recalculando siempre; la foto sí guarda cifras, es su esencia.

    @staticmethod
    def _salida_principal_panel(definicion: dict) -> str | None:
        """Salida de la que habla el panel, o None si es manual/banco."""
        memoria = definicion.get("arranque") or {}
        if memoria.get("salida_id") and definicion.get("piezas"):
            return memoria["salida_id"]
        for pieza in definicion.get("piezas") or []:
            receta = (pieza.get("opciones") or {}).get("arranque") or {}
            if receta.get("salida_id"):
                return receta["salida_id"]
        for filtro in definicion.get("filtros") or []:
            receta = (filtro.get("opciones") or {}).get("arranque") or {}
            if receta.get("salida_id"):
                return receta["salida_id"]
        return None

    @staticmethod
    def _perfil_contexto_salida(arranque: dict, salida_id: str | None):
        """(perfil, contexto) de una salida en el arranque compuesto."""
        if not salida_id:
            return None, None
        propio = (arranque.get("por_salida") or {}).get(salida_id)
        if propio:
            return propio.get("perfil"), propio.get("contexto")
        perfil = arranque.get("perfil") or {}
        if perfil.get("salida_id") == salida_id:
            return perfil, arranque.get("contexto")
        return None, None

    def _periodo_etiqueta_seleccion(
        self, seleccion: Any, perfil: dict | None
    ) -> str:
        """Periodo que mira la selección, nombrado en llano."""
        rango = (perfil or {}).get("rango_tiempo") or {}
        granularidad = rango.get("granularidad_comparacion")
        periodos = (perfil or {}).get("periodos") or []
        if seleccion in (None, ""):
            return "sin filtro de periodo"
        if seleccion == "todo":
            if rango.get("desde") and rango.get("hasta"):
                desde = str(rango["desde"])[:10]
                hasta = str(rango["hasta"])[:10]
                return (
                    "todo el periodo ("
                    f"{desde[8:]}/{desde[5:7]}/{desde[:4]} a "
                    f"{hasta[8:]}/{hasta[5:7]}/{hasta[:4]})"
                )
            return "todo el periodo"
        if seleccion == "ultimo":
            if periodos and granularidad:
                return etiqueta_periodo_llana(
                    str(periodos[-1]["valor"]), granularidad)
            return "último periodo"
        if granularidad:
            return etiqueta_periodo_llana(str(seleccion), granularidad)
        return str(seleccion)

    @staticmethod
    def _filtros_declarados_foto(definicion: dict, interaccion: dict,
                                periodo_etiqueta: str) -> list[str]:
        """Recorte puesto al guardar la foto, declarado en llano."""
        declarados = [f"Periodo: {periodo_etiqueta}"]
        for filtro in definicion.get("filtros") or []:
            receta = (filtro.get("opciones") or {}).get("arranque") or {}
            seleccion = (filtro.get("datos") or {}).get("seleccion")
            if receta.get("rol") == "filtro_categoria" and seleccion:
                declarados.append(
                    f"{filtro.get('titulo') or receta.get('columna')}: "
                    + ", ".join(str(valor) for valor in seleccion))
            elif receta.get("rol") == "filtro_rango" and isinstance(
                    seleccion, dict) and (
                    seleccion.get("desde") is not None
                    or seleccion.get("hasta") is not None):
                declarados.append(
                    f"{filtro.get('titulo') or receta.get('columna')}: "
                    f"de {seleccion.get('desde')} a {seleccion.get('hasta')}")
        cruce = interaccion.get("cruce")
        if cruce:
            valores = cruce.get("valores") or [cruce.get("valor")]
            declarados.append(
                f"Cruce puesto: {cruce.get('columna')} = "
                + ", ".join(str(valor) for valor in valores)
                + (" (el resto)" if cruce.get("excluir") else ""))
        comparacion = interaccion.get("comparacion")
        if comparacion:
            declarados.append(
                f"Comparación puesta: modo {comparacion.get('modo')}")
        if len(declarados) == 1:
            declarados.append("Sin filtro de categoría, rango ni cruce puestos")
        return declarados

    @staticmethod
    def _cifra_pieza_foto(pieza: dict) -> dict | None:
        """Cifra única de una pieza para comparar, o None si no la hay."""
        datos = pieza.get("datos") or {}
        valor = datos.get("valor")
        if isinstance(valor, int | float) and not isinstance(valor, bool):
            return {
                "valor": float(valor),
                "valor_formateado": datos.get("valor_formateado"),
                "etiqueta": datos.get("etiqueta"),
                "formato": datos.get("formato"),
                "moneda": datos.get("moneda"),
                "decimales": datos.get("decimales") or 0,
                "comparacion": _jsonable_foto(datos.get("comparacion")),
            }
        totales = (datos.get("extras") or {}).get("totales_filtrado") or {}
        if isinstance(totales.get("filas"), int | float):
            return {
                "valor": float(totales["filas"]),
                "valor_formateado": _numero_llano_foto(totales["filas"]),
                "etiqueta": "filas del detalle",
                "formato": "numero",
                "moneda": None,
                "decimales": 0,
                "comparacion": None,
            }
        return None

    def _componer_foto_panel(
        self,
        proyecto_id: str,
        panel: dict,
        disparador: str,
        arranque: dict | None = None,
        periodo_cierre: dict | None = None,
    ) -> dict:
        """Compone la foto (definición + agregados + procedencia).

        Los agregados son los mismos que se pintan: se recalculan con
        ``_rellenar_piezas_arranque`` respetando filtros/cruce/
        comparación puestos. En la automática la selección de periodo
        se fija al periodo cerrado que la foto nombra, y queda
        declarado en la procedencia. Sin secretos de ``detalle`` ni
        ids técnicos: la procedencia sale del contexto G1/G2 ya
        filtrado por lista blanca.
        """
        if arranque is None:
            arranque = self._arranque_dashboard(proyecto_id)
        definicion = validar_definicion(deepcopy(panel["definicion"]))
        if disparador == "cierre" and periodo_cierre:
            for filtro in definicion.get("filtros") or []:
                receta = (filtro.get("opciones") or {}).get("arranque") or {}
                if receta.get("rol") == "filtro_periodo":
                    filtro.setdefault("datos", {})["seleccion"] = (
                        periodo_cierre["clave"])
        salida_principal = self._salida_principal_panel(definicion)
        perfil_principal, _contexto_principal = self._perfil_contexto_salida(
            arranque, salida_principal)
        interaccion = interaccion_de_definicion(definicion)
        if disparador == "cierre" and periodo_cierre:
            periodo_etiqueta = periodo_cierre["etiqueta"]
        else:
            periodo_etiqueta = self._periodo_etiqueta_seleccion(
                interaccion["seleccion_periodo"], perfil_principal)
        panel_foto = {"definicion": deepcopy(definicion)}
        perfiles = {}
        for salida_id, propio in (arranque.get("por_salida") or {}).items():
            if propio.get("perfil"):
                perfiles[salida_id] = propio["perfil"]
        if (arranque.get("perfil") or {}).get("salida_id"):
            perfiles[arranque["perfil"]["salida_id"]] = arranque["perfil"]
        self._rellenar_piezas_arranque(
            [panel_foto], proyecto_id,
            finales=arranque.get("_finales"), perfiles=perfiles)
        agregados = []
        for pieza in panel_foto["definicion"].get("piezas") or []:
            receta = (pieza.get("opciones") or {}).get("arranque") or {}
            datos, acotado = _acotar_agregado_foto(
                _jsonable_foto(pieza.get("datos") or {}))
            es_detalle = receta.get("rol") == "detalle" or (
                pieza.get("tipo") == "tabla" and acotado)
            declaracion = None
            if es_detalle:
                declaracion = (
                    "Pieza de detalle: la foto guarda su resumen/"
                    "agregado; las filas fila a fila no se conservan.")
            elif acotado:
                declaracion = (
                    "Serie/desglose acotado en la foto a "
                    f"{_MAX_ELEMENTOS_AGREGADO_FOTO} elementos; el "
                    "resto no se conserva.")
            elif not receta.get("rol"):
                declaracion = (
                    "Pieza manual o de banco: se guarda el agregado "
                    "que enseñaba, tal como lo calculó su productor.")
            agregados.append({
                "id": pieza["id"],
                "titulo": pieza.get("titulo"),
                "tipo": pieza.get("tipo"),
                "rol": receta.get("rol"),
                "receta": {
                    "rol": receta.get("rol"),
                    "medida": receta.get("medida"),
                    "columna": receta.get("columna"),
                    "agregacion": receta.get("agregacion"),
                },
                "datos": datos,
                "cifra": self._cifra_pieza_foto(pieza),
                "resumen": (pieza.get("datos") or {}).get("resumen")
                or (pieza.get("datos") or {}).get("mensaje")
                or (pieza.get("datos") or {}).get("texto"),
                "sin_filas": bool(es_detalle),
                "declaracion": declaracion,
            })
        # Definición guardada: receta y estado de la persona; la cifra
        # de las piezas de arranque vive en agregados, no pintada en
        # la definición (contrato F0). Las manuales conservan lo suyo.
        definicion_guardada = deepcopy(panel_foto["definicion"])
        for pieza in definicion_guardada.get("piezas") or []:
            receta = (pieza.get("opciones") or {}).get("arranque") or {}
            if receta.get("rol"):
                pieza["datos"] = {}
        tomada_en = self._ahora()
        salidas_procedencia = []
        salida_ids = []
        for pieza in definicion.get("piezas") or []:
            receta = (pieza.get("opciones") or {}).get("arranque") or {}
            if receta.get("salida_id") and receta["salida_id"] not in salida_ids:
                salida_ids.append(receta["salida_id"])
        if salida_principal and salida_principal not in salida_ids:
            salida_ids.insert(0, salida_principal)
        for salida_id in salida_ids:
            _perfil, contexto = self._perfil_contexto_salida(arranque, salida_id)
            if not contexto:
                continue
            reloj = contexto.get("reloj") or {}
            salidas_procedencia.append({
                "salida": contexto.get("que_se_mira"),
                "periodo": contexto.get("periodo"),
                "frescura": contexto.get("frescura"),
                "ejecutado_en": contexto.get("ejecutado_en"),
                "llegada_en": contexto.get("llegada_en"),
                "procedencia": contexto.get("procedencia"),
                "fuentes": [
                    {
                        "nombre": fuente.get("nombre"),
                        "origen": fuente.get("origen"),
                        "de_donde": fuente.get("de_donde"),
                        "llegada_en": fuente.get("llegada_en"),
                        "num_filas": fuente.get("num_filas"),
                        "sin_cargar": bool(fuente.get("sin_cargar")),
                    }
                    for fuente in (reloj.get("fuentes")
                                   or contexto.get("fuentes") or [])
                ],
            })
        procedencia = {
            "panel_nombre": panel["nombre"],
            "disparador": disparador,
            "periodo_etiqueta": periodo_etiqueta,
            "clave_periodo": (periodo_cierre or {}).get("clave")
            if disparador == "cierre" else None,
            "granularidad": (periodo_cierre or {}).get("granularidad")
            if disparador == "cierre" else None,
            "tomada_en": tomada_en.isoformat(),
            "zona": "Europe/Madrid",
            "filtros_declarados": self._filtros_declarados_foto(
                definicion, interaccion, periodo_etiqueta),
            "interaccion": _jsonable_foto({
                "seleccion_periodo": interaccion["seleccion_periodo"],
                "filtros_extra": interaccion["filtros_extra"],
                "cruce": interaccion["cruce"],
                "comparacion": interaccion["comparacion"],
            }),
            "salidas": salidas_procedencia,
            "nota": (
                "Foto automática del cierre: se comprobó al abrir el "
                "Dashboard, al ejecutar o al actualizar, y se tomó el "
                + self._momento_madrid_texto(tomada_en)
                + f" para el periodo {periodo_etiqueta}. Si la "
                "aplicación estaba cerrada en el cierre, la foto "
                "refleja los datos tal como estaban al tomarse y su "
                "procedencia lo deja ver; nunca se fecha atrás."
                if disparador == "cierre" else
                "Foto manual guardada por ti el "
                + self._momento_madrid_texto(tomada_en) + "."),
        }
        if not salidas_procedencia:
            procedencia["nota"] += (
                " Panel sin salida de arranque: las piezas manuales o "
                "de banco guardan el agregado que enseñaban.")
        foto = {
            "id": uuid.uuid4().hex,
            "panel_id": panel["id"],
            "proyecto_id": proyecto_id,
            "disparador": disparador,
            "clave_periodo": procedencia["clave_periodo"],
            "granularidad": procedencia["granularidad"],
            "periodo_etiqueta": periodo_etiqueta,
            "tomada_en": tomada_en,
            "definicion": _jsonable_foto(definicion_guardada),
            "agregados": agregados,
            "procedencia": procedencia,
            "version_esquema": 1,
        }
        foto["tamano_bytes"] = len(json.dumps(
            {"definicion": foto["definicion"], "agregados": agregados,
             "procedencia": procedencia},
            ensure_ascii=False).encode("utf-8"))
        return foto

    def _purgar_fotos_caducadas(self, panel_id: str) -> int:
        """Purga las fotos de más de 13 meses del panel (retención D3)."""
        limite = _sumar_meses(self._ahora(), -RETENCION_MESES_FOTO_PANEL)
        return self.repo.purgar_fotos_panel_dashboard(panel_id, limite)

    def _guardar_foto_compuesta(self, foto: dict) -> bool:
        """Guarda la foto componiendo cuota/tamaño declarados.

        Raises:
            ValueError: en llano si se alcanza el límite de fotos por
                panel o el tamaño máximo de una foto.
        """
        if foto["tamano_bytes"] > MAX_BYTES_FOTO_PANEL:
            raise ValueError(
                "Esta foto pesaría "
                f"{_numero_llano_foto(foto['tamano_bytes'])} bytes y el "
                f"límite por foto es {_numero_llano_foto(MAX_BYTES_FOTO_PANEL)} "
                "bytes: no se ha guardado. Quita piezas del panel o "
                "acota sus series y vuelve a intentarlo; las fotos ya "
                "guardadas no se tocan.")
        self._purgar_fotos_caducadas(foto["panel_id"])
        existentes = self.repo.listar_fotos_panel_dashboard(foto["panel_id"])
        if foto["disparador"] == "cierre" and any(
                otra["disparador"] == "cierre"
                and otra["clave_periodo"] == foto["clave_periodo"]
                and otra["granularidad"] == foto["granularidad"]
                for otra in existentes):
            return False
        if len(existentes) >= MAX_FOTOS_PANEL:
            raise ValueError(
                f"Este panel ya tiene {MAX_FOTOS_PANEL} fotos históricas "
                "guardadas, que es el límite por panel: no se ha "
                "guardado otra. Las fotos se purgan solas al cumplir "
                f"{RETENCION_MESES_FOTO_PANEL} meses; hasta entonces el "
                "histórico sigue disponible para comparar.")
        return self.repo.guardar_foto_panel_dashboard(foto)

    def guardar_foto_panel(self, proyecto_id: str, panel_id: str) -> dict:
        """«Guardar foto de hoy»: foto manual del panel que se mira."""
        self._proyecto_o_error(proyecto_id)
        panel = self._panel_o_error(proyecto_id, panel_id)
        if not validar_definicion(panel["definicion"]).get("piezas"):
            raise ValueError(
                "Este panel no tiene piezas: añade alguna antes de "
                "guardar su foto de hoy. No se ha guardado nada.")
        foto = self._componer_foto_panel(proyecto_id, panel, "manual")
        if not self._guardar_foto_compuesta(foto):
            raise ValueError(
                "No se ha podido guardar la foto de hoy; vuelve a "
                "intentarlo. Las fotos ya guardadas no se tocan.")
        resumen = self._resumen_foto_panel(foto)
        resumen["anuncio"] = (
            f"Foto de hoy guardada del panel «{panel['nombre']}» el "
            + self._momento_madrid_texto(foto["tomada_en"])
            + f" ({foto['periodo_etiqueta']}). Queda en el histórico "
            "del panel y no cambiará aunque el origen se corrija.")
        return resumen

    def _resumen_foto_panel(self, foto: dict) -> dict:
        """Foto en llano para listar/comparar, sin ids técnicos ajenos."""
        procedencia = foto.get("procedencia") or {}
        return {
            "id": foto["id"],
            "disparador": foto["disparador"],
            "disparador_texto": (
                "automática al cerrar el periodo"
                if foto["disparador"] == "cierre" else "manual, de hoy"),
            "clave_periodo": foto.get("clave_periodo"),
            "granularidad": foto.get("granularidad"),
            "periodo_etiqueta": foto["periodo_etiqueta"],
            "tomada_en": foto["tomada_en"].isoformat()
            if isinstance(foto["tomada_en"], datetime) else foto["tomada_en"],
            "tomada_texto": self._momento_madrid_texto(
                foto["tomada_en"]
                if isinstance(foto["tomada_en"], datetime)
                else datetime.fromisoformat(str(foto["tomada_en"]))),
            "tamano_bytes": int(foto.get("tamano_bytes") or 0),
            "num_piezas": len(foto.get("agregados") or []),
            "filtros_declarados": procedencia.get("filtros_declarados") or [],
            "procedencia": {
                "salidas": procedencia.get("salidas") or [],
                "nota": procedencia.get("nota") or "",
                "zona": procedencia.get("zona") or "Europe/Madrid",
            },
            "piezas": [
                {
                    "id": agregado.get("id"),
                    "titulo": agregado.get("titulo"),
                    "cifra": agregado.get("cifra"),
                    "resumen": agregado.get("resumen"),
                    "sin_filas": bool(agregado.get("sin_filas")),
                    "declaracion": agregado.get("declaracion"),
                }
                for agregado in foto.get("agregados") or []
            ],
        }

    def _estado_foto_automatica(
        self, panel: dict, arranque: dict, fotos: list[dict]
    ) -> dict:
        """Qué pasa con la foto automática de este panel, en llano."""
        definicion = validar_definicion(panel["definicion"])
        salida_id = self._salida_principal_panel(definicion)
        if not salida_id:
            return {"puede": False, "texto": (
                "Este panel no sale de una salida con periodo de "
                "comparación (piezas manuales o de banco), así que no "
                "hay foto automática al cerrar el periodo. La foto "
                "manual de hoy sigue disponible si hay piezas.")}
        perfil, _contexto = self._perfil_contexto_salida(arranque, salida_id)
        if perfil is None:
            return {"puede": False, "texto": (
                "La salida de este panel ya no está en el proyecto, "
                "así que no hay foto automática al cerrar el periodo. "
                "La foto manual de hoy sigue disponible si hay piezas.")}
        ahora_madrid = self._ahora().astimezone(ZoneInfo("Europe/Madrid"))
        periodo = periodo_cerrado_para_foto(perfil, ahora_madrid)
        if periodo.get("motivo"):
            return {"puede": False, "texto": periodo["motivo"]}
        guardada = next((
            foto for foto in fotos
            if foto["disparador"] == "cierre"
            and foto["clave_periodo"] == periodo["clave"]
            and foto["granularidad"] == periodo["granularidad"]), None)
        if guardada is not None:
            return {
                "puede": True,
                "periodo_etiqueta": periodo["etiqueta"],
                "texto": (
                    f"Foto automática de {periodo['etiqueta']} guardada "
                    "el " + self._momento_madrid_texto(guardada["tomada_en"])
                    + " (fecha real de toma; el periodo que cubre es "
                    f"{periodo['etiqueta']}). La siguiente se guardará "
                    "cuando cierre el próximo periodo y se abra el "
                    "Dashboard, se ejecute o se actualice."),
            }
        return {
            "puede": True,
            "periodo_etiqueta": periodo["etiqueta"],
            "texto": (
                f"El periodo {periodo['etiqueta']} ya cerró y aún no "
                "tiene foto automática: se guardará al abrir el "
                "Dashboard, al ejecutar o al actualizar, con su fecha "
                "real de toma declarada. Sin la aplicación en marcha "
                "en el cierre no se puede tomar en ese instante, y "
                "nunca se fecha atrás."),
        }

    def comprobar_fotos_cierre(
        self,
        proyecto_id: str,
        paneles: list[dict] | None = None,
        arranque: dict | None = None,
    ) -> list[dict]:
        """Comprobación perezosa de la foto de cierre (D3 A).

        Se llama al abrir el Dashboard, tras ejecutar y tras
        «Actualizar ahora». No ejecuta ni recarga nada por sí misma:
        lee el resultado guardado, como el resto del Dashboard. Una
        por panel y periodo cerrado (idempotente). Devuelve las
        fotos creadas en esta comprobación, resumidas.
        """
        if paneles is None:
            paneles = [
                self._panel_dashboard_dict(panel)
                for panel in self.repo.listar_paneles_dashboard(proyecto_id)
            ]
        guardados = [p for p in paneles if p.get("guardado", True)
                     and p.get("id") != "por-defecto"]
        if not guardados:
            return []
        if arranque is None:
            arranque = self._arranque_dashboard(proyecto_id)
        ahora_madrid = self._ahora().astimezone(ZoneInfo("Europe/Madrid"))
        creadas = []
        for panel in guardados:
            try:
                self._purgar_fotos_caducadas(panel["id"])
                definicion = validar_definicion(panel["definicion"])
                if not definicion.get("piezas"):
                    continue
                salida_id = self._salida_principal_panel(definicion)
                perfil, _contexto = self._perfil_contexto_salida(
                    arranque, salida_id)
                if perfil is None:
                    continue
                periodo = periodo_cerrado_para_foto(perfil, ahora_madrid)
                if periodo.get("motivo"):
                    continue
                existentes = self.repo.listar_fotos_panel_dashboard(panel["id"])
                if any(foto["disparador"] == "cierre"
                       and foto["clave_periodo"] == periodo["clave"]
                       and foto["granularidad"] == periodo["granularidad"]
                       for foto in existentes):
                    continue
                foto = self._componer_foto_panel(
                    proyecto_id,
                    {"id": panel["id"], "nombre": panel["nombre"],
                     "definicion": definicion},
                    "cierre", arranque=arranque, periodo_cierre=periodo)
                if self._guardar_foto_compuesta(foto):
                    resumen = self._resumen_foto_panel(foto)
                    resumen["panel_nombre"] = panel["nombre"]
                    resumen["anuncio"] = (
                        f"Foto automática de {periodo['etiqueta']} "
                        f"guardada del panel «{panel['nombre']}» el "
                        + self._momento_madrid_texto(foto["tomada_en"])
                        + " (fecha real de toma). Queda en el histórico "
                        "del panel.")
                    creadas.append(resumen)
            except ValueError:
                # Cuota/tamaño alcanzados: la foto no se guarda y el
                # histórico lo declara al listar; abrir el Dashboard
                # no se rompe por ello.
                continue
        return creadas

    def listar_fotos_panel(self, proyecto_id: str, panel_id: str) -> dict:
        """Histórico del panel: fotos, retención y estado automático."""
        self._proyecto_o_error(proyecto_id)
        panel = self._panel_o_error(proyecto_id, panel_id)
        self._purgar_fotos_caducadas(panel_id)
        fotos = self.repo.listar_fotos_panel_dashboard(panel_id)
        arranque = self._arranque_dashboard(proyecto_id)
        mas_antigua_hasta = None
        if fotos:
            # Desde la toma más antigua real, no desde la posición
            # en la lista: si el orden de inserción no coincide con
            # el de toma, «se conserva hasta» mentiría (QA 0.11.143).
            mas_antigua_hasta = _sumar_meses(
                min(foto["tomada_en"] for foto in fotos),
                RETENCION_MESES_FOTO_PANEL)
        definicion = validar_definicion(panel["definicion"])
        return {
            "panel": {
                "id": panel["id"],
                "nombre": panel["nombre"],
                "num_piezas": len(definicion.get("piezas") or []),
            },
            "fotos": [self._resumen_foto_panel(foto) for foto in fotos],
            "retencion": {
                "meses": RETENCION_MESES_FOTO_PANEL,
                "texto": (
                    f"Se conservan las fotos de los últimos "
                    f"{RETENCION_MESES_FOTO_PANEL} meses desde su fecha "
                    "de toma (automáticas y manuales por igual); la "
                    "que cumple más de "
                    f"{RETENCION_MESES_FOTO_PANEL} meses se purga al "
                    "guardar o listar fotos."
                    + (
                        " La más antigua se conserva hasta el "
                        + self._momento_madrid_texto(mas_antigua_hasta)
                        + "." if mas_antigua_hasta else
                        " Todavía no hay ninguna foto guardada: el "
                        "histórico nace vacío.")),
                "mas_antigua_hasta": (
                    mas_antigua_hasta.isoformat() if mas_antigua_hasta else None),
            },
            "automatica": self._estado_foto_automatica(panel, arranque, fotos),
            "limite_automatica": (
                "La foto automática se comprueba al abrir el Dashboard, "
                "al ejecutar y al «Actualizar ahora»: si la aplicación "
                "estaba cerrada en el cierre, se toma entonces con los "
                "datos tal como estén y declara su fecha real de toma "
                "y el periodo que cubre. Nunca se fecha atrás."),
            "limites": {
                "max_fotos": MAX_FOTOS_PANEL,
                "max_bytes_foto": MAX_BYTES_FOTO_PANEL,
                "cuantas": len(fotos),
                "texto": (
                    f"Límite acotado: hasta {MAX_FOTOS_PANEL} fotos por "
                    "panel y "
                    f"{_numero_llano_foto(MAX_BYTES_FOTO_PANEL)} bytes "
                    "por foto; si se alcanza, se declara y no se guarda "
                    "otra hasta que la retención purgue las caducadas."),
            },
        }

    @staticmethod
    def _recorte_foto(interaccion: dict) -> str:
        """Firma del recorte (sin periodo): filtros, cruce, comparación."""
        return json.dumps({
            "filtros_extra": interaccion.get("filtros_extra") or [],
            "comparacion": interaccion.get("comparacion"),
        }, ensure_ascii=False, sort_keys=True, default=str)

    def comparar_foto_panel(
        self, proyecto_id: str, panel_id: str, foto_id: str
    ) -> dict:
        """Lo vivo de hoy contra una foto, pieza a pieza, a mano.

        Empareja por id de pieza; sin pareja o con receta distinta se
        declara, sin cifra inventada. Si el recorte de filtros/cruce
        de la foto no es el de hoy, no se resta como si lo fuera. La
        foto nunca sustituye a la cifra viva ni a la comparación con
        el periodo anterior vivo: son dos verdades fechadas.
        """
        self._proyecto_o_error(proyecto_id)
        panel = self._panel_o_error(proyecto_id, panel_id)
        foto = self.repo.obtener_foto_panel_dashboard(foto_id)
        if foto is None or foto["panel_id"] != panel_id \
                or foto["proyecto_id"] != proyecto_id:
            raise ValueError("Esa foto histórica no existe en este panel.")
        arranque = self._arranque_dashboard(proyecto_id)
        definicion_viva = validar_definicion(deepcopy(panel["definicion"]))
        panel_vivo = {"definicion": deepcopy(definicion_viva)}
        perfiles = {}
        for salida_id, propio in (arranque.get("por_salida") or {}).items():
            if propio.get("perfil"):
                perfiles[salida_id] = propio["perfil"]
        if (arranque.get("perfil") or {}).get("salida_id"):
            perfiles[arranque["perfil"]["salida_id"]] = arranque["perfil"]
        self._rellenar_piezas_arranque(
            [panel_vivo], proyecto_id,
            finales=arranque.get("_finales"), perfiles=perfiles)
        salida_principal = self._salida_principal_panel(definicion_viva)
        perfil_principal, _ctx = self._perfil_contexto_salida(
            arranque, salida_principal)
        interaccion_viva = interaccion_de_definicion(definicion_viva)
        periodo_vivo = self._periodo_etiqueta_seleccion(
            interaccion_viva["seleccion_periodo"], perfil_principal)
        interaccion_foto = (foto.get("procedencia") or {}).get(
            "interaccion") or {}
        recorte_distinto = self._recorte_foto(
            interaccion_foto) != self._recorte_foto(interaccion_viva)
        agregados_foto = {a["id"]: a for a in foto.get("agregados") or []}
        filas = []
        vistos = set()
        for pieza in panel_vivo["definicion"].get("piezas") or []:
            vistos.add(pieza["id"])
            receta = (pieza.get("opciones") or {}).get("arranque") or {}
            cifra_hoy = self._cifra_pieza_foto(pieza)
            agregado = agregados_foto.get(pieza["id"])
            base = {
                "pieza_id": pieza["id"],
                "titulo": pieza.get("titulo"),
                "hoy": {
                    "cifra": cifra_hoy,
                    "resumen": (pieza.get("datos") or {}).get("resumen")
                    or (pieza.get("datos") or {}).get("mensaje")
                    or (pieza.get("datos") or {}).get("texto"),
                    "periodo": periodo_vivo,
                },
                "foto": None,
                "diferencia": None,
                "declaracion": None,
            }
            if agregado is None:
                base["estado"] = "sin_pareja_en_foto"
                base["declaracion"] = (
                    "Pieza añadida después de la foto: no tiene pareja "
                    "en la foto y no se inventa su cifra de entonces.")
                filas.append(base)
                continue
            base["foto"] = {
                "cifra": agregado.get("cifra"),
                "resumen": agregado.get("resumen"),
                "periodo": foto["periodo_etiqueta"],
                "tomada_texto": self._momento_madrid_texto(foto["tomada_en"]),
            }
            receta_foto = agregado.get("receta") or {}
            receta_viva = {
                "rol": receta.get("rol"),
                "medida": receta.get("medida"),
                "columna": receta.get("columna"),
                "agregacion": receta.get("agregacion"),
            }
            if receta_foto != receta_viva:
                base["estado"] = "receta_distinta"
                base["declaracion"] = (
                    "La receta de esta pieza cambió desde la foto: se "
                    "enseñan las dos cifras fechadas, pero no se restan "
                    "como si fueran la misma cifra.")
                filas.append(base)
                continue
            base["estado"] = "pareja"
            cifra_foto = agregado.get("cifra")
            if recorte_distinto:
                base["declaracion"] = (
                    "Las cifras no son del mismo recorte (filtros o "
                    "cruce distintos entre la foto y hoy): se enseñan "
                    "fechadas y no se restan como si lo fueran. Pon "
                    "el mismo recorte que declara la foto para ver la "
                    "diferencia.")
            elif cifra_hoy and cifra_foto:
                diferencia = cifra_hoy["valor"] - cifra_foto["valor"]
                decimales = int(cifra_hoy.get("decimales") or 0)
                signo = "+" if diferencia > 0 else ""
                texto = signo + _numero_llano_foto(diferencia, decimales)
                if cifra_hoy.get("moneda") == "EUR":
                    texto += " €"
                elif cifra_hoy.get("formato") == "porcentaje":
                    texto += " %"
                base["diferencia"] = {"valor": diferencia, "texto": texto}
            else:
                base["declaracion"] = (
                    "Esta pieza no tiene una cifra única comparable "
                    "(serie, desglose o aviso): su agregado guardado "
                    "queda en la foto y hoy se enseña el vivo, sin "
                    "restar lo que no es una sola cifra.")
            filas.append(base)
        for agregado in foto.get("agregados") or []:
            if agregado["id"] in vistos:
                continue
            filas.append({
                "pieza_id": agregado["id"],
                "titulo": agregado.get("titulo"),
                "estado": "sin_pareja_hoy",
                "hoy": None,
                "foto": {
                    "cifra": agregado.get("cifra"),
                    "resumen": agregado.get("resumen"),
                    "periodo": foto["periodo_etiqueta"],
                    "tomada_texto": self._momento_madrid_texto(
                        foto["tomada_en"]),
                },
                "diferencia": None,
                "declaracion": (
                    "Pieza quitada desde la foto: se declara con su "
                    "cifra de entonces, sin inventar la de hoy."),
            })
        return {
            "panel": {"id": panel["id"], "nombre": panel["nombre"]},
            "foto": self._resumen_foto_panel(foto),
            "periodo_vivo": periodo_vivo,
            "recorte_distinto": recorte_distinto,
            "declaracion": (
                "Comparación contra la foto de "
                + self._momento_madrid_texto(foto["tomada_en"])
                + f" ({foto['periodo_etiqueta']}). La cabecera y el "
                "reloj siguen diciendo la frescura viva de hoy; la "
                "foto se nombra siempre con su fecha y no sustituye "
                "a la cifra viva ni a la comparación con el periodo "
                "anterior vivo."),
            "filas": filas,
        }

    # -- Foto de exportación (F5 G1, D1/D2/D7 recomendadas) ------------
    # Una sola foto, cuatro documentos: la verdad congelada se
    # compone aquí, en servidor, desde el estado vivo que se está
    # viendo (definición que manda el cliente, como recalcular/
    # detalle F3) y con el mismo productor que pinta la pantalla
    # (_rellenar_piezas_arranque). Los formatos G2-G5 visten esta
    # foto, la ventana A la declara y compartir (G6) registra la
    # exportación completada en la actividad (D8); sin marca
    # persistente de personales (F7) y sin tocar Programar. La
    # foto no se persiste: es
    # documento que sale, no histórico (ese es la foto F4).

    @staticmethod
    def _acotar_listas_exportacion(valor: Any) -> tuple[Any, bool]:
        """Listas de la foto acotadas a 500, declarado si se acota."""
        if isinstance(valor, dict):
            acotado = False
            salida = {}
            for clave, item in valor.items():
                nuevo, recortado = Servicio._acotar_listas_exportacion(item)
                salida[clave] = nuevo
                acotado = acotado or recortado
            return salida, acotado
        if isinstance(valor, list):
            acotado = len(valor) > _MAX_ELEMENTOS_AGREGADO_FOTO
            salida = []
            for item in valor[:_MAX_ELEMENTOS_AGREGADO_FOTO]:
                nuevo, recortado = Servicio._acotar_listas_exportacion(item)
                salida.append(nuevo)
                acotado = acotado or recortado
            return salida, acotado
        return valor, False

    def componer_foto_exportacion(
        self,
        proyecto_id: str,
        panel_id: str,
        definicion: Any = None,
        confirmar_datos_viejos: bool = False,
        incluir_personales: bool = False,
        foto_comparada_id: str | None = None,
    ) -> dict:
        """Foto de exportación del panel tal como se está viendo.

        Args:
            proyecto_id: id del proyecto.
            panel_id: id del panel visible (todo panel: D1).
            definicion: definición viva tal como se ve (periodo,
                filtros, cruce y comparación puestos, sin guardar);
                sin ella se usa la guardada.
            confirmar_datos_viejos: ``True`` solo si quien exporta
                aceptó exportar con fuente tarde, cambios sin
                ejecutar o sin ejecutar (D7); sin confirmar se
                rechaza en llano y no hay foto.
            incluir_personales: ``True`` solo si se pidió
                expresamente incluir columnas personales (D2); por
                defecto van ocultas y listadas.
            foto_comparada_id: foto histórica F4 contra la que se
                está comparando, si la hay; se congela entera.

        Returns:
            Dict foto: proyecto/panel, fecha de exportación,
            contexto y recorte declarado, piezas en su orden con
            sus datos ya calculados, detalle con total y muestra,
            procedencia/frescura por salida, avisos de datos,
            personales ocultados o incluidos y límites declarados.
            Sin enlaces, sin secretos y sin ids técnicos de salida
            o fuente: insumo de archivo local.

        Raises:
            ValueError: en llano si el panel no existe, no tiene
                piezas, los datos van viejos sin confirmar o la
                foto comparada no es de este panel.
        """
        if not isinstance(confirmar_datos_viejos, bool) \
                or not isinstance(incluir_personales, bool):
            raise ValueError(
                "Confirmar los datos viejos e incluir personales "
                "tienen que venir como sí o no.")
        proyecto = self._proyecto_o_error(proyecto_id)
        panel = self._panel_o_error(proyecto_id, panel_id)
        definicion_viva = validar_definicion(deepcopy(
            definicion if definicion is not None else panel["definicion"]))
        if not definicion_viva.get("piezas"):
            raise ValueError(
                "Este panel no tiene piezas: añade alguna antes de "
                "exportar su foto. No se ha compuesto nada.")
        foto_comparada = None
        if foto_comparada_id:
            foto_comparada = self.repo.obtener_foto_panel_dashboard(
                foto_comparada_id)
            if foto_comparada is None \
                    or foto_comparada["panel_id"] != panel_id \
                    or foto_comparada["proyecto_id"] != proyecto_id:
                raise ValueError(
                    "Esa foto histórica no existe en este panel: no "
                    "se ha compuesto la foto de exportación.")
        arranque = self._arranque_dashboard(proyecto_id)
        finales = arranque.get("_finales") or {}
        perfiles: dict = {}
        for salida_id, propio in (arranque.get("por_salida") or {}).items():
            if propio.get("perfil"):
                perfiles[salida_id] = propio["perfil"]
        if (arranque.get("perfil") or {}).get("salida_id"):
            perfiles[arranque["perfil"]["salida_id"]] = arranque["perfil"]
        interaccion = interaccion_de_definicion(definicion_viva)
        salida_principal = self._salida_principal_panel(definicion_viva)
        perfil_principal, contexto_principal = self._perfil_contexto_salida(
            arranque, salida_principal)
        # Periodo no ofrecido: rechazo en llano antes de componer
        # (corrección QA final2 0.11.147 P16). Una clave de otra
        # granularidad o inventada no debe explotar en inglés ni
        # componer fingiendo un recorte que la pantalla no ofrece.
        seleccion_periodo = interaccion["seleccion_periodo"]
        if perfil_principal is not None and seleccion_periodo \
                not in (None, "", "todo", "ultimo"):
            ofrecidos = (perfil_principal.get("periodos") or [])
            if seleccion_periodo not in [
                    periodo.get("valor") for periodo in ofrecidos]:
                etiquetas = ", ".join(
                    str(periodo.get("etiqueta") or periodo.get("valor"))
                    for periodo in ofrecidos)
                raise ValueError(
                    "Ese periodo no está entre los periodos que "
                    "ofrecen los datos de este panel"
                    + (f" ({etiquetas})" if etiquetas else "")
                    + ": elige uno de los periodos ofrecidos o todo "
                    "el periodo. No se ha compuesto ninguna foto.")
        periodo_etiqueta = self._periodo_etiqueta_seleccion(
            interaccion["seleccion_periodo"], perfil_principal)
        # Salidas que alimentan el panel (piezas y filtros), en orden.
        salida_ids: list[str] = []
        for elemento in (definicion_viva.get("piezas") or []) \
                + (definicion_viva.get("filtros") or []):
            receta = (elemento.get("opciones") or {}).get("arranque") or {}
            if receta.get("salida_id") \
                    and receta["salida_id"] not in salida_ids:
                salida_ids.append(receta["salida_id"])
        if salida_principal and salida_principal not in salida_ids:
            salida_ids.insert(0, salida_principal)
        # Procedencia y frescura F4 por salida, leídas del contexto
        # ya calculado (nunca recalculadas por otro camino), y
        # avisos de datos viejos D7 antes de componer nada.
        salidas_procedencia = []
        avisos_datos: list[str] = []
        for salida_id in salida_ids:
            perfil, contexto = self._perfil_contexto_salida(
                arranque, salida_id)
            if not contexto:
                avisos_datos.append(
                    "Una salida de la que salía una pieza ya no está "
                    "en el proyecto: esa pieza entra como aviso en "
                    "su hueco, sin cifra inventada.")
                continue
            reloj = contexto.get("reloj") or {}
            estado_codigo = reloj.get("estado_codigo") or (
                (perfil or {}).get("estado_datos") or {}).get("codigo")
            nombre_salida = contexto.get("que_se_mira") or "salida"
            avisos_salida: list[str] = []
            for fuente in reloj.get("fuentes") \
                    or contexto.get("fuentes") or []:
                nombre_fuente = fuente.get("nombre") or "Fuente"
                if fuente.get("sin_cargar") or not fuente.get("llegada_en"):
                    avisos_salida.append(
                        f"La fuente «{nombre_fuente}» aún sin cargar: "
                        f"la salida «{nombre_salida}» no cuenta con "
                        "sus datos todavía.")
                elif fuente.get("tarde"):
                    llegada_texto = self._momento_madrid_desde_iso(
                        fuente.get("llegada_en"))
                    avisos_salida.append(
                        f"La fuente «{nombre_fuente}» llega tarde: "
                        "esperabas datos nuevos y la última llegada "
                        + (f"fue el {llegada_texto}."
                           if llegada_texto else
                           "no es de hoy."))
            if estado_codigo == "sin_ejecutar":
                avisos_salida.append(
                    f"La salida «{nombre_salida}» está sin ejecutar: "
                    "no hay cifras de hoy que congelar de ella.")
            elif estado_codigo == "cambios_sin_ejecutar" \
                    and not reloj.get("solo_recarga_identica"):
                ejecutado_texto = self._momento_madrid_desde_iso(
                    contexto.get("ejecutado_en"))
                avisos_salida.append(
                    f"Hay cambios sin ejecutar en la salida "
                    f"«{nombre_salida}»: lo que se ve es de la "
                    "ejecución anterior"
                    + (f" ({ejecutado_texto})"
                       if ejecutado_texto else "") + ".")
            elif estado_codigo not in (None, "actual"):
                avisos_salida.append(
                    f"La salida «{nombre_salida}» no está al día: "
                    f"{reloj.get('estado_etiqueta') or estado_codigo}.")
            avisos_datos.extend(avisos_salida)
            salidas_procedencia.append({
                "salida": nombre_salida,
                "periodo": contexto.get("periodo"),
                "frescura": contexto.get("frescura"),
                "ejecutado_en": contexto.get("ejecutado_en"),
                "ejecutado_texto": self._momento_madrid_desde_iso(
                    contexto.get("ejecutado_en")),
                "llegada_en": contexto.get("llegada_en"),
                "llegada_texto": self._momento_madrid_desde_iso(
                    contexto.get("llegada_en")),
                "estado_codigo": estado_codigo,
                "estado_etiqueta": reloj.get("estado_etiqueta"),
                "procedencia": contexto.get("procedencia"),
                "fuentes": [
                    {
                        "nombre": fuente.get("nombre"),
                        "origen": fuente.get("origen"),
                        # Sin direcciones: la foto es archivo
                        # local y no lleva enlaces (punto 17).
                        "de_donde": (
                            fuente.get("de_donde")
                            if fuente.get("origen") not in ("api", "url")
                            else "una dirección web (sin enlace en "
                                 "la foto: es un archivo local)"),
                        "llegada_en": fuente.get("llegada_en"),
                        "llegada_texto": self._momento_madrid_desde_iso(
                            fuente.get("llegada_en")),
                        "num_filas": fuente.get("num_filas"),
                        "sin_cargar": bool(fuente.get("sin_cargar")),
                        "tarde": bool(fuente.get("tarde")),
                        "cadencia_dias": fuente.get("cadencia_dias"),
                    }
                    for fuente in (reloj.get("fuentes")
                                   or contexto.get("fuentes") or [])
                ],
                "avisos": avisos_salida,
            })
        # Sin salida de arranque no hay frescura que fingir: panel
        # manual/banco declara procedencia por pieza (D1).
        if avisos_datos and not confirmar_datos_viejos:
            raise ValueError(
                "Antes de exportar, ten en cuenta: "
                + " ".join(avisos_datos)
                + " Si quieres exportar así, confirma que aceptas "
                "exportar con estos datos; el aviso irá impreso en "
                "el documento. No se ha compuesto ninguna foto "
                "todavía.")
        # Personales D2: detección por nombres conocidos declarados
        # sobre las columnas de las salidas del panel, las recetas
        # y las tablas manuales; valores recogidos para taparlos
        # también en etiquetas, títulos y recorte.
        nombres_columnas: list[str] = []
        for salida_id in salida_ids:
            for columna in (perfiles.get(salida_id) or {}).get(
                    "columnas") or []:
                nombres_columnas.append(columna["nombre"])
        for elemento in (definicion_viva.get("piezas") or []) \
                + (definicion_viva.get("filtros") or []):
            receta = (elemento.get("opciones") or {}).get("arranque") or {}
            for clave in ("columna", "medida"):
                if receta.get(clave):
                    nombres_columnas.append(receta[clave])
            datos_elemento = elemento.get("datos") or {}
            for columna in datos_elemento.get("columnas") or []:
                if isinstance(columna, dict) and columna.get("nombre"):
                    nombres_columnas.append(columna["nombre"])
        for clave in ("cruce", "comparacion"):
            columna = (interaccion.get(clave) or {}).get("columna")
            if columna:
                nombres_columnas.append(columna)
        personales_detectadas = columnas_personales(nombres_columnas)
        valores_personales: set[str] = set()
        if personales_detectadas and not incluir_personales:
            for salida_id in salida_ids:
                for fila in (finales.get(salida_id) or {}).get(
                        "filas") or []:
                    for columna in personales_detectadas:
                        valor = fila.get(columna)
                        if valor is not None and str(valor).strip():
                            valores_personales.add(str(valor).strip())
            for pieza in definicion_viva.get("piezas") or []:
                for fila in (pieza.get("datos") or {}).get("filas") or []:
                    if isinstance(fila, dict):
                        for columna in personales_detectadas:
                            valor = fila.get(columna)
                            if valor is not None and str(valor).strip():
                                valores_personales.add(str(valor).strip())
        # Manual/banco sin columnas personales en la foto
        # (corrección 2 QA final 0.11.156): los valores
        # personales conocidos del proyecto entero también se
        # tapan en proyecto, panel, piezas y título, y sus
        # columnas se declaran ocultadas o incluidas como las
        # del panel. Arranque y mixto no cambian.
        es_manual_banco = self._es_panel_manual_banco(
            definicion_viva)
        if es_manual_banco:
            columnas_proyecto, valores_proyecto = \
                self._personales_conocidos_proyecto(
                    proyecto_id, definicion_viva, finales=finales)
            for columna in columnas_proyecto:
                if columna not in personales_detectadas:
                    personales_detectadas.append(columna)
            if not incluir_personales:
                for valores in valores_proyecto.values():
                    valores_personales.update(valores)
        # Las cifras: mismo productor y mismo recorte que pantalla.
        panel_foto = {"definicion": deepcopy(definicion_viva)}
        self._rellenar_piezas_arranque(
            [panel_foto], proyecto_id, finales=finales, perfiles=perfiles)
        contextos_por_salida = {}
        for salida_id in salida_ids:
            _perfil, contexto = self._perfil_contexto_salida(
                arranque, salida_id)
            if contexto:
                contextos_por_salida[salida_id] = contexto
        piezas_foto = []
        num_arranque = 0
        for pieza in panel_foto["definicion"].get("piezas") or []:
            receta = (pieza.get("opciones") or {}).get("arranque") or {}
            datos, acotado = self._acotar_listas_exportacion(
                _jsonable_foto(pieza.get("datos") or {}))
            if receta.get("rol"):
                num_arranque += 1
                contexto_pieza = contextos_por_salida.get(
                    receta.get("salida_id"))
                procedencia_pieza = (
                    contexto_pieza.get("procedencia")
                    if contexto_pieza else
                    "La salida de la que salía esta pieza ya no "
                    "está en el proyecto.")
                origen_pieza = (
                    contexto_pieza.get("que_se_mira")
                    if contexto_pieza else None)
            else:
                procedencia_pieza = (
                    (pieza.get("opciones") or {}).get("procedencia")
                    or "Pieza manual o de banco: se congela el "
                       "agregado que enseñaba, tal como lo calculó "
                       "su productor; el recorte del panel no la "
                       "recorta.")
                origen_pieza = None
            aviso_pieza = None
            if datos.get("aviso") or datos.get("sin_datos"):
                aviso_pieza = (
                    datos.get("texto") or datos.get("resumen")
                    or "Esta pieza no tiene cifra que congelar.")
            piezas_foto.append({
                "id": pieza["id"],
                "titulo": pieza.get("titulo"),
                "tipo": pieza.get("tipo"),
                "posicion": _jsonable_foto(pieza.get("posicion")),
                "rol": receta.get("rol"),
                "receta": {
                    "rol": receta.get("rol"),
                    "medida": receta.get("medida"),
                    "columna": receta.get("columna"),
                    "agregacion": receta.get("agregacion"),
                    "subtipo": receta.get("subtipo"),
                },
                "salida": origen_pieza,
                "procedencia": procedencia_pieza,
                "datos": datos,
                "cifra": self._cifra_pieza_foto(pieza),
                "aviso_en_su_hueco": aviso_pieza,
                "declaracion": (
                    f"Serie o detalle acotados en la foto a "
                    f"{_MAX_ELEMENTOS_AGREGADO_FOTO} elementos por "
                    "lista; el resto no viaja y se declara aquí."
                    if acotado else None),
            })
        # Detalle con total y muestra declarados (punto 10), por el
        # mismo camino que bajar al detalle en pantalla (F3).
        detalle_foto: dict = {
            "total_filas": None, "mostradas": 0, "filas": [],
            "columnas": [], "acotado": False, "total_salida": None,
            "filas_fuera_del_recorte": None,
            "declaracion": (
                "Panel manual o de banco: no hay recorte único ni "
                "detalle único que congelar; cada pieza lleva su "
                "procedencia y su agregado tal como se veía."),
        }
        pieza_detalle = next(
            (p for p in definicion_viva.get("piezas") or []
             if ((p.get("opciones") or {}).get("arranque") or {}).get(
                 "rol") == "detalle"), None) or next(
            (p for p in definicion_viva.get("piezas") or []
             if str(((p.get("opciones") or {}).get("arranque")
                     or {}).get("rol") or "").startswith("indicador")),
            None)
        if pieza_detalle is not None:
            try:
                detalle = self.detalle_interaccion_dashboard(
                    proyecto_id, deepcopy(definicion_viva),
                    pieza_detalle["id"])
            except ValueError as error:
                detalle_foto = {
                    "total_filas": None, "mostradas": 0, "filas": [],
                    "columnas": [], "acotado": False,
                    "total_salida": None,
                    "filas_fuera_del_recorte": None,
                    "declaracion": (
                        "Sin detalle que congelar: "
                        + str(error)),
                }
            else:
                total = detalle["total_filas"]
                mostradas = detalle["mostradas"]
                completo = bool(detalle.get("completo"))
                # Total real de la salida, no solo el del recorte
                # (corrección QA 0.11.145 P10): con 60.000 filas y
                # 10.000 en el periodo, declarar «100 de 10000» sin
                # el acotado ni el total real contradecía la
                # salida declarada en la procedencia.
                receta_detalle = (
                    (pieza_detalle.get("opciones") or {}).get(
                        "arranque") or {})
                salida_detalle = finales.get(
                    receta_detalle.get("salida_id")) or {}
                total_salida = int(
                    salida_detalle.get("num_filas")
                    or len(salida_detalle.get("filas") or [])
                    or total)
                filas_guardadas = len(
                    salida_detalle.get("filas") or [])
                acotado = mostradas < total or not completo
                fuera = (
                    max(total_salida - total, 0) if completo else None)
                if not completo:
                    declaracion_detalle = (
                        f"El detalle lleva {_miles(mostradas)} de "
                        f"{_miles(total)} filas del recorte calculado "
                        "sobre lo guardado (muestra declarada: no es "
                        "el todo; acotada al límite de 100 filas de "
                        "la foto). De la salida solo se guarda una "
                        f"muestra de {_miles(filas_guardadas)} filas "
                        f"de {_miles(total_salida)} filas reales: el "
                        "total real del recorte no se finge. La suma "
                        "de la medida se calcula sobre las "
                        f"{_miles(total)} filas filtradas guardadas, "
                        "no solo sobre la muestra enseñada.")
                elif mostradas < total:
                    declaracion_detalle = (
                        f"El detalle lleva {_miles(mostradas)} de "
                        f"{_miles(total)} filas del recorte (muestra "
                        "declarada: no es el todo; acotada al límite "
                        "de 100 filas de la foto). La salida entera "
                        f"tiene {_miles(total_salida)} filas"
                        + (f"; el recorte puesto deja fuera "
                           f"{_miles(fuera)}." if fuera else ".")
                        + " La suma de la medida se calcula sobre "
                        f"todas las {_miles(total)} filas filtradas, "
                        "no solo sobre la muestra, y cuadra con el "
                        "indicador.")
                else:
                    declaracion_detalle = (
                        f"El detalle lleva {_miles(mostradas)} de "
                        f"{_miles(total)} filas del recorte (todas "
                        "las del recorte). La salida entera tiene "
                        f"{_miles(total_salida)} filas"
                        + (f"; el recorte puesto deja fuera "
                           f"{_miles(fuera)}." if fuera else ".")
                        + " La suma de la medida se calcula sobre "
                        f"todas las {_miles(total)} filas filtradas "
                        "y cuadra con el indicador.")
                detalle_foto = {
                    "pieza_id": detalle.get("pieza_id"),
                    "titulo": detalle.get("titulo"),
                    "columnas": detalle.get("columnas") or [],
                    "filas": _jsonable_foto(detalle.get("filas") or []),
                    "total_filas": total,
                    "mostradas": mostradas,
                    "limite_muestra": 100,
                    "acotado": acotado,
                    "total_salida": total_salida,
                    "filas_guardadas": filas_guardadas,
                    "filas_fuera_del_recorte": fuera,
                    "medida": detalle.get("medida"),
                    "medida_llana": detalle.get("medida_llana"),
                    "suma_medida": detalle.get("suma_medida"),
                    "agregacion": detalle.get("agregacion"),
                    "formato": detalle.get("formato"),
                    "completo": detalle.get("completo"),
                    "declaracion": declaracion_detalle,
                }
        # Recorte declarado entero y en llano (punto 2), con la
        # comparación detallada y no solo su modo.
        recorte = self._filtros_declarados_foto(
            definicion_viva, interaccion, periodo_etiqueta)
        comparacion = interaccion.get("comparacion")
        if comparacion:
            recorte = [
                linea for linea in recorte
                if not linea.startswith("Comparación puesta: modo")]
            if comparacion.get("modo") == "objetivo":
                recorte.append(
                    "Comparación puesta: contra el objetivo "
                    f"{comparacion.get('objetivo')}")
            elif comparacion.get("modo") == "categoria":
                recorte.append(
                    "Comparación puesta: contra otra categoría, "
                    f"{comparacion.get('columna')} = "
                    f"{comparacion.get('valor')}"
                    + (" (la cifra es la elegida)"
                       if comparacion.get("elegida") else
                       " (la cifra es el resto)"))
        # Comparación contra foto F4 congelada entera (punto 13):
        # ambas cifras, fecha de la foto y los dos recortes, sin
        # restar recortes distintos como si fueran el mismo.
        comparacion_foto = None
        if foto_comparada is not None:
            procedencia_foto = foto_comparada.get("procedencia") or {}
            interaccion_foto = procedencia_foto.get("interaccion") or {}
            recorte_distinto = self._recorte_foto(
                interaccion_foto) != self._recorte_foto(interaccion)
            agregados_foto = {
                a["id"]: a for a in foto_comparada.get("agregados") or []}
            filas_comparacion = []
            for pieza in panel_foto["definicion"].get("piezas") or []:
                receta = (pieza.get("opciones") or {}).get(
                    "arranque") or {}
                agregado = agregados_foto.get(pieza["id"])
                cifra_hoy = self._cifra_pieza_foto(pieza)
                fila = {
                    "pieza_id": pieza["id"],
                    "titulo": pieza.get("titulo"),
                    "hoy": {"cifra": cifra_hoy,
                            "periodo": periodo_etiqueta},
                    "foto": None,
                    "diferencia": None,
                    "declaracion": None,
                }
                if agregado is None:
                    fila["declaracion"] = (
                        "Pieza añadida después de la foto: no tiene "
                        "pareja en la foto y no se inventa su cifra "
                        "de entonces.")
                    filas_comparacion.append(fila)
                    continue
                fila["foto"] = {
                    "cifra": agregado.get("cifra"),
                    "periodo": foto_comparada["periodo_etiqueta"],
                    "tomada_texto": self._momento_madrid_texto(
                        foto_comparada["tomada_en"]),
                }
                receta_foto = agregado.get("receta") or {}
                receta_viva = {
                    "rol": receta.get("rol"),
                    "medida": receta.get("medida"),
                    "columna": receta.get("columna"),
                    "agregacion": receta.get("agregacion"),
                }
                if receta_foto != receta_viva:
                    fila["declaracion"] = (
                        "La receta de esta pieza cambió desde la "
                        "foto: se enseñan las dos cifras fechadas, "
                        "pero no se restan como si fueran la misma.")
                elif recorte_distinto:
                    fila["declaracion"] = (
                        "Las cifras no son del mismo recorte "
                        "(filtros o cruce distintos entre la foto y "
                        "hoy): se enseñan fechadas y no se restan "
                        "como si lo fueran.")
                elif cifra_hoy and agregado.get("cifra"):
                    diferencia = cifra_hoy["valor"] \
                        - agregado["cifra"]["valor"]
                    decimales = int(cifra_hoy.get("decimales") or 0)
                    texto = ("+" if diferencia > 0 else "") \
                        + _numero_llano_foto(diferencia, decimales)
                    if cifra_hoy.get("moneda") == "EUR":
                        texto += " €"
                    elif cifra_hoy.get("formato") == "porcentaje":
                        texto += " %"
                    fila["diferencia"] = {
                        "valor": diferencia, "texto": texto}
                else:
                    fila["declaracion"] = (
                        "Esta pieza no tiene una cifra única "
                        "comparable: se enseñan las dos verdades "
                        "fechadas sin restar lo que no es una sola "
                        "cifra.")
                filas_comparacion.append(fila)
            recorte.append(
                "Comparación puesta: contra la foto histórica de "
                + self._momento_madrid_texto(
                    foto_comparada["tomada_en"])
                + f" ({foto_comparada['periodo_etiqueta']})")
            comparacion_foto = {
                "foto_tomada_en": foto_comparada["tomada_en"].isoformat(),
                "foto_tomada_texto": self._momento_madrid_texto(
                    foto_comparada["tomada_en"]),
                "foto_periodo": foto_comparada["periodo_etiqueta"],
                "recorte_foto": procedencia_foto.get(
                    "filtros_declarados") or [],
                "recorte_vivo": list(recorte),
                "recorte_distinto": recorte_distinto,
                "declaracion": (
                    "Comparación contra la foto de "
                    + self._momento_madrid_texto(
                        foto_comparada["tomada_en"])
                    + f" ({foto_comparada['periodo_etiqueta']}): "
                    "ambas cifras y los dos recortes van declarados; "
                    "recortes distintos no se restan como si fueran "
                    "el mismo."),
                "filas": filas_comparacion,
            }
        total_piezas = len(piezas_foto)
        if num_arranque == total_piezas:
            tipo_panel = "arranque"
            declaracion_alcance = (
                "Panel de arranque: un solo recorte declarado para "
                "todo el panel.")
        elif num_arranque == 0:
            tipo_panel = "manual_banco"
            declaracion_alcance = (
                "Panel manual o de banco: no hay recorte único; "
                "cada pieza declara su procedencia y se congela "
                "tal como se veía.")
        else:
            tipo_panel = "mixto"
            declaracion_alcance = (
                "Panel mixto: las piezas de arranque siguen el "
                "recorte declarado; las manuales o de banco "
                "declaran su procedencia y no las recorta.")
        exportada_en = self._ahora()
        # Declaración manual/banco: las columnas listadas son
        # las conocidas del proyecto entero y lo que se tapa o
        # se deja salir con inclusión confirmada incluye los
        # nombres y el título, no solo las piezas.
        sufijo_manual = (
            " En este panel manual o de banco también cuentan "
            "los valores personales conocidos del proyecto "
            "entero (salidas, fuentes, paneles y banco) en el "
            "nombre del proyecto, el del panel, las piezas y "
            "el título, aunque la pieza no enseñe esas "
            "columnas."
            if es_manual_banco and personales_detectadas else "")
        foto = {
            "tipo": "foto_exportacion_panel",
            "version_esquema": 1,
            "proyecto": {"nombre": proyecto.nombre},
            "panel": {"nombre": panel["nombre"]},
            "exportada_en": exportada_en.isoformat(),
            "exportada_texto": self._momento_madrid_texto(exportada_en),
            "zona": "Europe/Madrid",
            "alcance": {
                "tipo_panel": tipo_panel,
                "declaracion": declaracion_alcance,
            },
            "contexto": {
                "que_se_mira": (
                    contexto_principal.get("que_se_mira")
                    if contexto_principal else panel["nombre"]),
                "periodo": periodo_etiqueta,
                "recorte_declarado": recorte,
                "interaccion": _jsonable_foto({
                    "seleccion_periodo": interaccion["seleccion_periodo"],
                    "filtros_extra": interaccion["filtros_extra"],
                    "cruce": interaccion["cruce"],
                    "comparacion": interaccion["comparacion"],
                }),
            },
            "piezas": piezas_foto,
            "detalle": detalle_foto,
            "salidas": salidas_procedencia,
            "avisos_datos": avisos_datos,
            "datos_viejos_confirmados": bool(
                avisos_datos and confirmar_datos_viejos),
            "comparacion_foto": comparacion_foto,
            "personales": {
                "ocultadas": ([] if incluir_personales
                              else personales_detectadas),
                "incluidas": (personales_detectadas
                              if incluir_personales else []),
                "criterio": (
                    "Detección por nombres conocidos declarados "
                    "(dni/nie/pasaporte, correo/email, "
                    "teléfono/móvil, iban/tarjeta, "
                    "nombre/apellidos de persona, dirección, "
                    "nacimiento y equivalentes en llano), ocultos "
                    "por defecto; incluirlos exige pedirlo "
                    "expresamente. Un nombre raro no detectado "
                    "puede no caer en la detección: revísalo "
                    "antes de entregar el documento."
                    + sufijo_manual),
                "declaracion": (
                    "Columnas personales incluidas porque se pidió "
                    "expresamente: "
                    + ", ".join(personales_detectadas) + "."
                    + sufijo_manual
                    if incluir_personales and personales_detectadas
                    else "Columnas personales ocultadas: "
                    + (", ".join(personales_detectadas)
                       if personales_detectadas else "ninguna")
                    + ". Sus valores no viajan en la foto."
                    + sufijo_manual),
            },
            "limites": {
                "detalle_muestra_maxima": 100,
                "elementos_maximos_por_lista":
                    _MAX_ELEMENTOS_AGREGADO_FOTO,
                "declaracion": (
                    "El detalle va acotado a 100 filas y declara "
                    "su total del recorte, el total real de la "
                    "salida y las filas que el recorte deja fuera; "
                    "las series o listas largas se acotan a "
                    f"{_MAX_ELEMENTOS_AGREGADO_FOTO} elementos por "
                    "lista y la pieza lo declara en su hueco. "
                    "Nunca se finge que la muestra es el todo."),
            },
            "declaracion_archivo_local": (
                "Foto para archivo local: no contiene enlaces del "
                "programa ni exige conectarse a ETLMaster para "
                "entenderse; nadie se conecta a tu programa."),
        }
        if not incluir_personales and personales_detectadas:
            foto = ocultar_valores_personales(
                foto, personales_detectadas, valores_personales)
            # La lista de ocultadas nombra las columnas (eso sí se
            # declara); la ocultación no debe comérsela.
            foto["personales"]["ocultadas"] = personales_detectadas
        # Contenido con forma de URL = dato inerte que viaja como
        # texto (P11); procedencia, nombres y declaraciones
        # siguen sin URLs ni rutas, y las rutas se omiten en todo.
        return foto_sin_enlaces_ni_rutas(foto)

    def preparar_exportacion_panel(
        self,
        proyecto_id: str,
        panel_id: str,
        definicion: Any = None,
        foto_comparada_id: str | None = None,
    ) -> dict:
        """Qué incluiría la exportación, declarado para la ventana.

        La ventana A (F5 G2) debe decir antes de exportar el
        recorte puesto, la fuente y su frescura, los avisos de
        datos viejos (D7) y qué columnas personales se ocultarán
        (D2). Preparar no exporta ni entrega documento ni cifras
        de piezas: compone la foto G1 solo para declarar, y la
        exportación sigue exigiendo las confirmaciones en la
        ventana y en servidor. Preparar no registra nada: el
        registro D8 (G6) solo apunta la exportación completada.
        """
        foto = self.componer_foto_exportacion(
            proyecto_id, panel_id, definicion=definicion,
            confirmar_datos_viejos=True, incluir_personales=False,
            foto_comparada_id=foto_comparada_id)
        contexto = foto.get("contexto") or {}
        periodo = contexto.get("periodo")
        panel_nombre = (foto.get("panel") or {}).get("nombre") or "Panel"
        titulo = panel_nombre + (f" · {periodo}" if periodo else "")
        detalle = foto.get("detalle") or {}
        return {
            "proyecto": foto.get("proyecto"),
            "panel": foto.get("panel"),
            "titulo_sugerido": titulo,
            "periodo": periodo,
            "recorte_declarado": contexto.get("recorte_declarado") or [],
            "alcance": foto.get("alcance"),
            "num_piezas": len(foto.get("piezas") or []),
            "salidas": [
                {
                    "salida": salida.get("salida"),
                    "periodo": salida.get("periodo"),
                    "frescura": salida.get("frescura"),
                    "ejecutado_texto": salida.get("ejecutado_texto"),
                    "llegada_texto": salida.get("llegada_texto"),
                    "estado_codigo": salida.get("estado_codigo"),
                    "estado_etiqueta": salida.get("estado_etiqueta"),
                    "fuentes": [
                        {
                            "nombre": fuente.get("nombre"),
                            "llegada_texto": fuente.get("llegada_texto"),
                            "sin_cargar": fuente.get("sin_cargar"),
                            "tarde": fuente.get("tarde"),
                        }
                        for fuente in salida.get("fuentes") or []
                    ],
                    "avisos": salida.get("avisos") or [],
                }
                for salida in foto.get("salidas") or []
            ],
            "avisos_datos": foto.get("avisos_datos") or [],
            "personales": foto.get("personales"),
            "detalle": {
                "total_filas": detalle.get("total_filas"),
                "mostradas": detalle.get("mostradas"),
                "declaracion": detalle.get("declaracion"),
            },
            "detalle_datos": self._detalle_datos_declarado(detalle),
            "comparacion_foto": (
                {"declaracion": foto["comparacion_foto"].get(
                    "declaracion")}
                if foto.get("comparacion_foto") else None),
            # G6 compartir: qué verá la otra persona y qué queda
            # registrado, declarado desde servidor para que la
            # ventana no invente su propio texto de verdad.
            "compartir": {
                "que_vera": (
                    "Quien reciba el archivo verá exactamente "
                    "esta vista congelada, con el periodo, los "
                    "filtros, la procedencia y la frescura y la "
                    "fecha de exportación escritos dentro; no "
                    "cambia aunque los datos cambien después."),
                "archivo_local": (
                    "Es un archivo local para enviar a otra "
                    "persona: nadie se conecta a tu programa, "
                    "no hay enlace, ni servidor, ni cuenta."),
                "nombre": (
                    "El nombre del archivo llevará el proyecto, "
                    "el título que pongas y la fecha de "
                    "exportación, para que se entienda en una "
                    "carpeta de descargas ajena. Saldrá sin "
                    "acentos ni símbolos especiales, para que "
                    "la descarga conserve el nombre y la "
                    "extensión en cualquier navegador, y el "
                    "nombre previsto que ves en la ventana es "
                    "exactamente el nombre real del archivo."),
                "registro": (
                    "Al exportar quedará registrado en la "
                    "actividad del proyecto (formato, panel, "
                    "recorte y personales incluidos sí o no, "
                    "sin valores personales)."),
            },
        }


    @staticmethod
    def _detalle_datos_declarado(detalle: dict) -> dict:
        """Qué saldría en Datos CSV/Excel, declarado para la ventana.

        Desde la foto G1, sin leer filas: disponible solo si la
        foto trae detalle de una salida; filas que saldrían con el
        límite D3 de 100.000, total del recorte, total real de la
        salida y si la salida es completa o solo muestra guardada.
        """
        total = detalle.get("total_filas")
        if total is None or not detalle.get("pieza_id"):
            return {
                "disponible": False,
                "motivo": (
                    detalle.get("declaracion")
                    or "Este panel no tiene un detalle único que "
                    "exportar en datos."),
                "limite": LIMITE_FILAS_DATOS,
                "declaracion": (
                    "Sin detalle único que exportar en CSV/Excel: "
                    + (detalle.get("declaracion") or "")
                    + " Exporta el PDF, la imagen PNG o el HTML, "
                    "que sí llevan el panel tal como se ve."),
            }
        salen = min(int(total), LIMITE_FILAS_DATOS)
        completo = detalle.get("completo")
        if salen < total:
            declaracion = (
                f"Detalle completo filtrado acotado al límite "
                f"declarado: saldrán {_miles(salen)} de "
                f"{_miles(total)} filas del recorte; quedan fuera "
                f"{_miles(total - salen)} por el límite de "
                f"{_miles(LIMITE_FILAS_DATOS)} filas, declarado "
                "también en el archivo. No se finge totalidad.")
        elif completo is False:
            declaracion = (
                f"Detalle filtrado sobre lo guardado: saldrán "
                f"las {_miles(salen)} filas filtradas guardadas "
                f"de {_miles(total)} del recorte calculado sobre "
                "la muestra guardada"
                + (f" (la salida real tiene "
                   f"{_miles(detalle['total_salida'])} filas)"
                   if detalle.get("total_salida") is not None
                   else "")
                + "; el total real del recorte no se finge y el "
                "archivo lo declara.")
        else:
            declaracion = (
                f"Detalle completo filtrado: saldrán las "
                f"{_miles(salen)} filas del recorte (todas, "
                f"dentro del límite declarado de "
                f"{_miles(LIMITE_FILAS_DATOS)} filas)"
                + (f"; la salida entera tiene "
                   f"{_miles(detalle['total_salida'])} filas"
                   if detalle.get("total_salida") is not None
                   else "")
                + ".")
        return {
            "disponible": True,
            "filas_que_saldran": salen,
            "total_filas": int(total),
            "total_salida": detalle.get("total_salida"),
            "completo": completo,
            "limite": LIMITE_FILAS_DATOS,
            "acotado_por_limite": salen < total,
            "declaracion": declaracion,
        }

    @staticmethod
    def _es_panel_manual_banco(definicion_viva: dict) -> bool:
        """¿Ninguna pieza sigue receta de arranque? (alcance foto).

        Es el mismo criterio con el que la foto declara
        ``manual_banco``: sin pieza de arranque no hay salida del
        panel de la que detectar personales, y un valor personal
        conocido del proyecto sembrado en proyecto/panel/título
        salía crudo (corrección 2 QA final 0.11.156).
        """
        piezas = definicion_viva.get("piezas") or []
        return bool(piezas) and not any(
            isinstance(pieza, dict)
            and ((pieza.get("opciones") or {}).get(
                "arranque") or {}).get("rol")
            for pieza in piezas)

    @staticmethod
    def _nombres_y_filas_conocidos(
            valor: Any, nombres: dict, filas: list) -> None:
        """Nombres de columna y filas de una estructura guardada.

        Recorre definiciones de panel, parámetros y resultados
        del banco e informes/flujo: claves que nombran columna
        (``columna``, ``medida``, ``columna_x/y``…), descriptores
        de ``columnas`` y filas de ``filas`` con sus claves. Solo
        recoge referencias; detectar y tapar es de quien llama.
        """
        if isinstance(valor, dict):
            for clave, dato in valor.items():
                if clave in (
                        "columna", "medida", "columna_x",
                        "columna_y", "columna_grupo",
                        "campo_medida", "campo_base") \
                        and isinstance(dato, str) and dato:
                    nombres.setdefault(dato)
                elif clave in ("agrupar", "columnas_grupo") \
                        and isinstance(dato, list | tuple):
                    for nombre in dato:
                        if isinstance(nombre, str) and nombre:
                            nombres.setdefault(nombre)
                elif clave == "columnas" \
                        and isinstance(dato, list | tuple):
                    for columna in dato:
                        if isinstance(columna, dict) \
                                and isinstance(
                                    columna.get("nombre"), str) \
                                and columna["nombre"]:
                            nombres.setdefault(columna["nombre"])
                        elif isinstance(columna, str) and columna:
                            nombres.setdefault(columna)
                elif clave == "filas" \
                        and isinstance(dato, list | tuple):
                    for fila in dato:
                        if isinstance(fila, dict):
                            filas.append(fila)
                            for nombre in fila:
                                if isinstance(nombre, str) \
                                        and nombre:
                                    nombres.setdefault(nombre)
                Servicio._nombres_y_filas_conocidos(
                    dato, nombres, filas)
        elif isinstance(valor, list | tuple):
            for item in valor:
                Servicio._nombres_y_filas_conocidos(
                    item, nombres, filas)

    def _personales_conocidos_proyecto(
        self,
        proyecto_id: str,
        definicion_viva: dict | None = None,
        finales: Any = None,
    ) -> tuple[list[str], dict[str, set[str]]]:
        """Columnas personales conocidas del proyecto y valores.

        Corrección 2 QA final 0.11.156: en un panel manual/banco
        sin columnas personales en la foto, un valor personal
        conocido del proyecto sembrado en el título, el panel o
        el proyecto entero salía en nombre previsto/real, archivo
        y registro. La siembra es todo lo guardado del proyecto
        sin ejecutar nada: salidas finales enteras, fuentes con
        su última carga, definiciones de todos los paneles más
        la viva, resultados y piezas/componentes del banco,
        informes y parámetros del flujo como nombres. Misma red
        declarada de nombres conocidos; los valores solo tapan,
        nunca salen hacia foto, archivo ni registro.
        """
        nombres: dict[str, None] = {}
        filas: list[dict] = []

        def anadir_filas(candidatas: Any) -> None:
            for fila in candidatas or []:
                if isinstance(fila, dict):
                    filas.append(fila)
                    for nombre in fila:
                        if isinstance(nombre, str) and nombre:
                            nombres.setdefault(nombre)

        if finales is None:
            salidas = self._salidas_finales_para_arranque(
                proyecto_id)
        elif isinstance(finales, dict):
            salidas = list(finales.values())
        else:
            salidas = list(finales)
        for salida in salidas:
            if not isinstance(salida, dict):
                continue
            for columna in salida.get("columnas") or []:
                if isinstance(columna, dict) \
                        and isinstance(columna.get("nombre"), str) \
                        and columna["nombre"]:
                    nombres.setdefault(columna["nombre"])
                elif isinstance(columna, str) and columna:
                    nombres.setdefault(columna)
            anadir_filas(salida.get("filas"))
        for fuente in self.repo.listar_fuentes(proyecto_id):
            for columna in fuente.columnas or []:
                if columna.nombre:
                    nombres.setdefault(columna.nombre)
            ultima = self.repo.ultima_carga(fuente.id)
            if ultima is not None:
                anadir_filas(self.repo.filas_de_carga(ultima.id))
        definiciones = [
            panel.get("definicion")
            for panel in self.repo.listar_paneles_dashboard(
                proyecto_id)]
        if definicion_viva is not None:
            definiciones.append(definicion_viva)
        for definicion in definiciones:
            self._nombres_y_filas_conocidos(
                definicion, nombres, filas)
        piezas_banco, _cables = self.repo.cargar_banco(proyecto_id)
        for pieza in piezas_banco:
            self._nombres_y_filas_conocidos(
                pieza.parametros or {}, nombres, filas)
        for componente in self.repo.listar_componentes_banco(
                proyecto_id):
            self._nombres_y_filas_conocidos(
                componente.definicion, nombres, filas)
        for resultado in self.repo.listar_resultados_banco(
                proyecto_id):
            self._nombres_y_filas_conocidos(
                resultado.datos, nombres, filas)
        for informe in self.repo.listar_informes(proyecto_id):
            for nombre in informe.agrupar or ():
                if nombre:
                    nombres.setdefault(nombre)
            if informe.campo_medida:
                nombres.setdefault(informe.campo_medida)
            self._nombres_y_filas_conocidos(
                informe.parametros or {}, nombres, filas)
        nodos, _conexiones = self.repo.cargar_flujo(proyecto_id)
        for nodo in nodos:
            self._nombres_y_filas_conocidos(
                nodo.parametros or {}, nombres, filas)
        columnas = columnas_personales(list(nombres))
        valores: dict[str, set[str]] = {
            columna: set() for columna in columnas}
        for fila in filas:
            for columna in columnas:
                valor = fila.get(columna)
                if valor is not None and str(valor).strip():
                    valores[columna].add(str(valor).strip())
        return columnas, valores

    def _valores_personales_panel(
        self,
        proyecto_id: str,
        definicion_viva: dict,
        columnas: list[str],
        filas_extra: Any = (),
    ):
        """Valores de las columnas personales del panel, en crudo.

        Las salidas del panel enteras —no solo el recorte—, las
        piezas manuales y, en datos, las filas exportadas: la
        misma siembra que recoge la foto G1 para tapar. En
        manual/banco, además los valores personales conocidos
        del proyecto entero (corrección 2 QA final 0.11.156):
        sin ellos, título, nombre y registro salían crudos
        aunque la foto ya listara las columnas del proyecto.
        Solo se usa para tapar textos (título, nombre,
        registro); los valores nunca salen de aquí hacia un
        documento o una línea de actividad.
        """
        if not columnas:
            return
        salida_ids = []
        for elemento in (definicion_viva.get("piezas") or []) \
                + (definicion_viva.get("filtros") or []):
            if not isinstance(elemento, dict):
                continue
            receta = (elemento.get("opciones") or {}).get(
                "arranque") or {}
            if receta.get("salida_id") \
                    and receta["salida_id"] not in salida_ids:
                salida_ids.append(receta["salida_id"])
        finales = (
            self._salidas_finales_para_arranque(proyecto_id)
            if salida_ids else [])
        for fila in filas_extra or []:
            if isinstance(fila, dict):
                for columna in columnas:
                    yield fila.get(columna)
        for salida in finales:
            if salida.get("id") not in salida_ids:
                continue
            for fila in salida.get("filas") or []:
                for columna in columnas:
                    yield fila.get(columna)
        for pieza in definicion_viva.get("piezas") or []:
            if not isinstance(pieza, dict):
                continue
            for fila in (pieza.get("datos") or {}).get(
                    "filas") or []:
                if isinstance(fila, dict):
                    for columna in columnas:
                        yield fila.get(columna)
        if self._es_panel_manual_banco(definicion_viva):
            # Manual/banco: la foto lista las columnas conocidas
            # del proyecto; sus valores tapan título, nombre
            # previsto/real y registro por este mismo camino.
            _columnas, valores_proyecto = \
                self._personales_conocidos_proyecto(
                    proyecto_id, definicion_viva)
            pedidas = {columna.casefold() for columna in columnas}
            for columna, valores in valores_proyecto.items():
                if columna.casefold() in pedidas:
                    yield from valores

    def _titulo_documento_tapado(
        self,
        proyecto_id: str,
        definicion_viva: dict,
        titulo: str,
        ocultadas: list[str],
        incluir_personales: bool,
        filas_extra: Any = (),
    ) -> str:
        """Título del documento sin desnudar personales (F5 G2-G5).

        El título lo escribe la persona en la ventana y no pasa
        por la foto: sin esto, un valor personal tecleado en él
        viajaba crudo en el documento y en el nombre de archivo
        (corrección QA 0.11.152 P4/P14 en datos CSV/Excel y su
        residual en PDF/PNG/HTML). Se tapa con la misma red y
        los mismos valores sembrados que recoge la foto. Con
        inclusión confirmada no se tapa: la foto y cada formato
        declaran que los personales van incluidos porque se
        pidió expresamente. El título tapado es el único que
        llega a los escritores y al nombre de archivo.
        """
        titulo_documento = titulo.strip()
        if not ocultadas or incluir_personales:
            return titulo_documento
        return tapar_valores_personales_en_texto(
            titulo_documento, ocultadas,
            self._valores_personales_panel(
                proyecto_id, definicion_viva, ocultadas,
                filas_extra=filas_extra))

    def _textos_seguros_compartir(
        self,
        proyecto_id: str,
        definicion_viva: dict,
        foto: dict,
        titulo_documento: str,
        filas_extra: Any = (),
    ) -> dict:
        """Proyecto/panel/recorte/título sin secretos (F5 G6).

        Para el prefijo del nombre de archivo y para la línea
        de actividad D8: se tapan siempre, también con
        inclusión confirmada (el archivo lleva los personales
        porque se pidió y lo declara; el nombre con proyecto y
        el registro no llevan valores, solo sí/no y columnas).
        Misma red G1 y sin enlaces ni rutas.
        """
        personales = foto.get("personales") or {}
        ocultadas = list(personales.get("ocultadas") or [])
        incluidas = list(personales.get("incluidas") or [])
        columnas = ocultadas or incluidas
        valores = {
            str(valor).strip()
            for valor in self._valores_personales_panel(
                proyecto_id, definicion_viva, columnas,
                filas_extra=filas_extra)
            if valor is not None and str(valor).strip()
        } if columnas else set()

        def seguro(texto: Any) -> str:
            limpio = str(texto or "")
            if columnas:
                limpio = tapar_valores_personales_en_texto(
                    limpio, columnas, valores)
            return str(sin_enlaces_ni_rutas(limpio))

        contexto = foto.get("contexto") or {}
        return {
            "proyecto": seguro(
                (foto.get("proyecto") or {}).get("nombre")),
            "panel": seguro(
                (foto.get("panel") or {}).get("nombre")),
            "recorte": [
                seguro(linea)
                for linea in contexto.get(
                    "recorte_declarado") or []],
            "alcance": seguro(
                (foto.get("alcance") or {}).get("declaracion")),
            "tipo_panel": (foto.get("alcance") or {}).get(
                "tipo_panel"),
            "comparacion_foto": seguro(
                (foto.get("comparacion_foto") or {}).get(
                    "declaracion")),
            "titulo": seguro(titulo_documento),
            "ocultadas": ocultadas,
            "incluidas": incluidas,
        }

    @staticmethod
    def _puerta_cancelacion_exportar(
        cancelado: Callable[[], bool] | None,
    ) -> None:
        """Si quien exportaba canceló, ni registro ni archivo.

        Corrección QA 0.11.155 P13: cancelar durante la
        generación abortaba el cliente pero el servidor terminaba
        y apuntaba su línea D8 sin que nadie recibiera el
        archivo. La puerta se mira antes de escribir el
        contenido y, la que manda, justo antes de registrar.
        """
        if cancelado is not None and cancelado():
            raise ExportacionCanceladaError(
                "Exportación cancelada: no se ha descargado "
                "nada y no queda registrada en la actividad "
                "del proyecto.")

    def nombre_previsto_exportacion_panel(
        self,
        proyecto_id: str,
        panel_id: str,
        definicion: Any = None,
        titulo: str = "",
        formato: str = "pdf",
        incluir_personales: bool = False,
        foto_comparada_id: str | None = None,
    ) -> dict:
        """Nombre previsto fiel, compuesto en servidor (F5 G6).

        Corrección QA 0.11.155 P2/P3: el previsto lo replicaba
        el cliente con el título crudo y divergía del real con
        proyecto y título personales sin incluir. Ahora lo
        compone el mismo camino que el nombre real —foto,
        título tapado, proyecto seguro y
        ``_nombre_archivo_compartido``— así que previsto y real
        coinciden, con el prefijo de proyecto siempre que haya
        marcador personal. No registra ni entrega archivo ni
        valores personales: solo el nombre ya tapado. La fecha
        es la de este momento en Europe/Madrid, la misma regla
        que la foto de la exportación.
        """
        if formato not in ("pdf", "png", "html", "csv", "xlsx"):
            raise ValueError(
                "El formato tiene que ser PDF, imagen PNG, "
                "HTML, CSV o Excel: no se ha generado nada.")
        if not isinstance(titulo, str) or not titulo.strip():
            return {
                "nombre_previsto": "",
                "motivo": (
                    "Pon un título que se entienda en una "
                    "carpeta de descargas ajena: el nombre del "
                    "archivo llevará el proyecto, ese título y "
                    "la fecha de exportación."),
            }
        if len(titulo.strip()) > 160:
            return {
                "nombre_previsto": "",
                "motivo": (
                    "El título del documento es demasiado "
                    "largo (máximo 160 caracteres): acórtalo "
                    "para ver el nombre del archivo."),
            }
        foto = self.componer_foto_exportacion(
            proyecto_id, panel_id, definicion=definicion,
            confirmar_datos_viejos=True,
            incluir_personales=incluir_personales,
            foto_comparada_id=foto_comparada_id)
        definicion_viva = deepcopy(
            definicion if definicion is not None else
            self._panel_o_error(proyecto_id, panel_id)["definicion"])
        ocultadas = list((foto.get("personales") or {}).get(
            "ocultadas") or [])
        titulo_documento = self._titulo_documento_tapado(
            proyecto_id, definicion_viva, titulo, ocultadas,
            incluir_personales)
        textos = self._textos_seguros_compartir(
            proyecto_id, definicion_viva, foto, titulo_documento)
        return {
            "nombre_previsto": self._nombre_archivo_compartido(
                foto, titulo_documento, formato,
                textos["proyecto"]),
            "motivo": "",
        }

    def _nombre_archivo_compartido(
        self,
        foto: dict,
        titulo_documento: str,
        formato: str,
        proyecto_seguro: str,
    ) -> str:
        """Nombre que se entiende en descargas ajenas (F5 G6).

        Proyecto (sin duplicarlo si el título ya lo lleva y
        acotado a 40 caracteres para que no tape el título) +
        título entero + fecha de exportación de la foto
        Europe/Madrid + extensión, saneado de rutas. La fecha
        es la del momento de la foto, la misma que dice el
        documento y la del registro: un solo reloj. Con
        marcador de personal oculto en proyecto o título el
        prefijo va siempre (corrección QA 0.11.155 P2/P3): el
        marcador del título tapado no es «el proyecto ya va en
        el título», y sin prefijo el archivo perdía el
        proyecto en descargas ajenas. El nombre sale ASCII
        seguro (P-B): sin acentos ni símbolos, para que la
        descarga conserve nombre y extensión en cualquier
        navegador; el documento por dentro no cambia.
        """
        proyecto = (proyecto_seguro or "").strip()
        # El nombre no lleva enlaces ni rutas aunque el título
        # del documento los enseñe como texto inerte (P11): el
        # previsto y el real salen de este mismo camino.
        base = str(sin_enlaces_ni_rutas(
            titulo_documento.strip())).strip()
        con_marcador = (
            TEXTO_PERSONAL_OCULTO in proyecto
            or TEXTO_PERSONAL_OCULTO in base)
        if proyecto and (con_marcador
                         or proyecto.casefold()
                         not in base.casefold()):
            base = f"{proyecto[:40].rstrip()} · {base}"
        try:
            momento = datetime.fromisoformat(
                str(foto.get("exportada_en")))
        except (TypeError, ValueError):
            momento = self._ahora()
        if momento.tzinfo is None:
            momento = momento.replace(tzinfo=UTC)
        # P-B: ASCII seguro en este único camino, así previsto,
        # real descargado y registro coinciden letra a letra.
        return _nombre_copia_congelada(
            _nombre_ascii_seguro(base), formato, momento)

    def _registrar_exportacion_compartida(
        self,
        proyecto_id: str,
        foto: dict,
        formato: str,
        textos: dict,
    ) -> str:
        """Registro D8 en la actividad del proyecto (F5 G6).

        Una línea por exportación completada: formato, nombre
        de archivo (con el título tapado siempre, aunque el
        archivo lo lleve entero por inclusión confirmada),
        panel, recorte declarado entero, alcance/comparación
        si los hay, personales incluidos sí o no con las
        columnas y datos viejos confirmados si los había. Sin
        valores personales, sin enlaces ni rutas. Si guardar
        la línea falla, la excepción sube y no se entrega un
        archivo sin rastro: el llamador registra antes de
        devolver el contenido.
        """
        etiqueta = {
            "pdf": "PDF", "png": "imagen PNG", "html": "HTML",
            "csv": "CSV", "xlsx": "Excel",
        }[formato]
        nombre_registro = self._nombre_archivo_compartido(
            foto, textos["titulo"], formato, textos["proyecto"])
        recorte = "; ".join(textos["recorte"])
        partes = [
            f"Vista compartida como archivo local {etiqueta}: "
            f"«{nombre_registro}» del panel "
            f"«{textos['panel']}».",
            f"Recorte: {recorte}." if recorte else
            "Recorte: sin recorte único declarado.",
        ]
        if textos.get("tipo_panel") not in (None, "arranque") \
                and textos.get("alcance"):
            partes.append(textos["alcance"])
        if textos.get("comparacion_foto"):
            partes.append(textos["comparacion_foto"])
        if textos["incluidas"]:
            partes.append(
                "Personales incluidos: sí ("
                + ", ".join(textos["incluidas"])
                + "), porque se pidió expresamente.")
        elif textos["ocultadas"]:
            partes.append(
                "Personales incluidos: no (ocultadas: "
                + ", ".join(textos["ocultadas"]) + ").")
        else:
            partes.append(
                "Personales incluidos: no (ninguna columna "
                "personal detectada).")
        if foto.get("avisos_datos"):
            partes.append(
                "Datos viejos confirmados expresamente: sí; "
                "el aviso va escrito en el archivo.")
        partes.append(
            "Sin enlace: nadie se conecta a tu programa "
            "para verlo.")
        texto = str(sin_enlaces_ni_rutas(" ".join(partes)))
        try:
            momento = datetime.fromisoformat(
                str(foto.get("exportada_en")))
        except (TypeError, ValueError):
            momento = self._ahora()
        if momento.tzinfo is None:
            momento = momento.replace(tzinfo=UTC)
        self.repo.registrar_actividad(
            proyecto_id, texto, momento)
        return texto

    def exportar_panel_datos(
        self,
        proyecto_id: str,
        panel_id: str,
        formato_datos: str = "csv",
        definicion: Any = None,
        titulo: str = "",
        confirmar_datos_viejos: bool = False,
        incluir_personales: bool = False,
        foto_comparada_id: str | None = None,
        cancelado: Callable[[], bool] | None = None,
    ) -> tuple[bytes, str, str]:
        """Datos CSV/Excel del detalle visible (F5 G5, D3 A).

        Todas las filas del recorte hasta el límite declarado de
        100.000, leídas por el mismo camino que bajar al detalle
        en pantalla y contrastadas contra la foto G1 (total y
        suma) antes de generar: si no cuadran, no hay archivo.
        Personales ocultos por defecto también en filas (columnas
        fuera y valores tapados en las demás celdas); incluirlos
        exige pedirlo expresamente. Al completar, registra la
        exportación en la actividad del proyecto (G6/D8) sin
        valores personales; si el registro falla, no se
        entrega el archivo.
        """
        if formato_datos not in ("csv", "xlsx"):
            raise ValueError(
                "El formato de datos tiene que ser CSV o Excel: "
                "no se ha generado nada.")
        nombre_formato = (
            "el CSV" if formato_datos == "csv" else "el Excel")
        if not isinstance(titulo, str) or not titulo.strip():
            raise ValueError(
                "Pon un título al documento antes de exportar "
                f"{nombre_formato}: no se ha generado nada.")
        if len(titulo.strip()) > 160:
            raise ValueError(
                "El título del documento es demasiado largo "
                "(máximo 160 caracteres): acórtalo y vuelve a "
                "intentarlo. No se ha generado nada.")
        foto = self.componer_foto_exportacion(
            proyecto_id, panel_id, definicion=definicion,
            confirmar_datos_viejos=confirmar_datos_viejos,
            incluir_personales=incluir_personales,
            foto_comparada_id=foto_comparada_id)
        detalle_foto = foto.get("detalle") or {}
        if detalle_foto.get("total_filas") is None \
                or not detalle_foto.get("pieza_id"):
            raise ValueError(
                "Este panel no tiene un detalle único que "
                f"exportar en datos: no se ha generado "
                f"{nombre_formato}. "
                + (detalle_foto.get("declaracion") or "")
                + " Exporta el PDF, la imagen PNG o el HTML, que "
                "sí llevan el panel tal como se ve.")
        if definicion is None:
            definicion_viva = deepcopy(
                self._panel_o_error(proyecto_id, panel_id)[
                    "definicion"])
        else:
            definicion_viva = deepcopy(definicion)
        try:
            completo_detalle = self.detalle_interaccion_dashboard(
                proyecto_id, definicion_viva,
                detalle_foto["pieza_id"], limite=LIMITE_FILAS_DATOS)
        except ValueError as error:
            raise ValueError(
                f"No se ha generado {nombre_formato}: {error} "
                "Exporta el PDF, la imagen PNG o el HTML, que sí "
                "llevan el panel tal como se ve.") from error
        # Contraste contra la foto: misma verdad o no hay archivo.
        suma_foto = detalle_foto.get("suma_medida")
        suma_detalle = completo_detalle.get("suma_medida")
        suma_cuadra = (
            suma_foto is None and suma_detalle is None) or (
            isinstance(suma_foto, int | float)
            and isinstance(suma_detalle, int | float)
            and abs(float(suma_foto) - float(suma_detalle))
            <= max(1e-9, abs(float(suma_foto)) * 1e-12))
        if completo_detalle.get("total_filas") \
                != detalle_foto.get("total_filas") or not suma_cuadra:
            raise ValueError(
                "Los datos han cambiado mientras se preparaba la "
                f"exportación y el detalle ya no cuadra con la "
                f"vista: no se ha generado {nombre_formato}. "
                "Vuelve a intentarlo desde la ventana de exportar.")
        ocultadas = list((foto.get("personales") or {}).get(
            "ocultadas") or [])
        filas = completo_detalle.get("filas") or []
        medida = completo_detalle.get("medida")
        suma_exportada = None
        if medida:
            valores_medida = [
                fila.get(medida) for fila in filas
                if isinstance(fila.get(medida), int | float)
                and not isinstance(fila.get(medida), bool)]
            if valores_medida:
                suma_exportada = sum(valores_medida)
        titulo_documento = self._titulo_documento_tapado(
            proyecto_id, definicion_viva, titulo, ocultadas,
            incluir_personales, filas_extra=filas)
        if ocultadas and not incluir_personales:
            valores_personales = {
                str(fila.get(columna)).strip()
                for fila in filas for columna in ocultadas
                if fila.get(columna) is not None
                and str(fila.get(columna)).strip()}
            filas = ocultar_valores_personales(
                [dict(fila) for fila in filas],
                ocultadas, valores_personales)
            columnas = [
                columna
                for columna in completo_detalle.get("columnas") or []
                if columna.get("nombre") not in ocultadas]
        else:
            columnas = completo_detalle.get("columnas") or []
        detalle = {
            "columnas": columnas,
            "filas": filas,
            "total_filas": completo_detalle.get("total_filas"),
            "exportadas": len(filas),
            "limite": LIMITE_FILAS_DATOS,
            "completo": detalle_foto.get("completo"),
            "total_salida": detalle_foto.get("total_salida"),
            "filas_guardadas": detalle_foto.get("filas_guardadas"),
            "filas_fuera_del_recorte": detalle_foto.get(
                "filas_fuera_del_recorte"),
            "medida": medida,
            "medida_llana": completo_detalle.get("medida_llana"),
            "suma_medida": suma_detalle,
            "suma_exportada": suma_exportada,
            "formato": completo_detalle.get("formato"),
        }
        self._puerta_cancelacion_exportar(cancelado)
        if formato_datos == "csv":
            contenido = escribir_csv_panel(
                foto, titulo_documento, detalle)
            mime = "text/csv; charset=utf-8"
        else:
            contenido = escribir_xlsx_panel(
                foto, titulo_documento, detalle)
            mime = ("application/vnd.openxmlformats-officedocument"
                    ".spreadsheetml.sheet")
        textos = self._textos_seguros_compartir(
            proyecto_id, definicion_viva, foto, titulo_documento,
            filas_extra=completo_detalle.get("filas") or [])
        nombre = self._nombre_archivo_compartido(
            foto, titulo_documento, formato_datos,
            textos["proyecto"])
        # Puerta P13: cancelado generando = sin línea D8.
        self._puerta_cancelacion_exportar(cancelado)
        self._registrar_exportacion_compartida(
            proyecto_id, foto, formato_datos, textos)
        return contenido, nombre, mime

    def exportar_panel_pdf(
        self,
        proyecto_id: str,
        panel_id: str,
        definicion: Any = None,
        titulo: str = "",
        confirmar_datos_viejos: bool = False,
        incluir_personales: bool = False,
        foto_comparada_id: str | None = None,
        imagenes: Any = None,
        cancelado: Callable[[], bool] | None = None,
    ) -> tuple[bytes, str, str]:
        """PDF A4 apaisado + anexo desde la foto G1 (F5 G2)."""
        return self._exportar_panel_documento(
            proyecto_id, panel_id, "pdf", definicion=definicion,
            titulo=titulo,
            confirmar_datos_viejos=confirmar_datos_viejos,
            incluir_personales=incluir_personales,
            foto_comparada_id=foto_comparada_id, imagenes=imagenes,
            cancelado=cancelado)

    def exportar_panel_png(
        self,
        proyecto_id: str,
        panel_id: str,
        definicion: Any = None,
        titulo: str = "",
        confirmar_datos_viejos: bool = False,
        incluir_personales: bool = False,
        foto_comparada_id: str | None = None,
        imagenes: Any = None,
        cancelado: Callable[[], bool] | None = None,
    ) -> tuple[bytes, str, str]:
        """Imagen PNG documento en claro desde la foto G1 (F5 G3).

        Panel entero recomponido en claro con pie de procedencia
        (D5 A), no captura de la ventana: las imágenes de gráfico
        llegan capturadas en claro por el cliente aunque la app
        esté en oscuro. Mismas confirmaciones y misma red de
        personales que el PDF, con registro D8 en la
        actividad del proyecto al completar (G6).
        """
        return self._exportar_panel_documento(
            proyecto_id, panel_id, "png", definicion=definicion,
            titulo=titulo,
            confirmar_datos_viejos=confirmar_datos_viejos,
            incluir_personales=incluir_personales,
            foto_comparada_id=foto_comparada_id, imagenes=imagenes,
            cancelado=cancelado)

    def exportar_panel_html(
        self,
        proyecto_id: str,
        panel_id: str,
        definicion: Any = None,
        titulo: str = "",
        confirmar_datos_viejos: bool = False,
        incluir_personales: bool = False,
        foto_comparada_id: str | None = None,
        imagenes: Any = None,
        cancelado: Callable[[], bool] | None = None,
    ) -> tuple[bytes, str, str]:
        """HTML congelado autónomo desde la foto G1 (F5 G4).

        Un solo archivo estático, sin JavaScript y sin red
        (D6 A): se abre en cualquier navegador sin ETLMaster,
        con el detalle como tabla de la muestra declarada y los
        gráficos incrustados en claro. Mismas confirmaciones y
        misma red de personales que PDF y PNG, con registro
        D8 en la actividad del proyecto al completar (G6).
        """
        return self._exportar_panel_documento(
            proyecto_id, panel_id, "html", definicion=definicion,
            titulo=titulo,
            confirmar_datos_viejos=confirmar_datos_viejos,
            incluir_personales=incluir_personales,
            foto_comparada_id=foto_comparada_id, imagenes=imagenes,
            cancelado=cancelado)

    def _exportar_panel_documento(
        self,
        proyecto_id: str,
        panel_id: str,
        formato: str,
        definicion: Any = None,
        titulo: str = "",
        confirmar_datos_viejos: bool = False,
        incluir_personales: bool = False,
        foto_comparada_id: str | None = None,
        imagenes: Any = None,
        cancelado: Callable[[], bool] | None = None,
    ) -> tuple[bytes, str, str]:
        """Documento (PDF G2, PNG G3 o HTML G4) desde la foto G1.

        Textos, cifras y pie salen de la foto compuesta en
        servidor; las imágenes son las de los gráficos ECharts
        del cliente (D4 A) y solo se incrustan. Una imagen de una
        pieza que no es gráfico, desmesurada o de un gráfico que
        agrupa una columna personal oculta se descarta y se
        declara en su hueco: los píxeles no tapan personales que
        la foto sí tapa en texto. Al completar, registra la
        exportación en la actividad del proyecto (G6/D8) sin
        valores personales; si el registro falla, no se
        entrega el archivo.
        """
        nombre_formato = {"pdf": "el PDF", "png": "la imagen PNG",
                          "html": "el HTML"}[formato]
        if not isinstance(titulo, str) or not titulo.strip():
            raise ValueError(
                "Pon un título al documento antes de exportar "
                f"{nombre_formato}: no se ha generado nada.")
        if len(titulo.strip()) > 160:
            raise ValueError(
                "El título del documento es demasiado largo "
                "(máximo 160 caracteres): acórtalo y vuelve a "
                "intentarlo. No se ha generado nada.")
        foto = self.componer_foto_exportacion(
            proyecto_id, panel_id, definicion=definicion,
            confirmar_datos_viejos=confirmar_datos_viejos,
            incluir_personales=incluir_personales,
            foto_comparada_id=foto_comparada_id)
        piezas_por_id = {pieza["id"]: pieza
                         for pieza in foto.get("piezas") or []}
        ocultadas = set((foto.get("personales") or {}).get(
            "ocultadas") or [])
        imagenes_png: dict[str, bytes] = {}
        descartadas: set[str] = set()
        total_bytes = 0
        for entrada in imagenes or []:
            if not isinstance(entrada, dict):
                raise ValueError(
                    "Las imágenes de los gráficos no han llegado "
                    f"como se esperaba: no se ha generado "
                    f"{nombre_formato}. Vuelve a intentarlo desde "
                    "la ventana de exportar.")
            pieza_id = entrada.get("pieza_id")
            pieza = piezas_por_id.get(pieza_id)
            if pieza is None or pieza.get("tipo") != "grafico":
                # Imagen ajena a las piezas del panel: no cuela.
                continue
            receta = pieza.get("receta") or {}
            datos = pieza.get("datos") or {}
            # Manual/banco (corrección 2 QA final 0.11.156): si
            # la pieza ya tapada en la foto lleva el marcador,
            # los píxeles del cliente pueden enseñar el valor
            # conocido del proyecto: imagen fuera y declarada.
            con_marcador_manual = (
                (foto.get("alcance") or {}).get("tipo_panel")
                == "manual_banco"
                and TEXTO_PERSONAL_OCULTO in str(pieza))
            if not incluir_personales and (
                    receta.get("columna") in ocultadas
                    or datos.get("columna_x") in ocultadas
                    or con_marcador_manual):
                descartadas.add(pieza_id)
                continue
            crudo = entrada.get("png_base64") or ""
            if not isinstance(crudo, str) \
                    or len(crudo) > 3_400_000:
                descartadas.add(pieza_id)
                continue
            if crudo.startswith("data:"):
                crudo = crudo.split(",", 1)[-1]
            try:
                png = base64.b64decode(crudo, validate=True)
            except (binascii.Error, ValueError):
                descartadas.add(pieza_id)
                continue
            total_bytes += len(png)
            if len(png) > 2_500_000 or total_bytes > 8_000_000:
                descartadas.add(pieza_id)
                continue
            imagenes_png[pieza_id] = png
        # El título tampoco desnuda personales en PDF/PNG/HTML
        # (residual de la corrección QA 0.11.152 P4/P14, que solo
        # tapó datos CSV/Excel): el tapado es el único que llega
        # al documento —cabecera, <title>/<h1>, píxeles— y al
        # nombre de archivo. Con inclusión confirmada no se tapa
        # y cada formato declara la inclusión.
        definicion_viva = deepcopy(
            definicion if definicion is not None else
            self._panel_o_error(proyecto_id, panel_id)["definicion"])
        titulo_documento = self._titulo_documento_tapado(
            proyecto_id, definicion_viva, titulo,
            sorted(ocultadas), incluir_personales)
        self._puerta_cancelacion_exportar(cancelado)
        if formato == "pdf":
            contenido = escribir_pdf_panel(
                foto, titulo_documento, imagenes_png, descartadas)
            mime = "application/pdf"
        elif formato == "png":
            contenido = escribir_png_panel(
                foto, titulo_documento, imagenes_png, descartadas)
            mime = "image/png"
        else:
            contenido = escribir_html_panel(
                foto, titulo_documento, imagenes_png, descartadas)
            mime = "text/html; charset=utf-8"
        textos = self._textos_seguros_compartir(
            proyecto_id, definicion_viva, foto, titulo_documento)
        nombre = self._nombre_archivo_compartido(
            foto, titulo_documento, formato, textos["proyecto"])
        # Puerta P13: cancelado generando = sin línea D8.
        self._puerta_cancelacion_exportar(cancelado)
        self._registrar_exportacion_compartida(
            proyecto_id, foto, formato, textos)
        return contenido, nombre, mime

    def _detalles_informes_dashboard(self, proyecto_id: str) -> list[dict]:
        """Detalle calculado de cada informe enviado al dashboard."""
        informes = self.repo.listar_informes(proyecto_id)
        # Una sola evaluación del banco para todas las tarjetas de
        # pieza; sin tarjetas, el dashboard ni toca el banco.
        evaluacion_banco = (
            self._evaluar_banco(proyecto_id)
            if any(informe.tipo == "pieza" for informe in informes)
            else None
        )
        return [
            self._detalle_informe(
                proyecto_id,
                informe,
                {"evaluacion_banco": evaluacion_banco},
            )
            for informe in informes
        ]

    def calidad_proyecto_dashboard(self, proyecto_id: str) -> dict:
        """Propiedades del proyecto: dashboard de calidad en Proyectos.

        Payload propio y ligero: no lleva paneles ni informes con sus
        tablas, y el payload del Dashboard tampoco lleva la calidad.
        Cada pantalla descarga solo lo que pinta.

        Args:
            proyecto_id: id del proyecto.

        Returns:
            Dict {proyecto, calidad_proyecto{elementos, cierre}}.

        Raises:
            ValueError: si el proyecto no existe.
        """
        proyecto = self._proyecto_o_error(proyecto_id)
        detalle = self.detalle_proyecto(proyecto_id)
        salidas = self.listar_salidas(proyecto_id)
        total_filas_salidas = sum(salida["num_filas"] for salida in salidas)
        total_filas_fuentes = sum(fuente["num_filas"] for fuente in detalle["fuentes"])
        actividad_reciente = self.repo.listar_actividad(proyecto_id, limite=5)
        if actividad_reciente:
            # El valor de la tarjeta es corto (la fecha); el detalle lleva
            # cada hecho con su fecha de negocio en Europe/Madrid.
            ultima = actividad_reciente[0]["fecha"].astimezone(ZoneInfo("Europe/Madrid"))
            valor_actividad = ultima.strftime("%d/%m/%Y")
            detalle_actividad = "\n".join(
                f"{hecho['fecha'].astimezone(ZoneInfo('Europe/Madrid')).strftime('%d/%m %H:%M')}"
                f" · {hecho['texto']}"
                for hecho in actividad_reciente
            )
        else:
            valor_actividad = "Sin actividad todavía"
            detalle_actividad = f"Proyecto «{proyecto.nombre}» recién creado."
        elementos = [
            {
                "id": "filas_salidas",
                "por_defecto": True,
                "titulo": "Filas en las salidas",
                "valor": total_filas_salidas,
                "detalle": (
                    f"En {len(salidas)} {_plural(len(salidas), 'salida', 'salidas')} del lienzo."
                    if salidas
                    else "Termina un flujo en una Salida para ver filas aquí."
                ),
            },
            {
                "id": "fuentes",
                "por_defecto": True,
                "titulo": "Fuentes cargadas",
                "valor": len(detalle["fuentes"]),
                "detalle": (
                    f"{_miles(total_filas_fuentes)} "
                    f"{_plural(total_filas_fuentes, 'fila cargada', 'filas cargadas')} "
                    "tal cual, en bruto."
                ),
            },
            {
                "id": "salidas",
                "por_defecto": True,
                "titulo": "Salidas",
                "valor": len(salidas),
                "detalle": (
                    ", ".join(salida["nombre"] for salida in salidas)
                    if salidas
                    else "Aún no hay ninguna salida en el lienzo."
                ),
            },
            {
                "id": "avisos",
                "por_defecto": True,
                "titulo": "Avisos por revisar",
                "valor": detalle["avisos_total"],
                "detalle": (
                    "Valores que no encajan con el tipo detectado de su columna; "
                    "se corrigen en el lienzo."
                    if detalle["avisos_total"]
                    else "Todo encaja con los tipos detectados."
                ),
            },
            {
                "id": "actividad",
                "por_defecto": True,
                "titulo": "Actividad reciente",
                "valor": valor_actividad,
                "detalle": detalle_actividad,
            },
        ]
        detalles = self._detalles_informes_dashboard(proyecto_id)
        # Cierre con logro (0.10.49), cifras reales del proyecto: filas
        # de las salidas al día (las de un resultado anterior con
        # cambios sin ejecutar no cuentan como de hoy), informes
        # listos para enseñar (al día, o comparar sin R con sus
        # descriptivas) y si una pieza o informe espera a R. Sin
        # confeti ni aviso mensual prometido: no hay mecanismo de
        # aviso y el cierre lo declara en la interfaz.
        filas_preparadas = sum(
            salida["num_filas"]
            for salida in salidas
            if salida["estado_datos"]["codigo"] == "actual"
        )
        informes_listos = sum(
            1
            for detalle_informe in detalles
            if detalle_informe["estado_datos"]["codigo"] == "actual"
            or detalle_informe.get("sin_contraste_r")
        )
        pieza_r_en_espera = any(
            detalle_informe.get("sin_contraste_r")
            or (
                detalle_informe["tipo"] == "r"
                and detalle_informe["estado_datos"]["codigo"]
                in ("sin_ejecutar", "error", "error_calculo")
                and any("R" in aviso for aviso in detalle_informe.get("avisos") or [])
            )
            for detalle_informe in detalles
        )
        return {
            "proyecto": {"id": proyecto.id, "nombre": proyecto.nombre},
            "calidad_proyecto": {
                "elementos": elementos,
                "cierre": {
                    "filas_preparadas": filas_preparadas,
                    "informes_listos": informes_listos,
                    "informes_total": len(detalles),
                    "pieza_r_en_espera": pieza_r_en_espera,
                    "mes_siguiente": self._mes_siguiente_texto(),
                    "aviso_mensual_disponible": False,
                },
            },
        }


    def _salidas_finales_para_arranque(self, proyecto_id: str) -> list[dict]:
        """Salidas finales con sus filas guardadas, sin ejecutar nada.

        Lee el resultado guardado al ejecutar (como el resto del
        Dashboard): abrir la pantalla nunca ejecuta en silencio.
        """
        salidas = self.repo.listar_salidas(proyecto_id)
        nodos, conexiones = self.repo.cargar_flujo(proyecto_id)
        resultados = self.repo.listar_resultados_paso(proyecto_id)
        vigencia = self._vigencia_nodos(proyecto_id, nodos, conexiones, resultados)
        huellas = self._huellas_actuales(proyecto_id, nodos, conexiones)
        completados, _intentos = self._completados_vigentes(
            proyecto_id, nodos, conexiones, resultados, huellas
        )
        visibles = self._nombres_visibles_salidas(proyecto_id, salidas, nodos, conexiones)
        # F4 G1: fuentes alimentadoras de cada salida (recorrido
        # inverso desde su nodo; una fuente no conectada no cuenta)
        # con la llegada de su última carga ya guardada en cargas.
        fuentes_por_id = {f.id: f for f in self.repo.listar_fuentes(proyecto_id)}
        ultima_por_fuente = {
            fid: self.repo.ultima_carga(fid) for fid in fuentes_por_id
        }
        # F4 G2: historial de cargas por alimentadora (orden de
        # llegada), acotado a las 20 más recientes con total
        # declarado; caché por fuente porque varias salidas pueden
        # compartirla. Solo lectura: abrir el panel no pide nada.
        historial_por_fuente: dict[
            str, tuple[list[dict], int, tuple[int, int] | None]] = {}

        def _historial(
            fuente_id: str,
        ) -> tuple[list[dict], int, tuple[int, int] | None]:
            if fuente_id not in historial_por_fuente:
                cargas = self.repo.listar_cargas(fuente_id)
                recientes = list(reversed(cargas[-20:]))
                historial_por_fuente[fuente_id] = (
                    [
                        {
                            "fecha": carga.fecha.isoformat(),
                            "num_filas": carga.num_filas,
                            "aviso_total": carga.aviso_total,
                            "es_ultima": indice == 0,
                        }
                        for indice, carga in enumerate(recientes)
                    ],
                    len(cargas),
                    # F4 G3: propuesta de cadencia sobre TODAS las
                    # cargas, no solo las 20 enseñadas.
                    _cadencia_propuesta(cargas),
                )
            return historial_por_fuente[fuente_id]
        entrantes: dict[str, list[str]] = {}
        for conexion in conexiones:
            entrantes.setdefault(conexion.destino_id, []).append(conexion.origen_id)
        hijos: dict[str, list[str]] = {}
        for nodo in nodos:
            if nodo.padre_id:
                hijos.setdefault(nodo.padre_id, []).append(nodo.id)
        nodo_por_id = {nodo.id: nodo for nodo in nodos}

        def _alimentadoras(nodo_salida_id: str) -> list[dict]:
            vistos: set[str] = set()
            fuentes_vistas: set[str] = set()
            pila = [nodo_salida_id]
            encontradas: list[dict] = []
            while pila:
                actual = pila.pop()
                if actual in vistos:
                    continue
                vistos.add(actual)
                nodo = nodo_por_id.get(actual)
                if nodo is not None and nodo.tipo == "fuente" and nodo.fuente_id:
                    fuente = fuentes_por_id.get(nodo.fuente_id)
                    if fuente is not None and fuente.id not in fuentes_vistas:
                        fuentes_vistas.add(fuente.id)
                        carga = ultima_por_fuente.get(fuente.id)
                        llegada = carga.fecha.isoformat() if carga else None
                        historial, historial_total, propuesta = _historial(
                            fuente.id)
                        cadencia = _cadencia_dias_fuente(fuente)
                        # Sin "id": el id técnico de la fuente no
                        # viaja en el payload (matriz G2 P9); el
                        # panel no lo usa ni lo enseña.
                        encontradas.append({
                            "nombre": fuente.nombre,
                            "origen": fuente.origen,
                            # F4 G2: origen concreto en llano (lista
                            # blanca, sin secretos) e historial.
                            "de_donde": _de_donde_fuente(fuente),
                            "historial": historial,
                            "historial_total": historial_total,
                            # F4 G3 (D1 A): cadencia declarada y,
                            # solo sin declarar y sin ser foto,
                            # propuesta desde el historial con su
                            # base; no se aplica sin confirmación.
                            "cadencia_dias": cadencia,
                            "cadencia_propuesta_dias": (
                                propuesta[0]
                                if propuesta and cadencia is None
                                and fuente.origen != "foto" else None),
                            "cadencia_propuesta_cargas": (
                                propuesta[1]
                                if propuesta and cadencia is None
                                and fuente.origen != "foto" else None),
                            "llegada_en": llegada,
                            "num_filas": carga.num_filas if carga else None,
                            "aviso_total": carga.aviso_total if carga else None,
                            "sin_cargar": carga is None,
                            # F4 G4 (D2 A): qué puede hacer
                            # «Actualizar ahora» con esta fuente,
                            # declarado sin id técnico ni secretos:
                            # directa / contrasena / archivo / foto /
                            # no_en_servidor / sin_conexion.
                            "reconsulta": self._clase_reconsulta(fuente),
                            "tabla_bd": (
                                str((fuente.detalle or {}).get("tabla") or "")
                                if fuente.origen == "base_datos" else ""
                            ),
                            "recarga_identica": bool(
                                llegada
                                and (fuente.detalle or {}).get(
                                    "recarga_identica_en") == llegada
                            ),
                        })
                pila.extend(entrantes.get(actual) or [])
                pila.extend(hijos.get(actual) or [])
                if nodo is not None and nodo.padre_id:
                    pila.append(nodo.padre_id)
            return encontradas
        def _ancestros(nodo_salida_id: str) -> set[str]:
            vistos: set[str] = set()
            pila = [nodo_salida_id]
            while pila:
                actual = pila.pop()
                if actual in vistos:
                    continue
                vistos.add(actual)
                pila.extend(entrantes.get(actual) or [])
                pila.extend(hijos.get(actual) or [])
                nodo = nodo_por_id.get(actual)
                if nodo is not None and nodo.padre_id:
                    pila.append(nodo.padre_id)
            return vistos

        def _componentes_sin_carga(valor: Any) -> Any:
            # La huella encadenada incluye el id de la carga: una
            # recarga idéntica la cambia aunque los datos sean los
            # mismos. Para certificar «solo idéntica» se comparan
            # los componentes de cada ancestro sin ese id y sin la
            # huella de entrada (que lo arrastra); contenido,
            # columnas, acción, parámetros y fecha de negocio sí
            # cuentan, así un paso editado a la vez no se esconde.
            if isinstance(valor, dict):
                return {
                    clave: _componentes_sin_carga(item)
                    for clave, item in valor.items()
                    if clave not in ("carga_id", "huella")
                }
            if isinstance(valor, list):
                return [_componentes_sin_carga(item) for item in valor]
            return valor

        def _solo_recarga_identica(
            nodo_salida_id: str, alimentadoras: list[dict], estado: dict
        ) -> bool:
            """Lo único posterior a ejecutar es recarga idéntica.

            Corrección QA 0.11.133 p8: la cabecera y el chip no
            prometen un cambio que no existe, pero solo cuando de
            verdad no hay otro cambio sin ejecutar.
            """
            if estado.get("codigo") != "cambios_sin_ejecutar":
                return False
            ejecutado = estado.get("ejecutado_en")
            if not ejecutado:
                return False
            try:
                momento_ej = datetime.fromisoformat(
                    str(ejecutado).replace("Z", "+00:00"))
            except ValueError:
                return False
            if momento_ej.tzinfo is None:
                momento_ej = momento_ej.replace(tzinfo=UTC)
            ahora = self._ahora()
            identicas = 0
            for fuente in alimentadoras:
                llegada = fuente.get("llegada_en")
                if not llegada:
                    continue
                try:
                    momento = datetime.fromisoformat(
                        str(llegada).replace("Z", "+00:00"))
                except ValueError:
                    return False
                if momento.tzinfo is None:
                    momento = momento.replace(tzinfo=UTC)
                if momento > ahora:
                    return False
                if momento > momento_ej:
                    if not fuente.get("recarga_identica"):
                        return False
                    identicas += 1
            if not identicas:
                return False
            for nodo_id in _ancestros(nodo_salida_id):
                nodo = nodo_por_id.get(nodo_id)
                if nodo is not None and nodo.padre_id:
                    continue  # dentro de caja: manda su caja
                guardado = completados.get(nodo_id)
                actual = huellas.get(nodo_id)
                if guardado is None or actual is None:
                    return False
                if _componentes_sin_carga(guardado.componentes) != \
                        _componentes_sin_carga(actual[0]):
                    return False
            return True

        # D10 re-QA 0.11.102: descartes atribuidos por columna
        # desde las filas de error guardadas de los pasos vigentes
        # (columnas_malas). Sin esto el perfil declaraba sanas
        # fecha/importe con 26/80 filas descartadas por ellas.
        # Solo se cargan los pasos con errores propios.
        columnas_con_descartes: dict[str, int] = {}
        # La salida hereda las filas de error de su paso anterior:
        # contarlas en los dos duplicaba la atribución (26 por
        # columna en vez de 13). Manda el paso que las apartó.
        tipos_nodo = {nodo.id: nodo.tipo for nodo in nodos}
        pasos_con_errores = [
            paso for paso in completados.values()
            if tipos_nodo.get(paso.nodo_id) != "salida"
        ] or list(completados.values())
        for paso in pasos_con_errores:
            if not paso.total_filas_error:
                continue
            con_errores = paso
            if not paso.filas_error:
                con_errores = self.repo.resultado_por_huella(
                    proyecto_id, paso.nodo_id, paso.huella) or paso
            for error in con_errores.filas_error:
                for columna_mala in error.get("columnas_malas") or ():
                    columnas_con_descartes[str(columna_mala)] = (
                        columnas_con_descartes.get(str(columna_mala), 0) + 1)
        finales = []
        for salida in salidas:
            guardado = completados.get(salida.nodo_id)
            if guardado is not None and not guardado.filas:
                # Las filas se cargan bajo demanda: solo las de las
                # salidas finales, no las de cada paso del flujo.
                con_filas = self.repo.resultado_por_huella(
                    proyecto_id, salida.nodo_id, guardado.huella
                )
                if con_filas is not None:
                    guardado = con_filas
            estado = vigencia.get(salida.nodo_id, _estado_datos("sin_ejecutar"))
            alimentadoras = _alimentadoras(salida.nodo_id)
            columnas = tuple(guardado.columnas) if guardado else tuple(salida.esquema)
            finales.append(
                {
                    "id": salida.id,
                    "nombre": visibles[salida.id],
                    "columnas": _columnas_a_dicts(columnas),
                    "filas": [dict(fila) for fila in guardado.filas] if guardado else [],
                    "num_filas": guardado.filas_salida if guardado else 0,
                    # Entrada y descartadas de verdad: las apartadas
                    # por error antes de llegar también cuentan, o el
                    # contexto diría «10 filas» de 20 sin avisar.
                    "filas_entrada": (
                        max(
                            guardado.filas_entrada + guardado.errores_previos,
                            guardado.filas_salida
                            + guardado.descartadas
                            + guardado.total_filas_error
                            + guardado.errores_previos,
                        )
                        if guardado
                        else 0
                    ),
                    "descartadas": (
                        guardado.descartadas
                        + guardado.total_filas_error
                        + guardado.errores_previos
                        if guardado
                        else 0
                    ),
                    "columnas_con_descartes": dict(columnas_con_descartes),
                    "completo": bool(guardado.completo) if guardado else False,
                    "estado_datos": {
                        **{
                            clave: estado[clave]
                            for clave in ("codigo", "etiqueta", "ejecutado_en")
                        },
                        "solo_recarga_identica": _solo_recarga_identica(
                            salida.nodo_id, alimentadoras, estado),
                    },
                    "fuentes_alimentadoras": alimentadoras,
                    # F4 G2: retención vigente para declararla en el
                    # panel (0 = se conservan todas las cargas).
                    "retencion_cargas": int(self.retencion_cargas or 0),
                }
            )
        return finales

    def _arranque_dashboard(self, proyecto_id: str, salida_id: str | None = None) -> dict:
        """Arranque dinámico (F2) desde una salida final elegida.

        Sin elección, la principal es la primera salida con filas
        guardadas; con ``salida_id`` se compone desde esa (D7: con
        varias salidas, todas se mencionan y se puede elegir). Sin
        ninguna con filas, el arranque dice el primer paso y no
        finge cifras.
        """
        finales = self._salidas_finales_para_arranque(proyecto_id)
        if salida_id:
            principal = next((s for s in finales if s["id"] == salida_id), None)
            if principal is None:
                raise ValueError("Esa salida ya no está en el proyecto.")
        else:
            principal = next((s for s in finales if s["filas"]), None)
        if principal is None:
            principal = finales[0] if finales else {
                "id": None, "nombre": "Sin salidas", "columnas": [],
                "filas": [], "num_filas": 0, "completo": False,
                "estado_datos": {"codigo": "sin_ejecutar",
                                 "etiqueta": "Sin ejecutar",
                                 "ejecutado_en": None},
            }
        arranque = componer_arranque(principal)
        # Las propuestas viajan ya calculadas con TODO el periodo y
        # su motivo lo declara; al aceptarlas se guarda solo su
        # receta y la pieza seguirá el filtro de periodo del panel.
        for propuesta in arranque["propuestas"]:
            try:
                propuesta["pieza"]["datos"] = calcular_pieza_arranque(
                    propuesta["pieza"], principal, arranque["perfil"], "todo"
                )
            except (ValueError, TypeError, KeyError):
                propuesta["pieza"]["datos"] = {}
        arranque["salidas"] = [
            {
                "id": s["id"],
                "nombre": s["nombre"],
                "num_filas": s["num_filas"],
                "con_filas": bool(s["filas"]),
                "principal": s["id"] == principal["id"],
            }
            for s in finales
        ]
        # Contexto, perfil y propuestas de CADA salida con filas: un
        # panel compuesto desde «clientes» habla de clientes en su
        # cabecera, su guía y sus propuestas, no de la principal.
        por_salida = {}
        for otra in finales:
            # También sin filas (corrección QA 0.11.133 p5): un
            # panel de una salida sin ejecutar habla de su reloj,
            # no del de la principal.
            if otra["id"] == principal["id"]:
                compuesto = arranque
            else:
                compuesto = componer_arranque(otra)
                for propuesta in compuesto["propuestas"]:
                    try:
                        propuesta["pieza"]["datos"] = calcular_pieza_arranque(
                            propuesta["pieza"], otra, compuesto["perfil"], "todo"
                        )
                    except (ValueError, TypeError, KeyError):
                        propuesta["pieza"]["datos"] = {}
            por_salida[otra["id"]] = {
                "hay_datos": compuesto["hay_datos"],
                "motivo": compuesto["motivo"],
                "contexto": compuesto["contexto"],
                "perfil": compuesto["perfil"],
                "propuestas": compuesto["propuestas"],
            }
        arranque["por_salida"] = por_salida
        # Para rellenar las piezas sin recargar filas de la BD ni
        # reperfilar la principal (D9); dashboard() lo retira antes
        # de devolver el payload.
        arranque["_finales"] = {s["id"]: s for s in finales}
        return arranque

    def _rellenar_piezas_arranque(self, paneles: list[dict],
                                  proyecto_id: str,
                                  finales: dict | None = None,
                                  perfiles: dict | None = None) -> list[dict]:
        """Recalcula al cargar las cifras de las piezas del arranque.

        La definición guardada solo lleva la receta; si la salida ya
        no está, la pieza lo dice en su hueco sin tumbar la pantalla.
        """
        perfiles = dict(perfiles or {})
        for panel in paneles:
            definicion = panel["definicion"]
            interaccion = interaccion_de_definicion(definicion)
            seleccion = interaccion["seleccion_periodo"]
            for filtro in definicion.get("filtros") or []:
                receta_f = (filtro.get("opciones") or {}).get("arranque") or {}
                if receta_f.get("rol") == "filtro_periodo":
                    # El select marca su caducado contra los datos de
                    # hoy: opciones vivas y «(caducado)» si el periodo
                    # guardado ya no existe, sin perder la selección.
                    if finales is None:
                        finales = {
                            s["id"]: s
                            for s in self._salidas_finales_para_arranque(
                                proyecto_id
                            )
                        }
                    salida_f = finales.get(receta_f.get("salida_id"))
                    if salida_f is not None and salida_f["filas"]:
                        if salida_f["id"] not in perfiles:
                            perfiles[salida_f["id"]] = perfilar_salida(salida_f)
                        refrescar_filtro_periodo(
                            filtro, perfiles[salida_f["id"]]
                        )
            for pieza in definicion.get("piezas") or []:
                receta = (pieza.get("opciones") or {}).get("arranque") or {}
                if not receta.get("rol"):
                    continue
                if finales is None:
                    finales = {
                        s["id"]: s
                        for s in self._salidas_finales_para_arranque(proyecto_id)
                    }
                salida = finales.get(receta.get("salida_id"))
                if salida is None or not salida["filas"]:
                    pieza["datos"] = {
                        "avisos": [], "supuestos": [], "resumen": None,
                        "cuentas": None, "cifra": None,
                        "texto": "La salida de la que salía esta pieza ya "
                                 "no tiene filas guardadas. Pulsa "
                                 "«▶ Ejecutar transformación» en este "
                                 "Dashboard o quita la pieza; el resto "
                                 "sigue igual.",
                        "aviso": True, "motivo": "sin_salida", "nivel": "ambar",
                    }
                    continue
                if salida["id"] not in perfiles:
                    perfiles[salida["id"]] = perfilar_salida(salida)
                try:
                    pieza["datos"] = calcular_pieza_arranque(
                        pieza, salida, perfiles[salida["id"]], seleccion,
                        filtros_extra=filtros_para_pieza(interaccion, pieza),
                        comparacion=interaccion["comparacion"],
                    )
                    # Título automático al día en el payload (grupo 5):
                    # si la receta cambió, el título guardado viejo no
                    # promete otra cifra; el manual se respeta.
                    automatico = (pieza["datos"].get("extras") or {}).get(
                        "titulo_automatico")
                    if automatico and not receta.get("titulo_manual"):
                        pieza["titulo"] = automatico
                except (ValueError, TypeError, KeyError):
                    pieza["datos"] = {
                        "avisos": [], "supuestos": [], "resumen": None,
                        "cuentas": None, "cifra": None,
                        "texto": "Esta pieza no se ha podido recalcular "
                                 "con las columnas actuales de su salida. "
                                 "Quítala o compone de nuevo desde "
                                 "«Calcular»; el resto sigue igual.",
                        "aviso": True, "motivo": "sin_salida", "nivel": "ambar",
                    }
        return paneles

    def recalcular_interaccion_dashboard(
        self, proyecto_id: str, definicion: Any, afectadas: Any = None
    ) -> dict:
        """Recalcula SOLO las piezas afectadas por una interacción (F3).

        El lienzo manda la definición tal como se está viendo y la
        lista de afectadas que el filtro declara; el productor
        recalcula esas y devuelve solo sus datos nuevos. El resto de
        la pantalla no se toca ni parpadea (Bloque 5). Una pieza que
        no sale de una salida (manual o enviada del banco) se declara
        no recalculable en vez de fingir una cifra nueva.
        """
        self._proyecto_o_error(proyecto_id)
        definicion = validar_definicion(definicion)
        interaccion = interaccion_de_definicion(definicion)
        piezas = definicion.get("piezas") or []
        if afectadas is None:
            ids = [p["id"] for p in piezas]
        elif isinstance(afectadas, list) and all(
            isinstance(i, str) for i in afectadas
        ):
            ids = list(dict.fromkeys(afectadas))
        else:
            raise ValueError("Las piezas afectadas tienen que venir en una lista.")
        por_id = {p["id"]: p for p in piezas}
        desconocidas = [i for i in ids if i not in por_id]
        if desconocidas:
            raise ValueError(
                "Esas piezas ya no están en el panel: " + ", ".join(desconocidas)
            )
        finales: dict | None = None
        perfiles: dict = {}
        recalculadas = []
        no_recalculables = []
        for pieza_id in ids:
            pieza = por_id[pieza_id]
            receta = (pieza.get("opciones") or {}).get("arranque") or {}
            if not receta.get("rol") or pieza.get("informe_id"):
                no_recalculables.append({
                    "id": pieza_id,
                    "motivo": (
                        "Su cifra la calcula su productor (banco o "
                        "edición manual): el filtro no la recorta."
                    ),
                })
                continue
            if finales is None:
                finales = {
                    s_["id"]: s_
                    for s_ in self._salidas_finales_para_arranque(proyecto_id)
                }
            salida = finales.get(receta.get("salida_id"))
            if salida is None or not salida["filas"]:
                recalculadas.append({
                    "id": pieza_id,
                    "datos": {
                        "avisos": [], "supuestos": [], "resumen": None,
                        "cuentas": None, "cifra": None,
                        "texto": "La salida de la que salía esta pieza ya "
                                 "no tiene filas guardadas; el resto "
                                 "sigue igual.",
                        "aviso": True, "motivo": "sin_salida",
                        "nivel": "ambar",
                    },
                })
                continue
            if salida["id"] not in perfiles:
                perfiles[salida["id"]] = perfilar_salida(salida)
            try:
                datos = calcular_pieza_arranque(
                    pieza, salida, perfiles[salida["id"]],
                    interaccion["seleccion_periodo"],
                    filtros_extra=filtros_para_pieza(interaccion, pieza),
                    comparacion=interaccion["comparacion"],
                )
            except (ValueError, TypeError, KeyError):
                datos = {
                    "avisos": [], "supuestos": [], "resumen": None,
                    "cuentas": None, "cifra": None,
                    "texto": "Esta pieza no se ha podido recalcular con "
                             "los filtros puestos; el resto sigue igual.",
                    "aviso": True, "motivo": "sin_salida", "nivel": "ambar",
                }
            recalculada = {"id": pieza_id, "datos": datos}
            automatico = (datos.get("extras") or {}).get("titulo_automatico")
            if automatico and not receta.get("titulo_manual"):
                recalculada["titulo"] = automatico
            recalculadas.append(recalculada)
        return {
            "piezas": recalculadas,
            "no_recalculables": no_recalculables,
            "afectadas": ids,
            "cruce": interaccion["cruce"],
            "comparacion": interaccion["comparacion"],
        }

    def detalle_interaccion_dashboard(
        self,
        proyecto_id: str,
        definicion: Any,
        pieza_id: str,
        buscar: str | None = None,
        orden_columna: str | None = None,
        orden_direccion: str | None = None,
        contexto: Any = None,
        limite: int = 100,
    ) -> dict:
        """Registros detrás de una cifra (F3: bajar al detalle).

        Mismo periodo y filtros que la cifra: la suma devuelta cuadra
        con el indicador pulsado. Con contexto (barra, tramo, punto
        o territorio pulsado, F3 G3) se recorta además a esa cifra
        concreta: el total cuadra con la barra/punto, no con la
        pieza entera. Contexto inválido se rechaza, no se ignora.
        """
        self._proyecto_o_error(proyecto_id)
        definicion = validar_definicion(definicion)
        pieza = next(
            (p for p in definicion.get("piezas") or [] if p["id"] == pieza_id),
            None,
        )
        if pieza is None:
            raise ValueError("Esa pieza ya no está en el panel.")
        receta = (pieza.get("opciones") or {}).get("arranque") or {}
        if not receta.get("rol"):
            raise ValueError(
                "Esta pieza no sale de una salida final: sus registros "
                "están en su tabla de detalle o en su productor."
            )
        interaccion = interaccion_de_definicion(definicion)
        finales = {
            s_["id"]: s_ for s_ in self._salidas_finales_para_arranque(proyecto_id)
        }
        salida = finales.get(receta.get("salida_id"))
        if salida is None or not salida["filas"]:
            raise ValueError(
                "La salida de esta pieza ya no tiene filas guardadas."
            )
        perfil = perfilar_salida(salida)
        seleccion_periodo = interaccion["seleccion_periodo"]
        filtros_extra = filtros_para_pieza(interaccion, pieza)
        if contexto is not None:
            if not isinstance(contexto, dict):
                raise ValueError("El contexto del detalle tiene que ser un objeto.")
            columna_ctx = contexto.get("columna")
            valores_ctx = contexto.get("valores")
            periodo_ctx = contexto.get("periodo")
            if columna_ctx is not None:
                columnas_perfil = {c["nombre"] for c in perfil["columnas"]}
                if columna_ctx not in columnas_perfil:
                    raise ValueError(
                        f"No hay una columna «{columna_ctx}» en esta salida."
                    )
                if (
                    not isinstance(valores_ctx, list)
                    or not valores_ctx
                    or len(valores_ctx) > 100
                    or not all(
                        isinstance(v, str | int | float | bool)
                        for v in valores_ctx
                    )
                ):
                    raise ValueError(
                        "El contexto del detalle necesita los valores "
                        "de la cifra pulsada."
                    )
                # «Otros» del top 10: las filas detrás son las del
                # resto agrupado, excluyendo las nombradas (QA
                # Grupo 2 F3 punto 6); excluir no booleano se
                # rechaza, no se ignora.
                excluir_ctx = contexto.get("excluir")
                if excluir_ctx is not None and not isinstance(
                    excluir_ctx, bool
                ):
                    raise ValueError(
                        "El contexto del detalle no se entiende."
                    )
                filtros_extra = [
                    *filtros_extra,
                    {"columna": columna_ctx, "valores": list(valores_ctx),
                     "origen": "detalle",
                     **({"excluir": True} if excluir_ctx else {})},
                ]
            elif periodo_ctx is not None:
                if not isinstance(periodo_ctx, str) or not periodo_ctx:
                    raise ValueError("El periodo del detalle no vale.")
                seleccion_periodo = periodo_ctx
            else:
                raise ValueError(
                    "El contexto del detalle necesita columna y valores, "
                    "o un periodo."
                )
        # Sin contexto de cifra concreta, el detalle de un
        # indicador o de la pieza detalle mira el mismo universo
        # que la cifra: con «otra categoría» puesta, el resto o
        # la elegida, no el total (G4 F3).
        rol_detalle = receta.get("rol")
        comparacion_detalle = (
            interaccion.get("comparacion")
            if not (isinstance(contexto, dict) and contexto.get("columna"))
            and rol_detalle
            and (rol_detalle.startswith("indicador")
                 or rol_detalle == "detalle")
            else None
        )
        return detalle_registros(
            pieza,
            salida,
            perfil,
            seleccion_periodo,
            filtros_extra=filtros_extra,
            limite=limite,
            buscar=buscar,
            orden_columna=orden_columna,
            orden_direccion=orden_direccion,
            comparacion=comparacion_detalle,
        )


    def crear_panel_arranque(
        self, proyecto_id: str, salida_id: str | None = None
    ) -> dict:
        """Panel nuevo compuesto desde una salida final (F2, D7)."""
        self._proyecto_o_error(proyecto_id)
        arranque = self._arranque_dashboard(proyecto_id, salida_id)
        if not arranque["hay_datos"]:
            raise ValueError(arranque["motivo"])
        panel = self.crear_panel_dashboard(
            proyecto_id,
            nombre=f"Resumen de {arranque['perfil']['nombre']}"[:120],
            definicion=arranque["definicion"],
        )
        return self._rellenar_piezas_arranque(
            [panel],
            proyecto_id,
            finales=arranque.get("_finales"),
            perfiles={arranque["perfil"]["salida_id"]: arranque["perfil"]},
        )[0]

    def _fuentes_alimentadoras_de_salida(
        self, proyecto_id: str, salida: Salida
    ) -> list[Fuente]:
        """Fuentes que alimentan una salida (recorrido inverso G1)."""
        nodos, conexiones = self.repo.cargar_flujo(proyecto_id)
        fuentes_por_id = {f.id: f for f in self.repo.listar_fuentes(proyecto_id)}
        entrantes: dict[str, list[str]] = {}
        for conexion in conexiones:
            entrantes.setdefault(conexion.destino_id, []).append(conexion.origen_id)
        hijos: dict[str, list[str]] = {}
        for nodo in nodos:
            if nodo.padre_id:
                hijos.setdefault(nodo.padre_id, []).append(nodo.id)
        nodo_por_id = {nodo.id: nodo for nodo in nodos}
        vistos: set[str] = set()
        fuentes_vistas: set[str] = set()
        encontradas: list[Fuente] = []
        pila = [salida.nodo_id]
        while pila:
            actual = pila.pop()
            if actual in vistos:
                continue
            vistos.add(actual)
            nodo = nodo_por_id.get(actual)
            if nodo is not None and nodo.tipo == "fuente" and nodo.fuente_id:
                fuente = fuentes_por_id.get(nodo.fuente_id)
                if fuente is not None and fuente.id not in fuentes_vistas:
                    fuentes_vistas.add(fuente.id)
                    encontradas.append(fuente)
            pila.extend(entrantes.get(actual) or [])
            pila.extend(hijos.get(actual) or [])
            if nodo is not None and nodo.padre_id:
                pila.append(nodo.padre_id)
        return encontradas

    def guardar_cadencia_fuente(
        self,
        proyecto_id: str,
        salida_id: str,
        nombre_fuente: str,
        cadencia_dias: int | None,
    ) -> dict:
        """Declara o quita la cadencia esperada de una alimentadora.

        F4 G3 (D1 A): «espero datos nuevos cada N días», editable en
        el detalle C. Se resuelve por salida y nombre visible para
        no hacer viajar el id técnico de la fuente (vara G2 P9).
        Guardar no recarga ni ejecuta nada.

        Args:
            proyecto_id: id del proyecto.
            salida_id: salida que la fuente alimenta.
            nombre_fuente: nombre visible de la fuente.
            cadencia_dias: días entre datos nuevos esperados
                (1-365), o ``None`` para quitar la cadencia.

        Returns:
            Dict {nombre, cadencia_dias} ya guardado.

        Raises:
            ValueError: en llano si la salida/fuente no existe en ese
                proyecto, el nombre es ambiguo, la fuente es una
                foto fija o la cadencia sale de rango; nada guardado.
        """
        self._proyecto_o_error(proyecto_id)
        if cadencia_dias is not None and (
            _cadencia_dias_valida(cadencia_dias) is None
        ):
            raise ValueError(
                "La cadencia tiene que ser un número entero de días "
                f"entre {CADENCIA_DIAS_MIN} y {CADENCIA_DIAS_MAX} "
                "(cada día, cada semana, cada mes o cada N días). "
                "No se ha guardado nada."
            )
        salida = self._salida_o_error(proyecto_id, salida_id)
        nombre = " ".join(str(nombre_fuente or "").split())
        candidatas = [
            f for f in self._fuentes_alimentadoras_de_salida(proyecto_id, salida)
            if f.nombre == nombre
        ]
        if not candidatas:
            raise ValueError(
                f"«{nombre}» no alimenta esa salida en este proyecto, "
                "así que no se le puede declarar cadencia desde aquí. "
                "No se ha guardado nada."
            )
        if len(candidatas) > 1:
            raise ValueError(
                f"Hay {len(candidatas)} fuentes llamadas «{nombre}» "
                "alimentando esa salida y no se puede saber a cuál te "
                "refieres: renombra una en Llegada y vuelve a "
                "intentarlo. No se ha guardado nada."
            )
        fuente = candidatas[0]
        if fuente.origen == "foto":
            raise ValueError(
                f"«{nombre}» es una foto fija: no se actualiza, así "
                "que no tiene cadencia que esperar. No se ha "
                "guardado nada."
            )
        detalle = dict(fuente.detalle)
        if cadencia_dias is None:
            detalle.pop("cadencia_dias", None)
        else:
            detalle["cadencia_dias"] = cadencia_dias
        fuente.detalle = detalle
        self.repo.guardar_fuente(fuente)
        propuesta = (
            _cadencia_propuesta(self.repo.listar_cargas(fuente.id))
            if cadencia_dias is None else None
        )
        return {
            "nombre": fuente.nombre,
            "cadencia_dias": cadencia_dias,
            "cadencia_propuesta_dias": propuesta[0] if propuesta else None,
            "cadencia_propuesta_cargas": propuesta[1] if propuesta else None,
        }

    # -- F4 Grupo 4: «Actualizar ahora» manual y honesto (D2 A) --------
    # Recarga las alimentadoras reconsultables de la salida que se
    # mira (URL/API/Sheets/BD de archivo desde lo guardado; BD de
    # servidor con su contraseña pedida en el momento y nunca
    # guardada), declara archivo/foto sin fingirlos traídos y solo
    # reejecuta si ninguna reconsultable falló. Sin tocar Programar:
    # su ejecución en curso se respeta como cualquier otra.

    def _clase_reconsulta(self, fuente: Fuente) -> str:
        """Qué puede hacer «Actualizar ahora» con una fuente.

        Returns:
            ``directa`` (URL/API/Sheets/BD de archivo en local, desde
            lo guardado), ``contrasena`` (BD de servidor: se pide en
            el momento, no se guarda), ``archivo`` o ``foto`` (se
            declaran, no se traen), ``no_en_servidor`` (BD de archivo
            en modo servidor: no se intenta) o ``sin_conexion`` (le
            falta lo guardado para reconsultar: fallo declarado).
        """
        detalle = fuente.detalle or {}
        if fuente.origen == "foto":
            return "foto"
        if fuente.origen == "archivo":
            return "archivo"
        if fuente.origen in ("url", "api"):
            return "directa" if str(detalle.get("direccion") or "").strip() \
                else "sin_conexion"
        if fuente.origen == "sheets":
            return "directa" if str(detalle.get("hoja_id") or "").strip() \
                and str(detalle.get("pestana") or "").strip() \
                else "sin_conexion"
        if fuente.origen == "base_datos":
            try:
                tipo = bases_datos.tipo_bd(str(detalle.get("tipo") or ""))
            except ValueError:
                return "sin_conexion"
            if not str(detalle.get("tabla") or "").strip():
                return "sin_conexion"
            if tipo.get("archivo"):
                if self.modo_servidor:
                    return "no_en_servidor"
                return "directa" if str(
                    detalle.get("base_datos") or "").strip() \
                    else "sin_conexion"
            return "contrasena"
        return "sin_conexion"

    @staticmethod
    def _momento_madrid_texto(fecha: datetime) -> str:
        """Instante absoluto declarado: Europe/Madrid (D5, como G1)."""
        if fecha.tzinfo is None:
            fecha = fecha.replace(tzinfo=UTC)
        return fecha.astimezone(ZoneInfo("Europe/Madrid")).strftime(
            "%d/%m/%Y a las %H:%M (hora de Madrid)")

    @staticmethod
    def _momento_madrid_desde_iso(valor: Any) -> str | None:
        """ISO guardado a texto declarado en Madrid, o ``None``.

        Los avisos de la foto nunca llevan el ISO UTC crudo
        (corrección QA 0.11.145 P6): o va la fecha en
        Europe/Madrid declarada, o no va fecha.
        """
        if not isinstance(valor, str) or not valor.strip():
            return None
        try:
            fecha = datetime.fromisoformat(valor.strip())
        except ValueError:
            return None
        return Servicio._momento_madrid_texto(fecha)

    def _error_llano_actualizacion(
        self, fuente: Fuente, error: Exception, contrasena: Any = None
    ) -> str:
        """Motivo de fallo en llano, sin secretos ni ids técnicos.

        Los lectores ya lanzan ``ValueError`` en llano; aquí se quita
        cualquier resto: la contraseña pedida en el momento, la clave
        de API si apareciera, credenciales incrustadas en una
        dirección y la dirección guardada tal cual (se enseña limpia,
        como en el panel de fuentes G2).
        """
        if es_error_espacio(error):
            return MENSAJE_SIN_ESPACIO
        if not isinstance(error, ValueError):
            return (
                "No se ha podido traer: ha fallado la conexión con su "
                "origen. Comprueba que sigue disponible y vuelve a "
                "intentarlo; no se ha cambiado nada de esta fuente."
            )
        texto = bases_datos.quitar_contrasena(str(error), contrasena)
        detalle = fuente.detalle or {}
        direccion = str(detalle.get("direccion") or "")
        if direccion and direccion in texto:
            texto = texto.replace(direccion, _limpiar_direccion(direccion))
        texto = re.sub(
            r"(https?://)[^/\s@]+@", r"\1***@", texto, flags=re.IGNORECASE)
        from etlmaster.config import obtener_config

        clave = obtener_config().fuente_api_clave
        if clave:
            texto = texto.replace(clave, "***")
        if fuente.origen == "sheets" and (
            "Google" in texto or "sesión" in texto
        ) and "Llegada" not in texto:
            texto += (
                " Vuelve a conectar tu cuenta de Google en "
                "«2 · Llegada de datos» y reinténtalo; nunca te "
                "pediremos tu contraseña de Google."
            )
        return texto.strip() or (
            "No se ha podido traer y no se ha cambiado nada de esta "
            "fuente. Vuelve a intentarlo."
        )

    def _leer_origen_conectado(
        self, fuente: Fuente, contrasena: str | None
    ) -> tuple[list, list, dict]:
        """Relee una fuente conectada desde lo guardado, sin reteclear.

        Reutiliza los lectores y defensas de la carga inicial: clave
        API solo del entorno a destinos autorizados, destinos
        internos bloqueados en servidor, IP pública fijada en BD de
        servidor y BD de archivo prohibida en servidor.

        Returns:
            Terna (columnas, filas, detalle_a_actualizar): el detalle
            solo trae lo que puede cambiar al reconsultar (formato de
            la URL); identidad, dirección, tabla, hoja y cadencia
            declarada se conservan tal cual.

        Raises:
            ValueError: en llano, del lector de cada origen.
        """
        detalle = fuente.detalle or {}
        if fuente.origen == "url":
            direccion = fuentes_web.validar_direccion(
                str(detalle.get("direccion") or ""))
            columnas, filas, formato = fuentes_web.leer_archivo_url(
                direccion, bloquear_internas=self.modo_servidor)
            return columnas, filas, {"formato": formato}
        if fuente.origen == "api":
            direccion = fuentes_web.validar_direccion(
                str(detalle.get("direccion") or ""))
            columnas, filas = fuentes_web.leer_api(
                direccion,
                self._clave_api(bool(detalle.get("pide_clave")), direccion),
                bloquear_internas=self.modo_servidor,
            )
            return columnas, filas, {}
        if fuente.origen == "sheets":
            columnas, filas = self._google().leer_hoja(
                str(detalle.get("hoja_id") or ""),
                str(detalle.get("pestana") or ""))
            return columnas, filas, {}
        if fuente.origen == "base_datos":
            datos = {
                "tipo": detalle.get("tipo") or "",
                "servidor": detalle.get("servidor") or "",
                "puerto": detalle.get("puerto"),
                "base_datos": detalle.get("base_datos") or "",
                "usuario": detalle.get("usuario") or "",
                "tabla": detalle.get("tabla") or "",
            }
            direccion_fijada = self._validar_bd_en_servidor(datos)
            tipo = bases_datos.tipo_bd(str(datos["tipo"]))
            columnas, filas = bases_datos.leer_tabla_bd(
                tipo["id"],
                str(datos["servidor"]).strip() or None,
                datos["puerto"],
                str(datos["base_datos"]).strip() or None,
                datos["usuario"] or None,
                contrasena,
                str(datos["tabla"]).strip(),
                direccion_fijada=direccion_fijada,
            )
            return columnas, filas, {}
        raise ValueError(
            f"«{fuente.nombre}» no se puede traer desde aquí: vuelve a "
            "cargarla en «2 · Llegada de datos». No se ha cambiado nada."
        )

    def _registrar_carga_conectada(
        self,
        proyecto_id: str,
        fuente: Fuente,
        columnas_nombres: list,
        filas: list,
        detalle_nuevo: dict | None = None,
    ) -> dict:
        """Carga nueva en una fuente existente, hermana de recargar.

        Conserva id, identidad, nombre, detalle (incluida la
        cadencia declarada de G3) y nodo: no crea fuente duplicada.
        Misma verdad que «Volver a cargar» en Llegada: cuota antes de
        guardar, tipos y avisos, idéntica declarada sin cambios,
        excepciones de mes nuevo, aviso de esquema, carga atómica
        carga→fuente con retirada si falla, retención y actividad
        sin secretos.

        Returns:
            Dict {num_filas, aviso_total, sin_cambios, aviso_esquema,
            excepciones_mes_nuevo, llegada_en} de la carga registrada.
        """
        if self.comprobar_cuota_carga is not None:
            estimado = len(json.dumps(
                filas, ensure_ascii=False, default=str).encode("utf-8"))
            self.comprobar_cuota_carga(estimado)
        columnas = tuple(detectar_tipos(columnas_nombres, filas))
        aviso = aviso_tipos(columnas_nombres, filas)
        ahora = self._ahora()
        huella = hashlib.sha256(
            repr((columnas_nombres, filas)).encode("utf-8", "replace")
        ).hexdigest()
        ultima = self.repo.ultima_carga(fuente.id)
        identico = bool(ultima) and huella == fuente.huella_sha256
        if ultima is not None and not identico:
            # La huella guardada puede venir de un archivo subido a
            # mano sobre esta misma fuente: manda el contenido de la
            # última carga, no la forma en que llegó.
            filas_antes = self.repo.filas_de_carga(ultima.id)
            identico = (
                [columna.nombre for columna in fuente.columnas]
                == list(columnas_nombres)
                and json.dumps(filas_antes, ensure_ascii=False,
                               sort_keys=True, default=str)
                == json.dumps(filas, ensure_ascii=False,
                              sort_keys=True, default=str)
            )
        excepciones = self._excepciones_mes_nuevo(
            fuente, columnas_nombres, filas, int(aviso["total"]))
        aviso_esquema = self._aviso_esquema_recarga(
            [columna.nombre for columna in fuente.columnas],
            columnas_nombres)
        detalle = {**dict(fuente.detalle), **(detalle_nuevo or {})}
        if identico:
            detalle["recarga_identica_en"] = ahora.isoformat()
        else:
            detalle.pop("recarga_identica_en", None)
        actualizada = Fuente(
            id=fuente.id,
            proyecto_id=proyecto_id,
            nombre=fuente.nombre,
            tipo_archivo=fuente.tipo_archivo,
            huella_sha256=huella,
            columnas=columnas,
            creado_en=fuente.creado_en,
            origen=fuente.origen,
            identidad=fuente.identidad,
            detalle=detalle,
        )
        carga = Carga(
            id=_nuevo_id(),
            fuente_id=fuente.id,
            fecha=ahora,
            num_filas=len(filas),
            aviso_total=int(aviso["total"]),
        )
        # Atómica: primero la carga y después la fuente; si algo
        # falla, ni la fuente queda actualizada sin su carga ni la
        # carga queda en el historial sin la fuente que la describe.
        self.repo.guardar_carga(carga, filas)
        try:
            self.repo.guardar_fuente(actualizada)
        except Exception:
            with contextlib.suppress(Exception):
                self.repo.borrar_carga(carga.id)
            raise
        self._purgar_cargas_antiguas(fuente.id)
        self._actividad_segura(
            proyecto_id,
            f"Fuente «{fuente.nombre}» actualizada desde su origen con "
            f"{len(filas)} {_plural(len(filas), 'fila', 'filas')}"
            + ("; sin cambios respecto a la carga anterior."
               if identico else "; el historial se conserva."),
            ahora,
        )
        return {
            "num_filas": len(filas),
            "aviso_total": int(aviso["total"]),
            "sin_cambios": identico,
            "aviso_esquema": aviso_esquema,
            "excepciones_mes_nuevo": excepciones,
            "llegada_en": ahora.isoformat(),
        }

    @staticmethod
    def _texto_fuente_actualizada(nombre: str, resultado: dict) -> str:
        """Línea llana por fuente que llegó, con avisos si los hay."""
        filas = resultado["num_filas"]
        if resultado["sin_cambios"]:
            texto = (
                f"«{nombre}»: sin cambios, el origen devuelve lo "
                f"mismo ({_miles(filas)} "
                f"{_plural(filas, 'fila', 'filas')}); la carga queda "
                "registrada en el historial."
            )
        else:
            texto = (
                f"«{nombre}»: datos nuevos traídos, {_miles(filas)} "
                f"{_plural(filas, 'fila', 'filas')}."
            )
        if resultado["aviso_total"]:
            avisos = resultado["aviso_total"]
            texto += (
                f" Con {_miles(avisos)} "
                f"{_plural(avisos, 'aviso', 'avisos')} de tipos "
                "(valores que no encajan con el tipo detectado de su "
                "columna)."
            )
        if resultado.get("aviso_esquema"):
            texto += " " + resultado["aviso_esquema"]
        excepciones = resultado.get("excepciones_mes_nuevo") or {}
        if excepciones.get("resumen"):
            texto += " " + str(excepciones["resumen"])
        return texto

    def iniciar_actualizacion(
        self,
        proyecto_id: str,
        salida_id: str,
        contrasenas: list | None = None,
        solo_recalcular: bool = False,
    ) -> dict:
        """Inicia «Actualizar ahora» en segundo plano (D2 A).

        Actúa solo sobre las alimentadoras de esa salida. Las
        contraseñas de BD de servidor viajan asociadas por nombre
        visible y tabla (el id técnico no viaja), se usan solo para
        esa conexión y no se guardan, no quedan en el estado ni en
        registros. Sin contraseña para una BD de servidor, esa
        fuente queda sin tocar y declarada; el resto sigue.

        Args:
            proyecto_id: id del proyecto.
            salida_id: salida que se mira en el Dashboard.
            contrasenas: lista de {nombre, tabla, contrasena}.
            solo_recalcular: no traer nada y solo recalcular con lo
                cargado, declarado como tal (salida sin ninguna
                reconsultable, a elección de la persona).

        Returns:
            Estado de la actualización con el plan por fuente.

        Raises:
            ValueError: en llano si la salida no existe en ese
                proyecto, no tiene alimentadoras, ninguna se puede
                traer y no se pidió solo recalcular, o ya hay una
                ejecución/actualización en curso (doble clic).
        """
        self._proyecto_o_error(proyecto_id)
        salida = self._salida_o_error(proyecto_id, salida_id)
        alimentadoras = self._fuentes_alimentadoras_de_salida(
            proyecto_id, salida)
        if not alimentadoras:
            raise ValueError(
                "Esta salida no tiene fuentes alimentadoras conectadas "
                "en el lienzo, así que no hay nada que traer desde "
                "aquí. Conecta una fuente en «3 · Trabajo» y vuelve a "
                "intentarlo; no se ha cambiado nada."
            )
        clases = {f.id: self._clase_reconsulta(f) for f in alimentadoras}
        reconsultables = [
            f for f in alimentadoras
            if clases[f.id] in ("directa", "contrasena", "sin_conexion")
        ]
        if not reconsultables and not solo_recalcular:
            # Solo se nombran las clases presentes, con las mismas
            # palabras que la ayuda y el diálogo UI: atribuir a
            # archivo/foto una BD de archivo en servidor (o al revés)
            # es decir una verdad que no es la de esta salida
            # (parcial P18, QA final2 0.11.141).
            def nombres_de(clase: str) -> str:
                return ", ".join(
                    f"«{f.nombre}»" for f in alimentadoras
                    if clases[f.id] == clase)

            declaraciones = []
            if nombres_de("archivo"):
                declaraciones.append(
                    "Los archivos (" + nombres_de("archivo") + ") se "
                    "vuelven a cargar en «2 · Llegada de datos»")
            fotos = [f for f in alimentadoras
                     if clases[f.id] == "foto"]
            if len(fotos) == 1:
                declaraciones.append(
                    "La foto fija (" + nombres_de("foto") + ") no se "
                    "actualiza")
            elif fotos:
                declaraciones.append(
                    "Las fotos fijas (" + nombres_de("foto") + ") no "
                    "se actualizan")
            bds_archivo = [f for f in alimentadoras
                           if clases[f.id] == "no_en_servidor"]
            if len(bds_archivo) == 1:
                declaraciones.append(
                    "La base de datos de archivo ("
                    + nombres_de("no_en_servidor") + ") en el servicio "
                    "web no se conecta a archivos del servidor: queda "
                    "como está; sube el archivo nuevo por "
                    "«2 · Llegada de datos»")
            elif bds_archivo:
                declaraciones.append(
                    "Las bases de datos de archivo ("
                    + nombres_de("no_en_servidor") + ") en el servicio "
                    "web no se conectan a archivos del servidor: "
                    "quedan como están; sube el archivo nuevo por "
                    "«2 · Llegada de datos»")
            raise ValueError(
                "Ninguna fuente de esta salida se puede traer desde "
                "aquí: " + ". ".join(declaraciones) + ". No se ha "
                "traído ni recalculado nada."
            )
        # Contraseñas por nombre+tabla, consumidas en orden: dos BD
        # con el mismo nombre y tabla reciben cada una la suya en el
        # orden en que la cabecera las pidió. Solo viven en este
        # hilo y se borran al usarlas.
        pendientes = list(contrasenas or [])
        contrasena_por_fuente: dict[str, str | None] = {}
        for fuente in alimentadoras:
            if clases[fuente.id] != "contrasena":
                continue
            tabla = str((fuente.detalle or {}).get("tabla") or "")
            for indice, entrada in enumerate(pendientes):
                if not isinstance(entrada, dict):
                    continue
                if str(entrada.get("nombre") or "") == fuente.nombre \
                        and str(entrada.get("tabla") or "") == tabla:
                    valor = entrada.get("contrasena")
                    contrasena_por_fuente[fuente.id] = (
                        valor if isinstance(valor, str) else None)
                    pendientes.pop(indice)
                    break
        pendientes.clear()
        registro_ejecucion = self._registro_en_curso(_alcance_completa())
        registro_ejecucion["resumen"] = (
            "Actualizando las fuentes de esta salida…")
        registro = {
            "actualizando": True,
            "fase": "trayendo",
            "salida": self._nombres_visibles_salidas(
                proyecto_id, [salida],
                *self.repo.cargar_flujo(proyecto_id)).get(
                    salida.id, salida.nombre),
            "resumen": "Trayendo datos nuevos de las fuentes "
                       "conectadas de esta salida…",
            "fuentes": [
                {
                    "nombre": fuente.nombre,
                    "origen": fuente.origen,
                    "estado": "pendiente",
                    "texto": "",
                }
                for fuente in alimentadoras
            ],
            "ejecutado": False,
            "ejecucion_resumen": None,
            "detenida": False,
            "solo_recalcular": bool(solo_recalcular),
            "hay_archivos": any(
                clases[f.id] == "archivo" for f in alimentadoras),
            "iniciada_en": self._ahora().isoformat(),
            "terminada_en": None,
            "detener": registro_ejecucion["detener"],
        }
        with self._cerrojo_ejecucion:
            if proyecto_id in self._actualizaciones_en_curso:
                raise ValueError(
                    "Ya se están actualizando las fuentes de esta "
                    "salida: espera a que termine o detén la "
                    "actualización."
                )
            if proyecto_id in self._ejecuciones_en_curso:
                raise ValueError(
                    "Ya se está ejecutando la transformación de este "
                    "proyecto: espera a que termine o detén la "
                    "ejecución antes de actualizar."
                )
            self._actualizaciones_en_curso[proyecto_id] = registro
            self._ejecuciones_en_curso[proyecto_id] = registro_ejecucion
            self._ultima_actualizacion[proyecto_id] = registro
            self._errores_ejecucion.pop(proyecto_id, None)

        def trabajar() -> None:
            try:
                self._actualizar_en_hilo(
                    proyecto_id, alimentadoras, clases,
                    contrasena_por_fuente, registro, registro_ejecucion,
                    solo_recalcular=bool(solo_recalcular))
                # F4 G5: al terminar «Actualizar ahora» también se
                # comprueba la foto de cierre (idempotente; si la
                # reejecución ya la creó, no se duplica) y se declara
                # en el resumen, sin tocar Programar.
                try:
                    creadas = self.comprobar_fotos_cierre(proyecto_id)
                except Exception:
                    creadas = []
                if creadas:
                    registro["resumen"] = (
                        str(registro.get("resumen") or "") + " "
                        + " ".join(foto["anuncio"] for foto in creadas)
                    ).strip()
            except Exception:
                # Red de seguridad: el resumen nunca finge éxito.
                registro["resumen"] = (
                    "Algo ha fallado al actualizar y no se ha "
                    "presentado ningún resultado a medias como bueno. "
                    "Las cifras siguen siendo las de la última "
                    "ejecución; vuelve a intentarlo."
                )
            finally:
                contrasena_por_fuente.clear()
                registro["actualizando"] = False
                registro["fase"] = "terminada"
                registro["terminada_en"] = self._ahora().isoformat()
                with self._cerrojo_ejecucion:
                    if self._actualizaciones_en_curso.get(
                            proyecto_id) is registro:
                        self._actualizaciones_en_curso.pop(
                            proyecto_id, None)
                    if self._ejecuciones_en_curso.get(
                            proyecto_id) is registro_ejecucion:
                        self._ejecuciones_en_curso.pop(proyecto_id, None)

        hilo = threading.Thread(
            target=trabajar, name=f"actualizacion-{proyecto_id}",
            daemon=True)
        hilo.start()
        return self.estado_actualizacion(proyecto_id)

    def _actualizar_en_hilo(
        self,
        proyecto_id: str,
        alimentadoras: list,
        clases: dict,
        contrasena_por_fuente: dict,
        registro: dict,
        registro_ejecucion: dict,
        *,
        solo_recalcular: bool,
    ) -> None:
        """Trae en serie, declara lo no traído y reejecuta si procede.

        Orden y atomicidad de la matriz: primero todas las
        reconsultables (cada una deja su carga solo si llegó entera)
        y solo si ninguna falló se reejecuta; si alguna falló, las
        cifras siguen las de la última ejecución completa y el
        resumen nombra la caída con su última hora buena.
        """
        detener = registro["detener"]
        fallos = 0
        traidas = 0
        nuevas = 0
        sin_cambios = 0
        sin_tocar = 0
        for fuente, linea in zip(
                alimentadoras, registro["fuentes"], strict=True):
            clase = clases[fuente.id]
            if solo_recalcular:
                linea["estado"] = "declarada"
                linea["texto"] = self._texto_no_traida(
                    fuente, clase, solo_recalcular=True)
                continue
            if clase == "archivo":
                linea["estado"] = "archivo"
                linea["texto"] = (
                    f"«{fuente.nombre}» es un archivo: no se trae "
                    "desde aquí; vuelve a cargarlo en "
                    "«2 · Llegada de datos» si hay uno nuevo.")
                continue
            if clase == "foto":
                linea["estado"] = "foto"
                linea["texto"] = (
                    f"«{fuente.nombre}» es una foto fija "
                    f"({_de_donde_fuente(fuente)}): no se actualiza.")
                continue
            if clase == "no_en_servidor":
                linea["estado"] = "declarada"
                linea["texto"] = (
                    f"«{fuente.nombre}» es una base de datos de "
                    "archivo y en el servicio web no se conecta a "
                    "archivos del servidor: queda como está; sube el "
                    "archivo nuevo por «2 · Llegada de datos».")
                continue
            if clase == "contrasena" \
                    and contrasena_por_fuente.get(fuente.id) is None:
                sin_tocar += 1
                linea["estado"] = "sin_tocar"
                tabla = str((fuente.detalle or {}).get("tabla") or "")
                linea["texto"] = (
                    f"«{fuente.nombre}» (tabla «{tabla}») queda sin "
                    "tocar: no se ha dado su contraseña, así que no "
                    "se ha traído nada de ella y su última carga "
                    "sigue siendo la de antes.")
                continue
            if detener.is_set():
                linea["estado"] = "detenida"
                linea["texto"] = (
                    f"«{fuente.nombre}» no se ha traído porque se "
                    "detuvo la actualización antes de llegar a ella.")
                continue
            if clase == "sin_conexion":
                fallos += 1
                linea["estado"] = "fallo"
                linea["texto"] = (
                    f"«{fuente.nombre}» no se ha podido traer: no "
                    "consta guardado desde dónde reconsultarla. "
                    "Vuelve a cargarla en «2 · Llegada de datos»."
                    + self._texto_ultima_hora_buena(fuente))
                continue
            linea["estado"] = "trayendo"
            registro["resumen"] = f"Trayendo «{fuente.nombre}»…"
            contrasena = contrasena_por_fuente.pop(fuente.id, None)
            try:
                columnas, filas, detalle_nuevo = \
                    self._leer_origen_conectado(fuente, contrasena)
                with self._cerrojo:
                    resultado = self._registrar_carga_conectada(
                        proyecto_id, fuente, columnas, filas,
                        detalle_nuevo)
            except Exception as error:
                fallos += 1
                linea["estado"] = "fallo"
                linea["texto"] = (
                    f"«{fuente.nombre}» no se ha podido traer: "
                    + self._error_llano_actualizacion(
                        fuente, error, contrasena)
                    + self._texto_ultima_hora_buena(fuente))
            else:
                traidas += 1
                if resultado["sin_cambios"]:
                    sin_cambios += 1
                else:
                    nuevas += 1
                linea["estado"] = (
                    "sin_cambios" if resultado["sin_cambios"] else "llego")
                linea["num_filas"] = resultado["num_filas"]
                linea["sin_cambios"] = resultado["sin_cambios"]
                linea["texto"] = self._texto_fuente_actualizada(
                    fuente.nombre, resultado)
            finally:
                contrasena = None
        detenida = bool(detener.is_set()) and not solo_recalcular
        registro["detenida"] = detenida
        if fallos or detenida:
            # No se reejecuta: las cifras enseñadas siguen siendo las
            # de la última ejecución completa, y lo ya llegado queda
            # en el historial declarado como dato nuevo sin ejecutar.
            partes = []
            if detenida:
                partes.append(
                    "Actualización detenida: no se ha recalculado y "
                    "ningún resultado a medias se presenta como bueno.")
            if fallos:
                partes.append(
                    "No se ha recalculado porque "
                    + ("una fuente no ha llegado"
                       if fallos == 1 else
                       f"{fallos} fuentes no han llegado")
                    + ": las cifras siguen siendo las de la última "
                    "ejecución completa.")
            if traidas:
                # La coletilla dice lo que pasó de verdad: detenida
                # no es caída y no se habla de una fuente caída que
                # no cayó (QA 0.11.138, P14).
                if fallos and detenida:
                    cuando = (
                        "cuando la fuente caída vuelva, pulsa "
                        "«Actualizar ahora» otra vez para traer lo "
                        "que falta, o")
                elif fallos:
                    cuando = (
                        "cuando la fuente caída vuelva, pulsa "
                        "«Actualizar ahora» otra vez o")
                else:
                    cuando = (
                        "cuando quieras, pulsa «Actualizar ahora» "
                        "otra vez para traer lo que falta, o")
                partes.append(
                    "Lo que sí ha llegado queda en el historial como "
                    "dato nuevo sin ejecutar; " + cuando + " "
                    "«▶ Ejecutar transformación» para recalcular con "
                    "lo cargado.")
            registro["resumen"] = " ".join(partes)
            return
        registro["fase"] = "ejecutando"
        registro["resumen"] = (
            "Recalculando con lo cargado…" if solo_recalcular else
            "Datos traídos: recalculando la transformación…")
        try:
            resultado = self.ejecutar_transformacion(
                proyecto_id,
                _registro_previo=registro_ejecucion,
                _desde_actualizacion=True,
            )
        except ValueError as error:
            registro["ejecucion_resumen"] = str(error)
            registro["resumen"] = (
                ("Se ha traído lo que se podía traer, pero no se ha "
                 "podido recalcular: " if not solo_recalcular else
                 "No se ha podido recalcular con lo cargado: ")
                + str(error)
                + " Las cifras siguen siendo las de la última "
                "ejecución completa.")
            return
        except Exception as error:
            registro["ejecucion_resumen"] = (
                MENSAJE_SIN_ESPACIO if es_error_espacio(error) else
                "Algo ha fallado al recalcular y no se ha guardado "
                "el resultado nuevo; el anterior sigue ahí.")
            registro["resumen"] = (
                registro["ejecucion_resumen"]
                + " Las cifras siguen siendo las de la última "
                "ejecución completa.")
            return
        ejecucion = resultado.get("ejecucion") or {}
        registro["ejecutado"] = True
        registro["ejecucion_resumen"] = ejecucion.get("resumen") or ""
        # Detener corta entre pasos: si se pidió cuando ya no
        # quedaban pasos por cortar, el recálculo completa y se
        # declara, no se calla ni se finge detenido (P14).
        nota_detener_tarde = (
            " Se pidió detener, pero el recálculo ya estaba "
            "terminando y ha completado entre pasos sin nada a "
            "medias."
            if detener.is_set()
            and ejecucion.get("estado") != "detenida" else "")
        if ejecucion.get("estado") == "detenida":
            registro["detenida"] = True
            registro["resumen"] = (
                "Recálculo detenido entre pasos: el resultado "
                "anterior se conserva marcado como antiguo y ningún "
                "resultado a medias se presenta como bueno. "
                + str(registro["ejecucion_resumen"]))
        elif ejecucion.get("estado") == "completada_con_errores":
            registro["resumen"] = (
                "Actualizado con errores en alguna rama: la que "
                "falló conserva su resultado anterior y lo declara. "
                + str(registro["ejecucion_resumen"]))
        elif solo_recalcular:
            registro["resumen"] = (
                "Solo recalculado con lo ya cargado: no se ha traído "
                "ningún dato nuevo, así que la llegada de cada "
                "fuente sigue siendo la de antes.")
        elif nuevas:
            registro["resumen"] = (
                "Actualizado: datos traídos de las fuentes conectadas "
                "de esta salida y cifras recalculadas. "
                + str(registro["ejecucion_resumen"]))
        elif sin_cambios:
            registro["resumen"] = (
                "Actualizado sin cambios: el origen devuelve lo "
                "mismo, la carga queda registrada y las cifras se "
                "han recalculado con lo cargado. "
                + str(registro["ejecucion_resumen"]))
        else:
            # Solo declaradas/sin tocar (p. ej. BD sin contraseña):
            # no se finge traído lo que no llegó.
            registro["resumen"] = (
                "No se ha traído ningún dato nuevo: lo declarado "
                "abajo queda como estaba y se ha recalculado con lo "
                "ya cargado; la llegada de cada fuente sigue siendo "
                "la de antes. "
                + str(registro["ejecucion_resumen"]))
        registro["resumen"] += nota_detener_tarde

    def _texto_no_traida(
        self, fuente: Fuente, clase: str, *, solo_recalcular: bool
    ) -> str:
        """Declaración llana de una fuente no traída al recalcular."""
        if clase == "archivo":
            return (
                f"«{fuente.nombre}» es un archivo: sigue con su "
                "última carga; vuelve a cargarlo en "
                "«2 · Llegada de datos» si hay uno nuevo.")
        if clase == "foto":
            return (
                f"«{fuente.nombre}» es una foto fija "
                f"({_de_donde_fuente(fuente)}): no se actualiza.")
        if clase == "no_en_servidor":
            # Específica, como en la actualización normal: la
            # genérica callaba por qué no se trae (P18).
            return (
                f"«{fuente.nombre}» es una base de datos de archivo "
                "y en el servicio web no se conecta a archivos del "
                "servidor: queda como está; sube el archivo nuevo "
                "por «2 · Llegada de datos».")
        return (
            f"«{fuente.nombre}» no se ha traído en este recálculo: "
            "sigue con su última carga.")

    def _texto_ultima_hora_buena(self, fuente: Fuente) -> str:
        """Última hora buena de una caída, para enlazar con G3."""
        ultima = self.repo.ultima_carga(fuente.id)
        if ultima is None:
            return (" Aún no tiene ninguna carga buena: no hay hora "
                    "buena anterior que enseñar.")
        return (
            " Su última hora buena es el "
            + self._momento_madrid_texto(ultima.fecha)
            + "; las cifras siguen siendo de esa llegada.")

    def estado_actualizacion(self, proyecto_id: str) -> dict:
        """Estado de «Actualizar ahora»: en curso o último resumen.

        Sin contraseñas ni ids técnicos: nombre visible, estado y
        texto llano por fuente, fase y resumen.
        """
        self._proyecto_o_error(proyecto_id)
        registro = self._actualizaciones_en_curso.get(proyecto_id) \
            or self._ultima_actualizacion.get(proyecto_id)
        if registro is None:
            return {
                "actualizando": False,
                "fase": "sin_actualizar",
                "salida": "",
                "resumen": "",
                "fuentes": [],
                "ejecutado": False,
                "ejecucion_resumen": None,
                "detenida": False,
                "solo_recalcular": False,
                "hay_archivos": False,
                "iniciada_en": None,
                "terminada_en": None,
            }
        return {
            clave: (
                [dict(linea) for linea in registro["fuentes"]]
                if clave == "fuentes" else registro.get(clave))
            for clave in (
                "actualizando", "fase", "salida", "resumen", "fuentes",
                "ejecutado", "ejecucion_resumen", "detenida",
                "solo_recalcular", "hay_archivos", "iniciada_en",
                "terminada_en")
        }

    def detener_actualizacion(self, proyecto_id: str) -> dict:
        """Pide detener la actualización en curso, con honestidad.

        Entre fuentes impide las siguientes y la reejecución; una
        petición de red/BD ya en curso no se corta a mitad (termina
        o vence su espera: 15 s web, 10 s conexión BD) y lo que
        llegue queda en el historial declarado. Ya recalculando, es
        el Detener de siempre entre pasos (mismo registro).
        """
        self._proyecto_o_error(proyecto_id)
        registro = self._actualizaciones_en_curso.get(proyecto_id)
        if registro is not None:
            registro["detener"].set()
            # El texto dice la fase real (QA 0.11.138, P14): ya
            # recalculando no hay ninguna fuente llegando; se corta
            # entre pasos y, si ya está terminando, puede completar
            # y el resumen final lo declarará.
            if registro.get("fase") == "ejecutando":
                registro["resumen"] = (
                    "Deteniendo el recálculo: se cortará entre "
                    "pasos, como el Detener de siempre, y el "
                    "resultado anterior se conservará marcado; si "
                    "ya está terminando puede completar y el "
                    "resumen lo declarará. Ningún resultado a "
                    "medias se presentará como bueno.")
            else:
                registro["resumen"] = (
                    "Deteniendo: la fuente que esté llegando "
                    "termina su espera (hasta 15 s en web, 10 s en "
                    "base de datos) y lo ya llegado quedará "
                    "declarado; no se traerá ninguna más ni se "
                    "recalculará a medias.")
        return self.estado_actualizacion(proyecto_id)

    def dashboard(self, proyecto_id: str) -> dict:
        """Devuelve el dashboard: paneles e informes dinámicos.

        Sin propiedades del proyecto: la calidad vive en Proyectos y
        viaja en su propio payload (``calidad_proyecto_dashboard``),
        nunca duplicada aquí.

        Args:
            proyecto_id: id del proyecto.

        Returns:
            Dict {proyecto, paneles, plantillas_panel, informes,
            ejecucion, salidas, copias_conservadas}.

        Raises:
            ValueError: si el proyecto no existe.
        """
        proyecto = self._proyecto_o_error(proyecto_id)
        # Salidas e informes leen el resultado guardado al ejecutar:
        # abrir el Dashboard nunca ejecuta la transformación en silencio.
        salidas = self.listar_salidas(proyecto_id)
        detalles = self._detalles_informes_dashboard(proyecto_id)
        paneles = self.listar_paneles_dashboard(proyecto_id)
        # Arranque dinámico (F2): la primera pantalla nace compuesta
        # desde las salidas finales; lo enviado por la persona se
        # suma después, nunca sustituye al armazón en silencio.
        arranque = self._arranque_dashboard(proyecto_id)
        if not paneles:
            definicion_defecto = (
                validar_definicion(arranque["definicion"])
                if arranque["hay_datos"]
                else definicion_por_defecto(detalles)
            )
            paneles = [
                {
                    "id": "por-defecto",
                    "proyecto_id": proyecto_id,
                    "nombre": "Resumen",
                    "definicion": definicion_defecto,
                    "orden": 1,
                    "creado_en": None,
                    "actualizado_en": None,
                    "guardado": False,
                }
            ]
        # F4 G5: al abrir el Dashboard se comprueba la foto de
        # cierre de cada panel guardado (perezosa e idempotente, con
        # fecha real de toma declarada). No ejecuta ni recarga nada:
        # lee el resultado guardado, como el resto de esta pantalla.
        try:
            fotos_creadas = self.comprobar_fotos_cierre(
                proyecto_id, paneles=paneles, arranque=arranque)
        except Exception:
            fotos_creadas = []
        paneles = self._rellenar_piezas_arranque(
            paneles,
            proyecto_id,
            finales=arranque.get("_finales"),
            perfiles={arranque["perfil"]["salida_id"]: arranque["perfil"]}
            if arranque["perfil"].get("salida_id")
            else None,
        )
        return {
            "fotos_historicas_creadas": fotos_creadas,
            "arranque": {
                "hay_datos": arranque["hay_datos"],
                "motivo": arranque["motivo"],
                "contexto": arranque["contexto"],
                "perfil": arranque["perfil"],
                "propuestas": arranque["propuestas"],
                "salidas": arranque["salidas"],
                "por_salida": arranque.get("por_salida") or {},
            },
            "proyecto": {"id": proyecto.id, "nombre": proyecto.nombre},
            "paneles": paneles,
            "plantillas_panel": [
                {
                    "clave": clave,
                    "nombre": plantilla["nombre"],
                    "descripcion": plantilla["descripcion"],
                    "modo_vista": plantilla["modo_vista"],
                }
                for clave, plantilla in PLANTILLAS_PANEL.items()
            ],
            "informes": detalles,
            "ejecucion": self.estado_ejecucion(proyecto_id),
            "salidas": [
                {"id": salida["id"], "nombre": salida["nombre"], "esquema": salida["esquema"]}
                for salida in salidas
            ],
            "copias_conservadas": [
                {
                    "id": copia.id,
                    "informe_nombre": copia.informe_nombre or "Informe eliminado",
                    "fecha": copia.fecha.isoformat(),
                    "destino": copia.destino,
                    "formato": copia.formato,
                }
                for copia in self.repo.listar_copias_conservadas(proyecto_id)
            ],
        }

    # -- R en tiempo de ejecución -------------------------------------------

    def _sin_instalacion_automatica(self, que: str) -> None:
        """En servidor nadie instala desde la web: lo hace administración."""
        if self.modo_servidor:
            raise ValueError(
                f"En el servicio web la instalación automática de {que} está "
                "desactivada: solo quien administra el servidor puede "
                f"instalarlo fuera de la aplicación. El resto funciona sin {que}."
            )

    def estado_r(self) -> dict:
        """Salud de R en lenguaje llano, con el arreglo si falta algo.

        Returns:
            Dict del puerto ``MotorR`` (listo / no encontrado / faltan
            paquetes), para la tarjeta de Ajustes y ayuda.
        """
        estado = {
            **self.motor_r.estado(),
            "instalacion_automatica": False,
            "instalacion_guiada_posible": False,
        }
        if self.modo_servidor:
            estado = {
                **estado,
                "modo_servidor": True,
                "instalacion_automatica": False,
                "instalacion_guiada_posible": False,
                "arreglo": None,
            }
            if not estado.get("disponible"):
                estado["mensaje"] = (
                    "R no está instalado en el servidor. Es una dependencia "
                    "externa guiada, no viene incluido en ETLMaster, y en el "
                    "servicio web solo quien lo administra puede instalarlo "
                    "fuera de la aplicación. El dashboard funciona perfecto "
                    "sin R; solo las piezas del banco que contrastan o llevan "
                    "código R tocado lo necesitan, y quedan en espera en ámbar "
                    "con sus descriptivos."
                )
        return estado

    def instalar_paquetes_r(self, consentimiento: bool = False) -> dict:
        """Instala los paquetes de R que falten, con versiones fijadas.

        Instalar un paquete ejecuta su código: exige el mismo
        consentimiento expreso que instalar R.

        Returns:
            Estado de R tras instalar.

        Raises:
            ValueError: sin consentimiento, si R no está disponible o
                un paquete no se puede instalar, en lenguaje llano.
        """
        self._sin_instalacion_automatica("R")
        if not consentimiento:
            raise ValueError(
                "Instalar paquetes de R descarga y ejecuta código de CRAN "
                "en este equipo: confírmalo en el aviso para seguir."
            )
        return self.motor_r.instalar_paquetes()

    # -- Extra opcional Parquet (0.10.54) --------------------------------

    def estado_parquet(self) -> dict:
        """Salud del extra Parquet en llano, para Ajustes y ayuda.

        Returns:
            Dict de ``ExtraParquet.estado`` (listo / no instalado,
            con el arreglo o el camino correcto en Docker).
        """
        estado = self.extra_parquet.estado()
        if self.modo_servidor:
            estado = {
                **estado,
                "modo_servidor": True,
                "instalacion_automatica": False,
                "arreglo": None,
            }
        return estado

    def iniciar_instalacion_parquet(self, consentimiento: bool) -> dict:
        """Arranca la instalación del extra Parquet y da el progreso.

        Args:
            consentimiento: True solo si la persona lo ha pedido.

        Returns:
            Progreso (fase, mensaje, porcentaje y, al terminar,
            resultado o error en llano).

        Raises:
            ValueError: sin consentimiento o en Docker.
        """
        self._sin_instalacion_automatica("Parquet")
        return self.extra_parquet.iniciar_instalacion(consentimiento)

    def progreso_instalacion_parquet(self) -> dict:
        """Progreso vivo de la instalación de Parquet, al instante."""
        return self.extra_parquet.progreso_instalacion()
