"""Transporte HTTP de ETLMaster: API FastAPI fina sobre el servicio de aplicación.

La API no contiene reglas de negocio: valida la forma de la petición, llama al
servicio inyectado y traduce sus errores (ValueError con texto llano) a códigos
HTTP. Las respuestas del servicio pueden venir como dicts ya listos o como
objetos del dominio; aquí se serializan a JSON de forma uniforme.
"""

import asyncio
import contextlib
import contextvars
import html
import logging
import os
import re
import secrets
import threading
import unicodedata
from dataclasses import asdict, is_dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Annotated, Any
from urllib.parse import quote

from fastapi import FastAPI, File, Form, Query, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import (
    FileResponse,
    HTMLResponse,
    JSONResponse,
    RedirectResponse,
    Response,
)
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException as StarletteHTTPException

from etlmaster import __version__
from etlmaster.formatos import (
    ClaveJsonDuplicadaError,
    EleccionNecesariaError,
    bytes_para_cuota,
    cargar_json_sin_duplicadas,
)
from etlmaster.llaves import ErrorPurgaLlaves
from etlmaster.persistencia import MENSAJE_SIN_ESPACIO, ErrorEspacioDisco, es_error_espacio
from etlmaster.registro import (
    actor_cuenta,
    declaracion_retencion_registro,
    fijar_actor_registro,
    retirar_actor_registro,
)
from etlmaster.servidor import ErrorServidor, token_csrf
from etlmaster.validaciones import TextoNoSanoError, texto_sano

_RUTA_INTERFAZ = Path(__file__).with_name("interfaz.html")
_RUTA_INTER = Path(__file__).with_name("activos") / "inter-variable.woff2"
# Activos vendorizados del lienzo Dashboard (F1): ECharts y GridStack
# versionados con manifiesto de huellas, servidos desde la propia
# aplicación. Sin CDN: el panel funciona sin internet.
_ACTIVOS_VENDOR = {
    "echarts.min.js": "text/javascript",
    "gridstack-all.js": "text/javascript",
    "gridstack.min.css": "text/css",
    "dashboard.js": "text/javascript",
}


class ProyectoEntrada(BaseModel):
    """Cuerpo de creación o renombrado de proyecto."""

    nombre: str = Field(min_length=1)
    descripcion: str = Field(default="", max_length=2000)


class PlantillaEntrada(BaseModel):
    """Cuerpo de creación de proyecto desde una plantilla."""

    plantilla_id: str
    variante_id: str = ""
    ajuste_columnas: Any = None
    con_ejemplo: bool = False
    # Respuestas a las preguntas simples de una contextualizada;
    # vacío o ausente = saltarlas y crear igual.
    respuestas: dict[str, Any] | None = None


class DuplicarProyectoEntrada(BaseModel):
    """Cuerpo de duplicado de proyecto."""

    con_datos: bool = True


class ArchivarProyectoEntrada(BaseModel):
    """Cuerpo de archivado de proyecto."""

    archivado: bool


class FlujoEntrada(BaseModel):
    """Cuerpo de guardado del flujo del lienzo."""

    nodos: list[dict[str, Any]] = Field(max_length=2000)
    conexiones: list[dict[str, Any]] = Field(max_length=4000)


class InformeEntrada(BaseModel):
    """Cuerpo de creación o edición de un elemento del dashboard.

    Exactamente una fuente: ``salida_id`` en informe, estadística y R;
    en una tarjeta del banco no viaja salida y la edición solo cambia
    el título (la tarjeta se crea enviando la pieza desde el banco).
    """

    nombre: str = Field(min_length=1)
    salida_id: str | None = None
    agrupar: list[str] = Field(default_factory=list)
    medida: str = "contar"
    campo_medida: str | None = None
    tipo: str = "informe"
    campo_base: str | None = None


class PanelDashboardEntrada(BaseModel):
    """Cuerpo de crear/guardar un panel del Dashboard (F1)."""

    nombre: str | None = Field(default=None, max_length=120)
    plantilla: str | None = None
    definicion: dict[str, Any] | None = None
    motivo: str = Field(default="Guardado", max_length=200)


class ArranqueDashboardEntrada(BaseModel):
    """Cuerpo opcional de componer desde una salida elegida (D7)."""

    salida_id: str | None = None


class InteraccionDashboardEntrada(BaseModel):
    """Cuerpo de recalcular/detalle F3: definición tal como se ve."""

    definicion: dict[str, Any]
    afectadas: list[str] | None = None
    pieza_id: str | None = None
    # Buscador y orden de la tabla de detalle (F2-7): el productor
    # busca/ordena sobre todas las filas filtradas, no la muestra.
    buscar: str | None = None
    orden_columna: str | None = None
    orden_direccion: str | None = None
    # Contexto de la cifra pulsada (F3 G3): barra/tramo/territorio
    # (columna + valores) o punto de tendencia (periodo). Se valida
    # en el servicio contra el perfil; nunca se ignora en silencio.
    contexto: dict[str, Any] | None = None


class FotoExportacionEntrada(BaseModel):
    """Cuerpo de componer la foto de exportación (F5 G1).

    La definición viaja tal como se está viendo (periodo, filtros,
    cruce y comparación puestos sin guardar), como en recalcular/
    detalle F3. Confirmar datos viejos (D7) e incluir personales
    (D2) son sí/no explícitos; por defecto, no y no.
    """

    definicion: dict[str, Any] | None = None
    confirmar_datos_viejos: bool = False
    incluir_personales: bool = False
    # Marcado se rechaza en llano: exportar no guarda llaves (G4.1).
    guardar_llave: bool = False
    foto_comparada_id: str | None = None
    # Nivel del mapa mirado por pieza (corrección 5 F8 G4
    # p.18): nivel y códigos; el servicio los valida contra
    # los territorios reales y deriva los nombres.
    niveles_mapa: list[dict[str, Any]] = Field(
        default_factory=list, max_length=60)


class ImagenGraficoEntrada(BaseModel):
    """Imagen PNG de un gráfico ECharts, tal como se ve (D4 A)."""

    pieza_id: str = Field(min_length=1, max_length=200)
    png_base64: str = Field(max_length=3_400_000)


class ExportarDocumentoEntrada(FotoExportacionEntrada):
    """Cuerpo de exportar el panel a documento (F5 G2 PDF, G3 PNG, G4 HTML).

    Título del documento e imágenes de los gráficos del cliente;
    las confirmaciones D7/personales viajan como sí/no explícitos
    y el servidor las exige igual que la foto G1.
    """

    titulo: str = Field(default="", max_length=200)
    imagenes: list[ImagenGraficoEntrada] = Field(
        default_factory=list, max_length=24)


# Nombre de G2, conservado como alias del documento genérico.
ExportarPdfEntrada = ExportarDocumentoEntrada


class ExportarDatosEntrada(FotoExportacionEntrada):
    """Cuerpo de exportar los datos del detalle visible (F5 G5).

    Título y formato de datos cerrado (CSV o Excel); sin imágenes
    de gráficos, que no viajan en los datos. Las confirmaciones
    D7/personales viajan como sí/no explícitos y el servidor las
    exige igual que la foto G1.
    """

    titulo: str = Field(default="", max_length=200)
    formato_datos: str = Field(
        default="csv", pattern="^(csv|xlsx)$")


class NombrePrevistoExportacionEntrada(FotoExportacionEntrada):
    """Cuerpo del nombre previsto fiel de compartir (F5 G6).

    Título tecleado, formato cerrado e incluir personales sí/no:
    el servidor compone el mismo nombre que llevará el archivo
    real (corrección QA 0.11.155 P2/P3), sin registrar nada.
    """

    titulo: str = Field(default="", max_length=200)
    formato: str = Field(
        default="pdf", pattern="^(pdf|png|html|csv|xlsx)$")


class MarcasPersonalesEntrada(BaseModel):
    """Cuerpo de confirmar marcas de personales en lote (F7 G1).

    Cada marca dice columna, estado (personal/se_puede_ensenar) y
    origen; destapar lo que hoy se oculta exige
    ``confirmar_ensenar`` expreso y el servidor lo exige igual.
    """

    marcas: list[dict[str, Any]]
    confirmar_ensenar: bool = False


class MarcaPersonalEntrada(BaseModel):
    """Cuerpo de cambiar una sola marca de personal (F7 G1)."""

    columna: str = Field(min_length=1, max_length=200)
    estado: str = Field(min_length=1, max_length=50)
    origen: str = "puesta_a_mano"
    confirmar_ensenar: bool = False


class AsistenteProteccionEntrada(BaseModel):
    """Cuerpo de terminar/saltar el asistente (F7 G6, D9 A).

    Resultado cerrado y pasos saltados cerrados; saltar no
    confirma nada y queda declarado en la tarjeta de Ajustes.
    """

    resultado: str = Field(min_length=1, max_length=50)
    pasos_saltados: list[str] = []


class GuiaProyectoEntrada(BaseModel):
    """Cuerpo de minimizar/terminar la visita guiada (F8 G5 P4).

    Resultado cerrado; memoria por proyecto, sin valores
    personales y sin bloquear repetirla a petición.
    """

    resultado: str = Field(min_length=1, max_length=50)


class CadenciaFuenteEntrada(BaseModel):
    """Cuerpo de declarar la cadencia de una fuente (F4 G3, D1 A).

    Se resuelve por salida y nombre visible: el id técnico de la
    fuente no viaja en el payload del Dashboard (vara G2 P9).
    ``cadencia_dias`` nulo quita la cadencia declarada.
    """

    salida_id: str = Field(min_length=1)
    nombre_fuente: str = Field(min_length=1, max_length=500)
    cadencia_dias: int | None = None


class ContrasenaFuenteEntrada(BaseModel):
    """Contraseña de una BD, pedida en el momento al actualizar.

    Viaja solo en el cuerpo de la petición inicial, asociada por
    nombre visible y tabla (el id técnico no viaja); la tecleada
    no se guarda, no se devuelve y no queda en registros. Sin
    teclear, se usa la llave ya guardada de la fuente si la tiene
    (llavero en local, cifrada por cuenta en servidor).
    ``contrasena`` nula o ausente y sin llave guardada deja esa
    fuente sin tocar y declarada. ``guardar_llave`` marcado se
    rechaza en llano: al actualizar la tecleada no se guarda;
    solo al cargar con su casilla o en Ajustes, «Llaves de
    fuentes» (G4.1).
    """

    nombre: str = Field(min_length=1, max_length=500)
    tabla: str = Field(default="", max_length=500)
    contrasena: str | None = Field(default=None, max_length=2000)
    guardar_llave: bool = False


class LlaveFuenteEntrada(BaseModel):
    """Llave de una fuente para guardarla desatendida (G4.1).

    Viaja solo en el cuerpo de esta petición: el valor no se
    devuelve nunca, ni queda en registros; en local vive en el
    llavero del sistema y en servidor cifrado por cuenta.
    """

    llave: str = Field(min_length=1, max_length=2000)


class ActualizarAhoraEntrada(BaseModel):
    """Cuerpo de «Actualizar ahora» (F4 G4, D2 A).

    Nombra la salida que se mira; el servidor resuelve sus
    alimentadoras. ``solo_recalcular`` es la elección declarada de
    no traer nada cuando ninguna fuente se puede traer desde aquí.
    """

    salida_id: str = Field(min_length=1)
    contrasenas: list[ContrasenaFuenteEntrada] = Field(
        default_factory=list, max_length=50)
    solo_recalcular: bool = False
    # Marcado se rechaza en llano, nunca se ignora (G4.1).
    guardar_llave: bool = False


class ReglaAvisoEntrada(BaseModel):
    """Cuerpo de crear/editar una regla de aviso (F6 G1).

    La regla viaja como documento y la valida el servicio en el
    borde con errores en llano; aquí solo se exige su forma general.
    """

    regla: dict[str, Any]
    confirmar_duplicada: bool = False


class PropuestaAvisoEntrada(BaseModel):
    """Cuerpo de pedir propuesta de umbral/importancia (no guarda)."""

    datos: dict[str, Any]


class VistaPreviaAvisoEntrada(BaseModel):
    """Cuerpo de vista previa: regla sin guardar o una guardada."""

    regla: dict[str, Any] | None = None
    regla_id: str | None = None


class CopiarPanelEntrada(BaseModel):
    """Cuerpo de copiar un panel a otro proyecto."""

    proyecto_destino_id: str


class DestinoCarpetaEntrada(BaseModel):
    """Destino carpeta declarado por programación (G2.2, D1).

    Carpeta completa (en servidor, del servidor y contenida en la
    cuenta), salida del proyecto y formato de F5 (CSV, Excel o
    HTML congelado). Personales ocultos por defecto; incluirlos
    solo con sí expreso. El servicio lo valida en llano.
    """

    carpeta: str = Field(min_length=1, max_length=1000)
    salida_id: str = Field(min_length=1, max_length=200)
    formato: str = Field(default="csv", max_length=20)
    incluir_personales: bool = False


class ProgramacionEntrada(BaseModel):
    """Cuerpo de creación o edición de una programación (0.10.55).

    La hora viaja como «HH:MM» de pared en hora del sistema del
    equipo donde corre ETLMaster (0.10.62), tal cual la
    eligió la persona; el servicio la valida en llano.
    """

    nombre: str = Field(min_length=1, max_length=200)
    frecuencia: str
    hora: str
    # G2.1: varias horas el mismo día («HH:MM»); si viene, manda
    # sobre «hora» (que sigue viajando como la primera, compatibilidad
    # con clientes anteriores que solo mandan una).
    horas: list[str] | None = None
    dia_semana: int | None = None
    dia_mes: int | None = None
    # G2.2: destino carpeta; nulo expreso lo quita y ausente (un
    # cliente anterior) no toca el destino ya declarado al editar.
    destino: DestinoCarpetaEntrada | None = None


class ActivarProgramacionEntrada(BaseModel):
    """Cuerpo de activar o pausar una programación."""

    activa: bool


class RutaVigiladaEntrada(BaseModel):
    """Cuerpo de declarar la ruta vigilada de una fuente archivo (G1.1).

    La ruta completa donde el archivo se renueva (misma carpeta,
    mismo nombre): en local, de este equipo; en servidor, del
    servidor, nunca del disco de quien entra. Vacía o nula la
    quita, declarado. Declararla no trae ni ejecuta nada.
    """

    ruta: str | None = Field(default=None, max_length=1000)


class InstalarREntrada(BaseModel):
    """Cuerpo de instalación guiada de R: exige consentimiento expreso."""

    consentimiento: bool = False


class BaseDatosEntrada(BaseModel):
    """Cuerpo de conexión a una base de datos.

    La contraseña tecleada no se guarda salvo que se marque
    ``guardar_llave`` al cargar (G4.1): entonces vive en el llavero
    del sistema en local o cifrada por cuenta en servidor, nunca
    en la base ni en el proyecto. Al probar o al escribir,
    ``guardar_llave`` se rechaza en llano: probar no guarda y la
    contraseña de escritura no se guarda ni reutiliza la llave
    de leer.
    """

    tipo: str
    servidor: str | None = None
    puerto: int | None = None
    base_datos: str | None = None
    usuario: str | None = None
    contrasena: str | None = Field(default=None, max_length=2000)
    tabla: str | None = None
    guardar_llave: bool = False


class ExportarBdEntrada(BaseDatosEntrada):
    """Cuerpo de exportación de una salida a base de datos.

    Escritura separada de traer datos: su contraseña se pide otra
    vez, no se guarda y no reutiliza la llave guardada para leer;
    ``guardar_llave`` heredado se rechaza si viene marcado.
    """

    tabla_destino: str = ""
    modo: str = "insertar"
    clave: list[str] = Field(default_factory=list)
    # Confirmación expresa de escritura (F7 G4-3): sin ella no se
    # escribe; la previa y probar conexión no la necesitan.
    confirmado: bool = False


class ApiWebEntrada(BaseModel):
    """Cuerpo de carga desde una API web.

    ``clave`` tecleada solo viaja en esta petición y no se guarda
    salvo que se marque ``guardar_llave`` al cargar: entonces
    queda como llave de la fuente en el llavero del sistema en
    local o cifrada por cuenta en servidor, nunca en la base ni
    en el proyecto, para la pasada automática (G4.1). Nunca se
    devuelve. En la vista previa la casilla ya marcada no se
    ignora: no se guarda todavía y la nota declara que surtirá
    al cargar.
    """

    direccion: str
    pide_clave: bool = False
    clave: str | None = Field(default=None, max_length=2000)
    guardar_llave: bool = False


class UrlEntrada(BaseModel):
    """Cuerpo de carga desde la dirección web de un archivo.

    Sin credencial que guardar: ``guardar_llave`` marcado se
    rechaza en llano, nunca se ignora (G4.1).
    """

    direccion: str
    guardar_llave: bool = False


class SheetsEntrada(BaseModel):
    """Cuerpo de carga de una pestaña de Google Sheets.

    Entra con OAuth, sin llave de fuente: ``guardar_llave``
    marcado se rechaza en llano, nunca se ignora (G4.1).
    """

    hoja_id: str = ""
    direccion: str = ""
    pestana: str = ""
    guardar_llave: bool = False


class PreviaImpactoEntrada(BaseModel):
    """Cuerpo de la previa de impacto de un paso sin guardar.

    ``guardar_llave`` marcado, arriba o dentro de ``parametros``,
    se rechaza en llano: la previa no guarda ninguna llave (G4.1).
    """

    accion: str
    parametros: dict[str, Any] = {}
    entradas: list[str] = []
    tamano_muestra: int = 1000
    guardar_llave: bool = False


class EjecutarEntrada(BaseModel):
    """Cuerpo opcional de ejecutar: alcance parcial o completa.

    Sin cuerpo, con ``{}`` o con los dos campos a ``None`` es la
    transformación completa, como siempre. Con ``hasta_nodo_id`` es la
    parcial hasta ese paso y sus ancestros; con ``desde_nodo_id``, la
    parcial desde ese paso y sus descendientes. Los dos a la vez los
    rechaza el servicio en lenguaje llano.
    """

    hasta_nodo_id: str | None = None
    desde_nodo_id: str | None = None


class DeducirEjemplosEntrada(BaseModel):
    """Cuerpo para deducir una columna desde ejemplos."""

    entrada_nodo_id: str
    ejemplos: list[dict[str, Any]]
    nueva_columna: str


class FotoEntrada(BaseModel):
    """Cuerpo para guardar una foto congelada de una salida.

    ``guardar_llave`` marcado se rechaza en llano: guardar la
    foto no guarda ninguna llave de fuente (G4.1).
    """

    nombre: str = ""
    fecha_foto: str = ""
    confirmar_antiguo: bool = False
    guardar_llave: bool = False


class BancoEntrada(BaseModel):
    """Cuerpo de guardado del banco de construcción de resultados."""

    piezas: list[dict[str, Any]] = Field(max_length=500)
    cables: list[dict[str, Any]] = Field(max_length=1000)


class EjecutarBancoEntrada(BaseModel):
    """Cuerpo opcional de ejecutar el banco: todo o hasta una pieza."""

    hasta_pieza_id: str | None = None


class EnviarDashboardEntrada(BaseModel):
    """Cuerpo opcional de enviar una pieza al dashboard: su título."""

    nombre: str | None = Field(default=None, max_length=200)


class PreguntaBancoEntrada(BaseModel):
    """Cuerpo de crear piezas desde una pregunta guiada."""

    pregunta_id: str
    salida_id: str = ""


class ComponenteBancoEntrada(BaseModel):
    """Cuerpo de guardar un componente propio del banco."""

    nombre: str = Field(min_length=1, max_length=200)
    hasta_pieza_id: str | None = None


class CopiaEntrada(BaseModel):
    """Cuerpo de exportación de copia congelada de informe.

    ``guardar_llave`` marcado se rechaza en llano: exportar la
    copia no guarda ninguna llave (G4.1).
    """

    formato: str
    confirmar_antiguo: bool = False
    guardar_llave: bool = False


class CuentaEntrada(BaseModel):
    """Cuerpo de registro o inicio de sesión (modo servidor)."""

    correo: str = Field(max_length=320)
    contrasena: str = Field(max_length=256)


class AdminCuentaEntrada(BaseModel):
    """Alta de cuenta desde el panel de administración."""

    correo: str = Field(max_length=320)
    contrasena: str = Field(max_length=256)
    rol: str = Field(default="usuario", max_length=20)


class AdminAccionEntrada(BaseModel):
    """Acción del panel sobre una cuenta (rol, activa, cuota, borrar)."""

    correo: str = Field(max_length=320)
    rol: str = Field(default="", max_length=20)
    activa: bool | None = None
    cuota_mb: int | None = Field(default=None, ge=0, le=1_000_000)


class AdminRestablecerEntrada(BaseModel):
    """Restablecer la contraseña de una cuenta (solo admin, D3)."""

    correo: str = Field(max_length=320)
    contrasena: str = Field(max_length=256)


