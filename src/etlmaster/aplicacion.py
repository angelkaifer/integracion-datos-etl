"""Casos de uso de ETLMaster: orquesta dominio, formatos y repositorio.

Reglas que este servicio hace cumplir:

- Llegada en bruto: subir una fuente guarda el archivo tal cual, todas las
  filas como vienen; la detección de tipos solo avisa, no limpia nada.
- Nada duplicado: una fuente con el mismo nombre o el mismo contenido
  (huella SHA-256) en el proyecto se rechaza con un texto llano.
- Historial conservado: recargar una fuente añade una carga nueva; por
  defecto se conservan todas y solo se purgan las antiguas si la retención
  configurable (``ETLMASTER_RETENCION_CARGAS``) pide un máximo por fuente.
- La salida guarda su esquema resultante, que se refresca ejecutando el
  flujo cada vez que se guarda el lienzo.
- El informe es dinámico (se calcula al verlo) y exportar congela una
  copia con fecha y destino.

Los errores de negocio son ``ValueError`` con texto llano; el transporte
los traduce a códigos HTTP (404 si el texto dice «no existe»).
"""

import hashlib
import json
import math
import re
import threading
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from functools import wraps
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from etlmaster import bases_datos, fuentes_web
from etlmaster.asistencia import correcciones_error, deducir_desde_ejemplos, sugerir_siguiente
from etlmaster.dominio import (
    TIPOS_INFORME,
    Carga,
    Conexion,
    CopiaInforme,
    Fuente,
    Informe,
    Nodo,
    Proyecto,
    Salida,
    Tabla,
)
from etlmaster.estadistica import resumen_columna
from etlmaster.flujo import ResultadoNodo, ejecutar_flujo, validar_flujo
from etlmaster.formatos import (
    escribir_csv,
    escribir_json,
    escribir_ods,
    escribir_tsv,
    escribir_xlsx,
    escribir_xml,
    leer_archivo_con_avisos,
)
from etlmaster.informes import (
    MEDIDAS_INFORME,
    MEDIDAS_NUMERICAS,
    NOMBRES_MEDIDA,
    calcular_informe,
)
from etlmaster.nodos import accion_por_id, existe_accion
from etlmaster.panel_datos import (
    DatosPanel,
    consultar_panel,
    preparar_fuente,
    preparar_resultado,
)
from etlmaster.tipos import aviso_tipos, detectar_tipos, nombre_visible_tipo

_MIMES = {
    "csv": "text/csv; charset=utf-8",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "ods": "application/vnd.oasis.opendocument.spreadsheet",
    "json": "application/json",
    "xml": "application/xml; charset=utf-8",
    "tsv": "text/tab-separated-values; charset=utf-8",
}

_ESCRITORES = {
    "csv": escribir_csv,
    "xlsx": escribir_xlsx,
    "ods": escribir_ods,
    "json": escribir_json,
    "xml": escribir_xml,
    "tsv": escribir_tsv,
}

