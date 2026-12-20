"""Persistencia con SQLAlchemy Core: tablas normalizadas, sin JSON único.

El flujo vive en tablas de nodos y conexiones; JSON solo guarda lo que es
un valor compuesto por naturaleza: parámetros de un nodo, esquema de una
salida, columnas de una fuente y datos de una fila cargada o de una copia
congelada. Las fechas se guardan como texto ISO en UTC y vuelven como
``datetime`` conscientes de zona. SQLite es el almacén por defecto y
Postgres entra por la misma URL de SQLAlchemy, sin cambiar código.

Las claves foráneas borran en cascada: borrar un proyecto borra todo lo
suyo en una transacción, borrar una fuente borra sus cargas, sus filas y
su nodo del lienzo, y borrar una salida o un informe conserva el
registro de sus copias congeladas (fecha y destino) en el proyecto.

``guardar_flujo`` y ``guardar_salidas`` sustituyen el conjunto de forma
atómica pero actualizando en sitio las filas que siguen existiendo: así,
guardar el flujo no rompe las salidas ni guardar las salidas borra los
informes que cuelgan de una salida que continúa.
"""

import contextlib
import errno
import json
import math
import shutil
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import (
    Column,
    Float,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    String,
    Text,
    create_engine,
    delete,
    event,
    func,
    insert,
    select,
    text,
    update,
)
from sqlalchemy import Table as TablaSql
from sqlalchemy.engine import Engine
from sqlalchemy.pool import StaticPool

from etlmaster.dominio import (
    CableBanco,
    Carga,
    Columna,
    ComponenteBanco,
    Conexion,
    CopiaInforme,
    DestinoCarpeta,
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
)
from etlmaster.programacion import MAX_HORAS_DIA, Horario
from etlmaster.registro import detalle_registro_de_json

MENSAJE_SIN_ESPACIO = (
    "No hay espacio suficiente en el disco para guardar esto. "
    "Libera espacio en el disco y vuelve a intentarlo; "
    "lo que ya tenías guardado no se ha tocado."
)


class ErrorEspacioDisco(ValueError):
    """El disco o la base de datos se quedó sin espacio al guardar.

    Es un ``ValueError`` para que cualquier capa que ya traduce errores
    de negocio a texto llano lo enseñe tal cual, sin traza técnica.
    """


def es_error_espacio(error: BaseException) -> bool:
    """Dice si un fallo es por falta de espacio en disco o en la BD.

    Cubre SQLite («database or disk is full»), Postgres («No space
    left on device», SQLSTATE 53100) y el ``OSError`` ENOSPC del
    sistema, también envueltos por SQLAlchemy en ``orig``/``__cause__``.

    Args:
        error: excepción tal cual llegó.

    Returns:
        ``True`` si la causa es falta de espacio.
    """
    vistos: set[int] = set()
    actual: BaseException | None = error
    while actual is not None and id(actual) not in vistos:
        vistos.add(id(actual))
        if isinstance(actual, OSError) and actual.errno == errno.ENOSPC:
            return True
        if getattr(actual, "sqlstate", None) == "53100" or (
            getattr(actual, "pgcode", None) == "53100"
        ):
            return True
        texto = str(actual).lower()
        if (
            "database or disk is full" in texto
            or "no space left on device" in texto
            or "disk full" in texto
            or "could not extend file" in texto
        ):
            return True
        siguiente = getattr(actual, "orig", None) or actual.__cause__ or actual.__context__
        actual = siguiente if isinstance(siguiente, BaseException) else None
    return False


@contextlib.contextmanager
def _sin_espacio_en_llano() -> Iterator[None]:
    """Traduce un fallo por disco lleno a ``ErrorEspacioDisco`` llano.

    La transacción que envuelve ya hizo rollback al salir la excepción:
    lo guardado antes queda intacto y el proyecto se puede abrir.
    """
    try:
        yield
    except ErrorEspacioDisco:
        raise
    except Exception as error:
        if es_error_espacio(error):
            raise ErrorEspacioDisco(MENSAJE_SIN_ESPACIO) from None
        raise


metadatos = MetaData()

tabla_proyectos = TablaSql(
    "proyectos",
    metadatos,
    Column("id", String, primary_key=True),
    Column("nombre", String, nullable=False),
    Column("creado_en", String, nullable=False),
    Column("descripcion", Text, nullable=False, server_default=""),
    Column("archivado", Integer, nullable=False, server_default="0"),
    Column("eliminado_en", String, nullable=True),
)