class CambioContrasenaEntrada(BaseModel):
    """Cuerpo de cambio de contraseña de la propia cuenta."""

    actual: str = Field(max_length=256)
    nueva: str = Field(max_length=256)


# Servicio de la cuenta de la petición en curso (modo servidor). La
# guardia lo fija antes de llamar al endpoint y lo retira al terminar;
# los endpoints no cambian: hablan con el proxy como con el servicio
# local de siempre.
_servicio_contexto: contextvars.ContextVar[Any] = contextvars.ContextVar(
    "etlmaster_servicio_cuenta", default=None
)
_cuenta_contexto: contextvars.ContextVar[Any] = contextvars.ContextVar(
    "etlmaster_cuenta_actual", default=None
)


class _ServicioPorPeticion:
    """Proxy al servicio de la cuenta autenticada de cada petición."""

    def __getattr__(self, nombre: str) -> Any:
        servicio = _servicio_contexto.get()
        if servicio is None:
            raise ValueError("Inicia sesión para usar ETLMaster.")
        return getattr(servicio, nombre)


def _a_jsonable(valor: Any) -> Any:
    """Convierte dicts, objetos del dominio y fechas a datos JSON.

    Args:
        valor: dato devuelto por el servicio (dict, dataclass, objeto con
            atributos, lista/tupla, fecha o escalar).

    Returns:
        Equivalente compuesto solo por dicts, listas y escalares JSON.
    """
    if valor is None or isinstance(valor, (str, int, float, bool)):
        return valor
    if isinstance(valor, datetime):
        return valor.isoformat()
    if isinstance(valor, date):
        return valor.isoformat()
    if isinstance(valor, dict):
        return {str(clave): _a_jsonable(dato) for clave, dato in valor.items()}
    if isinstance(valor, (list, tuple)):
        return [_a_jsonable(dato) for dato in valor]
    if is_dataclass(valor) and not isinstance(valor, type):
        return _a_jsonable(asdict(valor))
    if hasattr(valor, "__dict__"):
        return {
            clave: _a_jsonable(dato)
            for clave, dato in vars(valor).items()
            if not clave.startswith("_")
        }
    return str(valor)


def _vista_previa_a_dict(resultado: Any) -> dict[str, Any]:
    """Normaliza el resultado de vista previa a la forma JSON del contrato.

    Args:
        resultado: dict del servicio u objeto con tabla/filas_error/avisos.

    Returns:
        Dict con columnas, filas, total, mostrando, filas_error,
        total_filas_error, avisos y descartadas.
    """
    if isinstance(resultado, dict):
        return _a_jsonable(resultado)
    tabla = getattr(resultado, "tabla", None)
    columnas = getattr(tabla, "columnas", ()) if tabla is not None else ()
    filas = getattr(tabla, "filas", ()) if tabla is not None else ()
    filas_error = getattr(resultado, "filas_error", ())
    return {
        "columnas": _a_jsonable(list(columnas)),
        "filas": _a_jsonable(list(filas)),
        "total": getattr(resultado, "total", len(filas)),
        "mostrando": len(filas),
        "filas_error": _a_jsonable(list(filas_error)),
        "total_filas_error": getattr(resultado, "total_filas_error", len(filas_error)),
        "avisos": _a_jsonable(list(getattr(resultado, "avisos", ()))),
        "descartadas": getattr(resultado, "descartadas", 0),
    }


def _error_llano(error: ValueError, por_defecto: str) -> JSONResponse:
    """Traduce un error de negocio en llano a 404 o 422, según el texto.

    Args:
        error: error del servicio, con texto en lenguaje llano.
        por_defecto: texto si el error viniera vacío.

    Returns:
        Respuesta JSON {"detail": texto}: 404 si el texto dice que algo
        no existe, 422 en el resto.
    """
    texto = str(error) or por_defecto
    no_esta = "no existe" in texto.lower() or "está en la papelera" in texto.lower()
    codigo = 404 if no_esta else 422
    return JSONResponse(status_code=codigo, content={"detail": texto})


def _flujo_a_dict(resultado: Any) -> dict[str, Any]:
    """Normaliza el flujo (dict o tupla nodos/conexiones) a la forma JSON.

    Args:
        resultado: dict con nodos/conexiones o tupla (nodos, conexiones).

    Returns:
        Dict {"nodos": [...], "conexiones": [...]}.
    """
    if isinstance(resultado, dict):
        return {
            "nodos": _a_jsonable(resultado.get("nodos", [])),
            "conexiones": _a_jsonable(resultado.get("conexiones", [])),
            "ejecucion": _a_jsonable(resultado.get("ejecucion")),
            "avisos_migracion": _a_jsonable(resultado.get("avisos_migracion", [])),
            "sugerencia_repetir": _a_jsonable(resultado.get("sugerencia_repetir")),
        }
    nodos, conexiones = resultado
    return {"nodos": _a_jsonable(list(nodos)), "conexiones": _a_jsonable(list(conexiones))}


def _respuesta_archivo(datos: bytes, nombre: str, mime: str) -> Response:
    """Construye la respuesta de descarga con nombre seguro y UTF-8.

    Args:
        datos: contenido del archivo.
        nombre: nombre de archivo deseado (puede llevar acentos).
        mime: tipo MIME del archivo.

    Returns:
        Response con Content-Disposition (filename ASCII + filename* UTF-8).

    Corrección P-B (QA entera 0.11.158): si el nombre ya es
    ASCII seguro (el compartido F5), ``filename`` lo lleva tal
    cual, espacios incluidos, para que previsto y real
    coincidan también en la cabecera; con acentos u otros
    símbolos se conserva el repliegue ASCII anterior y el
    nombre entero viaja en ``filename*``.
    """
    if nombre.isascii() and nombre.strip("._- ") \
            and not any(c in nombre for c in '"\\') \
            and all(ord(c) >= 0x20 for c in nombre):
        ascii_seguro = nombre
    else:
        ascii_seguro = unicodedata.normalize("NFKD", nombre).encode("ascii", "ignore").decode("ascii")
        ascii_seguro = "".join(c if c.isalnum() or c in "._-" else "_" for c in ascii_seguro)
        if not ascii_seguro.strip("._-"):
            ascii_seguro = "descarga"
    cabecera = f"attachment; filename=\"{ascii_seguro}\"; filename*=UTF-8''{quote(nombre, safe='')}"
    return Response(content=datos, media_type=mime, headers={"Content-Disposition": cabecera})


async def _exportar_con_puerta_cancelacion(
    peticion: Request, generar: Any,
) -> tuple[bytes, str, str]:
    """Genera el archivo vigilando la desconexión (F5 G6, P13).

    El servicio corre en threadpool con un evento de
    cancelación; un vigilante escucha el canal de recepción y
    lo marca si llega ``http.disconnect`` (quien exportaba
    cancela durante la generación). No vale
    ``is_disconnected``: tras el middleware HTTP de la guardia
    nunca se entera del corte (sonda real 0.11.156), mientras
    que el mensaje de desconexión sí llega por ``receive`` con
    el cuerpo ya leído. La puerta del servicio, justo antes de
    registrar la línea D8, impide entonces el registro y la
    entrega: cancelar generando no apunta una vista
    compartida que nadie recibió.
    """
    from etlmaster.aplicacion import ExportacionCanceladaError

    cancelado = threading.Event()

    async def vigilar() -> None:
        try:
            while True:
                mensaje = await peticion.receive()
                if mensaje.get("type") == "http.disconnect":
                    cancelado.set()
                    return
        except Exception:
            # Canal cerrado sin mensaje: no inventar una
            # cancelación que no consta.
            return

    vigilante = asyncio.ensure_future(vigilar())
    try:
        return await run_in_threadpool(
            generar, cancelado.is_set)
    except ExportacionCanceladaError:
        raise
    finally:
        cancelado.set()
        vigilante.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await vigilante


def _error_cancelada(error: ValueError) -> JSONResponse:
    """499 en llano: quien canceló no lo lee; si lo lee, es verdad."""
    return JSONResponse(
        status_code=499, content={"detail": str(error)})


def _pagina_google(texto: str, bien: bool) -> str:
    """Página llana de vuelta tras conectar (o no) la cuenta de Google.

    Args:
        texto: mensaje para la persona usuaria.
        bien: si la conexión salió bien.

    Returns:
        HTML mínimo con enlace de vuelta a la aplicación.
    """
    color = "#15803d" if bien else "#b91c1c"
    return (
        '<!DOCTYPE html><html lang="es"><head><meta charset="utf-8">'
        "<title>ETLMaster · Google</title></head>"
        '<body style="font-family:system-ui,sans-serif;margin:3rem auto;'
        'max-width:34rem;padding:0 1rem;color:#0f2233">'
        f'<h1 style="color:{color};font-size:1.3rem">Google Sheets</h1>'
        f"<p>{html.escape(texto)}</p>"
        '<p><a href="/">Volver a ETLMaster</a></p></body></html>'
    )


def _servicio_por_defecto() -> Any:
    """Crea el servicio real desde la configuración del entorno.

    Returns:
        Instancia de Servicio con repositorio según ETLMASTER_DATABASE_URL.
    """
    from etlmaster.aplicacion import Servicio
    from etlmaster.config import obtener_config
    from etlmaster.persistencia import crear_repositorio

    config = obtener_config()
    from pathlib import Path

    datos_dir = (
        Path(config.datos_dir).expanduser() if config.datos_dir
        else Path.home() / ".etlmaster")
    return Servicio(
        crear_repositorio(config.database_url), datos_dir=datos_dir)


def _tope_subida_mb() -> int:
    """Tope de subida configurado (``ETLMASTER_MAX_SUBIDA_MB``)."""
    from etlmaster.config import obtener_config

    return max(1, obtener_config().max_subida_mb)


async def _leer_subida(archivo: UploadFile) -> bytes:
    """Lee un archivo subido con tope de tamaño, en trozos.

    Args:
        archivo: archivo recibido en el formulario.

    Returns:
        Contenido completo si cabe en el tope.

    Raises:
        ValueError: en lenguaje llano si supera el tope
            (``ETLMASTER_MAX_SUBIDA_MB``, 100 MB por defecto).
    """
    tope_mb = _tope_subida_mb()
    tope = tope_mb * 1024 * 1024
    trozos: list[bytes] = []
    total = 0
    while True:
        trozo = await archivo.read(1024 * 1024)
        if not trozo:
            break
        total += len(trozo)
        if total > tope:
            raise ValueError(
                f"El archivo supera el máximo de {tope_mb} MB que acepta "
                "la aplicación. Divídelo en partes o sube el límite con "
                "ETLMASTER_MAX_SUBIDA_MB en el .env."
            )
        trozos.append(trozo)
    return b"".join(trozos)


def _opciones_lectura(opciones: str | None) -> dict | None:
    """Interpreta el campo de formulario ``opciones`` (JSON) de una subida.

    Lleva la elección ya hecha cuando el archivo trae varias tablas
    posibles: ``archivo_zip``, ``tabla_sqlite``, ``clave_json``,
    ``separador_csv`` o ``columnas_ancho_fijo``. Sin campo, None.
    """
    if opciones is None or not opciones.strip():
        return None
    try:
        # Sin claves repetidas: dos «clave_json» se quedaban con la
        # última elección en silencio y se cargaba otra lista.
        datos = cargar_json_sin_duplicadas(opciones)
    except ClaveJsonDuplicadaError as fallo:
        raise ValueError(
            f"Las opciones de lectura traen «{fallo.clave}» repetida y "
            "una elección taparía a la otra. Vuelve a intentarlo. "
            "No se ha subido nada."
        ) from None
    except TextoNoSanoError as fallo:
        raise ValueError(
            f"Las opciones de lectura traen en «{fallo.ruta}» un "
            "texto con caracteres que no se pueden guardar (un "
            "carácter suelto o de control), así que esa elección no "
            "vale. Elige de nuevo y vuelve a subir el archivo. "
            "No se ha subido nada."
        ) from None
    except (ValueError, RecursionError):
        raise ValueError(
            "Las opciones de lectura no tienen la forma esperada. "
            "Vuelve a intentarlo. No se ha subido nada."
        ) from None
    if not isinstance(datos, dict):
        raise ValueError(
            "Las opciones de lectura no tienen la forma esperada. "
            "Vuelve a intentarlo. No se ha subido nada."
        )
    return datos


_CASILLA_MARCADA = ("true", "1", "yes", "on", "t", "y")
_CASILLA_SIN_MARCAR = ("false", "0", "no", "off", "f", "n")


def _guardar_llave_marcada_transporte(valor: Any) -> bool:
    """Interpreta la casilla fuera del cuerpo JSON, igual que en él.

    Misma vara que el servicio (G4.1): marcada con verdadero, 1
    o «true»/«yes»/«on»/«t»/«y»; sin marcar con falso, 0, nulo
    o «false»/«no»/«off»/«f»/«n»; otro tipo o texto («si») es
    error de forma en llano, nunca silencio ni adivinanza.
    """
    if valor is None or isinstance(valor, bool):
        return bool(valor)
    if isinstance(valor, (int, float)) and valor in (0, 1):
        return bool(valor)
    if isinstance(valor, str):
        texto = valor.strip().lower()
        if texto in _CASILLA_MARCADA:
            return True
        if texto in _CASILLA_SIN_MARCAR:
            return False
    raise ValueError(
        "La casilla de guardar la llave no tiene la forma "
        "esperada: tiene que venir marcada o sin marcar. "
        "No se ha guardado nada; déjala marcada solo al cargar "
        "una fuente BD o API, o guarda la llave en Ajustes, "
        "«Llaves de fuentes».")


def _casilla_suelta_marcada(valores: list[str]) -> bool:
    """Casilla como campo suelto de formulario, repetida o no.

    Se declara como lista de textos y se interpreta aquí: con
    un solo sí/no, FastAPI se quedaba con el último valor y un
    «true» seguido de «false» se ignoraba en silencio, y un
    campo vacío contaba como sin marcar sin decirlo. Ahora
    cualquier marcada manda y un texto raro o vacío es error
    de forma en llano (G4.1).
    """
    return any(
        _guardar_llave_marcada_transporte(valor)
        for valor in valores)


def _rechazar_guardar_llave_transporte(
        accion: str, marcada: Any,
        cierre: str = "No se ha guardado nada.") -> None:
    """Casilla marcada donde no se guarda: rechazo llano (G4.1).

    Para los caminos que el servicio no recibe (multipart de
    copias/importar, exportar y previa en el transporte): la
    casilla nunca se ignora en silencio y se dice dónde sí.
    """
    if _guardar_llave_marcada_transporte(marcada):
        raise ValueError(
            f"{accion} no guarda ninguna llave. La llave de una "
            "fuente BD o API solo se guarda marcando su casilla "
            "al cargarla o en Ajustes, «Llaves de fuentes». "
            + cierre)


def _guardar_llave_marcada_json(valor: Any) -> bool:
    """Interpreta la casilla en el cuerpo JSON, como su campo declarado.

    Misma vara que el ``bool`` de los modelos de entrada (G4.1):
    marcada con verdadero, 1 o «true»/«yes»/«on»/«t»/«y»/«1»;
    sin marcar con falso, 0 o «false»/«no»/«off»/«f»/«n»/«0»
    (sin distinción de mayúsculas); nulo, texto con espacios
    (« true »), «si», 2, una lista o un diccionario es error
    de forma en llano, nunca silencio ni adivinanza.
    """
    if isinstance(valor, bool):
        return valor
    if isinstance(valor, (int, float)) and valor in (0, 1):
        return bool(valor)
    if isinstance(valor, str):
        texto = valor.lower()
        if texto in _CASILLA_MARCADA:
            return True
        if texto in _CASILLA_SIN_MARCAR:
            return False
    raise ValueError(
        "La casilla de guardar la llave no tiene la forma "
        "esperada: tiene que venir marcada o sin marcar. "
        "No se ha guardado nada; déjala marcada solo al cargar "
        "una fuente BD o API, o guarda la llave en Ajustes, "
        "«Llaves de fuentes».")


# Caminos POST cuyo modelo de entrada declara ``guardar_llave``
# arriba: lo honran guardando al cargar (BD/API), lo declaran
# en la nota (vista previa API) o lo rechazan en llano (probar,
# URL, Sheets, previa, foto, exportar, actualizar, escritura).
# La guardia central les deja pasar la casilla declarada a su
# lógica; cualquier otra aparición en el cuerpo (extra de un
# camino sin campo o anidada en diccionarios libres como
# ``definicion``/``parametros``/``regla``/``datos``) se
# rechaza en la guardia, sin aplicar nada (G4.1 P3-resto4).
_RUTAS_CASILLA_DECLARADA = tuple(re.compile(patron) for patron in (
    r"^/api/proyectos/[^/]+/fuentes/"
    r"(base-datos(/probar)?|api(/vista-previa)?|url|sheets)$",
    r"^/api/proyectos/[^/]+/nodos/previa-impacto$",
    r"^/api/proyectos/[^/]+/salidas/[^/]+/"
    r"(foto|exportar-bd(/probar|/previa)?)$",
    r"^/api/proyectos/[^/]+/dashboard/actualizar-ahora$",
    r"^/api/proyectos/[^/]+/dashboard/paneles/[^/]+/"
    r"(foto-exportacion|preparar-exportacion|"
    r"nombre-previsto-exportacion|exportar-(pdf|png|html|datos))$",
    r"^/api/proyectos/[^/]+/informes/[^/]+/"
    r"(exportar-copia|exportar-copia-bd(/probar)?)$",
))
_RUTA_PREVIA_IMPACTO = re.compile(
    r"^/api/proyectos/[^/]+/nodos/previa-impacto$")
_RUTA_ACTUALIZAR_AHORA = re.compile(
    r"^/api/proyectos/[^/]+/dashboard/actualizar-ahora$")
_RUTA_DEDUCIR_EJEMPLOS = re.compile(
    r"^/api/proyectos/[^/]+/deducir-ejemplos$")


def _casilla_declarada_en(
        metodo: str, ruta: str, camino: tuple) -> bool:
    """True si esa aparición es el campo que el camino ya juzga.

    Arriba en los caminos con campo declarado, dentro de
    ``parametros`` en la previa de impacto y en cada entrada
    de ``contrasenas`` al actualizar: ahí la lógica existente
    honra, declara o rechaza, y la guardia solo exige la
    forma JSON de la casilla. Solo en POST, el método de esos
    caminos: en otro método no hay campo que honre nada.
    """
    if metodo != "POST":
        return False
    if camino == ("guardar_llave",):
        return any(patron.match(ruta)
                   for patron in _RUTAS_CASILLA_DECLARADA)
    if camino == ("parametros", "guardar_llave"):
        return bool(_RUTA_PREVIA_IMPACTO.match(ruta))
    return (
        len(camino) == 3
        and camino[0] == "contrasenas"
        and isinstance(camino[1], int)
        and camino[2] == "guardar_llave"
        and bool(_RUTA_ACTUALIZAR_AHORA.match(ruta)))


def _revisar_guardar_llave_cuerpo_json(
        metodo: str, ruta: str,
        datos: Any) -> tuple[int, str] | None:
    """Ningún ``guardar_llave`` del cuerpo JSON se ignora (G4.1).

    Escaneo a cualquier nivel del cuerpo ya leído: marcada
    fuera de su campo declarado se rechaza en llano diciendo
    dónde sí se guarda, sin aplicar nada; rara es error de
    forma; sin marcar pasa como siempre; la declarada pasa a
    la lógica de su camino. Única excepción, estrecha y solo
    para datos de filas: la clave directa de cada fila de
    ``ejemplos`` al deducir una columna es el nombre de una
    columna de los datos de ejemplo (su valor es la celda,
    sea «si», 2 o nulo), no la casilla; no cubre
    ``definicion``, ``opciones``, ``parametros`` ni ningún
    extra de acción, ni niveles más hondos de la fila. La
    columna llamada así dentro de un archivo que se carga
    tampoco es casilla: viaja en el archivo, no en el cuerpo.
    """
    pila: list[tuple[Any, tuple]] = [(datos, ())]
    while pila:
        valor, camino = pila.pop()
        if isinstance(valor, dict):
            for clave, item in reversed(list(valor.items())):
                camino_item = camino + (clave,)
                if clave == "guardar_llave" and not (
                        len(camino_item) == 3
                        and camino_item[0] == "ejemplos"
                        and isinstance(camino_item[1], int)
                        and metodo == "POST"
                        and _RUTA_DEDUCIR_EJEMPLOS.match(ruta)):
                    try:
                        marcada = _guardar_llave_marcada_json(item)
                    except ValueError as error:
                        return 422, str(error)
                    if marcada and not _casilla_declarada_en(
                            metodo, ruta, camino_item):
                        return 400, (
                            "Esta acción no guarda ninguna "
                            "llave y la casilla de guardar la "
                            "llave marcada aquí se ignoraría. "
                            "La llave de una fuente BD o API "
                            "solo se guarda marcando su casilla "
                            "al cargarla o en Ajustes, «Llaves "
                            "de fuentes». No se ha guardado "
                            "nada ni se ha aplicado la acción: "
                            "quita la casilla de esta petición "
                            "y reinténtalo.")
                pila.append((item, camino_item))
        elif isinstance(valor, list):
            for indice, item in reversed(list(enumerate(valor))):
                pila.append((item, camino + (indice,)))
    return None