NOMBRES_TIPO_INFORME = {
    "informe": "Informe",
    "estadistica": "Resumen estadístico",
    "r": "Análisis con R",
}
NOMBRES_MEDIDA_EXTRA = {
    "resumen": "Resumen estadístico",
    "analisis_r": "Mediana por grupo y valores atípicos",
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
        formato: extensión sin punto (csv, xlsx, ods, json, xml o tsv).

    Returns:
        Nombre con la extensión puesta y sin caracteres de ruta.
    """
    limpio = re.sub(r'[\\/:*?"<>|]+', "-", nombre).strip(" .-")
    if not any(caracter.isalnum() for caracter in limpio):
        limpio = "descarga"
    if limpio.lower().endswith(f".{formato}"):
        return limpio
    return f"{limpio}.{formato}"


def _estado_datos() -> dict:
    """Estado de los datos del panel: siempre actuales en esta fase.

    Returns:
        Dict {codigo, etiqueta, ejecutado_en, cambios_sin_ejecutar}; el
        panel ejecuta al pedir, así que nunca enseña datos de antes.
    """
    return {
        "codigo": "actual",
        "etiqueta": "Datos actuales",
        "ejecutado_en": None,
        "cambios_sin_ejecutar": False,
    }


def _aviso_errores_previos(errores_previos: int) -> str | None:
    """Aviso llano de filas apartadas aguas arriba que no se ven en el panel.

    Args:
        errores_previos: filas apartadas en nodos anteriores.

    Returns:
        El aviso, o ``None`` si no hay ninguna.
    """
    if not errores_previos:
        return None
    return (
        f"Hay {errores_previos} "
        f"{'fila apartada' if errores_previos == 1 else 'filas apartadas'} "
        "en la salida de error de nodos anteriores que no han "
        "llegado hasta aquí; este resultado resume solo las "
        "filas buenas."
    )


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


class Servicio:
    """Servicio de aplicación con repositorio y reloj inyectados."""

    def __init__(
        self,
        repo: Any,
        reloj: Callable[[], datetime] | None = None,
        retencion_cargas: int | None = None,
        motor_r: Any = None,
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
                elementos «Análisis con R» lo necesitan.

        Raises:
            ValueError: si la retención es negativa.
        """
        self.repo = repo
        self.reloj = reloj or (lambda: datetime.now(UTC))
        if motor_r is None:
            from etlmaster.config import obtener_config
            from etlmaster.r_externo import MotorRscript

            config_r = obtener_config()
            motor_r = MotorRscript(
                rscript_path=config_r.rscript,
                datos_dir=config_r.datos_dir or None,
            )
        self.motor_r = motor_r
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

    def _tablas_fuente(self, proyecto_id: str) -> dict[str, Tabla]:
        """Carga la tabla en bruto de la última carga de cada fuente.

        Args:
            proyecto_id: id del proyecto.

        Returns:
            Dict fuente_id → Tabla con las columnas detectadas y las filas
            tal cual llegaron.
        """
        tablas: dict[str, Tabla] = {}
        for fuente in self.repo.listar_fuentes(proyecto_id):
            ultima = self.repo.ultima_carga(fuente.id)
            if ultima is None:
                tablas[fuente.id] = Tabla(columnas=tuple(fuente.columnas), filas=())
            else:
                tablas[fuente.id] = self._tabla_y_aviso_carga(fuente, ultima)[0]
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

    def _ejecutar(self, proyecto_id: str, hasta_nodo_id: str | None = None) -> dict:
        """Ejecuta el flujo guardado del proyecto.

        Args:
            proyecto_id: id del proyecto.
            hasta_nodo_id: si se da, ejecuta solo hasta ese nodo.

        Returns:
            Dict nodo_id → resultado del nodo.
        """
        nodos, conexiones = self.repo.cargar_flujo(proyecto_id)
        return ejecutar_flujo(nodos, conexiones, self._tablas_fuente(proyecto_id), hasta_nodo_id)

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
            actividad y el contrato de última ejecución (``None`` hasta
            que el motor de ejecución de la fase 4 lo rellene).
        """
        fuentes = self.repo.listar_fuentes(proyecto.id)
        nodos, _conexiones = self.repo.cargar_flujo(proyecto.id)
        salidas = self.repo.listar_salidas(proyecto.id)
        informes = self.repo.listar_informes(proyecto.id)
        avisos = 0
        for fuente in fuentes:
            ultima = self.repo.ultima_carga(fuente.id)
            if ultima is not None:
                avisos += ultima.aviso_total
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
                {"nombre": f.nombre, "origen": f.origen, "tipo_archivo": f.tipo_archivo}
                for f in fuentes
            ],
            "salidas_nombres": [salida.nombre for salida in salidas],
            "salida_principal": salidas[0].nombre if len(salidas) == 1 else None,
            "avisos_total": avisos,
            "ultima_actividad": ultima_actividad.isoformat(),
            # Contrato para la fase 4 (motor de ejecución): hoy no hay
            # ejecuciones registradas y no se inventan valores.
            "ultima_ejecucion": None,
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
        mapa_nodos: dict[str, str] = {}
        nodos_copia = []
        for nodo in nodos:
            nuevo_id = _nuevo_id()
            mapa_nodos[nodo.id] = nuevo_id
            nodos_copia.append(
                Nodo(
                    id=nuevo_id,
                    proyecto_id=copia.id,
                    tipo=nodo.tipo,
                    accion=nodo.accion,
                    fuente_id=mapa_fuentes.get(nodo.fuente_id) if nodo.fuente_id else None,
                    nombre=nodo.nombre,
                    parametros=dict(nodo.parametros),
                    x=nodo.x,
                    y=nodo.y,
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
                    esquema=salida.esquema,
                )
            )
        self.repo.guardar_salidas(copia.id, salidas_copia)
        for informe in self.repo.listar_informes(proyecto_id):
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

    # -- Fuentes: llegada en bruto ----------------------------------------

    @_con_cerrojo
    def subir_fuente(self, proyecto_id: str, nombre_archivo: str, contenido: bytes) -> dict:
        """Sube un archivo como fuente nueva, tal cual viene.

        Guarda fuente, carga y filas en bruto, detecta tipos solo para
        avisar y crea el nodo fuente en el lienzo en una posición libre en
        cascada.

        Args:
            proyecto_id: id del proyecto.
            nombre_archivo: nombre del archivo subido.
            contenido: bytes del archivo tal cual.

        Returns:
            Detalle de la fuente creada.

        Raises:
            ValueError: si el proyecto no existe, ya hay una fuente con ese
                nombre o con el mismo contenido, o el archivo está corrupto.
        """
        self._proyecto_o_error(proyecto_id)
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
        columnas_nombres, filas, avisos_archivo = leer_archivo_con_avisos(nombre, contenido)
        columnas = tuple(detectar_tipos(columnas_nombres, filas))
        aviso = aviso_tipos(columnas_nombres, filas)
        ahora = self._ahora()
        fuente = Fuente(
            id=_nuevo_id(),
            proyecto_id=proyecto_id,
            nombre=nombre,
            tipo_archivo=Path(nombre).suffix.lower().lstrip("."),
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
        self.repo.guardar_fuente(fuente)
        self.repo.guardar_carga(carga, filas)
        self._purgar_cargas_antiguas(fuente.id)
        nodos, conexiones = self.repo.cargar_flujo(proyecto_id)
        num_fuentes = sum(1 for nodo in nodos if nodo.tipo == "fuente")
        nodo = Nodo(
            id=_nuevo_id(),
            proyecto_id=proyecto_id,
            tipo="fuente",
            accion=None,
            fuente_id=fuente.id,
            nombre=nombre,
            parametros={},
            x=float(40 + (num_fuentes % 4) * 260),
            y=float(40 + (num_fuentes // 4) * 170),
        )
        self.repo.guardar_flujo(proyecto_id, [*nodos, nodo], conexiones)
        self.repo.registrar_actividad(
            proyecto_id,
            f"Fuente «{nombre}» subida con {len(filas)} "
            f"{_plural(len(filas), 'fila', 'filas')} tal cual.",
            ahora,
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
        self.repo.guardar_fuente(fuente)
        self.repo.guardar_carga(carga, filas)
        self._purgar_cargas_antiguas(fuente.id)
        nodos, conexiones = self.repo.cargar_flujo(proyecto_id)
        num_fuentes = sum(1 for nodo in nodos if nodo.tipo == "fuente")
        nodo = Nodo(
            id=_nuevo_id(),
            proyecto_id=proyecto_id,
            tipo="fuente",
            accion=None,
            fuente_id=fuente.id,
            nombre=nombre,
            parametros={},
            x=float(40 + (num_fuentes % 4) * 260),
            y=float(40 + (num_fuentes // 4) * 170),
        )
        self.repo.guardar_flujo(proyecto_id, [*nodos, nodo], conexiones)
        self.repo.registrar_actividad(
            proyecto_id,
            f"Fuente «{nombre}» cargada con {len(filas)} "
            f"{_plural(len(filas), 'fila', 'filas')} tal cual.",
            ahora,
        )
        return self._detalle_fuente(fuente)

    # -- Fuentes: base de datos -------------------------------------------

    def tipos_base_datos(self) -> dict:
        """Catálogo de tipos de base de datos para la tarjeta de llegada.

        Returns:
            Dict {"tipos": [...]} con id, nombre, puerto, servidor, archivo.
        """
        return {"tipos": [dict(tipo) for tipo in bases_datos.TIPOS_BD]}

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
        tablas = bases_datos.probar_conexion(
            datos.get("tipo") or "",
            datos.get("servidor"),
            datos.get("puerto"),
            datos.get("base_datos"),
            datos.get("usuario"),
            datos.get("contrasena"),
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

    def _clave_api(self, pide_clave: bool) -> str | None:
        """Devuelve la clave de API del entorno si el servicio la pide.

        Args:
            pide_clave: si el usuario marcó que el servicio pide clave.

        Returns:
            La clave de ``ETLMASTER_FUENTE_API_CLAVE`` o None.

        Raises:
            ValueError: si pide clave y no está puesta en el .env.
        """
        if not pide_clave:
            return None
        from etlmaster.config import obtener_config

        clave = obtener_config().fuente_api_clave
        if not clave:
            raise ValueError(
                "Este servicio pide clave y aún no está puesta. Añade "
                "ETLMASTER_FUENTE_API_CLAVE=tu-clave al archivo .env de "
                "ETLMaster y vuelve a intentarlo. La clave nunca se guarda "
                "en la base de datos."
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
        columnas_nombres, filas = fuentes_web.leer_api(direccion, self._clave_api(pide_clave))
        columnas = detectar_tipos(columnas_nombres, filas)
        return {
            "columnas": _columnas_a_dicts(columnas),
            "filas": filas[:15],
            "total": len(filas),
            "nota_clave": (
                "La clave se lee de ETLMASTER_FUENTE_API_CLAVE en el .env; "
                "nunca se guarda en la base de datos."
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
        columnas_nombres, filas = fuentes_web.leer_api(direccion, self._clave_api(pide_clave))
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
            direccion: enlace directo a un CSV o JSON publicado.

        Returns:
            Detalle de la fuente creada.

        Raises:
            ValueError: si la dirección ya está en el proyecto o el archivo
                no se puede leer.
        """
        direccion = fuentes_web.validar_direccion(direccion)
        columnas_nombres, filas, formato = fuentes_web.leer_archivo_url(direccion)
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
            ruta = (
                _Ruta(config.google_token_path).expanduser()
                if config.google_token_path
                else _Ruta.home() / ".etlmaster" / "google_token.json"
            )
            self._google_cliente = GoogleOAuth(
                config.google_client_id, config.google_client_secret, ruta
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
                "Google Sheets aún no está configurado: pon "
                "ETLMASTER_GOOGLE_CLIENT_ID y ETLMASTER_GOOGLE_CLIENT_SECRET "
                "en el archivo .env (ver .env.example)."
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
        self, proyecto_id: str, fuente_id: str, nombre_archivo: str, contenido: bytes
    ) -> dict:
        """Vuelve a cargar una fuente añadiendo una carga a su historial.

        La carga anterior se conserva; la fuente actualiza huella, tipo de
        archivo y columnas detectadas si el archivo nuevo trae otros.

        Args:
            proyecto_id: id del proyecto.
            fuente_id: id de la fuente a recargar.
            nombre_archivo: nombre del archivo nuevo.
            contenido: bytes del archivo tal cual.

        Returns:
            Detalle de la fuente con su historial completo.

        Raises:
            ValueError: si la fuente no existe, el contenido coincide con
                otra fuente o el archivo está corrupto. Si es idéntico a la
                última carga (también renombrado) se carga igual y queda
                constancia en el historial, con aviso de que no ha cambiado.
        """
        fuente = self._fuente_o_error(proyecto_id, fuente_id)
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
        columnas_nombres, filas, avisos_archivo = leer_archivo_con_avisos(nombre, contenido)
        columnas = tuple(detectar_tipos(columnas_nombres, filas))
        aviso = aviso_tipos(columnas_nombres, filas)
        ahora = self._ahora()
        actualizada = Fuente(
            id=fuente.id,
            proyecto_id=proyecto_id,
            nombre=fuente.nombre,
            tipo_archivo=Path(nombre).suffix.lower().lstrip("."),
            huella_sha256=huella,
            columnas=columnas,
            creado_en=fuente.creado_en,
        )
        carga = Carga(
            id=_nuevo_id(),
            fuente_id=fuente.id,
            fecha=ahora,
            num_filas=len(filas),
            aviso_total=int(aviso["total"]),
        )
        self.repo.guardar_fuente(actualizada)
        self.repo.guardar_carga(carga, filas)
        self._purgar_cargas_antiguas(fuente.id)
        self.repo.registrar_actividad(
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
        antes = [columna.nombre for columna in fuente.columnas]
        if antes != columnas_nombres:
            detalle["aviso_esquema"] = (
                "Ojo: las columnas han cambiado respecto a la carga "
                f"anterior (antes: {', '.join(antes) or 'ninguna'}; ahora: "
                f"{', '.join(columnas_nombres) or 'ninguna'}). Revisa el "
                "lienzo y los informes que usaban las columnas de antes."
            )
        return detalle

    @_con_cerrojo
    def borrar_fuente(self, proyecto_id: str, fuente_id: str) -> None:
        """Borra una fuente, su historial y su nodo del lienzo.

        Args:
            proyecto_id: id del proyecto.
            fuente_id: id de la fuente.

        Raises:
            ValueError: si la fuente no existe en ese proyecto.
        """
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
            "estado_datos": _estado_datos(),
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
        return {
            "nodos": [
                {
                    "id": nodo.id,
                    "tipo": nodo.tipo,
                    "accion": nodo.accion,
                    "fuente_id": nodo.fuente_id,
                    "nombre": nodo.nombre,
                    "parametros": dict(nodo.parametros),
                    "x": nodo.x,
                    "y": nodo.y,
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

    @_con_cerrojo
    def guardar_flujo(self, proyecto_id: str, nodos: list, conexiones: list) -> dict:
        """Valida y guarda el lienzo, refrescando el esquema de cada salida.

        El flujo se ejecuta tras guardarlo para que cada salida conserve su
        esquema resultante; si una salida no se puede ejecutar, conserva el
        esquema que ya tenía guardado.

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
        conexiones_dominio = [self._conexion_desde_dato(proyecto_id, dato) for dato in conexiones]
        validar_flujo(nodos_dominio, conexiones_dominio)
        # Si solo han cambiado posiciones o nombres (arrastrar un nodo
        # guarda el lienzo), el resultado es el mismo: no se re-ejecuta el
        # flujo entero y cada salida conserva su esquema guardado.
        nodos_antes, conexiones_antes = self.repo.cargar_flujo(proyecto_id)
        sin_cambios = _firma_flujo(nodos_antes, conexiones_antes) == _firma_flujo(
            nodos_dominio, conexiones_dominio
        )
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
                resultados = ejecutar_flujo(
                    nodos_dominio, conexiones_dominio, self._tablas_fuente(proyecto_id)
                )
            except Exception:  # una salida que no se puede ejecutar conserva su esquema
                resultados = {}
        salidas = []
        for nodo in nodos_dominio:
            if nodo.tipo != "salida":
                continue
            anterior = salidas_anteriores.get(nodo.id)
            resultado = resultados.get(nodo.id)
            if resultado is not None:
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
            if conexion.destino_id == nodo.id and conexion.origen_id in por_id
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
    ) -> dict:
        """Panel de datos de un nodo: ejecuta el flujo hasta él y lo enseña.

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

        Returns:
            Dict del panel con nombre, origen, estado_datos y la consulta
            resuelta, más los campos de siempre: filas_error (como mucho
            50, tras buscar), avisos, descartadas, sugerencias y
            correcciones.

        Raises:
            ValueError: si el proyecto o el nodo no existen, el nodo no se
                puede ejecutar con sus parámetros o algún parámetro del
                panel no vale, en lenguaje llano.
        """
        self._proyecto_o_error(proyecto_id)
        self._validar_paginacion(limite, desde)
        nodos, conexiones = self.repo.cargar_flujo(proyecto_id)
        nodo = next((n for n in nodos if n.id == nodo_id), None)
        if nodo is None:
            raise ValueError("Ese nodo no existe en el lienzo de este proyecto.")
        resultado = self._ejecutar(proyecto_id, hasta_nodo_id=nodo_id)[nodo_id]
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
            "estado_datos": _estado_datos(),
            **panel,
            "avisos": list(resultado.avisos) + ([aviso_previos] if aviso_previos else []),
            "descartadas": resultado.descartadas,
            "sugerencias": sugerir_siguiente(
                resultado.tabla,
                resultado.filas_error,
                accion=nodo.accion,
                tipo_nodo=nodo.tipo,
                es_hoja=not any(c.origen_id == nodo_id for c in conexiones),
            ),
            "correcciones": correcciones_error(resultado.tabla, resultado.filas_error),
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
        resultado = self._ejecutar(proyecto_id, hasta_nodo_id=entrada_nodo_id)[entrada_nodo_id]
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

    def listar_salidas(self, proyecto_id: str, resultados: dict | None = None) -> list[dict]:
        """Lista las salidas con su esquema guardado y su resultado actual.

        Args:
            proyecto_id: id del proyecto.

        Returns:
            Lista de dicts {id, nodo_id, nombre, esquema, num_filas,
            total_filas_error, avisos}.

        Raises:
            ValueError: si el proyecto no existe.
        """
        self._proyecto_o_error(proyecto_id)
        salidas = self.repo.listar_salidas(proyecto_id)
        aviso_error = None
        if resultados is None:
            try:
                resultados = self._ejecutar(proyecto_id)
            except Exception as error:  # el esquema guardado se sigue mostrando
                resultados = {}
                aviso_error = str(error)
        listado = []
        for salida in salidas:
            resultado = resultados.get(salida.nodo_id)
            esquema = tuple(salida.esquema)
            if not esquema and resultado is not None:
                esquema = tuple(resultado.tabla.columnas)
            listado.append(
                {
                    "id": salida.id,
                    "nodo_id": salida.nodo_id,
                    "nombre": salida.nombre,
                    "esquema": _columnas_a_dicts(esquema),
                    "num_filas": len(resultado.tabla.filas) if resultado else 0,
                    "total_filas_error": (
                        len(resultado.filas_error) + resultado.errores_previos if resultado else 0
                    ),
                    "avisos": list(resultado.avisos)
                    if resultado
                    else ([aviso_error] if aviso_error else []),
                }
            )
        return listado

    def _resultado_salida(self, proyecto_id: str, salida: Salida) -> ResultadoNodo:
        """Ejecuta el flujo hasta una salida y devuelve su resultado entero.

        Args:
            proyecto_id: id del proyecto.
            salida: salida cuyo resultado se pide.

        Returns:
            Resultado con la tabla que llega a la salida y, si viene por la
            rama correcta, las filas apartadas en la salida de error.

        Raises:
            ValueError: si el flujo no se puede ejecutar.
        """
        resultados = self._ejecutar(proyecto_id, hasta_nodo_id=salida.nodo_id)
        resultado = resultados.get(salida.nodo_id)
        if resultado is None:
            raise ValueError(
                f"La salida «{salida.nombre}» no está en el lienzo; "
                "revisa el flujo y vuelve a guardarlo."
            )
        return resultado

    def _tabla_salida(self, proyecto_id: str, salida: Salida) -> Tabla:
        """Ejecuta el flujo y devuelve la tabla resultante de una salida.

        Args:
            proyecto_id: id del proyecto.
            salida: salida cuyo resultado se pide.

        Returns:
            Tabla con las filas que llegan a la salida.

        Raises:
            ValueError: si el flujo no se puede ejecutar.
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
        """Panel de datos de una salida: su resultado con errores heredados.

        El conjunto son las filas buenas y las de error heredadas del
        predecesor que ya trae el resultado (buenas 1..N y errores a
        continuación). Si además hay filas apartadas aguas arriba que no
        se ven, se añade un aviso llano.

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
        resultado = self._resultado_salida(proyecto_id, salida)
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
        nodos, conexiones = self.repo.cargar_flujo(proyecto_id)
        nodo_salida = next((n for n in nodos if n.id == salida.nodo_id), None)
        if nodo_salida is not None:
            _nombre, origen = self._origen_nodo(nodo_salida, nodos, conexiones)
        else:
            origen = "Resultado de la salida"
        aviso_previos = _aviso_errores_previos(resultado.errores_previos)
        return {
            "nombre": salida.nombre,
            "origen": origen,
            "estado_datos": _estado_datos(),
            **panel,
            "avisos": list(resultado.avisos) + ([aviso_previos] if aviso_previos else []),
        }

    def descargar_salida(
        self, proyecto_id: str, salida_id: str, formato: str
    ) -> tuple[bytes, str, str]:
        """Descarga el resultado completo de una salida como archivo.

        Args:
            proyecto_id: id del proyecto.
            salida_id: id de la salida.
            formato: csv, xlsx, ods, json, xml o tsv.

        Returns:
            Tupla (bytes, nombre de archivo, tipo MIME).

        Raises:
            ValueError: si la salida no existe o el formato no se admite.
        """
        salida = self._salida_o_error(proyecto_id, salida_id)
        formato = (formato or "").lower()
        if formato not in _ESCRITORES:
            raise ValueError(
                "Solo puedes descargar la salida como CSV, XLSX, ODS, JSON, XML o TSV."
            )
        tabla = self._tabla_salida(proyecto_id, salida)
        return (
            _ESCRITORES[formato](tabla),
            _nombre_descarga(salida.nombre, formato),
            _MIMES[formato],
        )

    @staticmethod
    def _conexion_exportacion(datos: dict) -> dict:
        """Extrae los campos de conexión de un cuerpo de exportación.

        Args:
            datos: cuerpo con conexión y, al exportar, tabla_destino,
                modo y clave.

        Returns:
            Dict solo con tipo, servidor, puerto, base_datos, usuario y
            contrasena (la contraseña solo viaja para conectar).
        """
        return {
            campo: datos.get(campo)
            for campo in ("tipo", "servidor", "puerto", "base_datos", "usuario", "contrasena")
        }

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
        salida = self._salida_o_error(proyecto_id, salida_id)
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
        esquema = tuple(salida.esquema)
        tabla = self._tabla_salida(proyecto_id, salida)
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
                        f"«{salida.nombre}». Elige columnas de la salida."
                    )
        resultado = bases_datos.escribir_tabla_bd(
            self._conexion_exportacion(datos),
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
            f"Salida «{salida.nombre}» exportada a la tabla «{tabla_destino}» "
            f"de {tipo['nombre']}: {mensaje}",
            self._ahora(),
        )
        return {
            "insertadas": insertadas,
            "actualizadas": actualizadas,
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
            Dict con tabla, avisos, total (solo contar/sumar), filas que
            entraron y filas apartadas en la salida de error.

        Raises:
            ValueError: si la salida del informe no existe o el flujo no se
                puede ejecutar.
        """
        salida = self._salida_o_error(proyecto_id, informe.salida_id)
        if resultados is None:
            resultados = self._ejecutar(proyecto_id, hasta_nodo_id=salida.nodo_id)
        resultado = resultados.get(salida.nodo_id)
        if resultado is None:
            raise ValueError(
                f"La salida «{salida.nombre}» no está en el lienzo; "
                "revisa el flujo y vuelve a guardarlo."
            )
        if informe.tipo == "estadistica":
            tabla, avisos_calculo = resumen_columna(resultado.tabla, informe.campo_medida or "")
            total = None
        elif informe.tipo == "r":
            # Si R falta o falla, el ValueError en lenguaje llano lo
            # recoge el detalle: solo falla este elemento del dashboard.
            tabla, avisos_calculo = self.motor_r.analizar(
                resultado.tabla, informe.agrupar[0], informe.campo_medida or ""
            )
            total = None
        else:
            tabla, avisos_calculo, total = calcular_informe(
                resultado.tabla,
                informe.agrupar,
                informe.medida,
                informe.campo_medida,
            )
        avisos = list(avisos_calculo)
        _nodos, conexiones = self.repo.cargar_flujo(proyecto_id)
        conexion = next(
            (item for item in conexiones if item.destino_id == salida.nodo_id),
            None,
        )
        # Filas apartadas en cualquier salida de error del camino hasta la
        # Salida (también en la fuente), no solo en el nodo anterior: el
        # total del informe no debe cuadrar en silencio sin ellas.
        entradas: dict[str, list] = {}
        for item in conexiones:
            entradas.setdefault(item.destino_id, []).append(item)

        def apartadas_previas(nodo_id: str, vistos: set[str]) -> int:
            if nodo_id in vistos:
                return 0
            vistos.add(nodo_id)
            total_apartadas = 0
            for entrada in entradas.get(nodo_id, []):
                total_apartadas += apartadas_previas(entrada.origen_id, vistos)
                if entrada.salida == "correcta":
                    previo = resultados.get(entrada.origen_id)
                    if previo is not None:
                        total_apartadas += len(previo.filas_error)
            return total_apartadas

        filas_error = apartadas_previas(salida.nodo_id, set())
        if conexion is not None and conexion.salida == "error":
            avisos.append(
                f"Esta salida recoge {len(resultado.tabla.filas)} "
                f"{_plural(len(resultado.tabla.filas), 'fila apartada', 'filas apartadas')} "
                "en la salida de error; el informe resume esas filas."
            )
            if filas_error:
                avisos.append(
                    f"Además hay {filas_error} "
                    f"{_plural(filas_error, 'fila apartada', 'filas apartadas')} "
                    "antes en el flujo que no están en este informe."
                )
        elif filas_error:
            avisos.append(
                f"Hay {filas_error} "
                f"{_plural(filas_error, 'fila apartada', 'filas apartadas')} "
                f"en la salida de error antes de llegar a «{salida.nombre}»; "
                f"este informe resume solo las {len(resultado.tabla.filas)} "
                "filas buenas que llegaron a la salida."
            )
        return {
            "tabla": tabla,
            "avisos": avisos,
            "total": total,
            "filas_entrada": len(resultado.tabla.filas),
            "filas_error": filas_error,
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
        except ValueError as error:
            tabla_dict = {"columnas": [], "filas": []}
            avisos = [str(error)]
            total = None
            filas_entrada = 0
            filas_error = 0
            grafico = None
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
        return {
            "id": informe.id,
            "nombre": informe.nombre,
            "tipo": informe.tipo,
            "tipo_nombre": NOMBRES_TIPO_INFORME[informe.tipo],
            "salida_id": informe.salida_id,
            "salida_nombre": salida.nombre if salida else "",
            "agrupar": list(informe.agrupar),
            "medida": informe.medida,
            "medida_nombre": NOMBRES_MEDIDA.get(
                informe.medida, NOMBRES_MEDIDA_EXTRA.get(informe.medida, informe.medida)
            ),
            "campo_medida": informe.campo_medida,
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
        if columna_medida.tipo not in ("entero", "numero"):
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
        return {"tipo": "barras", "columna": columna_medida.nombre, "datos": datos}

    def _validar_definicion_informe(
        self,
        proyecto_id: str,
        nombre: str,
        salida_id: str,
        agrupar: list[str],
        medida: str,
        campo_medida: str | None = None,
        tipo: str = "informe",
    ) -> tuple[Salida, str, tuple[str, ...], str | None, str]:
        """Valida nombre, salida, agrupación y medida de un elemento.

        Args:
            proyecto_id: id del proyecto.
            nombre: nombre visible del elemento.
            salida_id: salida de la que salen los datos.
            agrupar: campos de agrupación según el tipo (uno o más en
                informe, el campo de grupo en R, ninguno en estadística).
            medida: una de las nueve medidas en informe; en estadística y
                R la fija el tipo y se ignora la recibida.
            campo_medida: campo medido; vacío solo al contar filas.
            tipo: ``informe``, ``estadistica`` o ``r``.

        Returns:
            Tupla (salida, nombre limpio, campos de agrupación, campo de
            medida ya normalizado, medida final).

        Raises:
            ValueError: si algo no encaja, con el motivo en lenguaje llano.
        """
        salida = self._salida_o_error(proyecto_id, salida_id)
        nombre_limpio = (nombre or "").strip()
        if not nombre_limpio:
            raise ValueError("Pon un nombre al informe para poder añadirlo.")
        if tipo not in TIPOS_INFORME:
            raise ValueError("El tipo de elemento debe ser «informe», «estadistica» o «r».")
        esquema = {columna.nombre: columna.tipo for columna in salida.esquema}
        if not esquema:
            esquema = {
                columna.nombre: columna.tipo
                for columna in self._tabla_salida(proyecto_id, salida).columnas
            }
        if tipo in ("estadistica", "r"):
            return self._validar_definicion_estadistica_r(
                salida, nombre_limpio, agrupar, campo_medida, tipo, esquema
            )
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
                    f"El campo «{campo}» no está en la salida «{salida.nombre}». "
                    "Elige una columna de la salida."
                )
        if medida not in MEDIDAS_INFORME:
            lista = ", ".join(NOMBRES_MEDIDA[item].lower() for item in MEDIDAS_INFORME)
            raise ValueError(f"La medida del informe debe ser una de estas: {lista}.")
        if medida == "contar":
            return salida, nombre_limpio, campos, None, medida
        if not campo_medida:
            raise ValueError("Elige el campo que quieres medir en el informe.")
        if campo_medida not in esquema:
            raise ValueError(
                f"El campo «{campo_medida}» no está en la salida «{salida.nombre}». "
                "Elige una columna de la salida."
            )
        if medida in MEDIDAS_NUMERICAS and esquema[campo_medida] not in (
            "entero",
            "numero",
        ):
            verbo = {
                "sumar": "sumar",
                "media": "sacar la media de",
                "mediana": "sacar la mediana de",
            }[medida]
            raise ValueError(
                f"«{campo_medida}» es de tipo {nombre_visible_tipo(esquema[campo_medida])} "
                f"y no se puede {verbo}. Elige una columna de números "
                "o cambia su tipo en el lienzo."
            )
        return salida, nombre_limpio, campos, campo_medida, medida

    @staticmethod
    def _validar_definicion_estadistica_r(
        salida: Salida,
        nombre_limpio: str,
        agrupar: list[str],
        campo_medida: str | None,
        tipo: str,
        esquema: dict[str, str],
    ) -> tuple[Salida, str, tuple[str, ...], str | None, str]:
        """Valida un resumen estadístico o un análisis con R.

        Args:
            salida: salida de la que salen los datos.
            nombre_limpio: nombre visible ya limpio.
            agrupar: en R, el campo de grupo; en estadística se ignora.
            campo_medida: columna numérica a resumir.
            tipo: ``estadistica`` o ``r``.
            esquema: columnas de la salida con su tipo.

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
                    f"«{salida.nombre}». Elige una columna de la salida."
                )
            campos = elegidos
        if not campo_medida:
            raise ValueError("Elige la columna numérica que quieres resumir.")
        if campo_medida not in esquema:
            raise ValueError(
                f"El campo «{campo_medida}» no está en la salida «{salida.nombre}». "
                "Elige una columna de la salida."
            )
        if esquema[campo_medida] not in ("entero", "numero"):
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
    ) -> dict:
        """Añade un elemento al dashboard sobre una salida.

        Args:
            proyecto_id: id del proyecto.
            nombre: nombre visible del elemento.
            salida_id: salida de la que salen los datos.
            agrupar: campos de agrupación según el tipo.
            medida: una de las nueve medidas en informe; en estadística y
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
        _salida, nombre_limpio, campos, campo, medida_final = self._validar_definicion_informe(
            proyecto_id, nombre, salida_id, agrupar, medida, campo_medida, tipo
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
    ) -> dict:
        """Edita un elemento del dashboard conservando id y copias.

        Args:
            proyecto_id: id del proyecto.
            informe_id: id del elemento a editar.
            nombre: nombre visible nuevo.
            salida_id: salida de la que saldrán los datos.
            agrupar: campos de agrupación según el tipo.
            medida: una de las nueve medidas en informe; en estadística y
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
        _salida, nombre_limpio, campos, campo, medida_final = self._validar_definicion_informe(
            proyecto_id, nombre, salida_id, agrupar, medida, campo_medida, tipo
        )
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
            parametros=anterior.parametros,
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
        self.repo.registrar_actividad(
            proyecto_id, f"Informe «{informe.nombre}» eliminado.", self._ahora()
        )

    def exportar_copia_informe(
        self, proyecto_id: str, informe_id: str, formato: str
    ) -> tuple[bytes, str, str]:
        """Exporta una copia congelada del informe a archivo.

        La tabla se calcula en este momento y queda guardada tal cual, con
        fecha y destino, aunque después cambien los datos o se edite el
        informe. El dashboard sigue dinámico.

        Args:
            proyecto_id: id del proyecto.
            informe_id: id del informe.
            formato: csv, xlsx, ods, json, xml o tsv.

        Returns:
            Tupla (bytes, nombre de archivo, tipo MIME).

        Raises:
            ValueError: si el informe no existe o el formato no se admite.
        """
        informe = self._informe_o_error(proyecto_id, informe_id)
        formato = (formato or "").lower()
        if formato not in _ESCRITORES:
            raise ValueError(
                "La copia del informe se puede exportar como CSV, XLSX, ODS, JSON, XML o TSV."
            )
        tabla = self._calculo_informe(proyecto_id, informe)["tabla"]
        ahora = self._ahora()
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
            contenido = _ESCRITORES[formato](tabla)
        except Exception:
            raise ValueError(
                "No se ha podido generar el archivo de la copia: algún "
                "valor del informe es demasiado grande para ese formato. "
                "Prueba con CSV o revisa los datos."
            ) from None
        self.repo.guardar_copia(copia, [dict(fila) for fila in tabla.filas])
        self.repo.registrar_actividad(
            proyecto_id,
            f"Copia del informe «{informe.nombre}» exportada como {copia.destino}.",
            ahora,
        )
        return (contenido, _nombre_descarga(informe.nombre, formato), _MIMES[formato])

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
                self._conexion_exportacion(datos),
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
            f"Copia del informe «{informe.nombre}» congelada en {copia.destino}: {mensaje}",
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

    def dashboard(self, proyecto_id: str) -> dict:
        """Devuelve el dashboard: elementos por defecto e informes dinámicos.

        Args:
            proyecto_id: id del proyecto.

        Returns:
            Dict {elementos, informes, salidas}: tarjetas calculadas de las
            fuentes y salidas, informes con su tabla calculada ahora y
            copias congeladas, y salidas para el formulario de añadir.

        Raises:
            ValueError: si el proyecto no existe.
        """
        proyecto = self._proyecto_o_error(proyecto_id)
        detalle = self.detalle_proyecto(proyecto_id)
        # Una sola ejecución del flujo alimenta salidas e informes: antes
        # cada informe re-ejecutaba el flujo entero hasta su salida.
        try:
            resultados = self._ejecutar(proyecto_id)
        except Exception:
            resultados = {}
        salidas = self.listar_salidas(proyecto_id, resultados)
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
                    f"{total_filas_fuentes} "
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
        return {
            "elementos": elementos,
            "informes": [
                self._detalle_informe(proyecto_id, informe, resultados)
                for informe in self.repo.listar_informes(proyecto_id)
            ],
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

    def estado_r(self) -> dict:
        """Salud de R en lenguaje llano, con el arreglo si falta algo.

        Returns:
            Dict del puerto ``MotorR`` (listo / no encontrado / faltan
            paquetes), para la tarjeta de Herramientas.
        """
        return self.motor_r.estado()

    def instalar_r(self, consentimiento: bool) -> dict:
        """Instalación guiada de R con consentimiento expreso.

        Args:
            consentimiento: True solo si el usuario lo ha pedido.

        Returns:
            Estado de R tras el intento, con los pasos si quedan.

        Raises:
            ValueError: si no hay consentimiento o la instalación falla,
                en lenguaje llano.
        """
        return self.motor_r.instalar_r(consentimiento)

    def instalar_paquetes_r(self) -> dict:
        """Instala los paquetes de R que falten, con versiones fijadas.

        Returns:
            Estado de R tras instalar.

        Raises:
            ValueError: si R no está disponible o un paquete no se puede
                instalar, en lenguaje llano.
        """
        return self.motor_r.instalar_paquetes()