tabla_fuentes = TablaSql(
    "fuentes",
    metadatos,
    Column("id", String, primary_key=True),
    Column(
        "proyecto_id",
        String,
        ForeignKey("proyectos.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    ),
    Column("nombre", String, nullable=False),
    Column("tipo_archivo", String, nullable=False),
    Column("huella_sha256", String, nullable=False),
    Column("columnas_json", Text, nullable=False),
    Column("creado_en", String, nullable=False),
    Column("origen", String, nullable=False, server_default="archivo"),
    Column("identidad", String, nullable=False, server_default=""),
    Column("detalle_json", Text, nullable=False, server_default="{}"),
)

tabla_cargas = TablaSql(
    "cargas",
    metadatos,
    Column("id", String, primary_key=True),
    Column(
        "fuente_id",
        String,
        ForeignKey("fuentes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    ),
    Column("fecha", String, nullable=False),
    Column("num_filas", Integer, nullable=False),
    Column("aviso_total", Integer, nullable=False),
    # Orden de llegada: el historial se conserva y la última carga es la de
    # mayor orden, aunque dos cargas compartan fecha.
    Column("orden", Integer, nullable=False),
    # Nombres de columna con los que llegó esta carga (0.11.12): el
    # historial se lee con su propio orden aunque la fuente se recargue
    # reordenada, y las filas se guardan como lista sin repetir nombres.
    # NULL en cargas anteriores a la migración 0014.
    Column("columnas_json", String, nullable=True),
)

tabla_filas_cargadas = TablaSql(
    "filas_cargadas",
    metadatos,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column(
        "carga_id",
        String,
        ForeignKey("cargas.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    ),
    Column("orden", Integer, nullable=False),
    Column("datos_json", Text, nullable=False),
)

tabla_nodos = TablaSql(
    "nodos",
    metadatos,
    Column("id", String, primary_key=True),
    Column(
        "proyecto_id",
        String,
        ForeignKey("proyectos.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    ),
    Column("tipo", String, nullable=False),
    Column("accion", String, nullable=True),
    Column(
        "fuente_id",
        String,
        ForeignKey("fuentes.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    ),
    Column("nombre", String, nullable=False),
    # 0.10.40: si la persona puso el nombre o es el «Salida N» por
    # defecto (entonces la salida se presenta con su origen).
    Column("nombre_propio", Integer, nullable=False, server_default="0"),
    Column("parametros_json", Text, nullable=False),
    Column("x", Float, nullable=False),
    Column("y", Float, nullable=False),
    Column("orden", Integer, nullable=False),
    Column(
        "padre_id",
        String,
        ForeignKey("nodos.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    ),
)

tabla_conexiones = TablaSql(
    "conexiones",
    metadatos,
    Column("id", String, primary_key=True),
    Column(
        "proyecto_id",
        String,
        ForeignKey("proyectos.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    ),
    Column(
        "origen_id",
        String,
        ForeignKey("nodos.id", ondelete="CASCADE"),
        nullable=False,
    ),
    Column(
        "destino_id",
        String,
        ForeignKey("nodos.id", ondelete="CASCADE"),
        nullable=False,
    ),
    Column("salida", String, nullable=False),
    Column("puerto", Integer, nullable=False),
    Column("orden", Integer, nullable=False),
)

tabla_salidas = TablaSql(
    "salidas",
    metadatos,
    Column("id", String, primary_key=True),
    Column(
        "proyecto_id",
        String,
        ForeignKey("proyectos.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    ),
    # Sin clave foránea a nodos a propósito: guardar el flujo sustituye los
    # nodos y la salida (con su esquema guardado) debe sobrevivir a eso.
    Column("nodo_id", String, nullable=False, index=True),
    Column("nombre", String, nullable=False),
    Column("nombre_propio", Integer, nullable=False, server_default="0"),
    Column("esquema_json", Text, nullable=False),
    Column("orden", Integer, nullable=False),
)

tabla_informes = TablaSql(
    "informes",
    metadatos,
    Column("id", String, primary_key=True),
    Column(
        "proyecto_id",
        String,
        ForeignKey("proyectos.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    ),
    # Exactamente una fuente (0.10.43): salida_id en informe,
    # estadistica y r; pieza_id en la tarjeta enviada desde el banco.
    # pieza_id sin clave foránea a propósito, como salidas.nodo_id:
    # borrar la pieza del banco no borra su tarjeta en silencio, la
    # deja marcada sin origen con su nombre guardado en parámetros.
    Column(
        "salida_id",
        String,
        ForeignKey("salidas.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    ),
    Column("pieza_id", String, nullable=True, index=True),
    Column("nombre", String, nullable=False),
    Column("agrupar_json", Text, nullable=False),
    Column("medida", String, nullable=False),
    Column("campo_medida", String, nullable=True),
    Column("creado_en", String, nullable=False),
    Column("orden", Integer, nullable=False),
    Column("tipo", String, nullable=False, server_default="informe"),
    Column("parametros_json", Text, nullable=False, server_default="{}"),
)

tabla_copias_informe = TablaSql(
    "copias_informe",
    metadatos,
    Column("id", String, primary_key=True),
    Column(
        "informe_id",
        String,
        ForeignKey("informes.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    ),
    Column(
        "proyecto_id",
        String,
        ForeignKey("proyectos.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    ),
    Column("informe_nombre", String, nullable=True),
    Column("fecha", String, nullable=False),
    Column("destino", String, nullable=False),
    Column("formato", String, nullable=False),
    Column("datos_json", Text, nullable=False),
    Column("orden", Integer, nullable=False),
)

tabla_actividad = TablaSql(
    "actividad",
    metadatos,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column(
        "proyecto_id",
        String,
        ForeignKey("proyectos.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    ),
    Column("fecha", String, nullable=False),
    Column("texto", Text, nullable=False),
    # F7 G2: firma de la línea (cuenta o «este equipo»). Las
    # líneas anteriores a F7 quedan sin actor y se enseñan
    # «sin registrar quién», sin inventarles firma (G2-11).
    Column("actor_tipo", String, nullable=True),
    Column("actor_cuenta_id", String, nullable=True),
    Column("actor_correo", String, nullable=True),
    Column("actor_rol", String, nullable=True),
)

# F7 G2 (canonica B8, D6 A): registro estructurado con «quien».
# Un hecho por fila: tipo cerrado, fecha UTC, actor, texto llano,
# proyecto/panel si aplica y resultado. Sin valores personales,
# sin secretos y sin IP. Borrar el proyecto se lleva sus hechos
# en cascada; los hechos de cuenta viven en la base del gestor
# (servidor.py) y los de proyecto en la base de cada cuenta o en
# la local, asi la copia de cuenta lleva su registro (G2-17) y
# otra cuenta no lista ni lee hechos ajenos (G2-10). No evoluciona
# «actividad»: la actividad conserva su historial y la retencion
# de 13 meses de los avisos F6, y la poda de 12 meses del
# registro (D6) no la toca (G2-11/13).
tabla_registro = TablaSql(
    "registro",
    metadatos,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("fecha", String, nullable=False),
    Column("actor_tipo", String, nullable=False),
    Column("actor_cuenta_id", String, nullable=True),
    Column("actor_correo", String, nullable=True),
    Column("actor_rol", String, nullable=True),
    Column("tipo", String, nullable=False),
    Column("texto", Text, nullable=False),
    Column(
        "proyecto_id",
        String,
        ForeignKey("proyectos.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    ),
    Column("panel_id", String, nullable=True),
    Column("objetivo_correo", String, nullable=True),
    Column(
        "resultado", String, nullable=False, server_default="hecho"),
    Column(
        "detalle_json", Text, nullable=False, server_default="{}"),
)

tabla_ejecuciones = TablaSql(
    "ejecuciones",
    metadatos,
    Column("id", String, primary_key=True),
    Column(
        "proyecto_id",
        String,
        ForeignKey("proyectos.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    ),
    Column("estado", String, nullable=False),
    Column("iniciada_en", String, nullable=False),
    Column("terminada_en", String, nullable=True),
    Column("duracion_ms", Integer, nullable=False, server_default="0"),
    Column("resumen_json", Text, nullable=False, server_default="{}"),
    Column("registro_json", Text, nullable=False, server_default="[]"),
    Column("orden", Integer, nullable=False),
)

tabla_resultados_paso = TablaSql(
    "resultados_paso",
    metadatos,
    Column("id", String, primary_key=True),
    Column(
        "proyecto_id",
        String,
        ForeignKey("proyectos.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    ),
    Column(
        "ejecucion_id",
        String,
        ForeignKey("ejecuciones.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    ),
    # Sin clave foránea a nodos: el resultado debe sobrevivir a guardar el
    # lienzo (deshacer hasta el estado ejecutado devuelve el verde).
    Column("nodo_id", String, nullable=False, index=True),
    Column("salida_id", String, nullable=True, index=True),
    Column("huella", String, nullable=False, index=True),
    Column("componentes_json", Text, nullable=False),
    Column("estado", String, nullable=False),
    Column("columnas_json", Text, nullable=False),
    Column("filas_entrada", Integer, nullable=False, server_default="0"),
    Column("filas_salida", Integer, nullable=False, server_default="0"),
    Column("total_filas_error", Integer, nullable=False, server_default="0"),
    Column("errores_previos", Integer, nullable=False, server_default="0"),
    Column("descartadas", Integer, nullable=False, server_default="0"),
    Column("avisos_json", Text, nullable=False, server_default="[]"),
    Column("completo", Integer, nullable=False, server_default="1"),
    Column("bytes_guardados", Integer, nullable=False, server_default="0"),
    Column("duracion_ms", Integer, nullable=False, server_default="0"),
    Column("reutilizado", Integer, nullable=False, server_default="0"),
    Column("creado_en", String, nullable=False),
    Column("orden", Integer, nullable=False),
)

tabla_filas_resultado = TablaSql(
    "filas_resultado",
    metadatos,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column(
        "resultado_id",
        String,
        ForeignKey("resultados_paso.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    ),
    Column("clase", String, nullable=False),
    Column("orden", Integer, nullable=False),
    Column("datos_json", Text, nullable=False),
)

# Banco de construcción de resultados (0.10.42): grafo de análisis
# propio, con tablas nuevas. No reutiliza nodos/conexiones ETL: una
# pieza puede producir tabla, cifra, gráfico o texto por puertos
# tipados. JSON solo guarda lo compuesto por naturaleza: parámetros de
# una pieza, su último resultado y la definición declarativa de un
# componente guardado.
tabla_analisis_piezas = TablaSql(
    "analisis_piezas",
    metadatos,
    Column("id", String, primary_key=True),
    Column(
        "proyecto_id",
        String,
        ForeignKey("proyectos.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    ),
    Column("tipo", String, nullable=False),
    Column("nombre", String, nullable=False),
    Column("parametros_json", Text, nullable=False, server_default="{}"),
    Column("x", Float, nullable=False, server_default="40"),
    Column("y", Float, nullable=False, server_default="40"),
    Column("orden", Integer, nullable=False),
)

tabla_analisis_conexiones = TablaSql(
    "analisis_conexiones",
    metadatos,
    Column("id", String, primary_key=True),
    Column(
        "proyecto_id",
        String,
        ForeignKey("proyectos.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    ),
    Column(
        "origen_id",
        String,
        ForeignKey("analisis_piezas.id", ondelete="CASCADE"),
        nullable=False,
    ),
    Column(
        "destino_id",
        String,
        ForeignKey("analisis_piezas.id", ondelete="CASCADE"),
        nullable=False,
    ),
    Column("puerto_origen", String, nullable=False, server_default="tabla"),
    Column("puerto_destino", String, nullable=False, server_default="tabla"),
    Column("orden", Integer, nullable=False),
)

tabla_analisis_resultados = TablaSql(
    "analisis_resultados",
    metadatos,
    Column("id", String, primary_key=True),
    Column(
        "proyecto_id",
        String,
        ForeignKey("proyectos.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    ),
    Column(
        "pieza_id",
        String,
        ForeignKey("analisis_piezas.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    ),
    Column("huella", String, nullable=False, index=True),
    Column("estado", String, nullable=False),
    Column("datos_json", Text, nullable=False),
    Column("creado_en", String, nullable=False),
    Column("orden", Integer, nullable=False),
)

tabla_analisis_componentes = TablaSql(
    "analisis_componentes",
    metadatos,
    Column("id", String, primary_key=True),
    Column(
        "proyecto_id",
        String,
        ForeignKey("proyectos.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    ),
    Column("nombre", String, nullable=False),
    Column("definicion_json", Text, nullable=False),
    Column("creado_en", String, nullable=False),
    Column("orden", Integer, nullable=False),
)


# Programación automática (0.10.55): horario en hora del sistema
# (0.10.62; antes se interpretaba en Europe/Madrid) guardado
# por piezas (frecuencia, hora, minuto, día) para poder enseñarlo en
# llano sin interpretar un cron; la próxima vez y el historial van en
# UTC como el resto de fechas. Borrar el proyecto borra lo suyo.
# G2.1: varias horas el mismo día en «horas_json» (lista «HH:MM»);
# hora/minuto siguen siendo la primera, y una fila antigua sin
# horas_json vale por esa única hora, como antes.
tabla_programaciones = TablaSql(
    "programaciones",
    metadatos,
    Column("id", String, primary_key=True),
    Column(
        "proyecto_id",
        String,
        ForeignKey("proyectos.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    ),
    Column("nombre", String, nullable=False),
    Column("frecuencia", String, nullable=False),
    Column("hora", Integer, nullable=False),
    Column("minuto", Integer, nullable=False),
    Column("dia_semana", Integer, nullable=True),
    Column("dia_mes", Integer, nullable=True),
    Column("horas_json", Text, nullable=True),
    # G2.2: destino carpeta declarado (nulos = sin destino, como
    # antes); personales solo si se declaró expresamente.
    Column("destino_carpeta", Text, nullable=True),
    Column("destino_salida_id", String, nullable=True),
    Column("destino_formato", String, nullable=True),
    Column("destino_personales", Integer, nullable=True),
    # Corrección G2.2 0.11.244: declaración de destino vigente, para
    # atar el aviso de entrega fallida a la que falló.
    Column("destino_version", Integer, nullable=True),
    Column("activa", Integer, nullable=False, server_default="1"),
    Column("creada_en", String, nullable=False),
    Column("proxima_en", String, nullable=True),
    Column("ultima_en", String, nullable=True),
    Column("orden", Integer, nullable=False),
)

tabla_ejecuciones_programadas = TablaSql(
    "ejecuciones_programadas",
    metadatos,
    Column("id", String, primary_key=True),
    Column(
        "programacion_id",
        String,
        ForeignKey("programaciones.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    ),
    Column(
        "proyecto_id",
        String,
        ForeignKey("proyectos.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    ),
    Column("origen", String, nullable=False),
    Column("prevista_para", String, nullable=False),
    Column("estado", String, nullable=False),
    Column("iniciada_en", String, nullable=True),
    Column("terminada_en", String, nullable=True),
    Column("resumen", Text, nullable=False, server_default=""),
    Column("error", Text, nullable=False, server_default=""),
    # G2.2: dónde quedó el archivo fechado o por qué no se dejó.
    Column("destino_archivo", Text, nullable=True),
    Column("destino_error", Text, nullable=True),
    Column("destino_version", Integer, nullable=True),
    Column("orden", Integer, nullable=False),
)

tabla_dashboard_paneles = TablaSql(
    "dashboard_paneles",
    metadatos,
    Column("id", String, primary_key=True),
    Column(
        "proyecto_id",
        String,
        ForeignKey("proyectos.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    ),
    Column("nombre", String, nullable=False),
    # Composición del lienzo: valor compuesto validado en el borde
    # (dashboard_paneles.validar_definicion), como parámetros de nodo.
    Column("definicion_json", Text, nullable=False),
    Column("orden", Integer, nullable=False),
    Column("creado_en", String, nullable=False),
    Column("actualizado_en", String, nullable=False),
)

tabla_dashboard_versiones = TablaSql(
    "dashboard_versiones",
    metadatos,
    Column("id", String, primary_key=True),
    Column(
        "panel_id",
        String,
        ForeignKey("dashboard_paneles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    ),
    Column("definicion_json", Text, nullable=False),
    Column("motivo", String, nullable=False, server_default=""),
    Column("creada_en", String, nullable=False),
    Column("orden", Integer, nullable=False),
)

# F4 G5 (D3 A): foto histórica del panel. No es una versión (solo
# composición, restaurable y podada a 30) ni una copia de informe
# (filas congeladas): guarda definición + agregados ya calculados +
# procedencia/frescura de ese momento, inmutable, con retención de
# 13 meses. La automática es una por panel y periodo cerrado: el
# índice único parcial hace la idempotencia en la propia base, no
# solo en código. Las manuales no llevan clave de periodo y pueden
# repetirse.
tabla_dashboard_fotos_panel = TablaSql(
    "dashboard_fotos_panel",
    metadatos,
    Column("id", String, primary_key=True),
    Column(
        "panel_id",
        String,
        ForeignKey("dashboard_paneles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    ),
    Column(
        "proyecto_id",
        String,
        ForeignKey("proyectos.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    ),
    Column("disparador", String, nullable=False),
    Column("clave_periodo", String, nullable=True),
    Column("granularidad", String, nullable=True),
    Column("periodo_etiqueta", String, nullable=False),
    Column("tomada_en", String, nullable=False),
    Column("definicion_json", Text, nullable=False),
    Column("agregados_json", Text, nullable=False),
    Column("procedencia_json", Text, nullable=False),
    Column("version_esquema", Integer, nullable=False, server_default="1"),
    Column("tamano_bytes", Integer, nullable=False, server_default="0"),
    Column("orden", Integer, nullable=False),
    Index(
        "uq_dashboard_fotos_cierre",
        "panel_id",
        "clave_periodo",
        "granularidad",
        unique=True,
        sqlite_where=text("disparador = 'cierre'"),
        postgresql_where=text("disparador = 'cierre'"),
    ),
)


# F6 G1 (D1 solo fijo, D2 cuatro familias): regla de aviso guardada.
# No vive en la definición del panel (el autosave la pisaría): tabla
# propia con el documento de la regla validado en el borde, como la
# definición del panel. Borrar el panel deja la regla declarada sin
# panel de origen (SET NULL, sigue vigilando su cifra fija); borrar
# el proyecto se la lleva en cascada. La salida no es FK: si
# desaparece, la regla queda declarada no evaluable, no borrada en
# silencio. Estado y urgencia en columna para contar activas sin
# abrir documentos; el documento manda en el resto.
tabla_dashboard_reglas_aviso = TablaSql(
    "dashboard_reglas_aviso",
    metadatos,
    Column("id", String, primary_key=True),
    Column(
        "proyecto_id",
        String,
        ForeignKey("proyectos.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    ),
    Column(
        "panel_id",
        String,
        ForeignKey("dashboard_paneles.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    ),
    Column("salida_id", String, nullable=False),
    Column("estado", String, nullable=False, server_default="activa"),
    Column("urgencia", String, nullable=False, server_default="menor"),
    Column("regla_json", Text, nullable=False),
    Column("version_esquema", Integer, nullable=False, server_default="1"),
    Column("creada_en", String, nullable=False),
    Column("actualizada_en", String, nullable=False),
    Column("orden", Integer, nullable=False),
)


# F6 G2 (D3/D4): episodio de aviso, un aviso por problema. Tabla
# propia enlazada a la regla: borrar la regla o el proyecto se lleva
# sus episodios en cascada. La unicidad de episodio abierto por
# regla y clave vive en la propia base (índice parcial, patrón foto
# de cierre): reevaluar lo mismo no crea gemelos ni bajo concurrencia.
# La clave de ausencia de una entidad personal es su huella, nunca
# el valor: ningún episodio guarda personales exactos (D9). La
# comprobación por regla fecha el «mirado, no pasa» y el motivo de
# no evaluación, sin crear episodio por mirar.
tabla_dashboard_episodios_aviso = TablaSql(
    "dashboard_episodios_aviso",
    metadatos,
    Column("id", String, primary_key=True),
    Column(
        "proyecto_id",
        String,
        ForeignKey("proyectos.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    ),
    Column(
        "regla_id",
        String,
        ForeignKey("dashboard_reglas_aviso.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    ),
    Column("clave", String, nullable=False),
    Column("tipo", String, nullable=False),
    Column("estado", String, nullable=False, server_default="abierto"),
    Column("nivel", String, nullable=False, server_default="ambar"),
    Column("urgencia", String, nullable=False, server_default="menor"),
    Column("cifra", Float, nullable=True),
    Column("umbral", Float, nullable=True),
    Column("desde_clave", String, nullable=True),
    Column("desde_etiqueta", String, nullable=True),
    Column("periodo_clave", String, nullable=True),
    Column("periodo_etiqueta", String, nullable=True),
    Column("abierta_en", String, nullable=False),
    Column("ultima_comprobacion_en", String, nullable=False),
    Column("resuelta_en", String, nullable=True),
    Column("cifra_resolucion", Float, nullable=True),
    Column(
        "anterior_id",
        String,
        ForeignKey("dashboard_episodios_aviso.id", ondelete="SET NULL"),
        nullable=True,
    ),
    Column("detalle_json", Text, nullable=False, server_default="{}"),
    Column("version_esquema", Integer, nullable=False, server_default="1"),
    Column("orden", Integer, nullable=False),
    Index(
        "uq_dashboard_episodio_abierto",
        "regla_id",
        "clave",
        unique=True,
        sqlite_where=text("estado = 'abierto'"),
        postgresql_where=text("estado = 'abierto'"),
    ),
)

tabla_dashboard_comprobaciones_aviso = TablaSql(
    "dashboard_comprobaciones_aviso",
    metadatos,
    Column(
        "regla_id",
        String,
        ForeignKey("dashboard_reglas_aviso.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "proyecto_id",
        String,
        ForeignKey("proyectos.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    ),
    Column("comprobada_en", String, nullable=False),
    Column("resultado", String, nullable=False),
    Column("motivo", Text, nullable=False, server_default=""),
    Column("detalle_json", Text, nullable=False, server_default="{}"),
)


# F6 G5 (D8 A): silencio del proyecto y resumen diario de lo menor.
# La preferencia vive por proyecto (editor y centro leen la misma
# verdad): fila presente con silencio nulo es «sin silencio»
# elegido; sin fila manda la propuesta de la muestra A. El resumen
# es uno por proyecto y día de composición (Europe/Madrid), con
# unicidad en la propia base como la foto de cierre: entrar diez
# veces no crea diez resúmenes (G5-10) y el guardado se relee tal
# cual en el histórico (G6). Su contenido no lleva personales: solo
# títulos cortos ya tapados y cuentas (G5-16).
tabla_dashboard_preferencias_aviso = TablaSql(
    "dashboard_preferencias_aviso",
    metadatos,
    Column(
        "proyecto_id",
        String,
        ForeignKey("proyectos.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column("silencio_json", Text, nullable=True),
    Column("actualizada_en", String, nullable=False),
)

tabla_dashboard_resumenes_aviso = TablaSql(
    "dashboard_resumenes_aviso",
    metadatos,
    Column("id", String, primary_key=True),
    Column(
        "proyecto_id",
        String,
        ForeignKey("proyectos.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    ),
    Column("dia", String, nullable=False),
    Column("tramo_desde", String, nullable=True),
    Column("tramo_hasta", String, nullable=False),
    Column("compuesto_en", String, nullable=False),
    Column("visto_en", String, nullable=True),
    Column("contenido_json", Text, nullable=False, server_default="{}"),
    Column("version_esquema", Integer, nullable=False, server_default="1"),
    Index(
        "uq_dashboard_resumen_aviso_dia",
        "proyecto_id",
        "dia",
        unique=True,
    ),
)

# F6 G6 (canonica B7/B8, D9/D10): registro de avisos. Un evento
# por hecho (crear/ajustar/pausar/reactivar/borrar regla, episodio
# abierto/resuelto/visto/pospuesto, deshacer, resumen y silencio),
# con su fecha real UTC, quien sin inventar personas («en este
# equipo» en local, la cuenta duena en servidor) y texto llano sin
# valores personales. regla_id y episodio_id NO son FK a proposito:
# borrar la regla se lleva sus episodios en cascada, pero su
# historia queda declarada como de regla borrada (G6-11), nunca
# huerfana sin explicacion; borrar el proyecto si se lleva el
# registro entero en cascada. El id autoincremental ordena dos
# hechos en el mismo instante sin pisarse (G6-14).
tabla_dashboard_registro_aviso = TablaSql(
    "dashboard_registro_aviso",
    metadatos,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column(
        "proyecto_id",
        String,
        ForeignKey("proyectos.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    ),
    Column("regla_id", String, nullable=True, index=True),
    Column("episodio_id", String, nullable=True, index=True),
    Column("tipo", String, nullable=False),
    Column("fecha", String, nullable=False),
    Column("quien", String, nullable=False),
    Column("texto", Text, nullable=False),
    Column("detalle_json", Text, nullable=False, server_default="{}"),
)


# F7 G1 (canonica B8, D1 A): marca persistente de personales por
# proyecto y nombre de columna normalizado, unico por proyecto
# (sin gemelas contradictorias). Estado personal/se_puede_ensenar,
# origen propuesta_confirmada/puesta_a_mano y fecha del ultimo
# cambio; creada_en conserva el nacimiento al cambiar de opinion.
# Borrar el proyecto se las lleva en cascada; la papelera no las
# toca y restaurar las devuelve tal cual. Sin valores: solo el
# nombre de la columna y lo confirmado sobre ella.
tabla_dashboard_marcas_personales = TablaSql(
    "dashboard_marcas_personales",
    metadatos,
    Column("id", String, primary_key=True),
    Column(
        "proyecto_id",
        String,
        ForeignKey("proyectos.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    ),
    Column("nombre", String, nullable=False),
    Column("nombre_normalizado", String, nullable=False),
    Column("estado", String, nullable=False),
    Column("origen", String, nullable=False),
    Column("fecha", String, nullable=False),
    Column("creada_en", String, nullable=False),
    Column(
        "version_esquema", Integer, nullable=False,
        server_default="1"),
    Index(
        "uq_dashboard_marca_personal_proyecto_columna",
        "proyecto_id",
        "nombre_normalizado",
        unique=True,
    ),
)


# F7 G6 (canonica B8, D9 A, visual B): asistente de proteccion
# «Proteger tu panel, paso a paso» la primera vez que se abre el
# Dashboard de un proyecto, una sola vez por proyecto. La fila
# existe solo cuando la persona lo termino o lo salto (cerrarlo
# tambien cuenta como saltado, declarado): sin fila, aun no ha
# saltado o sigue pendiente. Pasos saltados en JSON cerrado
# (acceso/personales/copia) para que la tarjeta de Ajustes declare
# que quedo sin revisar sin inventar confirmaciones. Borrar el
# proyecto se la lleva en cascada; en servidor cada cuenta tiene
# su base, asi que la primera vez es por proyecto y cuenta.
tabla_dashboard_proteccion_proyecto = TablaSql(
    "dashboard_proteccion_proyecto",
    metadatos,
    Column(
        "proyecto_id",
        String,
        ForeignKey("proyectos.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column("resultado", String, nullable=False),
    Column(
        "pasos_saltados_json", Text, nullable=False,
        server_default="[]"),
    Column("fecha", String, nullable=False),
    Column(
        "version_esquema", Integer, nullable=False,
        server_default="1"),
)


# F8 G5 correccion 2 (P4): visita guiada de primera vez por
# proyecto, no por panel. Minimizar o terminar se recuerda en una
# fila por proyecto (patron F7 D9 del asistente de proteccion,
# otra pieza): sin fila y sin bandera en ningun panel, aun no la
# ha visto; repetirla a peticion no consulta esta memoria.
# Borrar el proyecto se la lleva en cascada; en servidor cada
# cuenta tiene su base, asi que la primera vez es por proyecto
# y cuenta.
tabla_dashboard_guia_proyecto = TablaSql(
    "dashboard_guia_proyecto",
    metadatos,
    Column(
        "proyecto_id",
        String,
        ForeignKey("proyectos.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column("resultado", String, nullable=False),
    Column("fecha", String, nullable=False),
    Column(
        "version_esquema", Integer, nullable=False,
        server_default="1"),
)


def _fecha_a_texto(fecha: datetime) -> str:
    """Serializa una fecha como texto ISO en UTC.

    Args:
        fecha: fecha consciente de zona (si viniera sin zona, se entiende UTC).

    Returns:
        Texto ISO 8601 en UTC.
    """
    if fecha.tzinfo is None:
        fecha = fecha.replace(tzinfo=UTC)
    return fecha.astimezone(UTC).isoformat()


def _fecha_de_texto(texto: str) -> datetime:
    """Recupera una fecha guardada como texto ISO.

    Args:
        texto: texto ISO 8601 guardado por ``_fecha_a_texto``.

    Returns:
        Datetime consciente de zona en UTC.
    """
    fecha = datetime.fromisoformat(texto)
    if fecha.tzinfo is None:
        fecha = fecha.replace(tzinfo=UTC)
    return fecha.astimezone(UTC)


def _columnas_a_json(columnas: tuple[Columna, ...]) -> str:
    """Serializa columnas o un esquema a JSON.

    Args:
        columnas: columnas del dominio.

    Returns:
        Texto JSON con lista de {"nombre", "tipo"}.
    """
    return json.dumps(
        [{"nombre": columna.nombre, "tipo": columna.tipo} for columna in columnas],
        ensure_ascii=False,
    )


def _columnas_de_json(texto: str) -> tuple[Columna, ...]:
    """Recupera columnas o un esquema desde JSON.

    Args:
        texto: texto JSON guardado por ``_columnas_a_json``.

    Returns:
        Tupla de Columna en el orden guardado.
    """
    return tuple(Columna(nombre=dato["nombre"], tipo=dato["tipo"]) for dato in json.loads(texto))


def _proyecto_de_fila(fila: Any) -> Proyecto:
    """Traduce una fila SQL a Proyecto.

    Args:
        fila: fila de la tabla proyectos.

    Returns:
        Proyecto del dominio.
    """
    eliminado = getattr(fila, "eliminado_en", None)
    return Proyecto(
        id=fila.id,
        nombre=fila.nombre,
        creado_en=_fecha_de_texto(fila.creado_en),
        descripcion=getattr(fila, "descripcion", "") or "",
        archivado=bool(getattr(fila, "archivado", 0)),
        eliminado_en=_fecha_de_texto(eliminado) if eliminado else None,
    )


def _fuente_de_fila(fila: Any) -> Fuente:
    """Traduce una fila SQL a Fuente.

    Args:
        fila: fila de la tabla fuentes.

    Returns:
        Fuente del dominio, con sus columnas detectadas.
    """
    return Fuente(
        id=fila.id,
        proyecto_id=fila.proyecto_id,
        nombre=fila.nombre,
        tipo_archivo=fila.tipo_archivo,
        huella_sha256=fila.huella_sha256,
        columnas=_columnas_de_json(fila.columnas_json),
        creado_en=_fecha_de_texto(fila.creado_en),
        origen=getattr(fila, "origen", None) or "archivo",
        identidad=getattr(fila, "identidad", None) or "",
        detalle=json.loads(getattr(fila, "detalle_json", None) or "{}"),
    )


def _carga_de_fila(fila: Any) -> Carga:
    """Traduce una fila SQL a Carga.

    Args:
        fila: fila de la tabla cargas.

    Returns:
        Carga del dominio.
    """
    return Carga(
        id=fila.id,
        fuente_id=fila.fuente_id,
        fecha=_fecha_de_texto(fila.fecha),
        num_filas=fila.num_filas,
        aviso_total=fila.aviso_total,
    )


def _nodo_de_fila(fila: Any) -> Nodo:
    """Traduce una fila SQL a Nodo.

    Args:
        fila: fila de la tabla nodos.

    Returns:
        Nodo del dominio, con una copia de sus parámetros.
    """
    return Nodo(
        id=fila.id,
        proyecto_id=fila.proyecto_id,
        tipo=fila.tipo,
        accion=fila.accion,
        fuente_id=fila.fuente_id,
        nombre=fila.nombre,
        parametros=json.loads(fila.parametros_json),
        x=fila.x,
        y=fila.y,
        padre_id=getattr(fila, "padre_id", None),
        nombre_propio=(
            bool(fila.nombre_propio) if getattr(fila, "nombre_propio", None) is not None else None
        ),
    )


def _conexion_de_fila(fila: Any) -> Conexion:
    """Traduce una fila SQL a Conexion.

    Args:
        fila: fila de la tabla conexiones.

    Returns:
        Conexion del dominio.
    """
    return Conexion(
        id=fila.id,
        proyecto_id=fila.proyecto_id,
        origen_id=fila.origen_id,
        destino_id=fila.destino_id,
        salida=fila.salida,
        puerto=fila.puerto,
    )


def _salida_de_fila(fila: Any) -> Salida:
    """Traduce una fila SQL a Salida.

    Args:
        fila: fila de la tabla salidas.

    Returns:
        Salida del dominio, con su esquema guardado.
    """
    return Salida(
        id=fila.id,
        proyecto_id=fila.proyecto_id,
        nodo_id=fila.nodo_id,
        nombre=fila.nombre,
        esquema=_columnas_de_json(fila.esquema_json),
        nombre_propio=(
            bool(fila.nombre_propio) if getattr(fila, "nombre_propio", None) is not None else None
        ),
    )


def _informe_de_fila(fila: Any) -> Informe:
    """Traduce una fila SQL a Informe.

    Args:
        fila: fila de la tabla informes.

    Returns:
        Informe del dominio.
    """
    return Informe(
        id=fila.id,
        proyecto_id=fila.proyecto_id,
        salida_id=fila.salida_id,
        nombre=fila.nombre,
        agrupar=tuple(json.loads(fila.agrupar_json)),
        medida=fila.medida,
        campo_medida=fila.campo_medida,
        creado_en=_fecha_de_texto(fila.creado_en),
        tipo=getattr(fila, "tipo", None) or "informe",
        parametros=json.loads(getattr(fila, "parametros_json", None) or "{}"),
        pieza_id=getattr(fila, "pieza_id", None),
    )


def _copia_de_fila(fila: Any) -> CopiaInforme:
    """Traduce una fila SQL a CopiaInforme.

    Args:
        fila: fila de la tabla copias_informe.

    Returns:
        CopiaInforme del dominio (los datos congelados quedan en la tabla).
    """
    return CopiaInforme(
        id=fila.id,
        informe_id=fila.informe_id,
        fecha=_fecha_de_texto(fila.fecha),
        destino=fila.destino,
        formato=fila.formato,
        proyecto_id=getattr(fila, "proyecto_id", None),
        informe_nombre=getattr(fila, "informe_nombre", None),
    )


def _codificar_valor(valor: Any) -> Any:
    """Codifica un valor de celda para guardarlo en JSON sin perderlo.

    Los flotantes no finitos (una fila de error puede traerlos tal cual)
    no caben en JSON estricto: viajan marcados y vuelven como flotante.
    """
    if isinstance(valor, float) and not math.isfinite(valor):
        return {"__numero_no_finito__": str(valor)}
    if isinstance(valor, dict):
        return {clave: _codificar_valor(dato) for clave, dato in valor.items()}
    if isinstance(valor, list | tuple):
        return [_codificar_valor(dato) for dato in valor]
    return valor


def _decodificar_valor(valor: Any) -> Any:
    """Recupera un valor guardado con ``_codificar_valor``."""
    if type(valor) is dict:
        if set(valor) == {"__numero_no_finito__"}:
            return float(valor["__numero_no_finito__"])
        return {clave: _decodificar_valor(dato) for clave, dato in valor.items()}
    if type(valor) is list:
        return [_decodificar_valor(dato) for dato in valor]
    return valor


def _fila_a_json(fila: dict, columnas: list[str] | None = None) -> str:
    """Serializa una fila sin repetir los nombres de columna (0.9.8).

    Si las claves de la fila son exactamente ``columnas`` (el caso de
    casi todas las filas cargadas y de resultado), se guarda solo la
    lista de valores en ese orden: los nombres ya viven una vez en el
    esquema de la fuente o del paso. Con 100.000 filas por paso eso
    recorta el almacén y el tiempo de guardar/cargar de forma notable.
    Cualquier otra forma (claves extra o ausentes) se guarda como dict
    compacto, y al leer se distingue por el tipo JSON (lista o dict),
    así que lo guardado por versiones anteriores se sigue leyendo.
    """
    if columnas is not None and list(fila) == columnas:
        valores = [fila[nombre] for nombre in columnas]
        # Camino rápido: casi ninguna celda necesita marca especial.
        if any(
            type(valor) in (dict, list) or (type(valor) is float and not math.isfinite(valor))
            for valor in valores
        ):
            valores = [_codificar_valor(valor) for valor in valores]
        return json.dumps(valores, ensure_ascii=False, separators=(",", ":"))
    return json.dumps(_codificar_valor(fila), ensure_ascii=False, separators=(",", ":"))


def _fila_de_json(texto: str, columnas: list[str] | None = None) -> dict:
    """Recupera una fila guardada con ``_fila_a_json`` o como dict."""
    datos = json.loads(texto)
    if type(datos) is list and columnas is not None:
        # Camino caliente 100k: la celda simple no pasa por la
        # decodificación de marcas especiales.
        return {
            nombre: valor
            if valor is None or type(valor) in (str, int, float, bool)
            else _decodificar_valor(valor)
            for nombre, valor in zip(columnas, datos, strict=False)
        }
    return _decodificar_valor(datos)


def _ejecucion_de_fila(fila: Any) -> Ejecucion:
    """Traduce una fila SQL a Ejecucion."""
    return Ejecucion(
        id=fila.id,
        proyecto_id=fila.proyecto_id,
        estado=fila.estado,
        iniciada_en=_fecha_de_texto(fila.iniciada_en),
        terminada_en=_fecha_de_texto(fila.terminada_en) if fila.terminada_en else None,
        duracion_ms=fila.duracion_ms or 0,
        resumen=json.loads(fila.resumen_json or "{}"),
        registro=tuple(json.loads(fila.registro_json or "[]")),
    )


def _resultado_paso_de_fila(fila: Any, filas: tuple, filas_error: tuple) -> ResultadoPaso:
    """Traduce una fila SQL y sus filas guardadas a ResultadoPaso."""
    return ResultadoPaso(
        id=fila.id,
        proyecto_id=fila.proyecto_id,
        ejecucion_id=fila.ejecucion_id,
        nodo_id=fila.nodo_id,
        salida_id=fila.salida_id,
        huella=fila.huella,
        componentes=json.loads(fila.componentes_json or "{}"),
        estado=fila.estado,
        columnas=_columnas_de_json(fila.columnas_json),
        creado_en=_fecha_de_texto(fila.creado_en),
        filas=filas,
        filas_error=filas_error,
        filas_entrada=fila.filas_entrada or 0,
        filas_salida=fila.filas_salida or 0,
        total_filas_error=fila.total_filas_error or 0,
        errores_previos=fila.errores_previos or 0,
        descartadas=fila.descartadas or 0,
        avisos=tuple(json.loads(fila.avisos_json or "[]")),
        completo=bool(fila.completo),
        bytes_guardados=fila.bytes_guardados or 0,
        duracion_ms=fila.duracion_ms or 0,
        reutilizado=bool(fila.reutilizado),
    )


def _pieza_banco_de_fila(fila: Any) -> PiezaBanco:
    """Traduce una fila SQL a PiezaBanco."""
    return PiezaBanco(
        id=fila.id,
        proyecto_id=fila.proyecto_id,
        tipo=fila.tipo,
        nombre=fila.nombre,
        parametros=json.loads(fila.parametros_json or "{}"),
        x=fila.x,
        y=fila.y,
    )


def _cable_banco_de_fila(fila: Any) -> CableBanco:
    """Traduce una fila SQL a CableBanco."""
    return CableBanco(
        id=fila.id,
        proyecto_id=fila.proyecto_id,
        origen_id=fila.origen_id,
        destino_id=fila.destino_id,
        puerto_origen=fila.puerto_origen,
        puerto_destino=fila.puerto_destino,
    )


def _resultado_pieza_de_fila(fila: Any) -> ResultadoPiezaBanco:
    """Traduce una fila SQL a ResultadoPiezaBanco."""
    return ResultadoPiezaBanco(
        id=fila.id,
        proyecto_id=fila.proyecto_id,
        pieza_id=fila.pieza_id,
        huella=fila.huella,
        estado=fila.estado,
        datos=json.loads(fila.datos_json or "{}"),
        creado_en=_fecha_de_texto(fila.creado_en),
    )


def _componente_banco_de_fila(fila: Any) -> ComponenteBanco:
    """Traduce una fila SQL a ComponenteBanco."""
    return ComponenteBanco(
        id=fila.id,
        proyecto_id=fila.proyecto_id,
        nombre=fila.nombre,
        definicion=json.loads(fila.definicion_json or "{}"),
        creado_en=_fecha_de_texto(fila.creado_en),
    )


def _horas_de_fila(fila: Any) -> tuple[tuple[int, int], ...]:
    """Horas guardadas de una programación; antigua, solo la suya.

    Sin ``horas_json`` (fila anterior a G2.1) vale la única hora de
    siempre. Si viniera ilegible, manda también esa primera hora
    guardada en hora/minuto: listar no se tumba por una lista rota.
    Ilegible es también una hora fuera de rango (``99:99``, ``07:60``,
    negativa) o más horas distintas que el tope declarado: se valida
    aquí, antes de construir el ``Horario``, para que su rechazo no
    salga fuera y tumbe el listado o la revisión entera.
    """
    crudo = getattr(fila, "horas_json", None)
    if crudo:
        try:
            textos = json.loads(crudo)
            if not isinstance(textos, list) or not textos:
                raise ValueError("horas_json no es una lista de horas")
            pares = []
            for texto in textos:
                if not isinstance(texto, str):
                    raise ValueError("cada hora guardada debe ser texto HH:MM")
                partes = texto.split(":")
                if len(partes) != 2:
                    raise ValueError("cada hora guardada debe ser HH:MM")
                hora, minuto = int(partes[0]), int(partes[1])
                if not (0 <= hora <= 23 and 0 <= minuto <= 59):
                    raise ValueError("hora guardada fuera de rango")
                pares.append((hora, minuto))
            if len(set(pares)) > MAX_HORAS_DIA:
                raise ValueError("más horas guardadas que el tope declarado")
            return tuple(pares)
        except (ValueError, TypeError, IndexError, AttributeError):
            pass
    return ((fila.hora, fila.minuto),)


def _destino_de_fila(fila: Any) -> DestinoCarpeta | None:
    """Destino carpeta guardado, o ``None`` si no se declaró.

    Un destino a medias o con formato inventado (editado a mano)
    no se interpreta a medias: ``DestinoCarpeta`` lo rechaza y la
    fila queda ilegible declarada, sin bloquear a las demás.
    """
    carpeta = getattr(fila, "destino_carpeta", None)
    salida_id = getattr(fila, "destino_salida_id", None)
    formato = getattr(fila, "destino_formato", None)
    personales = getattr(fila, "destino_personales", None)
    if carpeta is None and salida_id is None and formato is None \
            and personales is None:
        return None
    return DestinoCarpeta(
        carpeta=carpeta or "",
        salida_id=salida_id or "",
        formato=formato or "",
        incluir_personales=bool(personales),
    )


def _programacion_de_fila(fila: Any) -> Programacion:
    """Traduce una fila SQL a Programacion."""
    return Programacion(
        id=fila.id,
        proyecto_id=fila.proyecto_id,
        nombre=fila.nombre,
        horario=Horario(
            frecuencia=fila.frecuencia,
            hora=fila.hora,
            minuto=fila.minuto,
            dia_semana=fila.dia_semana,
            dia_mes=fila.dia_mes,
            horas=_horas_de_fila(fila),
        ),
        activa=bool(fila.activa),
        creada_en=_fecha_de_texto(fila.creada_en),
        proxima_en=_fecha_de_texto(fila.proxima_en) if fila.proxima_en else None,
        ultima_en=_fecha_de_texto(fila.ultima_en) if fila.ultima_en else None,
        destino=_destino_de_fila(fila),
        destino_version=getattr(fila, "destino_version", None) or 0,
    )


def _programaciones_de_filas(
        filas: Any) -> tuple[list[Programacion], list[dict]]:
    """Traduce filas saltando las ilegibles, declaradas aparte.

    Una fila corrupta o editada a mano más allá de la lista de
    horas (frecuencia inventada, hora fuera de rango, fecha que no
    se lee…) no tumba el listado ni deja sin ejecutar a las demás
    del mismo proyecto: se salta y se devuelve declarada con su id
    y su nombre si se lee, para poder enseñarla y borrarla. La
    fila no se toca ni se borra sola.
    """
    legibles: list[Programacion] = []
    ilegibles: list[dict] = []
    for fila in filas:
        try:
            legibles.append(_programacion_de_fila(fila))
        except (ValueError, TypeError, AttributeError):
            nombre = getattr(fila, "nombre", None)
            ilegibles.append({
                "id": str(getattr(fila, "id", "")),
                "nombre": (
                    nombre if isinstance(nombre, str) and nombre.strip()
                    else "Programación sin nombre legible"),
            })
    return legibles, ilegibles


def _ejecucion_programada_de_fila(fila: Any) -> EjecucionProgramada:
    """Traduce una fila SQL a EjecucionProgramada."""
    return EjecucionProgramada(
        id=fila.id,
        programacion_id=fila.programacion_id,
        proyecto_id=fila.proyecto_id,
        origen=fila.origen,
        prevista_para=_fecha_de_texto(fila.prevista_para),
        estado=fila.estado,
        iniciada_en=_fecha_de_texto(fila.iniciada_en) if fila.iniciada_en else None,
        terminada_en=_fecha_de_texto(fila.terminada_en) if fila.terminada_en else None,
        resumen=fila.resumen or "",
        error=fila.error or "",
        destino_archivo=getattr(fila, "destino_archivo", None) or None,
        destino_error=getattr(fila, "destino_error", None) or None,
        destino_version=getattr(fila, "destino_version", None),
    )


def _configuracion_alembic() -> Any:
    """Configuración de Alembic apuntando a las migraciones del paquete.

    Returns:
        Config de Alembic lista para upgrade/stamp programáticos.
    """
    from alembic.config import Config

    configuracion = Config()
    configuracion.set_main_option("script_location", str(Path(__file__).parent / "migraciones"))
    return configuracion


def aplicar_migraciones(motor: Engine) -> None:
    """Deja el esquema en la última versión con Alembic, conservando datos.

    Sustituye a la antigua migración suave manual. Casos:

    - Base nueva: se crean las tablas migrando hasta la última versión.
    - Base de una versión anterior sin ``alembic_version``: se reconoce
      su nivel por las columnas presentes (sin ``fuentes.origen`` es la
      0.1; con ella, la 0.2–0.6), se marca esa revisión y se migra.
    - Base ya versionada: se migra hasta la última versión.

    Args:
        motor: motor de SQLAlchemy ya configurado.
    """
    from alembic import command
    from sqlalchemy import inspect as inspeccionar

    inspector = inspeccionar(motor)
    tablas = set(inspector.get_table_names())
    configuracion = _configuracion_alembic()
    with motor.begin() as conexion:
        configuracion.attributes["connection"] = conexion
        if "alembic_version" not in tablas and "proyectos" in tablas:
            columnas_fuentes = {columna["name"] for columna in inspector.get_columns("fuentes")}
            nivel = "0002" if "origen" in columnas_fuentes else "0001"
            command.stamp(configuracion, nivel)
        command.upgrade(configuracion, "head")



def _panel_dashboard_de_fila(fila: Any) -> dict:
    """Fila de dashboard_paneles a dict con definición y fechas."""
    return {
        "id": fila.id,
        "proyecto_id": fila.proyecto_id,
        "nombre": fila.nombre,
        "definicion": json.loads(fila.definicion_json),
        "orden": fila.orden,
        "creado_en": _fecha_de_texto(fila.creado_en),
        "actualizado_en": _fecha_de_texto(fila.actualizado_en),
    }


def _regla_aviso_de_fila(fila: Any) -> dict:
    """Fila de dashboard_reglas_aviso a dict; corrupta declarada.

    Un documento que no se entiende no tumba el listado (matriz
    G1-18): vuelve marcado ``corrupta`` sin enseñar el texto crudo,
    que podría llevar valores personales dentro.
    """
    base = {
        "id": fila.id,
        "proyecto_id": fila.proyecto_id,
        "panel_id": fila.panel_id,
        "salida_id": fila.salida_id,
        "estado": fila.estado,
        "urgencia": fila.urgencia,
        "version_esquema": fila.version_esquema,
        "creada_en": _fecha_de_texto(fila.creada_en),
        "actualizada_en": _fecha_de_texto(fila.actualizada_en),
        "orden": fila.orden,
    }
    try:
        regla = json.loads(fila.regla_json)
    except (ValueError, TypeError):
        return {**base, "regla": None, "corrupta": True}
    if not isinstance(regla, dict):
        return {**base, "regla": None, "corrupta": True}
    return {**base, "regla": regla, "corrupta": False}


def _episodio_aviso_de_fila(fila: Any) -> dict:
    """Fila de episodio a dict; detalle corrupto declarado, no crudo."""
    try:
        detalle = json.loads(fila.detalle_json or "{}")
    except (ValueError, TypeError):
        detalle = {}
    if not isinstance(detalle, dict):
        detalle = {}
    return {
        "id": fila.id,
        "proyecto_id": fila.proyecto_id,
        "regla_id": fila.regla_id,
        "clave": fila.clave,
        "tipo": fila.tipo,
        "estado": fila.estado,
        "nivel": fila.nivel,
        "urgencia": fila.urgencia,
        "cifra": fila.cifra,
        "umbral": fila.umbral,
        "desde_clave": fila.desde_clave,
        "desde_etiqueta": fila.desde_etiqueta,
        "periodo_clave": fila.periodo_clave,
        "periodo_etiqueta": fila.periodo_etiqueta,
        "abierta_en": _fecha_de_texto(fila.abierta_en),
        "ultima_comprobacion_en": _fecha_de_texto(
            fila.ultima_comprobacion_en),
        "resuelta_en": (
            _fecha_de_texto(fila.resuelta_en) if fila.resuelta_en else None),
        "cifra_resolucion": fila.cifra_resolucion,
        "anterior_id": fila.anterior_id,
        "detalle": detalle,
        "version_esquema": fila.version_esquema,
        "orden": fila.orden,
    }


def _comprobacion_aviso_de_fila(fila: Any) -> dict:
    """Fila de comprobación de regla a dict con su fecha real."""
    try:
        detalle = json.loads(fila.detalle_json or "{}")
    except (ValueError, TypeError):
        detalle = {}
    return {
        "regla_id": fila.regla_id,
        "proyecto_id": fila.proyecto_id,
        "comprobada_en": _fecha_de_texto(fila.comprobada_en),
        "resultado": fila.resultado,
        "motivo": fila.motivo or "",
        "detalle": detalle if isinstance(detalle, dict) else {},
    }

def _preferencia_aviso_de_fila(fila: Any) -> dict:
    """Preferencia de silencio guardada; corrupta declarada, no cruda."""
    silencio = None
    corrupta = False
    if fila.silencio_json:
        try:
            silencio = json.loads(fila.silencio_json)
        except (ValueError, TypeError):
            corrupta = True
        if not corrupta and not isinstance(silencio, dict):
            corrupta = True
            silencio = None
    return {
        "proyecto_id": fila.proyecto_id,
        "silencio": silencio,
        "corrupta": corrupta,
        "actualizada_en": _fecha_de_texto(fila.actualizada_en),
    }


def _resumen_aviso_de_fila(fila: Any) -> dict:
    """Resumen diario guardado; contenido corrupto declarado vacío."""
    try:
        contenido = json.loads(fila.contenido_json or "{}")
    except (ValueError, TypeError):
        contenido = {}
    if not isinstance(contenido, dict):
        contenido = {}
    return {
        "id": fila.id,
        "proyecto_id": fila.proyecto_id,
        "dia": fila.dia,
        "tramo_desde": (
            _fecha_de_texto(fila.tramo_desde) if fila.tramo_desde else None),
        "tramo_hasta": _fecha_de_texto(fila.tramo_hasta),
        "compuesto_en": _fecha_de_texto(fila.compuesto_en),
        "visto_en": (
            _fecha_de_texto(fila.visto_en) if fila.visto_en else None),
        "contenido": contenido,
        "version_esquema": fila.version_esquema,
    }


def _registro_aviso_de_fila(fila: Any) -> dict:
    """Evento del registro de avisos; detalle corrupto declarado."""
    try:
        detalle = json.loads(fila.detalle_json or "{}")
    except (ValueError, TypeError):
        detalle = {}
    if not isinstance(detalle, dict):
        detalle = {}
    return {
        "id": fila.id,
        "proyecto_id": fila.proyecto_id,
        "regla_id": fila.regla_id,
        "episodio_id": fila.episodio_id,
        "tipo": fila.tipo,
        "fecha": _fecha_de_texto(fila.fecha),
        "quien": fila.quien,
        "texto": fila.texto,
        "detalle": detalle,
    }


def _hecho_registro_de_fila(fila: Any) -> dict:
    """Hecho del registro tal cual; lo corrupto se declara, no tumba.

    Fecha que no se entiende viaja como ``None`` y detalle que no
    es JSON objeto como ``{}`` marcado corrupto: el servicio
    enseña el hecho como aviso en su hueco (G2-15), sin enseñar
    su texto crudo, y el resto se lee entero.
    """
    detalle, detalle_corrupto = detalle_registro_de_json(
        fila.detalle_json)
    try:
        fecha = _fecha_de_texto(fila.fecha)
    except (ValueError, TypeError, AttributeError):
        fecha = None
    return {
        "id": fila.id,
        "fecha": fecha,
        "actor_tipo": fila.actor_tipo,
        "actor_cuenta_id": fila.actor_cuenta_id,
        "actor_correo": fila.actor_correo,
        "actor_rol": fila.actor_rol,
        "tipo": fila.tipo,
        "texto": fila.texto,
        "proyecto_id": fila.proyecto_id,
        "panel_id": fila.panel_id,
        "objetivo_correo": fila.objetivo_correo,
        "resultado": fila.resultado,
        "detalle": detalle,
        "detalle_corrupto": detalle_corrupto,
    }


def _foto_panel_de_fila(fila: Any) -> dict:
    """Fila de dashboard_fotos_panel a dict con sus tres documentos."""
    return {
        "id": fila.id,
        "panel_id": fila.panel_id,
        "proyecto_id": fila.proyecto_id,
        "disparador": fila.disparador,
        "clave_periodo": fila.clave_periodo,
        "granularidad": fila.granularidad,
        "periodo_etiqueta": fila.periodo_etiqueta,
        "tomada_en": _fecha_de_texto(fila.tomada_en),
        "definicion": json.loads(fila.definicion_json),
        "agregados": json.loads(fila.agregados_json),
        "procedencia": json.loads(fila.procedencia_json),
        "version_esquema": fila.version_esquema,
        "tamano_bytes": fila.tamano_bytes,
        "orden": fila.orden,
    }


def _marca_personal_de_fila(fila: Any) -> dict:
    """Marca guardada tal cual, sin juzgarla aqui (G1-16).

    Fecha y creada_en viajan en crudo: si una marca corrupta trae
    una fecha que no se entiende, el servicio la declara y tapa;
    traducirla aqui con _fecha_de_texto tumbaria el listado.
    """
    return {
        "id": fila.id,
        "proyecto_id": fila.proyecto_id,
        "nombre": fila.nombre,
        "nombre_normalizado": fila.nombre_normalizado,
        "estado": fila.estado,
        "origen": fila.origen,
        "fecha": fila.fecha,
        "creada_en": fila.creada_en,
        "version_esquema": fila.version_esquema,
    }


class RepositorioSql:
    """Repositorio de ETLMaster sobre SQLAlchemy Core (SQLite o Postgres).

    Implementa el puerto ``Repositorio``: cada método abre su transacción y
    los guardados de una entidad existente la actualizan en sitio.
    """

    def __init__(self, motor: Engine) -> None:
        """Guarda el motor y deja el esquema migrado a la última versión.

        Args:
            motor: motor de SQLAlchemy ya configurado.
        """
        self.motor = motor
        aplicar_migraciones(motor)

    def cerrar(self) -> None:
        """Cierra el motor y libera sus conexiones."""
        self.motor.dispose()

    # -- Proyectos -------------------------------------------------------

    def guardar_proyecto(self, proyecto: Proyecto) -> None:
        """Guarda un proyecto, creándolo o actualizándolo.

        Args:
            proyecto: proyecto a guardar.
        """
        valores = {
            "id": proyecto.id,
            "nombre": proyecto.nombre,
            "creado_en": _fecha_a_texto(proyecto.creado_en),
            "descripcion": proyecto.descripcion,
            "archivado": 1 if proyecto.archivado else 0,
            "eliminado_en": (
                _fecha_a_texto(proyecto.eliminado_en) if proyecto.eliminado_en else None
            ),
        }
        with self.motor.begin() as conexion:
            existe = conexion.execute(
                select(tabla_proyectos.c.id).where(tabla_proyectos.c.id == proyecto.id)
            ).first()
            if existe:
                conexion.execute(
                    update(tabla_proyectos)
                    .where(tabla_proyectos.c.id == proyecto.id)
                    .values(**valores)
                )
            else:
                conexion.execute(insert(tabla_proyectos).values(**valores))

    def listar_proyectos(self) -> list[Proyecto]:
        """Lista los proyectos por orden de creación.

        Returns:
            Proyectos guardados, del más antiguo al más reciente.
        """
        with self.motor.connect() as conexion:
            filas = conexion.execute(
                select(tabla_proyectos).order_by(
                    tabla_proyectos.c.creado_en, tabla_proyectos.c.nombre
                )
            ).all()
        return [_proyecto_de_fila(fila) for fila in filas]

    def obtener_proyecto(self, proyecto_id: str) -> Proyecto | None:
        """Busca un proyecto por su id.

        Args:
            proyecto_id: id del proyecto.

        Returns:
            El proyecto, o None si no existe.
        """
        with self.motor.connect() as conexion:
            fila = conexion.execute(
                select(tabla_proyectos).where(tabla_proyectos.c.id == proyecto_id)
            ).first()
        return _proyecto_de_fila(fila) if fila else None

    def borrar_proyecto(self, proyecto_id: str) -> None:
        """Borra un proyecto y todo lo suyo en una transacción.

        Args:
            proyecto_id: id del proyecto a borrar.
        """
        with self.motor.begin() as conexion:
            conexion.execute(delete(tabla_proyectos).where(tabla_proyectos.c.id == proyecto_id))

    # -- Fuentes ---------------------------------------------------------

    def guardar_fuente(self, fuente: Fuente) -> None:
        """Guarda una fuente, creándola o actualizándola en sitio.

        Args:
            fuente: fuente a guardar (al recargar se actualizan huella,
                tipo de archivo y columnas sin perder su historial).
        """
        valores = {
            "id": fuente.id,
            "proyecto_id": fuente.proyecto_id,
            "nombre": fuente.nombre,
            "tipo_archivo": fuente.tipo_archivo,
            "huella_sha256": fuente.huella_sha256,
            "columnas_json": _columnas_a_json(tuple(fuente.columnas)),
            "creado_en": _fecha_a_texto(fuente.creado_en),
            "origen": fuente.origen,
            "identidad": fuente.identidad,
            "detalle_json": json.dumps(fuente.detalle, ensure_ascii=False),
        }
        with self.motor.begin() as conexion:
            existe = conexion.execute(
                select(tabla_fuentes.c.id).where(tabla_fuentes.c.id == fuente.id)
            ).first()
            if existe:
                conexion.execute(
                    update(tabla_fuentes).where(tabla_fuentes.c.id == fuente.id).values(**valores)
                )
            else:
                conexion.execute(insert(tabla_fuentes).values(**valores))

    def listar_fuentes(self, proyecto_id: str) -> list[Fuente]:
        """Lista las fuentes de un proyecto por orden de llegada.

        Args:
            proyecto_id: id del proyecto.

        Returns:
            Fuentes del proyecto.
        """
        with self.motor.connect() as conexion:
            filas = conexion.execute(
                select(tabla_fuentes)
                .where(tabla_fuentes.c.proyecto_id == proyecto_id)
                .order_by(tabla_fuentes.c.creado_en, tabla_fuentes.c.nombre)
            ).all()
        return [_fuente_de_fila(fila) for fila in filas]

    def obtener_fuente(self, fuente_id: str) -> Fuente | None:
        """Busca una fuente por su id.

        Args:
            fuente_id: id de la fuente.

        Returns:
            La fuente, o None si no existe.
        """
        with self.motor.connect() as conexion:
            fila = conexion.execute(
                select(tabla_fuentes).where(tabla_fuentes.c.id == fuente_id)
            ).first()
        return _fuente_de_fila(fila) if fila else None

    def borrar_fuente(self, fuente_id: str) -> None:
        """Borra una fuente con sus cargas, filas y nodo del lienzo.

        Args:
            fuente_id: id de la fuente a borrar.
        """
        with self.motor.begin() as conexion:
            conexion.execute(delete(tabla_fuentes).where(tabla_fuentes.c.id == fuente_id))

    # -- Cargas ----------------------------------------------------------

    def guardar_carga(self, carga: Carga, filas: list[dict]) -> None:
        """Añade una carga al historial de su fuente, con sus filas en bruto.

        Args:
            carga: carga a guardar; si ya existía, se actualiza y sus filas
                se sustituyen.
            filas: filas tal cual llegaron, en orden.
        """
        # Columnas de esta carga, en el orden en que llegaron: se
        # guardan una vez con la carga y cada fila va como lista de
        # valores (sin repetir nombres), sin reinterpretar el
        # historial con el esquema nuevo al recargar reordenado.
        columnas: list[str] = []
        for fila in filas:
            for nombre in fila:
                if nombre not in columnas:
                    columnas.append(nombre)
        columnas_json = json.dumps(columnas, ensure_ascii=False)
        with _sin_espacio_en_llano(), self.motor.begin() as conexion:
            existe = conexion.execute(
                select(tabla_cargas.c.orden).where(tabla_cargas.c.id == carga.id)
            ).first()
            if existe:
                orden = existe.orden
                conexion.execute(
                    update(tabla_cargas)
                    .where(tabla_cargas.c.id == carga.id)
                    .values(
                        fuente_id=carga.fuente_id,
                        fecha=_fecha_a_texto(carga.fecha),
                        num_filas=carga.num_filas,
                        aviso_total=carga.aviso_total,
                        columnas_json=columnas_json,
                    )
                )
                conexion.execute(
                    delete(tabla_filas_cargadas).where(tabla_filas_cargadas.c.carga_id == carga.id)
                )
            else:
                maximo = conexion.execute(
                    select(func.max(tabla_cargas.c.orden)).where(
                        tabla_cargas.c.fuente_id == carga.fuente_id
                    )
                ).scalar()
                orden = (maximo or 0) + 1
                conexion.execute(
                    insert(tabla_cargas).values(
                        id=carga.id,
                        fuente_id=carga.fuente_id,
                        fecha=_fecha_a_texto(carga.fecha),
                        num_filas=carga.num_filas,
                        aviso_total=carga.aviso_total,
                        orden=orden,
                        columnas_json=columnas_json,
                    )
                )
            # En trozos y sin repetir nombres de columna por fila.
            for inicio in range(0, len(filas), 5000):
                conexion.execute(
                    insert(tabla_filas_cargadas),
                    [
                        {
                            "carga_id": carga.id,
                            "orden": inicio + indice,
                            "datos_json": _fila_a_json(fila, columnas),
                        }
                        for indice, fila in enumerate(filas[inicio : inicio + 5000])
                    ],
                )

    def listar_cargas(self, fuente_id: str) -> list[Carga]:
        """Lista el historial de cargas de una fuente, en orden de llegada.

        Args:
            fuente_id: id de la fuente.

        Returns:
            Cargas de la más antigua a la más reciente.
        """
        with self.motor.connect() as conexion:
            filas = conexion.execute(
                select(tabla_cargas)
                .where(tabla_cargas.c.fuente_id == fuente_id)
                .order_by(tabla_cargas.c.orden)
            ).all()
        return [_carga_de_fila(fila) for fila in filas]

    def filas_de_carga(self, carga_id: str) -> list[dict]:
        """Devuelve las filas en bruto de una carga, en su orden original.

        Args:
            carga_id: id de la carga.

        Returns:
            Filas como dicts columna → valor tal cual llegó.
        """
        with self.motor.connect() as conexion:
            columnas = self._columnas_de_carga(conexion, carga_id)
            filas = conexion.execute(
                select(tabla_filas_cargadas.c.datos_json)
                .where(tabla_filas_cargadas.c.carga_id == carga_id)
                .order_by(tabla_filas_cargadas.c.orden)
            ).all()
        return [_fila_de_json(fila.datos_json, columnas) for fila in filas]

    @staticmethod
    def _columnas_de_carga(conexion: Any, carga_id: str) -> list[str] | None:
        """Nombres de columna de una carga: los suyos, o los de la fuente.

        Las cargas desde 0.11.12 guardan sus columnas; las anteriores
        (NULL) se leen con las columnas actuales de la fuente, como
        hasta ahora.
        """
        propias = conexion.execute(
            select(tabla_cargas.c.columnas_json).where(tabla_cargas.c.id == carga_id)
        ).scalar()
        if propias:
            try:
                columnas = json.loads(propias)
            except ValueError:
                columnas = None
            if isinstance(columnas, list) and all(isinstance(nombre, str) for nombre in columnas):
                return columnas
        columnas_json = conexion.execute(
            select(tabla_fuentes.c.columnas_json)
            .join(tabla_cargas, tabla_cargas.c.fuente_id == tabla_fuentes.c.id)
            .where(tabla_cargas.c.id == carga_id)
        ).scalar()
        if not columnas_json:
            return None
        return [columna.nombre for columna in _columnas_de_json(columnas_json)]

    def filas_de_carga_pagina(self, carga_id: str, limite: int, desde: int) -> list[dict]:
        """Devuelve solo una página de filas de una carga, en su orden.

        Args:
            carga_id: id de la carga.
            limite: máximo de filas a devolver.
            desde: primera fila a devolver, desde 0.

        Returns:
            Filas de la página como dicts columna → valor tal cual llegó.
        """
        with self.motor.connect() as conexion:
            columnas = self._columnas_de_carga(conexion, carga_id)
            filas = conexion.execute(
                select(tabla_filas_cargadas.c.datos_json)
                .where(tabla_filas_cargadas.c.carga_id == carga_id)
                .order_by(tabla_filas_cargadas.c.orden)
                .limit(limite)
                .offset(desde)
            ).all()
        return [_fila_de_json(fila.datos_json, columnas) for fila in filas]

    def ultima_carga(self, fuente_id: str) -> Carga | None:
        """Devuelve la carga más reciente de una fuente.

        Args:
            fuente_id: id de la fuente.

        Returns:
            La última carga del historial, o None si aún no hay ninguna.
        """
        with self.motor.connect() as conexion:
            fila = conexion.execute(
                select(tabla_cargas)
                .where(tabla_cargas.c.fuente_id == fuente_id)
                .order_by(tabla_cargas.c.orden.desc())
                .limit(1)
            ).first()
        return _carga_de_fila(fila) if fila else None

    def borrar_carga(self, carga_id: str) -> None:
        """Borra una carga del historial con sus filas en bruto.

        Es la pieza de la retención configurable: por defecto se conservan
        todas las cargas y solo se purga si el ajuste lo pide.

        Args:
            carga_id: id de la carga a borrar.
        """
        with self.motor.begin() as conexion:
            conexion.execute(delete(tabla_cargas).where(tabla_cargas.c.id == carga_id))

    # -- Flujo -----------------------------------------------------------

    def guardar_flujo(
        self, proyecto_id: str, nodos: list[Nodo], conexiones: list[Conexion]
    ) -> None:
        """Sustituye atómicamente los nodos y conexiones de un proyecto.

        Los nodos que continúan se actualizan en sitio y los que ya no están
        se borran con sus conexiones.

        Args:
            proyecto_id: id del proyecto dueño del flujo.
            nodos: nodos completos del lienzo.
            conexiones: conexiones completas del lienzo.
        """
        with self.motor.begin() as conexion:
            conexion.execute(
                delete(tabla_conexiones).where(tabla_conexiones.c.proyecto_id == proyecto_id)
            )
            ids_nuevos = [nodo.id for nodo in nodos]
            existentes = {
                fila.id
                for fila in conexion.execute(
                    select(tabla_nodos.c.id).where(tabla_nodos.c.proyecto_id == proyecto_id)
                ).all()
            }
            # Padres antes que hijos al guardar (FK padre_id) y sobrantes
            # hijos antes que sus cajas al borrar.
            ordenados = sorted(enumerate(nodos), key=lambda par: par[1].padre_id is not None)
            for orden, nodo in ordenados:
                valores = {
                    "id": nodo.id,
                    "proyecto_id": proyecto_id,
                    "tipo": nodo.tipo,
                    "accion": nodo.accion,
                    "fuente_id": nodo.fuente_id,
                    "nombre": nodo.nombre,
                    "nombre_propio": int(nodo.nombre_propio),
                    "parametros_json": json.dumps(dict(nodo.parametros), ensure_ascii=False),
                    "x": float(nodo.x),
                    "y": float(nodo.y),
                    "orden": orden,
                    "padre_id": nodo.padre_id,
                }
                if nodo.id in existentes:
                    conexion.execute(
                        update(tabla_nodos).where(tabla_nodos.c.id == nodo.id).values(**valores)
                    )
                else:
                    conexion.execute(insert(tabla_nodos).values(**valores))
            for solo_hijos in (True, False):
                borrado = delete(tabla_nodos).where(tabla_nodos.c.proyecto_id == proyecto_id)
                if ids_nuevos:
                    borrado = borrado.where(tabla_nodos.c.id.not_in(ids_nuevos))
                borrado = borrado.where(
                    tabla_nodos.c.padre_id.is_not(None)
                    if solo_hijos
                    else tabla_nodos.c.padre_id.is_(None)
                )
                conexion.execute(borrado)
            if conexiones:
                conexion.execute(
                    insert(tabla_conexiones),
                    [
                        {
                            "id": enlace.id,
                            "proyecto_id": proyecto_id,
                            "origen_id": enlace.origen_id,
                            "destino_id": enlace.destino_id,
                            "salida": enlace.salida,
                            "puerto": enlace.puerto,
                            "orden": orden,
                        }
                        for orden, enlace in enumerate(conexiones)
                    ],
                )

    def cargar_flujo(self, proyecto_id: str) -> tuple[list[Nodo], list[Conexion]]:
        """Carga los nodos y conexiones guardados de un proyecto.

        Args:
            proyecto_id: id del proyecto.

        Returns:
            Par (nodos, conexiones) en el orden en que se guardaron.
        """
        with self.motor.connect() as conexion:
            filas_nodos = conexion.execute(
                select(tabla_nodos)
                .where(tabla_nodos.c.proyecto_id == proyecto_id)
                .order_by(tabla_nodos.c.orden)
            ).all()
            filas_conexiones = conexion.execute(
                select(tabla_conexiones)
                .where(tabla_conexiones.c.proyecto_id == proyecto_id)
                .order_by(tabla_conexiones.c.orden)
            ).all()
        return (
            [_nodo_de_fila(fila) for fila in filas_nodos],
            [_conexion_de_fila(fila) for fila in filas_conexiones],
        )

    # -- Salidas ---------------------------------------------------------

    def guardar_salidas(self, proyecto_id: str, salidas: list[Salida]) -> None:
        """Sustituye atómicamente las salidas de un proyecto.

        Las salidas que continúan se actualizan en sitio (nombre y esquema
        guardado) sin borrar los informes que cuelgan de ellas; las que ya
        no están se borran con sus informes y copias.

        Args:
            proyecto_id: id del proyecto.
            salidas: salidas completas, con su esquema resultante.
        """
        with self.motor.begin() as conexion:
            ids_nuevos = [salida.id for salida in salidas]
            borrado = delete(tabla_salidas).where(tabla_salidas.c.proyecto_id == proyecto_id)
            if ids_nuevos:
                borrado = borrado.where(tabla_salidas.c.id.not_in(ids_nuevos))
            conexion.execute(borrado)
            existentes = {
                fila.id
                for fila in conexion.execute(
                    select(tabla_salidas.c.id).where(tabla_salidas.c.proyecto_id == proyecto_id)
                ).all()
            }
            for orden, salida in enumerate(salidas):
                valores = {
                    "id": salida.id,
                    "proyecto_id": proyecto_id,
                    "nodo_id": salida.nodo_id,
                    "nombre": salida.nombre,
                    "nombre_propio": int(salida.nombre_propio),
                    "esquema_json": _columnas_a_json(tuple(salida.esquema)),
                    "orden": orden,
                }
                if salida.id in existentes:
                    conexion.execute(
                        update(tabla_salidas)
                        .where(tabla_salidas.c.id == salida.id)
                        .values(**valores)
                    )
                else:
                    conexion.execute(insert(tabla_salidas).values(**valores))

    def listar_salidas(self, proyecto_id: str) -> list[Salida]:
        """Lista las salidas de un proyecto en orden del lienzo.

        Args:
            proyecto_id: id del proyecto.

        Returns:
            Salidas con su esquema guardado.
        """
        with self.motor.connect() as conexion:
            filas = conexion.execute(
                select(tabla_salidas)
                .where(tabla_salidas.c.proyecto_id == proyecto_id)
                .order_by(tabla_salidas.c.orden)
            ).all()
        return [_salida_de_fila(fila) for fila in filas]

    def obtener_salida(self, salida_id: str) -> Salida | None:
        """Busca una salida por su id.

        Args:
            salida_id: id de la salida.

        Returns:
            La salida con su esquema guardado, o None si no existe.
        """
        with self.motor.connect() as conexion:
            fila = conexion.execute(
                select(tabla_salidas).where(tabla_salidas.c.id == salida_id)
            ).first()
        return _salida_de_fila(fila) if fila else None

    # -- Informes --------------------------------------------------------

    def guardar_informe(self, informe: Informe) -> None:
        """Guarda un informe, creándolo o actualizándolo en sitio.

        Args:
            informe: informe a guardar.
        """
        with self.motor.begin() as conexion:
            existe = conexion.execute(
                select(tabla_informes.c.orden).where(tabla_informes.c.id == informe.id)
            ).first()
            if existe:
                orden = existe.orden
            else:
                maximo = conexion.execute(
                    select(func.max(tabla_informes.c.orden)).where(
                        tabla_informes.c.proyecto_id == informe.proyecto_id
                    )
                ).scalar()
                orden = (maximo or 0) + 1
            valores = {
                "id": informe.id,
                "proyecto_id": informe.proyecto_id,
                "salida_id": informe.salida_id,
                "pieza_id": informe.pieza_id,
                "nombre": informe.nombre,
                "agrupar_json": json.dumps(list(informe.agrupar), ensure_ascii=False),
                "medida": informe.medida,
                "campo_medida": informe.campo_medida,
                "creado_en": _fecha_a_texto(informe.creado_en),
                "orden": orden,
                "tipo": informe.tipo,
                "parametros_json": json.dumps(informe.parametros, ensure_ascii=False),
            }
            if existe:
                conexion.execute(
                    update(tabla_informes)
                    .where(tabla_informes.c.id == informe.id)
                    .values(**valores)
                )
            else:
                conexion.execute(insert(tabla_informes).values(**valores))

    def listar_informes(self, proyecto_id: str) -> list[Informe]:
        """Lista los informes de un proyecto en orden de creación.

        Args:
            proyecto_id: id del proyecto.

        Returns:
            Informes del proyecto.
        """
        with self.motor.connect() as conexion:
            filas = conexion.execute(
                select(tabla_informes)
                .where(tabla_informes.c.proyecto_id == proyecto_id)
                .order_by(tabla_informes.c.orden)
            ).all()
        return [_informe_de_fila(fila) for fila in filas]

    def borrar_informe(self, informe_id: str) -> None:
        """Borra un informe conservando el registro de sus copias.

        Args:
            informe_id: id del informe a borrar.
        """
        with self.motor.begin() as conexion:
            conexion.execute(delete(tabla_informes).where(tabla_informes.c.id == informe_id))

    def guardar_copia(self, copia: CopiaInforme, datos: list[dict]) -> None:
        """Congela una copia de informe con su fecha, destino y datos.

        Args:
            copia: copia a guardar; si ya existía, se actualiza.
            datos: filas de la tabla del informe en el momento de exportar.
        """
        with self.motor.begin() as conexion:
            existe = conexion.execute(
                select(tabla_copias_informe.c.orden).where(tabla_copias_informe.c.id == copia.id)
            ).first()
            if existe:
                orden = existe.orden
            else:
                maximo = conexion.execute(
                    select(func.max(tabla_copias_informe.c.orden)).where(
                        tabla_copias_informe.c.informe_id == copia.informe_id
                    )
                ).scalar()
                orden = (maximo or 0) + 1
            valores = {
                "id": copia.id,
                "informe_id": copia.informe_id,
                "proyecto_id": copia.proyecto_id,
                "informe_nombre": copia.informe_nombre,
                "fecha": _fecha_a_texto(copia.fecha),
                "destino": copia.destino,
                "formato": copia.formato,
                "datos_json": json.dumps(datos, ensure_ascii=False),
                "orden": orden,
            }
            if existe:
                conexion.execute(
                    update(tabla_copias_informe)
                    .where(tabla_copias_informe.c.id == copia.id)
                    .values(**valores)
                )
            else:
                conexion.execute(insert(tabla_copias_informe).values(**valores))

    def listar_copias(self, informe_id: str) -> list[CopiaInforme]:
        """Lista las copias congeladas de un informe, en orden de exportación.

        Args:
            informe_id: id del informe.

        Returns:
            Copias con fecha, destino y formato.
        """
        with self.motor.connect() as conexion:
            filas = conexion.execute(
                select(
                    tabla_copias_informe.c.id,
                    tabla_copias_informe.c.informe_id,
                    tabla_copias_informe.c.proyecto_id,
                    tabla_copias_informe.c.informe_nombre,
                    tabla_copias_informe.c.fecha,
                    tabla_copias_informe.c.destino,
                    tabla_copias_informe.c.formato,
                )
                .where(tabla_copias_informe.c.informe_id == informe_id)
                .order_by(tabla_copias_informe.c.orden)
            ).all()
        return [_copia_de_fila(fila) for fila in filas]

    def listar_copias_con_datos(self, informe_id: str) -> list[tuple[CopiaInforme, list[dict]]]:
        """Lista las copias de un informe con sus filas congeladas.

        Es la fuente real para comparar con el mes anterior en la
        tarjeta (0.10.49): solo se compara contra una copia fija ya
        guardada, nunca contra una cifra inventada.

        Args:
            informe_id: id del informe.

        Returns:
            Lista de (copia, filas congeladas) en orden de exportación.
        """
        with self.motor.connect() as conexion:
            filas = conexion.execute(
                select(
                    tabla_copias_informe.c.id,
                    tabla_copias_informe.c.informe_id,
                    tabla_copias_informe.c.proyecto_id,
                    tabla_copias_informe.c.informe_nombre,
                    tabla_copias_informe.c.fecha,
                    tabla_copias_informe.c.destino,
                    tabla_copias_informe.c.formato,
                    tabla_copias_informe.c.datos_json,
                )
                .where(tabla_copias_informe.c.informe_id == informe_id)
                .order_by(tabla_copias_informe.c.orden)
            ).all()
        resultado: list[tuple[CopiaInforme, list[dict]]] = []
        for fila in filas:
            try:
                datos = json.loads(fila.datos_json or "[]")
            except (TypeError, ValueError):
                datos = []
            if not isinstance(datos, list):
                datos = []
            resultado.append((_copia_de_fila(fila), [d for d in datos if isinstance(d, dict)]))
        return resultado

    def listar_copias_conservadas(self, proyecto_id: str) -> list[CopiaInforme]:
        """Lista copias cuyo informe ya se eliminó, en orden de exportación.

        Args:
            proyecto_id: id del proyecto.

        Returns:
            Copias conservadas como registro, con fecha y destino.
        """
        with self.motor.connect() as conexion:
            filas = conexion.execute(
                select(
                    tabla_copias_informe.c.id,
                    tabla_copias_informe.c.informe_id,
                    tabla_copias_informe.c.proyecto_id,
                    tabla_copias_informe.c.informe_nombre,
                    tabla_copias_informe.c.fecha,
                    tabla_copias_informe.c.destino,
                    tabla_copias_informe.c.formato,
                )
                .where(
                    tabla_copias_informe.c.proyecto_id == proyecto_id,
                    tabla_copias_informe.c.informe_id.is_(None),
                )
                .order_by(tabla_copias_informe.c.fecha, tabla_copias_informe.c.orden)
            ).all()
        return [_copia_de_fila(fila) for fila in filas]

    # -- Actividad -------------------------------------------------------

    def registrar_actividad(
        self, proyecto_id: str, texto: str, fecha: datetime,
        actor: Any = None,
    ) -> None:
        """Apunta un hecho reciente del proyecto, firmado (F7 G2).

        Args:
            proyecto_id: id del proyecto.
            texto: descripción breve en lenguaje llano.
            fecha: momento del hecho, consciente de zona.
            actor: quién lo hizo (``ActorRegistro``); sin actor la
                línea queda «sin registrar quién», como las de
                antes de F7, sin inventar firma.
        """
        with _sin_espacio_en_llano(), self.motor.begin() as conexion:
            conexion.execute(
                insert(tabla_actividad).values(
                    proyecto_id=proyecto_id,
                    fecha=_fecha_a_texto(fecha), texto=texto,
                    actor_tipo=getattr(actor, "tipo", None),
                    actor_cuenta_id=getattr(actor, "cuenta_id", None),
                    actor_correo=getattr(actor, "correo", None),
                    actor_rol=getattr(actor, "rol", None),
                )
            )

    def listar_actividad(self, proyecto_id: str, limite: int = 10) -> list[dict]:
        """Lista la actividad reciente de un proyecto, la última primero.

        Args:
            proyecto_id: id del proyecto.
            limite: máximo de hechos a devolver.

        Returns:
            Lista de {"fecha": datetime, "texto": str}.
        """
        with self.motor.connect() as conexion:
            filas = conexion.execute(
                select(tabla_actividad)
                .where(tabla_actividad.c.proyecto_id == proyecto_id)
                .order_by(tabla_actividad.c.id.desc())
                .limit(limite)
            ).all()
        return [
            {"fecha": _fecha_de_texto(fila.fecha), "texto": fila.texto,
             "actor_tipo": fila.actor_tipo,
             "actor_cuenta_id": fila.actor_cuenta_id,
             "actor_correo": fila.actor_correo,
             "actor_rol": fila.actor_rol}
            for fila in filas]

    def listar_actividad_con_id(self, proyecto_id: str) -> list[dict]:
        """Actividad del proyecto con su id, en orden de hecho.

        La purga de retención de avisos (F6 G6) necesita el id para
        borrar solo las líneas de aviso caducadas sin tocar la
        actividad ajena ni la de lo abierto.
        """
        with self.motor.connect() as conexion:
            filas = conexion.execute(
                select(tabla_actividad)
                .where(tabla_actividad.c.proyecto_id == proyecto_id)
                .order_by(tabla_actividad.c.id)
            ).all()
        return [
            {"id": fila.id, "fecha": _fecha_de_texto(fila.fecha),
             "texto": fila.texto,
             "actor_tipo": fila.actor_tipo,
             "actor_cuenta_id": fila.actor_cuenta_id,
             "actor_correo": fila.actor_correo,
             "actor_rol": fila.actor_rol}
            for fila in filas]

    # -- Registro con «quién» (F7 G2) ----------------------------------

    def guardar_hecho_registro(self, hecho: dict) -> dict:
        """Apunta un hecho estructurado y devuelve el guardado.

        El texto y el detalle llegan ya sin valores personales ni
        secretos (el servicio los limpia con la pieza pura de
        ``registro.py``); aquí se guarda tal cual se declara. Si
        guardar falla, la excepción sube y quien llama decide:
        no fingir el hecho o declarar el fallo de registro sin
        perder lo ya hecho (G2-14).
        """
        actor = hecho.get("actor")
        valores = {
            "fecha": _fecha_a_texto(hecho["fecha"]),
            "actor_tipo": getattr(actor, "tipo", None)
            or hecho.get("actor_tipo") or "sin_registrar",
            "actor_cuenta_id": getattr(actor, "cuenta_id", None)
            or hecho.get("actor_cuenta_id"),
            "actor_correo": getattr(actor, "correo", None)
            or hecho.get("actor_correo"),
            "actor_rol": getattr(actor, "rol", None)
            or hecho.get("actor_rol"),
            "tipo": hecho["tipo"],
            "texto": hecho["texto"],
            "proyecto_id": hecho.get("proyecto_id"),
            "panel_id": hecho.get("panel_id"),
            "objetivo_correo": hecho.get("objetivo_correo"),
            "resultado": hecho.get("resultado") or "hecho",
            "detalle_json": json.dumps(
                hecho.get("detalle") or {}, ensure_ascii=False),
        }
        with _sin_espacio_en_llano(), self.motor.begin() as conexion:
            resultado = conexion.execute(
                insert(tabla_registro).values(**valores))
            fila = conexion.execute(
                select(tabla_registro).where(
                    tabla_registro.c.id
                    == resultado.inserted_primary_key[0])
            ).first()
        return _hecho_registro_de_fila(fila)

    def listar_registro(
        self, proyecto_id: str | None = None,
        limite: int | None = None, desplazamiento: int = 0,
    ) -> list[dict]:
        """Hechos del registro, el último primero (orden real: id).

        Con ``proyecto_id`` solo los de ese proyecto; sin él, todo
        el registro de esta base (la cuenta o el equipo local).
        Dos hechos en el mismo minuto conservan su orden real
        porque manda el id autoincremental (G2-12).
        """
        consulta = select(tabla_registro)
        if proyecto_id is not None:
            consulta = consulta.where(
                tabla_registro.c.proyecto_id == proyecto_id)
        consulta = consulta.order_by(tabla_registro.c.id.desc())
        if limite is not None:
            consulta = consulta.limit(limite).offset(
                max(0, desplazamiento))
        with self.motor.connect() as conexion:
            filas = conexion.execute(consulta).all()
        return [_hecho_registro_de_fila(fila) for fila in filas]

    def contar_registro(
        self, proyecto_id: str | None = None,
    ) -> int:
        """Cuántos hechos hay, para declarar el acotado (G2-18)."""
        consulta = select(func.count()).select_from(tabla_registro)
        if proyecto_id is not None:
            consulta = consulta.where(
                tabla_registro.c.proyecto_id == proyecto_id)
        with self.motor.connect() as conexion:
            return int(conexion.execute(consulta).scalar() or 0)

    def fecha_mas_antigua_registro(
        self, proyecto_id: str | None = None,
    ) -> datetime | None:
        """Fecha del hecho entendido más antiguo, o ``None``.

        Para decir desde cuándo hay registro (G2-13) sin cargar
        la lista entera: se mira la fecha mínima guardada y, si
        no se entiende, se busca la primera que sí.
        """
        consulta = select(tabla_registro.c.fecha)
        if proyecto_id is not None:
            consulta = consulta.where(
                tabla_registro.c.proyecto_id == proyecto_id)
        with self.motor.connect() as conexion:
            fechas = [fila[0] for fila in conexion.execute(
                consulta.order_by(tabla_registro.c.fecha)).all()]
        for texto in fechas:
            try:
                return _fecha_de_texto(texto)
            except (ValueError, TypeError, AttributeError):
                continue
        return None

    def purgar_registro(self, corte: datetime) -> int:
        """Poda hechos anteriores al corte (D6: 12 meses, G2-13).

        Solo hechos con fecha entendida y anterior al corte: un
        hecho corrupto sin fecha legible no se borra a ciegas y
        la actividad del proyecto no se toca. Devuelve cuántos
        se podaron, para declararlo en la vista.
        """
        corte_texto = _fecha_a_texto(corte)
        with _sin_espacio_en_llano(), self.motor.begin() as conexion:
            filas = conexion.execute(
                select(tabla_registro.c.id, tabla_registro.c.fecha)
                .where(tabla_registro.c.fecha < corte_texto)).all()
            ids = []
            for fila in filas:
                try:
                    fecha = _fecha_de_texto(fila.fecha)
                except (ValueError, TypeError, AttributeError):
                    continue
                if fecha < corte:
                    ids.append(fila.id)
            if not ids:
                return 0
            resultado = conexion.execute(
                delete(tabla_registro).where(
                    tabla_registro.c.id.in_(ids)))
            return int(resultado.rowcount or 0)

    def borrar_hecho_registro(self, hecho_id: int) -> None:
        """Retira un hecho recién guardado (compensación G2-14).

        Solo para deshacer un hecho cuyo acto gemelo no se pudo
        completar, como en el registro de avisos F6: sin las dos
        huellas, ninguna.
        """
        with _sin_espacio_en_llano(), self.motor.begin() as conexion:
            conexion.execute(
                delete(tabla_registro).where(
                    tabla_registro.c.id == hecho_id))

    # -- Ejecuciones y resultados ----------------------------------------

    def guardar_ejecucion(self, ejecucion: Ejecucion, resultados: list[ResultadoPaso]) -> None:
        """Guarda una ejecución con sus resultados en una transacción.

        Retención: se conservan las filas de las últimas 2 huellas
        completadas por paso (la vigente y la anterior, para enseñar el
        resultado antiguo marcado como tal); el registro de ejecuciones
        se conserva mientras viva el proyecto. Un intento fallido no
        pisa el último resultado bueno.

        Args:
            ejecucion: ejecución terminada (o detenida) con su registro.
            resultados: resultado por paso de esta ejecución.
        """
        with _sin_espacio_en_llano(), self.motor.begin() as conexion:
            existe = conexion.execute(
                select(tabla_ejecuciones.c.orden).where(tabla_ejecuciones.c.id == ejecucion.id)
            ).first()
            if existe:
                orden_ejecucion = existe.orden
            else:
                maximo = conexion.execute(
                    select(func.max(tabla_ejecuciones.c.orden)).where(
                        tabla_ejecuciones.c.proyecto_id == ejecucion.proyecto_id
                    )
                ).scalar()
                orden_ejecucion = (maximo or 0) + 1
            valores = {
                "id": ejecucion.id,
                "proyecto_id": ejecucion.proyecto_id,
                "estado": ejecucion.estado,
                "iniciada_en": _fecha_a_texto(ejecucion.iniciada_en),
                "terminada_en": (
                    _fecha_a_texto(ejecucion.terminada_en) if ejecucion.terminada_en else None
                ),
                "duracion_ms": ejecucion.duracion_ms,
                "resumen_json": json.dumps(_codificar_valor(ejecucion.resumen), ensure_ascii=False),
                "registro_json": json.dumps(
                    _codificar_valor(list(ejecucion.registro)), ensure_ascii=False
                ),
                "orden": orden_ejecucion,
            }
            if existe:
                conexion.execute(
                    update(tabla_ejecuciones)
                    .where(tabla_ejecuciones.c.id == ejecucion.id)
                    .values(**valores)
                )
                conexion.execute(
                    delete(tabla_resultados_paso).where(
                        tabla_resultados_paso.c.ejecucion_id == ejecucion.id
                    )
                )
            else:
                conexion.execute(insert(tabla_ejecuciones).values(**valores))
            maximo = conexion.execute(
                select(func.max(tabla_resultados_paso.c.orden)).where(
                    tabla_resultados_paso.c.proyecto_id == ejecucion.proyecto_id
                )
            ).scalar()
            orden = (maximo or 0) + 1
            for resultado in resultados:
                if resultado.reutilizado and resultado.estado in (
                    "completado",
                    "parcial",
                ):
                    # Ya estaba guardado y al día: no se duplica su
                    # almacén; el registro de la ejecución lo cuenta.
                    continue
                conexion.execute(
                    insert(tabla_resultados_paso).values(
                        id=resultado.id,
                        proyecto_id=resultado.proyecto_id,
                        ejecucion_id=resultado.ejecucion_id,
                        nodo_id=resultado.nodo_id,
                        salida_id=resultado.salida_id,
                        huella=resultado.huella,
                        componentes_json=json.dumps(
                            _codificar_valor(resultado.componentes), ensure_ascii=False
                        ),
                        estado=resultado.estado,
                        columnas_json=_columnas_a_json(tuple(resultado.columnas)),
                        filas_entrada=resultado.filas_entrada,
                        filas_salida=resultado.filas_salida,
                        total_filas_error=resultado.total_filas_error,
                        errores_previos=resultado.errores_previos,
                        descartadas=resultado.descartadas,
                        avisos_json=json.dumps(list(resultado.avisos), ensure_ascii=False),
                        completo=1 if resultado.completo else 0,
                        bytes_guardados=resultado.bytes_guardados,
                        duracion_ms=resultado.duracion_ms,
                        reutilizado=1 if resultado.reutilizado else 0,
                        creado_en=_fecha_a_texto(resultado.creado_en),
                        orden=orden,
                    )
                )
                orden += 1
                nombres = [columna.nombre for columna in resultado.columnas]
                filas_guardadas = [
                    {
                        "resultado_id": resultado.id,
                        "clase": "correcta",
                        "orden": indice,
                        "datos_json": _fila_a_json(fila, nombres),
                    }
                    for indice, fila in enumerate(resultado.filas)
                ] + [
                    {
                        "resultado_id": resultado.id,
                        "clase": "error",
                        "orden": indice,
                        "datos_json": _fila_a_json(fila),
                    }
                    for indice, fila in enumerate(resultado.filas_error)
                ]
                # En trozos: una salida de un millón de filas no debe
                # construir una sola sentencia gigante.
                for inicio in range(0, len(filas_guardadas), 5000):
                    conexion.execute(
                        insert(tabla_filas_resultado),
                        filas_guardadas[inicio : inicio + 5000],
                    )
            self._podar_resultados(conexion, ejecucion.proyecto_id)
        # Fuera de la transacción: las páginas podadas vuelven al disco
        # en bases nuevas, para que el archivo no crezca sin límite.
        self._devolver_paginas()

    @staticmethod
    def _podar_resultados(conexion: Any, proyecto_id: str) -> None:
        """Conserva las últimas 2 huellas completadas por paso.

        Los intentos en error u omitidos se conservan solo el último por
        paso: sirven para decir «falló con esta configuración» sin
        acumular historial de fallos.
        """
        filas = conexion.execute(
            select(
                tabla_resultados_paso.c.id,
                tabla_resultados_paso.c.nodo_id,
                tabla_resultados_paso.c.huella,
                tabla_resultados_paso.c.estado,
            )
            .where(tabla_resultados_paso.c.proyecto_id == proyecto_id)
            .order_by(tabla_resultados_paso.c.orden.desc())
        ).all()
        huellas_vistas: dict[str, list[str]] = {}
        intento_visto: set[str] = set()
        sobran: list[str] = []
        for fila in filas:
            if fila.estado in ("completado", "parcial"):
                vistas = huellas_vistas.setdefault(fila.nodo_id, [])
                if fila.huella in vistas or len(vistas) >= 2:
                    sobran.append(fila.id)
                else:
                    vistas.append(fila.huella)
            elif fila.nodo_id in intento_visto:
                sobran.append(fila.id)
            else:
                intento_visto.add(fila.nodo_id)
        if sobran:
            conexion.execute(
                delete(tabla_resultados_paso).where(tabla_resultados_paso.c.id.in_(sobran))
            )

    def listar_ejecuciones(self, proyecto_id: str, limite: int = 20) -> list[Ejecucion]:
        """Ejecuciones del proyecto, de la más reciente a la más antigua.

        Args:
            proyecto_id: id del proyecto.
            limite: cuántas como máximo.

        Returns:
            Ejecuciones con resumen y registro por pasos.
        """
        with self.motor.connect() as conexion:
            filas = conexion.execute(
                select(tabla_ejecuciones)
                .where(tabla_ejecuciones.c.proyecto_id == proyecto_id)
                .order_by(tabla_ejecuciones.c.orden.desc())
                .limit(limite)
            ).all()
        return [_ejecucion_de_fila(fila) for fila in filas]

    def ultima_ejecucion(self, proyecto_id: str) -> Ejecucion | None:
        """Última ejecución del proyecto, o ``None`` si nunca se ejecutó.

        Args:
            proyecto_id: id del proyecto.

        Returns:
            La ejecución más reciente.
        """
        ejecuciones = self.listar_ejecuciones(proyecto_id, limite=1)
        return ejecuciones[0] if ejecuciones else None

    def listar_resultados_paso(
        self, proyecto_id: str, *, incluir_filas: bool = False
    ) -> list[ResultadoPaso]:
        """Resultados guardados del proyecto, del más reciente al antiguo.

        Args:
            proyecto_id: id del proyecto.
            incluir_filas: si se cargan también las filas guardadas; sin
                ellas, solo metadatos y conteos exactos.

        Returns:
            Resultados por paso (últimas 2 huellas completadas y último
            intento por paso).
        """
        with self.motor.connect() as conexion:
            filas = conexion.execute(
                select(tabla_resultados_paso)
                .where(tabla_resultados_paso.c.proyecto_id == proyecto_id)
                .order_by(tabla_resultados_paso.c.orden.desc())
            ).all()
            if not incluir_filas:
                return [_resultado_paso_de_fila(fila, (), ()) for fila in filas]
            return [
                _resultado_paso_de_fila(fila, *self._filas_de_resultado(conexion, fila))
                for fila in filas
            ]

    @staticmethod
    def _filas_de_resultado(conexion: Any, fila: Any) -> tuple[tuple, tuple]:
        """Filas buenas y de error guardadas de un resultado."""
        nombres = [columna.nombre for columna in _columnas_de_json(fila.columnas_json)]
        guardadas = conexion.execute(
            select(tabla_filas_resultado.c.clase, tabla_filas_resultado.c.datos_json)
            .where(tabla_filas_resultado.c.resultado_id == fila.id)
            .order_by(tabla_filas_resultado.c.clase, tabla_filas_resultado.c.orden)
        ).all()
        buenas = tuple(
            _fila_de_json(guardada.datos_json, nombres)
            for guardada in guardadas
            if guardada.clase == "correcta"
        )
        errores = tuple(
            _fila_de_json(guardada.datos_json)
            for guardada in guardadas
            if guardada.clase == "error"
        )
        return buenas, errores

    def filas_de_resultado_pagina(
        self, resultado_id: str, limite: int
    ) -> list[dict]:
        """Primeras filas buenas guardadas de un resultado, acotadas.

        Muestra para mirar forma de valores sin cargar el resultado
        entero (F8 G2, cuello de /proteccion con 100.000 filas).
        """
        with self.motor.connect() as conexion:
            fila = conexion.execute(
                select(tabla_resultados_paso.c.columnas_json).where(
                    tabla_resultados_paso.c.id == resultado_id)
            ).first()
            if fila is None:
                return []
            nombres = [columna.nombre for columna in
                       _columnas_de_json(fila.columnas_json)]
            guardadas = conexion.execute(
                select(tabla_filas_resultado.c.datos_json)
                .where(tabla_filas_resultado.c.resultado_id
                       == resultado_id)
                .where(tabla_filas_resultado.c.clase == "correcta")
                .order_by(tabla_filas_resultado.c.orden)
                .limit(max(0, limite))
            ).all()
        return [_fila_de_json(g.datos_json, nombres)
                for g in guardadas]

    def filas_de_resultado_muestra(
            self, resultado_id: str, indices: list[int]) -> list[dict]:
        """Filas buenas guardadas en esos índices, sin cargar el resto.

        Muestra guardada declarada de una salida que supera el tope
        seguro (F8 G3 corrección): viajan solo las filas pedidas.
        """
        if not indices:
            return []
        with self.motor.connect() as conexion:
            fila = conexion.execute(
                select(tabla_resultados_paso.c.columnas_json).where(
                    tabla_resultados_paso.c.id == resultado_id)
            ).first()
            if fila is None:
                return []
            nombres = [columna.nombre for columna in
                       _columnas_de_json(fila.columnas_json)]
            guardadas = conexion.execute(
                select(tabla_filas_resultado.c.orden,
                       tabla_filas_resultado.c.datos_json)
                .where(tabla_filas_resultado.c.resultado_id
                       == resultado_id)
                .where(tabla_filas_resultado.c.clase == "correcta")
                .where(tabla_filas_resultado.c.orden.in_(indices))
                .order_by(tabla_filas_resultado.c.orden)
            ).all()
        return [_fila_de_json(g.datos_json, nombres) for g in guardadas]

    def iterar_filas_de_resultado(self, resultado_id: str):
        """Filas buenas guardadas en flujo, una a una (agregar G3).

        Una salida de un millón se agrega en una pasada sin cargar
        un millón de dicts en memoria a la vez.
        """
        with self.motor.connect() as conexion:
            fila = conexion.execute(
                select(tabla_resultados_paso.c.columnas_json).where(
                    tabla_resultados_paso.c.id == resultado_id)
            ).first()
            if fila is None:
                return
            nombres = [columna.nombre for columna in
                       _columnas_de_json(fila.columnas_json)]
            # En flujo de verdad (corrección 4 G3 D-1): yield_per
            # no trae el millón entero a memoria de golpe y la
            # pasada única del agregado no paga el dict de columnas
            # que no mira nadie fila a fila más allá de _fila_de_json.
            resultado = conexion.execute(
                select(tabla_filas_resultado.c.datos_json)
                .where(tabla_filas_resultado.c.resultado_id
                       == resultado_id)
                .where(tabla_filas_resultado.c.clase == "correcta")
                .order_by(tabla_filas_resultado.c.orden)
            ).yield_per(5000)
            for guardada in resultado:
                yield _fila_de_json(guardada[0], nombres)

    def resultado_por_huella(
        self, proyecto_id: str, nodo_id: str, huella: str, *, incluir_filas: bool = True
    ) -> ResultadoPaso | None:
        """Resultado guardado (completado o parcial) con esa huella exacta.

        Args:
            proyecto_id: id del proyecto.
            nodo_id: id del nodo.
            huella: huella de vigencia buscada.
            incluir_filas: si es ``False``, solo metadatos y conteos
                exactos, sin cargar las filas (0.9.8: planificar una
                ejecución no debe leer 100.000 filas por paso si nadie
                las va a usar).

        Returns:
            El resultado guardado, o ``None``.
        """
        with self.motor.connect() as conexion:
            fila = conexion.execute(
                select(tabla_resultados_paso)
                .where(
                    tabla_resultados_paso.c.proyecto_id == proyecto_id,
                    tabla_resultados_paso.c.nodo_id == nodo_id,
                    tabla_resultados_paso.c.huella == huella,
                    tabla_resultados_paso.c.estado.in_(("completado", "parcial")),
                )
                .order_by(tabla_resultados_paso.c.orden.desc())
                .limit(1)
            ).first()
            if fila is None:
                return None
            if not incluir_filas:
                return _resultado_paso_de_fila(fila, (), ())
            return _resultado_paso_de_fila(fila, *self._filas_de_resultado(conexion, fila))

    def cerrar_ejecuciones_interrumpidas(
        self, fecha: datetime, excluir_ids: tuple[str, ...] = ()
    ) -> None:
        """Marca como detenidas las ejecuciones que quedaron «ejecutando».

        Si la aplicación se cerró a mitad, al volver no debe fingir que
        sigue ejecutando: queda detenida y los resultados anteriores
        intactos y etiquetados.

        Args:
            fecha: momento del cierre (UTC consciente de zona).
            excluir_ids: ejecuciones concretas (por su id) que este
                mismo proceso está ejecutando ahora (G3.2, relevo):
                están vivas en esta ventana y no se marcan
                detenidas. La exclusión es por ejecución, nunca por
                proyecto: una huérfana «ejecutando» del mismo
                proyecto que una propia en curso sí se cierra.
        """
        sentencia = update(tabla_ejecuciones).where(
            tabla_ejecuciones.c.estado == "ejecutando")
        if excluir_ids:
            sentencia = sentencia.where(
                tabla_ejecuciones.c.id.not_in(excluir_ids))
        with self.motor.begin() as conexion:
            conexion.execute(
                sentencia.values(
                    estado="detenida", terminada_en=_fecha_a_texto(fecha))
            )

    def liberar_resultados(self, proyecto_id: str) -> int:
        """Borra los resultados guardados del proyecto, no el registro.

        Args:
            proyecto_id: id del proyecto.

        Returns:
            Bytes que ocupaban las filas guardadas liberadas.
        """
        with _sin_espacio_en_llano(), self.motor.begin() as conexion:
            total = conexion.execute(
                select(func.sum(tabla_resultados_paso.c.bytes_guardados)).where(
                    tabla_resultados_paso.c.proyecto_id == proyecto_id
                )
            ).scalar()
            conexion.execute(
                delete(tabla_resultados_paso).where(
                    tabla_resultados_paso.c.proyecto_id == proyecto_id
                )
            )
        self._devolver_paginas()
        return int(total or 0)

    # -- Banco de construcción de resultados (0.10.42) -------------------

    def guardar_banco(
        self, proyecto_id: str, piezas: list[PiezaBanco], cables: list[CableBanco]
    ) -> None:
        """Sustituye atómicamente el grafo del banco de un proyecto.

        Las piezas que continúan se actualizan en sitio para conservar
        su último resultado guardado (la huella decide si sigue al día
        o queda desactualizado); las que ya no están se borran con sus
        cables y resultados en cascada.

        Args:
            proyecto_id: id del proyecto.
            piezas: piezas completas del banco.
            cables: cables completos entre piezas.
        """
        with _sin_espacio_en_llano(), self.motor.begin() as conexion:
            ids_nuevos = [pieza.id for pieza in piezas]
            borrado = delete(tabla_analisis_piezas).where(
                tabla_analisis_piezas.c.proyecto_id == proyecto_id
            )
            if ids_nuevos:
                borrado = borrado.where(tabla_analisis_piezas.c.id.not_in(ids_nuevos))
            conexion.execute(borrado)
            existentes = {
                fila.id
                for fila in conexion.execute(
                    select(tabla_analisis_piezas.c.id).where(
                        tabla_analisis_piezas.c.proyecto_id == proyecto_id
                    )
                ).all()
            }
            for orden, pieza in enumerate(piezas):
                valores = {
                    "id": pieza.id,
                    "proyecto_id": proyecto_id,
                    "tipo": pieza.tipo,
                    "nombre": pieza.nombre,
                    "parametros_json": json.dumps(
                        pieza.parametros, ensure_ascii=False, default=str
                    ),
                    "x": pieza.x,
                    "y": pieza.y,
                    "orden": orden,
                }
                if pieza.id in existentes:
                    conexion.execute(
                        update(tabla_analisis_piezas)
                        .where(tabla_analisis_piezas.c.id == pieza.id)
                        .values(**valores)
                    )
                else:
                    conexion.execute(insert(tabla_analisis_piezas).values(**valores))
            conexion.execute(
                delete(tabla_analisis_conexiones).where(
                    tabla_analisis_conexiones.c.proyecto_id == proyecto_id
                )
            )
            for orden, cable in enumerate(cables):
                conexion.execute(
                    insert(tabla_analisis_conexiones).values(
                        id=cable.id,
                        proyecto_id=proyecto_id,
                        origen_id=cable.origen_id,
                        destino_id=cable.destino_id,
                        puerto_origen=cable.puerto_origen,
                        puerto_destino=cable.puerto_destino,
                        orden=orden,
                    )
                )

    def cargar_banco(self, proyecto_id: str) -> tuple[list[PiezaBanco], list[CableBanco]]:
        """Piezas y cables del banco de un proyecto, en su orden.

        Args:
            proyecto_id: id del proyecto.

        Returns:
            Tupla (piezas, cables); listas vacías si el banco está vacío.
        """
        with self.motor.connect() as conexion:
            piezas = conexion.execute(
                select(tabla_analisis_piezas)
                .where(tabla_analisis_piezas.c.proyecto_id == proyecto_id)
                .order_by(tabla_analisis_piezas.c.orden)
            ).all()
            cables = conexion.execute(
                select(tabla_analisis_conexiones)
                .where(tabla_analisis_conexiones.c.proyecto_id == proyecto_id)
                .order_by(tabla_analisis_conexiones.c.orden)
            ).all()
        return (
            [_pieza_banco_de_fila(fila) for fila in piezas],
            [_cable_banco_de_fila(fila) for fila in cables],
        )

    def guardar_resultados_banco(self, resultados: list[ResultadoPiezaBanco]) -> None:
        """Guarda el último resultado de cada pieza ejecutada.

        Un resultado nuevo sustituye al anterior de su pieza: lo que
        manda para la vigencia es la huella, no el historial.

        Args:
            resultados: resultados recién calculados.
        """
        if not resultados:
            return
        with _sin_espacio_en_llano(), self.motor.begin() as conexion:
            for orden, resultado in enumerate(resultados):
                conexion.execute(
                    delete(tabla_analisis_resultados).where(
                        tabla_analisis_resultados.c.pieza_id == resultado.pieza_id
                    )
                )
                conexion.execute(
                    insert(tabla_analisis_resultados).values(
                        id=resultado.id,
                        proyecto_id=resultado.proyecto_id,
                        pieza_id=resultado.pieza_id,
                        huella=resultado.huella,
                        estado=resultado.estado,
                        datos_json=json.dumps(
                            _codificar_valor(resultado.datos),
                            ensure_ascii=False,
                            default=str,
                        ),
                        creado_en=_fecha_a_texto(resultado.creado_en),
                        orden=orden,
                    )
                )

    def listar_resultados_banco(self, proyecto_id: str) -> list[ResultadoPiezaBanco]:
        """Último resultado guardado de cada pieza del banco.

        Args:
            proyecto_id: id del proyecto.

        Returns:
            Resultados guardados, uno por pieza como máximo.
        """
        with self.motor.connect() as conexion:
            filas = conexion.execute(
                select(tabla_analisis_resultados)
                .where(tabla_analisis_resultados.c.proyecto_id == proyecto_id)
                .order_by(tabla_analisis_resultados.c.orden)
            ).all()
        resultados = []
        for fila in filas:
            resultado = _resultado_pieza_de_fila(fila)
            resultado = ResultadoPiezaBanco(
                id=resultado.id,
                proyecto_id=resultado.proyecto_id,
                pieza_id=resultado.pieza_id,
                huella=resultado.huella,
                estado=resultado.estado,
                datos=_decodificar_valor(resultado.datos),
                creado_en=resultado.creado_en,
            )
            resultados.append(resultado)
        return resultados

    def guardar_componente_banco(self, componente: ComponenteBanco) -> None:
        """Guarda un componente propio del banco, creándolo o en sitio.

        Args:
            componente: componente con su definición declarativa.
        """
        with _sin_espacio_en_llano(), self.motor.begin() as conexion:
            existe = conexion.execute(
                select(tabla_analisis_componentes.c.orden).where(
                    tabla_analisis_componentes.c.id == componente.id
                )
            ).first()
            if existe:
                orden = existe.orden
            else:
                maximo = conexion.execute(
                    select(func.max(tabla_analisis_componentes.c.orden)).where(
                        tabla_analisis_componentes.c.proyecto_id == componente.proyecto_id
                    )
                ).scalar()
                orden = (maximo or 0) + 1
            valores = {
                "id": componente.id,
                "proyecto_id": componente.proyecto_id,
                "nombre": componente.nombre,
                "definicion_json": json.dumps(
                    componente.definicion, ensure_ascii=False, default=str
                ),
                "creado_en": _fecha_a_texto(componente.creado_en),
                "orden": orden,
            }
            if existe:
                conexion.execute(
                    update(tabla_analisis_componentes)
                    .where(tabla_analisis_componentes.c.id == componente.id)
                    .values(**valores)
                )
            else:
                conexion.execute(insert(tabla_analisis_componentes).values(**valores))

    def listar_componentes_banco(self, proyecto_id: str) -> list[ComponenteBanco]:
        """Componentes propios guardados en el proyecto, en orden.

        Args:
            proyecto_id: id del proyecto.

        Returns:
            Componentes reutilizables de la paleta del banco.
        """
        with self.motor.connect() as conexion:
            filas = conexion.execute(
                select(tabla_analisis_componentes)
                .where(tabla_analisis_componentes.c.proyecto_id == proyecto_id)
                .order_by(tabla_analisis_componentes.c.orden)
            ).all()
        return [_componente_banco_de_fila(fila) for fila in filas]

    def borrar_componente_banco(self, componente_id: str) -> None:
        """Borra un componente propio guardado.

        Args:
            componente_id: id del componente a borrar.
        """
        with self.motor.begin() as conexion:
            conexion.execute(
                delete(tabla_analisis_componentes).where(
                    tabla_analisis_componentes.c.id == componente_id
                )
            )

    # -- Programación automática (0.10.55) -------------------------------

    def guardar_programacion(self, programacion: Programacion) -> None:
        """Guarda una programación, creándola o actualizándola en sitio.

        Args:
            programacion: programación con su horario y su próxima vez.
        """
        with _sin_espacio_en_llano(), self.motor.begin() as conexion:
            existe = conexion.execute(
                select(tabla_programaciones.c.orden).where(
                    tabla_programaciones.c.id == programacion.id
                )
            ).first()
            if existe:
                orden = existe.orden
            else:
                maximo = conexion.execute(
                    select(func.max(tabla_programaciones.c.orden)).where(
                        tabla_programaciones.c.proyecto_id == programacion.proyecto_id
                    )
                ).scalar()
                orden = (maximo or 0) + 1
            horario = programacion.horario
            valores = {
                "id": programacion.id,
                "proyecto_id": programacion.proyecto_id,
                "nombre": programacion.nombre,
                "frecuencia": horario.frecuencia,
                "hora": horario.hora,
                "minuto": horario.minuto,
                "dia_semana": horario.dia_semana,
                "dia_mes": horario.dia_mes,
                "horas_json": json.dumps(horario.horas_texto),
                "destino_carpeta": (
                    programacion.destino.carpeta
                    if programacion.destino else None),
                "destino_salida_id": (
                    programacion.destino.salida_id
                    if programacion.destino else None),
                "destino_formato": (
                    programacion.destino.formato
                    if programacion.destino else None),
                "destino_personales": (
                    1 if programacion.destino.incluir_personales else 0
                ) if programacion.destino else None,
                "destino_version": programacion.destino_version,
                "activa": 1 if programacion.activa else 0,
                "creada_en": _fecha_a_texto(programacion.creada_en),
                "proxima_en": (
                    _fecha_a_texto(programacion.proxima_en) if programacion.proxima_en else None
                ),
                "ultima_en": (
                    _fecha_a_texto(programacion.ultima_en) if programacion.ultima_en else None
                ),
                "orden": orden,
            }
            if existe:
                conexion.execute(
                    update(tabla_programaciones)
                    .where(tabla_programaciones.c.id == programacion.id)
                    .values(**valores)
                )
            else:
                conexion.execute(insert(tabla_programaciones).values(**valores))

    def listar_programaciones(self, proyecto_id: str) -> list[Programacion]:
        """Programaciones legibles de un proyecto, en orden de creación.

        Una fila ilegible (corrupta o editada a mano) se salta sin
        tumbar el listado ni bloquear a las demás del proyecto;
        queda declarada en ``listar_programaciones_ilegibles`` para
        enseñarla y poder borrarla, y no se toca sola.

        Args:
            proyecto_id: id del proyecto.

        Returns:
            Programaciones guardadas legibles, activas y pausadas.
        """
        with self.motor.connect() as conexion:
            filas = conexion.execute(
                select(tabla_programaciones)
                .where(tabla_programaciones.c.proyecto_id == proyecto_id)
                .order_by(tabla_programaciones.c.orden)
            ).all()
        return _programaciones_de_filas(filas)[0]

    def listar_programaciones_ilegibles(
            self, proyecto_id: str) -> list[dict]:
        """Filas ilegibles de un proyecto, declaradas para borrarlas.

        Args:
            proyecto_id: id del proyecto.

        Returns:
            Dicts con ``id`` y ``nombre`` (si se lee) de cada fila
            que no se puede traducir a programación.
        """
        with self.motor.connect() as conexion:
            filas = conexion.execute(
                select(tabla_programaciones)
                .where(tabla_programaciones.c.proyecto_id == proyecto_id)
                .order_by(tabla_programaciones.c.orden)
            ).all()
        return _programaciones_de_filas(filas)[1]

    def listar_programaciones_activas(self) -> list[Programacion]:
        """Todas las programaciones activas, para revisar si toca alguna.

        Una fila ilegible (editada a mano o corrupta más allá de la
        lista de horas, que ya cae a su primera hora) se salta solo
        en esta revisión: no deja sin ejecutar a las demás en cada
        pasada; la fila no se borra ni se toca.

        Returns:
            Programaciones activas de todos los proyectos.
        """
        with self.motor.connect() as conexion:
            filas = conexion.execute(
                select(tabla_programaciones)
                .where(tabla_programaciones.c.activa == 1)
                .order_by(tabla_programaciones.c.proxima_en)
            ).all()
        return _programaciones_de_filas(filas)[0]

    def borrar_programacion(self, programacion_id: str) -> None:
        """Borra una programación y su historial en cascada.

        Args:
            programacion_id: id de la programación a borrar.
        """
        with self.motor.begin() as conexion:
            conexion.execute(
                delete(tabla_programaciones).where(tabla_programaciones.c.id == programacion_id)
            )

    def guardar_ejecucion_programada(self, ejecucion: EjecucionProgramada) -> None:
        """Guarda una vez del historial, creándola o cerrándola en sitio.

        Si la programación se borró durante la ejecución, su historial
        se borró con ella a propósito: no se resucita una vez huérfana
        ni revienta la clave foránea en el hilo programador.

        Args:
            ejecucion: la vez que tocaba o se probó, con su resultado.
        """
        with _sin_espacio_en_llano(), self.motor.begin() as conexion:
            sigue = conexion.execute(
                select(tabla_programaciones.c.id).where(
                    tabla_programaciones.c.id == ejecucion.programacion_id
                )
            ).first()
            if sigue is None:
                return
            existe = conexion.execute(
                select(tabla_ejecuciones_programadas.c.orden).where(
                    tabla_ejecuciones_programadas.c.id == ejecucion.id
                )
            ).first()
            if existe:
                orden = existe.orden
            else:
                maximo = conexion.execute(
                    select(func.max(tabla_ejecuciones_programadas.c.orden)).where(
                        tabla_ejecuciones_programadas.c.programacion_id == ejecucion.programacion_id
                    )
                ).scalar()
                orden = (maximo or 0) + 1
            valores = {
                "id": ejecucion.id,
                "programacion_id": ejecucion.programacion_id,
                "proyecto_id": ejecucion.proyecto_id,
                "origen": ejecucion.origen,
                "prevista_para": _fecha_a_texto(ejecucion.prevista_para),
                "estado": ejecucion.estado,
                "iniciada_en": (
                    _fecha_a_texto(ejecucion.iniciada_en) if ejecucion.iniciada_en else None
                ),
                "terminada_en": (
                    _fecha_a_texto(ejecucion.terminada_en) if ejecucion.terminada_en else None
                ),
                "resumen": ejecucion.resumen,
                "error": ejecucion.error,
                "destino_archivo": ejecucion.destino_archivo,
                "destino_error": ejecucion.destino_error,
                "destino_version": ejecucion.destino_version,
                "orden": orden,
            }
            if existe:
                conexion.execute(
                    update(tabla_ejecuciones_programadas)
                    .where(tabla_ejecuciones_programadas.c.id == ejecucion.id)
                    .values(**valores)
                )
            else:
                conexion.execute(insert(tabla_ejecuciones_programadas).values(**valores))

    def listar_ejecuciones_programadas(
        self, programacion_id: str, limite: int = 20
    ) -> list[EjecucionProgramada]:
        """Historial de una programación, de lo más reciente a lo antiguo.

        Args:
            programacion_id: id de la programación.
            limite: cuántas veces como máximo se devuelven.

        Returns:
            Las últimas veces que tocó o se probó, con su resultado.
        """
        with self.motor.connect() as conexion:
            filas = conexion.execute(
                select(tabla_ejecuciones_programadas)
                .where(tabla_ejecuciones_programadas.c.programacion_id == programacion_id)
                .order_by(tabla_ejecuciones_programadas.c.orden.desc())
                .limit(limite)
            ).all()
        return [_ejecucion_programada_de_fila(fila) for fila in filas]

    def cerrar_ejecuciones_programadas_interrumpidas(
        self, fecha: datetime, excluir_ids: tuple[str, ...] = ()
    ) -> None:
        """Cierra en llano las veces que quedaron «en curso» al pararse.

        Lo llama solo quien es dueño del programador (G3.2): si el
        programador vive en otro proceso, su pasada en curso es suya
        y no se marca interrumpida al abrir la aplicación.

        Args:
            fecha: instante del arranque que detecta la interrupción.
            excluir_ids: veces que este mismo proceso está ejecutando
                ahora (pasada propia en curso): están vivas y no se
                cierran como interrumpidas.
        """
        sentencia = update(tabla_ejecuciones_programadas).where(
            tabla_ejecuciones_programadas.c.estado == "en_curso")
        if excluir_ids:
            sentencia = sentencia.where(
                tabla_ejecuciones_programadas.c.id.not_in(excluir_ids))
        with self.motor.begin() as conexion:
            conexion.execute(
                sentencia.values(
                    estado="con_error",
                    terminada_en=_fecha_a_texto(fecha),
                    error=(
                        "ETLMaster se paró mientras esta ejecución "
                        "programada estaba en marcha; no se sabe si llegó "
                        "a terminar. Las salidas conservan el último "
                        "resultado completo.\n"
                        "Foto de cierre y avisos: no consta que se "
                        "comprobaran en esta vez interrumpida; se "
                        "comprobarán en la próxima pasada buena o al "
                        "entrar en el Dashboard."
                    ),
                )
            )


    # -- Paneles del Dashboard (F1) ------------------------------------

    def guardar_panel_dashboard(self, panel: dict) -> None:
        """Guarda un panel del Dashboard, creándolo o actualizándolo."""
        valores = {
            "id": panel["id"],
            "proyecto_id": panel["proyecto_id"],
            "nombre": panel["nombre"],
            "definicion_json": json.dumps(panel["definicion"], ensure_ascii=False),
            "orden": panel["orden"],
            "creado_en": _fecha_a_texto(panel["creado_en"]),
            "actualizado_en": _fecha_a_texto(panel["actualizado_en"]),
        }
        with _sin_espacio_en_llano(), self.motor.begin() as conexion:
            existe = conexion.execute(
                select(tabla_dashboard_paneles.c.id).where(
                    tabla_dashboard_paneles.c.id == panel["id"]
                )
            ).first()
            if existe:
                conexion.execute(
                    update(tabla_dashboard_paneles)
                    .where(tabla_dashboard_paneles.c.id == panel["id"])
                    .values(**valores)
                )
            else:
                conexion.execute(insert(tabla_dashboard_paneles).values(**valores))

    def listar_paneles_dashboard(self, proyecto_id: str) -> list[dict]:
        """Paneles de un proyecto en orden de pestaña."""
        with self.motor.connect() as conexion:
            filas = conexion.execute(
                select(tabla_dashboard_paneles)
                .where(tabla_dashboard_paneles.c.proyecto_id == proyecto_id)
                .order_by(tabla_dashboard_paneles.c.orden)
            ).all()
        return [_panel_dashboard_de_fila(fila) for fila in filas]

    def obtener_panel_dashboard(self, panel_id: str) -> dict | None:
        """Un panel por id, o None si no existe."""
        with self.motor.connect() as conexion:
            fila = conexion.execute(
                select(tabla_dashboard_paneles).where(tabla_dashboard_paneles.c.id == panel_id)
            ).first()
        return _panel_dashboard_de_fila(fila) if fila else None

    def borrar_panel_dashboard(self, panel_id: str) -> None:
        """Borra un panel y su historial de versiones en cascada."""
        with self.motor.begin() as conexion:
            conexion.execute(
                delete(tabla_dashboard_paneles).where(tabla_dashboard_paneles.c.id == panel_id)
            )

    def guardar_version_panel_dashboard(self, version: dict, maximo: int) -> None:
        """Foto de la composición anterior, podando a las últimas."""
        with _sin_espacio_en_llano(), self.motor.begin() as conexion:
            orden = conexion.execute(
                select(func.coalesce(func.max(tabla_dashboard_versiones.c.orden), 0)).where(
                    tabla_dashboard_versiones.c.panel_id == version["panel_id"]
                )
            ).scalar_one()
            conexion.execute(
                insert(tabla_dashboard_versiones).values(
                    id=version["id"],
                    panel_id=version["panel_id"],
                    definicion_json=json.dumps(version["definicion"], ensure_ascii=False),
                    motivo=version.get("motivo", ""),
                    creada_en=_fecha_a_texto(version["creada_en"]),
                    orden=int(orden) + 1,
                )
            )
            ids = [
                fila.id
                for fila in conexion.execute(
                    select(tabla_dashboard_versiones.c.id)
                    .where(tabla_dashboard_versiones.c.panel_id == version["panel_id"])
                    .order_by(tabla_dashboard_versiones.c.orden.desc())
                ).all()
            ]
            for id_vieja in ids[maximo:]:
                conexion.execute(
                    delete(tabla_dashboard_versiones).where(
                        tabla_dashboard_versiones.c.id == id_vieja
                    )
                )

    def listar_versiones_panel_dashboard(self, panel_id: str) -> list[dict]:
        """Historial de versiones, la más reciente primero."""
        with self.motor.connect() as conexion:
            filas = conexion.execute(
                select(tabla_dashboard_versiones)
                .where(tabla_dashboard_versiones.c.panel_id == panel_id)
                .order_by(tabla_dashboard_versiones.c.orden.desc())
            ).all()
        return [
            {
                "id": fila.id,
                "panel_id": fila.panel_id,
                "definicion": json.loads(fila.definicion_json),
                "motivo": fila.motivo,
                "creada_en": _fecha_de_texto(fila.creada_en),
            }
            for fila in filas
        ]

    # -- Fotos históricas del panel (F4 G5, D3 A) -----------------------

    def guardar_foto_panel_dashboard(self, foto: dict) -> bool:
        """Guarda una foto histórica inmutable; True si quedó guardada.

        La automática de un cierre ya fotografiado no se duplica: si
        ya existe foto de cierre de ese panel, periodo y
        granularidad, devuelve False sin tocar la existente (el
        índice único parcial lo garantiza también entre procesos).
        Nunca actualiza una foto: no hay camino de edición.
        """
        from sqlalchemy.exc import IntegrityError

        with _sin_espacio_en_llano(), self.motor.begin() as conexion:
            if foto.get("disparador") == "cierre":
                existe = conexion.execute(
                    select(tabla_dashboard_fotos_panel.c.id).where(
                        tabla_dashboard_fotos_panel.c.panel_id == foto["panel_id"],
                        tabla_dashboard_fotos_panel.c.disparador == "cierre",
                        tabla_dashboard_fotos_panel.c.clave_periodo
                        == foto.get("clave_periodo"),
                        tabla_dashboard_fotos_panel.c.granularidad
                        == foto.get("granularidad"),
                    )
                ).first()
                if existe:
                    return False
            orden = conexion.execute(
                select(
                    func.coalesce(func.max(tabla_dashboard_fotos_panel.c.orden), 0)
                ).where(tabla_dashboard_fotos_panel.c.panel_id == foto["panel_id"])
            ).scalar_one()
            try:
                with conexion.begin_nested():
                    conexion.execute(
                        insert(tabla_dashboard_fotos_panel).values(
                            id=foto["id"],
                            panel_id=foto["panel_id"],
                            proyecto_id=foto["proyecto_id"],
                            disparador=foto["disparador"],
                            clave_periodo=foto.get("clave_periodo"),
                            granularidad=foto.get("granularidad"),
                            periodo_etiqueta=foto["periodo_etiqueta"],
                            tomada_en=_fecha_a_texto(foto["tomada_en"]),
                            definicion_json=json.dumps(
                                foto["definicion"], ensure_ascii=False),
                            agregados_json=json.dumps(
                                foto["agregados"], ensure_ascii=False),
                            procedencia_json=json.dumps(
                                foto["procedencia"], ensure_ascii=False),
                            version_esquema=int(foto.get("version_esquema") or 1),
                            tamano_bytes=int(foto.get("tamano_bytes") or 0),
                            orden=int(orden) + 1,
                        )
                    )
            except IntegrityError:
                if foto.get("disparador") == "cierre":
                    return False
                raise
        return True

    def listar_fotos_panel_dashboard(self, panel_id: str) -> list[dict]:
        """Fotos históricas del panel, la tomada más tarde primero.

        Manda ``tomada_en`` (fecha real de toma), no el orden de
        inserción: una foto insertada después con toma anterior
        (reloj corregido, restauración) no se pone por delante de
        una tomada después. ``orden`` solo desempata a igual toma,
        la insertada después primero. El texto ISO en UTC ordena
        igual que el instante, como ya supone la purga por límite.
        """
        with self.motor.connect() as conexion:
            filas = conexion.execute(
                select(tabla_dashboard_fotos_panel)
                .where(tabla_dashboard_fotos_panel.c.panel_id == panel_id)
                .order_by(
                    tabla_dashboard_fotos_panel.c.tomada_en.desc(),
                    tabla_dashboard_fotos_panel.c.orden.desc())
            ).all()
        return [_foto_panel_de_fila(fila) for fila in filas]

    def obtener_foto_panel_dashboard(self, foto_id: str) -> dict | None:
        """Una foto histórica por id, o None si no existe."""
        with self.motor.connect() as conexion:
            fila = conexion.execute(
                select(tabla_dashboard_fotos_panel).where(
                    tabla_dashboard_fotos_panel.c.id == foto_id)
            ).first()
        return _foto_panel_de_fila(fila) if fila else None

    def purgar_fotos_panel_dashboard(
        self, panel_id: str, limite: datetime
    ) -> int:
        """Purga las fotos tomadas antes del límite de retención.

        La foto que cumple exactamente el límite se conserva: solo
        se purga la que lo supera (más de 13 meses, F4 G5).

        Returns:
            Cuántas fotos se purgaron.
        """
        with self.motor.begin() as conexion:
            resultado = conexion.execute(
                delete(tabla_dashboard_fotos_panel).where(
                    tabla_dashboard_fotos_panel.c.panel_id == panel_id,
                    tabla_dashboard_fotos_panel.c.tomada_en
                    < _fecha_a_texto(limite),
                )
            )
        return int(resultado.rowcount or 0)

    # -- Reglas de aviso del Dashboard (F6 G1) ------------------------

    def guardar_regla_aviso_dashboard(self, regla: dict) -> None:
        """Guarda una regla de aviso, creándola o actualizándola."""
        valores = {
            "id": regla["id"],
            "proyecto_id": regla["proyecto_id"],
            "panel_id": regla.get("panel_id"),
            "salida_id": regla["salida_id"],
            "estado": regla.get("estado") or "activa",
            "urgencia": regla.get("urgencia") or "menor",
            "regla_json": json.dumps(regla["regla"], ensure_ascii=False),
            "version_esquema": int(regla.get("version_esquema") or 1),
            "creada_en": _fecha_a_texto(regla["creada_en"]),
            "actualizada_en": _fecha_a_texto(regla["actualizada_en"]),
            "orden": int(regla.get("orden") or 0),
        }
        with _sin_espacio_en_llano(), self.motor.begin() as conexion:
            existe = conexion.execute(
                select(tabla_dashboard_reglas_aviso.c.id).where(
                    tabla_dashboard_reglas_aviso.c.id == regla["id"])
            ).first()
            if existe:
                conexion.execute(
                    update(tabla_dashboard_reglas_aviso)
                    .where(tabla_dashboard_reglas_aviso.c.id == regla["id"])
                    .values(**valores))
            else:
                if not valores["orden"]:
                    orden = conexion.execute(
                        select(func.coalesce(
                            func.max(tabla_dashboard_reglas_aviso.c.orden), 0)
                        ).where(
                            tabla_dashboard_reglas_aviso.c.proyecto_id
                            == regla["proyecto_id"])
                    ).scalar_one()
                    valores["orden"] = int(orden) + 1
                conexion.execute(
                    insert(tabla_dashboard_reglas_aviso).values(**valores))

    def listar_reglas_aviso_dashboard(self, proyecto_id: str) -> list[dict]:
        """Reglas de aviso del proyecto, en orden de creación."""
        with self.motor.connect() as conexion:
            filas = conexion.execute(
                select(tabla_dashboard_reglas_aviso)
                .where(tabla_dashboard_reglas_aviso.c.proyecto_id == proyecto_id)
                .order_by(tabla_dashboard_reglas_aviso.c.orden,
                          tabla_dashboard_reglas_aviso.c.creada_en)
            ).all()
        return [_regla_aviso_de_fila(fila) for fila in filas]

    def obtener_regla_aviso_dashboard(self, regla_id: str) -> dict | None:
        """Una regla de aviso por id, o None si no existe."""
        with self.motor.connect() as conexion:
            fila = conexion.execute(
                select(tabla_dashboard_reglas_aviso).where(
                    tabla_dashboard_reglas_aviso.c.id == regla_id)
            ).first()
        return _regla_aviso_de_fila(fila) if fila else None

    def borrar_regla_aviso_dashboard(self, regla_id: str) -> None:
        """Borra una regla de aviso; las vecinas no se tocan."""
        with self.motor.begin() as conexion:
            conexion.execute(
                delete(tabla_dashboard_reglas_aviso).where(
                    tabla_dashboard_reglas_aviso.c.id == regla_id))


    # -- Episodios y comprobaciones de aviso (F6 G2) ------------------

    def guardar_episodio_aviso_dashboard(self, episodio: dict) -> None:
        """Guarda un episodio, creándolo o actualizándolo en sitio.

        La unicidad de abierto por regla y clave la impone el índice
        parcial de la base: un gemelo abierto no entra aunque dos
        pasadas se solapen fuera del cerrojo del servicio.
        """
        valores = {
            "id": episodio["id"],
            "proyecto_id": episodio["proyecto_id"],
            "regla_id": episodio["regla_id"],
            "clave": episodio["clave"],
            "tipo": episodio["tipo"],
            "estado": episodio.get("estado") or "abierto",
            "nivel": episodio.get("nivel") or "ambar",
            "urgencia": episodio.get("urgencia") or "menor",
            "cifra": episodio.get("cifra"),
            "umbral": episodio.get("umbral"),
            "desde_clave": episodio.get("desde_clave"),
            "desde_etiqueta": episodio.get("desde_etiqueta"),
            "periodo_clave": episodio.get("periodo_clave"),
            "periodo_etiqueta": episodio.get("periodo_etiqueta"),
            "abierta_en": _fecha_a_texto(episodio["abierta_en"]),
            "ultima_comprobacion_en": _fecha_a_texto(
                episodio["ultima_comprobacion_en"]),
            "resuelta_en": (
                _fecha_a_texto(episodio["resuelta_en"])
                if episodio.get("resuelta_en") else None),
            "cifra_resolucion": episodio.get("cifra_resolucion"),
            "anterior_id": episodio.get("anterior_id"),
            "detalle_json": json.dumps(
                episodio.get("detalle") or {}, ensure_ascii=False),
            "version_esquema": int(episodio.get("version_esquema") or 1),
            "orden": int(episodio.get("orden") or 0),
        }
        with _sin_espacio_en_llano(), self.motor.begin() as conexion:
            existe = conexion.execute(
                select(tabla_dashboard_episodios_aviso.c.id).where(
                    tabla_dashboard_episodios_aviso.c.id == episodio["id"])
            ).first()
            if existe:
                conexion.execute(
                    update(tabla_dashboard_episodios_aviso)
                    .where(
                        tabla_dashboard_episodios_aviso.c.id
                        == episodio["id"])
                    .values(**valores))
            else:
                if not valores["orden"]:
                    orden = conexion.execute(
                        select(func.coalesce(
                            func.max(
                                tabla_dashboard_episodios_aviso.c.orden), 0))
                        .where(
                            tabla_dashboard_episodios_aviso.c.proyecto_id
                            == episodio["proyecto_id"])
                    ).scalar_one()
                    valores["orden"] = int(orden) + 1
                conexion.execute(
                    insert(tabla_dashboard_episodios_aviso).values(**valores))

    def listar_episodios_aviso_dashboard(
        self, proyecto_id: str, regla_id: str | None = None,
    ) -> list[dict]:
        """Episodios del proyecto en orden de apertura."""
        consulta = select(tabla_dashboard_episodios_aviso).where(
            tabla_dashboard_episodios_aviso.c.proyecto_id == proyecto_id)
        if regla_id:
            consulta = consulta.where(
                tabla_dashboard_episodios_aviso.c.regla_id == regla_id)
        consulta = consulta.order_by(
            tabla_dashboard_episodios_aviso.c.orden,
            tabla_dashboard_episodios_aviso.c.abierta_en)
        with self.motor.connect() as conexion:
            filas = conexion.execute(consulta).all()
        return [_episodio_aviso_de_fila(fila) for fila in filas]

    def guardar_comprobacion_aviso_dashboard(
        self, comprobacion: dict,
    ) -> None:
        """Fecha la última comprobación de una regla (una por regla)."""
        valores = {
            "regla_id": comprobacion["regla_id"],
            "proyecto_id": comprobacion["proyecto_id"],
            "comprobada_en": _fecha_a_texto(comprobacion["comprobada_en"]),
            "resultado": comprobacion["resultado"],
            "motivo": comprobacion.get("motivo") or "",
            "detalle_json": json.dumps(
                comprobacion.get("detalle") or {}, ensure_ascii=False),
        }
        with _sin_espacio_en_llano(), self.motor.begin() as conexion:
            existe = conexion.execute(
                select(tabla_dashboard_comprobaciones_aviso.c.regla_id)
                .where(
                    tabla_dashboard_comprobaciones_aviso.c.regla_id
                    == comprobacion["regla_id"])
            ).first()
            if existe:
                conexion.execute(
                    update(tabla_dashboard_comprobaciones_aviso)
                    .where(
                        tabla_dashboard_comprobaciones_aviso.c.regla_id
                        == comprobacion["regla_id"])
                    .values(**valores))
            else:
                conexion.execute(
                    insert(tabla_dashboard_comprobaciones_aviso)
                    .values(**valores))

    def listar_comprobaciones_aviso_dashboard(
        self, proyecto_id: str,
    ) -> list[dict]:
        """Última comprobación fechada de cada regla del proyecto."""
        with self.motor.connect() as conexion:
            filas = conexion.execute(
                select(tabla_dashboard_comprobaciones_aviso).where(
                    tabla_dashboard_comprobaciones_aviso.c.proyecto_id
                    == proyecto_id)
            ).all()
        return [_comprobacion_aviso_de_fila(fila) for fila in filas]

    # -- Silencio y resumen diario de avisos (F6 G5) ------------------

    def obtener_preferencia_aviso_dashboard(
        self, proyecto_id: str,
    ) -> dict | None:
        """Preferencia de silencio del proyecto, o None si no eligió."""
        with self.motor.connect() as conexion:
            fila = conexion.execute(
                select(tabla_dashboard_preferencias_aviso).where(
                    tabla_dashboard_preferencias_aviso.c.proyecto_id
                    == proyecto_id)
            ).first()
        return _preferencia_aviso_de_fila(fila) if fila else None

    def guardar_preferencia_aviso_dashboard(
        self, proyecto_id: str, silencio: dict | None,
        actualizada_en: datetime,
    ) -> None:
        """Guarda el silencio elegido; nulo es «sin silencio» expreso."""
        valores = {
            "proyecto_id": proyecto_id,
            "silencio_json": (
                json.dumps(silencio, ensure_ascii=False)
                if silencio else None),
            "actualizada_en": _fecha_a_texto(actualizada_en),
        }
        with _sin_espacio_en_llano(), self.motor.begin() as conexion:
            existe = conexion.execute(
                select(
                    tabla_dashboard_preferencias_aviso.c.proyecto_id)
                .where(
                    tabla_dashboard_preferencias_aviso.c.proyecto_id
                    == proyecto_id)
            ).first()
            if existe:
                conexion.execute(
                    update(tabla_dashboard_preferencias_aviso)
                    .where(
                        tabla_dashboard_preferencias_aviso.c.proyecto_id
                        == proyecto_id)
                    .values(**valores))
            else:
                conexion.execute(
                    insert(tabla_dashboard_preferencias_aviso)
                    .values(**valores))

    def guardar_resumen_aviso_dashboard(self, resumen: dict) -> dict:
        """Guarda el resumen del día; si ya existe, devuelve el suyo.

        La unicidad proyecto+día vive en la base: dos primeros
        accesos a la vez no crean gemelos, y el contenido cerrado
        al componer no se reescribe al releer (G5-10). Marcarlo
        visto es el único cambio posterior y va por su método.
        """
        valores = {
            "id": resumen["id"],
            "proyecto_id": resumen["proyecto_id"],
            "dia": resumen["dia"],
            "tramo_desde": (
                _fecha_a_texto(resumen["tramo_desde"])
                if resumen.get("tramo_desde") else None),
            "tramo_hasta": _fecha_a_texto(resumen["tramo_hasta"]),
            "compuesto_en": _fecha_a_texto(resumen["compuesto_en"]),
            "visto_en": (
                _fecha_a_texto(resumen["visto_en"])
                if resumen.get("visto_en") else None),
            "contenido_json": json.dumps(
                resumen.get("contenido") or {}, ensure_ascii=False),
            "version_esquema": int(resumen.get("version_esquema") or 1),
        }
        with _sin_espacio_en_llano(), self.motor.begin() as conexion:
            fila = conexion.execute(
                select(tabla_dashboard_resumenes_aviso).where(
                    tabla_dashboard_resumenes_aviso.c.proyecto_id
                    == resumen["proyecto_id"],
                    tabla_dashboard_resumenes_aviso.c.dia
                    == resumen["dia"])
            ).first()
            if fila is None:
                conexion.execute(
                    insert(tabla_dashboard_resumenes_aviso)
                    .values(**valores))
                fila = conexion.execute(
                    select(tabla_dashboard_resumenes_aviso).where(
                        tabla_dashboard_resumenes_aviso.c.id
                        == resumen["id"])
                ).first()
        return _resumen_aviso_de_fila(fila)

    def listar_resumenes_aviso_dashboard(
        self, proyecto_id: str,
    ) -> list[dict]:
        """Resúmenes del proyecto por día de composición."""
        with self.motor.connect() as conexion:
            filas = conexion.execute(
                select(tabla_dashboard_resumenes_aviso)
                .where(
                    tabla_dashboard_resumenes_aviso.c.proyecto_id
                    == proyecto_id)
                .order_by(tabla_dashboard_resumenes_aviso.c.dia)
            ).all()
        return [_resumen_aviso_de_fila(fila) for fila in filas]

    def marcar_visto_resumen_aviso_dashboard(
        self, proyecto_id: str, resumen_id: str, visto_en: datetime,
    ) -> dict | None:
        """Marca visto el resumen de su proyecto; ajeno no se toca."""
        with _sin_espacio_en_llano(), self.motor.begin() as conexion:
            conexion.execute(
                update(tabla_dashboard_resumenes_aviso)
                .where(
                    tabla_dashboard_resumenes_aviso.c.id == resumen_id,
                    tabla_dashboard_resumenes_aviso.c.proyecto_id
                    == proyecto_id,
                    tabla_dashboard_resumenes_aviso.c.visto_en.is_(None))
                .values(visto_en=_fecha_a_texto(visto_en)))
            fila = conexion.execute(
                select(tabla_dashboard_resumenes_aviso).where(
                    tabla_dashboard_resumenes_aviso.c.id == resumen_id,
                    tabla_dashboard_resumenes_aviso.c.proyecto_id
                    == proyecto_id)
            ).first()
        return _resumen_aviso_de_fila(fila) if fila else None

    def desmarcar_visto_resumen_aviso_dashboard(
        self, proyecto_id: str, resumen_id: str,
    ) -> None:
        """Desmarca el visto de un resumen de su proyecto (G6-13).

        Solo para deshacer un visto cuyo registro no se pudo
        guardar: la acción no se da por hecha y al reintentar se
        marca y se registra una sola vez.
        """
        with _sin_espacio_en_llano(), self.motor.begin() as conexion:
            conexion.execute(
                update(tabla_dashboard_resumenes_aviso)
                .where(
                    tabla_dashboard_resumenes_aviso.c.id == resumen_id,
                    tabla_dashboard_resumenes_aviso.c.proyecto_id
                    == proyecto_id)
                .values(visto_en=None))

# -- Registro e historico de avisos (F6 G6) -----------------------

    def guardar_registro_aviso_dashboard(self, evento: dict) -> dict:
        """Apunta un hecho de aviso y devuelve el evento guardado.

        El texto y el detalle llegan ya sin valores personales
        (D9): aqui no se tapa nada, se guarda tal cual se declara.
        Si guardar falla, la excepcion sube: quien llama no
        presenta la accion como hecha en silencio (G6-13).
        """
        valores = {
            "proyecto_id": evento["proyecto_id"],
            "regla_id": evento.get("regla_id"),
            "episodio_id": evento.get("episodio_id"),
            "tipo": evento["tipo"],
            "fecha": _fecha_a_texto(evento["fecha"]),
            "quien": evento["quien"],
            "texto": evento["texto"],
            "detalle_json": json.dumps(
                evento.get("detalle") or {}, ensure_ascii=False),
        }
        with _sin_espacio_en_llano(), self.motor.begin() as conexion:
            resultado = conexion.execute(
                insert(tabla_dashboard_registro_aviso).values(**valores))
            fila = conexion.execute(
                select(tabla_dashboard_registro_aviso).where(
                    tabla_dashboard_registro_aviso.c.id
                    == resultado.inserted_primary_key[0])
            ).first()
        return _registro_aviso_de_fila(fila)

    def listar_registro_aviso_dashboard(
        self, proyecto_id: str,
    ) -> list[dict]:
        """Registro del proyecto en orden de hecho (id creciente)."""
        with self.motor.connect() as conexion:
            filas = conexion.execute(
                select(tabla_dashboard_registro_aviso)
                .where(
                    tabla_dashboard_registro_aviso.c.proyecto_id
                    == proyecto_id)
                .order_by(tabla_dashboard_registro_aviso.c.id)
            ).all()
        return [_registro_aviso_de_fila(fila) for fila in filas]

    def borrar_registro_aviso_dashboard(
        self, proyecto_id: str, evento_id: int,
    ) -> None:
        """Retira un evento recién guardado de su proyecto (G6-13).

        Compensación cuando la línea de actividad del mismo hecho
        no se pudo guardar: sin las dos huellas, ninguna, para que
        el histórico no afirme un hecho que no ocurrió.
        """
        with _sin_espacio_en_llano(), self.motor.begin() as conexion:
            conexion.execute(
                delete(tabla_dashboard_registro_aviso).where(
                    tabla_dashboard_registro_aviso.c.proyecto_id
                    == proyecto_id,
                    tabla_dashboard_registro_aviso.c.id == evento_id))

    def purgar_historico_aviso_dashboard(
        self, proyecto_id: str, episodio_ids: list[str],
        registro_ids: list[int], resumen_ids: list[str],
        actividad_ids: list[int] | None = None,
    ) -> dict:
        """Borra solo lo caducado que el servicio declara (D10).

        La politica (13 meses, lo abierto nunca) vive en el
        servicio; aqui se borra por ids de este proyecto en una
        transaccion y se devuelven las cuentas reales borradas.
        """
        cuentas = {"episodios": 0, "eventos": 0, "resumenes": 0,
                   "actividad": 0}
        with _sin_espacio_en_llano(), self.motor.begin() as conexion:
            if episodio_ids:
                resultado = conexion.execute(
                    delete(tabla_dashboard_episodios_aviso).where(
                        tabla_dashboard_episodios_aviso.c.proyecto_id
                        == proyecto_id,
                        tabla_dashboard_episodios_aviso.c.id.in_(
                            episodio_ids),
                        tabla_dashboard_episodios_aviso.c.estado
                        == "resuelto"))
                cuentas["episodios"] = int(resultado.rowcount or 0)
            if registro_ids:
                resultado = conexion.execute(
                    delete(tabla_dashboard_registro_aviso).where(
                        tabla_dashboard_registro_aviso.c.proyecto_id
                        == proyecto_id,
                        tabla_dashboard_registro_aviso.c.id.in_(
                            registro_ids)))
                cuentas["eventos"] = int(resultado.rowcount or 0)
            if resumen_ids:
                resultado = conexion.execute(
                    delete(tabla_dashboard_resumenes_aviso).where(
                        tabla_dashboard_resumenes_aviso.c.proyecto_id
                        == proyecto_id,
                        tabla_dashboard_resumenes_aviso.c.id.in_(
                            resumen_ids)))
                cuentas["resumenes"] = int(resultado.rowcount or 0)
            if actividad_ids:
                resultado = conexion.execute(
                    delete(tabla_actividad).where(
                        tabla_actividad.c.proyecto_id == proyecto_id,
                        tabla_actividad.c.id.in_(actividad_ids)))
                cuentas["actividad"] = int(resultado.rowcount or 0)
        return cuentas

    # -- Marcas persistentes de personales (F7 G1) -------------------

    def listar_marcas_personales_dashboard(
        self, proyecto_id: str,
    ) -> list[dict]:
        """Marcas del proyecto, solo las suyas, por nombre."""
        with self.motor.connect() as conexion:
            filas = conexion.execute(
                select(tabla_dashboard_marcas_personales)
                .where(
                    tabla_dashboard_marcas_personales.c.proyecto_id
                    == proyecto_id)
                .order_by(
                    tabla_dashboard_marcas_personales.c
                    .nombre_normalizado)
            ).all()
        return [_marca_personal_de_fila(fila) for fila in filas]

    def guardar_marcas_personales_dashboard(
        self, proyecto_id: str, marcas: list[dict],
    ) -> list[dict]:
        """Guarda el lote entero en una transaccion (todo o nada).

        Cada marca actualiza la suya por (proyecto, nombre
        normalizado) conservando id y creada_en, o nace nueva.
        El limite y la validacion viven en el servicio; aqui se
        escribe lo declarado sin guardar nada a medias si algo
        falla a mitad de lote.
        """
        with _sin_espacio_en_llano(), self.motor.begin() as conexion:
            for marca in marcas:
                existente = conexion.execute(
                    select(tabla_dashboard_marcas_personales.c.id)
                    .where(
                        tabla_dashboard_marcas_personales.c
                        .proyecto_id == proyecto_id,
                        tabla_dashboard_marcas_personales.c
                        .nombre_normalizado
                        == marca["nombre_normalizado"])
                ).first()
                valores = {
                    "nombre": marca["nombre"],
                    "estado": marca["estado"],
                    "origen": marca["origen"],
                    "fecha": _fecha_a_texto(marca["fecha"]),
                    "version_esquema": 1,
                }
                if existente is not None:
                    conexion.execute(
                        update(tabla_dashboard_marcas_personales)
                        .where(
                            tabla_dashboard_marcas_personales.c.id
                            == existente[0])
                        .values(**valores))
                else:
                    conexion.execute(
                        insert(tabla_dashboard_marcas_personales)
                        .values(
                            id=marca["id"],
                            proyecto_id=proyecto_id,
                            nombre_normalizado=(
                                marca["nombre_normalizado"]),
                            creada_en=_fecha_a_texto(
                                marca.get("creada_en")
                                or marca["fecha"]),
                            **valores))
            filas = conexion.execute(
                select(tabla_dashboard_marcas_personales)
                .where(
                    tabla_dashboard_marcas_personales.c.proyecto_id
                    == proyecto_id)
                .order_by(
                    tabla_dashboard_marcas_personales.c
                    .nombre_normalizado)
            ).all()
        return [_marca_personal_de_fila(fila) for fila in filas]

    def retirar_marcas_personales_dashboard(
        self, proyecto_id: str, nombres_normalizados: list[str],
    ) -> None:
        """Retira marcas recien creadas de su proyecto.

        Compensacion cuando la actividad del mismo hecho no se
        pudo guardar: sin las dos huellas, ninguna, para no dar
        por confirmada una marca que no consta.
        """
        if not nombres_normalizados:
            return
        with _sin_espacio_en_llano(), self.motor.begin() as conexion:
            conexion.execute(
                delete(tabla_dashboard_marcas_personales).where(
                    tabla_dashboard_marcas_personales.c.proyecto_id
                    == proyecto_id,
                    tabla_dashboard_marcas_personales.c
                    .nombre_normalizado.in_(nombres_normalizados)))

    # -- Asistente de proteccion por proyecto (F7 G6, D9 A) ---------

    def obtener_proteccion_proyecto_dashboard(
        self, proyecto_id: str,
    ) -> dict | None:
        """Fila del asistente de ese proyecto, o None si aun no salto."""
        with self.motor.connect() as conexion:
            fila = conexion.execute(
                select(tabla_dashboard_proteccion_proyecto).where(
                    tabla_dashboard_proteccion_proyecto.c.proyecto_id
                    == proyecto_id)).first()
        if fila is None:
            return None
        try:
            pasos = json.loads(fila.pasos_saltados_json or "[]")
        except ValueError:
            pasos = []
        return {
            "proyecto_id": fila.proyecto_id,
            "resultado": fila.resultado,
            "pasos_saltados": pasos if isinstance(pasos, list) else [],
            "fecha": fila.fecha,
            "version_esquema": fila.version_esquema,
        }

    def guardar_proteccion_proyecto_dashboard(
        self, proyecto_id: str, resultado: str,
        pasos_saltados: list[str], fecha: datetime,
    ) -> dict:
        """Guarda terminado/saltado del asistente, una fila por proyecto.

        Repetirlo desde Ajustes actualiza la misma fila con el
        estado de esa revision; nunca duplica ni marca confirmado
        lo que solo se salto (eso lo declara pasos_saltados).
        """
        valores = {
            "resultado": resultado,
            "pasos_saltados_json": json.dumps(
                list(pasos_saltados), ensure_ascii=False),
            "fecha": _fecha_a_texto(fecha),
            "version_esquema": 1,
        }
        with _sin_espacio_en_llano(), self.motor.begin() as conexion:
            existente = conexion.execute(
                select(
                    tabla_dashboard_proteccion_proyecto.c.proyecto_id)
                .where(
                    tabla_dashboard_proteccion_proyecto.c.proyecto_id
                    == proyecto_id)).first()
            if existente is not None:
                conexion.execute(
                    update(tabla_dashboard_proteccion_proyecto)
                    .where(
                        tabla_dashboard_proteccion_proyecto.c
                        .proyecto_id == proyecto_id)
                    .values(**valores))
            else:
                conexion.execute(
                    insert(tabla_dashboard_proteccion_proyecto).values(
                        proyecto_id=proyecto_id, **valores))
        guardada = self.obtener_proteccion_proyecto_dashboard(
            proyecto_id)
        assert guardada is not None
        return guardada

    # -- Visita guiada por proyecto (F8 G5 correccion 2, P4) ------

    def obtener_guia_proyecto_dashboard(
        self, proyecto_id: str,
    ) -> dict | None:
        """Fila de la visita guiada del proyecto, o None si no salto."""
        with self.motor.connect() as conexion:
            fila = conexion.execute(
                select(tabla_dashboard_guia_proyecto).where(
                    tabla_dashboard_guia_proyecto.c.proyecto_id
                    == proyecto_id)).first()
        if fila is None:
            return None
        return {
            "proyecto_id": fila.proyecto_id,
            "resultado": fila.resultado,
            "fecha": fila.fecha,
            "version_esquema": fila.version_esquema,
        }

    def guardar_guia_proyecto_dashboard(
        self, proyecto_id: str, resultado: str, fecha: datetime,
    ) -> dict:
        """Guarda minimizada/terminada de la guia, una fila por proyecto.

        Repetirla a peticion y volver a minimizar actualiza la
        misma fila; nunca duplica ni reabre la primera visita.
        """
        valores = {
            "resultado": resultado,
            "fecha": _fecha_a_texto(fecha),
            "version_esquema": 1,
        }
        with _sin_espacio_en_llano(), self.motor.begin() as conexion:
            existente = conexion.execute(
                select(
                    tabla_dashboard_guia_proyecto.c.proyecto_id)
                .where(
                    tabla_dashboard_guia_proyecto.c.proyecto_id
                    == proyecto_id)).first()
            if existente is not None:
                conexion.execute(
                    update(tabla_dashboard_guia_proyecto)
                    .where(
                        tabla_dashboard_guia_proyecto.c
                        .proyecto_id == proyecto_id)
                    .values(**valores))
            else:
                conexion.execute(
                    insert(tabla_dashboard_guia_proyecto).values(
                        proyecto_id=proyecto_id, **valores))
        guardada = self.obtener_guia_proyecto_dashboard(proyecto_id)
        assert guardada is not None
        return guardada

    def espacio_libre_bytes(self) -> int | None:
        """Bytes libres en el disco del archivo SQLite, o ``None``.

        En Postgres o memoria no se conoce desde aquí: ``None`` y quien
        pregunta no avisa en falso.
        """
        url = str(self.motor.url)
        if not url.startswith("sqlite") or ":memory:" in url:
            return None
        ruta = Path(url.split("///", 1)[-1].split("?", 1)[0]).expanduser()
        carpeta = ruta.parent if str(ruta.parent) not in ("", ".") else Path.cwd()
        try:
            return shutil.disk_usage(carpeta).free
        except OSError:
            return None

    def compactar(self) -> None:
        """VACUUM completo tras deshacer una carga por cuota."""
        if not str(self.motor.url).startswith("sqlite"):
            return
        with contextlib.suppress(Exception), self.motor.connect() as conexion:
            conexion.exec_driver_sql("VACUUM")
            conexion.exec_driver_sql("PRAGMA wal_checkpoint(TRUNCATE)")
            conexion.commit()

    def _devolver_paginas(self) -> None:
        """Devuelve al disco las páginas libres de SQLite, si se puede.

        Solo actúa en bases con ``auto_vacuum=INCREMENTAL`` (las nuevas
        desde 0.9.8); en las anteriores es un no-op seguro y nunca
        bloquea ni borra nada por su cuenta.
        """
        if not str(self.motor.url).startswith("sqlite"):
            return
        try:
            with self.motor.connect() as conexion:
                conexion.exec_driver_sql("PRAGMA incremental_vacuum(2000)")
                # El WAL puede retener cientos de MB ya volcados a la
                # base: truncarlo devuelve ese disco de verdad.
                conexion.exec_driver_sql("PRAGMA wal_checkpoint(TRUNCATE)")
                conexion.commit()
        except Exception:
            pass


def crear_repositorio(url: str) -> RepositorioSql:
    """Crea el repositorio sobre la URL indicada, con las tablas listas.

    Args:
        url: URL de SQLAlchemy; SQLite por defecto
            (``sqlite:///etlmaster.db``) o Postgres con
            ``postgresql+psycopg://…``.

    Returns:
        RepositorioSql listo para usar.
    """
    try:
        return _crear_repositorio(url)
    except ValueError:
        raise
    except Exception as exc:
        # Arranque con la base corrupta, sin permiso o inalcanzable: la
        # persona que lanza iniciar.bat merece una explicación llana y
        # qué hacer, no una traza técnica. No se borra ni se toca nada.
        raise ValueError(
            "No se ha podido abrir la base de datos de la aplicación. "
            "Si es el archivo local (etlmaster.db), puede estar corrupto "
            "o en una carpeta sin permiso de escritura: haz una copia, "
            "renómbralo y vuelve a arrancar para empezar de cero, o "
            "revisa ETLMASTER_DATABASE_URL en el .env. "
            f"Detalle para soporte: {type(exc).__name__}."
        ) from None


def _crear_repositorio(url: str) -> RepositorioSql:
    """Crea el motor y el repositorio sin traducir errores."""
    if url.startswith("sqlite"):
        if ":memory:" in url:
            motor = create_engine(
                url,
                connect_args={"check_same_thread": False},
                poolclass=StaticPool,
            )
        else:
            # La carpeta se crea desde la ruta resuelta de la base,
            # también escrita como URI file: de SQLite: partir la
            # URL a mano creaba carpetas basura («file:/…») en el
            # directorio actual sin tocar la de la base.
            from etlmaster.cerrojo_programador import ruta_base_sqlite

            ruta_base = ruta_base_sqlite(url)
            if ruta_base is not None and "mode=ro" not in url \
                    and "immutable=1" not in url:
                ruta_base.parent.mkdir(parents=True, exist_ok=True)
            motor = create_engine(url, connect_args={"check_same_thread": False})

        @event.listens_for(motor, "connect")
        def _activar_claves_foraneas(conexion_dbapi: Any, _registro: Any) -> None:
            cursor = conexion_dbapi.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            # Bases nuevas: las páginas podadas pueden volver al disco
            # con incremental_vacuum. En una base ya creada este pragma
            # no cambia nada hasta un VACUUM completo, que no forzamos.
            cursor.execute("PRAGMA auto_vacuum=INCREMENTAL")
            # WAL + synchronous NORMAL: escribir cargas grandes deja de
            # esperar al disco en cada transacción sin perder seguridad
            # razonable para una aplicación local de un solo usuario.
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA synchronous=NORMAL")
            cursor.execute("PRAGMA cache_size=-64000")
            cursor.execute("PRAGMA temp_store=MEMORY")
            cursor.close()

    else:
        motor = create_engine(url, pool_pre_ping=True)
    return RepositorioSql(motor)