def _hosts_permitidos() -> set[str]:
    """Hosts desde los que se acepta hablar con la aplicación local.

    Returns:
        Nombres permitidos: la propia máquina y los que añada
        ``ETLMASTER_HOSTS_PERMITIDOS`` (separados por comas) para quien
        la sirva con otro nombre en su red.
    """

    # «testserver» es el host del cliente de pruebas, no un host de
    # producción: se admite solo si quien llama es ese cliente.
    permitidos = {"127.0.0.1", "localhost", "::1"}
    from etlmaster.config import obtener_config

    extra = obtener_config().hosts_permitidos
    permitidos.update(nombre.strip().lower() for nombre in extra.split(",") if nombre.strip())
    return permitidos


def _red_local_activada() -> bool:
    """True si el acceso desde la red local está activado a propósito.

    Apagado por defecto: solo con ``ETLMASTER_RED_LOCAL=1`` (o la
    configuración equivalente) la guardia acepta peticiones desde la
    red de casa, y siempre con el código de sesión.
    """
    declarado = os.environ.get("ETLMASTER_RED_LOCAL", "").strip().lower()
    if declarado in ("1", "true", "si", "sí"):
        return True
    if declarado in ("0", "false", "no"):
        return False
    try:
        from etlmaster.config import obtener_config

        return bool(obtener_config().red_local)
    except Exception:
        return False


def _codigo_red_local() -> str:
    """Código de sesión de la red local (vacío = nadie entra por ahí)."""
    codigo = os.environ.get("ETLMASTER_CODIGO_RED_LOCAL", "").strip()
    if codigo:
        return codigo
    try:
        from etlmaster.config import obtener_config

        return (obtener_config().codigo_red_local or "").strip()
    except Exception:
        return ""


def _es_ip_privada(direccion: str) -> bool:
    """True si es una IP de red local (RFC 1918) o loopback."""
    import ipaddress

    try:
        ip = ipaddress.ip_address(direccion)
    except ValueError:
        return False
    return ip.is_private or ip.is_loopback


def _es_loopback(direccion: str) -> bool:
    import ipaddress

    if direccion in ("localhost", "testclient"):
        return True
    try:
        return ipaddress.ip_address(direccion).is_loopback
    except ValueError:
        return False


def _proxy_de_confianza(cliente: str) -> bool:
    """True si el cliente inmediato es un proxy en el que confiar.

    Loopback siempre (el proxy de la misma máquina) y, además, las
    IP/redes de ``ETLMASTER_PROXIES_CONFIABLES`` para quien sirve
    tras un proxy en otra máquina o contenedor. Sin declararlas,
    un cliente cualquiera no puede fingir ser el proxy.
    """
    if _es_loopback(cliente):
        return True
    import ipaddress

    try:
        direccion = ipaddress.ip_address(cliente)
    except ValueError:
        return False
    try:
        from etlmaster.config import obtener_config

        declarados = obtener_config().proxies_confiables
    except Exception:
        return False
    for trozo in declarados.split(","):
        trozo = trozo.strip()
        if not trozo:
            continue
        try:
            if "/" in trozo:
                if direccion in ipaddress.ip_network(trozo, strict=False):
                    return True
            elif direccion == ipaddress.ip_address(trozo):
                return True
        except ValueError:
            continue
    return False


def _ip_cliente(peticion: Request) -> str:
    """IP real del cliente para los límites de intentos.

    Tras un proxy de confianza se recorre ``X-Forwarded-For`` desde
    el último salto hacia atrás saltando los proxies de confianza:
    manda el primer salto que no es de confianza. El primero de la
    cadena lo pudo inventar quien hizo la petición (fingir otra IP
    para saltarse el límite); el último salto real lo escribió el
    proxy de confianza. Sin proxy de confianza, la IP inmediata.
    """
    cliente = peticion.client.host if peticion.client else ""
    if cliente and _proxy_de_confianza(cliente):
        import ipaddress

        cadena = [
            trozo.strip()
            for trozo in (peticion.headers.get("x-forwarded-for") or "").split(",")
            if trozo.strip()
        ]
        for salto in reversed(cadena):
            try:
                direccion = str(ipaddress.ip_address(salto))
            except ValueError:
                continue  # salto basura: no tapa al anterior real
            if not _proxy_de_confianza(direccion):
                return direccion
        # Toda la cadena es de confianza: el origen es el primero.
        for salto in cadena:
            try:
                return str(ipaddress.ip_address(salto))
            except ValueError:
                continue
        return cliente
    return cliente


def _es_https(peticion: Request) -> bool:
    """True si llegó por HTTPS directo o tras proxy de confianza.

    X-Forwarded-Proto solo se cree si el cliente inmediato es el
    proxy de la misma máquina o uno declarado en
    ``ETLMASTER_PROXIES_CONFIABLES``: un cliente remoto fingiendo
    el proxy no puede forzar HSTS ni cookie Secure.
    """
    if peticion.url.scheme == "https":
        return True
    cliente = peticion.client.host if peticion.client else ""
    if not _proxy_de_confianza(cliente):
        return False
    reenviado = (peticion.headers.get("x-forwarded-proto") or "").split(",")[0].strip().lower()
    return reenviado == "https"


def _tipo_contenido(peticion: Request) -> str:
    """Content-Type normalizado: minúsculas y sin parámetros."""
    return (peticion.headers.get("content-type") or "").split(";")[0].strip().lower()


def _es_json(peticion: Request) -> bool:
    tipo = _tipo_contenido(peticion)
    return tipo == "application/json" or tipo.endswith("+json")


def _host_y_puerto(cabecera: str, esquema: str = "http") -> tuple[str, int]:
    """Host y puerto efectivo de una cabecera Host u Origin.

    Sin puerto escrito, el puerto efectivo es el del esquema
    (80/443): antes, un Host sin puerto aceptaba cualquier puerto
    de Origin y otra página local en otro puerto podía operar la
    aplicación (CSRF local). IPv6 va entre corchetes
    (``[::1]:8103``) y se devuelve sin ellos.
    """
    texto = (cabecera or "").strip().lower()
    defecto = 443 if esquema == "https" else 80
    # Puerto basura («localhost:basura», «:99999», «[::1]sobra») es
    # cabecera inválida (puerto -1), no el puerto por defecto: antes
    # se aceptaba como si no llevara puerto y el Origin casaba.
    if texto.startswith("["):
        cierre = texto.find("]")
        if cierre == -1:
            return texto.strip("[]"), -1
        host = texto[1:cierre]
        resto = texto[cierre + 1 :]
        if not resto:
            return host, defecto
        if resto.startswith(":") and resto[1:].isdigit() and 1 <= int(resto[1:]) <= 65535:
            return host, int(resto[1:])
        return host, -1
    if texto.count(":") == 1:
        host, puerto = texto.rsplit(":", 1)
        if puerto.isdigit() and 1 <= int(puerto) <= 65535:
            return host, int(puerto)
        return host, -1
    if ":" in texto:
        return texto, -1
    return texto, defecto


def _instalar_guardia_local(app: FastAPI, gestor: Any = None) -> None:
    """Protege la aplicación local de webs ajenas y añade cabeceras.

    La app no tiene cuentas porque es local de un solo usuario, pero sin
    esta guardia una web cualquiera visitada en el navegador podría
    crear proyectos, subir archivos o pedir la instalación de R con
    peticiones simples (CSRF), y con DNS rebinding hasta leer
    respuestas. Se exige Host de la propia máquina y, en peticiones que
    cambian algo, Origin propio o ausente. De paso: cabeceras contra
    clickjacking y sniffing.

    Args:
        app: aplicación FastAPI recién creada.
        gestor: gestor de cuentas si el modo servidor está activado;
            con él, además de la guardia local se exige sesión en la
            API y token CSRF en cada mutación, y el servicio de la
            cuenta queda fijado para la petición.
    """

    csp = (
        "default-src 'self'; script-src 'self' 'unsafe-inline'; "
        "style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
        "font-src 'self'; connect-src 'self'; object-src 'none'; "
        "base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
    )

    def _con_cabeceras(respuesta: Any, ruta: str, peticion: Any = None) -> Any:
        respuesta.headers.setdefault("X-Content-Type-Options", "nosniff")
        respuesta.headers.setdefault("X-Frame-Options", "DENY")
        respuesta.headers.setdefault("Content-Security-Policy", csp)
        respuesta.headers.setdefault("Referrer-Policy", "no-referrer")
        respuesta.headers.setdefault("Cross-Origin-Resource-Policy", "same-origin")
        respuesta.headers.setdefault(
            "Permissions-Policy", "camera=(), microphone=(), geolocation=()"
        )
        if ruta.startswith(("/api/", "/auth/")):
            respuesta.headers.setdefault("Cache-Control", "no-store")
        if peticion is not None and _es_https(peticion):
            respuesta.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
            )
        return respuesta

    @app.middleware("http")
    async def _guardia(peticion: Request, siguiente: Any) -> Any:
        from urllib.parse import urlparse

        cabecera_host = (peticion.headers.get("host") or "").lower()
        # Tras un proxy HTTPS el esquema que ve la persona es https
        # aunque dentro sea http: el puerto efectivo sale de ese.
        esquema = "https" if _es_https(peticion) else peticion.url.scheme
        host, puerto_host = _host_y_puerto(cabecera_host, esquema)
        cliente = peticion.client.host if peticion.client else ""
        es_local = puerto_host != -1 and (
            host in _hosts_permitidos() or (host == "testserver" and cliente == "testclient")
        )
        cuenta = None
        # Red local (probar en el móvil): solo si se activó a
        # propósito, solo desde IP privada de casa y solo con el
        # código de sesión (cookie tras abrir la URL con ?codigo=).
        # Nunca internet: una IP pública se rechaza siempre.
        if not es_local:
            codigo = _codigo_red_local()
            en_red_local = (
                gestor is None
                and _red_local_activada()
                and bool(codigo)
                and _es_ip_privada(host)
                and _es_ip_privada(cliente)
            )
            if not en_red_local:
                return _con_cabeceras(
                    JSONResponse(
                        status_code=403,
                        content={
                            "detail": (
                                "Este servidor no responde con ese nombre. "
                                "Quien lo administra debe añadir el dominio a "
                                "ETLMASTER_HOSTS_PERMITIDOS."
                                if gestor is not None
                                else "Esta aplicación solo responde en tu propio "
                                "equipo. Ábrela desde http://127.0.0.1:8103/. Para "
                                "probarla en el móvil, activa el acceso desde la "
                                "red local en Ajustes y ayuda."
                            )
                        },
                    ),
                    peticion.url.path,
                )
            import secrets as _secrets

            dado = peticion.query_params.get("codigo") or peticion.cookies.get(
                "etlmaster_red_local", ""
            )
            if not _secrets.compare_digest(dado, codigo):
                return _con_cabeceras(
                    JSONResponse(
                        status_code=403,
                        content={
                            "detail": "Falta el código de sesión de la red "
                            "local o no es correcto. Abre en el móvil la "
                            "dirección completa que enseña ETLMaster en "
                            "Ajustes y ayuda, con su código."
                        },
                    ),
                    peticion.url.path,
                )
            if peticion.query_params.get("codigo"):
                # Código correcto en la URL: cookie de sesión y URL
                # limpia, para que el código no quede en el historial.
                respuesta = RedirectResponse(url="/", status_code=303)
                respuesta.set_cookie(
                    "etlmaster_red_local",
                    codigo,
                    httponly=True,
                    samesite="strict",
                    path="/",
                )
                return _con_cabeceras(respuesta, peticion.url.path)
            # Lo sensible (instalar R/Parquet, Google) solo desde el
            # propio equipo, aunque el móvil tenga el código.
            if peticion.url.path.startswith(
                ("/auth/", "/api/r/", "/api/parquet/", "/api/google/", "/api/red-local")
            ):
                return _con_cabeceras(
                    JSONResponse(
                        status_code=403,
                        content={
                            "detail": "Esto solo se puede hacer desde el "
                            "propio equipo, no desde la red local."
                        },
                    ),
                    peticion.url.path,
                )
        # La casilla de guardar la llave en la dirección (?guardar_
        # llave=true) no la lee ningún endpoint: ignorarla sería
        # silencio contra la verdad G4.1 en todo camino (cargar,
        # probar, previa, actualizar, exportar). Marcada se
        # rechaza en llano diciendo dónde sí viaja; sin marcar
        # («false»/«0»/«no»/«off») pasa como siempre; un texto
        # raro («si») es error de forma, como en el cuerpo JSON.
        if peticion.url.path.startswith(("/api/", "/auth/")):
            valores_casilla = peticion.query_params.getlist(
                "guardar_llave")
            if valores_casilla:
                try:
                    marcada_en_direccion = any(
                        _guardar_llave_marcada_transporte(valor)
                        for valor in valores_casilla)
                except ValueError as error:
                    return _con_cabeceras(
                        JSONResponse(
                            status_code=422,
                            content={"detail": str(error)}),
                        peticion.url.path,
                    )
                if marcada_en_direccion:
                    return _con_cabeceras(
                        JSONResponse(
                            status_code=400,
                            content={
                                "detail": (
                                    "La casilla de guardar la llave "
                                    "no viaja en la dirección de la "
                                    "petición y así no se guardaría "
                                    "ninguna llave. Márcala en el "
                                    "formulario de carga de la "
                                    "fuente BD o API, o guarda la "
                                    "llave en Ajustes, «Llaves de "
                                    "fuentes». No se ha guardado "
                                    "nada.")}),
                        peticion.url.path,
                    )
        if gestor is not None:
            ruta = peticion.url.path
            publicas = {
                "/",
                "/activos/inter-variable.woff2",
                "/activos/echarts.min.js",
                "/activos/gridstack-all.js",
                "/activos/gridstack.min.css",
                "/activos/dashboard.js",
                "/api/salud",
                "/api/servidor/estado",
                "/api/cuenta/registro",
                "/api/cuenta/login",
            }
            token = peticion.cookies.get("etlmaster_sesion", "")
            cuenta = gestor.cuenta_de_sesion(token) if token else None
            if ruta not in publicas and ruta.startswith(("/api/", "/auth/")):
                if cuenta is None:
                    return _con_cabeceras(
                        JSONResponse(
                            status_code=401,
                            content={
                                "detail": "Tu sesión se ha cerrado por seguridad o aún no "
                                "has entrado. Inicia sesión para seguir: "
                                "volverás al proyecto y al panel donde "
                                "estabas. Lo guardado sigue guardado; lo "
                                "que no hubieras guardado no se ha "
                                "guardado."
                            },
                        ),
                        ruta,
                        peticion,
                    )
                if peticion.method not in ("GET", "HEAD", "OPTIONS"):
                    dado = peticion.headers.get("x-csrf-token", "")
                    if not secrets.compare_digest(dado, token_csrf(token)):
                        return _con_cabeceras(
                            JSONResponse(
                                status_code=403,
                                content={
                                    "detail": "Esta acción no lleva la "
                                    "confirmación de seguridad de tu sesión "
                                    "y se ha rechazado sin aplicar nada. "
                                    "Recarga la página e inténtalo de nuevo."
                                },
                            ),
                            ruta,
                            peticion,
                        )
        if len(peticion.headers.getlist("content-type")) > 1:
            # Dos Content-Type: un intermediario puede quedarse con
            # uno y nosotros con otro (text/plain delante tapaba el
            # JSON y sus claves repetidas). Ambiguo se rechaza.
            return _con_cabeceras(
                JSONResponse(
                    status_code=400,
                    content={
                        "detail": "La petición trae la cabecera Content-Type "
                        "repetida y no se puede saber qué trae el cuerpo. "
                        "No se ha guardado nada: déjala una sola vez y "
                        "reinténtalo."
                    },
                ),
                peticion.url.path,
            )
        # Tope de cuerpo antes de parsear: JSON holgado para un lienzo
        # grande; multipart según el tope de subida configurado.
        longitud = peticion.headers.get("content-length")
        if longitud and longitud.isdigit():
            tipo = _tipo_contenido(peticion)
            if tipo.startswith("multipart/"):
                tope_mb = _tope_subida_mb()
                tope = (tope_mb + 1) * 1024 * 1024
            else:
                tope = 16 * 1024 * 1024
            if int(longitud) > tope:
                return _con_cabeceras(
                    JSONResponse(
                        status_code=413,
                        content={
                            "detail": "Lo enviado es demasiado grande y no se "
                            "ha guardado nada. Reduce el archivo o el lienzo "
                            "y vuelve a intentarlo."
                        },
                    ),
                    peticion.url.path,
                )
        if not longitud and (
                peticion.method not in ("GET", "HEAD", "OPTIONS")
                or (_es_json(peticion) and peticion.url.path.startswith(
                    ("/api/", "/auth/")))):
            # También un GET/HEAD/OPTIONS con cuerpo JSON en la
            # API: su cuerpo se lee con tope para revisarlo abajo
            # igual que el de una mutación, nunca a ciegas.
            tipo = _tipo_contenido(peticion)
            tope = ((_tope_subida_mb() + 1) if tipo.startswith("multipart/") else 16) * 1024 * 1024
            trozos = []
            total = 0
            async for trozo in peticion.stream():
                total += len(trozo)
                if total > tope:
                    return _con_cabeceras(
                        JSONResponse(
                            status_code=413,
                            content={
                                "detail": (
                                    "Lo enviado es demasiado grande y no se ha "
                                    "guardado nada. Reduce el archivo o el lienzo "
                                    "y vuelve a intentarlo."
                                )
                            },
                        ),
                        peticion.url.path,
                    )
                trozos.append(trozo)
            peticion._body = b"".join(trozos)
        # Cuerpo JSON sin claves repetidas: FastAPI/pydantic se queda
        # con la última y la otra se pierde sin aviso (mismo patrón
        # cerrado en la llegada y en importar). Se comprueba aquí, en
        # el transporte, antes de que ninguna ruta cree nada. En la
        # API y en /auth/ también en GET/HEAD/OPTIONS con cuerpo, y
        # de paso ningún «guardar_llave» del cuerpo se ignora en
        # silencio: extra o anidado marcado o raro se rechaza aquí
        # en llano, sin aplicar nada, y el campo declarado de cada
        # camino pasa a su lógica (G4.1 P3-resto4).
        if _es_json(peticion) and (
                peticion.method not in ("GET", "HEAD", "OPTIONS")
                or peticion.url.path.startswith(("/api/", "/auth/"))):
            cuerpo = await peticion.body()
            if cuerpo.strip():
                try:
                    # Starlette acepta BOM y UTF-16/32 al parsear el
                    # JSON: comprobar solo UTF-8 dejaba pasar las
                    # claves repetidas escritas en esas codificaciones.
                    if cuerpo[:4] in (b"\xff\xfe\x00\x00", b"\x00\x00\xfe\xff"):
                        texto_cuerpo = cuerpo.decode("utf-32")
                    elif cuerpo[:2] in (b"\xff\xfe", b"\xfe\xff"):
                        texto_cuerpo = cuerpo.decode("utf-16")
                    else:
                        texto_cuerpo = cuerpo.decode("utf-8-sig")
                    datos_cuerpo = cargar_json_sin_duplicadas(
                        texto_cuerpo)
                    if peticion.url.path.startswith(
                            ("/api/", "/auth/")):
                        rechazo_casilla = (
                            _revisar_guardar_llave_cuerpo_json(
                                peticion.method,
                                peticion.url.path, datos_cuerpo))
                        if rechazo_casilla is not None:
                            codigo_casilla, detalle_casilla = (
                                rechazo_casilla)
                            return _con_cabeceras(
                                JSONResponse(
                                    status_code=codigo_casilla,
                                    content={
                                        "detail": detalle_casilla}),
                                peticion.url.path,
                            )
                except ClaveJsonDuplicadaError as fallo:
                    return _con_cabeceras(
                        JSONResponse(
                            status_code=422,
                            content={
                                "detail": (
                                    f"La petición trae la clave «{fallo.clave}» "
                                    "repetida y una taparía a la otra. No se ha "
                                    "guardado nada: deja una sola y reinténtalo."
                                )
                            },
                        ),
                        peticion.url.path,
                    )
                except TextoNoSanoError as fallo:
                    # Surrogate suelto, nulo o control en cualquier
                    # texto del cuerpo (un nombre, el detalle de una
                    # fuente, un parámetro): no se puede guardar tal
                    # cual y no se sanea en silencio. Se rechaza
                    # aquí, antes de que ninguna ruta cree o toque
                    # nada, en vez de caer al persistir con el error
                    # crudo del códec.
                    return _con_cabeceras(
                        JSONResponse(
                            status_code=422,
                            content={
                                "detail": (
                                    f"La petición trae en «{fallo.ruta}» un "
                                    "texto con caracteres que no se pueden "
                                    "guardar (un carácter suelto o de "
                                    "control), así que no vale tal cual. "
                                    "No se ha guardado nada: corrige ese "
                                    "campo y vuelve a intentarlo."
                                )
                            },
                        ),
                        peticion.url.path,
                    )
                except RecursionError:
                    return _con_cabeceras(
                        JSONResponse(
                            status_code=422,
                            content={
                                "detail": (
                                    "La petición trae un JSON anidado "
                                    "demasiado profundo para leerlo. No se "
                                    "ha guardado nada: simplifícalo y "
                                    "reinténtalo."
                                )
                            },
                        ),
                        peticion.url.path,
                    )
                except (ValueError, UnicodeDecodeError):
                    pass  # JSON inválido: lo rechaza FastAPI como siempre.
        ruta_sensible = peticion.url.path.startswith(
            ("/auth/google/login", "/api/r/", "/api/parquet/", "/api/google/")
        )
        if peticion.method not in ("GET", "HEAD", "OPTIONS") or ruta_sensible:
            # Otra página servida desde localhost en otro puerto no es
            # esta aplicación: el Origin debe coincidir con el Host
            # exacto (nombre y puerto) de la petición.
            if peticion.headers.get("sec-fetch-site") == "cross-site":
                return _con_cabeceras(
                    JSONResponse(
                        status_code=403,
                        content={
                            "detail": "La petición viene de otra página y se "
                            "ha rechazado por seguridad."
                        },
                    ),
                    peticion.url.path,
                )
            origen = peticion.headers.get("origin")
            if origen:
                partes = urlparse(origen)
                host_origen = (partes.hostname or "").lower()
                try:
                    puerto_origen = partes.port or (443 if partes.scheme == "https" else 80)
                except ValueError:
                    puerto_origen = -1
                # Mismo origen de verdad: mismo nombre y mismo puerto
                # efectivo. «localhost» y «127.0.0.1» no se mezclan, y
                # un Host sin puerto es 80/443, no «cualquier puerto».
                mismo_origen = host_origen == host and puerto_host == puerto_origen
                if not mismo_origen:
                    return _con_cabeceras(
                        JSONResponse(
                            status_code=403,
                            content={
                                "detail": "La petición viene de otra página y se "
                                "ha rechazado por seguridad."
                            },
                        ),
                        peticion.url.path,
                    )
        marca = None
        marca_cuenta = None
        marca_actor = None
        uso = None
        if gestor is not None and cuenta is not None:
            # Rutas de la propia cuenta que no necesitan el servicio:
            # con la base de la cuenta dañada tienen que seguir
            # funcionando para poder restaurar una copia. Pedir el
            # servicio antes de llegar a ellas lo impedía.
            sin_servicio = peticion.url.path in (
                "/api/servidor/estado",
                "/api/cuenta/login",
                "/api/cuenta/registro",
                "/api/cuenta/logout",
                "/api/cuenta/sesion/actividad",
                "/api/cuenta/contrasena",
                "/api/cuenta/copia",
                "/api/cuenta/restaurar",
            )
            if peticion.url.path not in ("/api/cuenta/restaurar", "/api/cuenta/copia"):
                uso = gestor.cuenta_en_uso(cuenta)
                try:
                    uso.__enter__()
                except Exception as error:
                    from etlmaster.servidor import ErrorServidor as _ES

                    if isinstance(error, _ES):
                        return _con_cabeceras(
                            JSONResponse(status_code=error.codigo, content={"detail": str(error)}),
                            peticion.url.path,
                            peticion,
                        )
                    raise
            if not sin_servicio:
                try:
                    marca = _servicio_contexto.set(gestor.servicio_de(cuenta))
                except Exception as error:
                    from etlmaster.servidor import ErrorServidor as _ES

                    if uso is not None:
                        uso.__exit__(None, None, None)
                    if isinstance(error, _ES):
                        return _con_cabeceras(
                            JSONResponse(status_code=error.codigo, content={"detail": str(error)}),
                            peticion.url.path,
                            peticion,
                        )
                    raise
            marca_cuenta = _cuenta_contexto.set(cuenta)
            # F7 G2: el actor del registro es la cuenta de esta
            # sesión, por petición; dos sesiones a la vez firman
            # cada una lo suyo sin compartir contexto.
            marca_actor = fijar_actor_registro(actor_cuenta(
                cuenta.id, cuenta.correo, cuenta.rol))
        try:
            respuesta = await siguiente(peticion)
        finally:
            if uso is not None:
                uso.__exit__(None, None, None)
            if marca is not None:
                _servicio_contexto.reset(marca)
            if marca_cuenta is not None:
                _cuenta_contexto.reset(marca_cuenta)
            if marca_actor is not None:
                retirar_actor_registro(marca_actor)
        return _con_cabeceras(respuesta, peticion.url.path, peticion)


def crear_app(servicio: Any = None, servidor: Any = None) -> FastAPI:
    """Crea la aplicación FastAPI de ETLMaster.

    Args:
        servicio: servicio de aplicación inyectado (modo local); si es
            None y no hay modo servidor, se crea el real desde la
            configuración.
        servidor: gestor de cuentas del modo servidor multi-cliente.
            Si es None y el entorno activa
            ``ETLMASTER_MODO_SERVIDOR=1`` sin servicio inyectado, se
            crea desde la configuración y se arrancan los
            programadores de todas las cuentas.

    Returns:
        Aplicación FastAPI con la interfaz y las rutas /api del contrato.
    """
    gestor = servidor
    if gestor is None and servicio is None:
        from etlmaster.servidor import gestor_desde_config, modo_servidor_activado

        if modo_servidor_activado():
            gestor = gestor_desde_config()
            gestor.iniciar_todos_los_programadores()
    if gestor is not None:
        # Cada petición habla con el servicio de su cuenta (proxy).
        servicio = _ServicioPorPeticion()
    elif servicio is None:
        servicio = _servicio_por_defecto()
    # Sin /docs ni /openapi.json: la interfaz es la única puerta y el
    # mapa de rutas no se publica.
    app = FastAPI(
        title="ETLMaster", version=__version__, docs_url=None, redoc_url=None, openapi_url=None
    )
    _instalar_guardia_local(app, gestor)
    from starlette.middleware.gzip import GZipMiddleware

    app.add_middleware(GZipMiddleware, minimum_size=1024)

    @app.exception_handler(EleccionNecesariaError)
    async def _error_eleccion(_peticion: Request, error: EleccionNecesariaError) -> JSONResponse:
        # No es un fallo: hay que elegir tabla/archivo/columnas y re-subir
        # el mismo archivo con el campo «opciones».
        return JSONResponse(
            status_code=409,
            content={"detail": str(error), "eleccion": error.eleccion},
        )

    @app.exception_handler(ErrorPurgaLlaves)
    async def _error_purga_llaves(_peticion: Request, error: ErrorPurgaLlaves) -> JSONResponse:
        # No es un fallo genérico: la purga se detuvo para no
        # dejar llaves huérfanas; la interfaz puede ofrecer
        # reintentarlo tras desbloquear o forzarlo declarado.
        return JSONResponse(
            status_code=409,
            content={"detail": str(error),
                     "llaves_no_borradas": error.llaves_no_borradas},
        )

    @app.exception_handler(ErrorEspacioDisco)
    async def _error_espacio(_peticion: Request, _error: ErrorEspacioDisco) -> JSONResponse:
        # Disco lleno al cargar, ejecutar o descargar: 507 en llano,
        # nunca un 500 con traza (0.9.8).
        return JSONResponse(status_code=507, content={"detail": MENSAJE_SIN_ESPACIO})

    @app.exception_handler(ErrorServidor)
    async def _error_servidor(_peticion: Request, error: ErrorServidor) -> JSONResponse:
        return JSONResponse(status_code=error.codigo, content={"detail": str(error)})

    @app.exception_handler(UnicodeEncodeError)
    async def _error_texto_no_guardable(
        _peticion: Request, _error: UnicodeEncodeError
    ) -> JSONResponse:
        # Red de seguridad: lo que entra se valida antes (cuerpo
        # JSON, opciones, importación), pero si algún texto con un
        # surrogate suelto llegara hasta guardar, el error crudo
        # del códec nunca sale a la pantalla.
        return JSONResponse(
            status_code=400,
            content={
                "detail": "Algún texto trae caracteres que no se pueden "
                "guardar (un carácter suelto o de control). Revisa lo "
                "escrito, corrígelo y vuelve a intentarlo."
            },
        )

    @app.exception_handler(ValueError)
    async def _error_negocio(_peticion: Request, error: ValueError) -> JSONResponse:
        texto = str(error) or "No se ha podido completar la operación."
        if not texto_sano(texto):
            # Un aviso que nombra un valor corrupto guardado puede
            # llevar el carácter malo dentro: se enseña con «�» en
            # su sitio, porque la respuesta ni se podría codificar.
            texto = "".join(
                caracter if texto_sano(caracter) or caracter in "\t\n\r"
                else "�"
                for caracter in texto)
        codigo = (
            404 if "no existe" in texto.lower() or "está en la papelera" in texto.lower() else 400
        )
        return JSONResponse(status_code=codigo, content={"detail": texto})

    @app.exception_handler(TypeError)
    async def _error_tipo(_peticion: Request, error: TypeError) -> JSONResponse:
        # Un dato con la forma equivocada es error de quien lo envía (422),
        # no un fallo del servidor; el detalle técnico va al registro.
        logging.getLogger(__name__).warning("Dato con forma equivocada: %s", error)
        return JSONResponse(
            status_code=422,
            content={
                "detail": "Algún dato no tiene la forma esperada. "
                "Revisa lo enviado y vuelve a intentarlo."
            },
        )

    @app.exception_handler(KeyError)
    async def _error_no_existe(_peticion: Request, _error: KeyError) -> JSONResponse:
        return JSONResponse(
            status_code=404,
            content={"detail": "Eso que buscas ya no está. Vuelve a la lista y elige otra cosa."},
        )

    @app.exception_handler(RequestValidationError)
    async def _error_forma(_peticion: Request, error: RequestValidationError) -> JSONResponse:
        # Sin códigos ni nombres internos: qué falta, en lenguaje llano.
        campos = {
            "nombre": "el nombre",
            "nodos": "el lienzo",
            "conexiones": "las conexiones del lienzo",
            "salida_id": "la salida",
            "agrupar": "las columnas de agrupación",
            "medida": "la medida del informe",
            "tipo": "el tipo de base de datos",
            "archivo": "el archivo",
            "limite": "el número de filas a ver",
            "desde": "la primera fila a ver",
            "buscar": "el texto a buscar",
            "solo_errores": "el filtro de solo errores",
            "ordenar": "la columna de orden",
            "direccion": "el orden",
            "columna_total": "la columna de totales",
            "tamano_muestra": "el tamaño de muestra",
            "guardar_llave": "la casilla de guardar la llave",
            "hasta_nodo_id": "el paso hasta el que ejecutar",
            "desde_nodo_id": "el paso desde el que ejecutar",
        }
        detalle = "Falta algún dato o no vale. Revisa lo que has escrito y vuelve a intentarlo."
        for fallo in error.errors():
            partes = [str(parte) for parte in fallo.get("loc", ()) if parte != "body"]
            # El campo puede venir con índice detrás (lista de
            # formulario repetida): se nombra el campo conocido.
            campo = next(
                (parte for parte in reversed(partes)
                 if parte in campos), None)
            if campo is not None:
                detalle = (
                    f"Revisa {campos[campo]}: falta o no vale. "
                    "Corrígelo y vuelve a intentarlo."
                )
                break
        return JSONResponse(status_code=422, content={"detail": detalle})

    @app.exception_handler(StarletteHTTPException)
    async def _error_http(_peticion: Request, error: StarletteHTTPException) -> JSONResponse:
        if error.status_code == 404:
            detalle = "Eso que buscas ya no está. Vuelve a la lista y elige otra cosa."
        elif error.status_code == 405:
            detalle = "Esa acción no se puede hacer así. Vuelve a intentarlo desde la pantalla."
        else:
            detalle = "No se ha podido completar la operación. Inténtalo de nuevo."
        return JSONResponse(status_code=error.status_code, content={"detail": detalle})

    @app.exception_handler(Exception)
    async def _error_inesperado(_peticion: Request, error: Exception) -> JSONResponse:
        if es_error_espacio(error):
            return JSONResponse(status_code=507, content={"detail": MENSAJE_SIN_ESPACIO})
        # El detalle técnico va al registro del servidor, nunca a la pantalla.
        logging.getLogger(__name__).exception("Error inesperado: %s", error)
        return JSONResponse(
            status_code=500,
            content={"detail": "Algo ha fallado y no se ha guardado nada. Inténtalo de nuevo."},
        )

    interfaz_html = _RUTA_INTERFAZ.read_text(encoding="utf-8")

    @app.get("/", response_class=HTMLResponse)
    def interfaz() -> HTMLResponse:
        return HTMLResponse(interfaz_html)

    @app.get("/activos/inter-variable.woff2")
    def fuente_inter() -> FileResponse:
        """Sirve Inter desde la propia aplicación, sin CDN ni internet."""
        return FileResponse(
            _RUTA_INTER,
            media_type="font/woff2",
            headers={"Cache-Control": "public, max-age=86400"},
        )

    @app.get("/activos/{nombre}")
    def activo_vendor(nombre: str) -> FileResponse:
        """Sirve ECharts/GridStack vendorizados, sin CDN ni internet."""
        mime = _ACTIVOS_VENDOR.get(nombre)
        if mime is None:
            raise StarletteHTTPException(status_code=404)
        return FileResponse(
            Path(__file__).with_name("activos") / nombre,
            media_type=mime,
            headers={"Cache-Control": "public, max-age=86400"},
        )

    @app.get("/activos/geo-espana/{ruta:path}")
    def activo_geo_espana(ruta: str) -> FileResponse:
        """Límites de España versionados (IGN, CC BY 4.0), sin CDN."""
        partes = ruta.split("/")
        valida = (
            ruta in ("indice.json", "espana.geojson", "provincias.geojson",
                     "manifiesto.json")
            or (
                len(partes) == 2
                and partes[0] == "municipios"
                and partes[1].endswith(".geojson")
                and partes[1][:-8].isdigit()
            )
        )
        if not valida:
            raise StarletteHTTPException(status_code=404)
        destino = Path(__file__).with_name("activos") / "geo-espana" / ruta
        if not destino.is_file():
            raise StarletteHTTPException(status_code=404)
        return FileResponse(
            destino,
            media_type="application/geo+json"
            if ruta.endswith(".geojson")
            else "application/json",
            headers={"Cache-Control": "public, max-age=86400"},
        )

    @app.get("/api/salud")
    def salud() -> dict[str, str]:
        return {"estado": "ok", "version": __version__}

    def _sin_modo_servidor() -> JSONResponse:
        return JSONResponse(
            status_code=404,
            content={
                "detail": "Esta copia de ETLMaster funciona en local, sin "
                "cuentas. El modo servidor se activa con "
                "ETLMASTER_MODO_SERVIDOR=1."
            },
        )

    def _respuesta_sesion(peticion: Request, cuenta: Any, token: str, codigo: int) -> JSONResponse:
        respuesta = JSONResponse(
            status_code=codigo,
            content={
                "correo": cuenta.correo,
                "rol": cuenta.rol,
                "es_admin": cuenta.es_admin,
                "csrf": token_csrf(token),
                "sesion": gestor.info_sesion(token) if gestor else None,
            },
        )
        respuesta.set_cookie(
            "etlmaster_sesion",
            token,
            max_age=(gestor.sesion_horas if gestor else 24) * 3600,
            httponly=True,
            samesite="lax",
            secure=_es_https(peticion),
            path="/",
        )
        return respuesta

    @app.get("/api/servidor/estado")
    def estado_servidor(peticion: Request) -> Any:
        """Modo de uso, registro y sesión, para declarar en llano.

        D4: la propia app dice en qué modo estás y qué no protege.
        Sin cuentas no se finge cuenta; en servidor sin HTTPS
        delante se declara que fuera de casa no vale.
        """
        https = _es_https(peticion)
        if gestor is None:
            red_local = _red_local_activada()
            return {
                "comprobado_en": datetime.now(UTC).isoformat(),
                "modo_servidor": False,
                "modo": "red_local" if red_local else "este_equipo",
                "autenticado": False,
                "correo": None,
                "https": https,
                "declaracion": (
                    "Red local con código: solo tu wifi de casa, "
                    "nunca internet ni una wifi pública. Viaja sin "
                    "cifrar por tu wifi; quien tenga el código y "
                    "esté en tu wifi puede usar la app."
                    if red_local else
                    "Solo este equipo, sin cuentas ni contraseña: "
                    "quien pueda abrir esta página en este equipo "
                    "puede trabajar. No está abierto a tu red ni a "
                    "internet."),
            }
        token = peticion.cookies.get("etlmaster_sesion", "")
        cuenta = gestor.cuenta_de_sesion(token) if token else None
        estado = {
            "modo_servidor": True,
            "modo": "servidor",
            "autenticado": cuenta is not None,
            "correo": cuenta.correo if cuenta else None,
            "rol": cuenta.rol if cuenta else None,
            "es_admin": bool(cuenta and cuenta.es_admin),
            "csrf": token_csrf(token) if cuenta else None,
            "https": https,
            "sesion": gestor.info_sesion(token) if cuenta else None,
            "declaracion": (
                "Servidor con cuenta: cada cuenta ve solo lo suyo. "
                + (
                    "Esta conexión llega cifrada."
                    if https else
                    "Esta conexión no llega cifrada: sin conexión "
                    "cifrada delante no salgas de casa, porque la "
                    "contraseña "
                    "y los datos viajarían a la vista por la red.")
                + " Faltan el cifrado con dominio propio y el correo "
                "de recuperación para abrirlo a internet como "
                "servicio público; si olvidas tu contraseña, pide "
                "a quien administra que te la restablezca."),
        }
        estado["comprobado_en"] = datetime.now(UTC).isoformat()
        estado["intentos"] = (
            gestor.estado_intentos_cuenta(cuenta.correo)
            if cuenta else None)
        estado.update(gestor.estado_registro())
        return estado

    @app.post("/api/cuenta/sesion/actividad")
    def actividad_sesion_cuenta(peticion: Request) -> Any:
        """Uso real de la interfaz: renueva el plazo sin uso.

        Solo lo llama la interfaz ante uso de la persona (tocar,
        teclear, «seguir dentro»); las peticiones de fondo no
        renuevan. Si ya caducó, 401 en llano y no resucita.
        """
        if gestor is None:
            return _sin_modo_servidor()
        token = peticion.cookies.get("etlmaster_sesion", "")
        info = gestor.renovar_sesion(token)
        if info is None:
            return JSONResponse(
                status_code=401,
                content={
                    "detail": "Tu sesión se ha cerrado por seguridad. "
                    "Inicia sesión para seguir: volverás al proyecto "
                    "y al panel donde estabas. Lo guardado sigue "
                    "guardado; lo que no hubieras guardado no se ha "
                    "guardado."})
        return {"sesion": info}

    @app.post("/api/cuenta/registro", status_code=201)
    def registrar_cuenta(entrada: CuentaEntrada, peticion: Request) -> Any:
        """Crea la cuenta con su espacio aislado y abre sesión."""
        if gestor is None:
            return _sin_modo_servidor()
        ip = _ip_cliente(peticion)
        cuenta, token = gestor.registrar(entrada.correo, entrada.contrasena, ip)
        return _respuesta_sesion(peticion, cuenta, token, 201)

    @app.post("/api/cuenta/login")
    def iniciar_sesion_cuenta(entrada: CuentaEntrada, peticion: Request) -> Any:
        """Abre sesión; el fallo no dice si la cuenta existe."""
        if gestor is None:
            return _sin_modo_servidor()
        ip = _ip_cliente(peticion)
        cuenta, token = gestor.iniciar_sesion(entrada.correo, entrada.contrasena, ip)
        return _respuesta_sesion(peticion, cuenta, token, 200)

    @app.post("/api/cuenta/logout")
    def cerrar_sesion_cuenta(peticion: Request) -> Any:
        """Cierra la sesión en el servidor y borra la cookie."""
        if gestor is None:
            return _sin_modo_servidor()
        gestor.cerrar_sesion(peticion.cookies.get("etlmaster_sesion", ""))
        respuesta = JSONResponse(content={"cerrada": True})
        respuesta.delete_cookie(
            "etlmaster_sesion",
            path="/",
            httponly=True,
            samesite="lax",
            secure=_es_https(peticion),
        )
        return respuesta

    @app.post("/api/cuenta/contrasena")
    def cambiar_contrasena_cuenta(entrada: CambioContrasenaEntrada, peticion: Request) -> Any:
        """Cambia la contraseña propia; cierra las demás sesiones."""
        if gestor is None:
            return _sin_modo_servidor()
        token = peticion.cookies.get("etlmaster_sesion", "")
        cuenta = gestor.cuenta_de_sesion(token)
        gestor.cambiar_contrasena(cuenta, entrada.actual, entrada.nueva, token)
        return {
            "cambiada": True,
            "mensaje": "Contraseña cambiada. Las demás sesiones se han cerrado.",
        }

    @app.get("/api/cuenta/copia")
    def copia_cuenta(peticion: Request) -> Any:
        """Copia de seguridad ZIP de la propia cuenta."""
        if gestor is None:
            return _sin_modo_servidor()
        cuenta = gestor.cuenta_de_sesion(peticion.cookies.get("etlmaster_sesion", ""))
        datos = gestor.copia_cuenta(cuenta)
        fecha = datetime.now().strftime("%Y-%m-%d")
        return _respuesta_archivo(datos, f"copia-etlmaster-{fecha}.zip", "application/zip")

    @app.post("/api/cuenta/restaurar")
    async def restaurar_cuenta(
            peticion: Request, archivo: Annotated[UploadFile, File()],
            guardar_llave: Annotated[list[str], Form(default_factory=list)]) -> Any:
        """Restaura una copia validada de la propia cuenta."""
        _rechazar_guardar_llave_transporte(
            "Restaurar la copia de tu cuenta",
            _casilla_suelta_marcada(guardar_llave))
        if gestor is None:
            return _sin_modo_servidor()
        cuenta = gestor.cuenta_de_sesion(peticion.cookies.get("etlmaster_sesion", ""))
        contenido = await _leer_subida(archivo)
        gestor.comprobar_cuota(cuenta, len(contenido))
        return gestor.restaurar_cuenta(cuenta, contenido, max_bytes=_tope_subida_mb() * 1024 * 1024)

    @app.get("/api/cuenta/copia/estado")
    def estado_copia_cuenta(peticion: Request) -> Any:
        """Estado verdadero de la copia de la cuenta (F7 G5).

        Al abrir la app la interfaz lo pide sin bloquear el
        trabajo: si la última automática supera 24 h se hace en
        ese momento (D7 perezosa); con la aplicación cerrada no
        se promete nada.
        """
        if gestor is None:
            return _sin_modo_servidor()
        cuenta = gestor.cuenta_de_sesion(peticion.cookies.get("etlmaster_sesion", ""))
        return gestor.estado_copia_cuenta(cuenta)

    @app.post("/api/cuenta/copia/probar")
    async def probar_copia_cuenta(
            peticion: Request, archivo: Annotated[UploadFile, File()],
            guardar_llave: Annotated[list[str], Form(default_factory=list)]) -> Any:
        """Prueba la copia sin tocar lo vivo; queda registrada."""
        _rechazar_guardar_llave_transporte(
            "Probar la copia de tu cuenta",
            _casilla_suelta_marcada(guardar_llave))
        if gestor is None:
            return _sin_modo_servidor()
        cuenta = gestor.cuenta_de_sesion(peticion.cookies.get("etlmaster_sesion", ""))
        contenido = await _leer_subida(archivo)
        return gestor.probar_restauracion_cuenta(
            cuenta, contenido, max_bytes=_tope_subida_mb() * 1024 * 1024)

    @app.get("/api/copia")
    def copia_local() -> Any:
        """Copia descargable en local sin cuentas; queda registrada.

        En servidor no hay copia «local»: la de cada cuenta vive
        en /api/cuenta/copia y esta ruta lo dice en llano.
        """
        if gestor is not None:
            return JSONResponse(
                status_code=404,
                content={
                    "detail": "En modo servidor la copia es la de "
                    "tu cuenta, desde «Tu cuenta y tu copia»."})
        datos = servicio.copia_local()
        fecha = datetime.now().strftime("%Y-%m-%d")
        return _respuesta_archivo(
            datos, f"copia-etlmaster-{fecha}.zip", "application/zip")

    @app.get("/api/copia/estado")
    def estado_copia_local() -> Any:
        """Estado verdadero de la copia local (F7 G5, D7/D10)."""
        if gestor is not None:
            return JSONResponse(
                status_code=404,
                content={
                    "detail": "En modo servidor el estado de la "
                    "copia es el de tu cuenta."})
        return servicio.estado_copia_local()

    @app.post("/api/copia/restaurar")
    async def restaurar_copia_local(
            archivo: Annotated[UploadFile, File()],
            guardar_llave: Annotated[list[str], Form(default_factory=list)]) -> Any:
        """Restaura una copia local validada entera (F7 G5-1/11/12).

        La confirmación que enseña qué se sustituye la pide la
        interfaz antes de subir el archivo; aquí se valida
        entero antes de tocar lo vivo.
        """
        _rechazar_guardar_llave_transporte(
            "Restaurar una copia",
            _casilla_suelta_marcada(guardar_llave))
        if gestor is not None:
            return JSONResponse(
                status_code=404,
                content={
                    "detail": "En modo servidor se restaura la "
                    "copia de tu cuenta."})
        contenido = await _leer_subida(archivo)
        return servicio.restaurar_copia_local(
            contenido, max_bytes=_tope_subida_mb() * 1024 * 1024)

    @app.post("/api/copia/probar")
    async def probar_copia_local(
            archivo: Annotated[UploadFile, File()],
            guardar_llave: Annotated[list[str], Form(default_factory=list)]) -> Any:
        """Prueba una copia local sin tocar lo vivo; se registra."""
        _rechazar_guardar_llave_transporte(
            "Probar una copia",
            _casilla_suelta_marcada(guardar_llave))
        if gestor is not None:
            return JSONResponse(
                status_code=404,
                content={
                    "detail": "En modo servidor la prueba es la "
                    "de la copia de tu cuenta."})
        contenido = await _leer_subida(archivo)
        return servicio.probar_restauracion_local(
            contenido, max_bytes=_tope_subida_mb() * 1024 * 1024)

    def _actor_admin() -> Any:
        if gestor is None:
            return None
        return _cuenta_contexto.get()

    @app.get("/api/admin/cuentas")
    def listar_cuentas_admin() -> Any:
        """Panel: cuentas, roles, estado, cuota y uso (solo admin)."""
        if gestor is None:
            return _sin_modo_servidor()
        return {"cuentas": gestor.listar_cuentas_admin(_actor_admin())}

    @app.post("/api/admin/cuentas", status_code=201)
    def crear_cuenta_admin(entrada: AdminCuentaEntrada) -> Any:
        """Panel: crear cuenta aunque el registro público esté cerrado."""
        if gestor is None:
            return _sin_modo_servidor()
        cuenta = gestor.crear_cuenta_admin(
            _actor_admin(), entrada.correo, entrada.contrasena, entrada.rol
        )
        return {"correo": cuenta.correo, "rol": cuenta.rol, "creada": True}

    @app.post("/api/admin/cuentas/accion")
    def accion_cuenta_admin(entrada: AdminAccionEntrada) -> Any:
        """Panel: rol, activar/desactivar, cuota o borrar (confirmado en UI)."""
        if gestor is None:
            return _sin_modo_servidor()
        # Atómica: si una parte no vale, ninguna se aplica a medias.
        return gestor.accion_admin(
            _actor_admin(), entrada.correo, entrada.rol, entrada.activa, entrada.cuota_mb
        )

    @app.post("/api/admin/cuentas/restablecer-contrasena")
    def restablecer_contrasena_admin(entrada: AdminRestablecerEntrada) -> Any:
        """Panel: restablecer contraseña (D3), firmado en registro."""
        if gestor is None:
            return _sin_modo_servidor()
        return gestor.restablecer_contrasena_admin(
            _actor_admin(), entrada.correo, entrada.contrasena)

    @app.get("/api/registro")
    def registro_cuenta(
        limite: int = 200, desplazamiento: int = 0,
    ) -> Any:
        """Registro con «quién»: el tuyo y el de tus proyectos.

        En local firma «este equipo»; en servidor se juntan los
        hechos de proyecto (base de tu cuenta) y los de cuenta
        (acceso, contraseña, copia, administración que te
        nombra), sin hechos de otras cuentas y sin fallos de
        acceso, que son del registro de administración (G2-5/10).
        """
        if not 1 <= limite <= 1000 or desplazamiento < 0:
            raise ValueError(
                "El registro se lee de 1 a 1000 hechos por "
                "página y sin desplazamiento negativo.")
        propio = servicio.listar_registro(
            limite=limite + desplazamiento, desplazamiento=0)
        if gestor is None:
            propio["hechos"] = propio["hechos"][
                desplazamiento:desplazamiento + limite]
            propio["ensenados"] = len(propio["hechos"])
            propio["limite"] = limite
            propio["desplazamiento"] = desplazamiento
            propio["hay_mas"] = (
                desplazamiento + propio["ensenados"]
                < propio["total"])
            return propio
        cuenta = _cuenta_contexto.get()
        central = gestor.listar_registro_cuenta(
            cuenta, limite=limite + desplazamiento,
            desplazamiento=0)
        vistos = set()
        hechos = []
        for hecho in propio["hechos"] + central["hechos"]:
            # G2-17: el mismo hecho escrito en central y en la
            # base restaurada lleva la misma clave y cuenta una
            # sola vez; sin clave, la pareja tipo/fecha/texto.
            hecho_id = (hecho.get("detalle") or {}).get("hecho_id")
            clave = (
                ("hecho", hecho_id) if hecho_id else
                (hecho.get("tipo"), hecho.get("fecha_utc"),
                 hecho.get("texto")))
            if clave in vistos:
                continue
            vistos.add(clave)
            hechos.append(hecho)
        hechos.sort(
            key=lambda hecho: hecho.get("fecha_utc") or "",
            reverse=True)
        total = propio["total"] + central["total"] - (
            len(propio["hechos"]) + len(central["hechos"])
            - len(hechos))
        pagina = hechos[desplazamiento:desplazamiento + limite]
        desde = min(
            [fecha for fecha in (propio.get("desde"),
                                 central.get("desde")) if fecha],
            default=None)
        purgados = propio["purgados"] + central["purgados"]
        # G2-13: la frase es la de la vista fusionada, fiel a
        # sus campos: desde real (el más antiguo de propio y
        # central) y podados totales de esta mirada, no la
        # declaración del registro propio a secas.
        try:
            desde_fecha = (
                datetime.fromisoformat(desde) if desde else None)
        except ValueError:
            desde_fecha = None
        return {
            "hechos": pagina,
            "total": total,
            "ensenados": len(pagina),
            "limite": limite,
            "desplazamiento": desplazamiento,
            "hay_mas": desplazamiento + len(pagina) < total,
            "desde": desde,
            "retencion_meses": 12,
            "purgados": purgados,
            "declaracion": declaracion_retencion_registro(
                desde_fecha, purgados),
            "fallo_registro": (
                propio.get("fallo_registro")
                or central.get("fallo_registro")),
            "orden_declarado": propio["orden_declarado"],
        }

    @app.get("/api/admin/registro")
    def registro_admin(
        limite: int = 200, desplazamiento: int = 0,
    ) -> Any:
        """Accesos y administración de todas, solo admin (G2-10)."""
        if gestor is None:
            return _sin_modo_servidor()
        if not 1 <= limite <= 1000 or desplazamiento < 0:
            raise ValueError(
                "El registro se lee de 1 a 1000 hechos por "
                "página y sin desplazamiento negativo.")
        return gestor.listar_registro_admin(
            _actor_admin(), limite=limite,
            desplazamiento=desplazamiento)

    @app.get("/api/configuracion")
    def configuracion() -> dict[str, Any]:
        """Ajustes vigentes que la interfaz enseña en Ajustes y ayuda."""
        retencion = 0
        try:
            from etlmaster.config import obtener_config

            retencion = int(getattr(obtener_config(), "retencion_cargas", 0) or 0)
        except Exception:
            try:
                retencion = int(os.environ.get("ETLMASTER_RETENCION_CARGAS", "0"))
            except ValueError:
                retencion = 0
        return {
            "version": __version__,
            "retencion_cargas": retencion,
            "modo_servidor": gestor is not None,
        }

    @app.get("/api/red-local")
    def estado_red_local() -> dict[str, Any]:
        """Estado del acceso por red local para Ajustes (solo local)."""
        if gestor is not None:
            # En servidor manda la cuenta, no el código de red local.
            return {"activada": False, "codigo": "", "urls": [], "modo_servidor": True}
        from etlmaster.cli import _direcciones_red_local
        from etlmaster.config import obtener_config

        activada = _red_local_activada()
        puerto = 8103
        with contextlib.suppress(Exception):
            puerto = int(obtener_config().puerto or 8103)
        codigo = _codigo_red_local() if activada else ""
        return {
            "activada": activada,
            "codigo": codigo,
            "urls": [
                f"http://{direccion}:{puerto}/?codigo={codigo}"
                for direccion in _direcciones_red_local()
            ]
            if activada and codigo
            else [],
        }

    def _comprobar_cuota(bytes_extra: int) -> None:
        cuenta = _cuenta_contexto.get()
        if gestor is not None and cuenta is not None:
            gestor.comprobar_cuota(cuenta, bytes_extra)

    def _con_cuota(operacion, deshacer):
        """Traer datos no puede dejar la cuenta sobre su cuota.

        El tamaño no se sabe antes de traerlos (BD, API, URL, Sheets):
        si al guardar se supera, se deshace lo creado y se rechaza.
        """
        _comprobar_cuota(1)
        resultado = operacion()
        devolver = getattr(getattr(servicio, "repo", None), "_devolver_paginas", None)
        if devolver:
            devolver()
        cuenta = _cuenta_contexto.get()
        if gestor is not None and cuenta is not None and gestor.cuota_superada(cuenta):
            with contextlib.suppress(Exception):
                deshacer(resultado)
            # Borrar no encoge SQLite solo: sin devolver páginas, la
            # cuenta seguiría sobre cuota aunque ya no tenga los datos.
            devolver = getattr(getattr(servicio, "repo", None), "compactar", None)
            if devolver:
                for _ in range(2):
                    devolver()
                    if not gestor.cuota_superada(cuenta):
                        break
            # Rechazo en llano: volver a comprobar la cuota aquí ya
            # pasaría (deshacer liberó el espacio) y la subida se
            # daría por buena sin haber guardado nada.
            actual = gestor.cuenta_por_correo(cuenta.correo) or cuenta
            raise ErrorServidor(
                f"Tu cuenta ha llegado a su cuota de {actual.cuota_mb} MB. "
                "Borra proyectos o pide a quien administra el servidor "
                "que la amplíe; no se ha subido nada.",
                413,
            )
        return resultado

    def _deshacer_fuente(proyecto_id):
        return lambda r: servicio.borrar_fuente(proyecto_id, r["id"])

    def _deshacer_recarga(fuente_id):
        """Foto de la fuente y su historial antes de recargar.

        Solo si la cuenta tiene cuota: sin cuota no hay nada que
        deshacer y cargar todas las filas del historial en cada
        recarga sería pagar el precio sin necesidad.
        """
        cuenta = _cuenta_contexto.get()
        repo = getattr(servicio, "repo", None)
        if gestor is None or cuenta is None or not cuenta.cuota_mb or repo is None:
            return lambda _r: None
        fuente_original = repo.obtener_fuente(fuente_id)
        if fuente_original is None:
            return lambda _r: None
        cargas_originales = [
            (carga, repo.filas_de_carga(carga.id)) for carga in repo.listar_cargas(fuente_id)
        ]
        ids_originales = {carga.id for carga, _filas in cargas_originales}

        def deshacer(_resultado):
            for carga in repo.listar_cargas(fuente_id):
                if carga.id not in ids_originales:
                    repo.borrar_carga(carga.id)
            for carga, filas in cargas_originales:
                repo.guardar_carga(carga, filas)
            repo.guardar_fuente(fuente_original)

        return deshacer

    def _deshacer_proyecto(resultado):
        servicio.borrar_proyecto(resultado["id"])
        servicio.purgar_proyecto(resultado["id"])

    @app.get("/api/proyectos")
    def listar_proyectos() -> Any:
        return _a_jsonable(servicio.listar_proyectos())

    @app.post("/api/proyectos", status_code=201)
    def crear_proyecto(entrada: ProyectoEntrada) -> Any:
        return _a_jsonable(servicio.crear_proyecto(entrada.nombre, entrada.descripcion))

    @app.post("/api/proyectos/ejemplo", status_code=201)
    def crear_proyecto_ejemplo() -> Any:
        return _a_jsonable(_con_cuota(servicio.crear_proyecto_ejemplo, _deshacer_proyecto))

    @app.post("/api/proyectos/importar/revisar")
    async def revisar_importacion(
            archivo: Annotated[UploadFile, File()],
            guardar_llave: Annotated[list[str], Form(default_factory=list)]) -> Any:
        """Revisa un .etlmaster sin crear nada; inválido es 400 en llano."""
        _rechazar_guardar_llave_transporte(
            "Revisar un proyecto importado",
            _casilla_suelta_marcada(guardar_llave))
        try:
            contenido = await _leer_subida(archivo)
            return _a_jsonable(servicio.revisar_importacion(contenido))
        except ValueError as error:
            return JSONResponse(
                status_code=400,
                content={"detail": str(error) or "Ese archivo no se ha podido revisar."},
            )

    @app.post("/api/proyectos/importar", status_code=201)
    async def importar_proyecto(
            archivo: Annotated[UploadFile, File()],
            guardar_llave: Annotated[list[str], Form(default_factory=list)]) -> Any:
        """Importa un .etlmaster sin sobrescribir ni ejecutar nada."""
        _rechazar_guardar_llave_transporte(
            "Importar un proyecto",
            _casilla_suelta_marcada(guardar_llave))
        try:
            contenido = await _leer_subida(archivo)
            _comprobar_cuota(len(contenido))
            return _a_jsonable(
                _con_cuota(lambda: servicio.importar_proyecto(contenido), _deshacer_proyecto)
            )
        except ValueError as error:
            return JSONResponse(
                status_code=400,
                content={"detail": str(error) or "Ese archivo no se ha podido importar."},
            )

    @app.get("/api/plantillas")
    def listar_plantillas() -> Any:
        return _a_jsonable(servicio.listar_plantillas())

    @app.get("/api/catalogo-fase2")
    def catalogo_fase2() -> Any:
        return _a_jsonable(servicio.catalogo_fase2())

    @app.get("/api/plantillas/buscar")
    def buscar_plantillas(texto: str = "", sector: str = "") -> Any:
        return _a_jsonable(servicio.buscar_plantillas(texto, sector))

    @app.post("/api/proyectos/desde-plantilla", status_code=201)
    def crear_desde_plantilla(entrada: PlantillaEntrada) -> Any:
        return _a_jsonable(
            _con_cuota(
                lambda: servicio.crear_proyecto_desde_plantilla(
                    entrada.plantilla_id,
                    entrada.variante_id,
                    entrada.ajuste_columnas,
                    entrada.con_ejemplo,
                    entrada.respuestas,
                ),
                _deshacer_proyecto,
            )
        )

    @app.get("/api/proyectos/{proyecto_id}/historial")
    def historial_proyecto(proyecto_id: str) -> Any:
        return _a_jsonable(servicio.historial_proyecto(proyecto_id))

    @app.get("/api/proyectos/{proyecto_id}/registro")
    def registro_proyecto(
        proyecto_id: str, limite: int = 200,
        desplazamiento: int = 0,
    ) -> Any:
        """Registro firmado del proyecto, acotado y declarado."""
        if not 1 <= limite <= 1000 or desplazamiento < 0:
            raise ValueError(
                "El registro se lee de 1 a 1000 hechos por "
                "página y sin desplazamiento negativo.")
        return _a_jsonable(servicio.listar_registro(
            proyecto_id, limite=limite,
            desplazamiento=desplazamiento))

    @app.get("/api/proyectos/{proyecto_id}/exportar")
    def exportar_proyecto(proyecto_id: str, con_datos: bool = False) -> Response:
        datos, nombre, mime = servicio.exportar_proyecto(proyecto_id, con_datos)
        return _respuesta_archivo(datos, nombre, mime)

    @app.put("/api/proyectos/{proyecto_id}")
    def renombrar_proyecto(proyecto_id: str, entrada: ProyectoEntrada) -> Any:
        return _a_jsonable(
            servicio.renombrar_proyecto(proyecto_id, entrada.nombre, entrada.descripcion)
        )

    @app.post("/api/proyectos/{proyecto_id}/duplicar", status_code=201)
    def duplicar_proyecto(proyecto_id: str, entrada: DuplicarProyectoEntrada) -> Any:
        return _a_jsonable(
            _con_cuota(
                lambda: servicio.duplicar_proyecto(proyecto_id, entrada.con_datos),
                _deshacer_proyecto,
            )
        )

    @app.post("/api/proyectos/{proyecto_id}/archivar")
    def archivar_proyecto(proyecto_id: str, entrada: ArchivarProyectoEntrada) -> Any:
        return _a_jsonable(servicio.archivar_proyecto(proyecto_id, entrada.archivado))

    @app.post("/api/proyectos/{proyecto_id}/restaurar")
    def restaurar_proyecto(proyecto_id: str) -> Any:
        return _a_jsonable(servicio.restaurar_proyecto(proyecto_id))

    @app.post("/api/proyectos/{proyecto_id}/purgar")
    def purgar_proyecto(proyecto_id: str, forzar: bool = False) -> Response:
        resultado = servicio.purgar_proyecto(proyecto_id, forzar=forzar)
        if resultado.get("aviso"):
            return JSONResponse(status_code=200, content=resultado)
        return Response(status_code=204)

    @app.delete("/api/proyectos/{proyecto_id}")
    def borrar_proyecto(proyecto_id: str) -> Any:
        """Mueve el proyecto a la papelera (recuperable 30 días)."""
        return _a_jsonable(servicio.borrar_proyecto(proyecto_id))

    @app.get("/api/proyectos/{proyecto_id}")
    def detalle_proyecto(proyecto_id: str) -> Any:
        return _a_jsonable(servicio.detalle_proyecto(proyecto_id))

    @app.post("/api/proyectos/{proyecto_id}/fuentes", status_code=201)
    async def subir_fuente(
        proyecto_id: str,
        archivo: Annotated[UploadFile, File()],
        guardar_llave: Annotated[
            list[str], Form(default_factory=list)],
        opciones: Annotated[str | None, Form()] = None,
    ) -> Any:
        # Campo suelto declarado (G4.1): marcada, el servicio la
        # rechaza en llano como la de «opciones», nunca silencio.
        contenido = await _leer_subida(archivo)
        _comprobar_cuota(bytes_para_cuota(archivo.filename or "archivo", contenido))
        # La comprobación previa estima por el archivo; lo guardado
        # (filas en bruto + índices) puede pesar más y dejar la cuenta
        # sobre cuota: se vuelve a comprobar después, como en el
        # resto de llegadas, y se deshace si se pasa.
        return _a_jsonable(
            _con_cuota(
                lambda: servicio.subir_fuente(
                    proyecto_id,
                    archivo.filename or "archivo",
                    contenido,
                    _opciones_lectura(opciones),
                    guardar_llave=_casilla_suelta_marcada(
                        guardar_llave),
                ),
                _deshacer_fuente(proyecto_id),
            )
        )

    @app.get("/api/bases-datos/tipos")
    def tipos_base_datos() -> Any:
        return _a_jsonable(servicio.tipos_base_datos())

    @app.get("/api/llaves-fuentes")
    def estado_llaves_fuentes() -> Any:
        return _a_jsonable(servicio.estado_llaves_fuentes())

    @app.post("/api/llaves-fuentes/{proyecto_id}/{fuente_id}")
    def guardar_llave_fuente(
        proyecto_id: str, fuente_id: str, entrada: LlaveFuenteEntrada
    ) -> Any:
        # G4.1: guardar/cambiar; la respuesta nunca lleva el valor.
        return _a_jsonable(servicio.guardar_llave_fuente(
            proyecto_id, fuente_id, entrada.llave))

    @app.delete("/api/llaves-fuentes/{proyecto_id}/{fuente_id}")
    def borrar_llave_fuente(proyecto_id: str, fuente_id: str) -> Any:
        return _a_jsonable(servicio.borrar_llave_fuente(
            proyecto_id, fuente_id))

    @app.post("/api/proyectos/{proyecto_id}/fuentes/base-datos/probar")
    def probar_base_datos(proyecto_id: str, entrada: BaseDatosEntrada) -> Any:
        servicio.detalle_proyecto(proyecto_id)
        return _a_jsonable(servicio.probar_base_datos(entrada.model_dump()))

    @app.post("/api/proyectos/{proyecto_id}/fuentes/base-datos", status_code=201)
    def cargar_base_datos(proyecto_id: str, entrada: BaseDatosEntrada) -> Any:
        return _a_jsonable(
            _con_cuota(
                lambda: servicio.cargar_base_datos(proyecto_id, entrada.model_dump()),
                _deshacer_fuente(proyecto_id),
            )
        )

    @app.post("/api/proyectos/{proyecto_id}/fuentes/api/vista-previa")
    def vista_previa_api(proyecto_id: str, entrada: ApiWebEntrada) -> Any:
        servicio.detalle_proyecto(proyecto_id)
        return _a_jsonable(servicio.vista_previa_api(
            entrada.direccion, entrada.pide_clave, entrada.clave,
            entrada.guardar_llave))

    @app.post("/api/proyectos/{proyecto_id}/fuentes/api", status_code=201)
    def cargar_api(proyecto_id: str, entrada: ApiWebEntrada) -> Any:
        return _a_jsonable(
            _con_cuota(
                lambda: servicio.cargar_api(
                    proyecto_id, entrada.direccion, entrada.pide_clave,
                    entrada.clave, entrada.guardar_llave),
                _deshacer_fuente(proyecto_id),
            )
        )

    @app.post("/api/proyectos/{proyecto_id}/fuentes/url", status_code=201)
    def cargar_url(proyecto_id: str, entrada: UrlEntrada) -> Any:
        return _a_jsonable(
            _con_cuota(
                lambda: servicio.cargar_url(
                    proyecto_id, entrada.direccion,
                    entrada.guardar_llave),
                _deshacer_fuente(proyecto_id),
            )
        )

    @app.get("/auth/google/estado")
    def google_estado() -> Any:
        return _a_jsonable(servicio.google_estado())

    @app.get("/auth/google/login")
    def google_login() -> Any:
        return RedirectResponse(servicio.google_url_login())

    @app.get("/auth/google/callback", response_class=HTMLResponse)
    def google_callback(code: str = "", state: str = "", error: str = "") -> Any:
        if error:
            texto = "Google no ha conectado la cuenta: " + (
                "has cancelado la autorización o tu cuenta no está en la "
                "lista de usuarios de prueba de la aplicación."
                if error == "access_denied"
                else "inténtalo de nuevo; si sigue fallando, revisa tu cuenta de Google."
            )
            return HTMLResponse(_pagina_google(texto, False), status_code=400)
        try:
            resultado = servicio.google_callback(code, state)
        except ValueError as fallo:
            return HTMLResponse(_pagina_google(str(fallo), False), status_code=400)
        return HTMLResponse(
            _pagina_google(
                f"Cuenta conectada: {resultado.get('correo') or ''}. "
                "Ya puedes volver a ETLMaster y cargar tus hojas.",
                True,
            )
        )

    @app.post("/auth/google/desconectar")
    def google_desconectar() -> Any:
        return _a_jsonable(servicio.google_desconectar())

    @app.get("/api/google/hojas")
    def google_hojas() -> Any:
        return _a_jsonable(servicio.google_hojas())

    @app.get("/api/google/hojas/{hoja_id}/pestanas")
    def google_pestanas(hoja_id: str) -> Any:
        return _a_jsonable(servicio.google_pestanas(hoja_id))

    @app.post("/api/proyectos/{proyecto_id}/fuentes/sheets", status_code=201)
    def cargar_sheets(proyecto_id: str, entrada: SheetsEntrada) -> Any:
        return _a_jsonable(
            _con_cuota(
                lambda: servicio.cargar_sheets(
                    proyecto_id, entrada.hoja_id, entrada.direccion,
                    entrada.pestana, entrada.guardar_llave
                ),
                _deshacer_fuente(proyecto_id),
            )
        )

    @app.post("/api/proyectos/{proyecto_id}/fuentes/{fuente_id}/recargar")
    async def recargar_fuente(
        proyecto_id: str,
        fuente_id: str,
        archivo: Annotated[UploadFile, File()],
        guardar_llave: Annotated[
            list[str], Form(default_factory=list)],
        opciones: Annotated[str | None, Form()] = None,
    ) -> Any:
        # Campo suelto declarado (G4.1), como en subir.
        contenido = await _leer_subida(archivo)
        _comprobar_cuota(bytes_para_cuota(archivo.filename or "archivo", contenido))
        return _a_jsonable(
            _con_cuota(
                lambda: servicio.recargar_fuente(
                    proyecto_id,
                    fuente_id,
                    archivo.filename or "archivo",
                    contenido,
                    _opciones_lectura(opciones),
                    guardar_llave=_casilla_suelta_marcada(
                        guardar_llave),
                ),
                _deshacer_recarga(fuente_id),
            )
        )

    @app.delete("/api/proyectos/{proyecto_id}/fuentes/{fuente_id}")
    def borrar_fuente(proyecto_id: str, fuente_id: str) -> Response:
        resultado = servicio.borrar_fuente(proyecto_id, fuente_id)
        if resultado.get("aviso"):
            return JSONResponse(status_code=200, content=resultado)
        return Response(status_code=204)

    @app.get("/api/proyectos/{proyecto_id}/fuentes/{fuente_id}/filas")
    def filas_fuente(
        proyecto_id: str,
        fuente_id: str,
        limite: Annotated[int, Query(ge=1, le=10_000)] = 100,
        desde: Annotated[int, Query(ge=0)] = 0,
        buscar: str = "",
        solo_errores: bool = False,
        ordenar: str = "",
        direccion: str = "asc",
        columna_total: str = "",
    ) -> Any:
        return _a_jsonable(
            servicio.filas_fuente(
                proyecto_id,
                fuente_id,
                limite,
                desde,
                buscar,
                solo_errores,
                ordenar,
                direccion,
                columna_total,
            )
        )

    @app.get("/api/menu")
    def menu() -> Any:
        metodo = getattr(servicio, "menu", None)
        if callable(metodo):
            grupos = metodo()
        else:
            from etlmaster.nodos import catalogo_menu

            grupos = catalogo_menu()
        if isinstance(grupos, dict):
            return _a_jsonable(grupos)
        return {"grupos": _a_jsonable(grupos)}

    @app.get("/api/proyectos/{proyecto_id}/flujo")
    def obtener_flujo(proyecto_id: str) -> Any:
        return _flujo_a_dict(servicio.obtener_flujo(proyecto_id))

    @app.put("/api/proyectos/{proyecto_id}/flujo")
    def guardar_flujo(proyecto_id: str, entrada: FlujoEntrada) -> Any:
        try:
            resultado = servicio.guardar_flujo(proyecto_id, entrada.nodos, entrada.conexiones)
        except ValueError as error:
            texto = str(error) or "El flujo no es válido."
            codigo = 404 if "no existe" in texto.lower() else 422
            return JSONResponse(status_code=codigo, content={"detail": texto})
        # Guardar no ejecuta: devuelve la vigencia para pintar los
        # estados «cambios sin ejecutar» sin otra petición.
        return {"ok": True, "ejecucion": _a_jsonable(resultado.get("ejecucion"))}

    @app.post("/api/proyectos/{proyecto_id}/ejecutar", status_code=202)
    def ejecutar(proyecto_id: str, entrada: EjecutarEntrada | None = None) -> Any:
        """Inicia la ejecución en segundo plano: completa o parcial.

        Sin cuerpo o con ``{}`` es la completa de siempre; con
        ``hasta_nodo_id`` o ``desde_nodo_id``, la parcial de ese
        alcance. Un alcance que no vale se rechaza en llano antes de
        lanzar nada.
        """
        try:
            return _a_jsonable(
                servicio.iniciar_ejecucion(
                    proyecto_id,
                    hasta_nodo_id=entrada.hasta_nodo_id if entrada else None,
                    desde_nodo_id=entrada.desde_nodo_id if entrada else None,
                )
            )
        except ValueError as error:
            # «Ya se está ejecutando» conserva su código de siempre (400
            # del manejador general); el alcance que no vale es 422/404.
            if str(error).startswith("Ya se está ejecutando"):
                raise
            return _error_llano(error, "No se ha podido iniciar la ejecución.")

    @app.get("/api/proyectos/{proyecto_id}/ejecucion")
    def estado_ejecucion(proyecto_id: str) -> Any:
        """Progreso, resumen, registro y vigencia por nodo."""
        return _a_jsonable(servicio.estado_ejecucion(proyecto_id))

    @app.post("/api/proyectos/{proyecto_id}/ejecucion/detener")
    def detener_ejecucion(proyecto_id: str) -> Any:
        """Pide detener la ejecución entre pasos."""
        return _a_jsonable(servicio.detener_ejecucion(proyecto_id))

    @app.get("/api/proyectos/{proyecto_id}/programaciones")
    def listar_programaciones(proyecto_id: str) -> Any:
        """Programaciones del proyecto, su historial y el límite llano."""
        return _a_jsonable(servicio.listar_programaciones(proyecto_id))

    @app.put("/api/proyectos/{proyecto_id}/fuentes/{fuente_id}/ruta-vigilada")
    def declarar_ruta_vigilada(
        proyecto_id: str, fuente_id: str, entrada: RutaVigiladaEntrada
    ) -> Any:
        """Declara o quita la ruta vigilada de una fuente archivo (G1.1)."""
        try:
            return _a_jsonable(
                servicio.declarar_ruta_vigilada(proyecto_id, fuente_id, entrada.ruta)
            )
        except ValueError as error:
            return _error_llano(error, "No se ha podido guardar la ruta vigilada.")

    @app.post("/api/proyectos/{proyecto_id}/programaciones", status_code=201)
    def crear_programacion(proyecto_id: str, entrada: ProgramacionEntrada) -> Any:
        """Crea una programación activa con su próxima vez calculada."""
        try:
            datos = entrada.model_dump()
            if "destino" not in entrada.model_fields_set:
                datos.pop("destino", None)
            return _a_jsonable(servicio.crear_programacion(proyecto_id, datos))
        except ValueError as error:
            return _error_llano(error, "No se ha podido crear la programación.")

    @app.put("/api/proyectos/{proyecto_id}/programaciones/{programacion_id}")
    def editar_programacion(
        proyecto_id: str, programacion_id: str, entrada: ProgramacionEntrada
    ) -> Any:
        """Edita nombre u horario y recalcula la próxima vez."""
        try:
            datos = entrada.model_dump()
            if "destino" not in entrada.model_fields_set:
                datos.pop("destino", None)
            return _a_jsonable(
                servicio.editar_programacion(
                    proyecto_id, programacion_id, datos)
            )
        except ValueError as error:
            return _error_llano(error, "No se ha podido editar la programación.")

    @app.post("/api/proyectos/{proyecto_id}/programaciones/{programacion_id}/activar")
    def activar_programacion(
        proyecto_id: str, programacion_id: str, entrada: ActivarProgramacionEntrada
    ) -> Any:
        """Activa o pausa una programación."""
        try:
            return _a_jsonable(
                servicio.activar_programacion(proyecto_id, programacion_id, entrada.activa)
            )
        except ValueError as error:
            return _error_llano(error, "No se ha podido cambiar la programación.")

    @app.post("/api/proyectos/{proyecto_id}/programaciones/{programacion_id}/ejecutar-ahora")
    def ejecutar_programacion_ahora(proyecto_id: str, programacion_id: str) -> Any:
        """Prueba la programación ya, sin mover su próxima por horario."""
        try:
            return _a_jsonable(servicio.ejecutar_programacion_ahora(proyecto_id, programacion_id))
        except ValueError as error:
            return _error_llano(error, "No se ha podido probar la programación.")

    @app.delete("/api/proyectos/{proyecto_id}/programaciones/{programacion_id}")
    def borrar_programacion(proyecto_id: str, programacion_id: str) -> Any:
        """Borra una programación y su historial; el proyecto no se toca."""
        try:
            return _a_jsonable(servicio.borrar_programacion(proyecto_id, programacion_id))
        except ValueError as error:
            return _error_llano(error, "No se ha podido eliminar la programación.")

    @app.post("/api/proyectos/{proyecto_id}/resultados/liberar")
    def liberar_resultados(proyecto_id: str) -> Any:
        """Borra los resultados guardados conservando el registro."""
        return _a_jsonable(servicio.liberar_espacio_resultados(proyecto_id))

    @app.get("/api/proyectos/{proyecto_id}/nodos/{nodo_id}/vista-previa")
    def vista_previa(
        proyecto_id: str,
        nodo_id: str,
        limite: Annotated[int, Query(ge=1, le=10_000)] = 15,
        desde: Annotated[int, Query(ge=0)] = 0,
        buscar: str = "",
        solo_errores: bool = False,
        ordenar: str = "",
        direccion: str = "asc",
        columna_total: str = "",
        modo: str = "resultado",
        tamano_muestra: int = 1000,
    ) -> Any:
        """Panel del nodo: resultado guardado o muestra del tamaño pedido."""
        try:
            return _vista_previa_a_dict(
                servicio.vista_previa(
                    proyecto_id,
                    nodo_id,
                    limite,
                    desde,
                    buscar,
                    solo_errores,
                    ordenar,
                    direccion,
                    columna_total,
                    modo,
                    tamano_muestra=tamano_muestra,
                )
            )
        except ValueError as error:
            # El tamaño de muestra que no vale es 422; el resto de
            # errores del panel conserva su código de siempre (400, o
            # 404 si el nodo no existe) del manejador general.
            if "tamaño de muestra" in str(error):
                return _error_llano(error, "No se ha podido enseñar este paso.")
            raise

    @app.post("/api/proyectos/{proyecto_id}/nodos/previa-impacto")
    def previa_impacto(proyecto_id: str, entrada: PreviaImpactoEntrada) -> Any:
        """Previa etiquetada del impacto de un paso antes de guardarlo."""
        _rechazar_guardar_llave_transporte(
            "La vista previa de un paso",
            entrada.guardar_llave
            or _guardar_llave_marcada_transporte(
                entrada.parametros.get("guardar_llave")))
        try:
            return _a_jsonable(
                servicio.previa_impacto(
                    proyecto_id,
                    entrada.accion,
                    entrada.parametros,
                    entrada.entradas,
                    tamano_muestra=entrada.tamano_muestra,
                )
            )
        except ValueError as error:
            return _error_llano(error, "No se ha podido calcular la previa.")

    @app.post("/api/proyectos/{proyecto_id}/deducir-ejemplos")
    def deducir_ejemplos(proyecto_id: str, entrada: DeducirEjemplosEntrada) -> Any:
        return _a_jsonable(
            servicio.deducir_ejemplos(
                proyecto_id, entrada.entrada_nodo_id, entrada.ejemplos, entrada.nueva_columna
            )
        )

    @app.get("/api/proyectos/{proyecto_id}/salidas")
    def listar_salidas(proyecto_id: str) -> Any:
        return _a_jsonable(servicio.listar_salidas(proyecto_id))

    @app.get("/api/proyectos/{proyecto_id}/salidas/{salida_id}/informe-no-encajan")
    def informe_no_encajan_salida(proyecto_id: str, salida_id: str) -> Any:
        """Informe de valores que no encajan camino de la salida."""
        try:
            return _a_jsonable(servicio.informe_no_encajan_salida(proyecto_id, salida_id))
        except ValueError as error:
            return _error_llano(error, "No se ha podido revisar la salida.")

    @app.get("/api/proyectos/{proyecto_id}/salidas/{salida_id}")
    def resultado_salida(
        proyecto_id: str,
        salida_id: str,
        limite: Annotated[int, Query(ge=1, le=10_000)] = 100,
        desde: Annotated[int, Query(ge=0)] = 0,
        buscar: str = "",
        solo_errores: bool = False,
        ordenar: str = "",
        direccion: str = "asc",
        columna_total: str = "",
    ) -> Any:
        return _a_jsonable(
            servicio.resultado_salida(
                proyecto_id,
                salida_id,
                limite,
                desde,
                buscar,
                solo_errores,
                ordenar,
                direccion,
                columna_total,
            )
        )

    @app.get("/api/proyectos/{proyecto_id}/salidas/{salida_id}/descargar")
    def descargar_salida(
        proyecto_id: str,
        salida_id: str,
        formato: Annotated[
            str,
            Query(
                pattern="^(csv|xlsx|ods|json|xml|tsv|jsonl|yaml|html|sqlite|avro|parquet|feather|orc)$"
            ),
        ] = "csv",
        confirmar_antiguo: bool = False,
    ) -> Response:
        datos, nombre, mime = servicio.descargar_salida(
            proyecto_id, salida_id, formato, confirmar_antiguo=confirmar_antiguo
        )
        return _respuesta_archivo(datos, nombre, mime)

    @app.post("/api/proyectos/{proyecto_id}/salidas/{salida_id}/foto", status_code=201)
    def guardar_foto_salida(proyecto_id: str, salida_id: str, entrada: FotoEntrada) -> Any:
        """Guarda la foto congelada del resultado de una salida."""
        _rechazar_guardar_llave_transporte(
            "Guardar la foto de una salida", entrada.guardar_llave)
        try:
            return _a_jsonable(
                servicio.guardar_foto_salida(
                    proyecto_id,
                    salida_id,
                    entrada.nombre,
                    entrada.fecha_foto,
                    confirmar_antiguo=entrada.confirmar_antiguo,
                )
            )
        except ValueError as error:
            return _error_llano(error, "No se ha podido guardar la foto.")

    @app.post("/api/proyectos/{proyecto_id}/salidas/{salida_id}/exportar-bd/probar")
    def probar_exportacion_bd(proyecto_id: str, salida_id: str, entrada: BaseDatosEntrada) -> Any:
        return _a_jsonable(
            servicio.probar_exportacion_bd(proyecto_id, salida_id, entrada.model_dump())
        )

    @app.post("/api/proyectos/{proyecto_id}/salidas/{salida_id}/exportar-bd/previa")
    def previsualizar_exportacion_bd(
        proyecto_id: str, salida_id: str, entrada: ExportarBdEntrada
    ) -> Any:
        return _a_jsonable(
            servicio.previsualizar_exportacion_bd(proyecto_id, salida_id, entrada.model_dump())
        )

    @app.post("/api/proyectos/{proyecto_id}/salidas/{salida_id}/exportar-bd")
    def exportar_salida_bd(proyecto_id: str, salida_id: str, entrada: ExportarBdEntrada) -> Any:
        return _a_jsonable(
            servicio.exportar_salida_bd(proyecto_id, salida_id, entrada.model_dump())
        )

    # Banco de construcción de resultados (0.10.42): justo debajo de las
    # salidas en la etapa Salida. El banco construye y, solo si la
    # persona pulsa «Enviar a dashboard» (0.10.43), Informes presenta
    # la tarjeta vinculada a su pieza; sin redirección automática.
    @app.get("/api/proyectos/{proyecto_id}/banco")
    def obtener_banco(proyecto_id: str) -> Any:
        """Banco con piezas, cables, estados y salidas disponibles."""
        return _a_jsonable(servicio.obtener_banco(proyecto_id))

    @app.put("/api/proyectos/{proyecto_id}/banco")
    def guardar_banco(proyecto_id: str, entrada: BancoEntrada) -> Any:
        """Guarda el grafo del banco entero, validado en llano."""
        return _a_jsonable(servicio.guardar_banco(proyecto_id, entrada.piezas, entrada.cables))

    @app.post("/api/proyectos/{proyecto_id}/banco/desde-pregunta", status_code=201)
    def crear_desde_pregunta(proyecto_id: str, entrada: PreguntaBancoEntrada) -> Any:
        return _a_jsonable(
            servicio.crear_pieza_desde_pregunta(proyecto_id, entrada.pregunta_id, entrada.salida_id)
        )

    @app.post("/api/proyectos/{proyecto_id}/banco/ejecutar")
    def ejecutar_banco(proyecto_id: str, entrada: EjecutarBancoEntrada | None = None) -> Any:
        """Ejecuta todo el banco o hasta una pieza y sus ancestros."""
        hasta = entrada.hasta_pieza_id if entrada else None
        return _a_jsonable(servicio.ejecutar_banco(proyecto_id, hasta))

    @app.get("/api/proyectos/{proyecto_id}/banco/inspeccion")
    def inspeccionar_banco(
        proyecto_id: str,
        pieza_id: str | None = None,
        cable_id: str | None = None,
        limite: int = 50,
        desde: int = 0,
    ) -> Any:
        """«Datos que pasan aquí» de una pieza o un cable, paginado."""
        return _a_jsonable(
            servicio.inspeccionar_banco(
                proyecto_id,
                pieza_id=pieza_id,
                cable_id=cable_id,
                limite=limite,
                desde=desde,
            )
        )

    @app.post(
        "/api/proyectos/{proyecto_id}/banco/piezas/{pieza_id}/enviar-dashboard",
        status_code=201,
    )
    def enviar_pieza_dashboard(
        proyecto_id: str,
        pieza_id: str,
        entrada: EnviarDashboardEntrada | None = None,
    ) -> Any:
        """Envía el resultado apto de una pieza al dashboard.

        Una tarjeta por pieza: reenviar actualiza la suya. Responde
        con el aviso en llano y la tarjeta; no redirige a Informes.
        """
        return _a_jsonable(
            servicio.enviar_pieza_dashboard(
                proyecto_id, pieza_id, entrada.nombre if entrada else None
            )
        )

    @app.get("/api/proyectos/{proyecto_id}/banco/piezas/{pieza_id}/codigo-r")
    def codigo_r_banco(proyecto_id: str, pieza_id: str) -> Any:
        """Código R visible y copiable de una pieza."""
        return _a_jsonable(servicio.codigo_r_banco(proyecto_id, pieza_id))

    @app.post("/api/proyectos/{proyecto_id}/banco/componentes", status_code=201)
    def guardar_componente_banco(proyecto_id: str, entrada: ComponenteBancoEntrada) -> Any:
        """Guarda el trozo como componente propio reutilizable."""
        return _a_jsonable(
            servicio.guardar_componente_banco(proyecto_id, entrada.nombre, entrada.hasta_pieza_id)
        )

    @app.post("/api/proyectos/{proyecto_id}/banco/componentes/{componente_id}/insertar")
    def insertar_componente_banco(proyecto_id: str, componente_id: str) -> Any:
        """Inserta una copia del componente en el lienzo del banco."""
        return _a_jsonable(servicio.insertar_componente_banco(proyecto_id, componente_id))

    @app.delete("/api/proyectos/{proyecto_id}/banco/componentes/{componente_id}")
    def borrar_componente_banco(proyecto_id: str, componente_id: str) -> Any:
        """Quita un componente de la paleta del proyecto."""
        return _a_jsonable(servicio.borrar_componente_banco(proyecto_id, componente_id))

    @app.get("/api/proyectos/{proyecto_id}/informes/resumen")
    def resumen_informes(proyecto_id: str) -> Any:
        """Resumen ligero de informes para la sección de Salida."""
        return _a_jsonable(servicio.resumen_informes(proyecto_id))

    @app.get("/api/proyectos/{proyecto_id}/dashboard")
    def dashboard(proyecto_id: str,
                  sin_cifras: int = 0) -> Any:
        return _a_jsonable(servicio.dashboard(
            proyecto_id, sin_cifras=bool(sin_cifras)))

    @app.get("/api/proyectos/{proyecto_id}/dashboard/esqueleto")
    def esqueleto_dashboard(proyecto_id: str) -> Any:
        """Forma del panel guardado y filas, sin calcular (F8 G2)."""
        return _a_jsonable(servicio.esqueleto_dashboard(proyecto_id))

    @app.get("/api/proyectos/{proyecto_id}/dashboard/calidad")
    def calidad_proyecto_dashboard(proyecto_id: str) -> Any:
        """Propiedades del proyecto para Proyectos, sin paneles ni informes."""
        return _a_jsonable(servicio.calidad_proyecto_dashboard(proyecto_id))

    @app.post(
        "/api/proyectos/{proyecto_id}/dashboard/arranque", status_code=201
    )
    def crear_panel_arranque(
        proyecto_id: str, entrada: ArranqueDashboardEntrada | None = None
    ) -> Any:
        """Panel compuesto desde una salida final (arranque F2, D7)."""
        return _a_jsonable(
            servicio.crear_panel_arranque(
                proyecto_id, entrada.salida_id if entrada else None
            )
        )

    @app.post("/api/proyectos/{proyecto_id}/dashboard/recalcular")
    def recalcular_dashboard(
        proyecto_id: str, entrada: InteraccionDashboardEntrada
    ) -> Any:
        """Recalcula solo las piezas afectadas por la interacción (F3)."""
        return _a_jsonable(
            servicio.recalcular_interaccion_dashboard(
                proyecto_id, entrada.definicion, entrada.afectadas
            )
        )

    @app.post("/api/proyectos/{proyecto_id}/dashboard/detalle")
    def detalle_dashboard(
        proyecto_id: str, entrada: InteraccionDashboardEntrada
    ) -> Any:
        """Registros detrás de una cifra, con sus mismos filtros (F3)."""
        if not entrada.pieza_id:
            raise ValueError("Falta la pieza de la que bajar al detalle.")
        return _a_jsonable(
            servicio.detalle_interaccion_dashboard(
                proyecto_id,
                entrada.definicion,
                entrada.pieza_id,
                buscar=entrada.buscar,
                orden_columna=entrada.orden_columna,
                orden_direccion=entrada.orden_direccion,
                contexto=entrada.contexto,
            )
        )

    @app.put("/api/proyectos/{proyecto_id}/dashboard/cadencia-fuente")
    def guardar_cadencia_fuente(
        proyecto_id: str, entrada: CadenciaFuenteEntrada
    ) -> Any:
        """Declara/quita «espero datos nuevos cada N días» (F4 G3).

        Solo guarda la cadencia: no recarga fuentes ni ejecuta la
        transformación (eso es G4/D2, sin tocar Programar).
        """
        return _a_jsonable(
            servicio.guardar_cadencia_fuente(
                proyecto_id,
                entrada.salida_id,
                entrada.nombre_fuente,
                entrada.cadencia_dias,
            )
        )

    @app.post(
        "/api/proyectos/{proyecto_id}/dashboard/actualizar-ahora",
        status_code=202,
    )
    def actualizar_ahora(
        proyecto_id: str, entrada: ActualizarAhoraEntrada
    ) -> Any:
        """Trae datos nuevos de las conectadas y reejecuta (D2 A).

        En segundo plano, con estado consultable por fuente y
        Detener honesto. Las contraseñas de BD tecleadas solo
        viven en esta petición y en el hilo que conecta: no se
        guardan ni se devuelven; sin teclear se usa la llave ya
        guardada de la fuente si la tiene. Sin tocar Programar.
        """
        return _a_jsonable(
            servicio.iniciar_actualizacion(
                proyecto_id,
                entrada.salida_id,
                contrasenas=[
                    entrada_bd.model_dump()
                    for entrada_bd in entrada.contrasenas
                ],
                solo_recalcular=entrada.solo_recalcular,
                guardar_llave=entrada.guardar_llave,
            )
        )

    @app.get("/api/proyectos/{proyecto_id}/dashboard/actualizar-ahora")
    def estado_actualizar_ahora(proyecto_id: str) -> Any:
        """Estado por fuente de la actualización en curso o última."""
        return _a_jsonable(servicio.estado_actualizacion(proyecto_id))

    @app.post(
        "/api/proyectos/{proyecto_id}/dashboard/actualizar-ahora/detener"
    )
    def detener_actualizar_ahora(proyecto_id: str) -> Any:
        """Detiene entre fuentes o entre pasos, sin fingir éxito."""
        return _a_jsonable(servicio.detener_actualizacion(proyecto_id))

    @app.get("/api/proyectos/{proyecto_id}/dashboard/paneles")
    def listar_paneles_dashboard(proyecto_id: str) -> Any:
        return _a_jsonable(servicio.listar_paneles_dashboard(proyecto_id))

    @app.post("/api/proyectos/{proyecto_id}/dashboard/paneles", status_code=201)
    def crear_panel_dashboard(proyecto_id: str, entrada: PanelDashboardEntrada) -> Any:
        return _a_jsonable(
            servicio.crear_panel_dashboard(
                proyecto_id, entrada.nombre, entrada.plantilla, entrada.definicion
            )
        )

    @app.put("/api/proyectos/{proyecto_id}/dashboard/paneles/{panel_id}")
    def guardar_panel_dashboard(
        proyecto_id: str, panel_id: str, entrada: PanelDashboardEntrada
    ) -> Any:
        """Guardado de la composición del panel."""
        return _a_jsonable(
            servicio.guardar_panel_dashboard(
                proyecto_id, panel_id, entrada.nombre, entrada.definicion, entrada.motivo
            )
        )

    @app.delete(
        "/api/proyectos/{proyecto_id}/dashboard/paneles/{panel_id}", status_code=204
    )
    def borrar_panel_dashboard(proyecto_id: str, panel_id: str) -> Response:
        servicio.borrar_panel_dashboard(proyecto_id, panel_id)
        return Response(status_code=204)

    @app.post("/api/proyectos/{proyecto_id}/dashboard/paneles/{panel_id}/duplicar")
    def duplicar_panel_dashboard(proyecto_id: str, panel_id: str) -> Any:
        return _a_jsonable(servicio.duplicar_panel_dashboard(proyecto_id, panel_id))

    @app.post(
        "/api/proyectos/{proyecto_id}/dashboard/paneles/{panel_id}"
        "/piezas/{pieza_id}/duplicar"
    )
    def duplicar_pieza_dashboard(proyecto_id: str, panel_id: str, pieza_id: str) -> Any:
        return _a_jsonable(
            servicio.duplicar_pieza_dashboard(proyecto_id, panel_id, pieza_id)
        )

    @app.post("/api/proyectos/{proyecto_id}/dashboard/paneles/{panel_id}/copiar")
    def copiar_panel_dashboard(
        proyecto_id: str, panel_id: str, entrada: CopiarPanelEntrada
    ) -> Any:
        return _a_jsonable(
            servicio.copiar_panel_a_proyecto(
                proyecto_id, panel_id, entrada.proyecto_destino_id
            )
        )

    @app.get("/api/proyectos/{proyecto_id}/dashboard/paneles/{panel_id}/versiones")
    def versiones_panel_dashboard(proyecto_id: str, panel_id: str) -> Any:
        return _a_jsonable(servicio.versiones_panel_dashboard(proyecto_id, panel_id))

    @app.post(
        "/api/proyectos/{proyecto_id}/dashboard/paneles/{panel_id}"
        "/versiones/{version_id}/restaurar"
    )
    def restaurar_version_panel_dashboard(
        proyecto_id: str, panel_id: str, version_id: str
    ) -> Any:
        return _a_jsonable(
            servicio.restaurar_version_panel_dashboard(proyecto_id, panel_id, version_id)
        )

    # F4 G5 (D3 A): fotos históricas del panel. Listar/comparar solo
    # lee; guardar es la foto manual de hoy. La automática de cierre
    # se comprueba al abrir el Dashboard, al ejecutar y al
    # actualizar, sin ruta propia ni Programar. Sin ruta de edición
    # ni de restauración: la foto es inmutable.
    @app.get("/api/proyectos/{proyecto_id}/dashboard/paneles/{panel_id}/fotos")
    def listar_fotos_panel_dashboard(proyecto_id: str, panel_id: str) -> Any:
        return _a_jsonable(servicio.listar_fotos_panel(proyecto_id, panel_id))

    @app.post(
        "/api/proyectos/{proyecto_id}/dashboard/paneles/{panel_id}/fotos",
        status_code=201,
    )
    def guardar_foto_panel_dashboard(proyecto_id: str, panel_id: str) -> Any:
        return _a_jsonable(servicio.guardar_foto_panel(proyecto_id, panel_id))

    @app.get(
        "/api/proyectos/{proyecto_id}/dashboard/paneles/{panel_id}"
        "/fotos/{foto_id}/comparar"
    )
    def comparar_foto_panel_dashboard(
        proyecto_id: str, panel_id: str, foto_id: str
    ) -> Any:
        return _a_jsonable(
            servicio.comparar_foto_panel(proyecto_id, panel_id, foto_id)
        )

    # F6 G1-G5 (D1 solo fijo, D2 cuatro familias, visual A+B):
    # reglas de aviso guardadas con su frase llana, propuesta,
    # vista previa, evaluación sin ruido con episodios en
    # momentos perezosos D3 y el contexto que lee el editor
    # flotante «Avisarme cuando…» y el centro B con su chip.
    # Sin correo y sin tocar Programar.
    @app.get("/api/proyectos/{proyecto_id}/dashboard/avisos/reglas")
    def listar_reglas_aviso(proyecto_id: str) -> Any:
        return _a_jsonable(servicio.listar_reglas_aviso(proyecto_id))

    @app.post(
        "/api/proyectos/{proyecto_id}/dashboard/avisos/reglas",
        status_code=201,
    )
    def crear_regla_aviso(
        proyecto_id: str, entrada: ReglaAvisoEntrada
    ) -> Any:
        return _a_jsonable(
            servicio.crear_regla_aviso(
                proyecto_id, entrada.regla, entrada.confirmar_duplicada))

    @app.get(
        "/api/proyectos/{proyecto_id}/dashboard/avisos/reglas/{regla_id}")
    def obtener_regla_aviso(proyecto_id: str, regla_id: str) -> Any:
        return _a_jsonable(
            servicio.obtener_regla_aviso(proyecto_id, regla_id))

    @app.put(
        "/api/proyectos/{proyecto_id}/dashboard/avisos/reglas/{regla_id}")
    def editar_regla_aviso(
        proyecto_id: str, regla_id: str, entrada: ReglaAvisoEntrada
    ) -> Any:
        return _a_jsonable(
            servicio.editar_regla_aviso(
                proyecto_id, regla_id, entrada.regla,
                entrada.confirmar_duplicada))

    @app.delete(
        "/api/proyectos/{proyecto_id}/dashboard/avisos/reglas/{regla_id}")
    def borrar_regla_aviso(
        proyecto_id: str, regla_id: str, confirmar: bool = False
    ) -> Any:
        return _a_jsonable(
            servicio.borrar_regla_aviso(proyecto_id, regla_id, confirmar))

    @app.post(
        "/api/proyectos/{proyecto_id}/dashboard/avisos/reglas/{regla_id}"
        "/pausar")
    def pausar_regla_aviso(proyecto_id: str, regla_id: str) -> Any:
        return _a_jsonable(
            servicio.cambiar_estado_regla_aviso(
                proyecto_id, regla_id, "pausada"))

    @app.post(
        "/api/proyectos/{proyecto_id}/dashboard/avisos/reglas/{regla_id}"
        "/reactivar")
    def reactivar_regla_aviso(proyecto_id: str, regla_id: str) -> Any:
        return _a_jsonable(
            servicio.cambiar_estado_regla_aviso(
                proyecto_id, regla_id, "activa"))

    @app.get("/api/proyectos/{proyecto_id}/dashboard/avisos/episodios")
    def listar_episodios_aviso(
        proyecto_id: str, incluir_resueltos: bool = True,
        regla_id: str | None = None,
    ) -> Any:
        """Episodios guardados: la verdad que presentará el centro."""
        return _a_jsonable(servicio.listar_episodios_aviso(
            proyecto_id, incluir_resueltos, regla_id))

    # F6 G4+G5 (visual B + chip, D6/D7/D8): centro de avisos con
    # tarjetas semáforo, visto/posponer/deshacer sobre el episodio,
    # ver-en-panel con el recorte fijo reaplicado y declarado,
    # resumen diario de lo menor y silencio del proyecto. Sin
    # histórico (G6), sin correo y sin tocar Programar.
    @app.get("/api/proyectos/{proyecto_id}/dashboard/avisos/centro")
    def centro_avisos(proyecto_id: str) -> Any:
        """Chip y centro desde los episodios guardados; solo lee."""
        return _a_jsonable(servicio.centro_avisos(proyecto_id))

    @app.get("/api/proyectos/{proyecto_id}/dashboard/avisos/historico")
    def historico_avisos(
        proyecto_id: str, filtro: str = "todos",
    ) -> Any:
        """Histórico y registro de avisos con retención (F6 G6).

        Al listar purga lo caducado de 13 meses y lo declara;
        lo abierto nunca se purga. Sin personales ni histórico
        de otro proyecto.
        """
        return _a_jsonable(
            servicio.historico_avisos(proyecto_id, filtro))

    @app.put("/api/proyectos/{proyecto_id}/dashboard/avisos/silencio")
    def guardar_silencio_aviso(
        proyecto_id: str, entrada: PropuestaAvisoEntrada,
    ) -> Any:
        """Silencio del proyecto: ordena el chip, no esconde (G5)."""
        return _a_jsonable(servicio.guardar_silencio_aviso(
            proyecto_id, entrada.datos.get("silencio")))

    @app.post(
        "/api/proyectos/{proyecto_id}/dashboard/avisos/resumen"
        "/{resumen_id}/visto")
    def marcar_visto_resumen_aviso(
        proyecto_id: str, resumen_id: str,
    ) -> Any:
        """Resumen leído: sale del chip y no reavisa (G5-11)."""
        return _a_jsonable(servicio.marcar_visto_resumen_aviso(
            proyecto_id, resumen_id))

    @app.post(
        "/api/proyectos/{proyecto_id}/dashboard/avisos/episodios"
        "/{episodio_id}/visto")
    def marcar_visto_aviso(proyecto_id: str, episodio_id: str) -> Any:
        return _a_jsonable(
            servicio.marcar_visto_aviso(proyecto_id, episodio_id))

    @app.post(
        "/api/proyectos/{proyecto_id}/dashboard/avisos/episodios"
        "/{episodio_id}/posponer")
    def posponer_aviso(
        proyecto_id: str, episodio_id: str,
        entrada: PropuestaAvisoEntrada,
    ) -> Any:
        return _a_jsonable(servicio.posponer_aviso(
            proyecto_id, episodio_id,
            str(entrada.datos.get("hasta") or "")))

    @app.post(
        "/api/proyectos/{proyecto_id}/dashboard/avisos/episodios"
        "/{episodio_id}/deshacer-presentacion")
    def deshacer_presentacion_aviso(
        proyecto_id: str, episodio_id: str,
    ) -> Any:
        return _a_jsonable(servicio.deshacer_presentacion_aviso(
            proyecto_id, episodio_id))

    @app.post(
        "/api/proyectos/{proyecto_id}/dashboard/avisos/episodios"
        "/{episodio_id}/ver-en-panel")
    def ver_en_panel_aviso(proyecto_id: str, episodio_id: str) -> Any:
        return _a_jsonable(
            servicio.ver_en_panel_aviso(proyecto_id, episodio_id))

    @app.post("/api/proyectos/{proyecto_id}/dashboard/avisos/evaluar")
    def evaluar_avisos(proyecto_id: str) -> Any:
        """Pasada perezosa declarada (la del centro al abrir, G4).

        No ejecuta ni recarga nada: lee el resultado guardado y
        fecha cada comprobación con su hora real.
        """
        return _a_jsonable(servicio.evaluar_avisos_dashboard(
            proyecto_id, "al abrir el centro de avisos"))

    @app.post(
        "/api/proyectos/{proyecto_id}/dashboard/avisos/contexto-editor")
    def contexto_editor_aviso(
        proyecto_id: str, entrada: PropuestaAvisoEntrada
    ) -> Any:
        """Columnas, fuentes y reglas de esta cifra para el editor A.

        Solo lee: no crea reglas ni episodios.
        """
        return _a_jsonable(
            servicio.contexto_editor_aviso(proyecto_id, entrada.datos))

    @app.post(
        "/api/proyectos/{proyecto_id}/dashboard/avisos"
        "/deshacer-borrado")
    def deshacer_borrado_aviso(
        proyecto_id: str, entrada: PropuestaAvisoEntrada
    ) -> Any:
        """Deshace el último borrado de aviso y lo reevalúa."""
        return _a_jsonable(servicio.deshacer_borrado_regla_aviso(
            proyecto_id, str(entrada.datos.get("token") or "")))

    @app.post("/api/proyectos/{proyecto_id}/dashboard/avisos/propuesta")
    def propuesta_aviso(
        proyecto_id: str, entrada: PropuestaAvisoEntrada
    ) -> Any:
        """Propuesta con cuentas; pedirla no crea ni modifica reglas."""
        return _a_jsonable(
            servicio.propuesta_umbral_aviso(proyecto_id, entrada.datos))

    @app.post("/api/proyectos/{proyecto_id}/dashboard/avisos/vista-previa")
    def vista_previa_aviso(
        proyecto_id: str, entrada: VistaPreviaAvisoEntrada
    ) -> Any:
        """Saltaría o no con los datos de hoy; no crea episodio."""
        return _a_jsonable(
            servicio.vista_previa_regla_aviso(
                proyecto_id, entrada.regla, entrada.regla_id))

    # F7 G1 (D1 A): marca persistente de personales por proyecto
    # y nombre de columna normalizado. Sin pantalla nueva (el
    # asistente es G6): se juzga por API, foto y artefactos. La
    # marca manda sobre la deteccion F5 en los dos sentidos; en
    # servidor cada cuenta tiene su base, asi que marca ajena no
    # se lista ni se lee.
    @app.get(
        "/api/proyectos/{proyecto_id}/dashboard/personales/marcas")
    def listar_marcas_personales(proyecto_id: str) -> Any:
        """Marcas confirmadas y propuesta por columna, sin valores."""
        return _a_jsonable(
            servicio.listar_marcas_personales(proyecto_id))

    @app.post(
        "/api/proyectos/{proyecto_id}/dashboard/personales/marcas"
        "/confirmar")
    def confirmar_marcas_personales(
        proyecto_id: str, entrada: MarcasPersonalesEntrada,
    ) -> Any:
        """Confirma el lote entero o no guarda nada."""
        return _a_jsonable(
            servicio.confirmar_marcas_personales(
                proyecto_id, entrada.model_dump()))

    @app.put(
        "/api/proyectos/{proyecto_id}/dashboard/personales/marcas")
    def cambiar_marca_personal(
        proyecto_id: str, entrada: MarcaPersonalEntrada,
    ) -> Any:
        """Cambia una marca; destapar exige confirmacion expresa."""
        return _a_jsonable(
            servicio.cambiar_marca_personal(
                proyecto_id, entrada.model_dump()))

    # F7 G6 (D9 A, visual B+A): asistente de proteccion la
    # primera vez que se abre el Dashboard del proyecto,
    # saltable y repetible desde Ajustes, y estado real para
    # las tarjetas. Sin valores personales en el payload.
    @app.get("/api/proyectos/{proyecto_id}/proteccion")
    def estado_proteccion_proyecto(proyecto_id: str) -> Any:
        """Asistente, personales y llaves del proyecto, sin valores."""
        return _a_jsonable(
            servicio.estado_proteccion_proyecto(proyecto_id))

    @app.post("/api/proyectos/{proyecto_id}/proteccion/asistente")
    def guardar_asistente_proteccion(
        proyecto_id: str, entrada: AsistenteProteccionEntrada,
    ) -> Any:
        """Terminado o saltado, con pasos saltados declarados."""
        return _a_jsonable(
            servicio.guardar_asistente_proteccion(
                proyecto_id, entrada.model_dump()))

    # F8 G5 correccion 2 (P4): minimizar/terminar la visita
    # guiada se recuerda por proyecto (patron F7 D9, otra pieza);
    # el payload del Dashboard declara si ya se vio.
    @app.post("/api/proyectos/{proyecto_id}/dashboard/guia")
    def registrar_guia_proyecto(
        proyecto_id: str, entrada: GuiaProyectoEntrada,
    ) -> Any:
        """Minimizada o terminada, una fila por proyecto."""
        return _a_jsonable(
            servicio.registrar_guia_proyecto(
                proyecto_id, entrada.model_dump()))

    # F5 G1 (D1/D2/D7 recomendadas): foto de exportación, la
    # verdad congelada del panel tal como se ve. Solo compone y
    # devuelve el payload: sin archivo todavía (G2-G5),
    # sin registrar (solo la exportación completada registra,
    # G6/D8) y sin enlaces (archivo local).
    @app.post(
        "/api/proyectos/{proyecto_id}/dashboard/paneles/{panel_id}"
        "/foto-exportacion"
    )
    def foto_exportacion_dashboard(
        proyecto_id: str, panel_id: str,
        entrada: FotoExportacionEntrada | None = None,
    ) -> Any:
        """Compone la foto de exportación; no ejecuta ni recarga."""
        entrada = entrada or FotoExportacionEntrada()
        _rechazar_guardar_llave_transporte(
            "Exportar", entrada.guardar_llave,
            cierre="No se ha exportado ni guardado nada.")
        try:
            return _a_jsonable(
                servicio.componer_foto_exportacion(
                    proyecto_id,
                    panel_id,
                    definicion=entrada.definicion,
                    confirmar_datos_viejos=(
                        entrada.confirmar_datos_viejos),
                    incluir_personales=entrada.incluir_personales,
                    foto_comparada_id=entrada.foto_comparada_id,
                    niveles_mapa=entrada.niveles_mapa,
                )
            )
        except ValueError as error:
            return _error_llano(
                error, "No se ha podido componer la foto de "
                "exportación.")

    # F5 G2-G5 (ventana A + PDF + PNG + HTML + Datos CSV/Excel D3):
    # preparar declara qué incluye sin entregar documento;
    # exportar-pdf/png/html/datos componen la
    # foto G1 con las confirmaciones y devuelven el archivo
    # local compartido y registran la exportación completada
    # en la actividad del proyecto (G6/D8), sin valores
    # personales. Sin enlaces: nadie se conecta.
    @app.post(
        "/api/proyectos/{proyecto_id}/dashboard/paneles/{panel_id}"
        "/preparar-exportacion"
    )
    def preparar_exportacion_dashboard(
        proyecto_id: str, panel_id: str,
        entrada: FotoExportacionEntrada | None = None,
    ) -> Any:
        """Declara qué incluiría la exportación; no exporta nada."""
        entrada = entrada or FotoExportacionEntrada()
        _rechazar_guardar_llave_transporte(
            "Exportar", entrada.guardar_llave,
            cierre="No se ha exportado ni guardado nada.")
        try:
            return _a_jsonable(
                servicio.preparar_exportacion_panel(
                    proyecto_id,
                    panel_id,
                    definicion=entrada.definicion,
                    foto_comparada_id=entrada.foto_comparada_id,
                    niveles_mapa=entrada.niveles_mapa,
                    incluir_personales=entrada.incluir_personales,
                )
            )
        except ValueError as error:
            return _error_llano(
                error, "No se ha podido preparar la exportación.")

    # Corrección QA 0.11.155 P2/P3: el nombre previsto lo compone
    # el servidor con el mismo camino que el real (proyecto y
    # título tapados, prefijo siempre con marcador), para que la
    # ventana enseñe el nombre fiel antes de exportar. No
    # registra ni entrega archivo.
    @app.post(
        "/api/proyectos/{proyecto_id}/dashboard/paneles/{panel_id}"
        "/nombre-previsto-exportacion"
    )
    def nombre_previsto_exportacion_dashboard(
        proyecto_id: str, panel_id: str,
        entrada: NombrePrevistoExportacionEntrada | None = None,
    ) -> Any:
        """Nombre que llevará el archivo compartido, fiel al real."""
        entrada = entrada or NombrePrevistoExportacionEntrada()
        _rechazar_guardar_llave_transporte(
            "Exportar", entrada.guardar_llave,
            cierre="No se ha exportado ni guardado nada.")
        try:
            return _a_jsonable(
                servicio.nombre_previsto_exportacion_panel(
                    proyecto_id,
                    panel_id,
                    definicion=entrada.definicion,
                    titulo=entrada.titulo,
                    formato=entrada.formato,
                    incluir_personales=entrada.incluir_personales,
                    foto_comparada_id=entrada.foto_comparada_id,
                    niveles_mapa=entrada.niveles_mapa,
                )
            )
        except ValueError as error:
            return _error_llano(
                error, "No se ha podido componer el nombre "
                "previsto del archivo.")

    @app.post(
        "/api/proyectos/{proyecto_id}/dashboard/paneles/{panel_id}"
        "/exportar-pdf"
    )
    async def exportar_pdf_dashboard(
        proyecto_id: str, panel_id: str, peticion: Request,
        entrada: ExportarPdfEntrada | None = None,
    ) -> Any:
        """Genera el PDF resumen + anexo desde la foto G1.

        Cancelar durante la generación no registra la línea D8
        ni entrega archivo (puerta de desconexión, P13).
        """
        from etlmaster.aplicacion import ExportacionCanceladaError

        entrada = entrada or ExportarPdfEntrada()
        _rechazar_guardar_llave_transporte(
            "Exportar", entrada.guardar_llave,
            cierre="No se ha exportado ni guardado nada.")
        try:
            datos, nombre, mime = \
                await _exportar_con_puerta_cancelacion(
                    peticion,
                    lambda cancelado: servicio.exportar_panel_pdf(
                        proyecto_id,
                        panel_id,
                        definicion=entrada.definicion,
                        titulo=entrada.titulo,
                        confirmar_datos_viejos=(
                            entrada.confirmar_datos_viejos),
                        incluir_personales=(
                            entrada.incluir_personales),
                        foto_comparada_id=(
                            entrada.foto_comparada_id),
                        niveles_mapa=entrada.niveles_mapa,
                        imagenes=[imagen.model_dump()
                                  for imagen in entrada.imagenes],
                        cancelado=cancelado,
                    ))
        except ExportacionCanceladaError as error:
            return _error_cancelada(error)
        except ValueError as error:
            return _error_llano(
                error, "No se ha podido generar el PDF.")
        return _respuesta_archivo(datos, nombre, mime)

    @app.post(
        "/api/proyectos/{proyecto_id}/dashboard/paneles/{panel_id}"
        "/exportar-png"
    )
    async def exportar_png_dashboard(
        proyecto_id: str, panel_id: str, peticion: Request,
        entrada: ExportarDocumentoEntrada | None = None,
    ) -> Any:
        """Genera la imagen PNG documento en claro desde la foto G1.

        Cancelar durante la generación no registra la línea D8
        ni entrega archivo (puerta de desconexión, P13).
        """
        from etlmaster.aplicacion import ExportacionCanceladaError

        entrada = entrada or ExportarDocumentoEntrada()
        _rechazar_guardar_llave_transporte(
            "Exportar", entrada.guardar_llave,
            cierre="No se ha exportado ni guardado nada.")
        try:
            datos, nombre, mime = \
                await _exportar_con_puerta_cancelacion(
                    peticion,
                    lambda cancelado: servicio.exportar_panel_png(
                        proyecto_id,
                        panel_id,
                        definicion=entrada.definicion,
                        titulo=entrada.titulo,
                        confirmar_datos_viejos=(
                            entrada.confirmar_datos_viejos),
                        incluir_personales=(
                            entrada.incluir_personales),
                        foto_comparada_id=(
                            entrada.foto_comparada_id),
                        niveles_mapa=entrada.niveles_mapa,
                        imagenes=[imagen.model_dump()
                                  for imagen in entrada.imagenes],
                        cancelado=cancelado,
                    ))
        except ExportacionCanceladaError as error:
            return _error_cancelada(error)
        except ValueError as error:
            return _error_llano(
                error, "No se ha podido generar la imagen PNG.")
        return _respuesta_archivo(datos, nombre, mime)

    @app.post(
        "/api/proyectos/{proyecto_id}/dashboard/paneles/{panel_id}"
        "/exportar-html"
    )
    async def exportar_html_dashboard(
        proyecto_id: str, panel_id: str, peticion: Request,
        entrada: ExportarDocumentoEntrada | None = None,
    ) -> Any:
        """Genera el HTML congelado autónomo desde la foto G1.

        Cancelar durante la generación no registra la línea D8
        ni entrega archivo (puerta de desconexión, P13).
        """
        from etlmaster.aplicacion import ExportacionCanceladaError

        entrada = entrada or ExportarDocumentoEntrada()
        _rechazar_guardar_llave_transporte(
            "Exportar", entrada.guardar_llave,
            cierre="No se ha exportado ni guardado nada.")
        try:
            datos, nombre, mime = \
                await _exportar_con_puerta_cancelacion(
                    peticion,
                    lambda cancelado: servicio.exportar_panel_html(
                        proyecto_id,
                        panel_id,
                        definicion=entrada.definicion,
                        titulo=entrada.titulo,
                        confirmar_datos_viejos=(
                            entrada.confirmar_datos_viejos),
                        incluir_personales=(
                            entrada.incluir_personales),
                        foto_comparada_id=(
                            entrada.foto_comparada_id),
                        niveles_mapa=entrada.niveles_mapa,
                        imagenes=[imagen.model_dump()
                                  for imagen in entrada.imagenes],
                        cancelado=cancelado,
                    ))
        except ExportacionCanceladaError as error:
            return _error_cancelada(error)
        except ValueError as error:
            return _error_llano(
                error, "No se ha podido generar el HTML.")
        return _respuesta_archivo(datos, nombre, mime)

    @app.post(
        "/api/proyectos/{proyecto_id}/dashboard/paneles/{panel_id}"
        "/exportar-datos"
    )
    async def exportar_datos_dashboard(
        proyecto_id: str, panel_id: str, peticion: Request,
        entrada: ExportarDatosEntrada | None = None,
    ) -> Any:
        """Genera el CSV/Excel del detalle completo filtrado (G5).

        Cancelar durante la generación no registra la línea D8
        ni entrega archivo (puerta de desconexión, P13).
        """
        from etlmaster.aplicacion import ExportacionCanceladaError

        entrada = entrada or ExportarDatosEntrada()
        _rechazar_guardar_llave_transporte(
            "Exportar", entrada.guardar_llave,
            cierre="No se ha exportado ni guardado nada.")
        try:
            datos, nombre, mime = \
                await _exportar_con_puerta_cancelacion(
                    peticion,
                    lambda cancelado: servicio.exportar_panel_datos(
                        proyecto_id,
                        panel_id,
                        formato_datos=entrada.formato_datos,
                        definicion=entrada.definicion,
                        titulo=entrada.titulo,
                        confirmar_datos_viejos=(
                            entrada.confirmar_datos_viejos),
                        incluir_personales=(
                            entrada.incluir_personales),
                        foto_comparada_id=(
                            entrada.foto_comparada_id),
                        niveles_mapa=entrada.niveles_mapa,
                        cancelado=cancelado,
                    ))
        except ExportacionCanceladaError as error:
            return _error_cancelada(error)
        except ValueError as error:
            return _error_llano(
                error, "No se han podido generar los datos.")
        return _respuesta_archivo(datos, nombre, mime)

    @app.post("/api/proyectos/{proyecto_id}/guardar-cierre")
    def guardar_cierre(proyecto_id: str) -> Any:
        """«Guardar y cerrar» de Informes: cierre registrado con hora."""
        return _a_jsonable(servicio.guardar_cierre(proyecto_id))

    @app.post("/api/proyectos/{proyecto_id}/informes", status_code=201)
    def crear_informe(proyecto_id: str, entrada: InformeEntrada) -> Any:
        return _a_jsonable(
            servicio.crear_informe(
                proyecto_id,
                entrada.nombre,
                entrada.salida_id or "",
                entrada.agrupar,
                entrada.medida,
                entrada.campo_medida,
                entrada.tipo,
                entrada.campo_base,
            )
        )

    @app.put("/api/proyectos/{proyecto_id}/informes/{informe_id}")
    def editar_informe(proyecto_id: str, informe_id: str, entrada: InformeEntrada) -> Any:
        return _a_jsonable(
            servicio.editar_informe(
                proyecto_id,
                informe_id,
                entrada.nombre,
                entrada.salida_id or "",
                entrada.agrupar,
                entrada.medida,
                entrada.campo_medida,
                entrada.tipo,
                entrada.campo_base,
            )
        )

    @app.delete("/api/proyectos/{proyecto_id}/informes/{informe_id}", status_code=204)
    def borrar_informe(proyecto_id: str, informe_id: str) -> Response:
        servicio.borrar_informe(proyecto_id, informe_id)
        return Response(status_code=204)

    @app.post("/api/proyectos/{proyecto_id}/informes/{informe_id}/exportar-copia")
    def exportar_copia(proyecto_id: str, informe_id: str, entrada: CopiaEntrada) -> Response:
        _rechazar_guardar_llave_transporte(
            "Exportar una copia", entrada.guardar_llave,
            cierre="No se ha exportado ni guardado nada.")
        datos, nombre, mime = servicio.exportar_copia_informe(
            proyecto_id,
            informe_id,
            entrada.formato,
            confirmar_antiguo=entrada.confirmar_antiguo,
        )
        return _respuesta_archivo(datos, nombre, mime)

    @app.post("/api/proyectos/{proyecto_id}/informes/{informe_id}/exportar-copia-bd/probar")
    def probar_copia_informe_bd(
        proyecto_id: str, informe_id: str, entrada: BaseDatosEntrada
    ) -> Any:
        return _a_jsonable(
            servicio.probar_copia_informe_bd(proyecto_id, informe_id, entrada.model_dump())
        )

    @app.post("/api/proyectos/{proyecto_id}/informes/{informe_id}/exportar-copia-bd")
    def exportar_copia_informe_bd(
        proyecto_id: str, informe_id: str, entrada: ExportarBdEntrada
    ) -> Any:
        return _a_jsonable(
            servicio.exportar_copia_informe_bd(proyecto_id, informe_id, entrada.model_dump())
        )

    @app.get("/api/r/estado")
    def estado_r() -> Any:
        return _a_jsonable(servicio.estado_r())

    @app.post("/api/r/paquetes")
    def instalar_paquetes_r(entrada: InstalarREntrada) -> Any:
        return _a_jsonable(servicio.instalar_paquetes_r(entrada.consentimiento))

    @app.get("/api/parquet/estado")
    def estado_parquet() -> Any:
        return _a_jsonable(servicio.estado_parquet())

    @app.post("/api/parquet/instalar")
    def instalar_parquet(entrada: InstalarREntrada) -> Any:
        # Como R: arranca en segundo plano y responde al instante con
        # el progreso; la descarga tarda y la interfaz la va contando.
        return _a_jsonable(servicio.iniciar_instalacion_parquet(entrada.consentimiento))

    @app.get("/api/parquet/instalacion")
    def progreso_instalacion_parquet() -> Any:
        return _a_jsonable(servicio.progreso_instalacion_parquet())

    return app
